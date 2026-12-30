# Suite v1 freeze — measurement suite `suite-v1-2026-12-30`

Date frozen: **2026-12-30**. Lane: RSI-PHASE01 (Phase 0 of `research/rsi-harness-research.md` §4).
Status: **FROZEN**. This doc pins what suite v1 is. It does not add results — canonical
numbers live in `docs/EVAL-RESULTS.md` (regenerate §4 with `docs/gen_eval_tables.py`);
canonical methods/provenance in `docs/report-inputs/fix-measure-runs.md` and the
LOOP-R2/R3 audits (`docs/report-inputs/loop-R2-audit.md`, `loop-R3-audit.md`).

## The rule (binding from this freeze)

1. **Core suite changes only via a new version tag** (`suite-v2-YYYY-MM-DD`, …). Items,
   scorers, budgets and headline accounting in v1 are never edited in place under the
   v1 name; superseded vintages stay preserved on disk (e.g. `evals/results/superseded-16384/`,
   `evals/items/superseded-depthbug/`) exactly as they are now.
2. **Harness-evolution candidates (RSI Phase 2+) are evaluated against frozen v1.**
   Evolution has no write path into items/scorers/`model_log.py` (research §4 separation).
3. **Held-out split is untouched by selection** — see "Held-out discipline" below.
   Nothing in this freeze runs any held-out item.
4. Re-baselining after suite/OS/app drift = a new suite version tag, never a silent
   edit of v1 (research §4, "Measuring the harness improved over time").

What "v1" means here: **corrected headlines** (strict scoring, thinking-on/template-default
headlines, raw-first truncation accounting), **NIAH-90 depth-true** items (regenerated at
exact positions after the LOOP-R2 M1 depth bug), and the **expanded repeat bench**
(33-case VM study + metric v2). The lenient/thinking-off numbers that v1 supersedes remain
in history with errata pointers; they are not v1 headlines.

## Tags created (annotated, no history moved or rewritten)

Tag name in every repo: `suite-v1-2026-12-30`, annotated message noting this is the frozen
measurement suite (corrected headlines, strict scoring, NIAH-90 depth-true, expanded
repeat bench) and pointing at this doc.

| Repo (path under `~/projects/ai-stack/`) | Tagged HEAD | Commit |
|---|---|---|
| `apps/freefall` | docs commit adding this file + `sim-ledger.md` (docs-only delta on top of measurement HEAD `3cb839f1823389a3e72132a971e1709268d5cbe3`, 2026-12-29, "prompt: permanent fresh-frame rules from NOCA") | verify: `git log --oneline 3cb839f..suite-v1-2026-12-30` shows docs only |
| `engines/bench` | `c1683ff4e7ca3e9c6f6535e248a2c158c3720740` | 2026-12-28 "bench: opt-in --fewshot grounding prompt + --effort for effort cells" |
| `evals/repeat-bench` | `e72f09531f7ecf468b476a78d8902e47f807c258` | 2026-12-27 "REPEAT-EXP-2 confirmation fix: reuse single Chrome tab across trials" (untracked `results-f/`, `results-vm/` are run outputs, not part of the pin) |
| `evals/osworld` | `7f1e882596ddb03791324d3deea51357913776c0` | 2026-12-28 "BENCH-HARNESS-F: OSWorld native-harness runner+scorer+subset12 manifest" |

