"""LATENCY-TOOL sub-tier timings: Live per-verb records (incl. desktop
portal_call tier + open launch/wait split), Desktop per-D-Bus-call records,
and observe capture records. All against fakes; no portal, no display."""

import asyncio
import subprocess
import time

from freefall import live, observe
from freefall.commands import Command
from freefall.desktop import Desktop


class TimingFakeDesktop:
    """FakeDesktop stand-in that also emits Desktop-shaped timing records."""

    def __init__(self, delay_s=0.01):
        self.calls = []
        self.timings = []
        self.delay_s = delay_s

    def _portal(self, method, **extra):
        time.sleep(self.delay_s)
        self.timings.append({"method": method, "tier": "portal_call", "ms": round(self.delay_s * 1000, 3), **extra})

    def click(self, x, y):
        self.calls.append(("click", x, y))
        self._portal("NotifyPointerMotionAbsolute")
        self._portal("NotifyPointerButton", state=1)
        self._portal("NotifyPointerButton", state=0)

    def type_text(self, text):
        self.calls.append(("type", text))
        self._portal("NotifyKeyboardKeysym")

    def key(self, chord):
        self.calls.append(("key", chord))
        self._portal("NotifyKeyboardKeysym")

    def scroll(self, axis, delta):
        self.calls.append(("scroll", axis, delta))
        self._portal("NotifyPointerAxis", axis=axis)


def test_live_records_per_verb_ms_and_portal_sum():
    desk = TimingFakeDesktop()
    ex = live.Live(desk, (2560, 1600))
    obs = ex.run(Command(verb="click", line="click 500 500", args={"x": 500, "y": 500}))
    assert obs.endswith("[posted]")  # observation string unchanged
    assert len(ex.timings) == 1
    rec = ex.timings[0]
    assert rec["verb"] == "click" and rec["executed"] and rec["ok"]
    assert rec["ms"] >= 25  # 3 x 10ms fake portal sleeps, approx
    assert rec["portal_call_n"] == 3
    assert rec["portal_ms"] == 30.0  # sum of the fake portal_call tier only
    assert [c["method"] for c in rec["portal_calls"]] == [
        "NotifyPointerMotionAbsolute", "NotifyPointerButton", "NotifyPointerButton",
    ]


def test_live_records_without_desktop_timings_have_null_portal():
    class BareDesktop:
        def __init__(self):
            self.calls = []

        def click(self, x, y):
            self.calls.append((x, y))

    ex = live.Live(BareDesktop(), (2560, 1600))
    ex.run(Command(verb="click", line="click 1 2", args={"x": 1, "y": 2}))
    rec = ex.timings[0]
    assert rec["portal_ms"] is None and rec["portal_call_n"] == 0 and rec["ms"] >= 0


def test_live_errored_command_recorded_not_executed():
    desk = TimingFakeDesktop()
    ex = live.Live(desk, (2560, 1600))
    ex.run(Command(verb="click", line="click a b", error="bad"))
    rec = ex.timings[0]
    assert rec["executed"] is False and rec["ok"] is False and desk.calls == []


def test_live_wait_segment_is_the_sleep():
    desk = TimingFakeDesktop()
    ex = live.Live(desk, (2560, 1600))
    obs = ex.run(Command(verb="wait", line="wait 0.05", args={"seconds": 0.05}))
    assert obs == "waited 0.05s" and desk.calls == []
    rec = ex.timings[0]
    assert rec["segments"]["requested_s"] == 0.05
    assert rec["segments"]["sleep_ms"] >= 45


def test_live_open_segments_split_resolve_launch_wait(tmp_path, monkeypatch):
    def fake_run(argv, **kw):
        time.sleep(0.02)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(live.subprocess, "run", fake_run)
    monkeypatch.setattr(live.shutil, "which", lambda name, **kw: None)
    apps = tmp_path / "applications"
    apps.mkdir()
    (apps / "org.gnome.Calculator.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Calculator\nExec=gnome-calculator\nTerminal=false\n"
    )
    ex = live.Live(TimingFakeDesktop(), (2560, 1600), open_wait_s=0.05, desktop_dirs=(apps,))
    obs = ex.run(Command(verb="open", line="open calculator", args={"text": "calculator"}))
    assert obs == "opened NEW window Calculator (org.gnome.Calculator) [posted]"
    rec = ex.timings[0]
    seg = rec["segments"]
    assert seg["entry_id"] == "org.gnome.Calculator" and seg["launch_kind"] == "gtk-launch"
    assert seg["resolve_ms"] >= 0 and seg["launch_ms"] >= 15 and seg["wait_ms"] >= 45
    assert seg["wait_requested_s"] == 0.05
    assert rec["ms"] >= seg["launch_ms"] + seg["wait_ms"] - 5


