"""Python escape hatch (`python` verb): short model code against a Computer API.

MD-PY1 (assumed, morning review): 10 s hard timeout via signal.setitimer in
the main thread (skipped off-main-thread), stdout truncated to 2000 chars,
exception observation carries the exception type + last traceback line.
MD-PY2: imports restricted to math/time/random/string/json via a guarded
__import__; builtins restricted to a small safe set. This is a power tool,
NOT a sandbox guarantee: code runs in-process, so attribute introspection
(e.g. on the api object) could in principle escape the restricted
namespace. Do not give it secrets/filesystem and expect isolation; a
subprocess jail is follow-up work if python stays.
MD-PY3: API object exposed as both `computer` and `api`; `open` included.
MD-PY4: `move` is an internal Command verb (not in commands.VERBS / no
parser or tool schema): ComputerAPI desugars every call to a Command run
through the SAME backend executor (Live/OSWorld), so host and VM share
this adapter. Live/OSWorld handle verb="move" directly.
"""
from __future__ import annotations

import io
import json
import math
import random
import signal
import string
import threading
import time
import traceback
from contextlib import redirect_stdout
from typing import Callable

from .commands import Command

PYTHON_TIMEOUT_S = 10.0
STDOUT_LIMIT = 2000
_SAFE_IMPORTS = {"math": math, "time": time, "random": random, "string": string, "json": json}


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = name.split(".")[0]
    if root not in _SAFE_IMPORTS:
        raise ImportError(f"import of {name!r} is not allowed in python tool (allowed: {sorted(_SAFE_IMPORTS)})")
    return _SAFE_IMPORTS[root]


_SAFE_BUILTINS = {
    "__import__": _safe_import,
    "abs": abs, "all": all, "any": any, "bool": bool, "chr": chr,
    "dict": dict, "enumerate": enumerate, "float": float, "int": int,
    "isinstance": isinstance, "len": len, "list": list, "max": max,
    "min": min, "ord": ord, "print": print, "range": range,
    "repr": repr, "round": round, "str": str, "sum": sum,
    "tuple": tuple, "zip": zip, "True": True, "False": False, "None": None,
    # common exception types, so scripts can raise/catch deliberately
    "Exception": Exception, "ValueError": ValueError, "TypeError": TypeError,
    "RuntimeError": RuntimeError, "ZeroDivisionError": ZeroDivisionError,
    "IndexError": IndexError, "KeyError": KeyError,
}


class _Timeout(Exception):
    pass


def _check_grid(x, y, verb="move"):
    if isinstance(x, bool) or isinstance(y, bool):
        raise ValueError(f"{verb} coordinates must be integers 0-1000")
    xi, yi = int(x), int(y)
    if not (0 <= xi <= 1000 and 0 <= yi <= 1000):
        raise ValueError(f"{verb} coordinates out of range (0-1000): {verb} {xi} {yi}")
    return xi, yi


class ComputerAPI:
    """Bound to one backend via its run(Command)->obs callable + size fn."""

    def __init__(self, run_cmd: Callable[[Command], str], screen_size_fn: Callable[[], tuple[int, int]]):
        self._run_cmd = run_cmd
        self._screen_size_fn = screen_size_fn
        self.calls: list[str] = []

    @classmethod
    def from_computer(cls, computer) -> "ComputerAPI":
        return cls(computer.run, computer.screen_size)

    def _desugar(self, verb, line, args):
        self.calls.append(line)
        return self._run_cmd(Command(verb=verb, line=line, args=args))

    def move(self, x, y):
        xi, yi = _check_grid(x, y, "move")
        return self._desugar("move", f"move {xi} {yi}", {"x": xi, "y": yi})

    def click(self, x, y):
        xi, yi = _check_grid(x, y, "click")
        return self._desugar("click", f"click {xi} {yi}", {"x": xi, "y": yi})

    def scroll(self, direction, ticks=3):
        d = str(direction).lower()
        t = int(ticks)
        return self._desugar("scroll", f"scroll {d} {t}", {"direction": d, "ticks": t})

    def press(self, chord):
        return self._desugar("press", f"press {chord}", {"text": str(chord)})

    def type(self, text):
        return self._desugar("type", f"type {text}", {"text": str(text)})

    def wait(self, seconds):
        return self._desugar("wait", f"wait {seconds}", {"seconds": seconds})

    def open(self, name):
        return self._desugar("open", f"open {name}", {"text": str(name)})

    def screen_size(self):
        w, h = self._screen_size_fn()
        return (int(w), int(h))


def execute_python(code: str, api: ComputerAPI, *, timeout_s: float = PYTHON_TIMEOUT_S) -> str:
    """Run code in-process; return observation (never raises for code errors)."""
    api.calls = []
    ns: dict = {"__builtins__": dict(_SAFE_BUILTINS), "computer": api, "api": api}
    buf = io.StringIO()
    is_main = threading.current_thread() is threading.main_thread()
    old_handler = None
    old_timer = (0.0, 0.0)
    timed_out = False

    def _handler(signum, frame):
        raise _Timeout()

    try:
        if is_main and timeout_s:
            old_handler = signal.getsignal(signal.SIGALRM)
            try:
                old_timer = signal.getitimer(signal.ITIMER_REAL)
            except Exception:
                old_timer = (0.0, 0.0)
            signal.signal(signal.SIGALRM, _handler)
            signal.setitimer(signal.ITIMER_REAL, timeout_s)
        with redirect_stdout(buf):
            exec(compile(code, "<python-tool>", "exec"), ns)
    except _Timeout:
        timed_out = True
    except BaseException as exc:  # code error -> error observation
        out = buf.getvalue()
        lines = traceback.format_exception_only(type(exc), exc)
        last = lines[-1].strip() if lines else f"{type(exc).__name__}: {exc}"
        prefix = f"python -> ERROR: {last} [error: python]"
        if out.strip():
            prefix += f"\nstdout (truncated):\n{out[:STDOUT_LIMIT]}"
        return prefix
    finally:
        if is_main and timeout_s:
            try:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, old_handler if old_handler is not None else signal.SIG_DFL)
                if old_timer and old_timer[0]:
                    signal.setitimer(signal.ITIMER_REAL, old_timer[0], old_timer[1])
            except Exception:
                pass
    if timed_out:
        out = buf.getvalue()
        msg = f"python -> ERROR: timeout after {timeout_s:g}s [error: python-timeout]"
        if out.strip():
            msg += f"\nstdout (truncated):\n{out[:STDOUT_LIMIT]}"
        return msg
    out = buf.getvalue()
    msg = f"python executed ({len(api.calls)} computer call(s)) [posted]"
    if out:
        clipped = out[:STDOUT_LIMIT] + (" …[truncated]" if len(out) > STDOUT_LIMIT else "")
        msg += f"\nstdout:\n{clipped}"
    return msg
