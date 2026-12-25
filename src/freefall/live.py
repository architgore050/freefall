"""Live executor: sends each command to the real desktop or the local shell."""

from __future__ import annotations

import shutil
import subprocess
import time

from .commands import Command
from .desktop import Desktop
from .portal import PortalError


class Live:
    """Executes commands through one open Desktop session."""

    def __init__(self, desktop: Desktop, size: tuple[int, int], open_wait_s: float = 1.5):
        self.desktop = desktop
        self.size = size
        self.open_wait_s = open_wait_s

    def _pixel(self, x: int, y: int) -> tuple[int, int]:
        """The model's 0-1000 grid -> pixels of the true screen size."""
        w, h = self.size
        return round(x / 1000 * w), round(y / 1000 * h)

    def run(self, cmd: Command) -> str:
        if cmd.error:
            return f"{cmd.line!r} -> ERROR: {cmd.error} (not executed)"
        try:
            if cmd.verb == "click":
                x, y = self._pixel(cmd.args["x"], cmd.args["y"])
                self.desktop.click(x, y)
                return f"clicked {x} {y} (grid {cmd.args['x']} {cmd.args['y']})"
            if cmd.verb == "type":
                self.desktop.type_text(cmd.args["text"])
                return f"typed {cmd.args['text']!r}"
            if cmd.verb == "press":
                self.desktop.key(cmd.args["text"])
                return f"pressed {cmd.args['text']}"
            if cmd.verb == "wait":
                # Brain captures the post-action frame after this returns.
                time.sleep(cmd.args["seconds"])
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
            return f"{cmd.line!r} -> ERROR: {exc}"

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
            return f"opened {app}"
        proc = subprocess.run(["gtk-launch", app], capture_output=True, text=True, timeout=10)
        if proc.returncode == 0:
            time.sleep(self.open_wait_s)
            return f"launched {app}"
        detail = (proc.stderr or proc.stdout).strip()[:200]
        return f"cannot open {app!r}: not on PATH and no desktop entry ({detail})"
