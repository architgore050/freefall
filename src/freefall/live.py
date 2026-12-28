"""Live executor: sends each command to the real desktop or the local shell."""

from __future__ import annotations

import difflib
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .commands import Command, suffix_for

# HI-02 scroll magnitude: portal axis units per model tick. Calibrated
# 2026-12-26 from run frames (correlation): 1 unit ≈ 12 px on this screen,
# so 8 units ≈ one wheel notch (~100 px). Sign: positive = down/right.
SCROLL_VALUE_PER_TICK = 8.0
from .desktop import Desktop
from .portal import PortalError

# HI-05: `open NAME` resolution. Exact desktop matches (id, Name, Exec
# basename) and known aliases auto-resolve and launch via `gtk-launch <id>`
# (never by shell-exec'ing a parsed Exec= line); fuzzy matches are only
# ever listed as suggestions in the failure text, never silent launches.
DESKTOP_DIRS = (
    Path.home() / ".local" / "share" / "applications",
    Path("/usr/share/applications"),
)

# MD-11 assumed (report-recommended): tiny alias -> desktop-id table.
APP_ALIASES = {
    "brave": "brave-browser",
    "calculator": "org.gnome.Calculator",
    "firefox": "firefox",
    "settings": "org.gnome.Settings",
}

# MD-12 assumed (report-recommended): cap suggestions; no prompt app list.
NEAR_MATCH_LIMIT = 5


@dataclass(frozen=True)
class DesktopEntry:
    id: str
    name: str
    exec_name: str | None


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _parse_entry(path: Path) -> DesktopEntry | None:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return None
    fields: dict[str, str] = {}
    in_entry = False
    for raw in lines:
        line = raw.strip()
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"
            if not in_entry and fields:
                break
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        fields[key.strip()] = value.strip()
    # Only GUI-launchable entries participate in resolution/suggestions.
    if fields.get("Type", "Application") != "Application":
        return None
    if any(fields.get(k, "").lower() == "true" for k in ("NoDisplay", "Hidden", "Terminal")):
        return None
    exec_name = None
    if fields.get("Exec"):
        exec_name = Path(fields["Exec"].split()[0].strip('"')).name or None
    return DesktopEntry(id=path.stem, name=fields.get("Name") or path.stem, exec_name=exec_name)


def load_desktop_entries(dirs=DESKTOP_DIRS) -> list[DesktopEntry]:
    entries: list[DesktopEntry] = []
    seen: set[str] = set()
    for directory in dirs:
        try:
            paths = sorted(Path(directory).glob("*.desktop"))
        except OSError:
            continue
        for path in paths:
            entry = _parse_entry(path)
            if entry is None or entry.id in seen:  # earlier dir shadows later
                continue
            seen.add(entry.id)
            entries.append(entry)
    return entries


def resolve_desktop_entry(name: str, entries: list[DesktopEntry]) -> DesktopEntry | None:
    """Exact match on desktop id, known alias, Name, or Exec basename."""
    bare = name.strip()
    if bare.lower().endswith(".desktop"):
        bare = bare[: -len(".desktop")]
    q = _norm(bare)
    if not q:
        return None
    by_id = {entry.id: entry for entry in entries}
    for entry in entries:
        if _norm(entry.id) == q:
            return entry
    alias = APP_ALIASES.get(name.strip().lower())
    if alias and alias in by_id:
        return by_id[alias]
    for entry in entries:
        if _norm(entry.name) == q:
            return entry
    for entry in entries:
        if entry.exec_name and _norm(entry.exec_name) == q:
            return entry
    return None


def near_matches(name: str, entries: list[DesktopEntry], limit: int = NEAR_MATCH_LIMIT) -> list[DesktopEntry]:
    """Fuzzy candidates for the failure text only; never auto-launched."""
    q = _norm(name)
    if not q:
        return []
    scored: list[tuple[float, DesktopEntry]] = []
    for entry in entries:
        candidates = [_norm(entry.id), _norm(entry.name)]
        if entry.exec_name:
            candidates.append(_norm(entry.exec_name))
        score = 0.0
        for cand in candidates:
            if not cand:
                continue
            if q in cand or cand in q:
                score = max(score, 0.9)
            score = max(score, difflib.SequenceMatcher(None, q, cand).ratio())
        if score >= 0.55:
            scored.append((score, entry))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return [entry for _, entry in scored[:limit]]


