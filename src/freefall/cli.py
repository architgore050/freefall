"""freefall - bare-bones CLI.

    freefall run --text "open the calculator and compute 2+2"
    freefall run --text "describe the screen" --observe
    freefall run --text "open the calculator and compute 2+2" --live
    freefall run --text "..." --computer vm   # contained OSWorld VM (implies live VM control)
    freefall voice --live        # push-to-talk: Enter records, Enter stops
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import sys
import time
from datetime import datetime, timezone
from collections.abc import Callable
from pathlib import Path

from . import brain, evalharness, provider
from .commands import tool_schemas
from .computer import HostComputer, VmComputer
from .dryrun import DryRun
from .model_log import ModelLog

# desktop/observe/portal (dbus-next, the [portal] extra) and voice (numpy +
# sherpa-onnx/piper/edge-tts, the [voice] extra) are imported lazily inside
# the functions that need them, so `freefall --help` and a text-only dry run
# work on a core install with neither extra present.


def _portal_exceptions() -> tuple[type[BaseException], ...]:
    """(PortalError, CaptureError) when the [portal] extra is installed, else ()."""
    try:
        from .observe import CaptureError
        from .portal import PortalError
    except ImportError:
        return ()
    return (PortalError, CaptureError)

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "holo4-27b"
# Per-call timeout derivation (audit F3): profile-A decode ~117 tok/s makes a
# max_tokens=32768 reply ~280 s, plus measured 32K-compaction TTFT p95 42.9 s
# (docs/EVAL-RESULTS.md §3) => ~323 s worst case. 600 s/call covers that with
# headroom and matches the eval runner; provider.chat adds one retry on
# timeout/connection errors. (Was 120 s, which a long reply cannot fit inside.)
DEFAULT_TIMEOUT_S = 600.0


def _provider_latency_sink(path: Path):
    """One ``provider_call`` JSONL record per successful provider.chat call.

    The latency sidecar's provider segment (server ``timings`` + harness
    monotonic send/recv stamps, see provider._timings_record); brain's
    per-turn records join on turn/send_ns in a later lane. Writing never
    breaks a turn: failures are swallowed and reported on stderr once.
    """

    reported = {"done": False}

    def sink(record: dict, *, turn: int) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "v": 1,
                "kind": "provider_call",
                "turn": turn,
                "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
                **record,
            }
            with path.open("a") as fh:
                fh.write(json.dumps(entry) + "\n")
        except Exception as exc:  # a dead sidecar must not kill the turn
            if not reported["done"]:
                reported["done"] = True
                print(
                    f"freefall: latency logging to {path} failed ({type(exc).__name__}: {exc}); continuing",
                    file=sys.stderr,
                )

    return sink


def _summarizer(base_url: str, model: str, timeout_s: float, model_log, latency_sink=None, context_tokens: int | None = None, token_counter=None):
    """The compaction summarizer handed to brain.run: ONE provider.chat call
    over the dropped segment - frames included, since the screen is the main
    information in computer use - thinking off, capped at ~2048 tokens, same
    model/endpoint as the task calls. Logged via model_log like every call
    (provider.chat logs the payload/response); its turn marker is negative
    (-1, -2, ...) so summary calls never collide with task turn numbers in
    requests.jsonl. No on_usage is passed: the summary call's own prompt size
    must not become the brain's compaction-trigger reading."""
    summary_calls = {"n": 0}

    def summarize(segment: list[dict]) -> str:
        summary_calls["n"] += 1
        messages = [
            {
                "role": "system",
                "content": (
                    "You condense earlier computer-use history for a task that is "
                    "still in progress. Write a concise but complete summary that "
                    "preserves: task progress and what has already been done/actions "
                    "taken, and EVERY important visual fact from the screen frames - "
                    "visible text, numbers, analytics, labels and UI state that a "
                    "later step may need. If the segment contains an earlier "
                    "'[context compacted: summary of ...]' marker, fold it into the "
                    "new summary. Reply with the summary text only."
                ),
            },
            *segment,
            {
                "role": "user",
                "content": (
                    "Summarize the history above (including everything visible in "
                    "the screen frames) as described. Summary text only."
                ),
            },
        ]
        on_timings = None
        if latency_sink is not None:
            def on_timings(rec, _turn=-summary_calls["n"]):
                latency_sink(rec, turn=_turn)

        _kw = {}
        _params = inspect.signature(provider.chat).parameters
        if token_counter is not None and (
            "prompt_token_counter" in _params
            or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in _params.values())
        ):
            _kw["prompt_token_counter"] = token_counter
        return provider.chat(
            base_url,
            model,
            messages,
            max_tokens=2048,
            timeout_s=timeout_s,
            model_log=model_log,
            turn=-summary_calls["n"],
            thinking="off",
            on_timings=on_timings,
            context_tokens=context_tokens or None,
            **_kw,
        )

    return summarize


