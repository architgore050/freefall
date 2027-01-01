"""Harness-level eval: scripted tasks through the SAME brain.run the live
runtime (cli.run / voice) uses, scored against expected command sequences.

    freefall evalharness                 # mock provider, all ablations
    freefall evalharness --live          # real model on :8080, dry executor

Ablations change one block at a time and are reported separately:
``baseline`` (full prompt, full toolset, no initial frame),
``minimal-prompt`` (dev-side MINIMAL_PROMPT below — the product has ONE
central prompt; this ablation exists only to measure prompt contribution),
``restricted-tools`` (commands.TOOLSETS["restricted"] - no click),
``initial-frame`` (one captured frame attached to the task message;
with capture present the default post-action mode is one frame per
turn - see ``Ablation.per_action_frames``).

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
from .computer import OSWorldCaptureError, OSWorldExecutor, _norm_screen_size  # noqa: F401 - re-exported (moved to computer.py)
from .dryrun import DryRun
from .prompt import NUMBER_FIRST_RULES, PER_TURN_RULES, VIDEO_FRAMES_RULES, build_system, grid_rules
from .provider import THINKING_MODES

# Dev-side ablation prompt ONLY (not a product variant): the tool ships ONE
# central prompt (prompt.SYSTEM); this stripped prompt exists so evals can
# measure how much the full prompt contributes. Moved here from prompt.py
# in the single-prompt consolidation (2026-12-28).
MINIMAL_PROMPT = """\
You are Freefall, a Linux desktop agent. Reply with command lines only.
Commands: click X Y, type "text", press KEY, open APP, wait [SECONDS], say TEXT, done SUMMARY.
"""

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
    # HI-15/MD-35 (assumed): only answer-only declares prose-as-answer;
    # every other task is action-required in brain.run.
    answer_allowed: bool = False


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
        answer_allowed=True,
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
    # HI-16 + snapshot-per-turn: `initial_frame` (frame with the task) is
    # independent of the post-action mode, but `per_action_frames` now
    # reads True=per-action / False=per-turn (one frame after each turn's
    # last ok action) whenever a capture is passed to brain.run - it no
    # longer means "no post-action frames at all". The historical
    # `initial-frame` confound (one shared capture enabling post-action
    # frames as a side effect) therefore persists in per-turn form:
    # that ablation captures initial + one frame per turn. No capture is
    # passed at all unless needs_capture, so baseline stays frameless.
    # `batch_capture` is the deprecated per-turn alias (also gates capture).
    initial_frame: bool = False
    per_action_frames: bool = False
    batch_capture: bool = False
    video_frames: bool = False

    @property
    def needs_capture(self) -> bool:
        return self.initial_frame or self.per_action_frames or self.batch_capture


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


def run_osworld_task(task_text, chat, executor: OSWorldExecutor, *, max_turns=20, **brain_kwargs):
    """One OSWorld task through ``brain.run`` with the VM executor.

    Live prompt, initial frame, and (by default) one frame after each
    turn's last action — pass ``per_action_frames=True`` for a fresh
    frame after every command. Same observation wiring as a real
    ``--live`` run, against the VM.
    Returns the ``brain.BrainResult``; scoring is the caller's job
    (``DesktopEnv.evaluate()``), never ``result.done`` alone.
    """
    return brain.run(
        task_text,
        chat,
        executor.run,
        max_turns=max_turns,
        capture=executor.capture,
        initial_frame=True,
        live=True,
        **brain_kwargs,
    )


def run_osworld_env_task(env, task_config, chat, frames_dir, *, max_turns=20, **brain_kwargs):
    """Reset an OSWorld ``DesktopEnv``, drive one task through the harness,
    then score with the env's own evaluator (independent predicate).

    ``env`` is duck-typed: ``reset(task_config)``, ``controller`` (the
    ``OSWorldExecutor`` controller contract), ``vm_screen_size`` and
    ``evaluate() -> float``. Actions go straight to the controller, so
    ``env.action_history`` is not populated; tasks whose evaluator reads
    action history (e.g. the infeasible guard) must be excluded by the
    caller. The returned row keeps the model's ``done`` claim and the
    env score side by side — harness score vs claimed done is the point.

    Raises whatever ``reset``/``evaluate`` raise; the caller records infra
    failures per task instead of aborting the batch.
    """
    env.reset(task_config)
    try:
        size = _norm_screen_size(env.vm_screen_size)
    except Exception:
        size = None  # executor queries the controller lazily (existing behaviour)
    executor = OSWorldExecutor(env.controller, Path(frames_dir), size)
    result = run_osworld_task(
        task_config["instruction"], chat, executor, max_turns=max_turns, **brain_kwargs
    )
    return {
        "task_id": task_config.get("id"),
        "instruction": task_config["instruction"],
        "done_claimed": result.done_claimed,
        "stopped": result.stopped,
        "summary": result.summary,
        "turns": len(result.turns),
        "score": float(env.evaluate()),
        "commands": [c.line for turn in result.turns for c in turn.commands],
    }


def _saw_image(messages_seen: list[list[dict]]) -> bool:
    for messages in messages_seen:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list) and any(
                part.get("type") in ("image_url", "video_url") for part in content
            ):
                return True
    return False


def _saw_video(messages_seen: list[list[dict]]) -> bool:
    for messages in messages_seen:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list) and any(
                part.get("type") == "video_url" for part in content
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
    tool_state: dict | None = None,
    summarize=None,
    cycle_memory: bool = True,
    numbers_first_prompt: bool = False,  # overfit-audit 2026-12-30: fitted-to-bench, opt-in
    batch_capture: bool = False,
    per_action_frames: bool | None = None,
    video_frames: bool = False,
    grid_step: int | None = None,
    stuck_rescue: bool = False,
    latency_path: Path | None = None,
    latency_header: dict | None = None,
    context_tokens: int = 57_344,
    planned_max_tokens: int = 0,
    token_counter=None,
    model: str = "",
) -> dict:
    """One task through brain.run with a DryRun executor; returns a JSONL row.

    ``thinking`` is the mode the live chat callable was built with (see
    provider.THINKING_MODES); it is recorded on every row so a run is never
    silently compared against a different thinking regime. Mock rows record
    it too (the scripted provider ignores it). The REPEAT-EXP-2 combo flags
    (cycle-memory / numbers-first) pass through to brain.run the same way
    cli run+voice pass them, and are recorded per row for the same reason;
    note a capturing ablation feeds cycle-memory the per-turn last frame
    (or per-action frames when that opt-in is on). (Settle-until-stable
    was removed; see brain.SETTLE_S.)
    """
    if thinking not in THINKING_MODES:
        raise ValueError(f"unknown thinking mode {thinking!r} (want one of {THINKING_MODES})")
    if tool_state is not None:
        system = build_system(variant="tools")
    elif ablation.prompt_variant == "minimal":
        system = MINIMAL_PROMPT  # dev-side ablation only (see module docstring)
    else:
        system = build_system()
    if tool_state is not None:
        tool_state["allowed"] = TOOLSETS[ablation.toolset]
    batch_capture = bool(batch_capture or ablation.batch_capture)
    video_frames = bool(video_frames or ablation.video_frames)
    _eff_per_action = ablation.per_action_frames if per_action_frames is None else bool(per_action_frames)
    _needs_capture = ablation.initial_frame or _eff_per_action or ablation.batch_capture
    _brain_capture = capture if _needs_capture else None
    _eff_per_turn = _brain_capture is not None and not _eff_per_action and not video_frames
    # brain.run appends NUMBER_FIRST_RULES to whatever system_prompt it is
    # handed; the row sha must describe the prompt actually sent.
    effective_system = f"{system}\n{NUMBER_FIRST_RULES}\n" if numbers_first_prompt else system
    # Mirror brain.run: PER_TURN_RULES (after numbers-first) when a
    # per-turn capture will be sent or the deprecated alias is on.
    if (batch_capture or _eff_per_turn) and not video_frames:
        effective_system = f"{effective_system}\n{PER_TURN_RULES}\n"
    if video_frames:  # brain.run appends VIDEO_FRAMES_RULES after batch rules
        effective_system = f"{effective_system}\n{VIDEO_FRAMES_RULES}\n"
    if grid_step is not None:
        effective_system = f"{effective_system}\n{grid_rules(grid_step)}\n"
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
            "prompt_sha256": hashlib.sha256(effective_system.encode()).hexdigest()[:12],
            "toolset": ablation.toolset,
            "initial_frame": ablation.initial_frame,
            "per_action_frames": _eff_per_action,
            "per_turn_frames": _eff_per_turn,
            "thinking": thinking,
            "tools": tool_state is not None,
            "batch_capture": batch_capture,
            "video_frames": video_frames,
            "cycle_memory": cycle_memory,
            "numbers_first_prompt": numbers_first_prompt,
            "stuck_rescue": stuck_rescue,
            "grid_step": grid_step,
            "context_tokens": context_tokens,
            "planned_max_tokens": planned_max_tokens,
        }
        try:
            result = brain.run(
                task.text,
                recording_chat,
                executor.run,
                max_turns=max_turns,
                capture=_brain_capture,
                latency_path=latency_path,
                latency_header=latency_header,
                # Explicit booleans: False with capture present now means
                # per-turn (one frame per turn), True means per-action.
                # No capture is passed unless _needs_capture (baseline).
                initial_frame=ablation.initial_frame,
                per_action_frames=_eff_per_action,
                system_prompt=system,
                allowed_verbs=TOOLSETS[ablation.toolset],
                answer_allowed=task.answer_allowed,
                summarize=summarize,
                cycle_memory=cycle_memory,
                numbers_first_prompt=numbers_first_prompt,
                batch_capture=batch_capture,
                video_frames=video_frames,
                stuck_rescue=stuck_rescue,
                grid_step=grid_step,
                context_tokens=context_tokens,
                planned_max_tokens=planned_max_tokens,
                token_counter=token_counter,
                model=model,
            )
        except Exception as exc:  # a live provider/capture failure fails this row, not the run
            row.update(
                done=False,
                done_claimed=False,
                stopped="error",
                turns=0,
                error=f"{type(exc).__name__}: {exc}",
                **score(task, executor.commands),
                image_sent=_saw_image(seen),
                video_sent=_saw_video(seen),
            )
            return row
    row.update(
        done=result.done,  # verified only (HI-09); a bare claim is done_claimed
        done_claimed=result.done_claimed,
        stopped=result.stopped,
        summary=result.summary,
        turns=len(result.turns),
        **score(task, executor.commands),
        image_sent=_saw_image(seen),
        video_sent=_saw_video(seen),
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
    tool_state: dict | None = None,
    summarize=None,
    cycle_memory: bool = True,
    numbers_first_prompt: bool = False,  # overfit-audit 2026-12-30: fitted-to-bench, opt-in
    batch_capture: bool = False,
    per_action_frames: bool | None = None,
    video_frames: bool = False,
    grid_step: int | None = None,
    stuck_rescue: bool = False,
    latency_path: Path | None = None,
    latency_header: dict | None = None,
    context_tokens: int = 57_344,
    planned_max_tokens: int = 0,
    token_counter=None,
    model: str = "",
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
                    tool_state=tool_state,
                    summarize=summarize,
                    cycle_memory=cycle_memory,
                    numbers_first_prompt=numbers_first_prompt,
                    batch_capture=batch_capture,
                    per_action_frames=per_action_frames,
                    video_frames=video_frames,
                    stuck_rescue=stuck_rescue,
                    grid_step=grid_step,
                    latency_path=latency_path,
                    latency_header=latency_header,
                    context_tokens=context_tokens,
                    planned_max_tokens=planned_max_tokens,
                    token_counter=token_counter,
                    model=model,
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
