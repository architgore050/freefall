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
import re
from dataclasses import dataclass, field

VERBS = ("click", "scroll", "type", "press", "open", "wait", "say", "done", "python")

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
    # FlashCUA short form (video-impl): ``click!X,Y`` on the same 0-1000
    # grid - one token-tight spelling of the click verb, canonicalized to
    # the plain ``click X Y`` Command so executors are unchanged. Accepted
    # always (harmless alias); the prompt only asks for it under
    # --short-commands (brain.short_commands).
    if line.lower().startswith("click!"):
        if allowed is not None and "click" not in allowed:
            return Command(
                verb="click", line=line,
                error="verb 'click' not in toolset", error_kind="not-in-toolset",
            )
        parts = line[6:].strip().replace(",", " ").split()
        if len(parts) != 2:
            return Command(verb="click", line=line, error="click! needs: click!X,Y", error_kind="bad-args")
        try:
            x, y = int(parts[0]), int(parts[1])
        except ValueError:
            return Command(
                verb="click", line=line,
                error="click coordinates must be integers", error_kind="bad-args",
            )
        if not (0 <= x <= GRID_MAX and 0 <= y <= GRID_MAX):
            return Command(
                verb="click", line=line,
                error=f"click coordinates out of range (0-{GRID_MAX}): click {x} {y}",
                error_kind="out-of-range",
            )
        return Command(verb="click", line=f"click {x} {y}", args={"x": x, "y": y})
    # Bracket/paren click spelling alias (RSI-G1): ``click [x, y]`` /
    # ``click(x, y)`` canonicalized to ``click x y`` before verb dispatch so
    # the shared bounds/arg validation applies unchanged. Measured PE class
    # for A (live traces: without the fewshot block every A failure was
    # ``click [x, y]``). Must run before partition(): ``click(100,`` would
    # otherwise become the verb.
    m = re.match(r"click\s*[\[(]\s*(-?\d+)\s*,\s*(-?\d+)\s*[\])]\s*\.?$", line, re.I)
    if m:
        line = f"click {m.group(1)} {m.group(2)}"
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
    if verb == "python":
        # Text grammar: rest of line is single-line code (semicolons ok).
        # Multiline code is tools-mode only (code string may contain \n).
        return Command(verb=verb, line=line, args={"code": arg})
    warning = "looks-like-keyname" if verb == "type" and looks_like_keyname(arg) else None
    return Command(verb=verb, line=line, args={"text": arg}, warning=warning)


# --- Native Qwen tool-call dialect canonicalization (RSI-G1) ---
# Qwen-family fine-tunes (Agent-Venus measured; profile A's bench raws show
# the same form) sometimes answer a plain-text prompt in their trained
# tool-call dialect instead of a command line:
#     <tool_call>\n<function=click>\n<parameter=coordinate>\n[18, 18]\n
#     </parameter>\n</function>\n</tool_call>
# or the computer_use variant (<function=computer_use> + <parameter=action>
# left_click + coordinate), x/y <parameter> pairs, or JSON inside
# <tool_call>. Canonicalize a *click* block to the plain ``click X Y`` line
# (then the normal bounds validation applies); anything unrecognized is
# left byte-identical for the existing error path. Scope is deliberately
# click-only: that is the measured parse-error class (G-off ScreenSpot
# 12/15 PE, A-off 4+/11 PE); other verbs stay unmapped rather than guessed.
_TOOLCALL_BLOCK_RE = re.compile(
    r"<tool_call>(.*?)</tool_call\s*>|<function=([\w]+)>(.*?)(?:</function\s*>|$)",
    re.S,
)
_PARAM_RE = re.compile(r"<parameter=([\w]+)>(.*?)</parameter\s*>", re.S)
_COORD_RE = re.compile(r"\[\s*(-?\d+)\s*,\s*(-?\d+)\s*\]")