def test_live_on_timing_callback_receives_records():
    seen = []
    ex = live.Live(TimingFakeDesktop(), (1000, 1000), on_timing=seen.append)
    ex.run(Command(verb="scroll", line="scroll down 1", args={"direction": "down", "ticks": 1}))
    assert seen == ex.timings and seen[0]["verb"] == "scroll"


class _FakeRD:
    def __init__(self):
        self.calls = []

    async def _rec(self, name, *args):
        self.calls.append((name, args))
        await asyncio.sleep(0.002)

    async def call_notify_pointer_motion_absolute(self, *a):
        await self._rec("motion", *a)

    async def call_notify_pointer_button(self, *a):
        await self._rec("button", *a)

    async def call_notify_keyboard_keysym(self, *a):
        await self._rec("keysym", *a)

    async def call_notify_pointer_axis(self, *a):
        await self._rec("axis", *a)


def _bare_desktop():
    desk = Desktop.__new__(Desktop)
    desk._loop = asyncio.new_event_loop()
    desk._conn = None
    desk._rd = _FakeRD()
    desk._session = "/org/session/1"
    desk._stream = 7
    desk._origin = (0, 0)
    desk.size = (2560, 1600)
    desk.timings = []
    desk._on_timing = None
    return desk


def test_desktop_click_records_total_and_three_portal_calls():
    desk = _bare_desktop()
    try:
        desk.click(100, 100)
    finally:
        desk._loop.close()
    totals = [r for r in desk.timings if r["tier"] == "total"]
    calls = [r for r in desk.timings if r["tier"] == "portal_call"]
    assert [r["method"] for r in totals] == ["click"]
    assert [r["method"] for r in calls] == [
        "NotifyPointerMotionAbsolute", "NotifyPointerButton", "NotifyPointerButton",
    ]
    assert all(r["ms"] >= 1 for r in calls)
    assert totals[0]["ms"] >= sum(r["ms"] for r in calls) - 1


def test_desktop_type_and_key_record_per_keysym_calls():
    desk = _bare_desktop()
    try:
        desk.key("return")        # 2 keysym events
        desk.type_text("aB")      # 'a'=2 events, 'B'=4 (shift) events
        desk.scroll(0, 8.0)       # 1 axis call
    finally:
        desk._loop.close()
    calls = [r for r in desk.timings if r["tier"] == "portal_call"]
    by_method = {}
    for r in calls:
        by_method[r["method"]] = by_method.get(r["method"], 0) + 1
    assert by_method == {"NotifyKeyboardKeysym": 8, "NotifyPointerAxis": 1}
    totals = [r["method"] for r in desk.timings if r["tier"] == "total"]
    assert totals == ["key", "type_text", "scroll"]


def test_observe_screenshot_records_portal_move_total(tmp_path):
    from dbus_next import Variant

    saved = tmp_path / "Screenshot.png"
    saved.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    target = tmp_path / "frames" / "f1.png"
    before = len(observe.capture_records)

    class FakeIface:
        pass

    class FakeProxy:
        def get_interface(self, name):
            return FakeIface()

    class FakeConn:
        async def proxy(self, name, path):
            return FakeProxy()

        async def request(self, iface, method, *args, options=None, timeout_s=300.0):
            await asyncio.sleep(0.01)
            return {"uri": Variant("s", saved.as_uri())}

    result = asyncio.run(observe._screenshot(FakeConn(), target))
    assert result == target and target.exists()
    rec = observe.capture_records[before]
    assert rec["portal_ms"] >= 8 and rec["move_ms"] is not None and "error" not in rec
    assert rec["total_ms"] >= rec["portal_ms"]


def test_observe_capture_records_total_via_callback(monkeypatch, tmp_path):
    seen = []
    png = tmp_path / "x.png"

    async def fake_screenshot(conn, path):
        observe.capture_records.append({"portal_ms": 1.0, "move_ms": 2.0, "total_ms": 3.0})
        path.write_bytes(b"x")
        return path

    class FakeConn:
        @classmethod
        async def connect(cls):
            return cls()

        def disconnect(self):
            pass

    monkeypatch.setattr(observe, "_screenshot", fake_screenshot)
    monkeypatch.setattr(observe, "PortalConnection", FakeConn)
    before = len(observe.capture_totals_ms)
    assert observe.capture(png, on_timing=seen.append) == png
    assert len(observe.capture_totals_ms) == before + 1
    assert observe.last_capture_ms is not None and seen[0]["portal_ms"] == 1.0
