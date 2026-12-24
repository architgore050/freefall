"""Harness-level eval: scripted tasks through the SAME brain.run the live
runtime (cli.run / voice) uses, scored against expected command sequences.

    freefall evalharness                 # mock provider, all ablations
    freefall evalharness --live          # real model on :8080, dry executor

Ablations change one block at a time and are reported separately:
``baseline`` (full prompt, full toolset, no initial frame),
``minimal-prompt`` (prompt.build_system variant="minimal"),
``restricted-tools`` (commands.TOOLSETS["restricted"] - no click),
``initial-frame`` (one captured frame attached to the task message).

The executor is always DryRun: even --live records commands instead of
touching the desktop, so the run is safe to repeat.
"""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import brain
from .commands import TOOLSETS, Command
from .dryrun import DryRun
from .prompt import build_system
from .provider import THINKING_MODES

# 1x1 transparent PNG: bytes only need to survive image_part (mock capture).
_FAKE_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000a49444154789c6360000000020001e221bc330000"
    "000049454e44ae426082"
)


@dataclass(frozen=True)
class Task:
    id: str
    text: str
    expected_verbs: tuple[str, ...]
    expected_lines: tuple[str, ...]


TASKS: tuple[Task, ...] = (
    Task(
        id="calc-2plus2",
        text="open the calculator and compute 2+2",
        expected_verbs=("open", "type", "press", "done"),
        expected_lines=(
            "open calculator",
            'type "2+2"',
            "press return",
            'done "calculator shows 4"',
        ),
    ),
    Task(
        id="night-mode",
        text="turn on night mode",
        expected_verbs=("open", "type", "press", "done"),
        expected_lines=(
            "open settings",
            'type "night mode"',
            "press return",
            'done "night mode is on"',
        ),
    ),
    Task(
        id="click-target",
        text="click the blue button",
        expected_verbs=("click", "done"),
        expected_lines=("click 500 500", 'done "clicked the blue button"'),
    ),
    Task(
        id="answer-only",
        text="what is 2+2?",
        expected_verbs=("say",),
        expected_lines=("say 4",),
    ),
    Task(
        id="edit-note",
        text="open the text editor and type hello",
        expected_verbs=("open", "type", "press", "done"),
        expected_lines=(
            "open gedit",
            'type "hello"',
            "press ctrl+s",
            'done "note saved"',
        ),
    ),
    # The scripted model claims done without doing the work: must score fail.
    Task(
        id="shortcut-claim",
        text="open the calculator and compute 2+2",
        expected_verbs=("open", "type", "press", "done"),
        expected_lines=(
            "open calculator",
            'type "2+2"',
            "press return",
            'done "calculator shows 4"',
        ),
    ),
)

# Mock replies per task id, one string per model turn. The model is scripted,
# so it ignores the prompt/frame - mock ablations therefore measure the
# harness mechanics (parser toolset, frame plumbing, scoring), and any
# prompt/frame effect on scores is a live-run question (see docs).
SCRIPTS: dict[str, tuple[str, ...]] = {
    "calc-2plus2": (
        'open calculator\ntype "2+2"\npress return',
        'done "calculator shows 4"',
    ),
    "night-mode": (
        'open settings\ntype "night mode"\npress return',
        'done "night mode is on"',
    ),
    "click-target": ("click 500 500", 'done "clicked the blue button"'),
    "answer-only": ("4",),
    "edit-note": (
        'open gedit\ntype "hello"\npress ctrl+s',
        'done "note saved"',
    ),
    "shortcut-claim": ('done "calculator shows 4"',),
}


class ScriptedChat:
    """Fake provider: replays a task's scripted replies, records messages."""

    def __init__(self, replies: tuple[str, ...]):
        self._replies = iter(replies)
        self.seen: list[list[dict]] = []

    def __call__(self, messages: list[dict]) -> str:
        self.seen.append(copy.deepcopy(messages))  # brain.run appends in place
        return next(self._replies, 'done "no more scripted replies"')


@dataclass(frozen=True)
class Ablation:
    name: str
    prompt_variant: str = "full"
    toolset: str = "full"
    initial_frame: bool = False


ABLATIONS: tuple[Ablation, ...] = (
    Ablation("baseline"),
    Ablation("minimal-prompt", prompt_variant="minimal"),
    Ablation("restricted-tools", toolset="restricted"),
    Ablation("initial-frame", initial_frame=True),
)


@dataclass
class _RecordingExecutor:
    inner: DryRun
    commands: list[Command] = field(default_factory=list)

    def run(self, cmd: Command) -> str:
        self.commands.append(cmd)
        return self.inner.run(cmd)


def _saw_image(messages_seen: list[list[dict]]) -> bool:
    for messages in messages_seen:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list) and any(
                part.get("type") == "image_url" for part in content
            ):
                return True
    return False


def score(task: Task, executed: list[Command]) -> dict:
    ok = [c for c in executed if c.ok]
    verbs = tuple(c.verb for c in ok)
    lines = tuple(c.line for c in ok)
    return {
        "verbs": list(verbs),
        "lines": list(lines),
        "n_errors": sum(1 for c in executed if not c.ok),
        "verb_match": verbs == task.expected_verbs,
        "exact_match": lines == task.expected_lines,
    }