def _dialect_click_line(block: str, fn_name: str | None) -> str | None:
    """Canonical ``click X Y`` line for a native-dialect click block, else None."""
    params = {k: v.strip() for k, v in _PARAM_RE.findall(block)}
    action = params.get("action", "")
    if fn_name not in (None, "click", "computer_use", "left_click") and action not in (
        "left_click",
        "click",
    ):
        return None
    if fn_name is None and not params and action not in ("left_click", "click"):
        # <tool_call>{json}</tool_call> form: pull the JSON click out.
        m = re.search(r'\{\s*"action"\s*:\s*"click"\s*,\s*"x"\s*:\s*(-?\d+)\s*,\s*"y"\s*:\s*(-?\d+)\s*\}', block)
        if not m:
            m = re.search(r'\{\s*"x"\s*:\s*(-?\d+)\s*,\s*"y"\s*:\s*(-?\d+)\s*\}', block)
        return f"click {m.group(1)} {m.group(2)}" if m else None
    if params.get("coordinate"):
        m = _COORD_RE.search(params["coordinate"])
        if m:
            return f"click {m.group(1)} {m.group(2)}"
    try:
        return f"click {int(params['x'].rstrip(','))} {int(params['y'].rstrip(','))}"
    except (KeyError, ValueError):
        return None


def _canonicalize_dialect(reply: str) -> str:
    def repl(m: re.Match) -> str:
        inner, fn_name = m.group(1), m.group(2)
        if inner is not None and "<function=" in inner:
            fm = re.search(r"<function=([\w]+)>(.*)", inner, re.S)
            if not fm:
                return m.group(0)
            line = _dialect_click_line(fm.group(2), fm.group(1))
        elif inner is not None:
            line = _dialect_click_line(inner, None)
        else:
            line = _dialect_click_line(m.group(3) or "", fn_name)
        return line if line is not None else m.group(0)

    return _TOOLCALL_BLOCK_RE.sub(repl, reply)


def parse(reply: str, allowed: tuple[str, ...] | None = None) -> list[Command]:
    """All command lines in a reply. Fenced blocks are unwrapped; prose lines
    come back as errored commands so the model is told they are not commands.
    ``allowed`` restricts the toolset (default: every verb in VERBS)."""
    reply = _canonicalize_dialect(reply)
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


# --- JSON tool-calling mode (opt-in --tools): same verbs as OpenAI function
# schemas. Validation mirrors the text parser (bounds, error_kinds, the
# looks-like-keyname warning) so both grammars share one executor pipeline.

def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


TOOL_SCHEMAS: list[dict] = [
    _fn("click", "Click at X Y on a 0-1000 grid of the screenshot (0 0 top-left).",
        {"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"]),
    _fn("scroll", "Scroll the focused view. direction: down/up/left/right; ticks default 3, max 50. 1 tick moves the page about 100px on this screen (~16 ticks = one full screen); use 5-15 ticks to move through a feed.",
        {"direction": {"type": "string", "enum": list(SCROLL_DIRECTIONS)},
         "ticks": {"type": "integer"}}, ["direction"]),
    _fn("type", "Type text into the focused field.",
        {"text": {"type": "string"}}, ["text"]),
    _fn("press", "Press a key or chord, e.g. return, ctrl+a.",
        {"key": {"type": "string"}}, ["key"]),
    _fn("open", "Open an application by name.",
        {"name": {"type": "string"}}, ["name"]),
    _fn("wait", "Idle for seconds (default 5, max 30) then look again. Use ONLY while a loading indicator (spinner/skeleton/progress) is visible in the latest frame; at most one wait per turn; if the frame is unchanged after a wait, act or report — never wait again.",
        {"seconds": {"type": "number"}}, []),
    _fn("say", "Tell the user something out loud.",
        {"text": {"type": "string"}}, ["text"]),
    _fn("done", "Finish the task; summary says what actually happened.",
        {"summary": {"type": "string"}}, ["summary"]),
    _fn("python", "Run short Python code with a computer API: computer.move(x,y), computer.click(x,y), computer.scroll(direction,ticks), computer.press(chord), computer.type(text), computer.wait(seconds), computer.open(name), computer.screen_size() (coords on 0-1000 grid). Use for custom sequences built-ins can't express; keep scripts short.",
        {"code": {"type": "string"}}, ["code"]),
]


