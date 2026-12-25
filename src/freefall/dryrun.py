"""Dry-run executor: records every command, executes none."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .commands import Command


class DryRun:
    """Records commands to a JSONL trace and returns an observation line."""

    def __init__(self, trace_path: Path):
        self.trace_path = trace_path
        trace_path.parent.mkdir(parents=True, exist_ok=True)

    def _record(self, entry: dict) -> None:
        with self.trace_path.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")

    def run(self, cmd: Command) -> str:
        self._record(
            {
                "t": time.time(),
                "verb": cmd.verb,
                "line": cmd.line,
                "args": cmd.args,
                "error": cmd.error,
                "executed": False,
            }
        )
        if cmd.error:
            return f"[dry-run] {cmd.line!r} -> ERROR: {cmd.error} (not executed)"
        if cmd.verb == "wait":
            # Recorded only: DryRun never sleeps, or evals crawl (HI-01/Audit A).
            return f"[dry-run] wait: {cmd.args['seconds']:g}s (not slept)"
        if cmd.verb == "say":
            return f"[dry-run] say: {cmd.args['text']} (not spoken)"
        if cmd.verb == "done":
            return f"[dry-run] done: {cmd.args['text']}"
        return f"[dry-run] {cmd.line} -> recorded, NOT executed (no input backend in this build)"
