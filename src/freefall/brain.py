"""The loop: task -> model -> commands -> observations -> ... -> done."""

from __future__ import annotations

import hashlib
import inspect
import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable

from .commands import VERBS, Command, command_from_tool_call, parse
from .framediff import (
    FRAME_UNCHANGED_THRESHOLD,
    FrameFingerprint,
    frame_change_fraction,
    frame_fingerprint,
)
from .prompt import (
    NUMBER_FIRST_RULES,
    PER_TURN_RULES,
    SHORT_COMMAND_RULES,
    TRAVERSAL_RULES,
    VIDEO_FRAMES_RULES,
    build_system,
    grid_rules,
    task_message,
)
from .provider import VideoEncodeError, image_part, image_token_charge, video_part


@runtime_checkable
class Executor(Protocol):
    """Anything that runs one command and answers with an observation line:
    DryRun (records only) and Live (real desktop) both satisfy this."""

    def run(self, cmd: Command) -> str: ...


ChatFn = Callable[[list[dict]], str]

# Wait after an executed command so the desktop applies it and repaints
# before the post-action screenshot is taken. Fixed settle only: the
# settle-until-stable poll was REMOVED (docs/report-inputs/frame-matching.md
# - no pixel-only rule generalizes: a settled VM desktop (gradient 1.81)
# is "flatter" than a loading skeleton (2.09), video defeats every quiet
# rule, and slow-progress increments are sub-threshold per poll). Waiting
# for loads is the model's `wait` verb, which can see the frame.
# `say` skips the settle+capture entirely (screen-neutral). Default
# capture is ONE snapshot per turn (after the turn's last ok action,
# settle once); per-action capture is opt-in (see run()).
SETTLE_S = 0.5
# IMPROVE-A stuck-rescue (default off): when the no-progress breaker would
# stop the run, this many rescues per run instead reset the streaks and feed
# back an ERROR observation ("you sent X three times; do the next step of
# your plan with a different action, or finish honestly") with the current
# frame. Evidence: the 2nd-repeat warning was ignored in all three
# identical-command failures of the 2026-12-30 OSWorld-through-harness
# batch (writer click x3, calc ctrl+z x3, chrome-grid click x3), while the
# alt+tab ERROR refusal in run 20261226T161420 changed strategy next turn.
STUCK_RESCUE_MAX = 2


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
    # "done" | "done_unverified" | "answer" | "budget" | "wall_time" |
    # "no_progress" | "prose_budget" | "context" | "error" ("error" only in the HI-20
    # terminal trace entry when an exception propagates out of run()).
    stopped: str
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


# --- context compaction (user, 2026-12-26: must-have for long tasks) --------
# Append-only history fills a 56K window in ~30-50 framed turns. In computer
# use the screen frames ARE the main information, so compaction must never
# just drop them blind: SUMMARIZE-THEN-DROP - one model call (the caller's
# ``summarize`` callable) condenses the segment about to be dropped, frames
# included, into a text summary of task progress + every important visible
# fact; the summary is inserted as a marked user message and only then are
# those turns/frames removed. The last K turns stay verbatim with frames.
# If the summary call is unavailable or fails, fall back to the v1 drop
# behavior (strip old images, then drop middle turns) traced as
# "summary_failed_fallback_drop"; if even summary+tail cannot fit, drop
# middle turns after summarization as a last resort (also traced).
#
# Trigger (redesigned 2026-12-26 after run 20261226T161420 died at turn ~26
# with "request (58003 tokens) exceeds the available context size (57344)",
# and headroom-fixed after that run's post-mortem: prompt 30,357 +
# max_tokens 32,768 > 57,344 ctx was already invalid while prompt alone
# never reached the 40,000 trigger - the trigger must include the PLANNED
# reply size, not just the prompt plus a turn margin):
# the old trigger compared an ESTIMATE (chars/4 + 1200/image) against 40000
# and never fired, because real mmproj image tokens run ~2x the estimate.
# Estimates are not acceptable for a hard limit. Borrowed from OpenCode
# (https://opencode.ai/docs/compaction and sst/opencode session/overflow.ts:
# trigger on the last assistant turn's ACTUAL server-reported usage vs
# usable = limit - reserved buffer, prune old tool outputs first, then
# summarise keeping a recent tail, one-shot overflow recovery): we trigger
# on the latest server-reported prompt_tokens plus a margin for the next
# turn, and stop honestly (stopped="context") instead of dying on an
# HTTP 400 when even the minimal history cannot fit. The estimate remains
# only as a fallback for chat functions that report no usage (tests, mocks)
# and as the scaling ruler for predicting post-compaction size.

# LEGACY constant (pre-tokenizer-exact): the old flat 1200/image estimate
# undercounted real charges ~2-3x and caused the 161420 death; kept only
# as the name older tests/docs reference. Live estimates charge images
# from the shared config (provider.image_token_charge: profile+size
# aware, ~/projects/ai-stack/config/inference-tokens.yaml).
IMAGE_TOKEN_ESTIMATE = 1200
# VIDEO-FRAMES (--video-frames, measured 2026-12-31 on Basalt Agent-Venus,
# docs/report-inputs/video-frames.md): the server samples 2 fps and reads
# each PAIR of sampled frames as one picture, so a video part costs about
# one image per frame pair (640x360: 686 tok/6-frame clip; 1920x1080:
# 6146 tok/6-frame clip, vs ~2042/image at 1080p). The estimate ruler
# therefore charges one image charge per pair of the part's max_frames
# (the frames this harness actually encoded into the clip), resolved
# through the same shared config as still images.
VIDEO_TOKEN_ESTIMATE_PER_PAIR = IMAGE_TOKEN_ESTIMATE
# Floor for the next-turn margin when no actual per-turn delta is known
# yet: one framed turn (image + result text + reply) observed ~2-3K tokens.
COMPACT_MARGIN_FLOOR = 4000
_IMAGE_PART_TYPES = ("image_url", "image_path", "image")
_VIDEO_PART_TYPES = ("video_url", "input_video", "video")
# Media part types compaction strips/drops: images and (in --video-frames
# mode) the composed video parts alike (video_path is the model-log form).
_MEDIA_PART_TYPES = _IMAGE_PART_TYPES + _VIDEO_PART_TYPES + ("video_path",)