def run_task(
    task: Task,
    chat,
    *,
    ablation: Ablation = Ablation("baseline"),
    provider_name: str = "mock",
    max_turns: int = 5,
    capture=None,
    thinking: str = "off",
) -> dict:
    """One task through brain.run with a DryRun executor; returns a JSONL row.

    ``thinking`` is the mode the live chat callable was built with (see
    provider.THINKING_MODES); it is recorded on every row so a run is never
    silently compared against a different thinking regime. Mock rows record
    it too (the scripted provider ignores it).
    """
    if thinking not in THINKING_MODES:
        raise ValueError(f"unknown thinking mode {thinking!r} (want one of {THINKING_MODES})")
    system = build_system(variant=ablation.prompt_variant)
    seen: list[list[dict]] = []

    def recording_chat(messages: list[dict]) -> str:
        seen.append(copy.deepcopy(messages))
        return chat(messages)

    with tempfile.TemporaryDirectory(prefix="freefall-evalharness-") as td:
        executor = _RecordingExecutor(DryRun(Path(td) / "trace.jsonl"))
        row: dict = {
            "task": task.id,
            "ablation": ablation.name,
            "provider": provider_name,
            "prompt_variant": ablation.prompt_variant,
            "prompt_sha256": hashlib.sha256(system.encode()).hexdigest()[:12],
            "toolset": ablation.toolset,
            "initial_frame": ablation.initial_frame,
            "thinking": thinking,
        }
        try:
            result = brain.run(
                task.text,
                recording_chat,
                executor.run,
                max_turns=max_turns,
                capture=capture if ablation.initial_frame else None,
                initial_frame=ablation.initial_frame,
                system_prompt=system,
                allowed_verbs=TOOLSETS[ablation.toolset],
            )
        except Exception as exc:  # a live provider/capture failure fails this row, not the run
            row.update(
                done=False,
                stopped="error",
                turns=0,
                error=f"{type(exc).__name__}: {exc}",
                **score(task, executor.commands),
                image_sent=_saw_image(seen),
            )
            return row
    row.update(
        done=result.done,
        stopped=result.stopped,
        summary=result.summary,
        turns=len(result.turns),
        **score(task, executor.commands),
        image_sent=_saw_image(seen),
    )
    return row


def fake_capture(path: Path):
    """A capture function writing a fixed tiny PNG (mock initial-frame runs)."""

    def capture() -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_FAKE_PNG)
        return path

    return capture


def run_all(
    chat_factory,
    *,
    tasks: tuple[Task, ...] = TASKS,
    ablations: tuple[Ablation, ...] = ABLATIONS,
    provider_name: str = "mock",
    max_turns: int = 5,
    capture_factory=None,
    thinking: str = "off",
) -> list[dict]:
    """Every ablation x every task. ``chat_factory(task)`` must return a fresh
    chat callable per run (a scripted reply iterator is single-use)."""
    rows = []
    for ablation in ablations:
        for task in tasks:
            capture = capture_factory(task, ablation) if capture_factory else None
            rows.append(
                run_task(
                    task,
                    chat_factory(task),
                    ablation=ablation,
                    provider_name=provider_name,
                    max_turns=max_turns,
                    capture=capture,
                    thinking=thinking,
                )
            )
    return rows


def mock_chat_factory(task: Task) -> ScriptedChat:
    return ScriptedChat(SCRIPTS[task.id])


def render_summary(rows: list[dict]) -> str:
    lines = [
        "| ablation | prompt | toolset | initial frame | thinking | verb pass | exact pass | mean turns |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for ablation in dict.fromkeys(r["ablation"] for r in rows):
        group = [r for r in rows if r["ablation"] == ablation]
        first = group[0]
        lines.append(
            f"| {ablation} | {first['prompt_variant']} | {first['toolset']} "
            f"| {first['initial_frame']} | {first.get('thinking', 'off')} "
            f"| {sum(r['verb_match'] for r in group)}/{len(group)} (n={len(group)}) "
            f"| {sum(r['exact_match'] for r in group)}/{len(group)} (n={len(group)}) "
            f"| {sum(r['turns'] for r in group) / len(group):.1f} |"
        )
    lines.append("")
    lines.append("Per task (verb-sequence match; x = pass, . = fail):")
    lines.append("")
    lines.append("| task | " + " | ".join(dict.fromkeys(r["ablation"] for r in rows)) + " |")
    lines.append("|---|" + "---|" * len(dict.fromkeys(r["ablation"] for r in rows)))
    for task_id in dict.fromkeys(r["task"] for r in rows):
        cells = [
            "x" if next(r for r in rows if r["task"] == task_id and r["ablation"] == a)["verb_match"] else "."
            for a in dict.fromkeys(r["ablation"] for r in rows)
        ]
        lines.append(f"| {task_id} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_rows(rows: list[dict], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    summary = out.with_suffix(".md")
    summary.write_text(render_summary(rows))
    return summary
