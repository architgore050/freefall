"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from .commands import VERBS, Command, parse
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
    # HI-09 (Audit A narrowing, assumed MD-19/MD-20): ``done`` is True only
    # for a verified done (a caller ``done_check`` passed) or an
    # answer-allowed prose answer. A model's bare ``done`` claim is
    # ``done_claimed`` with ``done`` False and stopped="done_unverified" -
    # never silent success.
    done: bool
    summary: str | None
    turns: list[Turn]
    stopped: str  # "done" | "done_unverified" | "answer" | "budget" | "wall_time" | "no_progress" | "prose_budget"
    verified: bool = False  # a caller-supplied done_check passed
    done_claimed: bool = False  # the model sent a done that was accepted (claimed, verified or not)


_ACK_WORDS = ("error", "fail", "could not", "unable", "not executed", "cannot")


def _is_error_observation(cmd: Command, obs: str) -> bool:
    """Mechanical error test over an executed command's observation: the
    structured ``ERROR:`` / ``[error: ...]`` suffixes executors emit, a parse
    error, or Live's ``cannot open ...`` line (which carries no suffix yet)."""
    return (
        cmd.error is not None
        or "ERROR:" in obs
        or "[error:" in obs
        or obs.startswith("cannot open")
    )


def _acknowledges_error(summary: str, verb: str | None) -> bool:
    """True when a done summary itself says the failed step went wrong."""
    s = summary.lower()
    if verb and verb in s:
        return True
    return any(word in s for word in _ACK_WORDS)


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
    answer_allowed: bool = False,
    prose_budget: int = 2,
    done_check: Callable[[str, list[Turn]], bool] | None = None,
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
    the previous turn (0 disables). Both stops are recorded in the trace.
    A turn containing an ok ``wait`` resets both streaks instead (HI-01,
    Audit A): waiting during a legit load produces unchanged frames by
    design, and repeated ``wait`` lines must not trip the breaker.

    Trust rules (HI-09/HI-15; assumed MD-19/20/34/35 per the final report):
    a ``done`` claim is verified only when the caller-supplied ``done_check``
    (summary, turns) passes - otherwise it stops ``done_unverified`` with
    ``done`` False. A ``done`` sent while an executed command's ERROR is
    still pending (no successful action since) and unacknowledged in the
    summary is refused once with feedback, exempt from the identical-command
    streak; a second attempt is accepted unverified. Prose handling is
    per-line: a rejected known verb is a named error, never synthesised
    speech; pure prose is an answer only when the caller declared
    ``answer_allowed`` (voice/Q&A), otherwise it spends ``prose_budget``
    retries before a visible ``stopped="prose_budget"``.
    """
    if max_wall_time_s is not None and max_wall_time_s < 0:
        raise ValueError(f"max_wall_time_s must be >= 0, got {max_wall_time_s}")
    if no_progress_limit < 0:
        raise ValueError(f"no_progress_limit must be >= 0, got {no_progress_limit}")
    if prose_budget < 0:
        raise ValueError(f"prose_budget must be >= 0, got {prose_budget}")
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
    prev_frame_hash: str | None = None
    same_frame_streak = 0
    prose_streak = 0  # consecutive turns with no executable command (HI-15)
    pending_error: str | None = None  # latest ERROR obs no successful action has followed
    pending_error_verb: str | None = None
    refused_done_for: str | None = None  # pending_error text the one done refusal was spent on
    actions_ok = 0  # successful executed actions (say/done excluded)

    def spend_prose_turn(turn_n: int) -> bool:
        """Count one non-action turn; True when the prose budget is spent."""
        nonlocal prose_streak
        prose_streak += 1
        if prose_streak <= prose_budget:
            return False
        result.stopped = "prose_budget"
        result.summary = (
            f"prose budget exhausted ({prose_budget} retries): "
            "model replied without an executable command"
        )
        record({"turn": turn_n, "kind": "stopped", "reason": "prose_budget", "detail": result.summary})
        return True

    def frame_hash(png: Path) -> str:
        return hashlib.sha256(Path(png).read_bytes()).hexdigest()

    try:
        if initial_frame:
            if capture is None:
                raise ValueError("initial_frame needs a capture function")
            png = capture()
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

            if commands and not any(c.ok for c in commands):
                # HI-15, per-line (Audit A): a turn with no executable command
                # is never wholesale an answer. A rejected *known* verb (incl.
                # toolset-rejected, e.g. click under restricted tools, and
                # prose lines that merely start with a verb word) is a named
                # error - never synthesised speech. Pure unknown prose is an
                # answer only for caller-declared answer-allowed runs (voice
                # Q&A, evalharness answer-only); on action tasks it spends
                # the prose budget, then stops visibly (assumed MD-34/35).
                if any(c.verb in VERBS for c in commands):
                    for cmd in commands:
                        obs = execute(cmd)  # executors refuse errored cmds untouched
                        turn.observations.append(obs)
                        record({"turn": n, "kind": "observation", "text": obs})
                        if _is_error_observation(cmd, obs):
                            pending_error, pending_error_verb = obs, cmd.verb
                    feedback = (
                        "ERROR: rejected command(s) were not executed and are never "
                        "spoken as an answer. Reply with corrected command lines only."
                    )
                    turn.observations.append(feedback)
                    record({"turn": n, "kind": "observation", "text": feedback})
                    if spend_prose_turn(n):
                        return result
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": "Result:\n" + "\n".join(turn.observations)})
                    continue
                if answer_allowed:
                    # The reply is the answer (user decision, 2026-12-23).
                    # Speak/print it through the normal say path.
                    answer = reply.strip()
                    obs = execute(Command(verb="say", line=f"say {answer}", args={"text": answer}))
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    result.done = True
                    result.summary = answer
                    result.stopped = "answer"
                    return result
                obs = (
                    "ERROR: prose is not an action and does not finish this task. "
                    "Reply with command lines only."
                )
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if spend_prose_turn(n):
                    return result
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                continue
            prose_streak = 0  # an executable turn resets the prose budget

            if not commands:
                obs = "ERROR: no command lines in your reply. Reply with command lines only."
                turn.observations.append(obs)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                record({"turn": n, "kind": "observation", "text": obs})
                continue

            results: list[tuple[str, Path | None]] = []
            refused_done = False
            for cmd in commands:
                if cmd.ok and cmd.verb == "done":
                    # HI-09 mechanical check before the claim is executed or
                    # spoken: refuse once when an executed ERROR is still
                    # pending and the summary does not acknowledge it.
                    done_summary = cmd.args["text"]
                    if (
                        pending_error is not None
                        and refused_done_for != pending_error
                        and not _acknowledges_error(done_summary, pending_error_verb)
                    ):
                        refused_done_for = pending_error
                        obs = (
                            "ERROR: done refused as unverified: a recent command errored "
                            f"and your summary does not acknowledge it ({pending_error}). "
                            "Check the screen, retry the failed step, or send done again "
                            "with a summary that says what actually happened."
                        )
                        turn.observations.append(obs)
                        record({"turn": n, "kind": "observation", "text": obs})
                        record(
                            {
                                "turn": n,
                                "kind": "done_refused",
                                "text": done_summary,
                                "error": pending_error,
                            }
                        )
                        results.append((obs, None))
                        refused_done = True
                        break
                    verified = bool(done_check(done_summary, turns)) if done_check else False
                    obs = execute(cmd)
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    result.done_claimed = True
                    result.summary = done_summary
                    if verified:
                        result.done = True
                        result.verified = True
                        result.stopped = "done"
                    else:
                        result.stopped = "done_unverified"
                        record(
                            {
                                "turn": n,
                                "kind": "done_unverified",
                                "text": done_summary,
                                "pending_error": pending_error,
                                "actions_ok": actions_ok,
                            }
                        )
                    return result
                obs = execute(cmd)
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if _is_error_observation(cmd, obs):
                    pending_error, pending_error_verb = obs, cmd.verb
                elif cmd.ok and cmd.verb not in ("say", "done"):
                    pending_error = pending_error_verb = None
                    actions_ok += 1
                png = None
                if capture is not None and cmd.ok:
                    time.sleep(SETTLE_S)
                    png = capture()
                    record({"turn": n, "kind": "frame", "path": str(png)})
                results.append((obs, png))

            if refused_done:
                # Exempt a refused done from the identical-command streak
                # (Audit A): re-sending done must reach the accept path,
                # not trip no_progress.
                prev_cmd_key = None
                same_cmd_streak = 0

            if no_progress_limit and not refused_done:
                last_png = next((png for _, png in reversed(results) if png is not None), None)
                if any(c.ok and c.verb == "wait" for c in commands):
                    # HI-01: waits reset, not feed, both streaks; the fresh
                    # frame (if any) becomes the new unchanged-frame baseline.
                    same_cmd_streak = 0
                    same_frame_streak = 0
                    prev_cmd_key = None
                    if last_png is not None:
                        prev_frame_hash = frame_hash(last_png)
                else:
                    cmd_key = tuple(c.line for c in commands if c.ok)
                    if cmd_key and cmd_key == prev_cmd_key:
                        same_cmd_streak += 1
                    else:
                        same_cmd_streak = 1 if cmd_key else 0
                    prev_cmd_key = cmd_key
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
    finally:
        if trace:
            trace.close()
    return result
