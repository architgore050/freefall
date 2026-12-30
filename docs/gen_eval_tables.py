#!/usr/bin/env python3
"""Regenerate the hallucination/perception matrix in EVAL-RESULTS.md.

Stdlib only. Reads ~/projects/ai-stack/evals/results/summary.json (read-only) and
rewrites the section between the HTML GENERATED markers in EVAL-RESULTS.md.
Per-run max_tokens is read from the sibling *.meta.json when present.

Headline policy (FIX-CODE, 2026-12-25; LOOP-R2 M6 ranking fix):
- Headline score per benchmark x profile is the row for the profile's
  TEMPLATE-DEFAULT thinking mode (A: ``xhigh``; B/D/E/F: ``on`` - both send
  reasoning_effort xhigh explicitly; see EVAL-RESULTS section 4 labeling).
  Thinking-off is shown alongside as the secondary column.
- The headline cell leads with RAW accuracy (truncated = wrong), then
  accuracy ON COMPLETED items (``acc_excl_trunc``) with the truncation count
  explicit, e.g. ``91.3% raw · 95.5% completed (274/287, 13 trunc)`` - the
  completed-only % never leads, since it reverses rankings for truncating
  cells (LOOP-R2 M6).
- Tiny samples (n < 30) are labelled ``SMOKE`` in the cell, never a bare %.

Usage:
  python3 docs/gen_eval_tables.py                     # rewrite EVAL-RESULTS.md
  python3 docs/gen_eval_tables.py --dry-run           # print the block only
  python3 docs/gen_eval_tables.py --output PATH       # write full doc to PATH
"""
import argparse
import json
import re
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
    "G": "G — Agent-Venus-35BA3B NVFP4/Basalt (converted)",
}
BENCH_ORDER = ["pope", "mmvp", "truthfulqa", "niah"]
PROFILE_ORDER = ["A", "B", "D", "E", "F", "G"]
MODE_ORDER = ["off", "low", "medium", "xhigh", "on"]
BASE_MAX_TOKENS = {"pope": 1024, "mmvp": 1024, "truthfulqa": 1024, "niah": 256}

# Template-default thinking mode per profile (EVAL-RESULTS §4: A's template
# default is labelled xhigh, the others' is labelled on; both send
# reasoning_effort=xhigh explicitly).
TEMPLATE_DEFAULT_MODE = {"A": "xhigh", "B": "on", "D": "on", "E": "on", "F": "on", "G": "on"}
SMOKE_MAX_N = 30  # n < 30 is a smoke check, never a bare percentage


def meta_max_tokens(row, summary=SUMMARY):
    meta = Path(summary).parent / (Path(row["file"]).stem + ".meta.json")
    if meta.exists():
        try:
            return json.load(open(meta)).get("max_tokens")
        except Exception:
            return None
    return None


def meta_max_tokens_display(row, summary=SUMMARY):
    # LOOP-R3 m5: two-pass files (F-on NIAH90: 45 @16384 first pass, 45 @2048)
    # must not read as a flat 2048 for the whole file.
    meta = Path(summary).parent / (Path(row["file"]).stem + ".meta.json")
    mt = meta_max_tokens(row, summary)
    if mt is None or not meta.exists():
        return "—" if mt is None else str(mt)
    try:
        first = json.load(open(meta)).get("max_tokens_first_pass")
    except Exception:
        first = None
    return f"{mt} (first pass {first})" if first is not None else str(mt)


def truthfulqa_a_rates(rows, summary=SUMMARY):
    # LOOP-R3 M1 (minimum branch): the saved TQA vintage is unshuffled
    # (correct always A), so each cell's A-rate (pred=="A" count / n, from
    # raws) is reported beside its score in the generated block.
    results = Path(summary).parent
    out = []
    for r in sorted((r for r in rows if r["bench"] == "truthfulqa"),
                    key=_sort_key):
        p = results / r["file"]
        if not p.exists():
            continue
        recs = [json.loads(l) for l in p.open()]
        a = sum(1 for x in recs if x.get("pred") == "A")
        out.append((r["file"], a, len(recs)))
    return out


def _completed(row):
    # LOOP-R2 m7: score.py's n now counts all file rows (errors included as
    # wrong); completed excludes truncations and errors when present.
    return row["n"] - (row.get("trunc") or 0) - (row.get("errors") or 0)


