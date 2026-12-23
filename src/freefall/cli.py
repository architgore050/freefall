"""freefall - bare-bones CLI.

    freefall run --text "open the calculator and compute 2+2"
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from . import brain, provider
from .dryrun import DryRun

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "holo4-27b"


def _run(args: argparse.Namespace) -> int:
    base_url = args.base_url or os.environ.get("FREEFALL_BASE_URL") or DEFAULT_BASE_URL
    trace = Path(args.trace) if args.trace else Path("runs") / f"{time.strftime('%Y%m%dT%H%M%S')}.jsonl"

    def chat(messages: list[dict]) -> str:
        return provider.chat(
            base_url,
            args.model,
            messages,
            max_tokens=args.max_tokens,
            timeout_s=args.timeout,
        )

    executor = DryRun(trace)

    def execute(cmd) -> str:
        obs = executor.run(cmd)
        print(obs)
        return obs

    print(f"freefall: {base_url} model={args.model} max_turns={args.max_turns} max_tokens={args.max_tokens}")
    print(f"trace: {trace}")
    try:
        result = brain.run(
            args.text,
            chat,
            execute,
            max_turns=args.max_turns,
            trace_path=trace,
        )
    except provider.ProviderError as exc:
        print(f"freefall: provider error: {exc}", file=sys.stderr)
        return 1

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
    run.set_defaults(fn=_run)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
