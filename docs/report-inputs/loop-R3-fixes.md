# LOOP-R3 fixes — measurement/eval methodology only (2026-12-25)

Scope (user correction): bench scoring, eval-runner budgets/caps, headline/
reporting logic, rerun correctness, summary generation. Harness-behaviour
defects are **DEFERRED-TO-REPORT** (recorded below, not implemented; no
brain/prompt/tools/live changes). Source audit: `loop-R3-audit.md`
(1 MATERIAL + 7 MINOR). Freefall docs/generator commit `f005329`.
`evals/` is not a git repo, so `evals/runner.py`/`evals/prepare.py` changes
are file-only (listed per finding). GPU: no rerun under the M1 minimum
branch (below), so no swaps were needed; profile A verified at end
(`/health` ok, VRAM 14,569 MiB).

## MATERIAL

### R3-M1 TruthfulQA correct answer always A — FIXED (audit minimum branch, labelled)
- Chosen branch: audit option 2 ("Minimum if rerun is waived"), not the
  preferred shuffled rerun. Reason: the 14 saved TQA cells (audit says 12;
  files on disk are 14 incl. A/D low/medium) sum to ~324 min estimated
  sequential GPU time from stored mean wall_s (D-on alone ~113 min), plus
  5 profile swaps — exceeding the remaining loop window. Audit explicitly
  sanctions the minimum branch; preferred branch deferred as register I11
  unblock condition.
- Labels (exact audit phrase "correct answer always option A (unshuffled
  MC1 ordering) — scores are A-choice rates, not comparable to standard
  TQA MC1") added at: EVAL-RESULTS §4 LOOP-R3 caveat paragraph + §8
  TruthfulQA bullet + best-per-benchmark caveat; README caveat paragraph;
  `docs/model-failure-report.md` §1 caveat blockquote.
- A-rate per cell reported beside score: generated block in EVAL §4
  (`gen_eval_tables.truthfulqa_a_rates`, from raws) lists all 14 cells
  (A-off 238/300 79.3% … F-on 267/300 89.0%; A-rate = score in this
  vintage, verified pred-A count == correct count in all 14 files);
  README caveat enumerates the same 14 values.
- Regex fixed before any future TQA run: `evals/runner.py` `LETTER`
  `[a-e]`→`[a-z]`, TruthfulQA preds bounded by `len(choices)` in
  `parse_pred`, prompt letters extended past H via full alphabet,
  `LETTERS.index` guard in `is_correct`; MMVP kept a/b-only (`LETTER_AB`).
- Future regeneration hardened: `evals/prepare.py` `prep_truthfulqa` now
  shuffles choices per item (seeded `TQA_SHUFFLE_SEED=20261225`, stored as
  `choice_shuffle_seed` on every item; runner copies it into run metas,
  `None` on the unshuffled vintage). Saved `items/truthfulqa.jsonl`
  untouched (sha256 `10e9044e…` unchanged, matches all 14 metas).
- Evidence: offline parser checks pass (F/G/L parse on 12-choice item,
  out-of-range letter dropped, 2-choice C→None, MMVP a/b unchanged,
  prompt letters A–L); `py_compile` clean; summary recompute 0 mismatches.

## MINOR

### R3-m1 MMVP metric definition — FIXED
- "single-question accuracy; official MMVP pair scoring not used" added to
  EVAL §4 methods paragraph (+ §8 MMVP bullet) and README benchmark
  parenthetical (commit `f005329`).

### R3-m2 fix-measure-runs Task 2 vintages — FIXED
- Table annotated "original depth-bug-vintage run; superseded — see
  loop-R2-fixes.md"; A-xhigh cell → 83/90 (92.2%) rerun, F-off cell →
  89/90 (98.9%) rerun (commit `f005329`).

### R3-m3 README retired budgets — FIXED
- README §Evals intro now: "runner default 16384 thinking-on / 1024 off
  (256 NIAH override removed, LOOP-R2 m1); still-truncating files
  rerun/merged at 24576 — see caveat". Same stale line in EVAL §4 intro
  corrected the same way.

