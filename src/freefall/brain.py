"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .commands import Command, parse
from .prompt import SYSTEM, task_message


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
) -> BrainResult:
    """Drive one task. ``chat(messages)`` returns the model reply text."""
    messages = [
        {"role": "system", "content": SYSTEM},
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
        for n in range(1, max_turns + 1):
            t0 = time.time()
            reply = chat(messages)
            record({"t": t0, "turn": n, "kind": "reply", "text": reply})

            turn = Turn(n=n, reply=reply)
            turns.append(turn)
            commands = parse(reply)
            turn.commands = commands

            if not commands:
                obs = "ERROR: no command lines in your reply. Reply with command lines only."
                turn.observations.append(obs)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                record({"turn": n, "kind": "observation", "text": obs})
                continue

            for cmd in commands:
                obs = execute(cmd)
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if cmd.ok and cmd.verb == "done":
                    result.done = True
                    result.summary = cmd.args["text"]
                    result.stopped = "done"
                    return result

            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": "Result:\n" + "\n".join(turn.observations)})
    finally:
        if trace:
            trace.close()
    return result
