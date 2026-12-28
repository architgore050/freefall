"""Real desktop input: org.freedesktop.portal.RemoteDesktop over D-Bus.

One portal session per Desktop: CreateSession -> SelectDevices (pointer +
keyboard) -> Start (the GNOME "Allow Remote Interaction" consent dialog), then
Notify* calls for motion, buttons and keysyms. Close the session when done.

Nothing here grabs the keyboard: the compositor injects every event and the
user keeps control.
"""

from __future__ import annotations

import asyncio
import time

from dbus_next import Variant

from .portal import OBJECT, PORTAL, PortalConnection, PortalError

REMOTE_DESKTOP = "org.freedesktop.portal.RemoteDesktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
SESSION = "org.freedesktop.portal.Session"

SOURCE_MONITOR = 1
CURSOR_HIDDEN = 1

DEVICE_KEYBOARD = 1
DEVICE_POINTER = 2

BTN_LEFT = 0x110
BTN_RIGHT = 0x111
BTN_MIDDLE = 0x112

CONSENT_LINE = "CONSENT: approve the GNOME 'Allow Remote Interaction' notification"
PICKER_LINE = "CONSENT: also pick the screen in the GNOME share dialog (absolute pointer needs a stream)"

SHIFT = 0xFFE1

KEYSYMS = {
    "return": 0xFF0D,
    "enter": 0xFF0D,
    "tab": 0xFF09,
    "escape": 0xFF1B,
    "esc": 0xFF1B,
    "backspace": 0xFF08,
    "space": 0x20,
    "delete": 0xFFFF,
    "left": 0xFF51,
    "up": 0xFF52,
    "right": 0xFF53,
    "down": 0xFF54,
    "home": 0xFF50,
    "end": 0xFF57,
    "pageup": 0xFF55,
    "pagedown": 0xFF56,
    "ctrl": 0xFFE3,
    "control": 0xFFE3,
    "shift": 0xFFE1,
    "alt": 0xFFE9,
    "super": 0xFFEB,
    "meta": 0xFFE7,
    **{f"f{n}": 0xFFBE + n - 1 for n in range(1, 13)},
}

# US-layout shifted symbols: the char -> the key that produces it with shift.
SHIFTED = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8",
    "(": "9", ")": "0", "+": "=", "_": "-", ":": ";", '"': "'", "<": ",", ">": ".",
    "?": "/", "~": "`", "{": "[", "}": "]", "|": "\\",
}


def keysym(name: str) -> int:
    """X11 keysym for a key name ('return', 'ctrl', 'a', 'F5')."""
    key = name.strip().lower()
    if key in KEYSYMS:
        return KEYSYMS[key]
    if len(name) == 1:
        return ord(name)
    raise PortalError(f"unknown key {name!r}")


def key_events(chord: str) -> list[tuple[int, int]]:
    """(keysym, state) events for one chord: press modifiers, tap, release."""
    parts = [part.strip() for part in chord.split("+") if part.strip()]
    if not parts:
        raise PortalError(f"empty key chord {chord!r}")
    modifiers = [keysym(part) for part in parts[:-1]]
    key = keysym(parts[-1])
    return (
        [(mod, 1) for mod in modifiers]
        + [(key, 1), (key, 0)]
        + [(mod, 0) for mod in reversed(modifiers)]
    )


def char_events(ch: str) -> list[tuple[int, int]]:
    """(keysym, state) events that produce one character on a US layout."""
    if ch == "\n":
        return [(KEYSYMS["return"], 1), (KEYSYMS["return"], 0)]
    if ch.isupper():
        lower = ord(ch.lower())
        return [(SHIFT, 1), (lower, 1), (lower, 0), (SHIFT, 0)]
    if ch in SHIFTED:
        base = ord(SHIFTED[ch])
        return [(SHIFT, 1), (base, 1), (base, 0), (SHIFT, 0)]
    code = ord(ch)
    sym = code if 0x20 <= code < 0x7F else 0x01000000 | code  # printable / Unicode keysym
    return [(sym, 1), (sym, 0)]