Not tagged (deliberately, per task scope): `evals/osworld-v2` (sibling tree, HEAD
`d1f4b375a118065825e157b940282bcde0af6cd5`), and the parent `ai-stack` repo. The `evals/`
core items/runner/scorer are tracked in the parent repo (multi-lane tree, dirty with other
lanes' work at freeze time), so they are pinned below by SHA-256 instead of a tag.
Follow-up candidate (not done here): a parent-repo tag to pin `evals/runner.py` et al.
by commit as well as by hash.

## What's frozen — benchmark inventory

Headline results are quoted in `EVAL-RESULTS.md`; this table pins versions, counts and
scorers only. Every row's caveats are part of the freeze.

| # | Component | Version / protocol frozen | Items | Scorer (pin) |
|---|---|---|---|---|
| 1 | ScreenSpot-v2 grounding (`engines/bench quality`) | Strict headline parse (whole-reply JSON click), coordinates must be in [0,1000]; thinking-on = template-default headline, thinking-off secondary. `--fewshot`/`--effort` at HEAD are **opt-in labelled variants**, not the headline | n=306 desktop items per profile (`datasets/screenspot-v2` parquet corpus) | `engines/bench` `01b7f90` (strict headline + cold/warm split) + `707c804` ([0,1000] range), HEAD `c1683ff` |
| 2 | 30-step latency (`engines/bench`, profile A headline) | 30+2 steps, accumulate, `compact_to` 1.0, 32K ctx, cap 4096; headline = thinking-on template-default. "Cold" frozen as **first-3-measured (post-warmup)** labelling (LOOP-R2 m5) | 30 measured steps/bucketed TTFT + decode (`engines/results/latency-A-on-fix20261225/`) | bench HEAD `c1683ff` (protocol as in `fix-measure-runs.md` Task 4) |
| 3 | Hallucination matrix POPE / MMVP / TruthfulQA (`evals/runner.py` + `evals/score.py`) | Budgets 16384 thinking-on / 1024 off (256 NIAH override removed, LOOP-R2 m1); 5 still-truncating files rerun/merged at 24576. Headline = **raw-first** with completed-only + trunc counts explicit (LOOP-R2 M6). MMVP = single-question accuracy (official pair scoring not used, LOOP-R3 m1). TruthfulQA vintage frozen **unshuffled** — correct answer always A, scores are A-choice rates (I11, critical) | n=300 each (`evals/items/{pope,mmvp,truthfulqa}.jsonl`) | `evals/runner.py` sha256 `dbb0adb7…`, `evals/score.py` sha256 `fc5be5b1…`; items sha256: pope `899e7b3d…`, mmvp `f5396284…`, truthfulqa `10e9044e…` (full hashes in freeze commit history via `sha256sum`) |
| 4 | NIAH-90 depth-true (`evals/gen_niah90.py`, `evals/runner.py`) | Exact-position insertion, `actual_depth_chars`/`actual_depth_tokens` stored (LOOP-R2 M1 fix); scorer requires **place+sandwich** both substrings (LOOP-R2 m3). Old depth-bug items/results preserved under `superseded-depthbug/`. Old n=9 set is smoke heritage only (I10) | n=90 = lengths 4K/16K/30K × depths 10/50/90% × 10 reps (`niah90.jsonl`); B/D/E at 45-item core reps 0–4 (`niah90-45.jsonl`, I4) | items sha256: niah90 `3726bfae…`, niah90-45 `c4904a9e…`; runner place+sandwich rule as pinned above |
| 5 | Repeat bench, expanded (`evals/repeat-bench/`) | Cases C01–C33 (families F1 tab-skeleton / F2 feeds / F3 modals / F4 slow-load / F5 back-and-forth / F6 aggregate controls), VM (`--computer vm`) execution; scorer v1 (≥3-visit clusters) **and** v2 progress-aware pathological revisits reported alongside (never silently replaced) | 33 cases (`cases.json` sha256 `3f07ad2b…`) | `scoring.py` sha256 `4804e1b8…`; metric-v2 commit `f69725a`; HEAD `e72f095` (single-Chrome-tab reuse fix). Screening subset (C02/C05/C27/C29 traps) is methodology, not a separate item set |
| 6 | OSWorld (`evals/osworld/`) | Native-harness runner+scorer; manifests `subset12_harnessf.json` (12 tasks), `subset5.json` (5), `smoke1.json` (1). **Episodes n=0 at freeze** — blocked on RAM only (I6); published numbers labelled PUBLISHED-not-measured | 12 + 5 + 1 tasked (0 run) | runner+scorer+manifest at HEAD `7f1e8825`; `subset12_harnessf.json` sha256 `f0b1efae…` |
| 7 | Harness-eval (`apps/freefall` evalharness) | Mock = plumbing check; live = 4 ablations × n=6 (DryRun executor). SMOKE-labelled (I9) — plumbing-grade, never ranking-grade | mock n=6, live n=6/arm (24 rows) | freefall HEAD as tagged (evalharness + `docs/harness-eval.md`) |
| 8 | Speech (`evals/speech/`) | LibriSpeech WER + Piper/Edge round-trips + synthetic command phrases. Round-trip is a labelled **proxy** (same Parakeet grades both TTS voices, I8), not intelligibility/MOS | LibriSpeech n=200; round-trip n=15; commands n=10 synthetic | `evals/speech/bench_speech.py` (parent-tracked, as pinned by `evals/speech/RESULTS.md`) |
| — | CHAIR / HallusionBench / HaluEval | **not run — no items/runner built** (frozen inventory rows, LOOP-R2 M3; I7) | 0 | — |

Corrected headlines frozen by reference (do not re-derive under v1): ScreenSpot strict
thinking-on D 87.3 / A 86.9 / F 68.0 / B 45.4 / E 16.7 (A-off strict 85.3); latency A-on
decode p50 45.3 tok/s, growth TTFT 7.3–9.6 s, 24–32K TTFT 45.1 s; NIAH-90 A-off 89/90,
A-xhigh 83/90, F-off 89/90, F-on 90/90, B/D/E 45/45; hallucination truncating cells raw-first
(e.g. pope-E-on 91.3% raw · 95.5% completed, 13 trunc). Full tables: `EVAL-RESULTS.md` §§2–4.

## Held-out discipline

- **OSWorld held-out:** tasks outside `subset12`/`subset5`/`smoke1` (incl. the OSWorld-Verified
  n=368 manifest referenced in LOOP-R2 M5) have never been run (episodes n=0) and are the
  designated held-out set. They must not be used for candidate selection; first use is
  confirmation only, once per promoted candidate maximum.
- **Repeat bench:** screening (worst-trap subset, interleaved mini-baseline) selects;
  the full 33-case confirmation run is the held-out-style check a screening win must pass
  before any claim (REPEAT-EXP-2 §10 workflow). Screening numbers are provisional.
- **n=300 matrices limitation (stated, not hidden):** POPE/MMVP/TruthfulQA items have all
  been measured extensively — there is **no untouched remainder** to hold out. Until a
  suite v2 mints fresh items, these serve as guard/regression suites (must-not-regress),
  not as unbiased selection metrics. Any Phase-2 selection claim must say so.

## Known imperfections (pointer — the register is the living doc)

Open imperfections at freeze are registered in **`docs/eval-imperfections.md`** (I1–I11);
this freeze does not duplicate or close any of them. Critical at freeze: **I1**
(strict-vs-lenient grounding adjudication; dual presentation stands, few-shot adoption
partial) and **I11** (TruthfulQA unshuffled A-always vintage). Also open: I2
(non-terminating tails), I4 (NIAH B/D/E at 45-core), I5 (F model+quant+engine confound),
I6 (OSWorld episodes n=0, RAM gate), I7–I10 as labelled. When a future loop resolves an
item, update the register — never edit this freeze doc retroactively; record suite
changes only via the next version tag.

## Verify this freeze

```bash
git -C apps/freefall    show suite-v1-2026-12-30 --stat   # docs-only delta on 3cb839f
git -C engines/bench   rev-parse suite-v1-2026-12-30^{commit}   # = c1683ff…
git -C evals/repeat-bench rev-parse suite-v1-2026-12-30^{commit} # = e72f095…
git -C evals/osworld   rev-parse suite-v1-2026-12-30^{commit}   # = 7f1e8825…
sha256sum evals/items/niah90.jsonl evals/runner.py evals/repeat-bench/scoring.py
```

Companion doc: `docs/sim-ledger.md` (Phase 1 — every harness/measurement change from here
on records predicted vs observed effect against this frozen suite).
