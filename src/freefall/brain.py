"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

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
    stopped: str  # "done" | "budget"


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
) -> BrainResult:
    """Drive one task. ``chat(messages)`` returns the model reply text.

    With ``capture`` every executed command is followed by one fresh frame
    attached to the tool result; ``initial_frame`` sends one frame with the
    task itself. Without ``capture`` nothing changes (the dry-run path).
    ``system_prompt`` overrides the SYSTEM/SYSTEM_LIVE pick (the eval
    harness's prompt ablation); ``allowed_verbs`` restricts the parser's
    toolset. Both default to the historical behavior.
    """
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
    try:
        if initial_frame:
            if capture is None:
                raise ValueError("initial_frame needs a capture function")
            png = capture()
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
                if capture is not None and cmd.ok:
                    time.sleep(SETTLE_S)
                    png = capture()
                    record({"turn": n, "kind": "frame", "path": str(png)})
                results.append((obs, png))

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
