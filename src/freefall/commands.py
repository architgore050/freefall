"""Parse a model reply into command lines.

The model answers with plain command lines, one per line, Holo4 hai-style:

    open calculator
    scroll down 3
    type "2+2"
    press return
    wait 5
    done "the calculator shows 4"

Unknown verbs or malformed arguments become a Command with ``error`` set -
they are recorded, never executed.

HI-13 hardening: click coords must be integers in the inclusive 0-1000
grid (MD-28: hard error above, the executors clamp only the mapped edge
pixel); every errored command carries a machine-readable ``error_kind``
(``unknown-verb|bad-args|out-of-range|not-in-toolset``) for HI-19 suffixes
and HI-10/HI-09 counting. HI-22 (MD-29 = execute-with-flag, Audit A over
the TODO's "reject" wording): a ``type`` whose text is exactly a key name
or a modifier chord stays executable but is flagged
``warning="looks-like-keyname"`` so executors can append
``[warning: looks-like-keyname]`` - never rejected, never remapped to
``press``, so literal text like "return" in a search box still types.
Parsing stops only after an *ok* ``done``; lines after it stay dropped
(the raw reply is already in the trace; counting them is HI-20's job).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

VERBS = ("click", "scroll", "type", "press", "open", "wait", "say", "done")

# HI-01 bounds (assumed MD-1, Audit B sensible default; logged in SETUP_LOG):
# bare ``wait`` defaults to 5 s, one call may wait at most 30 s. Over-long
# waits are a parser error, never silently clamped or executed unbounded.
WAIT_DEFAULT_S = 5
WAIT_MAX_S = 30

# Scroll (HI-02): bare ``scroll down`` defaults to 3 ticks, one call at most
# 50. Value-per-tick lives in live.py (one constant to calibrate live).
SCROLL_DEFAULT_TICKS = 3
SCROLL_MAX_TICKS = 50
SCROLL_DIRECTIONS = ("down", "up", "left", "right")

GRID_MAX = 1000

# Key names a bare `type` would spell out as letters instead of pressing.
# Mirrors desktop.KEYSYMS (commands stays dependency-free on purpose).
KEY_NAMES = frozenset(
    {
        "return", "enter", "tab", "escape", "esc", "space", "backspace",
        "delete", "left", "up", "right", "down", "home", "end", "pageup",
        "pagedown", "ctrl", "control", "shift", "alt", "super", "meta",
    }
    | {f"f{n}" for n in range(1, 13)}
)
_MODIFIERS = frozenset({"ctrl", "control", "shift", "alt", "super", "meta"})


def looks_like_keyname(text: str) -> bool:
    """True if ``text`` is exactly a key name or a modifier chord (HI-22)."""
    t = text.strip().lower()
    if t in KEY_NAMES:
        return True
    parts = [p.strip() for p in t.split("+")]
    return (
        len(parts) >= 2
        and all(parts)
        and any(p in _MODIFIERS for p in parts)
        and all(p in KEY_NAMES or len(p) == 1 for p in parts)
    )

# Named toolsets: the parser (and only the parser) enforces them - a known
# verb outside the set comes back as an errored Command, like an unknown verb.
TOOLSETS = {
    "full": VERBS,
    "restricted": ("open", "type", "press", "wait", "say", "done"),  # no click
}


@dataclass(frozen=True)
class Command:
    verb: str
    line: str
    args: dict = field(default_factory=dict)
    error: str | None = None
    error_kind: str | None = None
    warning: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def suffix_for(cmd: Command, *, posted: bool = False) -> str:
    """HI-19 phase-1 observation suffix. ``[posted]`` means the executor
    handed the action to its backend (D-Bus delivery / VM call returned),
    never that it took effect on the intended widget; errors carry their
    ``[error: <kind>]`` and flagged commands their ``[warning: ...]``."""
    if cmd.error is not None:
        return f" [error: {cmd.error_kind}]" if cmd.error_kind else ""
    out = " [posted]" if posted else ""
    if cmd.warning:
        out += f" [warning: {cmd.warning}]"
    return out


def _rest(line: str, verb: str) -> str:
    """Everything after the verb, unsheathed from optional quotes."""
    rest = line[len(verb) :].strip()
    if len(rest) >= 2 and rest[0] == rest[-1] == '"':
        return rest[1:-1]
    return rest


def _parse_line(line: str, allowed: tuple[str, ...] | None = None) -> Command | None:
    line = line.strip()
    if not line:
        return None
    verb, _, _ = line.partition(" ")
    verb = verb.lower()
    if verb not in VERBS:
        return Command(verb=verb, line=line, error=f"unknown command {verb!r}", error_kind="unknown-verb")
    if allowed is not None and verb not in allowed:
        return Command(
            verb=verb, line=line,
            error=f"verb {verb!r} not in toolset", error_kind="not-in-toolset",
        )
    if verb == "click":
        parts = line.split()
        if len(parts) != 3:
            return Command(verb=verb, line=line, error="click needs: click X Y", error_kind="bad-args")
        try:
            x, y = int(parts[1]), int(parts[2])
        except ValueError:
            return Command(
                verb=verb, line=line,
                error="click coordinates must be integers", error_kind="bad-args",
            )
        if not (0 <= x <= GRID_MAX and 0 <= y <= GRID_MAX):
            return Command(
                verb=verb, line=line,
                error=f"click coordinates out of range (0-{GRID_MAX}): click {x} {y}",
                error_kind="out-of-range",
            )
        return Command(verb=verb, line=line, args={"x": x, "y": y})
    if verb == "wait":
        parts = _rest(line, verb).split()
        if not parts:
            return Command(verb=verb, line=line, args={"seconds": WAIT_DEFAULT_S})
        if len(parts) > 1:
            return Command(verb=verb, line=line, error="wait needs: wait [SECONDS]")
        try:
            seconds = float(parts[0])
        except ValueError:
            return Command(verb=verb, line=line, error="wait seconds must be a number")
        if not math.isfinite(seconds) or seconds <= 0:
            return Command(verb=verb, line=line, error="wait seconds must be > 0")
        if seconds > WAIT_MAX_S:
            return Command(
                verb=verb, line=line, error=f"wait max {WAIT_MAX_S}s per call (got {parts[0]})"
            )
        if seconds.is_integer():
            seconds = int(seconds)
        return Command(verb=verb, line=line, args={"seconds": seconds})
    if verb == "scroll":
        parts = _rest(line, verb).split()
        if not parts or parts[0].lower() not in SCROLL_DIRECTIONS:
            return Command(
                verb=verb, line=line,
                error="scroll needs: scroll down|up|left|right [TICKS]", error_kind="bad-args",
            )
        direction = parts[0].lower()
        ticks = SCROLL_DEFAULT_TICKS
        if len(parts) > 2:
            return Command(verb=verb, line=line, error="scroll needs: scroll DIRECTION [TICKS]", error_kind="bad-args")
        if len(parts) == 2:
            try:
                ticks = int(parts[1])
            except ValueError:
                return Command(verb=verb, line=line, error="scroll ticks must be an integer", error_kind="bad-args")
            if not 1 <= ticks <= SCROLL_MAX_TICKS:
                return Command(
                    verb=verb, line=line,
                    error=f"scroll ticks must be 1-{SCROLL_MAX_TICKS} (got {parts[1]})", error_kind="out-of-range",
                )
        return Command(verb=verb, line=line, args={"direction": direction, "ticks": ticks})
    arg = _rest(line, verb)
    if not arg:
        return Command(verb=verb, line=line, error=f"{verb} needs an argument", error_kind="bad-args")
    warning = "looks-like-keyname" if verb == "type" and looks_like_keyname(arg) else None
    return Command(verb=verb, line=line, args={"text": arg}, warning=warning)


def parse(reply: str, allowed: tuple[str, ...] | None = None) -> list[Command]:
    """All command lines in a reply. Fenced blocks are unwrapped; prose lines
    come back as errored commands so the model is told they are not commands.
    ``allowed`` restricts the toolset (default: every verb in VERBS)."""
    commands: list[Command] = []
    in_fence = False
    for raw in reply.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        cmd = _parse_line(line, allowed)
        if cmd is not None:
            commands.append(cmd)
        if cmd is not None and cmd.ok and cmd.verb == "done":
            break  # nothing after an ok done is part of the task
    return commands