def _video_frames_estimate(part: dict, *, model: str = "", config=None,
                           image_tokens_per_frame: int | None = None) -> int:
    """Estimated tokens for one video part: one (config-charged) image per
    sampled frame pair. ``max_frames`` lives on the part (or its
    video_url/input_video holder); absent it, assume the Basalt minimum
    clip of 4 frames."""
    holders = [part] + [part[k] for k in ("video_url", "input_video") if isinstance(part.get(k), dict)]
    frames = 4
    for holder in holders:
        val = holder.get("max_frames")
        if isinstance(val, (int, float)) and val > 0:
            frames = int(val)
            break
    per_pair = image_token_charge(
        {"type": "image_url"}, model=model, config=config,
        override=image_tokens_per_frame,
    )
    return max(1, -(-frames // 2)) * per_pair


def _estimate_tokens(messages: list[dict], *, model: str = "", config=None,
                     image_tokens_per_frame: int | None = None) -> int:
    """Config-charged estimate (the estimate_fallback ruler): text chars/4
    plus the shared-config charge per image part (profile+size aware) and
    per video frame pair. Used only when no exact tokenize count and no
    actual usage reading are available - traced as such."""
    total = 0
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, str):
            total += len(content) // 4
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                ptype = part.get("type", "")
                if ptype in _VIDEO_PART_TYPES:
                    total += _video_frames_estimate(
                        part, model=model, config=config,
                        image_tokens_per_frame=image_tokens_per_frame,
                    )
                elif ptype in ("image_url", "image_path", "image"):
                    total += image_token_charge(
                        part, model=model, config=config,
                        override=image_tokens_per_frame,
                    )
                elif ptype == "text":
                    total += len(part.get("text", "")) // 4
    return total


def _looks_like_command(line: str) -> bool:
    """True for a command-shaped line whose verb we don't know: a lowercase
    verb word followed by a number, a direction, or a quoted argument
    (``scroll down 3``). Short prose answers (``yes please``) don't match."""
    parts = line.strip().split()
    if len(parts) < 2 or len(parts) > 5:
        return False
    head = parts[0].strip("\"'").lower()
    if not head.isalpha() or head != parts[0].strip("\"'"):
        return False
    second = parts[1].strip("\"'")
    return second[0].isdigit() or second.lower() in ("down", "up", "left", "right") or parts[1][:1] in "\"'"


def _task_text_message(messages: list[dict]) -> dict:
    """The task message (index 1) with any image parts stripped: the text is
    kept verbatim across every compaction, its frame must be summarized
    before it goes (see _try_summarize_then_drop)."""
    task_msg = dict(messages[1]) if len(messages) > 1 else {"role": "user", "content": ""}
    if isinstance(task_msg.get("content"), list):
        task_msg["content"] = [
            p for p in task_msg["content"]
            if not (isinstance(p, dict) and p.get("type") in _MEDIA_PART_TYPES)
        ]
    return task_msg


def _compact(messages: list[dict], keep_turns: int) -> tuple[list[dict], int]:
    """System + task (text only) + marker + last ``keep_turns`` turns."""
    assistant_idx = [i for i, m in enumerate(messages) if m.get("role") == "assistant"]
    if len(assistant_idx) <= keep_turns:
        return messages, 0
    first_kept = assistant_idx[-keep_turns]
    task_msg = _task_text_message(messages)
    removed = first_kept - 2
    marker = {
        "role": "user",
        "content": f"[context compacted: {removed} earlier messages removed to continue the task]",
    }
    return [messages[0], task_msg, marker, *messages[first_kept:]], removed


def _strip_old_images(messages: list[dict], keep_turns: int) -> tuple[list[dict], int]:
    """Tier 1 (OpenCode-style pruning): drop image parts from every message
    except the protected suffix (system + the last ``keep_turns`` assistant
    turns); text is kept, an emptied content becomes a placeholder part.
    Returns (new_messages, dropped_image_count) without mutating the input."""
    assistant_idx = [i for i, m in enumerate(messages) if m.get("role") == "assistant"]
    if len(assistant_idx) > keep_turns and keep_turns > 0:
        protected_from = assistant_idx[-keep_turns]
    elif assistant_idx:
        protected_from = assistant_idx[-1]  # keep only the newest turn's frame
    else:
        protected_from = len(messages)  # nothing to protect yet: strip all but system
    dropped = 0
    out: list[dict] = []
    for i, m in enumerate(messages):
        content = m.get("content")
        if i == 0 or i >= protected_from or not isinstance(content, list):
            out.append(m)
            continue
        kept = [
            p for p in content
            if not (isinstance(p, dict) and p.get("type") in _MEDIA_PART_TYPES)
        ]
        dropped += len(content) - len(kept)
        if not dropped and len(kept) == len(content):
            out.append(m)
            continue
        if not kept:
            kept = [{"type": "text", "text": "[earlier screen frame removed to save context]"}]
        out.append({**m, "content": kept})
    return out, dropped


def _image_part_count(messages: list[dict]) -> int:
    # Media parts (images + video parts alike): the compaction segment's
    # frame count, used only for tracing/summarizer accounting.
    return sum(
        1
        for m in messages
        if isinstance(m.get("content"), list)
        for p in m["content"]
        if isinstance(p, dict) and p.get("type") in _MEDIA_PART_TYPES
    )


def _try_summarize_then_drop(
    messages: list[dict],
    keep_turns: int,
    summarize: Callable[[list[dict]], str] | None,
) -> tuple[list[dict] | None, dict]:
    """Tier 1: summarize the segment about to be dropped, THEN drop it.

    The segment is every message after system+task up to the last
    ``keep_turns`` assistant turns (the task message itself is included so
    its initial frame reaches the summarizer; its text is kept separately
    in the compacted history). ``summarize(segment)`` receives those exact
    messages - image parts included - and returns summary text. On success
    the candidate is system + task-text + summary marker + kept tail
    verbatim (frames included). On any failure (no callable, exception,
    empty text) returns (None, info) with ``attempted`` set so the caller
    falls back to the v1 drop behavior traced as
    "summary_failed_fallback_drop". Nothing is mutated."""
    info: dict = {
        "attempted": False,
        "summarized_turns": 0,
        "summary_chars": 0,
        "removed_messages": 0,
        "segment_images": 0,
        "summary_error": None,
    }
    assistant_idx = [i for i, m in enumerate(messages) if m.get("role") == "assistant"]
    keep = max(1, keep_turns)
    if len(assistant_idx) <= keep or len(messages) < 3:
        return None, info
    first_kept = assistant_idx[-keep]
    segment = list(messages[1:first_kept])
    info["attempted"] = True
    info["segment_images"] = _image_part_count(segment)
    info["removed_messages"] = first_kept - 2
    if summarize is None:
        info["summary_error"] = "summarize unavailable"
        return None, info
    try:
        text = summarize(segment)
    except Exception as exc:  # the caller falls back to v1 drop behavior
        info["summary_error"] = f"{type(exc).__name__}: {exc}"
        return None, info
    if not text or not str(text).strip():
        info["summary_error"] = "empty summary"
        return None, info
    summary = str(text).strip()
    seg_turns = sum(1 for m in segment if m.get("role") == "assistant")
    marker = {
        "role": "user",
        "content": f"[context compacted: summary of {seg_turns} earlier turns]\n{summary}",
    }
    info["summarized_turns"] = seg_turns
    info["summary_chars"] = len(summary)
    candidate = [messages[0], _task_text_message(messages), marker, *messages[first_kept:]]
    return candidate, info


def _drop_middle_after_summary(messages: list[dict], keep_turns: int) -> tuple[list[dict], int]:
    """Last resort after summarization: keep system + task + summary marker
    (index 2) + the last ``keep_turns`` turns, dropping middle turns.
    Returns (new_messages, dropped_message_count)."""
    assistant_idx = [i for i, m in enumerate(messages) if m.get("role") == "assistant"]
    if len(assistant_idx) <= keep_turns:
        return messages, 0
    first_kept = assistant_idx[-keep_turns]
    return [*messages[:3], *messages[first_kept:]], first_kept - 3


# --- latency sidecar (docs/report-inputs/latency-logging-design.md) -------
# Brain owns: parse, per-command execute (around execute()), settle,
# captures, observe ops, history build, queue-wait marks, compaction check.
# Provider (other lane) owns send/recv + HTTP/server segments and reports
# them via an optional ``on_timings`` chat callback (same inspect pattern as
# ``on_usage``); when no provider timings arrive, brain falls back to its
# own around-the-chat-call stamps so harness segments stay measurable.
# Absent segments are null, never 0. Latency writes never break a turn.


def latency_path_for(trace_path: Path | None) -> Path | None:
    """Sidecar path derived from a trace path: ``<stem>.latency.jsonl``."""
    if trace_path is None:
        return None
    trace_path = Path(trace_path)
    if trace_path.name.endswith(".jsonl"):
        return trace_path.with_name(trace_path.name[: -len(".jsonl")] + ".latency.jsonl")
    return trace_path.with_name(trace_path.name + ".latency.jsonl")


def _latency_run_id(path: Path | None) -> str:
    name = path.name if path is not None else ""
    for suffix in (".latency.jsonl", ".jsonl"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return time.strftime("%Y%m%dT%H%M%S")


def _r3(value) -> float | None:
    return round(float(value), 3) if value is not None else None


def _ms(ns) -> float | None:
    return _r3(ns / 1e6) if ns is not None else None


def _lat_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def _prompt_tokens_of(usage) -> int | None:
    """Actual prompt tokens from a server usage dict, or None."""
    if not isinstance(usage, dict):
        return None
    for key in ("prompt_tokens", "input_tokens"):
        val = usage.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    return None


def run(
    task: str,
    chat: Callable[[list[dict]], str],
    execute: Callable[[Command], str],
    *,
    max_turns: int,
    trace_path: Path | None = None,
    latency_path: Path | None = None,
    latency_header: dict | None = None,
    capture: Callable[[], Path] | None = None,
    initial_frame: bool | None = None,
    per_action_frames: bool | None = None,
    live: bool = False,
    system_prompt: str | None = None,
    allowed_verbs: tuple[str, ...] | None = None,
    max_wall_time_s: float | None = 600.0,
    no_progress_limit: int = 3,
    compact_threshold_tokens: int = 40_000,
    compact_keep_turns: int = 6,
    context_tokens: int = 57_344,
    planned_max_tokens: int = 0,
    token_counter: Callable[[list[dict]], int | None] | None = None,
    model: str = "",
    image_token_config: dict | None = None,
    image_tokens_per_frame: int | None = None,
    summarize: Callable[[list[dict]], str] | None = None,
    tools_mode: bool = False,
    batch_capture: bool = False,
    video_frames: bool = False,
    answer_allowed: bool = False,
    prose_budget: int = 2,
    done_check: Callable[[str, list[Turn]], bool] | None = None,
    traversal_prompt: bool = False,
    cycle_memory: bool = False,
    settle_s: float | None = None,
    numbers_first_prompt: bool = False,
    cycle_block_after: int = 0,
    stuck_rescue: bool = False,
    short_commands: bool = False,
    screenshot_scale: float = 1.0,
    grid_step: int | None = None,
) -> BrainResult:
    """Drive one task. ``chat(messages)`` returns the model reply text.

    Frames (HI-16, snapshot-per-turn): ``initial_frame`` (one frame with
    the task; ``None`` = on whenever ``capture`` is passed, explicit
    ``False`` opts out) is independent of the post-action mode.
    Post-action mode is ONE snapshot per turn by default: after the
    turn's last ok non-say/done action, settle once and capture once
    (``per_action_frames`` ``None``/``False``). ``per_action_frames=True``
    is the opt-in that restores one fresh frame after each executed
    command. ``batch_capture`` is a deprecated alias for the per-turn
    default (accepted, no-op; per-action/video rules win over it).
    Without ``capture`` nothing is sent (the dry-run path). A blind-first-
    click guard applies in live mode only (MD-37): a ``click`` executed
    before any frame was sent is refused and a captured frame is sent back
    instead (DryRun is exempt - it would silently redefine eval tasks).

    ``system_prompt`` overrides the single central prompt pick (the eval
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
    A turn containing an ok ``wait`` resets both streaks only when the
    frame after the wait actually changed vs before it (HI-01 preserved
    for the legit page-load case: skeleton -> content). Waits on an
    unchanged (or unobserved) frame count toward both streaks like any
    other command, so wait-looping on a static screen stops via
    ``no_progress`` instead of never tripping the breaker.

    Stuck rescue (IMPROVE-A, ``stuck_rescue=True``, off by default): where the
    no-progress breaker would stop the run (identical-command or
    unchanged-frame streak at ``no_progress_limit``), up to
    ``STUCK_RESCUE_MAX`` rescues per run instead reset both streaks and feed
    back an ERROR observation naming the repeated command/reason and
    telling the model to do the next step of its plan with a different
    action, or finish honestly if the outcome is already on screen. The
    rescue sets ``pending_error`` like other refusals (a following ``done``
    must acknowledge it unless a successful action intervenes). After the
    rescues are spent the breaker stops the run as before. Traced as
    ``stuck_rescue`` entries; the terminal entry counts ``stuck_rescues``.

    Cycle memory (REPEAT-EXP-2, ``cycle_memory=True``, off by default): a
    post-action frame (near-)identical to a non-consecutive earlier frame
    (framediff threshold, lag >= 2) is a state revisit - the reload-loop
    shape the consecutive breakers cannot see. The harness feeds back
    "CYCLE MEMORY/BREAKER: ... identical to the screen at turn(s) ..." and
    traces ``cycle_revisit``; it never stops the run by itself. Seen-frame
    memory lives outside ``messages`` so it survives compaction.

    Context compaction: when the chat function reports actual usage (it
    accepts an ``on_usage`` callback - ``provider.chat`` does - or returns
    a dict carrying ``usage``), compaction fires BEFORE the next request
    can overflow: when the last actual prompt_tokens plus a margin (the
    last observed per-turn delta, floored at ``COMPACT_MARGIN_FLOOR``)
    would exceed ``context_tokens`` (the hard server budget, default
    57344 = profile A's verified 56K), or reaches
    ``compact_threshold_tokens`` actual tokens - whichever is sooner.
    Headroom (compaction-fix): when ``planned_max_tokens`` (the per-reply
    cap the caller will send, e.g. 32768) is known, it joins the margin:
    compact BEFORE sending when last_prompt + planned_max_tokens +
    margin >= context_tokens - prompt 30,357 + 32,768 already exceeds a
    57,344 window although the prompt alone is under every old trigger.
    ``planned_max_tokens=0`` (default, direct/library callers) keeps the
    historical margin-only trigger. Callers who know their cap (cli
    ``--max-tokens``) must pass it.
    Tokenizer-exact pre-send count (runs 20261231T192952 /
    20270101T113141): ``token_counter(messages)``, when given, returns
    the exact prompt size of the messages ABOUT to be sent (server
    /tokenize over text + shared-config image charges, see
    provider.PromptTokenCounter); it replaces the stale last-usage
    reading as the trigger input (``exact_prompt_tokens`` in compact
    traces, ``prompt_token_source="tokenize"``) - the crash shape was
    last_prompt 14,184 (safe) while the grown messages already cost
    30,580. Without a counter (or when it returns None/raises) the
    trigger falls back to last actual usage, then to the
    config-charged estimate, traced "estimate_fallback". ``model`` /
    ``image_token_config`` / ``image_tokens_per_frame`` resolve the
    shared-config image charges for the estimate ruler.
    Tier order on trigger: (1) summarize-then-drop - the caller's
    ``summarize(segment)`` callable condenses the dropped segment (frames
    included) into a text summary inserted as a marked user message
    ("[context compacted: summary of N earlier turns]"), and only then are
    those turns/frames removed; the last ``compact_keep_turns`` turns stay
    verbatim with frames. (2) If ``summarize`` is None or fails, fall back
    to the v1 drop behavior (strip old frames, then drop middle turns)
    traced with note "summary_failed_fallback_drop". (3) If even
    summary+tail cannot fit, drop middle turns after summarization as a
    last resort. Every compaction is traced with prompt_tokens
    before/after. If even the minimal history cannot fit, the run stops
    ``stopped="context"`` instead of sending a request the server will
    reject. With no usage reported, the historical estimated-token trigger
    applies. ``compact_threshold_tokens=0`` or ``context_tokens=0``
    disables it (``summarize`` is then never called).

    FlashCUA speed forms (VIDEO-IMPL, both default-off): ``short_commands``
    appends SHORT_COMMAND_RULES (``click!X,Y`` clicks; the parser accepts
    that spelling always) and ``screenshot_scale`` (<1) downsizes only the
    image parts sent to the model - captured frames, fingerprints and the
    0-1000 click grid are unchanged.

    Grid overlay (IMPROVE-F, default-off): ``grid_step`` (e.g. 100) draws a
    labeled 0-1000 coordinate grid onto every image part sent to the model
    and appends the grid rules to the system prompt; captured frames and
    fingerprints are unchanged.

    Video frames (VIDEO-FRAMES, ``video_frames=True``, off by default):
    capture/fingerprint/breaker behavior is unchanged by the encoding
    (frames are still captured per action internally and diffed exactly
    as usual - video mode overrides the per-turn default for its
    internal captures); only the
    MODEL-BOUND encoding changes - the turn's post-action frames are
    composed into ONE ``video_url`` clip (ffmpeg, provider.video_part)
    sent in a single user message after the turn's results, instead of
    one image per action. The initial frame stays a single image. On
    ffmpeg failure the turn falls back to the per-action image parts,
    traced as ``video_frames_fallback``. Measured on Basalt Agent-Venus
    a video costs ~one image per frame pair (~half of N images for
    N>=4; a 1-2 frame clip costs ~one image) - see
    docs/report-inputs/video-frames.md. Compaction's token estimate
    charges video parts per frame pair (``_video_frames_estimate``) and
    tier-1 pruning strips them like images.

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
    if prose_budget < 0:
        raise ValueError(f"prose_budget must be >= 0, got {prose_budget}")
    if settle_s is not None and settle_s < 0:
        raise ValueError(f"settle_s must be >= 0, got {settle_s}")
    if cycle_block_after < 0:
        raise ValueError(f"cycle_block_after must be >= 0, got {cycle_block_after}")
    if cycle_block_after and not cycle_memory:
        raise ValueError("cycle_block_after requires cycle_memory=True (revisit memory)")
    # VIDEO-IMPL (FlashCUA tricks, both default-off ablations): short
    # click!X,Y prompt form is a TEXT-mode grammar, so it cannot combine
    # with JSON tools mode; screenshot_scale downsizes only the image
    # sent to the model (see provider.image_part), never the captured
    # frame used for fingerprint/no-progress checks.
    if short_commands and tools_mode:
        raise ValueError("short_commands is a text-grammar form; it cannot combine with tools_mode=True")
    if not 0 < screenshot_scale <= 1:
        raise ValueError(f"screenshot_scale must be in (0, 1], got {screenshot_scale}")
    if grid_step is not None and (grid_step <= 0 or 1000 % grid_step):
        raise ValueError(f"grid_step must divide 1000 and be > 0, got {grid_step}")
    if compact_threshold_tokens < 0:
        raise ValueError(f"compact_threshold_tokens must be >= 0, got {compact_threshold_tokens}")
    if context_tokens < 0:
        raise ValueError(f"context_tokens must be >= 0, got {context_tokens}")
    if planned_max_tokens < 0:
        raise ValueError(f"planned_max_tokens must be >= 0, got {planned_max_tokens}")
    if image_tokens_per_frame is not None and image_tokens_per_frame <= 0:
        raise ValueError(f"image_tokens_per_frame must be > 0, got {image_tokens_per_frame}")
    # HI-16 None-sentinel resolution: None + capture => default-on; an
    # explicit False stays legal as the ablation (never fail loudly on it).
    want_initial = (capture is not None) if initial_frame is None else initial_frame
    if want_initial and capture is None:
        raise ValueError("initial_frame needs a capture function")
    # Snapshot-per-turn resolution (single capture path):
    #   per_action_frames None/False -> per-turn (one capture after the
    #     turn's last ok non-say/done action, settle once);
    #   per_action_frames True -> per-action (capture after every ok
    #     non-say/done action);
    #   video_frames True -> internal per-action captures for the clip.
    # batch_capture is a deprecated alias for per-turn (no-op here).
    want_per_action = bool(per_action_frames)
    if want_per_action and capture is None:
        raise ValueError("per_action_frames needs a capture function")
    _capture_each_action = bool(video_frames or want_per_action)
    want_per_turn = capture is not None and not _capture_each_action
    started = time.monotonic()
    system_text = (
        system_prompt
        if system_prompt is not None
        else build_system(live=live, variant="tools" if tools_mode else "full")
    )
    if traversal_prompt:
        system_text = f"{system_text}\n{TRAVERSAL_RULES}\n"
    if numbers_first_prompt:
        system_text = f"{system_text}\n{NUMBER_FIRST_RULES}\n"
    if short_commands:
        system_text = f"{system_text}\n{SHORT_COMMAND_RULES}\n"
    if (batch_capture or want_per_turn) and not video_frames:
        system_text = f"{system_text}\n{PER_TURN_RULES}\n"
    if video_frames:
        system_text = f"{system_text}\n{VIDEO_FRAMES_RULES}\n"
    if grid_step is not None:
        system_text = f"{system_text}\n{grid_rules(grid_step)}\n"
    messages: list[dict] = [
        {"role": "system", "content": system_text},
        {"role": "user", "content": task_message(task)},
    ]
    turns: list[Turn] = []
    trace = trace_path.open("a") if trace_path else None

    # Latency sidecar: explicit path wins, else derived from the trace.
    started_ns = time.monotonic_ns()
    effective_latency_path = Path(latency_path) if latency_path else latency_path_for(trace_path)
    lat_fh = None
    lat_errors = 0
    lat_err_reported = False
    if effective_latency_path is not None:
        try:
            effective_latency_path.parent.mkdir(parents=True, exist_ok=True)
            lat_fh = effective_latency_path.open("a")
        except OSError:
            lat_fh = None
            lat_errors += 1
            lat_err_reported = True
            print("freefall latency: sidecar unavailable; continuing without it", file=sys.stderr)

    def _write_latency(entry: dict) -> None:
        nonlocal lat_errors, lat_err_reported
        if lat_fh is None:
            return
        try:
            lat_fh.write(json.dumps(entry) + "\n")
            lat_fh.flush()
        except (OSError, TypeError, ValueError):
            lat_errors += 1
            if not lat_err_reported:
                lat_err_reported = True
                print("freefall latency: write failed; continuing without it", file=sys.stderr)

    def _new_lat_seg() -> dict:
        return {
            "suppress": 0, "observe_ns": 0, "observe_n": 0,
            "capture_ns": 0, "capture_n": 0, "capture_excl_ns": 0,
            "exec_ns": 0, "settle_ns": 0, "settle_happened": False,
            "history_ns": 0, "history_n": 0, "parse_ns": None,
            "compact_start_ns": None, "compact_ns": None,
            "send_ns": None, "recv_ns": None, "chat_call_ns": 0, "chat_calls": 0,
            "provider_timings": None, "overflow_retried": False,
            "cmd_entries": [], "prev_recv_ns": None, "prev_complete_ns": None,
            "start_ns": time.monotonic_ns(), "emitted": False,
        }

    lat_cur: dict = {"seg": None}  # current turn's segment accumulator
    prev_recv_ns: int | None = None
    prev_turn_complete_ns: int | None = started_ns

    def _charge_observe(seg: dict | None, start_ns: int) -> None:
        if seg is not None:
            seg["observe_ns"] += time.monotonic_ns() - start_ns
            seg["observe_n"] += 1

    def _timed_op(seg, fn, *args, **kwargs):
        """Run an observe-bookkeeping op, charging it to observe_ms unless
        an outer segment (parse/settle/history/compact/exec) owns the time."""
        if seg is None or seg.get("suppress"):
            return fn(*args, **kwargs)
        _s = time.monotonic_ns()
        try:
            return fn(*args, **kwargs)
        finally:
            _charge_observe(seg, _s)

    def _timed_image_part(seg, png, **kwargs):
        """image_part encode: always charged to observe_ms (design §2 #10),
        even inside history build (history_ms subtracts this delta)."""
        _s = time.monotonic_ns()
        try:
            return image_part(png, **kwargs)
        finally:
            _charge_observe(seg, _s)

    def _timed_video_part(seg, pngs, **kwargs):
        """video_part encode (ffmpeg): charged to observe_ms like image_part."""
        _s = time.monotonic_ns()
        try:
            return video_part(pngs, **kwargs)
        finally:
            _charge_observe(seg, _s)

    def _timed_capture(seg, *, in_settle: bool = False):
        assert capture is not None
        _s = time.monotonic_ns()
        try:
            return capture()
        finally:
            if seg is not None:
                _d = time.monotonic_ns() - _s
                seg["capture_ns"] += _d
                seg["capture_n"] += 1
                if not in_settle:
                    seg["capture_excl_ns"] += _d

    def _timed_execute(seg, cmd: Command, entry: dict | None = None) -> str:
        """Brain-boundary execute timing (canonical tool_exec_<verb>_ms for
        every executor); entry is the parsed-command row, or created here
        for synthetic say dispatches."""
        if entry is None:
            entry = {"verb": cmd.verb, "line": cmd.line, "executed": True, "tool_exec_ms": None}
            if seg is not None:
                seg["cmd_entries"].append(entry)
        entry["executed"] = True
        _s = time.monotonic_ns()
        if seg is not None:
            seg["suppress"] += 1
        try:
            return execute(cmd)
        finally:
            _d = time.monotonic_ns() - _s
            entry["tool_exec_ms"] = _ms(_d)
            if seg is not None:
                seg["suppress"] -= 1
                seg["exec_ns"] += _d

    def _timed_history(seg, fn, *args, **kwargs):
        if seg is None:
            return fn(*args, **kwargs)
        _s = time.monotonic_ns()
        _obs0 = seg["observe_ns"]
        seg["suppress"] += 1
        try:
            return fn(*args, **kwargs)
        finally:
            seg["suppress"] -= 1
            seg["history_ns"] += (time.monotonic_ns() - _s) - (seg["observe_ns"] - _obs0)
            seg["history_n"] += 1

    def _prov_get(prov: dict, key: str, *alts: str):
        timings = prov.get("timings") if isinstance(prov.get("timings"), dict) else {}
        usage = prov.get("usage") if isinstance(prov.get("usage"), dict) else {}
        for name in (key, *alts):
            if prov.get(name) is not None:
                return prov[name]
            if timings.get(name) is not None:
                return timings[name]
            if usage.get(name) is not None:
                return usage[name]
        return None

    def _emit_server_call(seg, call_kind: str, turn_no: int) -> None:
        prov = (seg or {}).get("provider_timings") or {}
        if not prov:
            return
        _write_latency({
            "v": 1, "kind": "server_call", "run_id": _latency_run_id(effective_latency_path),
            "call_kind": call_kind, "turn": turn_no, "ts": _lat_now(),
            "harness_http_ms": _r3(_prov_get(prov, "harness_http_ms")),
            "attempts": _prov_get(prov, "attempts"),
            "retry_wait_ms": _r3(_prov_get(prov, "retry_wait_ms")) or 0,
            "server_residual_ms": _r3(_prov_get(prov, "server_residual_ms")),
            "server_prompt_ms": _r3(_prov_get(prov, "server_prompt_ms", "prompt_ms")),
            "server_predicted_ms": _r3(_prov_get(prov, "server_predicted_ms", "predicted_ms")),
            "prompt_n": _prov_get(prov, "prompt_n"), "cache_n": _prov_get(prov, "cache_n"),
            "predicted_n": _prov_get(prov, "predicted_n"),
            "prompt_tokens": _prov_get(prov, "prompt_tokens"),
            "completion_tokens": _prov_get(prov, "completion_tokens"),
        })

    def _emit_turn(turn_no: int, seg: dict | None, complete_ns: int | None = None) -> None:
        nonlocal prev_recv_ns, prev_turn_complete_ns
        if seg is None or seg.get("emitted"):
            return
        seg["emitted"] = True
        if lat_cur.get("seg") is seg:
            lat_cur["seg"] = None
        if turn_no > 0 and not seg.get("chat_calls"):
            return  # pre-send stop (wall/context): no turn was sent
        complete = complete_ns or time.monotonic_ns()
        prov = seg.get("provider_timings") or {}
        send_ns = _prov_get(prov, "send_ns") or seg.get("send_ns")
        recv_ns = _prov_get(prov, "recv_ns") or seg.get("recv_ns")
        queue_wait_ms = _ms(send_ns - seg["prev_complete_ns"]) if send_ns is not None and seg.get("prev_complete_ns") is not None else None
        idle_gap_ms = _ms(send_ns - seg["prev_recv_ns"]) if turn_no > 0 and send_ns is not None and seg.get("prev_recv_ns") is not None else None
        total_ms = _ms(complete - send_ns) if send_ns is not None else _ms(complete - seg["start_ns"])
        harness_http_ms = _prov_get(prov, "harness_http_ms")
        if harness_http_ms is None and seg.get("chat_call_ns"):
            harness_http_ms = seg["chat_call_ns"] / 1e6  # brain fallback (no provider lane)
        harness_http_ms = _r3(harness_http_ms)
        server_prompt_ms = _r3(_prov_get(prov, "server_prompt_ms", "prompt_ms"))
        server_pred_ms = _r3(_prov_get(prov, "server_predicted_ms", "predicted_ms"))
        residual_ms = _prov_get(prov, "server_residual_ms")
        if residual_ms is None and harness_http_ms is not None and server_prompt_ms is not None and server_pred_ms is not None and prov:
            residual_ms = harness_http_ms - server_prompt_ms - server_pred_ms
        entries = [
            {"verb": e.get("verb"), "line": e.get("line"), "executed": bool(e.get("executed")),
             "tool_exec_ms": _r3(e.get("tool_exec_ms"))}
            for e in seg.get("cmd_entries", [])
        ]
        exec_sum_ms = sum(e["tool_exec_ms"] for e in entries if e["tool_exec_ms"] is not None)
        settle_ms = _ms(seg["settle_ns"]) if seg.get("settle_happened") else None
        observe_ms = _ms(seg["observe_ns"]) if seg.get("observe_n") else None
        history_ms = _ms(seg["history_ns"]) if seg.get("history_n") else None
        parse_ms = _ms(seg["parse_ns"]) if seg.get("parse_ns") is not None else None
        capture_excl_ms = _ms(seg["capture_excl_ns"]) if seg.get("capture_n") else 0.0
        accounted = (
            (_r3(_prov_get(prov, "client_prep_ms")) or 0.0) + (harness_http_ms or 0.0)
            + (parse_ms or 0.0) + exec_sum_ms + (settle_ms or 0.0)
            + (history_ms or 0.0) + (observe_ms or 0.0) + (capture_excl_ms or 0.0)
        )
        compact_ns = seg.get("compact_ns")
        if compact_ns is None and seg.get("compact_start_ns") is not None:
            compact_ns = complete - seg["compact_start_ns"]
        _write_latency({
            "v": 1, "kind": "turn", "run_id": _latency_run_id(effective_latency_path),
            "turn": turn_no, "ts": _lat_now(),
            "send_ns": send_ns, "recv_ns": recv_ns,
            "idle_gap_ms": idle_gap_ms, "harness_queue_wait_ms": queue_wait_ms,
            "compact_ms": _ms(compact_ns),
            "client_prep_ms": _r3(_prov_get(prov, "client_prep_ms")),
            "harness_http_ms": harness_http_ms,
            "attempts": _prov_get(prov, "attempts") or (2 if seg.get("overflow_retried") else 1 if seg.get("chat_calls") else None),
            "retry_wait_ms": _r3(_prov_get(prov, "retry_wait_ms")) or 0,
            "server_residual_ms": _r3(residual_ms),
            "server_prompt_ms": server_prompt_ms, "server_predicted_ms": server_pred_ms,
            "prompt_n": _prov_get(prov, "prompt_n"), "cache_n": _prov_get(prov, "cache_n"),
            "predicted_n": _prov_get(prov, "predicted_n"),
            "draft_n": _prov_get(prov, "draft_n"), "draft_n_accepted": _prov_get(prov, "draft_n_accepted"),
            "prompt_tokens": _prov_get(prov, "prompt_tokens") or usage_state.get("turn_prompt"),
            "completion_tokens": _prov_get(prov, "completion_tokens"),
            "harness_parse_ms": parse_ms,
            "commands": entries,
            "settle_ms": settle_ms,
            "capture_ms": _ms(seg["capture_ns"]) if seg.get("capture_n") else None,
            "capture_n": seg.get("capture_n") or 0,
            "observe_ms": observe_ms, "history_ms": history_ms,
            "total_turn_wall_ms": total_ms,
            "unaccounted_ms": _r3(total_ms - accounted) if total_ms is not None and send_ns is not None else None,
        })
        if recv_ns is not None:
            prev_recv_ns = recv_ns
        prev_turn_complete_ns = complete

    if effective_latency_path is not None:
        _hdr = {
            "v": 1, "kind": "header", "run_id": _latency_run_id(effective_latency_path),
            "ts": _lat_now(), "mode": "live" if live else "dry-run", "live": live,
            "trace_path": str(trace_path) if trace_path else None,
            "task_sha256": hashlib.sha256(task.encode()).hexdigest(),
            "n_ctx": context_tokens or None, "total_slots": None,
            "settle_s": SETTLE_S if settle_s is None else settle_s,
            "max_turns": max_turns, "max_wall_time_s": max_wall_time_s,
            "compact_threshold_tokens": compact_threshold_tokens,
            "context_tokens": context_tokens,
            "planned_max_tokens": planned_max_tokens,
            "video_frames": video_frames,
        }
        if latency_header:
            for _k, _v in latency_header.items():
                _hdr.setdefault(_k, _v)
        _write_latency(_hdr)

    def record(entry: dict) -> None:
        if trace:
            _seg = lat_cur.get("seg")
            _s = time.monotonic_ns() if _seg is not None and not _seg.get("suppress") else None
            try:
                trace.write(json.dumps(entry) + "\n")
                trace.flush()
            finally:
                if _s is not None:
                    _charge_observe(_seg, _s)

    def _settle_and_capture(seg, turn_n: int, *, where: str | None = None):
        """Fixed settle once, then capture once (the single post-action
        capture path for per-turn, per-action and video-internal modes)."""
        nonlocal sent_frame
        assert capture is not None  # checked at resolution
        _start = time.monotonic_ns()
        seg["settle_happened"] = True
        seg["suppress"] += 1
        try:
            # Fixed settle (settle-until-stable removed; see SETTLE_S note).
            time.sleep(SETTLE_S if settle_s is None else settle_s)
            png = _timed_capture(seg, in_settle=True)
        finally:
            seg["suppress"] -= 1
            seg["settle_ns"] += time.monotonic_ns() - _start
        if png is not None:
            sent_frame = True
            _entry = {"turn": turn_n, "kind": "frame", "path": str(png)}
            if where:
                _entry["where"] = where
            record(_entry)
        return png

    result = BrainResult(done=False, summary=None, turns=turns, stopped="budget")
    prev_cmd_key: tuple[str, ...] | None = None
    same_cmd_streak = 0
    prev_frame_fp: FrameFingerprint | None = None
    prev_frame_digest: str | None = None
    same_frame_streak = 0
    # REPEAT-EXP-2 (--cycle-memory): every captured frame's fingerprint with
    # its turn number (initial frame = turn 0), kept OUTSIDE `messages` so it
    # survives context compaction. A post-action frame matching an older
    # (non-consecutive) frame is a cycle revisit: fed back to the model.
    seen_frames: list[tuple[int, FrameFingerprint | None, str | None]] = []
    cycle_revisits = 0
    stuck_rescues = 0  # IMPROVE-A stuck-rescue rescues spent this run
    # Enforced cycle-break (REPEAT-EXP-2 Round 4, cycle_block_after>=2):
    # per-representative-state revisit counts + action keys blocked after the
    # threshold-th revisit of that state.
    revisit_counts: dict[int, int] = {}
    blocked_action_keys: set = set()
    cycle_blocks = 0
    prose_streak = 0  # consecutive turns with no executable command (HI-15)
    pending_error: str | None = None  # latest ERROR obs no successful action has followed
    pending_error_verb: str | None = None
    refused_done_for: str | None = None  # pending_error text the one done refusal was spent on
    actions_ok = 0  # successful executed actions (say/done excluded)
    # Actual server-reported prompt tokens (compaction trigger): the latest
    # value, the previous one (for the observed per-turn delta = margin), and
    # whether the chat callable can receive them via an on_usage callback.
    usage_state: dict = {"last_prompt": None, "prev_prompt": None, "turn_prompt": None}

    def _note_usage(usage) -> None:
        pts = _prompt_tokens_of(usage)
        if pts is None:
            return
        usage_state["prev_prompt"] = usage_state["last_prompt"]
        usage_state["last_prompt"] = pts
        usage_state["turn_prompt"] = pts

    def _note_timings(info) -> None:
        seg = lat_cur.get("seg")
        if seg is not None and isinstance(info, dict):
            seg["provider_timings"] = dict(info)

    def _cycle_matches(turn_n: int, fp, digest) -> list[int]:
        """Earlier (non-consecutive, lag >= 2) turns whose frame is
        (near-)identical to this one: framediff threshold on fingerprints,
        byte-digest equality only as the undecodable-frame fallback."""
        matches: list[int] = []
        for seen_turn, seen_fp, seen_digest in seen_frames:
            if seen_turn >= turn_n - 1:
                continue
            if fp is not None and seen_fp is not None:
                frac = frame_change_fraction(seen_fp, fp)
                if frac is not None and frac <= FRAME_UNCHANGED_THRESHOLD:
                    matches.append(seen_turn)
            elif digest is not None and seen_digest is not None and digest == seen_digest:
                matches.append(seen_turn)
        return matches

    def _action_key(cmd: Command):
        """Coarse action identity for cycle-blocking: verb + rounded target,
        so near-identical clicks (the same button at ±2px) block together."""
        if cmd.verb == "click":
            return ("click", round(cmd.args.get("x", 0) / 100), round(cmd.args.get("y", 0) / 100))
        if cmd.verb == "press":
            return ("press", str(cmd.args.get("text", "")).lower())
        if cmd.verb == "scroll":
            return ("scroll", cmd.args.get("direction"))
        if cmd.verb in ("type", "open"):
            return (cmd.verb, str(cmd.args.get("text", ""))[:40])
        return (cmd.verb,)

    def _visited_states_text() -> str:
        """Cluster seen_frames by framediff threshold vs representatives and
        render 'state A turns [..]' landmarks for block feedback."""
        reps: list[tuple[int, object, object]] = []  # (rep_turn, fp, digest)
        groups: list[list[int]] = []
        for seen_turn, seen_fp, seen_digest in seen_frames:
            placed = False
            for idx, (rep_turn, rep_fp, rep_digest) in enumerate(reps):
                if seen_fp is not None and rep_fp is not None:
                    frac = frame_change_fraction(rep_fp, seen_fp)
                    if frac is not None and frac <= FRAME_UNCHANGED_THRESHOLD:
                        groups[idx].append(seen_turn)
                        placed = True
                        break
                elif seen_digest is not None and seen_digest == rep_digest:
                    groups[idx].append(seen_turn)
                    placed = True
                    break
            if not placed:
                reps.append((seen_turn, seen_fp, seen_digest))
                groups.append([seen_turn])
        parts = []
        for idx, turns in enumerate(groups):
            label = chr(ord("A") + idx) if idx < 26 else f"S{idx + 1}"
            parts.append(f"state {label} at turns {turns}")
        return "; ".join(parts)

    try:
        _chat_params = inspect.signature(chat).parameters
        chat_accepts_usage = "on_usage" in _chat_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _chat_params.values()
        )
        chat_accepts_timings = "on_timings" in _chat_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _chat_params.values()
        )
    except (TypeError, ValueError):
        chat_accepts_usage = False
        chat_accepts_timings = False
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

    def frame_digest(png: Path) -> str:
        # Fallback only, for frames framediff cannot decode (no Pillow /
        # non-image test fakes): byte equality there, thresholded pixel
        # diff everywhere a real screenshot can be decoded.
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
                "per_turn_frames": want_per_turn,
                "capture_each_action": _capture_each_action and capture is not None,
                "batch_capture": bool(batch_capture),
                "context_tokens": context_tokens,
                "planned_max_tokens": planned_max_tokens,
                "token_counter": token_counter is not None,
                "model": model or None,
                "image_tokens_per_frame": image_tokens_per_frame,
                "compact_threshold_tokens": compact_threshold_tokens,
                "compact_keep_turns": compact_keep_turns,
                "summarize": summarize is not None,
                "allowed_verbs": list(allowed_verbs) if allowed_verbs is not None else None,
                "traversal_prompt": traversal_prompt,
                "cycle_memory": cycle_memory,
                "settle_s": SETTLE_S if settle_s is None else settle_s,
                "numbers_first_prompt": numbers_first_prompt,
                "cycle_block_after": cycle_block_after,
                "stuck_rescue": stuck_rescue,
                "short_commands": short_commands,
                "screenshot_scale": screenshot_scale,
                "grid_step": grid_step,
                "video_frames": video_frames,
            }
        )
        if want_initial:
            assert capture is not None  # checked above
            _seg0 = _new_lat_seg()
            lat_cur["seg"] = _seg0
            png = _timed_capture(_seg0)
            sent_frame = True
            prev_frame_fp = _timed_op(_seg0, frame_fingerprint, png)
            prev_frame_digest = _timed_op(_seg0, frame_digest, png)
            if cycle_memory:
                seen_frames.append((0, prev_frame_fp, prev_frame_digest))
            record({"kind": "frame", "path": str(png), "where": "initial"})
            messages[-1] = {
                "role": "user",
                "content": [
                    {"type": "text", "text": task_message(task)},
                    {"type": "text", "text": "This is what the screen looks like right now."},
                    _timed_image_part(_seg0, png, scale=screenshot_scale, grid_step=grid_step),
                ],
            }
            _emit_turn(0, _seg0)

        for n in range(1, max_turns + 1):
            seg = _new_lat_seg()
            seg["prev_recv_ns"] = prev_recv_ns
            seg["prev_complete_ns"] = prev_turn_complete_ns
            lat_cur["seg"] = seg
            if max_wall_time_s and time.monotonic() - started > max_wall_time_s:
                result.stopped = "wall_time"
                result.summary = f"wall-clock budget {max_wall_time_s:.0f}s exhausted"
                record({"kind": "stopped", "reason": "wall_time", "turn": n, "detail": result.summary})
                return result
            # --- compaction check: BEFORE this request can overflow --------
            if compact_threshold_tokens and context_tokens:
                seg["compact_start_ns"] = time.monotonic_ns()
                seg["suppress"] += 1
                last_prompt = usage_state["last_prompt"]
                _prev = usage_state["prev_prompt"]
                _delta = (last_prompt - _prev) if last_prompt is not None and _prev is not None else 0
                margin = max(COMPACT_MARGIN_FLOOR, _delta if _delta > 0 else 0)
                # Headroom (compaction-fix): the planned reply cap is part
                # of what the NEXT request needs to fit. With the cli
                # default 32768 against a 57344 window, prompt alone
                # crossing ~21K already leaves no legal request.
                headroom = margin + planned_max_tokens

                def _est(msgs: list[dict]) -> int:
                    return _estimate_tokens(
                        msgs, model=model, config=image_token_config,
                        image_tokens_per_frame=image_tokens_per_frame,
                    )

                def _exact(msgs: list[dict]):
                    """(count|None, error|None) from the token counter;
                    a crashing counter degrades to the estimate path."""
                    if token_counter is None:
                        return None, None
                    try:
                        val = token_counter(msgs)
                    except Exception as exc:
                        return None, f"{type(exc).__name__}: {exc}"
                    if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
                        return None, None
                    return int(val), None

                # Tokenizer-exact pre-send count of THESE messages (the
                # grown history), replacing the stale last-usage reading
                # as trigger input when available.
                exact_prompt, token_count_error = _exact(messages)
                if exact_prompt is not None:
                    prompt_token_source = "tokenize"
                elif last_prompt is not None:
                    prompt_token_source = "actual_last"
                else:
                    prompt_token_source = "estimate_fallback"
                eff_prompt = exact_prompt if exact_prompt is not None else last_prompt
                est = _est(messages)
                need = False
                trigger = "estimated"
                if eff_prompt is not None:
                    if planned_max_tokens and eff_prompt + planned_max_tokens + margin >= context_tokens:
                        need, trigger = True, "headroom"
                    elif eff_prompt + margin > context_tokens or eff_prompt >= compact_threshold_tokens:
                        need, trigger = True, "actual"
                elif est > compact_threshold_tokens:
                    need = True
                if est > context_tokens:
                    need, trigger = True, "actual" if eff_prompt is not None else "estimated"
                if need:
                    est_before, prompt_before = est, eff_prompt

                    def _predicted(est_after: int) -> int:
                        if prompt_before is not None and est_before > 0:
                            return prompt_before * est_after // est_before
                        return est_after

                    # Tier 1: SUMMARIZE-THEN-DROP. The segment's frames reach
                    # the summarizer BEFORE anything is removed; only the
                    # summary marker survives from the dropped segment.
                    cand_s, sinfo = _try_summarize_then_drop(
                        messages, compact_keep_turns, summarize
                    )
                    tier_parts: list[str] = []
                    removed = 0
                    dropped = 0
                    kept = max(1, compact_keep_turns)
                    note = None
                    est_after = est_before
                    if cand_s is not None:
                        messages = cand_s
                        tier_parts = ["summarize_then_drop"]
                        removed = sinfo["removed_messages"]
                        dropped = sinfo["segment_images"]
                        est_after = _est(messages)
                        # Tier 3 (last resort): even summary+tail too big ->
                        # drop middle turns after summarization.
                        while (
                            kept > 1
                            and _predicted(est_after) + headroom > context_tokens
                            if prompt_before is not None
                            else kept > 1 and est_after > context_tokens
                        ):
                            kept = max(1, kept // 2)
                            cand3, extra = _drop_middle_after_summary(messages, kept)
                            if not extra:
                                break
                            messages = cand3
                            removed += extra
                            est_after = _est(messages)
                            tier_parts.append("drop_middle")
                    else:
                        # Tier 2: summary unavailable/failed -> v1 drop
                        # behavior (strip old images, then middle turns).
                        if sinfo["attempted"]:
                            note = "summary_failed_fallback_drop"
                        cand, dropped = _strip_old_images(messages, compact_keep_turns)
                        est_after = _est(cand)
                        if dropped and _predicted(est_after) + headroom <= context_tokens:
                            messages, tier_parts = cand, ["drop_images"]
                        else:
                            if dropped:
                                messages, tier_parts = cand, ["drop_images"]
                            removed = 0
                            while True:
                                cand2, removed_try = _compact(messages, kept)
                                est_after = _est(cand2)
                                removed = removed_try
                                if removed_try == 0 or kept <= 1 or _predicted(est_after) + headroom <= context_tokens:
                                    break
                                kept = max(1, kept // 2)
                            if removed:
                                messages = cand2
                                tier_parts.append("drop_middle")
                    # Re-count the compacted history exactly when a
                    # counter is in play: the fit verdict (and its trace)
                    # then rest on tokenizer counts, not the scaled
                    # estimate prediction.
                    exact_after = None
                    if exact_prompt is not None:
                        exact_after, _recount_err = _exact(messages)
                        if _recount_err and token_count_error is None:
                            token_count_error = _recount_err
                    still_too_big = (
                        exact_after + headroom > context_tokens
                        if exact_after is not None
                        else _predicted(est_after) + headroom > context_tokens
                        if prompt_before is not None
                        else est_after > context_tokens
                    )
                    if tier_parts or dropped or removed:
                        record({
                            "kind": "compact", "turn": n,
                            "tier": "+".join(tier_parts) or "none",
                            "trigger": trigger,
                            "prompt_tokens_before": prompt_before,
                            "exact_prompt_tokens": exact_prompt,
                            "prompt_token_source": prompt_token_source,
                            "token_count_error": token_count_error,
                            "planned_max_tokens": planned_max_tokens,
                            "context_tokens": context_tokens,
                            "margin_tokens": margin,
                            "prompt_tokens_after_est": _predicted(est_after),
                            "prompt_tokens_after_exact": exact_after,
                            "est_tokens_before": est_before,
                            "est_tokens_after": est_after,
                            "removed_messages": removed,
                            "dropped_images": dropped,
                            "kept_turns": kept,
                            "note": note,
                            "summarized_turns": sinfo["summarized_turns"],
                            "summary_chars": sinfo["summary_chars"],
                            "segment_images_summarized": sinfo["segment_images"] if cand_s is not None else 0,
                            "summary_error": sinfo["summary_error"] if cand_s is None else None,
                        })
                    # The last actual reading describes the pre-compaction
                    # history; it is stale until the next reply reports anew.
                    usage_state["last_prompt"] = usage_state["prev_prompt"] = None
                    if still_too_big:
                        result.stopped = "context"
                        result.summary = (
                            f"context budget {context_tokens} exhausted: even compacted "
                            f"history (~{est_after} est. tokens) plus the next turn "
                            f"(margin {margin}) exceeds it; stopped before sending a "
                            "request the server would reject"
                        )
                        record({"kind": "stopped", "reason": "context", "turn": n, "detail": result.summary})
                        _emit_turn(n, seg)
                        return result
            if seg.get("compact_start_ns") is not None:
                seg["compact_ns"] = time.monotonic_ns() - seg["compact_start_ns"]
                seg["suppress"] -= 1
            t0 = time.time()
            usage_state["turn_prompt"] = None

            def _invoke_chat():
                _call_start = time.monotonic_ns()
                if seg.get("send_ns") is None:
                    seg["send_ns"] = _call_start
                seg["chat_calls"] += 1
                try:
                    if chat_accepts_usage and chat_accepts_timings:
                        return chat(messages, on_usage=_note_usage, on_timings=_note_timings)
                    if chat_accepts_usage:
                        return chat(messages, on_usage=_note_usage)
                    if chat_accepts_timings:
                        return chat(messages, on_timings=_note_timings)
                    return chat(messages)
                finally:
                    _recv = time.monotonic_ns()
                    seg["recv_ns"] = _recv
                    seg["chat_call_ns"] += _recv - _call_start

            try:
                raw_reply = _invoke_chat()
            except Exception as exc:
                # One-shot overflow recovery (OpenCode-style): the server
                # rejected this request as too long, so its actual size ran
                # past our margin. Compact harder and retry exactly once;
                # a second rejection propagates honestly.
                _msg = str(exc).lower()
                if not (
                    compact_threshold_tokens and context_tokens
                    and "exceed" in _msg and "context" in _msg
                ):
                    raise
                _rec_keep = max(1, compact_keep_turns // 2)
                _cand_s, _sinfo = _try_summarize_then_drop(messages, _rec_keep, summarize)
                if _cand_s is not None:
                    _cand, _removed = _cand_s, _sinfo["removed_messages"]
                    _tier = "summarize_then_drop+overflow_recovery"
                    _note = None
                    _dropped = _sinfo["segment_images"]
                else:
                    _cand, _removed = _compact(messages, _rec_keep)
                    _tier = "overflow_recovery"
                    _note = "summary_failed_fallback_drop" if _sinfo["attempted"] else None
                    _dropped = 0
                if not _removed:
                    raise
                record({
                    "kind": "compact", "turn": n, "tier": _tier,
                    "trigger": "actual",
                    "prompt_tokens_before": usage_state["last_prompt"],
                    "est_tokens_before": _estimate_tokens(
                        messages, model=model, config=image_token_config,
                        image_tokens_per_frame=image_tokens_per_frame),
                    "est_tokens_after": _estimate_tokens(
                        _cand, model=model, config=image_token_config,
                        image_tokens_per_frame=image_tokens_per_frame),
                    "removed_messages": _removed,
                    "dropped_images": _dropped,
                    "kept_turns": _rec_keep,
                    "note": _note,
                    "summarized_turns": _sinfo["summarized_turns"],
                    "summary_chars": _sinfo["summary_chars"],
                    "segment_images_summarized": _sinfo["segment_images"] if _cand_s is not None else 0,
                    "summary_error": _sinfo["summary_error"] if _cand_s is None else None,
                })
                messages = _cand
                usage_state["last_prompt"] = usage_state["prev_prompt"] = None
                _emit_server_call(seg, "overflow_first_attempt", n)
                seg["provider_timings"] = None
                seg["overflow_retried"] = True
                raw_reply = _invoke_chat()
            if isinstance(raw_reply, dict):
                _note_usage(raw_reply.get("usage"))
            # Provider fit-cap (compaction-fix): trace whenever the cap
            # bound this send - a capped reply budget (thinking!) must
            # never be silent. Via on_timings (real provider) or the
            # tools-mode dict's fit_cap/timings.
            _fit = seg.get("provider_timings") or {}
            if isinstance(raw_reply, dict):
                _fit = raw_reply.get("fit_cap") or raw_reply.get("timings") or _fit
            if isinstance(_fit, dict) and _fit.get("fit_capped"):
                record({
                    "turn": n, "kind": "fit_cap",
                    "requested_max_tokens": _fit.get("requested_max_tokens"),
                    "sent_max_tokens": _fit.get("sent_max_tokens"),
                    "est_prompt_tokens": _fit.get("est_prompt_tokens"),
                    "exact_prompt_tokens": _fit.get("exact_prompt_tokens"),
                    "prompt_token_source": _fit.get("prompt_token_source"),
                    "context_tokens": _fit.get("context_tokens", context_tokens or None),
                    "fit_margin_tokens": _fit.get("fit_margin_tokens"),
                    "note": "fit_cap bound: sent max_tokens capped to fit context headroom",
                })
            tool_mode = isinstance(raw_reply, dict)
            raw_tool_calls: list[dict] = []
            if tool_mode:
                reply = raw_reply.get("content") or ""
                raw_tool_calls = raw_reply.get("tool_calls") or []
            else:
                reply = raw_reply
            record({
                "t": t0, "turn": n, "kind": "reply", "text": reply,
                **({"prompt_tokens": usage_state["turn_prompt"]} if usage_state.get("turn_prompt") is not None else {}),
            })
            if tool_mode:
                record({"turn": n, "kind": "tool_calls", "tool_calls": raw_tool_calls})

            turn = Turn(n=n, reply=reply)
            turns.append(turn)
            _parse_start = time.monotonic_ns()
            seg["suppress"] += 1
            if tool_mode and raw_tool_calls:
                commands = []
                for tc in raw_tool_calls:
                    fn = tc.get("function") or {}
                    arguments = fn.get("arguments")
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except ValueError:
                            arguments = None
                    commands.append(command_from_tool_call(fn.get("name", ""), arguments, allowed_verbs))
            else:
                commands = parse(reply, allowed_verbs)
            turn.commands = commands
            seg["suppress"] -= 1
            seg["parse_ns"] = time.monotonic_ns() - _parse_start
            seg["cmd_entries"] = [
                {"verb": c.verb, "line": c.line, "executed": False, "tool_exec_ms": None}
                for c in commands
            ]

            def _append_history(pairs: list[tuple[str, Path | None]], feedback: str | None = None) -> None:
                """Append maintainer history for this turn (text or tool mode).

                VIDEO-FRAMES: with ``video_frames`` on, the turn's captured
                frames are composed into ONE video part sent after all the
                turn's results (text-only result messages otherwise); the
                captured frames themselves - and every breaker/fingerprint
                check on them - are unchanged. ffmpeg failure falls back
                to the historical per-action image parts, traced once."""
                _turn_pngs = [png for _, png in pairs if png is not None]
                _video = None
                if video_frames and _turn_pngs:
                    try:
                        _video = _timed_video_part(
                            seg, _turn_pngs, scale=screenshot_scale, grid_step=grid_step
                        )
                    except VideoEncodeError as exc:
                        record({
                            "turn": n, "kind": "video_frames_fallback",
                            "frames": len(_turn_pngs), "detail": str(exc),
                        })
                        _video = None
                if tool_mode and raw_tool_calls:
                    messages.append({"role": "assistant", "content": reply, "tool_calls": raw_tool_calls})
                    for idx, tc in enumerate(raw_tool_calls):
                        if idx < len(pairs):
                            obs_text, png = pairs[idx]
                        else:
                            obs_text, png = "(not executed - turn ended before this call)", None
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id", ""),
                            "content": obs_text,
                        })
                        if png is not None and _video is None:
                            messages.append({"role": "user", "content": [
                                {"type": "text", "text": "This is what the screen looks like after the tool was executed."},
                                _timed_image_part(seg, png, scale=screenshot_scale, grid_step=grid_step),
                            ]})
                    if _video is not None:
                        messages.append({"role": "user", "content": [
                            {"type": "text", "text": "These are the screens after this turn's actions, as one video clip in order. This is what the screen looks like after the tools were executed."},
                            _video,
                        ]})
                    if feedback is not None:
                        messages.append({"role": "user", "content": feedback})
                elif capture is None:
                    messages.append({"role": "assistant", "content": reply})
                    joined = "\n".join(o for o, _ in pairs)
                    if feedback is not None:
                        joined = f"{joined}\n{feedback}" if joined else feedback
                    messages.append({"role": "user", "content": f"Result:\n{joined}"})
                else:
                    messages.append({"role": "assistant", "content": reply})
                    for obs_text, png in pairs:
                        content: list[dict] = [{"type": "text", "text": f"Result:\n{obs_text}"}]
                        if png is not None and _video is None:
                            content.append({
                                "type": "text",
                                "text": "This is what the screen looks like after the tool was executed.",
                            })
                            content.append(_timed_image_part(seg, png, scale=screenshot_scale, grid_step=grid_step))
                        messages.append({"role": "user", "content": content})
                    if _video is not None:
                        messages.append({"role": "user", "content": [
                            {"type": "text", "text": "These are the screens after this turn's actions, as one video clip in order. This is what the screen looks like after the tools were executed."},
                            _video,
                        ]})
                    if feedback is not None:
                        messages.append({"role": "user", "content": feedback})

            if commands and not any(c.ok for c in commands):
                # HI-15, per-line (Audit A): a turn with no executable command
                # is never wholesale an answer. A rejected *known* verb (incl.
                # toolset-rejected, e.g. click under restricted tools, and
                # prose lines that merely start with a verb word) is a named
                # error - never synthesised speech. Pure unknown prose is an
                # answer only for caller-declared answer-allowed runs (voice
                # Q&A, evalharness answer-only); on action tasks it spends
                # the prose budget, then stops visibly (assumed MD-34/35).
                if any(c.verb in VERBS for c in commands) or any(
                    c.error_kind == "unknown-verb" and _looks_like_command(c.line) for c in commands
                ) or (tool_mode and raw_tool_calls):
                    # (2026-12-26) an unknown-verb COMMAND attempt (e.g.
                    # ``scroll down 3`` before scroll existed) is an error to
                    # feed back, never a spoken answer that ends the task.
                    for _ci, cmd in enumerate(commands):
                        obs = _timed_execute(seg, cmd, seg["cmd_entries"][_ci] if _ci < len(seg["cmd_entries"]) else None)  # executors refuse errored cmds untouched
                        turn.observations.append(obs)
                        record({"turn": n, "kind": "observation", "text": obs})
                        if _is_error_observation(cmd, obs):
                            pending_error, pending_error_verb = obs, cmd.verb
                    feedback = (
                        "ERROR: rejected command(s) were not executed and are never "
                        "spoken as an answer. Reply with corrected command lines only. "
                        f"Available verbs: {', '.join(VERBS)}."
                    )
                    turn.observations.append(feedback)
                    record({"turn": n, "kind": "observation", "text": feedback})
                    if spend_prose_turn(n):
                        _emit_turn(n, seg)
                        return result
                    _timed_history(seg, _append_history, [(o, None) for o in turn.observations[:len(commands)]], feedback)
                    _emit_turn(n, seg)
                    continue
                if answer_allowed:
                    # The reply is the answer (user decision, 2026-12-23).
                    # Speak/print it through the normal say path.
                    answer = reply.strip()
                    obs = _timed_execute(seg, Command(verb="say", line=f"say {answer}", args={"text": answer}))
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    result.done = True
                    result.summary = answer
                    result.stopped = "answer"
                    _emit_turn(n, seg)
                    return result
                obs = (
                    "ERROR: prose is not an action and does not finish this task. "
                    "Reply with command lines only."
                )
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if spend_prose_turn(n):
                    _emit_turn(n, seg)
                    return result
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                _emit_turn(n, seg)
                continue
            prose_streak = 0  # an executable turn resets the prose budget

            if not commands:
                if answer_allowed and reply.strip():
                    # Tool mode with a text-only reply on a Q&A-declared run
                    # (voice): the text is the answer, as in prose mode.
                    answer = reply.strip()
                    obs = _timed_execute(seg, Command(verb="say", line=f"say {answer}", args={"text": answer}))
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    result.done = True
                    result.summary = answer
                    result.stopped = "answer"
                    _emit_turn(n, seg)
                    return result
                obs = "ERROR: no command lines in your reply. Reply with command lines only."
                turn.observations.append(obs)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"Result:\n{obs}"})
                record({"turn": n, "kind": "observation", "text": obs})
                _emit_turn(n, seg)
                continue

            results: list[tuple[str, Path | None]] = []
            refused_done = False
            _waits_this_turn: set = set()
            # Snapshot-per-turn: targets are ok non-say/done calls. Per-turn
            # mode captures once at the last target (settle once); per-action
            # and video-internal modes capture at every target. Single-call
            # turns are therefore unchanged in every mode.
            _capture_targets = [i for i, c in enumerate(commands)
                                if c.ok and c.verb not in ("say", "done")]
            _capture_last = _capture_targets[-1] if _capture_targets else -1
            _pending_turn_png = False
            _pending_result_idx: int | None = None
            for _ci, cmd in enumerate(commands):
                _entry = seg["cmd_entries"][_ci] if _ci < len(seg.get("cmd_entries", [])) else None
                if cmd.ok and cmd.verb == "wait" and cmd.args.get("seconds") in _waits_this_turn:
                    # Duplicate-wait dedupe (2026-12-31 wait-loop diagnosis):
                    # same-seconds waits repeated in ONE turn are a tool-head
                    # artifact (reasoning planned one wait); skip re-sleeping.
                    obs = (f"duplicate wait {cmd.args['seconds']:g}s skipped "
                           "(already waited this turn; if the screen is still "
                           "loading, wait again next turn)")
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    results.append((obs, None))
                    continue
                if cmd.ok and cmd.verb == "wait":
                    _waits_this_turn.add(cmd.args.get("seconds"))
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
                        # MD-B1: any deferred per-turn frame is flushed
                        # after the loop (below) onto the last executed
                        # result, so the model retries looking at the
                        # post-action screen. An accepted done instead
                        # returns in-loop with no post-done frame.
                        results.append((obs, None))
                        refused_done = True
                        break
                    verified = bool(done_check(done_summary, turns)) if done_check else False
                    obs = _timed_execute(seg, cmd, _entry)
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
                    _emit_turn(n, seg)
                    return result
                # Alt+Tab MRU guard (2026-12-26): a second CONSECUTIVE
                # alt+tab only bounces between the two most recent windows;
                # refuse it (not executed) with the overview procedure so the
                # model picks super+click instead of toggling forever.
                if (
                    cmd.ok
                    and cmd.verb == "press"
                    and "".join(str(cmd.args.get("text", "")).lower().split()) == "alt+tab"
                    and prev_cmd_key == (cmd.line,)
                ):
                    obs = (
                        "ERROR: alt+tab refused: it only toggles the two most "
                        "recent windows, and you just pressed it. Press super "
                        "instead (Activities overview shows every window as a "
                        "tile), look at the frame, then click the target tile."
                    )
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "observation", "text": obs})
                    pending_error, pending_error_verb = obs, cmd.verb
                    results.append((obs, None))
                    continue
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
                        guard_png = _timed_capture(seg)
                        sent_frame = True
                        prev_frame_fp = _timed_op(seg, frame_fingerprint, guard_png)
                        prev_frame_digest = _timed_op(seg, frame_digest, guard_png)
                        if cycle_memory:
                            seen_frames.append((n, prev_frame_fp, prev_frame_digest))
                        record(
                            {"turn": n, "kind": "frame", "path": str(guard_png),
                             "where": "blind-click-guard"}
                        )
                    results.append((obs, guard_png))
                    continue
                # Enforced cycle-break (Round 4): refuse an action key that
                # has already produced cycle_block_after revisits of the same
                # state; the visited-states list tells the model its options.
                if (cycle_block_after and cmd.ok and cmd.verb not in ("say", "done")
                        and _action_key(cmd) in blocked_action_keys):
                    cycle_blocks += 1
                    obs = (
                        "ERROR: action blocked by cycle-breaker: this action has already "
                        f"led back to the same screen {cycle_block_after}+ times. "
                        f"Visited states so far: {_visited_states_text()}. Choose an "
                        "action that leads somewhere new, or finish honestly with "
                        "what you have collected."
                    )
                    turn.observations.append(obs)
                    record({"turn": n, "kind": "cycle_block", "action": str(_action_key(cmd)),
                            "text": obs})
                    pending_error, pending_error_verb = obs, cmd.verb
                    results.append((obs, None))
                    continue
                obs = _timed_execute(seg, cmd, _entry)
                turn.observations.append(obs)
                record({"turn": n, "kind": "observation", "text": obs})
                if _is_error_observation(cmd, obs):
                    pending_error, pending_error_verb = obs, cmd.verb
                elif cmd.ok and cmd.verb not in ("say", "done"):
                    pending_error = pending_error_verb = None
                    actions_ok += 1
                png = None
                if capture is not None and cmd.ok and cmd.verb not in ("say", "done"):
                    if _capture_each_action or _ci == _capture_last:
                        png = _settle_and_capture(seg, n)
                        _pending_turn_png = False
                        _pending_result_idx = None
                    else:
                        # Per-turn deferral: capture once after the last
                        # target (in-loop there, or the post-loop flush
                        # if that target is refused/skipped).
                        _pending_turn_png = True
                        _pending_result_idx = len(results)
                results.append((obs, png))

            if _pending_turn_png and capture is not None and not _capture_each_action:
                # Last static target was refused/skipped (alt+tab guard,
                # cycle-block, duplicate wait, refused done break): the
                # executed actions still get their one per-turn frame,
                # attached to the last executed result. Breaker/cycle
                # logic below consumes this same last frame per turn.
                _flush_png = _settle_and_capture(seg, n, where="per-turn-deferred")
                _pending_turn_png = False
                if _flush_png is not None and _pending_result_idx is not None and _pending_result_idx < len(results):
                    _obs_f, _ = results[_pending_result_idx]
                    results[_pending_result_idx] = (_obs_f, _flush_png)

            if refused_done:
                # Exempt a refused done from the identical-command streak
                # (Audit A): re-sending done must reach the accept path,
                # not trip no_progress.
                prev_cmd_key = None
                same_cmd_streak = 0

            if no_progress_limit and not refused_done:
                last_png = next((png for _, png in reversed(results) if png is not None), None)
                # Precompute this turn's frame change once: both the
                # scroll-progress exemption below and the streak logic use it.
                _fp_now = _timed_op(seg, frame_fingerprint, last_png) if last_png is not None else None
                _digest_now = _timed_op(seg, frame_digest, last_png) if last_png is not None else None
                _change_now: float | None = None
                if _fp_now is not None and prev_frame_fp is not None:
                    _change_now = frame_change_fraction(prev_frame_fp, _fp_now)
                elif _fp_now is None and prev_frame_fp is None and _digest_now is not None and prev_frame_digest is not None:
                    _change_now = 0.0 if _digest_now == prev_frame_digest else 1.0
                _scroll_progressed = (
                    bool(commands)
                    and all(c.verb == "scroll" for c in commands if c.ok)
                    and any(c.ok and c.verb == "scroll" for c in commands)
                    and _change_now is not None
                    and _change_now > FRAME_UNCHANGED_THRESHOLD
                )
                _wait_progressed = (
                    any(c.ok and c.verb == "wait" for c in commands)
                    and _change_now is not None
                    and _change_now > FRAME_UNCHANGED_THRESHOLD
                )
                if _wait_progressed or _scroll_progressed:
                    # HI-01 waits whose frame actually changed — and
                    # (2026-12-26) scrolls that visibly moved the screen —
                    # reset, not feed, both streaks: repeating scroll down
                    # a long page IS progress, and so is waiting for a
                    # skeleton to become content. Unchanged-frame waits
                    # fall through and count like any other command.
                    same_cmd_streak = 0
                    same_frame_streak = 0
                    prev_cmd_key = None
                    if last_png is not None:
                        prev_frame_fp = _timed_op(seg, frame_fingerprint, last_png)
                        prev_frame_digest = _timed_op(seg, frame_digest, last_png)
                else:
                    cmd_key = tuple(c.line for c in commands if c.ok)
                    if cmd_key and cmd_key == prev_cmd_key:
                        same_cmd_streak += 1
                    else:
                        same_cmd_streak = 1 if cmd_key else 0
                    prev_cmd_key = cmd_key
                    change_fraction: float | None = None
                    frame_unchanged = False
                    if last_png is not None:
                        fp = _timed_op(seg, frame_fingerprint, last_png)
                        digest = _timed_op(seg, frame_digest, last_png)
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
                    if reason and stuck_rescue and stuck_rescues < STUCK_RESCUE_MAX:
                        # IMPROVE-A stuck rescue: the 2nd-repeat warning above
                        # is appended to a success observation and was ignored
                        # in the OSWorld identical-command failures; an ERROR
                        # observation (the alt+tab refusal shape) is the text
                        # that demonstrably changes the next action. Reset the
                        # streaks and let the run continue with the current
                        # frame; the breaker still stops it once rescues spend.
                        stuck_rescues += 1
                        _repeated = "; ".join(c.line for c in commands if c.ok) or reason
                        _feedback = (
                            f"ERROR: stuck rescue {stuck_rescues}/{STUCK_RESCUE_MAX}: "
                            f"the no-progress breaker would stop this run now "
                            f"({reason}; repeated: {_repeated}). The repeated action "
                            "is refused as a plan: do the NEXT step of your plan "
                            "with a different action (look at the frame you just "
                            "received - if it shows a menu, dialog or field your "
                            "repeated action was meant to open, use it), or, if the "
                            "task outcome is already on screen, finish honestly "
                            "with done/say. Do not resend the repeated command."
                        )
                        turn.observations.append(_feedback)
                        record({"turn": n, "kind": "stuck_rescue", "rescue_number": stuck_rescues,
                                "reason": reason, "text": _feedback})
                        if results:
                            _obs_r, _png_r = results[-1]
                            results[-1] = (f"{_obs_r}\n{_feedback}", _png_r)
                        pending_error = _feedback
                        pending_error_verb = next(
                            (c.verb for c in commands if c.ok), None
                        )
                        same_cmd_streak = 0
                        same_frame_streak = 0
                        prev_cmd_key = None
                    elif reason:
                        result.stopped = "no_progress"
                        result.summary = f"no progress: {reason}"
                        record({"turn": n, "kind": "stopped", "reason": "no_progress", "detail": result.summary})
                        _emit_turn(n, seg)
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

            if cycle_memory and not refused_done:
                # REPEAT-EXP-2 cycle memory: independent of the consecutive
                # breakers above (and of wait/scroll exemptions - a reload
                # loop is made of waits and effective scrolls). Feedback
                # only, never a stop: the model decides how to break out.
                _last_png = next((png for _, png in reversed(results) if png is not None), None)
                if _last_png is not None:
                    _fp = _timed_op(seg, frame_fingerprint, _last_png)
                    _digest = _timed_op(seg, frame_digest, _last_png)
                    _matches = _timed_op(seg, _cycle_matches, n, _fp, _digest)
                    if _matches:
                        cycle_revisits += 1
                        _where = ", ".join(str(t) for t in _matches)
                        _label = "CYCLE BREAKER" if cycle_revisits >= 3 else "CYCLE MEMORY"
                        _feedback = (
                            f"{_label}: harness state memory (revisit #{cycle_revisits}): "
                            f"the screen after this action is identical to the screen at "
                            f"turn(s) {_where}. You have been here before and are looping "
                            "back through visited states. Do not repeat the navigation "
                            "that brought you here: advance to the next unvisited item, "
                            "continue in place, or finish honestly with what you have "
                            "already collected."
                        )
                        turn.observations.append(_feedback)
                        record({"turn": n, "kind": "cycle_revisit", "matches": _matches,
                                "revisit_number": cycle_revisits, "text": _feedback})
                        if results:
                            _obs, _png0 = results[-1]
                            results[-1] = (f"{_obs}\n{_feedback}", _png0)
                        if cycle_block_after:
                            _rep = min(_matches)
                            revisit_counts[_rep] = revisit_counts.get(_rep, 0) + 1
                            if revisit_counts[_rep] >= cycle_block_after:
                                for _cmd in commands:
                                    if _cmd.ok and _cmd.verb not in ("say", "done"):
                                        blocked_action_keys.add(_action_key(_cmd))
                                record({"turn": n, "kind": "cycle_block_armed", "rep": _rep,
                                        "revisits": revisit_counts[_rep],
                                        "blocked": sorted(str(k) for k in blocked_action_keys)})
                    seen_frames.append((n, _fp, _digest))

            _timed_history(seg, _append_history, results)
            _emit_turn(n, seg)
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
                    "cycle_memory": cycle_memory,
                    "cycle_revisits": cycle_revisits,
                    "cycle_block_after": cycle_block_after,
                    "cycle_blocks": cycle_blocks,
                    "stuck_rescue": stuck_rescue,
                    "stuck_rescues": stuck_rescues,
                    "elapsed_s": round(time.monotonic() - started, 3),
                    "max_turns": max_turns,
                    "max_wall_time_s": max_wall_time_s,
                    "error": f"{type(error).__name__}: {error}" if error is not None else None,
                }
            )
            trace.close()
        if lat_fh is not None:
            try:
                lat_fh.close()
            except OSError:
                pass
    return result