def _handle(results: dict, name: str) -> str:
    value = results.get(name)
    if value is None:
        raise PortalError(f"no {name!r} in the portal response")
    return str(value.value if isinstance(value, Variant) else value)


def _unvariant(value):
    return value.value if isinstance(value, Variant) else value


def _first_stream(results: dict) -> tuple[int, tuple[int, int], tuple[int, int]]:
    """(node id, position, size) of the first stream in a Start response."""
    streams = _unvariant(results.get("streams"))
    if not streams:
        raise PortalError("the portal started no stream")
    node, props = streams[0][0], streams[0][1]

    def pair(name: str) -> tuple[int, int]:
        value = _unvariant(props.get(name))
        return (int(value[0]), int(value[1])) if value else (0, 0)

    return int(node), pair("position"), pair("size")


class Desktop:
    """One RemoteDesktop portal session with pointer and keyboard.

    Absolute pointer motion needs a ScreenCast stream on the same session,
    so a monitor stream is started too (its frames are never consumed - the
    stream id and geometry are all the pointer needs).
    """

    def __init__(self, on_timing=None):
        self._loop = asyncio.new_event_loop()
        self._conn: PortalConnection | None = None
        self._rd = None
        self._session: str | None = None
        self._stream: int | None = None
        self._origin = (0, 0)
        self.size = (0, 0)
        # LATENCY-TOOL sub-tier (design §2 note / §4.3): diagnostic only.
        # The canonical tool_exec_<verb>_ms is the brain-boundary duration;
        # these per-D-Bus-call records are never summed with it. Each record
        # is {"method", "tier": "total"|"portal_call", "ms", ...}; the
        # "total" tier wraps a public method, "portal_call" one awaited
        # Notify*/Request round-trip inside it.
        self.timings: list[dict] = []
        self._on_timing = on_timing

    def _record_timing(self, method: str, tier: str, start_ns: int, **extra) -> dict:
        record = {
            "method": method,
            "tier": tier,
            "ms": round((time.monotonic_ns() - start_ns) / 1e6, 3),
            **extra,
        }
        self.timings.append(record)
        if self._on_timing is not None:
            try:
                self._on_timing(record)
            except Exception:
                pass  # a timing sink must never break input delivery
        return record

    async def _timed(self, method: str, coro, **extra):
        """Await one portal round-trip, recording its duration (also on error)."""
        t0 = time.monotonic_ns()
        try:
            return await coro
        finally:
            self._record_timing(method, "portal_call", t0, **extra)

    @property
    def origin(self) -> tuple[int, int]:
        """Stream origin in display coords (0,0 until the session opens)."""
        return self._origin

    # -- lifecycle ---------------------------------------------------------

    def open(self) -> None:
        t0 = time.monotonic_ns()
        try:
            self._run(self._open())
        finally:
            self._record_timing("open", "total", t0, note="includes consent-wait in request:start")

    def close(self) -> None:
        if self._loop.is_closed():
            return
        try:
            self._run(self._close())
        finally:
            self._loop.run_until_complete(self._loop.shutdown_asyncgens())
            self._loop.close()

    def _run(self, coro):
        return self._loop.run_until_complete(coro)

    # -- input -------------------------------------------------------------

    def move(self, x: float, y: float) -> None:
        t0 = time.monotonic_ns()
        try:
            self._run(self._motion(x, y))
        finally:
            self._record_timing("move", "total", t0)

    def click(self, x: float, y: float, button: int = BTN_LEFT) -> None:
        t0 = time.monotonic_ns()
        try:
            self._run(self._click(x, y, button))
        finally:
            self._record_timing("click", "total", t0)

    def key(self, chord: str) -> None:
        t0 = time.monotonic_ns()
        try:
            self._run(self._keys(key_events(chord)))
        finally:
            self._record_timing("key", "total", t0, chord=chord)

    def type_text(self, text: str) -> None:
        t0 = time.monotonic_ns()
        try:
            self._run(self._type_text(text))
        finally:
            self._record_timing("type_text", "total", t0, n_chars=len(text))

    def scroll(self, axis: int, delta: float) -> None:
        """NotifyPointerAxis: axis 0 = vertical, 1 = horizontal (HI-02)."""
        t0 = time.monotonic_ns()
        try:
            self._run(self._scroll(axis, delta))
        finally:
            self._record_timing("scroll", "total", t0, axis=axis, delta=float(delta))

    async def _motion(self, x: float, y: float) -> None:
        await self._timed(
            "NotifyPointerMotionAbsolute",
            self._rd.call_notify_pointer_motion_absolute(
                self._session, {}, self._stream, float(x - self._origin[0]), float(y - self._origin[1])
            ),
        )

    async def _click(self, x: float, y: float, button: int) -> None:
        await self._motion(x, y)
        await self._timed(
            "NotifyPointerButton", self._rd.call_notify_pointer_button(self._session, {}, button, 1), state=1
        )
        await self._timed(
            "NotifyPointerButton", self._rd.call_notify_pointer_button(self._session, {}, button, 0), state=0
        )

    async def _keys(self, events: list[tuple[int, int]]) -> None:
        for sym, state in events:
            await self._timed(
                "NotifyKeyboardKeysym",
                self._rd.call_notify_keyboard_keysym(self._session, {}, sym, state),
                keysym=sym,
                state=state,
            )

    async def _type_text(self, text: str) -> None:
        for ch in text:
            await self._keys(char_events(ch))

    async def _scroll(self, axis: int, delta: float) -> None:
        await self._timed(
            "NotifyPointerAxis",
            self._rd.call_notify_pointer_axis(self._session, {}, axis, float(delta)),
            axis=axis,
        )

    # -- session -----------------------------------------------------------

    async def _open(self) -> None:
        self._conn = await PortalConnection.connect()
        proxy = await self._conn.proxy(PORTAL, OBJECT)
        self._rd = proxy.get_interface(REMOTE_DESKTOP)

        results = await self._timed(
            "request:create_session",
            self._conn.request(
                self._rd,
                "create_session",
                options={"session_handle_token": Variant("s", self._conn.next_token())},
            ),
        )
        self._session = _handle(results, "session_handle")
        await self._timed(
            "request:select_devices",
            self._conn.request(
                self._rd,
                "select_devices",
                self._session,
                options={"types": Variant("u", DEVICE_KEYBOARD | DEVICE_POINTER)},
            ),
        )
        await self._timed(
            "request:select_sources",
            self._conn.request(
                proxy.get_interface(SCREENCAST),
                "select_sources",
                self._session,
                options={
                    "types": Variant("u", SOURCE_MONITOR),
                    "multiple": Variant("b", False),
                    "cursor_mode": Variant("u", CURSOR_HIDDEN),
                },
            ),
        )
        # No restore-token persistence yet (audit F7 deferred in FIX-LANE):
        # a persisted ScreenCast restore token could skip the picker, but not
        # this RemoteDesktop consent, and its semantics (token returned in
        # Start results; an invalid/non-monitor token must be discarded and
        # retried once, AGENTS §6) can only be validated in a live dialog
        # cycle with the user present to approve. Do not fake it unattended.
        print(CONSENT_LINE, flush=True)
        print(PICKER_LINE, flush=True)
        results = await self._timed(
            "request:start", self._conn.request(self._rd, "start", self._session, ""),
            note="includes GNOME consent/picker wait",
        )
        self._stream, self._origin, self.size = _first_stream(results)
        print(f"stream: node={self._stream} position={self._origin[0]}x{self._origin[1]} size={self.size[0]}x{self.size[1]}", flush=True)

    async def _close(self) -> None:
        if self._conn is None:
            return
        try:
            if self._session is not None:
                proxy = await self._conn.proxy(PORTAL, self._session)
                await proxy.get_interface(SESSION).call_close()
        finally:
            self._conn.disconnect()
            self._conn = None
            self._session = None
            self._rd = None
            self._stream = None