def tool_schemas(allowed: tuple[str, ...] | None = None) -> list[dict]:
    if allowed is None:
        return TOOL_SCHEMAS
    return [s for s in TOOL_SCHEMAS if s["function"]["name"] in allowed]


def command_from_tool_call(name: str, arguments, allowed: tuple[str, ...] | None = None) -> Command:
    """Validate one JSON tool call into a Command (same rules as text parse)."""
    verb = (name or "").strip().lower()
    line = f"{verb} {arguments!r}" if arguments else verb
    if verb not in VERBS:
        return Command(verb=verb, line=line, error=f"unknown command {verb!r}", error_kind="unknown-verb")
    if allowed is not None and verb not in allowed:
        return Command(verb=verb, line=line, error=f"verb {verb!r} not in toolset", error_kind="not-in-toolset")
    if not isinstance(arguments, dict):
        return Command(verb=verb, line=line, error="tool arguments must be an object", error_kind="bad-args")
    args = arguments
    if verb == "click":
        x, y = args.get("x"), args.get("y")
        if not isinstance(x, int) or isinstance(x, bool) or not isinstance(y, int) or isinstance(y, bool):
            return Command(verb=verb, line=line, error="click coordinates must be integers", error_kind="bad-args")
        if not (0 <= x <= GRID_MAX and 0 <= y <= GRID_MAX):
            return Command(verb=verb, line=line, error=f"click coordinates out of range (0-{GRID_MAX}): click {x} {y}", error_kind="out-of-range")
        return Command(verb=verb, line=f"click {x} {y}", args={"x": x, "y": y})
    if verb == "scroll":
        direction = str(args.get("direction", "")).lower()
        if direction not in SCROLL_DIRECTIONS:
            return Command(verb=verb, line=line, error="scroll needs: scroll down|up|left|right [TICKS]", error_kind="bad-args")
        ticks = args.get("ticks", SCROLL_DEFAULT_TICKS)
        if not isinstance(ticks, int) or isinstance(ticks, bool):
            return Command(verb=verb, line=line, error="scroll ticks must be an integer", error_kind="bad-args")
        if not 1 <= ticks <= SCROLL_MAX_TICKS:
            return Command(verb=verb, line=line, error=f"scroll ticks must be 1-{SCROLL_MAX_TICKS} (got {ticks})", error_kind="out-of-range")
        return Command(verb=verb, line=f"scroll {direction} {ticks}", args={"direction": direction, "ticks": ticks})
    if verb == "wait":
        seconds = args.get("seconds", WAIT_DEFAULT_S)
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not math.isfinite(seconds) or seconds <= 0:
            return Command(verb=verb, line=line, error="wait seconds must be > 0", error_kind="bad-args")
        if seconds > WAIT_MAX_S:
            return Command(verb=verb, line=line, error=f"wait max {WAIT_MAX_S}s per call (got {seconds})", error_kind="out-of-range")
        if float(seconds).is_integer():
            seconds = int(seconds)
        return Command(verb=verb, line=f"wait {seconds}", args={"seconds": seconds})
    if verb == "press":
        key = args.get("key") or args.get("text") or ""
        if not str(key).strip():
            return Command(verb=verb, line=line, error="press needs a key", error_kind="bad-args")
        return Command(verb=verb, line=f"press {key}", args={"text": str(key)})
    if verb == "python":
        code = args.get("code")
        if not isinstance(code, str) or not code.strip():
            return Command(verb=verb, line=line, error="python needs a code string", error_kind="bad-args")
        return Command(verb=verb, line=f"python {code}", args={"code": code})
    text_key = {"type": "text", "open": "name", "say": "text", "done": "summary"}[verb]
    text = args.get(text_key) or args.get("text") or ""
    if not str(text).strip():
        return Command(verb=verb, line=line, error=f"{verb} needs an argument", error_kind="bad-args")
    warning = "looks-like-keyname" if verb == "type" and looks_like_keyname(str(text)) else None
    return Command(verb=verb, line=f"{verb} {text}", args={"text": str(text)}, warning=warning)
