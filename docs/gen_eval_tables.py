#!/usr/bin/env python3
"""Regenerate the hallucination/perception matrix in EVAL-RESULTS.md.

Stdlib only. Reads ~/projects/ai-stack/evals/results/summary.json (read-only) and
rewrites the section between the HTML GENERATED markers in EVAL-RESULTS.md.
Per-run max_tokens is read from the sibling *.meta.json when present.

Usage: python3 docs/gen_eval_tables.py   (from apps/freefall/, or anywhere)
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # apps/freefall/docs -> ~/projects/ai-stack
SUMMARY = ROOT / "evals" / "results" / "summary.json"
DOC = HERE / "EVAL-RESULTS.md"
BEGIN = "<!-- BEGIN GENERATED: hallucination-matrix -->"
END = "<!-- END GENERATED: hallucination-matrix -->"

PROFILE_LABEL = {
    "A": "A — Holo4-27B IQ3_S",
    "B": "B — Holo4-35B-A3B IQ3_XXS",
    "D": "D — Qwen3.8-27B IQ3_XXS",
    "E": "E — Qwen3.6-35B-A3B IQ3_XXS (UD)",
    "F": "F — Qwen4-35B-A3B NVFP4/Basalt",
}
BENCH_ORDER = ["pope", "mmvp", "truthfulqa", "niah"]
PROFILE_ORDER = ["A", "B", "D", "E", "F"]
MODE_ORDER = ["off", "low", "medium", "xhigh", "on"]
BASE_MAX_TOKENS = {"pope": 1024, "mmvp": 1024, "truthfulqa": 1024, "niah": 256}


def meta_max_tokens(row):
    meta = SUMMARY.parent / (Path(row["file"]).stem + ".meta.json")
    if meta.exists():
        try:
            return json.load(open(meta)).get("max_tokens")
        except Exception:
            return None
    return None


def main():
    rows = json.load(open(SUMMARY))
    rows.sort(key=lambda r: (BENCH_ORDER.index(r["bench"]) if r["bench"] in BENCH_ORDER else 99,
                             PROFILE_ORDER.index(r["profile"]) if r["profile"] in PROFILE_ORDER else 99,
                             MODE_ORDER.index(r["mode"]) if r["mode"] in MODE_ORDER else 99))
    lines = [
        "Generated from `~/projects/ai-stack/evals/results/summary.json` by "
        "`docs/gen_eval_tables.py` — do not hand-edit between the markers. "
        "Score counts truncated/unparseable answers as wrong; "
        "`acc_excl_trunc` excludes truncated rows. `max_tokens` comes from "
        "the per-run `*.meta.json` beside the summary when present.",
        "",
        "| benchmark | profile/model | thinking | score | n | trunc | invalid | acc excl. trunc | max_tokens | mean tokens | p50 wall s |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    raised = []
    for r in rows:
        mt = meta_max_tokens(r)
        if mt is not None and mt > BASE_MAX_TOKENS.get(r["bench"], 1024):
            raised.append(f"{r['bench']}/{r['profile']}-{r['mode']} ({mt})")
        excl = f"{r['acc_excl_trunc']*100:.1f}%" if r.get("acc_excl_trunc") is not None else "—"
        lines.append(
            f"| {r['bench']} | {PROFILE_LABEL.get(r['profile'], r['profile'])} | {r['mode']} "
            f"| {r['acc']*100:.1f}% | {r['n']} | {r.get('trunc', '—')} | {r.get('invalid', '—')} "
            f"| {excl} | {mt if mt is not None else '—'} "
            f"| {r['mean_tokens']:.2f} | {r['p50_wall_s']:.2f} |"
        )
    lines += ["", f"Rows: {len(rows)}. "
              + (f"Raised-budget runs (above the 1024/256 baseline): {', '.join(raised)}." if raised
                 else "No raised-budget runs present in summary.json yet.")]
    block = BEGIN + "\n" + "\n".join(lines) + "\n" + END

    text = DOC.read_text()
    if BEGIN not in text or END not in text:
        raise SystemExit(f"markers not found in {DOC}")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    DOC.write_text(head + block + tail)
    print(f"wrote {len(rows)} rows to {DOC}")


if __name__ == "__main__":
    main()