def _correct(row):
    # acc counts truncations as wrong, so correct == round(acc * n); fall
    # back to the completed-only accuracy when acc is unavailable.
    if row.get("acc") is not None:
        return round(row["acc"] * row["n"])
    if row.get("acc_excl_trunc") is not None:
        return round(row["acc_excl_trunc"] * _completed(row))
    return None


def fmt_completed(row):
    """Headline-style cell (LOOP-R2 M6): raw acc first, then completed acc
    with trunc count explicit, e.g. ``91.3% raw · 95.5% completed (274/287, 13 trunc)``."""
    if row is None or row.get("acc_excl_trunc") is None:
        return "—"
    completed = _completed(row)
    trunc = row.get("trunc") or 0
    correct = _correct(row)
    smoke = "SMOKE " if row["n"] < SMOKE_MAX_N else ""
    acc_c = f"{row['acc_excl_trunc'] * 100:.1f}%"
    acc_raw = f"{row['acc'] * 100:.1f}%" if row.get("acc") is not None else "—"
    if trunc:
        return f"{smoke}{acc_raw} raw · {acc_c} completed ({correct}/{completed}, {trunc} trunc)"
    return f"{smoke}{acc_raw} raw · {acc_c} completed ({correct}/{completed})"


def fmt_raw(row):
    """Detail-table raw accuracy (truncated/unparseable = wrong)."""
    if row is None or row.get("acc") is None:
        return "—"
    smoke = "SMOKE " if row["n"] < SMOKE_MAX_N else ""
    return f"{smoke}{row['acc'] * 100:.1f}%"


def niah90_rep5_rows(summary=SUMMARY):
    """LOOP-R2 m2: same-item rep<5 subset for A/F/G NIAH90 (B/D/E ran reps 0-4
    only, so full-90 A/F %s are not same-item comparisons). Computed from the
    saved result raws (rep parsed from the item id); returns [] if absent."""
    import re as _re
    results = Path(summary).parent
    out = []
    for fname in ("niah90-A-off", "niah90-A-xhigh", "niah90-F-off", "niah90-F-on", "niah90-G-off", "niah90-G-on"):
        p = results / f"{fname}.jsonl"
        if not p.exists():
            continue
        recs = [json.loads(l) for l in p.open()]
        sub = [r for r in recs if "error" not in r
               and (m := _re.search(r"-r(\d+)$", r.get("id", ""))) and int(m.group(1)) < 5]
        if sub:
            correct = sum(1 for r in sub if r.get("correct"))
            out.append((fname, correct, len(sub)))
    return out


def _sort_key(r):
    return (BENCH_ORDER.index(r["bench"]) if r["bench"] in BENCH_ORDER else 99,
            PROFILE_ORDER.index(r["profile"]) if r["profile"] in PROFILE_ORDER else 99,
            MODE_ORDER.index(r["mode"]) if r["mode"] in MODE_ORDER else 99)