class _Session:
    """Chat, executor and capture wiring shared by `run` and `voice`."""

    def __init__(self, args: argparse.Namespace, speak: Callable[[str], None] | None = None):
        self.args = args
        # Injected speaker for `run` mode (say/done only). None = silent:
        # the `voice` path speaks via voice_loop instead, so it must not
        # also speak here or every answer would be said twice.
        self._speak = speak
        self.base_url = args.base_url or os.environ.get("FREEFALL_BASE_URL") or DEFAULT_BASE_URL
        # Context budget (compaction-fix): explicit --context-tokens wins
        # (0 disables compaction/capping); unset (None) resolves ONCE per
        # session from the server (/props n_ctx, else /health max_context
        # - the Basalt shape), falling back to 57344.
        _flag_ctx = getattr(args, "context_tokens", None)
        if _flag_ctx is None:
            _fetched_ctx, _ctx_source = provider.fetch_context_info(self.base_url)
            self.context_tokens = _fetched_ctx or 57_344
            self.context_source = _ctx_source or "fallback:57344"
        else:
            self.context_tokens = _flag_ctx
            self.context_source = "flag"
        # Tokenizer-exact pre-send counter (one per session; endpoint
        # probing is cached inside): server /tokenize over text parts +
        # shared-config image charges. Brain trigger and provider
        # fit-cap both read it; absence/failure degrades to the traced
        # config-charged estimate.
        self.token_counter = provider.PromptTokenCounter(
            self.base_url, model=getattr(args, "model", "") or "",
            timeout_s=min(float(getattr(args, "timeout", 600.0) or 600.0), 30.0),
        )
        stamp = time.strftime("%Y%m%dT%H%M%S")
        self.trace = Path(args.trace) if args.trace else Path("runs") / f"{stamp}.jsonl"
        self.trace.parent.mkdir(parents=True, exist_ok=True)  # brain trace needs it; DryRun did this in dry mode
        # Latency sidecar (design §3): derived from the trace path, written
        # lazily on the first successful provider call. Brain per-turn
        # records and this provider sink share the same sidecar file.
        _lat = getattr(args, "latency_path", None)
        self.latency_path = Path(_lat) if _lat else brain.latency_path_for(self.trace)
        self._latency_sink = _provider_latency_sink(self.latency_path)
        frames = Path("runs") / "frames" / stamp
        self.model_log = ModelLog(run_id=stamp)
        # Computer I/O backend (computer.py): host (default) = this desktop
        # via portals; vm = contained OSWorld VM and implies live control
        # regardless of --live. Missing attr (programmatic callers/tests
        # building a bare Namespace) defaults to host, as before.
        self.computer_kind = getattr(args, "computer", "host") or "host"
        self.is_vm = self.computer_kind == "vm"
        self.live_effective = bool(getattr(args, "live", False) or self.is_vm)
        self.computer = VmComputer(frames) if self.is_vm else HostComputer(frames)

        def capture(path: Path | None = None) -> Path:
            # Path-aware capture API (Computer.capture): an explicit path
            # writes there without persisting/noting; path=None (the brain's
            # only call shape since settle-until-stable was removed) is the
            # persistent post-settle/initial frame.
            if path is not None:
                return self.computer.capture(Path(path))
            from . import observe

            png = self.computer.capture()
            self.model_log.note_capture(png)
            print(f"frame: {png} ({'x'.join(map(str, observe.screen_size(png)))})")
            return png

        self.capture = capture

        calls = {"n": 0}
        _prov_params = inspect.signature(provider.chat).parameters
        _prov_accepts_timings = "on_timings" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )
        _prov_accepts_ctx = "context_tokens" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )
        _prov_accepts_counter = "prompt_token_counter" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )

        def chat(messages: list[dict], on_usage=None, on_timings=None):
            calls["n"] += 1
            def _forward_timings(record, _turn=calls["n"]):
                self._latency_sink(record, turn=_turn)
                if on_timings is not None:
                    on_timings(record)

            _kw = {"on_timings": _forward_timings} if _prov_accepts_timings else {}
            if _prov_accepts_ctx:
                _kw["context_tokens"] = self.context_tokens or None
            if _prov_accepts_counter:
                _kw["prompt_token_counter"] = self.token_counter
            return provider.chat(
                self.base_url,
                args.model,
                messages,
                max_tokens=args.max_tokens,
                timeout_s=args.timeout,
                model_log=self.model_log,
                turn=calls["n"],
                thinking=args.thinking,
                temperature=getattr(args, "temperature", 0.2),
                top_p=getattr(args, "top_p", None),
                top_k=getattr(args, "top_k", None),
                tools=tool_schemas() if getattr(args, "tools", False) else None,
                on_usage=on_usage,
                **_kw,
            )

        self.chat = chat

        self.summarize = _summarizer(
            self.base_url, args.model, args.timeout, self.model_log,
            latency_sink=self._latency_sink, context_tokens=self.context_tokens or None,
            token_counter=self.token_counter,
        )

        self.desk = None
        if self.live_effective:
            # host+--live: HostComputer.open() is the old branch verbatim
            # (Desktop open, display_size, screen line, Live executor).
            # vm: VmComputer.open() boots the VM (no --live needed).
            try:
                self.computer.open()
            except _portal_exceptions():
                self.computer.close()
                raise
            self.desk = getattr(self.computer, "desktop", None)
            self.executor = self.computer
        else:
            # Dry-run (host, no --live): unchanged DryRun executor path;
            # the HostComputer exists for capture (--observe) only.
            self.executor = DryRun(self.trace)

    def execute(self, cmd) -> str:
        obs = self.executor.run(cmd)
        print(obs)
        if (
            self._speak is not None
            and not getattr(self.args, "no_speak", False)
            and cmd.ok
            and cmd.verb in ("say", "done")
            and cmd.args.get("text")
        ):
            try:
                self._speak(cmd.args["text"])
            except Exception as exc:  # TTS must never break the turn
                print(f"freefall voice: TTS failed ({type(exc).__name__}: {exc}); answer shown as text", file=sys.stderr)
        return obs

    def banner(self) -> None:
        mode = "vm" if self.is_vm else ("live" if getattr(self.args, "live", False) else "dry-run")
        print(
            f"freefall: {self.base_url} model={self.args.model} max_turns={self.args.max_turns} "
            f"max_wall_time={getattr(self.args, 'max_wall_time', 600.0)} "
            f"max_tokens={self.args.max_tokens} thinking={self.args.thinking} mode={mode} observe={getattr(self.args, 'observe', False)}"
        )
        print(f"trace: {self.trace}")
        print(f"latency: {self.latency_path}")
        print(f"model io: {self.model_log.path}")
        print(f"latency: {self.latency_path}")

    def close(self) -> None:
        if getattr(self, "computer", None) is not None:
            self.computer.close()
        elif self.desk is not None:
            self.desk.close()