class Live:
    """Executes commands through one open Desktop session."""

    def __init__(self, desktop: Desktop, size: tuple[int, int], open_wait_s: float = 1.5, desktop_dirs=DESKTOP_DIRS, on_timing=None):
        self.desktop = desktop
        self.size = size
        self.open_wait_s = open_wait_s
        self.desktop_dirs = desktop_dirs
        self._geometry_warned = False
        # LATENCY-TOOL sub-tier (design §2 note): one record per run() call:
        # {"verb", "line", "executed", "ok", "ms", "portal_ms",
        #  "portal_calls", "segments"}. ms is the executor-boundary duration
        # (brain-boundary tool_exec_<verb>_ms remains canonical and is NOT
        # summed with this); portal_ms sums the desktop's portal_call tier
        # emitted during this command (None for a fake desktop without
        # timings); segments carries verb-specific splits (open: resolve /
        # gtk-launch-or-popen launch / open_wait sleep; wait: sleep).
        self.timings: list[dict] = []
        self._on_timing = on_timing
        self._last_segments: dict = {}

    @staticmethod
    def _elapsed_ms(start_ns: int) -> float:
        return round((time.monotonic_ns() - start_ns) / 1e6, 3)

    def _geometry(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """(size, origin) canonical for pointer mapping (HI-21, MD-45).

        Prefers the ScreenCast stream's size+origin recorded by Desktop
        over the constructor's display size; on divergence it warns once
        naming both sources and proceeds on the stream (single-monitor
        v1) instead of hard-failing. Only a missing/zero geometry from
        both sources is unmappable."""
        stream = getattr(self.desktop, "size", None)
        origin = getattr(self.desktop, "origin", None)
        if origin is None:
            origin = getattr(self.desktop, "_origin", (0, 0))
        origin = (int(origin[0]), int(origin[1]))
        if stream and int(stream[0]) > 0 and int(stream[1]) > 0:
            stream = (int(stream[0]), int(stream[1]))
            if stream != tuple(self.size) and not self._geometry_warned:
                self._geometry_warned = True
                print(
                    f"warning: stream size {stream[0]}x{stream[1]} differs from "
                    f"display size {self.size[0]}x{self.size[1]}; mapping clicks "
                    "on the stream (single-monitor v1)", flush=True,
                )
            return stream, origin
        if self.size and int(self.size[0]) > 0 and int(self.size[1]) > 0:
            return (int(self.size[0]), int(self.size[1])), origin
        raise PortalError("no consistent screen geometry (stream and display sizes are empty)")

    def _pixel(self, x: int, y: int) -> tuple[int, int]:
        """The model's 0-1000 grid -> absolute display pixels, clamped to
        the stream edge (grid 1000 would otherwise map to pixel ``w``).
        Desktop subtracts the stream origin again when posting."""
        (w, h), (ox, oy) = self._geometry()
        px = min(max(round(x / 1000 * w), 0), w - 1)
        py = min(max(round(y / 1000 * h), 0), h - 1)
        return ox + px, oy + py

    def run(self, cmd: Command) -> str:
        t0 = time.monotonic_ns()
        self._last_segments = {}
        desk_timings = getattr(self.desktop, "timings", None)
        desk_mark = len(desk_timings) if desk_timings is not None else 0
        obs = self._execute(cmd)
        total_ms = self._elapsed_ms(t0)
        portal_calls: list[dict] = []
        if desk_timings is not None:
            portal_calls = [r for r in desk_timings[desk_mark:] if r.get("tier") == "portal_call"]
        segments = dict(self._last_segments)
        if cmd.verb == "wait" and not cmd.error and "sleep_ms" not in segments:
            segments["sleep_ms"] = total_ms
        record = {
            "verb": cmd.verb,
            "line": cmd.line,
            "executed": not cmd.error,
            "ok": "ERROR:" not in obs and "[error:" not in obs and not obs.startswith("cannot open"),
            "ms": total_ms,
            "portal_ms": round(sum(r["ms"] for r in portal_calls), 3) if portal_calls else None,
            "portal_call_n": len(portal_calls),
            "portal_calls": portal_calls,
            "segments": segments,
        }
        self.timings.append(record)
        if self._on_timing is not None:
            try:
                self._on_timing(record)
            except Exception:
                pass  # a timing sink must never break execution
        return obs

    def _execute(self, cmd: Command) -> str:
        if cmd.error:
            return f"{cmd.line!r} -> ERROR: {cmd.error} (not executed){suffix_for(cmd)}"
        try:
            if cmd.verb == "move":
                x, y = self._pixel(cmd.args["x"], cmd.args["y"])
                self.desktop.move(x, y)
                return f"moved {x} {y} (grid {cmd.args['x']} {cmd.args['y']}){suffix_for(cmd, posted=True)}"
            if cmd.verb == "python":
                from .pyexec import ComputerAPI, execute_python
                api = ComputerAPI(self.run, lambda: self._geometry()[0])
                return execute_python(cmd.args["code"], api)
            if cmd.verb == "click":
                x, y = self._pixel(cmd.args["x"], cmd.args["y"])
                self.desktop.click(x, y)
                return f"clicked {x} {y} (grid {cmd.args['x']} {cmd.args['y']}){suffix_for(cmd, posted=True)}"
            if cmd.verb == "type":
                self.desktop.type_text(cmd.args["text"])
                return f"typed {cmd.args['text']!r}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "press":
                self.desktop.key(cmd.args["text"])
                return f"pressed {cmd.args['text']}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "scroll":
                # HI-02: portal axis 0=vertical/1=horizontal, positive =
                # down/right. Magnitude per tick is this one constant —
                # calibrate sign/length in the supervised live tick test.
                axis_sign = {"down": (0, 1.0), "up": (0, -1.0), "right": (1, 1.0), "left": (1, -1.0)}
                axis, sign = axis_sign[cmd.args["direction"]]
                self.desktop.scroll(axis, sign * cmd.args["ticks"] * SCROLL_VALUE_PER_TICK)
                return f"scrolled {cmd.args['direction']} {cmd.args['ticks']}{suffix_for(cmd, posted=True)}"
            if cmd.verb == "wait":
                # Brain captures the post-action frame after this returns.
                t_sleep = time.monotonic_ns()
                time.sleep(cmd.args["seconds"])
                self._last_segments["sleep_ms"] = self._elapsed_ms(t_sleep)
                self._last_segments["requested_s"] = cmd.args["seconds"]
                return f"waited {cmd.args['seconds']:g}s"
            if cmd.verb == "open":
                return self._open(cmd.args["text"])
            if cmd.verb == "say":
                print(f"say: {cmd.args['text']}")
                return f"said: {cmd.args['text']}"
            if cmd.verb == "done":
                return f"done: {cmd.args['text']}"
            return f"{cmd.line!r} -> ERROR: no live handler for {cmd.verb!r} (not executed)"
        except PortalError as exc:
            return f"{cmd.line!r} -> ERROR: {exc} [error: portal]"

    def _open(self, app: str) -> str:
        t_resolve = time.monotonic_ns()
        entries = load_desktop_entries(self.desktop_dirs)
        entry = resolve_desktop_entry(app, entries)
        self._last_segments["resolve_ms"] = self._elapsed_ms(t_resolve)
        if entry is not None:
            self._last_segments["entry_id"] = entry.id
            t_launch = time.monotonic_ns()
            proc = subprocess.run(["gtk-launch", entry.id], capture_output=True, text=True, timeout=10)
            self._last_segments["launch_ms"] = self._elapsed_ms(t_launch)
            self._last_segments["launch_kind"] = "gtk-launch"
            if proc.returncode == 0:
                t_wait = time.monotonic_ns()
                time.sleep(self.open_wait_s)
                self._last_segments["wait_ms"] = self._elapsed_ms(t_wait)
                self._last_segments["wait_requested_s"] = self.open_wait_s
                return f"opened NEW window {entry.name} ({entry.id}) [posted]"
            detail = (proc.stderr or proc.stdout).strip()[:200]
            return f"cannot open {app!r}: desktop entry {entry.id!r} failed to launch ({detail})"
        exe = shutil.which(app) or shutil.which(app.lower())
        if exe:
            self._last_segments["exe"] = exe
            t_launch = time.monotonic_ns()
            subprocess.Popen(
                [exe],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._last_segments["launch_ms"] = self._elapsed_ms(t_launch)
            self._last_segments["launch_kind"] = "popen"
            t_wait = time.monotonic_ns()
            time.sleep(self.open_wait_s)
            self._last_segments["wait_ms"] = self._elapsed_ms(t_wait)
            self._last_segments["wait_requested_s"] = self.open_wait_s
            return f"opened NEW window {app} ({exe}) [posted]"
        # HI-05 supersedes W5's raw gtk-launch fallback: unresolved names are
        # never launched; near matches are suggested in the failure text.
        suggestions = near_matches(app, entries)
        if suggestions:
            listing = ", ".join(f"{item.id} ({item.name})" for item in suggestions)
            return (
                f"cannot open {app!r}: no exact app match. near matches: {listing}. "
                f"retry with the exact id, e.g. open {suggestions[0].id}"
            )
        return f"cannot open {app!r}: not on PATH and no matching desktop entry [error: not-found]"
