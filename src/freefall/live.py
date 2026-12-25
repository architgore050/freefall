"""Live executor: sends each command to the real desktop or the local shell."""

from __future__ import annotations

import shutil
import subprocess
import time

from .commands import Command, suffix_for
from .desktop import Desktop
from .portal import PortalError


class Live:
    """Executes commands through one open Desktop session."""

    def __init__(self, desktop: Desktop, size: tuple[int, int], open_wait_s: float = 1.5):
        self.desktop = desktop
        self.size = size
        self.open_wait_s = open_wait_s
        self._geometry_warned = False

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
        if cmd.error:
            return f"{cmd.line!r} -> ERROR: {cmd.error} (not executed){suffix_for(cmd)}"
        try:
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
        exe = shutil.which(app)
        if exe:
            subprocess.Popen(
                [exe],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(self.open_wait_s)
            return f"opened {app} [posted]"
        proc = subprocess.run(["gtk-launch", app], capture_output=True, text=True, timeout=10)
        if proc.returncode == 0:
            time.sleep(self.open_wait_s)
            return f"launched {app} [posted]"
        detail = (proc.stderr or proc.stdout).strip()[:200]
        return f"cannot open {app!r}: not on PATH and no desktop entry ({detail}) [error: not-found]"
