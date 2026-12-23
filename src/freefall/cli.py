"""freefall - bare-bones CLI.

    freefall run --text "open the calculator and compute 2+2"
    freefall run --text "describe the screen" --observe
    freefall run --text "open the calculator and compute 2+2" --live
    freefall voice --live        # push-to-talk: Enter records, Enter stops
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import brain, desktop, observe, provider, voice
from .portal import PortalError
from .dryrun import DryRun
from .live import Live
from .model_log import ModelLog

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "holo4-27b"


class _Session:
    """Chat, executor and capture wiring shared by `run` and `voice`."""

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.base_url = args.base_url or os.environ.get("FREEFALL_BASE_URL") or DEFAULT_BASE_URL
        stamp = time.strftime("%Y%m%dT%H%M%S")
        self.trace = Path(args.trace) if args.trace else Path("runs") / f"{stamp}.jsonl"
        frames = Path("runs") / "frames" / stamp
        counter = {"n": 0}
        self.model_log = ModelLog(run_id=stamp)

        def capture() -> Path:
            counter["n"] += 1
            png = observe.capture(frames / f"f{counter['n']:04d}.png")
            self.model_log.note_capture(png)
            print(f"frame: {png} ({'x'.join(map(str, observe.screen_size(png)))})")
            return png

        self.capture = capture

        calls = {"n": 0}

        def chat(messages: list[dict]) -> str:
            calls["n"] += 1
            return provider.chat(
                self.base_url,
                args.model,
                messages,
                max_tokens=args.max_tokens,
                timeout_s=args.timeout,
                model_log=self.model_log,
                turn=calls["n"],
            )

        self.chat = chat

        self.desk: desktop.Desktop | None = None
        if args.live:
            self.desk = desktop.Desktop()
            try:
                self.desk.open()
            except PortalError:
                self.desk.close()
                raise
            size = observe.display_size()
            print(f"screen: {size[0]}x{size[1]}")
            self.executor: DryRun | Live = Live(self.desk, size)
        else:
            self.executor = DryRun(self.trace)

    def execute(self, cmd) -> str:
        obs = self.executor.run(cmd)
        print(obs)
        return obs

    def banner(self) -> None:
        mode = "live" if self.args.live else "dry-run"
        print(
            f"freefall: {self.base_url} model={self.args.model} max_turns={self.args.max_turns} "
            f"max_tokens={self.args.max_tokens} mode={mode} observe={self.args.observe}"
        )
        print(f"trace: {self.trace}")
        print(f"model io: {self.model_log.path}")

    def close(self) -> None:
        if self.desk is not None:
            self.desk.close()


def _run(args: argparse.Namespace) -> int:
    try:
        session = _Session(args)
    except PortalError as exc:
        print(f"freefall: portal error: {exc}", file=sys.stderr)
        return 1

    session.banner()
    try:
        result = brain.run(
            args.text,
            session.chat,
            session.execute,
            max_turns=args.max_turns,
            trace_path=session.trace,
            capture=session.capture if (args.live or args.observe) else None,
            initial_frame=args.live or args.observe,
            live=args.live,
        )
    except provider.ProviderError as exc:
        print(f"freefall: provider error: {exc}", file=sys.stderr)
        return 1
    except (PortalError, observe.CaptureError) as exc:
        print(f"freefall: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    for turn in result.turns:
        print(f"--- turn {turn.n}: {len(turn.commands)} command(s)")
    if result.done:
        print(f"done: {result.summary}")
        return 0
    print("stopped: turn budget exhausted without done")
    return 1


def _voice(args: argparse.Namespace) -> int:
    try:
        session = _Session(args)
    except PortalError as exc:
        print(f"freefall: portal error: {exc}", file=sys.stderr)
        return 1

    session.banner()
    try:
        return voice.voice_loop(
            ask=input,
            recorder=voice.Recorder(),
            transcribe=voice.STT().transcribe,
            speak=voice.TTS().speak,
            chat=session.chat,
            execute=session.execute,
            capture=session.capture if (args.live or args.observe) else None,
            initial_frame=args.live or args.observe,
            live=args.live,
            max_turns=args.max_turns,
            trace_path=session.trace,
        )
    except (provider.ProviderError, PortalError, observe.CaptureError) as exc:
        print(f"freefall: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()


def _session_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--base-url", help=f"OpenAI-compatible endpoint (default {DEFAULT_BASE_URL})")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"model id (default {DEFAULT_MODEL})")
    p.add_argument("--max-turns", type=int, default=10, help="turn budget (default 10)")
    p.add_argument("--max-tokens", type=int, default=32768, help="per-reply token cap (default 32768)")
    p.add_argument("--timeout", type=float, default=120.0, help="seconds per model call (default 120)")
    p.add_argument("--trace", help="trace JSONL path (default runs/<timestamp>.jsonl)")
    p.add_argument("--live", action="store_true", help="execute commands on the real desktop (default: dry run)")
    p.add_argument("--observe", action="store_true", help="capture the screen and send it with the task")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freefall", description="Bare-bones local computer-use brain")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run one task")
    run.add_argument("--text", required=True, help="the task")
    _session_flags(run)
    run.set_defaults(fn=_run)

    voice_cmd = sub.add_parser("voice", help="push-to-talk voice session (Enter records, Enter stops)")
    _session_flags(voice_cmd)
    voice_cmd.set_defaults(fn=_voice)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
