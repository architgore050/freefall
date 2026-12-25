"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from .commands import Command, parse
from .prompt import SYSTEM, SYSTEM_LIVE, task_message
from .provider import image_part


@runtime_checkable
class Executor(Protocol):
    """Anything that runs one command and answers with an observation line:
    DryRun (records only) and Live (real desktop) both satisfy this."""

    def run(self, cmd: Command) -> str: ...


ChatFn = Callable[[list[dict]], str]

# Wait after an executed command so the desktop applies it and repaints
# before the post-action screenshot is taken.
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
    # "done" | "answer" | "budget" | "wall_time" | "no_progress" | "error"
    # ("error" appears in the terminal trace entry when an exception
    # propagates out of run() instead of a result being returned - HI-20).
    stopped: str


def run(
    task: str,
    chat: Callable[[list[dict]], str],
    execute: Callable[[Command], str],
    *,
    max_turns: int,
    trace_path: Path | None = None,
    capture: Callable[[], Path] | None = None,
    initial_frame: bool | None = None,
    per_action_frames: bool | None = None,
    live: bool = False,
    system_prompt: str | None = None,
    allowed_verbs: tuple[str, ...] | None = None,
    max_wall_time_s: float | None = 600.0,
    no_progress_limit: int = 3,
) -> BrainResult:
    """Drive one task. ``chat(messages)`` returns the model reply text.

    Frames (HI-16): ``initial_frame`` (one frame with the task) and
    ``per_action_frames`` (one fresh frame after each executed command) are
    independent switches. Each defaults to ``None`` = on whenever ``capture``
    is passed; an explicit ``False`` is a legal ablation even with capture.
    Without ``capture`` nothing is sent (the dry-run path). A blind-first-
    click guard applies in live mode only (MD-37): a ``click`` executed
    before any frame was sent is refused and a captured frame is sent back
    instead (DryRun is exempt - it would silently redefine eval tasks).

    ``system_prompt`` overrides the SYSTEM/SYSTEM_LIVE pick (the eval
    harness's prompt ablation); ``allowed_verbs`` restricts the parser's
    toolset. Both default to the historical behavior.

    Breakers (audit F4): the task stops with ``stopped="wall_time"`` once
    ``max_wall_time_s`` elapses (checked before each turn; None/0 disables),
    or with ``stopped="no_progress"`` after ``no_progress_limit`` consecutive
    identical command turns or turns whose captured frame is unchanged from
    the previous turn (0 disables). Both stops are recorded in the trace.

    Traceability (HI-20): a ``header`` entry opens the trace (task + hashes,
    mode, budgets) and exactly one ``terminal`` entry closes it from
    ``finally`` - including ``stopped="error"`` when an exception propagates
    (provider/portal failures today escape ``run``; the terminal entry is
    how they stay distinguishable from a kill). Budget/wall exhaustion sets
    a harness-fixed summary sentence so the stop is user-visible, not only
    in the trace.
    """
    if max_wall_time_s is not None and max_wall_time_s < 0:
        raise ValueError(f"max_wall_time_s must be >= 0, got {max_wall_time_s}")
    if no_progress_limit < 0:
        raise ValueError(f"no_progress_limit must be >= 0, got {no_progress_limit}")
    # HI-16 None-sentinel resolution: None + capture => default-on; an
    # explicit False stays legal as the ablation (never fail loudly on it).
    want_initial = (capture is not None) if initial_frame is None else initial_frame
    want_per_action = (capture is not None) if per_action_frames is None else per_action_frames
    if want_initial and capture is None:
        raise ValueError("initial_frame needs a capture function")
    if want_per_action and capture is None:
        raise ValueError("per_action_frames needs a capture function")
    started = time.monotonic()
    system_text = (
        system_prompt
        if system_prompt is not None
        else SYSTEM_LIVE
        if live
        else SYSTEM
    )
    messages: list[dict] = [
        {"role": "system", "content": system_text},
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
    prev_frame_hash: str | None = None
    same_frame_streak = 0

    def frame_hash(png: Path) -> str:
        return hashlib.sha256(Path(png).read_bytes()).hexdigest()

    error: BaseException | None = None
    sent_frame = False
    try:
        record(
            {
                "kind": "header",
                "task": task,
                "task_sha256": hashlib.sha256(task.encode()).hexdigest(),
                "prompt_sha256": hashlib.sha256(system_text.encode()).hexdigest(),
                "mode": "live" if live else "dry-run",
                "live": live,
                "max_turns": max_turns,
                "max_wall_time_s": max_wall_time_s,
                "no_progress_limit": no_progress_limit,
                "capture": capture is not None,
                "initial_frame": want_initial,
                "per_action_frames": want_per_action,
                "allowed_verbs": list(allowed_verbs) if allowed_verbs is not None else None,
            }
        )
        if want_initial:
            assert capture is not None  # checked above
            png = capture()
            sent_frame = True
            prev_frame_hash = frame_hash(png)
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
                # MD-37 blind-first-click guard, live mode only: never click
                # blind. Refuse, capture a frame, and send it back to look at.
                if live and not sent_frame and cmd.ok and cmd.verb == "click":
                    obs = (
                        "ERROR: blind first click refused - no frame has been "
                        "sent yet. Look at the screen, then click again."
                    )
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    guard_png = None
                    if capture is not None:
                        guard_png = capture()
                        sent_frame = True
                        prev_frame_hash = frame_hash(guard_png)
                        record(
                            {"turn": n, "kind": "frame", "path": str(guard_png),
                             "where": "blind-click-guard"}
                        )
                    results.append((obs, guard_png))
                    continue
                obs = execute(cmd)
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if cmd.ok and cmd.verb == "done":
                    result.done = True
                    result.summary = cmd.args["text"]
                    result.stopped = "done"
                    return result
                png = None
                if want_per_action and cmd.ok:
                    assert capture is not None  # checked above
                    time.sleep(SETTLE_S)
                    png = capture()
                    sent_frame = True
                    record({"turn": n, "kind": "frame", "path": str(png)})
                results.append((obs, png))

            if no_progress_limit:
                cmd_key = tuple(c.line for c in commands if c.ok)
                if cmd_key and cmd_key == prev_cmd_key:
                    same_cmd_streak += 1
                else:
                    same_cmd_streak = 1 if cmd_key else 0
                prev_cmd_key = cmd_key
                last_png = next((png for _, png in reversed(results) if png is not None), None)
                if last_png is not None:
                    digest = frame_hash(last_png)
                    if prev_frame_hash is not None and digest == prev_frame_hash:
                        same_frame_streak += 1
                    else:
                        same_frame_streak = 0
                    prev_frame_hash = digest
                reason = None
                if same_cmd_streak >= no_progress_limit:
                    reason = f"{same_cmd_streak} consecutive identical command turns"
                elif same_frame_streak >= no_progress_limit:
                    reason = f"{same_frame_streak} consecutive turns with an unchanged screen"
                if reason:
                    result.stopped = "no_progress"
                    result.summary = f"no progress: {reason}"
                    record({"turn": n, "kind": "stopped", "reason": "no_progress", "detail": result.summary})
                    return result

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
    except BaseException as exc:  # HI-20: terminal entry must name the failure
        error = exc
        raise
    finally:
        if error is not None:
            result.stopped = "error"
            result.summary = f"{type(error).__name__}: {error}"
        elif result.stopped == "budget" and not result.summary:
            # Honest budget-end summary (surfaced by CLI, not trace-only).
            result.summary = f"turn budget {max_turns} exhausted without done"
        if trace:
            record(
                {
                    "kind": "terminal",
                    "stopped": result.stopped,
                    "done": result.done,
                    "summary": result.summary,
                    "turns": len(turns),
                    "commands": sum(len(t.commands) for t in turns),
                    "parse_errors": sum(
                        1 for t in turns for c in t.commands if not c.ok
                    ),
                    "observation_errors": sum(
                        1 for t in turns for o in t.observations if "ERROR" in o
                    ),
                    "same_cmd_streak": same_cmd_streak,
                    "same_frame_streak": same_frame_streak,
                    "elapsed_s": round(time.monotonic() - started, 3),
                    "max_turns": max_turns,
                    "max_wall_time_s": max_wall_time_s,
                    "error": f"{type(error).__name__}: {error}" if error is not None else None,
                }
            )
            trace.close()
    return result
