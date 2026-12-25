"""Parse a model reply into command lines.

The model answers with plain command lines, one per line, Holo4 hai-style:

    open calculator
    type "2+2"
    press return
    wait 5
    done "the calculator shows 4"

Unknown verbs or malformed arguments become a Command with ``error`` set -
they are recorded, never executed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

VERBS = ("click", "type", "press", "open", "wait", "say", "done")

# HI-01 bounds (assumed MD-1, Audit B sensible default; logged in SETUP_LOG):
# bare ``wait`` defaults to 5 s, one call may wait at most 30 s. Over-long
# waits are a parser error, never silently clamped or executed unbounded.
WAIT_DEFAULT_S = 5
WAIT_MAX_S = 30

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

    @property
    def ok(self) -> bool:
        return self.error is None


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
        return Command(verb=verb, line=line, error=f"unknown command {verb!r}")
    if allowed is not None and verb not in allowed:
        return Command(verb=verb, line=line, error=f"verb {verb!r} not in toolset")
    if verb == "click":
        parts = line.split()
        if len(parts) != 3:
            return Command(verb=verb, line=line, error="click needs: click X Y")
        try:
            x, y = int(parts[1]), int(parts[2])
        except ValueError:
            return Command(verb=verb, line=line, error="click coordinates must be integers")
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
    arg = _rest(line, verb)
    if not arg:
        return Command(verb=verb, line=line, error=f"{verb} needs an argument")
    return Command(verb=verb, line=line, args={"text": arg})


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
        if cmd is not None and cmd.verb == "done":
            break  # nothing after done is part of the task
    return commands