def _run(args: argparse.Namespace) -> int:
    try:
        from . import voice

        speak = voice.TTS().speak
    except ImportError:  # [voice] extra absent: text-only run stays silent
        speak = None
    try:
        session = _Session(args, speak=speak)
    except _portal_exceptions() as exc:
        print(f"freefall: portal error: {exc}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ImportError) as exc:  # e.g. VM boot/docker/deps unavailable
        print(f"freefall: computer error: {exc} (host live/observe needs the [portal] extra; VM backend needs the OSWorld venv deps: run via evals/osworld/.venv/bin/python)", file=sys.stderr)
        return 1

    session.banner()
    # HI-20: one-line session-start record in the model-io dir, written at
    # run entry so even a first-call failure is diagnosable from artifacts.
    session.model_log.session_start(
        task_sha256=hashlib.sha256(args.text.encode()).hexdigest(),
        mode="vm" if session.is_vm else ("live" if args.live else "dry-run"),
        model=args.model,
        base_url=session.base_url,
        max_turns=args.max_turns,
        max_wall_time_s=args.max_wall_time,
        max_tokens=args.max_tokens,
        context_tokens=session.context_tokens,
        context_source=session.context_source,
        thinking=args.thinking,
        observe=args.observe,
        trace=str(session.trace),
        short_commands=getattr(args, "short_commands", False),
        per_action_frames=getattr(args, "per_action_frames", False),
        batch_capture=getattr(args, "batch_capture", False),
        screenshot_scale=getattr(args, "screenshot_scale", 1.0),
        **({"computer": "vm"} if session.is_vm else {}),
    )
    try:
        result = brain.run(
            args.text,
            session.chat,
            session.execute,
            max_turns=args.max_turns,
            trace_path=session.trace,
            latency_path=session.latency_path,
            latency_header={
                "model": args.model,
                "base_url": session.base_url,
                "thinking": args.thinking,
                "computer": session.computer_kind,
            },
            capture=session.capture if (session.live_effective or args.observe) else None,
            # HI-16: initial_frame omitted (None) - default-on with capture.
            live=session.live_effective,
            max_wall_time_s=args.max_wall_time,
            compact_threshold_tokens=args.compact_threshold_tokens,
            context_tokens=session.context_tokens,
            planned_max_tokens=args.max_tokens,
            token_counter=session.token_counter.count,
            model=args.model,
            summarize=session.summarize,
            tools_mode=getattr(args, "tools", False),
            per_action_frames=True if getattr(args, "per_action_frames", False) else None,
            batch_capture=getattr(args, "batch_capture", False),
            video_frames=getattr(args, "video_frames", False),
            # MD-35 (assumed): `run` is action-required by default; a Q&A
            # caller (describe-screen) declares --answer-allowed.
            answer_allowed=args.answer_allowed,
            traversal_prompt=getattr(args, "traversal_prompt", False),
            cycle_memory=getattr(args, "cycle_memory", False),
            settle_s=getattr(args, "settle_s", None),
            numbers_first_prompt=getattr(args, "numbers_first_prompt", False),
            cycle_block_after=getattr(args, "cycle_block_after", 0),
            stuck_rescue=getattr(args, "stuck_rescue", False),
            short_commands=getattr(args, "short_commands", False),
            screenshot_scale=getattr(args, "screenshot_scale", 1.0),
            grid_step=_grid_step(args),
        )
    except provider.ProviderError as exc:
        print(f"freefall: provider error: {exc}", file=sys.stderr)
        return 1
    except (*_portal_exceptions(), RuntimeError) as exc:
        print(f"freefall: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    for turn in result.turns:
        print(f"--- turn {turn.n}: {len(turn.commands)} command(s)")
    # MD-20 (assumed): an unverified done on an action task is not success -
    # it exits non-zero; only a verified done or an answer exits 0.
    if result.stopped == "done_unverified":
        print(f"done_unverified: {result.summary}")
        return 1
    if result.done:
        print(f"done: {result.summary}")
        return 0
    print(f"stopped: {result.stopped}" + (f" ({result.summary})" if result.summary else ""))
    return 1


def _voice(args: argparse.Namespace) -> int:
    try:
        from . import voice
    except ImportError as exc:
        print(f"freefall: voice needs the [voice] extra (pip install 'freefall[voice]'): {exc}", file=sys.stderr)
        return 1
    try:
        session = _Session(args)
    except _portal_exceptions() as exc:
        print(f"freefall: portal error: {exc}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ImportError) as exc:  # e.g. VM boot/docker/deps unavailable
        print(f"freefall: computer error: {exc} (host live/observe needs the [portal] extra; VM backend needs the OSWorld venv deps: run via evals/osworld/.venv/bin/python)", file=sys.stderr)
        return 1

    session.banner()
    session.model_log.session_start(
        mode="voice",
        model=args.model,
        base_url=session.base_url,
        max_turns=args.max_turns,
        max_wall_time_s=args.max_wall_time,
        max_tokens=args.max_tokens,
        context_tokens=session.context_tokens,
        context_source=session.context_source,
        thinking=args.thinking,
        observe=args.observe,
        trace=str(session.trace),
        short_commands=getattr(args, "short_commands", False),
        per_action_frames=getattr(args, "per_action_frames", False),
        batch_capture=getattr(args, "batch_capture", False),
        screenshot_scale=getattr(args, "screenshot_scale", 1.0),
        **({"computer": "vm"} if session.is_vm else {}),
    )
    try:
        return voice.voice_loop(
            ask=input,
            recorder=voice.Recorder(),
            transcribe=voice.STT().transcribe,
            speak=voice.TTS().speak,
            chat=session.chat,
            execute=session.execute,
            capture=session.capture if (session.live_effective or args.observe) else None,
            # HI-16: initial_frame omitted - default-on with capture.
            live=session.live_effective,
            max_turns=args.max_turns,
            trace_path=session.trace,
            max_wall_time_s=args.max_wall_time,
            compact_threshold_tokens=args.compact_threshold_tokens,
            context_tokens=session.context_tokens,
            planned_max_tokens=args.max_tokens,
            token_counter=session.token_counter.count,
            model=args.model,
            summarize=session.summarize,
            tools_mode=getattr(args, "tools", False),
            per_action_frames=True if getattr(args, "per_action_frames", False) else None,
            batch_capture=getattr(args, "batch_capture", False),
            video_frames=getattr(args, "video_frames", False),
            traversal_prompt=getattr(args, "traversal_prompt", False),
            cycle_memory=getattr(args, "cycle_memory", False),
            settle_s=getattr(args, "settle_s", None),
            numbers_first_prompt=getattr(args, "numbers_first_prompt", False),
            cycle_block_after=getattr(args, "cycle_block_after", 0),
            stuck_rescue=getattr(args, "stuck_rescue", False),
            short_commands=getattr(args, "short_commands", False),
            screenshot_scale=getattr(args, "screenshot_scale", 1.0),
            grid_step=_grid_step(args),
        )
    except (provider.ProviderError, *_portal_exceptions(), RuntimeError) as exc:
        print(f"freefall: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()


def _evalharness(args: argparse.Namespace) -> int:
    names = [a.strip() for a in args.ablation.split(",") if a.strip()] if args.ablation else []
    known = {a.name: a for a in evalharness.ABLATIONS}
    unknown = [n for n in names if n not in known]
    if unknown:
        print(f"freefall evalharness: unknown ablation(s) {unknown} (want {sorted(known)})", file=sys.stderr)
        return 2
    ablations = tuple(known[n] for n in names) if names else evalharness.ABLATIONS
    latency_path = Path(args.latency_out) if getattr(args, "latency_out", None) else None

    if args.live:
        base_url = args.base_url or os.environ.get("FREEFALL_BASE_URL") or DEFAULT_BASE_URL
        _flag_ctx = getattr(args, "context_tokens", None)
        if _flag_ctx is None:
            _fetched_ctx, _ctx_source = provider.fetch_context_info(base_url)
            eval_context_tokens = _fetched_ctx or 57_344
            eval_context_source = _ctx_source or "fallback:57344"
        else:
            eval_context_tokens = _flag_ctx
            eval_context_source = "flag"
        eval_token_counter = provider.PromptTokenCounter(
            base_url, model=args.model or "",
            timeout_s=min(float(args.timeout or 600.0), 30.0),
        )
        stamp = time.strftime("%Y%m%dT%H%M%S")
        if latency_path is None:
            latency_path = Path("runs") / f"{stamp}-evalharness.latency.jsonl"
        model_log = ModelLog(run_id=f"{stamp}-evalharness")
        frames_dir = Path("runs") / "frames" / f"{stamp}-evalharness"
        # Latency sidecar (design §3): runs/<stamp>-evalharness.latency.jsonl,
        # one provider_call record per successful model call, in call order.
        latency_path = Path("runs") / f"{stamp}-evalharness.latency.jsonl"
        latency_sink = _provider_latency_sink(latency_path)
        calls = {"n": 0}
        tool_state: dict = {"allowed": None}
        _prov_params = inspect.signature(provider.chat).parameters
        _prov_accepts_timings = "on_timings" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )
        _prov_accepts_ctx = "context_tokens" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )
        _prov_accepts_counter = "prompt_token_counter" in _prov_params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in _prov_params.values()
        )

        def chat(messages: list[dict], on_usage=None, on_timings=None):
            calls["n"] += 1
            def _forward_timings(record, _turn=calls["n"]):
                latency_sink(record, turn=_turn)
                if on_timings is not None:
                    on_timings(record)

            _kw = {"on_timings": _forward_timings} if _prov_accepts_timings else {}
            if _prov_accepts_ctx:
                _kw["context_tokens"] = eval_context_tokens or None
            if _prov_accepts_counter:
                _kw["prompt_token_counter"] = eval_token_counter
            return provider.chat(
                base_url,
                args.model,
                messages,
                max_tokens=args.max_tokens,
                timeout_s=args.timeout,
                model_log=model_log,
                turn=calls["n"],
                thinking=args.thinking,
                temperature=getattr(args, "temperature", 0.2),
                top_p=getattr(args, "top_p", None),
                top_k=getattr(args, "top_k", None),
                tools=tool_schemas(tool_state["allowed"]) if getattr(args, "tools", False) else None,
                on_usage=on_usage,
                **_kw,
            )

        model_log.session_start(
            mode="evalharness-live",
            model=args.model,
            base_url=base_url,
            max_turns=args.max_turns,
            max_tokens=args.max_tokens,
            context_tokens=eval_context_tokens,
            context_source=eval_context_source,
            thinking=args.thinking,
            ablations=[a.name for a in ablations],
            cycle_memory=getattr(args, "cycle_memory", False),
            numbers_first_prompt=getattr(args, "numbers_first_prompt", False),
            stuck_rescue=getattr(args, "stuck_rescue", False),
        )

        def capture_factory(task, ablation):
            if not (ablation.needs_capture or getattr(args, "per_action_frames", False)):
                return None
            counter = {"n": 0}

            def capture(path: Path | None = None) -> Path:
                # Explicit path writes without persisting/noting; None
                # (the brain's call shape) = persistent frame.
                if path is not None:
                    return observe.capture(Path(path))
                counter["n"] += 1
                png = observe.capture(frames_dir / f"{task.id}-{counter['n']:04d}.png")
                model_log.note_capture(png)
                return png

            return capture

        rows = evalharness.run_all(
            lambda task: chat,
            ablations=ablations,
            provider_name="live",
            max_turns=args.max_turns,
            capture_factory=capture_factory,
            thinking=args.thinking,
            tool_state=tool_state if getattr(args, "tools", False) else None,
            batch_capture=getattr(args, "batch_capture", False),
            per_action_frames=True if getattr(args, "per_action_frames", False) else None,
            summarize=_summarizer(base_url, args.model, args.timeout, model_log, latency_sink=latency_sink, context_tokens=eval_context_tokens or None, token_counter=eval_token_counter),
            context_tokens=eval_context_tokens,
            planned_max_tokens=args.max_tokens,
            token_counter=eval_token_counter.count,
            model=args.model,
            video_frames=getattr(args, "video_frames", False),
            cycle_memory=getattr(args, "cycle_memory", False),
            numbers_first_prompt=getattr(args, "numbers_first_prompt", False),
            stuck_rescue=getattr(args, "stuck_rescue", False),
            grid_step=_grid_step(args),
            latency_path=latency_path,
            latency_header={
                "model": args.model,
                "base_url": base_url,
                "thinking": args.thinking,
                "computer": "dryrun",
            },
        )
        print(f"latency: {latency_path}")
        print(f"model io: {model_log.path}")
        print(f"latency: {latency_path}")
    else:
        if latency_path is None:
            latency_path = Path("runs") / f"evalharness-mock-{time.strftime('%Y%m%dT%H%M%S')}.latency.jsonl"
        tmp = Path("runs") / "evalharness-frames"
        rows = evalharness.run_all(
            evalharness.mock_chat_factory,
            ablations=ablations,
            provider_name="mock",
            max_turns=args.max_turns,
            thinking=args.thinking,
            capture_factory=lambda task, ab: evalharness.fake_capture(tmp / f"{task.id}.png")
            if ab.needs_capture or getattr(args, "per_action_frames", False)
            else None,
            cycle_memory=getattr(args, "cycle_memory", False),
            numbers_first_prompt=getattr(args, "numbers_first_prompt", False),
            stuck_rescue=getattr(args, "stuck_rescue", False),
            per_action_frames=True if getattr(args, "per_action_frames", False) else None,
            video_frames=getattr(args, "video_frames", False),
            grid_step=_grid_step(args),
            latency_path=latency_path,
        )
        print(f"latency: {latency_path}")

    out = Path(args.out) if args.out else Path("runs") / f"evalharness-{time.strftime('%Y%m%dT%H%M%S')}.jsonl"
    summary = evalharness.write_rows(rows, out)
    print(f"rows: {out} ({len(rows)})")
    print(f"summary: {summary}")
    print(summary.read_text())
    return 0


def _screenshot_scale(text: str) -> float:
    """argparse type: VIDEO-IMPL scale must be in (0, 1] (1.0 = full size)."""
    value = float(text)
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError(f"screenshot scale must be in (0, 1], got {text}")
    return value


def _grid_step(args: argparse.Namespace) -> int | None:
    """Effective grid step for --grid-overlay (IMPROVE-F adoption).

    Explicit --grid-overlay/--no-grid-overlay always wins. Unset (None):
    on only for Basalt F (Qwen4-35B-A3B) with thinking on - the one cell
    with a measured ScreenSpot gain (F-on fewshot 73.9% -> 88.9%, control
    reproduced 74.8%; F-off was neutral +0.7pt and stays ungridded)."""
    overlay = getattr(args, "grid_overlay", None)
    if overlay is None:
        model = str(getattr(args, "model", "")).lower()
        overlay = (
            getattr(args, "thinking", "off") != "off"
            and any(m in model for m in provider._BASALT_F_MODEL_IDS)
        )
    return 100 if overlay else None


def _session_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--base-url", help=f"OpenAI-compatible endpoint (default {DEFAULT_BASE_URL})")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"model id (default {DEFAULT_MODEL})")
    # Audit F4: was a placeholder 10 (old stack ran 25-30 + 300s after being
    # cut mid-task). Product default is now 100 turns OR 600s wall-clock per
    # task, whichever ends first, plus brain.run's no-progress breaker.
    p.add_argument("--max-turns", type=int, default=500, help="turn budget per task (default 500)")
    p.add_argument("--max-wall-time", type=float, default=3600.0, help="wall-clock cap per task in seconds, 0 disables (default 3600)")
    p.add_argument("--compact-threshold-tokens", type=int, default=40000, help="compact history when the server-reported prompt_tokens reach this (estimated tokens only as fallback when no usage is reported), 0 disables (default 40000)")
    p.add_argument("--context-tokens", type=int, default=None, help="hard server context budget in tokens; unset (default) resolves once per session from server /props n_ctx else /health max_context, fallback 57344; explicit value wins, 0 disables compaction; compaction/headroom checks use the exact pre-send tokenize count (else last prompt_tokens) + planned --max-tokens + margin vs this budget")
    p.add_argument("--max-tokens", type=int, default=32768, help="per-reply token cap (default 32768)")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help=f"seconds per model call (default {DEFAULT_TIMEOUT_S:.0f})")
    p.add_argument("--trace", help="trace JSONL path (default runs/<timestamp>.jsonl)")
    p.add_argument("--live", action="store_true", help="execute commands on the real desktop (host computer only; --computer vm always controls the VM) (default: dry run)")
    p.add_argument("--computer", choices=("host", "vm"), default="host", help="desktop I/O backend (default host): host = this desktop via portals (with --live); vm = contained OSWorld VM (docker) -- implies live VM control regardless of --live, for safe error reproduction/testing")
    p.add_argument("--observe", action="store_true", help="capture the screen and send it with the task")
    p.add_argument("--thinking", choices=provider.THINKING_MODES, default="off", help="thinking mode sent with every call (default off; on=xhigh)")
    p.add_argument("--temperature", type=float, default=0.2, help="sampling temperature sent with every call (default 0.2; REPEAT-EXP-2 ablation)")
    p.add_argument("--top-p", type=float, default=None, help="nucleus top_p; omitted from the wire unless set (REPEAT-EXP-2 ablation)")
    p.add_argument("--top-k", type=int, default=None, help="top_k; omitted from the wire unless set (REPEAT-EXP-2 ablation)")
    p.add_argument("--tools", action="store_true", help="use JSON tool calling instead of text command lines (experimental A/B; default: text grammar)")
    p.add_argument("--per-action-frames", action="store_true", help="capture after every ok action instead of the default ONE frame after each turn (after the turn's last ok action, settle once)")
    p.add_argument("--batch-capture", action="store_true", help="deprecated alias: default is now ONE frame after each turn; accepted as a no-op (per-action/video modes win)")
    p.add_argument("--video-frames", action="store_true", help="send each turn's post-action frames as ONE video clip (Basalt video_url) instead of images; frames still captured per action internally for breakers/fingerprints, ffmpeg failure falls back to images (default OFF = one image after each turn)")
    p.add_argument("--traversal-prompt", action="store_true", help="append systematic-traversal / identical-screen rules to the system prompt (REPEAT-EXP-2 ablation)")
    # REPEAT-EXP-2 combo (confirmation §12.3-12.4 + flip-check 2026-12-28):
    # cycle-memory DEFAULT ON for run/voice; numbers-first reverted to
    # opt-in by overfit-audit 2026-12-30 (fitted-to-bench, never isolated).
    # Thinking stays OFF (combo-nothinking == combo in the confirmation).
    # Opt out with --no-cycle-memory. Settle-until-stable was REMOVED
    # (docs/report-inputs/frame-matching.md): no pixel-only rule separates
    # ambient change from loading across scenarios; fixed settle-s plus
    # the model's `wait` verb is the design.
    p.add_argument("--cycle-memory", action=argparse.BooleanOptionalAction, default=True, help="feed back CYCLE MEMORY when a post-action frame revisits a non-consecutive earlier screen (default on; --no-cycle-memory restores off)")
    p.add_argument("--settle-s", type=float, default=None, help="fixed post-action settle wait before capture in seconds (default 0.5 = SETTLE_S)")
    p.add_argument("--numbers-first-prompt", action=argparse.BooleanOptionalAction, default=False, help="append numbers-first traversal rules (prefer already-visible numbers over opening every item; default OFF per overfit-audit 2026-12-30: fitted-to-bench, never isolated; --numbers-first-prompt opts in)")
    p.add_argument("--cycle-block-after", type=int, default=0, help="block an action key after it has produced this many revisits of the same state (0=off; requires --cycle-memory; REPEAT-EXP-2 Round-4 ablation)")
    p.add_argument("--stuck-rescue", action="store_true", help="instead of stopping at the no-progress breaker, reset the streaks up to 2x per run with an ERROR observation naming the repeated command (IMPROVE-A ablation; default off)")
    p.add_argument("--short-commands", action="store_true", help="ask the model for FlashCUA clicks (click!X,Y) instead of spaced text clicks (VIDEO-IMPL ablation; incompatible with --tools)")
    p.add_argument("--screenshot-scale", type=_screenshot_scale, default=1.0, help="downsize screenshots sent to the model by this factor, 0.5 = half width+height like the FlashCUA video (default 1.0 = full size; VIDEO-IMPL ablation)")
    p.add_argument("--grid-overlay", action=argparse.BooleanOptionalAction, default=None, help="draw a labeled 100-unit 0-1000 coordinate grid onto screenshots sent to the model (default: on only for Basalt F with thinking on, per IMPROVE-F ScreenSpot measurement; --no-grid-overlay restores off)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freefall", description="Bare-bones local computer-use brain")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run one task")
    run.add_argument("--text", required=True, help="the task")
    run.add_argument("--answer-allowed", action="store_true", help="allow a prose reply to finish the task as the answer (Q&A tasks; default: action-required)")
    run.add_argument("--no-speak", action="store_true", help="do not speak say/done answers (default: speak them via TTS, Edge with Piper fallback)")
    _session_flags(run)
    run.set_defaults(fn=_run)

    voice_cmd = sub.add_parser("voice", help="push-to-talk voice session (Enter records, Enter stops)")
    _session_flags(voice_cmd)
    voice_cmd.set_defaults(fn=_voice)

    eval_cmd = sub.add_parser("evalharness", help="scripted tasks through brain.run, scored (mock by default)")
    eval_cmd.add_argument("--live", action="store_true", help="real model via the provider (default: scripted mock)")
    eval_cmd.add_argument("--base-url", help=f"OpenAI-compatible endpoint (default {DEFAULT_BASE_URL})")
    eval_cmd.add_argument("--model", default=DEFAULT_MODEL, help=f"model id (default {DEFAULT_MODEL})")
    eval_cmd.add_argument("--max-turns", type=int, default=5, help="turn budget per task (default 5; eval protocol, not the product budget)")
    eval_cmd.add_argument("--max-tokens", type=int, default=32768, help="per-reply token cap (default 32768)")
    eval_cmd.add_argument("--context-tokens", type=int, default=None, help="server context budget; unset (--live) resolves from /props n_ctx else /health max_context once, fallback 57344; 0 disables compaction (live only)")
    eval_cmd.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help=f"seconds per model call (default {DEFAULT_TIMEOUT_S:.0f})")
    eval_cmd.add_argument("--thinking", choices=provider.THINKING_MODES, default="off", help="thinking mode sent with every call and recorded per row (default off; on=xhigh)")
    eval_cmd.add_argument("--temperature", type=float, default=0.2, help="sampling temperature (default 0.2)")
    eval_cmd.add_argument("--top-p", type=float, default=None, help="top_p; omitted unless set")
    eval_cmd.add_argument("--top-k", type=int, default=None, help="top_k; omitted unless set")
    eval_cmd.add_argument("--tools", action="store_true", help="JSON tool calling instead of text grammar (--live only; mock unaffected)")
    eval_cmd.add_argument("--per-action-frames", action="store_true", help="capture after every ok action instead of the default one frame per turn (overrides ablation per_action_frames)")
    eval_cmd.add_argument("--batch-capture", action="store_true", help="deprecated alias: one frame per turn is now the default; accepted as a no-op")
    eval_cmd.add_argument("--video-frames", action="store_true", help="send each turn's post-action frames as one video clip instead of images (default OFF)")
    eval_cmd.add_argument("--cycle-memory", action=argparse.BooleanOptionalAction, default=True, help="feed back CYCLE MEMORY on non-consecutive frame revisits (same flag/defaults as run/voice; --no-cycle-memory for combo-off)")
    eval_cmd.add_argument("--numbers-first-prompt", action=argparse.BooleanOptionalAction, default=False, help="append numbers-first traversal rules (same flag/defaults as run/voice; default OFF per overfit-audit 2026-12-30)")
    eval_cmd.add_argument("--grid-overlay", action=argparse.BooleanOptionalAction, default=None, help="draw a labeled 100-unit 0-1000 coordinate grid onto screenshots sent to the model (same default rule as run/voice; --no-grid-overlay restores off)")
    eval_cmd.add_argument("--stuck-rescue", action="store_true", help="reset no-progress streaks up to 2x per run with an ERROR observation instead of stopping (IMPROVE-A ablation; default off)")
    eval_cmd.add_argument("--ablation", help="comma list to run only these (default: all)")
    eval_cmd.add_argument("--latency-out", help="latency sidecar JSONL path (default runs/<stamp>-evalharness.latency.jsonl; mock: runs/evalharness-mock-<stamp>.latency.jsonl)")
    eval_cmd.add_argument("--out", help="JSONL output (default runs/evalharness-<timestamp>.jsonl)")
    eval_cmd.set_defaults(fn=_evalharness)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