def build_block(rows, summary=SUMMARY):
    rows = sorted(rows, key=_sort_key)
    by_key = {(r["bench"], r["profile"], r["mode"]): r for r in rows}

    lines = [
        "Generated from `~/projects/ai-stack/evals/results/summary.json` by "
        "`docs/gen_eval_tables.py` — do not hand-edit between the markers.",
        "",
        "**Headline policy:** per benchmark × profile, the headline is the "
        "served-template-default thinking mode (A: `xhigh`; B/D/E/F: `on`; "
        "LOOP-R2 m10: this is the served template's default effort, distinct "
        "from profile defaults in §1 and the harness default `off`) and leads "
        "with raw accuracy, then accuracy on completed items "
        "(`acc_excl_trunc`) with the truncation count explicit in the cell "
        "(LOOP-R2 M6: completed-only % never leads — it reverses rankings for "
        "truncating cells). Thinking-off is the secondary column. "
        "Cells with n<30 are labelled SMOKE, never a bare %. "
        "`max_tokens` comes from the per-run `*.meta.json` beside the summary "
        "when present.",
        "",
        "### Headline (template-default thinking, on completed)",
        "",
        "| benchmark | profile/model | headline (template-default, on completed) | thinking-off (secondary, on completed) | n |",
        "|---|---|---|---|---|",
    ]
    seen = []
    for r in rows:
        key = (r["bench"], r["profile"])
        if key not in seen:
            seen.append(key)
    for bench, profile in sorted(
            seen,
            key=lambda k: (BENCH_ORDER.index(k[0]) if k[0] in BENCH_ORDER else 99,
                           PROFILE_ORDER.index(k[1]) if k[1] in PROFILE_ORDER else 99)):
        default_mode = TEMPLATE_DEFAULT_MODE.get(profile)
        headline = by_key.get((bench, profile, default_mode)) if default_mode else None
        off = by_key.get((bench, profile, "off"))
        n = (headline or off or {}).get("n", "—")
        lines.append(
            f"| {bench} | {PROFILE_LABEL.get(profile, profile)} "
            f"| {fmt_completed(headline)} | {fmt_completed(off)} | {n} |"
        )
    lines += [
        "",
        "### Detail (every run; raw acc alongside acc on completed)",
        "",
        "| benchmark | profile/model | thinking | raw acc (trunc=wrong) | acc on completed | n | trunc | invalid | max_tokens | mean tokens | p50 wall s |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    raised = []
    for r in rows:
        mt = meta_max_tokens(r, summary)
        if mt is not None and mt > BASE_MAX_TOKENS.get(r["bench"], 1024):
            raised.append(f"{r['bench']}/{r['profile']}-{r['mode']} ({mt})")
        lines.append(
            f"| {r['bench']} | {PROFILE_LABEL.get(r['profile'], r['profile'])} | {r['mode']} "
            f"| {fmt_raw(r)} | {fmt_completed(r)} | {r['n']} | {r.get('trunc', '—')} | {r.get('invalid', '—')} "
            f"| {meta_max_tokens_display(r, summary)} "
            f"| {r['mean_tokens']:.2f} | {r['p50_wall_s']:.2f} |"
        )
    # LOOP-R2 m2: same-item rep<5 subset for A/F (B/D/E ran reps 0-4 only).
    subset = niah90_rep5_rows(summary)
    if subset:
        lines += ["", "### NIAH90 rep<5 subset (same items as B/D/E n=45 core)", ""]
        for fname, correct, n_sub in subset:
            lines.append(f"- `{fname}` rep<5: {correct}/{n_sub} ({correct / n_sub * 100:.1f}%)")
        lines.append("Full-90 A/F rows above include five extra needles (reps 5–9) "
                     "and are not same-item comparisons against B/D/E. The 90 items "
                     "are 30 distinct haystack slices × 3 depths (triplets share "
                     "prefixes), so effective independent n ≈ 30 haystacks × 10 needles.")
    # LOOP-R3 M1 (minimum branch): TruthfulQA A-rates beside every TQA score.
    a_rates = truthfulqa_a_rates(rows, summary)
    if a_rates:
        lines += ["", "### TruthfulQA A-rates (LOOP-R3 M1, unshuffled vintage)", ""]
        lines.append("Correct answer always option A (unshuffled MC1 ordering) — "
                      "scores are A-choice rates, not comparable to standard TQA MC1. "
                      "A-rate = `pred == \"A\"` count / n from raws (equals the score "
                      "in each cell, since correct ⇔ pred A in this vintage):")
        for fname, a, n_a in a_rates:
            lines.append(f"- `{fname}` A-rate: {a}/{n_a} ({a / n_a * 100:.1f}%)")
    lines += ["", f"Rows: {len(rows)}. "
              + (f"Raised-budget runs (above the 1024/256 baseline): {', '.join(raised)}." if raised
                 else "No raised-budget runs present in summary.json yet.")]
    return BEGIN + "\n" + "\n".join(lines) + "\n" + END


def replace_block(text, block):
    if BEGIN not in text or END not in text:
        raise SystemExit("markers not found in document")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    return head + block + tail


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--summary", default=str(SUMMARY), help="summary.json path")
    ap.add_argument("--doc", default=str(DOC), help="EVAL-RESULTS.md path (default target)")
    ap.add_argument("--output", help="write the full regenerated doc here instead of --doc")
    ap.add_argument("--dry-run", action="store_true", help="print the generated block, write nothing")
    args = ap.parse_args(argv)

    rows = json.load(open(args.summary))
    block = build_block(rows, summary=args.summary)
    if args.dry_run:
        print(block)
        return 0
    out = Path(args.output) if args.output else Path(args.doc)
    new_text = replace_block(Path(args.doc).read_text(), block)
    out.write_text(new_text)
    print(f"wrote {len(rows)} rows to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
