"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from .commands import Command, parse
from .framediff import (
    FRAME_UNCHANGED_THRESHOLD,
    FrameFingerprint,
    frame_change_fraction,
    frame_fingerprint,
)
from .prompt import SYSTEM, SYSTEM_LIVE, task_message
from .provider import image_part


@runtime_checkable
class Executor(Protocol):
    """Anything that runs one command and answers with an observation line:
    DryRun (records only) and Live (real desktop) both satisfy this."""

    def run(self, cmd: Command) -> str: ...


ChatFn = Callable[[list[dict]], str]

# Wait after an executed command so the desktop applies it and repaints
# before the post-action screenshot is taken. Kept constant in the HI-11
# slice (assumed MD-24/25: no stable-poll or per-verb caps yet - deferred
# until the slice proves insufficient, per the final HI report section 7);
# `say` skips the settle+capture entirely (screen-neutral).
SETTLE_S = 0.5


@dataclass
class Turn:
    n: int
    reply: str
    observations: list[str] = field(default_factory=list)
    commands: list[Command] = field(default_factory=list)


@dataclass
class BrainResult:
    done: bool
    summary: str | None
    turns: list[Turn]
    stopped: str  # "done" | "answer" | "budget" | "wall_time" | "no_progress"


def run(
    task: str,
    chat: Callable[[list[dict]], str],
    execute: Callable[[Command], str],
    *,
    max_turns: int,
    trace_path: Path | None = None,
    capture: Callable[[], Path] | None = None,
    initial_frame: bool = False,
    live: bool = False,
    system_prompt: str | None = None,
    allowed_verbs: tuple[str, ...] | None = None,
    max_wall_time_s: float | None = 600.0,
    no_progress_limit: int = 3,
) -> BrainResult:
    """Drive one task. ``chat(messages)`` returns the model reply text.

    With ``capture`` every executed command is followed by one fresh frame
    attached to the tool result; ``initial_frame`` sends one frame with the
    task itself. Without ``capture`` nothing changes (the dry-run path).
    ``system_prompt`` overrides the SYSTEM/SYSTEM_LIVE pick (the eval
    harness's prompt ablation); ``allowed_verbs`` restricts the parser's
    toolset. Both default to the historical behavior.

    Breakers (audit F4): the task stops with ``stopped="wall_time"`` once
    ``max_wall_time_s`` elapses (checked before each turn; None/0 disables),
    or with ``stopped="no_progress"`` after ``no_progress_limit`` consecutive
    identical command turns or turns whose captured frame is unchanged from
    the previous turn (0 disables). "Unchanged" is the framediff threshold
    (downscaled changed-fraction <= FRAME_UNCHANGED_THRESHOLD), not exact
    PNG-byte equality - static portal frames are never byte-identical. On
    the 2nd consecutive identical/unchanged turn a one-off warning is fed
    back instead (HI-10: it fires after that repeat already executed, so
    it prevents the 3rd+, it does not make repeats safe). Both stops are
    recorded in the trace.
    """
    if max_wall_time_s is not None and max_wall_time_s < 0:
        raise ValueError(f"max_wall_time_s must be >= 0, got {max_wall_time_s}")
    if no_progress_limit < 0:
        raise ValueError(f"no_progress_limit must be >= 0, got {no_progress_limit}")
    started = time.monotonic()
    messages: list[dict] = [
        {
            "role": "system",
            "content": system_prompt
            if system_prompt is not None
            else SYSTEM_LIVE
            if live
            else SYSTEM,
        },
        {"role": "user", "content": task_message(task)},
    ]
    turns: list[Turn] = []
    trace = trace_path.open("a") if trace_path else None

    def record(entry: dict) -> None:
        if trace:
            trace.write(json.dumps(entry) + "\n")
            trace.flush()

    result = BrainResult(done=False, summary=None, turns=turns, stopped="budget")
    prev_cmd_key: tuple[str, ...] | None = None
    same_cmd_streak = 0
    prev_frame_fp: FrameFingerprint | None = None
    prev_frame_digest: str | None = None
    same_frame_streak = 0

    def frame_digest(png: Path) -> str:
        # Fallback only, for frames framediff cannot decode (no Pillow /
        # non-image test fakes): byte equality there, thresholded pixel
        # diff everywhere a real screenshot can be decoded.
        return hashlib.sha256(Path(png).read_bytes()).hexdigest()

    try:
        if initial_frame:
            if capture is None:
                raise ValueError("initial_frame needs a capture function")
            png = capture()
            prev_frame_fp = frame_fingerprint(png)
            prev_frame_digest = frame_digest(png)
            record({"kind": "frame", "path": str(png), "where": "initial"})
            messages[-1] = {
                "role": "user",
                "content": [
                    {"type": "text", "text": task_message(task)},
                    {"type": "text", "text": "This is what the screen looks like right now."},
                    image_part(png),
                ],
            }

        for n in range(1, max_turns + 1):
            if max_wall_time_s and time.monotonic() - started > max_wall_time_s:
                result.stopped = "wall_time"
                result.summary = f"wall-clock budget {max_wall_time_s:.0f}s exhausted"
                record({"kind": "stopped", "reason": "wall_time", "turn": n, "detail": result.summary})
                return result
            t0 = time.time()
            reply = chat(messages)
            record({"t": t0, "turn": n, "kind": "reply", "text": reply})

            turn = Turn(n=n, reply=reply)
            turns.append(turn)
            commands = parse(reply, allowed_verbs)
            turn.commands = commands

            if not any(c.ok for c in commands) and reply.strip():
                # No recognized command: the reply is the answer (user decision,
                # 2026-12-23). Speak/print it through the normal say path.
                answer = reply.strip()
                obs = execute(Command(verb="say", line=f"say {answer}", args={"text": answer}))
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                result.done = True
                result.summary = answer
                result.stopped = "answer"
                return result

            if not commands:
                obs = "ERROR: no command lines in your reply. Reply with command lines only."
                turn.observations.append(obs)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                record({"turn": n, "kind": "observation", "text": obs})
                continue

            results: list[tuple[str, Path | None]] = []
            for cmd in commands:
                obs = execute(cmd)
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if cmd.ok and cmd.verb == "done":
                    result.done = True
                    result.summary = cmd.args["text"]
                    result.stopped = "done"
                    return result
                png = None
                if capture is not None and cmd.ok and cmd.verb != "say":
                    time.sleep(SETTLE_S)
                    png = capture()
                    record({"turn": n, "kind": "frame", "path": str(png)})
                results.append((obs, png))

            if no_progress_limit:
                cmd_key = tuple(c.line for c in commands if c.ok)
                if cmd_key and cmd_key == prev_cmd_key:
                    same_cmd_streak += 1
                else:
                    same_cmd_streak = 1 if cmd_key else 0
                prev_cmd_key = cmd_key
                change_fraction: float | None = None
                frame_unchanged = False
                last_png = next((png for _, png in reversed(results) if png is not None), None)
                if last_png is not None:
                    fp = frame_fingerprint(last_png)
                    digest = frame_digest(last_png)
                    if fp is not None and prev_frame_fp is not None:
                        change_fraction = frame_change_fraction(prev_frame_fp, fp)
                        frame_unchanged = (
                            change_fraction is not None
                            and change_fraction <= FRAME_UNCHANGED_THRESHOLD
                        )
                    elif fp is None and prev_frame_fp is None and prev_frame_digest is not None:
                        frame_unchanged = digest == prev_frame_digest
                        change_fraction = 0.0 if frame_unchanged else 1.0
                    if frame_unchanged:
                        same_frame_streak += 1
                    else:
                        same_frame_streak = 0
                    prev_frame_fp = fp
                    prev_frame_digest = digest
                elif all(c.verb == "say" for c in commands if c.ok):
                    pass  # say-only turn: no capture, does not feed frame streak
                reason = None
                if same_cmd_streak >= no_progress_limit:
                    reason = f"{same_cmd_streak} consecutive identical command turns"
                elif same_frame_streak >= no_progress_limit:
                    reason = f"{same_frame_streak} consecutive turns with an unchanged screen"
                    if change_fraction is not None:
                        reason += f" (change={change_fraction:.4f} <= {FRAME_UNCHANGED_THRESHOLD})"
                if reason:
                    result.stopped = "no_progress"
                    result.summary = f"no progress: {reason}"
                    record({"turn": n, "kind": "stopped", "reason": "no_progress", "detail": result.summary})
                    return result
                warn = None
                if same_cmd_streak == 2:
                    unchanged_note = (
                        "the screen did not change"
                        if frame_unchanged
                        else "the screen changed, so this may be intentional"
                    )
                    warn = (
                        "Warning: you just sent the same command(s) twice in a row "
                        f"and {unchanged_note}. Choose a different action or finish "
                        "honestly instead of repeating it."
                    )
                elif same_frame_streak == 2:
                    warn = (
                        "Warning: the screen has not visibly changed for two turns "
                        f"(change={change_fraction:.4f}). Choose a different action "
                        "or finish honestly instead of repeating yourself."
                        if change_fraction is not None
                        else "Warning: the screen has not visibly changed for two "
                        "turns. Choose a different action or finish honestly."
                    )
                if warn:
                    turn.observations.append(warn)
                    record({"turn": n, "kind": "warning", "text": warn})
                    if results:
                        obs, png0 = results[-1]
                        results[-1] = (f"{obs}\n{warn}", png0)

            messages.append({"role": "assistant", "content": reply})
            if capture is None:
                messages.append(
                    {"role": "user", "content": "Result:\n" + "\n".join(turn.observations)}
                )
            else:
                for obs, png in results:
                    content: list[dict] = [{"type": "text", "text": f"Result:\n{obs}"}]
                    if png is not None:
                        content.append(
                            {
                                "type": "text",
                                "text": "This is what the screen looks like after the tool was executed.",
                            }
                        )
                        content.append(image_part(png))
                    messages.append({"role": "user", "content": content})
    finally:
        if trace:
            trace.close()
    return result
