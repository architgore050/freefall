# LOOP-R2 fixes — measurement/eval methodology only (2026-12-25)

Scope (user correction): bench scoring, eval-runner budgets/caps, headline/
reporting logic, rerun correctness, summary generation. Harness-behaviour
defects are **DEFERRED-TO-REPORT** (recorded below, not implemented).
Source audit: `loop-R2-audit.md` (6 MATERIAL + 10 MINOR). Freefall docs commit
`f4d3c25`; bench commit `707c804`. `evals/` and the ai-stack root are not git
repos, so evals/* and `FINAL_REPORT.md` changes are file-only (listed per
finding). GPU: one server at a time via `evals/swap.sh` (A/B/D) /
`config/serve-{E,F}.sh`; RAM checked (`free -h`) before each load; profile A
restored at end (`/health` ok, VRAM 14,569 MiB).

## MATERIAL

### R2-M1 NIAH claimed depths false — FIXED (regenerated + reran, not waived)
- Generators fixed: `evals/gen_niah90.py` (`insert_pos`, snap ≤1 line to
  nearest single `\n`) and `evals/prepare.py` (`prep_niah`, same fix); both
  now store `actual_depth_chars`, `actual_depth`, `actual_depth_tokens`
  (tokenized prefix). Old `"\n\n"` forward-snap removed.
- Items regenerated: new max drift **0.027** (mean 0.0016, 0/90 >0.03; old max
  0.704), needle positions verified record-by-record (0 mismatches). Old items
  → `evals/items/superseded-depthbug/`; old results/metas →
  `evals/results/superseded-niah90-depthbug/`.
- All ten NIAH90 files rerun sequentially on corrected items
  (`evals/logs/rerun-niah90-r2.log`, params from original metas: off @1024,
  on/xhigh @16384, F-on two-pass 16384→2048 Basalt ctx-fit; errors stripped +
  resumed): A-off 89/90, A-xhigh **83/90** (was 85), B/D/E 45/45 both modes,
  F-off **89/90** (was 90), F-on 90/90; trunc 0, errors 0 everywhere.
  Script restore-A aborted on RAM (Basalt held ~15 GiB RSS, avail 1.8 GiB);
  basalt killed, VRAM drained, `./swap.sh A` restored manually (logged).
- Docs: EVAL-RESULTS §4 LOOP-R2 paragraph + caveats + §8 (n=9 claimed depths
  flagged invalid, `prepare.py` corrected for future regeneration; saved
  `niah.jsonl` unchanged); `fix-measure-runs.md` Task 2 correction note;
  README NIAH90 rows/caveat regenerated from new summary.

### R2-M2 Compiled reports headline superseded numbers — FIXED (errata boxes)
- Dated errata boxes added at top of `FINAL_REPORT.md` (root, file-only),
  `docs/model-failure-report.md`, `docs/harness-failure-report.md` quoting
  strict thinking-on table (D 87.3/A 86.9/F 68.0/B 45.4/E 16.7), thinking-off
  strict (A 85.3% 261/306 37 parse 8 misses; B 24.5, D 72.2, F 45.1), A
  icon/text strict splits, latency thinking-on (45.3 tok/s, growth TTFT
  7.3–9.6 s), pointer to EVAL §§2–3 + `fix-measure-runs.md`, and the
  strict `quality-compare` re-run warning for old gate verdicts. Historical
  numbers left in place unedited, per audit instruction.

### R2-M3 CHAIR/HallusionBench/HaluEval absent — FIXED
- Three `not run — <reason>` status rows added to EVAL-RESULTS §7
  (benchmark-inventory table); one mirror line in README speech/harness
  section.

### R2-M4 Harness-eval live status wrong — FIXED
- EVAL-RESULTS §6 "not run yet" replaced with the live table (recomputed from
  `runs/evalharness-live-A.jsonl`: baseline verb 2/6 exact 1/6 mean-turns 3.3,
  minimal 0/6 0/6 3.7, restricted 1/6 1/6 1.8, initial-frame 1/6 1/6 3.2;
  thinking off 24/24, DryRun, HEAD `2de8b86`) + initial-frame confound note;
  §8 harness bullet corrected; README harness line corrected the same way.

### R2-M5 OSWorld absent/stale in EVAL-RESULTS — FIXED
- §7 OSWorld paragraph added (setup+preflight PASS 2026-12-25 07:05, episodes
  n=0 BLOCKED-FINAL RAM-only 4.8 GiB < ~10 GiB gate, unblock `available ≥
  ~10 GiB`, Verified n=368 + published 2.0/2.1 inventoried not measured) and
  OSWorld-through-harness line (adapter `f713daf`/`b0b1267`, live subset
  blocked, same gates). WAA/AndroidWorld/WorkArena lines unchanged.

### R2-M6 Completed-only headline reverses rankings — FIXED
- `docs/gen_eval_tables.py` `fmt_completed` now prints raw first:
  `"91.3% raw · 95.5% completed (274/287, 13 trunc)"` (commit `f4d3c25`).
  EVAL §4 regenerated (idempotent; verified second regen = no diff).

## MINOR

### R2-m1 Runner default/run_core 256 — FIXED
- `evals/runner.py`: `--max-tokens` default None → 16384 thinking-on / 1024
  off; hard WARNING on stderr when a finished file has trunc>0 (audit's
  "or a hard warning" branch; auto-rerun-at-4× not implemented — stated
  choice, smallest correct). NIAH 256 override dropped from
  `evals/run_core.sh` and `evals/run_A_core.sh` (same bug, second entry point).

### R2-m2 NIAH90 subsets/dependence — FIXED
- Generated rep<5 same-item subset rows added to EVAL §4 by
  `gen_eval_tables.py` (`niah90_rep5_rows`, computed from raws): A-off 45/45,
  A-xhigh 44/45, F-off 44/45, F-on 45/45. Triplet-dependence footnote in §4
  text, §8, and the generated block (30 haystacks × 10 needles).

### R2-m3 NIAH grading contains-sandwich — FIXED
- `evals/runner.py` `parse_pred` niah now requires place+sandwich (both,
  case-insensitive; place from `item["place"]` else extracted from needle).
  Memo + EVAL A-off strict figure corrected to **89/90** both-required
  (place-only 90/90 stated explicitly). Fresh reruns used the new grading
  (unit-checked: wrong-place and no-sandwich answers fail).

### R2-m4 Two lenient parsers — FIXED
- `engines/results/A-eval-fix20261225/rescore_strict.py` lenient annotated
  non-authoritative in-file with the B numbers (bench 284 vs rescore 251 new;
  291/248/250 old); memo "drift slightly" replaced with those numbers.
  Bench `accuracy_lenient` remains the only quoted lenient.

### R2-m5 Cold/warm labelling — FIXED
- EVAL §3 + §9 and README latency relabelled "first-3-measured (post-warmup)"
  / "steps 3+", with the not-cache-state explanation (warmup already warmed
  caches; warm bucket compaction-dominated) and the three step values printed
  (A-on 38.2/41.6/47.0 mean 42.3; v1-off 57.9/143.5/138.5 mean 113.3 —
  recomputed from the latency JSONs).

### R2-m6 Splice provenance nits — FIXED
- 587→**567** (pope 287 + mmvp 280, recomputed) in `fix-measure-runs.md`,
  both `truthfulqa-{E,D}-on.meta.json` `merged_note`s, and EVAL §4; metas
  gained `merged_at` + `started_note` (stale @16384 `started` superseded).
- D range sentence corrected (memo): tqa-0 **18668** correct, tqa-116 17397
  (budget-enabled); 909/3422/7951 below old cap prove serve-vintage flips —
  verified from `superseded-16384/` vs current rows.
- m6(d) F-on detail-cap: fresh rerun meta carries `max_tokens` 2048 +
  `max_tokens_first_pass` 16384 + `merged_note`/`merged_at` (same convention
  as original); detail table reads meta `max_tokens`.

### R2-m7 score.py denominators — FIXED
- `evals/score.py`: `n_items` = all file rows reported; acc denominator =
  n_items (errors = wrong); `invalid` split into `invalid_completed`
  (+ trunc separate). `gen_eval_tables._completed` subtracts errors when
  present. Regenerated `summary.json`: 62 rows, all errors=0 so non-NIAH90
  rows unchanged except the two new fields (verified by diff vs pre-fix
  summary + independent recompute from raws, 0 mismatches).

### R2-m8 Bench strict range check — FIXED
- `engines/bench/harness/quality.py` `parse_click_strict` rejects
  outside [0,1000] (commit `707c804`). Verified: 0 point diffs vs stored
  `point_norm` and 0 out-of-range raws across all six saved ScreenSpot runs —
  summaries unchanged. Bench tests: 29 passed.

### R2-m9 Residual doc inconsistencies — FIXED
- README hallucination intro clause (raw here vs raw-first/completed in EVAL
  §4, pope-E-on example); README speech line now "9/10 exact on synthetic
  Piper audio"; EVAL §10 `A-quality/REPORT.md` line qualified
  "(lenient-era count)" / "(lenient parser)".

### R2-m10 Terminology + context-scaling — FIXED
- Headline qualifier renamed "served-template-default (xhigh)" at first use
  in EVAL §§2/3/4 (generated block) with one-line distinction from profile
  defaults (§1: A `medium`) and harness default (`off`); §8 records that the
  omitted-kwarg effort level is unrecorded in any artifact. 3-line
  context-scaling measured-results summary added to EVAL §3 (maxima A56K/
  B100K/D96K, prefill decay, stall growth; status `measured`).

## DEFERRED-TO-REPORT (harness defects — NOT fixed here, per scope correction)
Evidence carried from `loop-R2-audit.md` for the later harness-improvement pass:
- **H1** `initial-frame` ablation is frames-every-turn (`image_sent` 6/6 only
  there) — live delta confounded. Candidates: decouple initial capture.
- **H2** Prose-as-answer conflation (restricted-tools `done=True` 6/6, verb
  1/6) — runtime `done` must never be quoted as success.
- **H3** `done` unverified in live path (mock shortcut-claim done 4/4).
- **H4** Fixed settle `SETTLE_S=0.5` + fixed open sleep (AUDIT-1 F6, open).
- **H5** Consent per session, no restore token (F7 remainder, blocker-noted).
- **H6** No in-brain compaction/image pruning (full history resent; 32K walk
  into provider limit as error).
- **H7** Coordinate path unclamped, size-source split (parser accepts
  out-of-range; xrandr vs stream/PNG size, no agreement assert).
- **H8** No-progress breaker edge cases (mixed-turn unit case pending).
- Audit F-table harness remainders also deferred, unchanged by this loop:
  F5 context defaults (32K serve), F6 settle sleeps, F7 restore-token.
  (Earlier fix-lane F3/F4/F8 harness changes left as-is, not extended.)

## Rejected findings
- None rejected. m1 auto-rerun-at-4× branch not taken (warning branch taken,
  per audit's "or"); remedy choice noted under m1.

## Verification summary
- `py_compile` clean on all edited Python; `bash -n` clean on both sweep scripts.
- Offline unit checks: runner NIAH place+sandwich (pass/fail cases), score.py
  metrics (errors=wrong, invalid_completed split), bench strict range.
- Bench unit tests: 29 passed (`engines/bench`, commit `707c804`).
- NIAH90 drift recomputed: max 0.027 / mean 0.0016 (was 0.704 / 0.11).
- Summary recomputed independently from all 62 result files: 0 mismatches.
- `gen_eval_tables.py` regen idempotent (second run = zero diff).
- Profile A restored: `/health` ok, `/v1/models` = A GGUF, VRAM 14,569 MiB.