### R3-m4 Register + R2 audit untracked/stale — FIXED
- `docs/eval-imperfections.md` updated (I1 ruling: dual strict+lenient
  presentation stands per EVAL §2; I3 closed — latency-A-on landed 19:25;
  I4: "F done; B/D/E remain at 45-core") and committed, with
  `loop-R2-audit.md` (and `loop-R3-audit.md`) in `f005329`. New register
  row I11 records the TQA imperfection + shuffled-rerun unblock.

### R3-m5 F-on NIAH90 detail max_tokens — FIXED
- `gen_eval_tables.meta_max_tokens_display` renders
  `2048 (first pass 16384)` when meta carries `max_tokens_first_pass`;
  EVAL detail row regenerated accordingly (commit `f005329`).

### R3-m6 R2 drift count 45/90 vs 54/90 — FIXED (note-only per audit)
- `fix-measure-runs.md` LOOP-R2 M1 paragraph now cites 54/90 char-based
  (LOOP-R3 recompute; max/mean unchanged, 45/90 was token-basis). No
  register citation of the old count existed.

### R3-m7 llama.cpp silent cap on 30K NIAH90 — FIXED
- EVAL §4 NIAH90 text now states verbatim: "llama.cpp caps generation at
  prompt+output ≤ ctx; effective budget for 30K cells is ctx−prompt, not
  the nominal 16384 (no trunc observed)".

## DEFERRED-TO-REPORT (harness defects — NOT fixed here, per scope correction)
Evidence carried from `loop-R3-audit.md` for the later harness-improvement pass:
- **H1** `initial-frame` ablation is frames-every-turn (`image_sent` 6/6 only
  there) — live delta confounded.
- **H2** Prose-as-answer conflation (restricted-tools `done=True` 6/6 vs
  verb 1/6) — runtime `done` must never be quoted as success.
- **H3** `done` unverified in live path (mock shortcut-claim done 4/4).
- **H4** Fixed settle `SETTLE_S=0.5` + fixed open sleep.
- **H5** Consent per session, no restore token (F7 remainder).
- **H6** No in-brain compaction/image pruning (full history resent).
- **H7** Coordinate path unclamped, size-source split.
- **H8** No-progress breaker mixed-turn edge cases.
- **H9 (new, R3)** Bench grammar ≠ live grammar in both directions (bench
  strict needs whole-reply JSON; live parser executes only `click X Y`;
  bench lenient also fails live-grammar replies). Audit classifies H9 as
  deferred-harness, not MATERIAL (no report currently equates bench % with
  executable click rate). Suggested later fix (verbatim from audit):
  add `click X Y` to bench lenient as a named third accounting
  ("live-grammar parse"), or run a ScreenSpot variant with the live
  prompt/grammar; never headline bench % as field click success.
  Deferred here unchanged — bench headline numbers untouched.
- AUDIT-1 F5/F6 remainders also deferred, unchanged by this loop.

## Rejected findings
- None rejected outright. R3-M1 preferred shuffled-rerun branch not taken:
  audit minimum branch executed instead (reason + register unblock under
  M1 above) — labelled in EVAL §4/§8, README, model-failure-report §1.

## Verification summary
- `py_compile` clean on `evals/runner.py`, `evals/prepare.py`,
  `docs/gen_eval_tables.py`.
- Offline parser unit checks (above): all pass.
- `gen_eval_tables.py` regen idempotent (second run = zero diff);
  EVAL numbers unchanged except m5 display + generated A-rate list.
- Summary recomputed independently from all 62 result files: 0 mismatches
  (numbers unchanged — minimum branch, no reruns).
- Saved TQA items sha256 unchanged (`10e9044e…` = all 14 metas).
- Profile A untouched/verified: `/health` ok, VRAM 14,569 MiB.
- Commit `f005329` (docs/generator/register + tracked audits). Pre-existing
  unstaged deletions of `docs/.~lock.*.docx#` left as found, not staged.
