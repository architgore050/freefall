"""freefall - bare-bones CLI.

    freefall run --text "open the calculator and compute 2+2"
    freefall run --text "describe the screen" --observe
    freefall run --text "open the calculator and compute 2+2" --live
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import brain, desktop, observe, provider
from .portal import PortalError
from .dryrun import DryRun
from .live import Live
from .model_log import ModelLog

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "holo4-27b"


def _run(args: argparse.Namespace) -> int:
    base_url = args.base_url or os.environ.get("FREEFALL_BASE_URL") or DEFAULT_BASE_URL
    stamp = time.strftime("%Y%m%dT%H%M%S")
    trace = Path(args.trace) if args.trace else Path("runs") / f"{stamp}.jsonl"
    frames = Path("runs") / "frames" / stamp
    counter = {"n": 0}
    model_log = ModelLog(run_id=stamp)

    def capture() -> Path:
        counter["n"] += 1
        png = observe.capture(frames / f"f{counter['n']:04d}.png")
        model_log.note_capture(png)
        print(f"frame: {png} ({'x'.join(map(str, observe.screen_size(png)))})")
        return png

    calls = {"n": 0}

    def chat(messages: list[dict]) -> str:
        calls["n"] += 1
        return provider.chat(
            base_url,
            args.model,
            messages,
            max_tokens=args.max_tokens,
            timeout_s=args.timeout,
            model_log=model_log,
            turn=calls["n"],
        )

    desk: desktop.Desktop | None = None
    if args.live:
        desk = desktop.Desktop()
        try:
            desk.open()
        except PortalError as exc:
            print(f"freefall: portal error: {exc}", file=sys.stderr)
            desk.close()
            return 1
        size = observe.display_size()
        print(f"screen: {size[0]}x{size[1]}")
        executor = Live(desk, size)
    else:
        executor = DryRun(trace)

    def execute(cmd) -> str:
        obs = executor.run(cmd)
        print(obs)
        return obs

    mode = "live" if args.live else "dry-run"
    print(
        f"freefall: {base_url} model={args.model} max_turns={args.max_turns} "
        f"max_tokens={args.max_tokens} mode={mode} observe={args.observe}"
    )
    print(f"trace: {trace}")
    print(f"model io: {model_log.path}")
    try:
        result = brain.run(
            args.text,
            chat,
            execute,
            max_turns=args.max_turns,
            trace_path=trace,
            capture=capture if (args.live or args.observe) else None,
            initial_frame=args.observe,
            live=args.live,
        )
    except provider.ProviderError as exc:
        print(f"freefall: provider error: {exc}", file=sys.stderr)
        return 1
    except (PortalError, observe.CaptureError) as exc:
        print(f"freefall: {exc}", file=sys.stderr)
        return 1
    finally:
        if desk is not None:
            desk.close()

    for turn in result.turns:
        print(f"--- turn {turn.n}: {len(turn.commands)} command(s)")
    if result.done:
        print(f"done: {result.summary}")
        return 0
    print("stopped: turn budget exhausted without done")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freefall", description="Bare-bones local computer-use brain")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run one task")
    run.add_argument("--text", required=True, help="the task")
    run.add_argument("--base-url", help=f"OpenAI-compatible endpoint (default {DEFAULT_BASE_URL})")
    run.add_argument("--model", default=DEFAULT_MODEL, help=f"model id (default {DEFAULT_MODEL})")
    run.add_argument("--max-turns", type=int, default=10, help="turn budget (default 10)")
    run.add_argument("--max-tokens", type=int, default=32768, help="per-reply token cap (default 32768)")
    run.add_argument("--timeout", type=float, default=120.0, help="seconds per model call (default 120)")
    run.add_argument("--trace", help="trace JSONL path (default runs/<timestamp>.jsonl)")
    run.add_argument("--live", action="store_true", help="execute commands on the real desktop (default: dry run)")
    run.add_argument("--observe", action="store_true", help="capture the screen and send it with the task")
    run.set_defaults(fn=_run)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
