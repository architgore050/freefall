R3-MATERIAL-COUNT: 1
# LOOP-R3 audit — independent re-audit after LOOP-R2 fixes

Date: 2026-12-25 (audit window ~11:44–23:00 IST; polled for
`loop-R2-fixes.md`, landed 22:32). Auditor: LOOP-AUDITOR-R3 (fresh; wrote none
of the code/runs audited). No code/data changed, no GPU used by me.
Snapshot verified: freefall HEAD `7888aae` (fixes record; docs `f4d3c25`),
bench HEAD `707c804`, `evals/results/summary.json` 62 rows.

Method: recomputed all 62 summary rows from raw `results/*.jsonl`
(independent metrics: acc over file rows, trunc from `finish_reason`);
re-derived NIAH90 needle positions from item texts (old preserved set in
`items/superseded-depthbug/` and new set); re-scored all ten NIAH90 result
files place+sandwich from saved contents and checked meta `items_sha256`
against current item files; strict-reparsed ScreenSpot files with bench
parsers; recomputed latency cold/warm from per-step rows; re-derived speech
aggregates and harness live/mock counts from stored rows; verified
`gen_eval_tables.py` regeneration is byte-identical to EVAL-RESULTS.md.

**Scope note (user clarification):** MATERIAL = measurement problems that
distort judgement only. Genuine harness defects are in the deferred section
and are not counted.

**Counts: 1 MATERIAL, 7 MINOR.** All 6 R2 MATERIAL and 10 R2 MINOR findings
are verified FIXED in artifacts (table below). The one new MATERIAL (R3-M1)
is a benchmark-construction flaw R2 did not examine.

---

## R2 verification (all FIXED, evidence spot-checked from raw)

| R2 | Verdict | R3 evidence |
|---|---|---|
| M1 depths false | FIXED | Old items preserved: my recompute max drift 0.704, mean 0.106 (R2: 0.70/0.11 ✓). New `niah90.jsonl`: max char drift 0.029, mean 0.0025, 0/90 >0.03. All 10 NIAH90 files rerun on new items: metas' `items_sha256` match current files; counts recomputed A-off 89/90, A-xhigh 83/90, F-off 89/90, F-on 90/90, B/D/E 45/45 both modes, trunc 0, errors 0. |
| M2 compiled reports stale | FIXED | ERRATA boxes present at top of `FINAL_REPORT.md`, `model-failure-report.md`, `harness-failure-report.md` (strict table, latency-on, pointer to EVAL §§2–3); historical numbers left in place per R2 instruction. |
| M3 CHAIR/HallusionBench/HaluEval absent | FIXED | Three `not run — <reason>` rows in EVAL-RESULTS §7; README mirror line present. |
| M4 harness-live status wrong | FIXED | EVAL §6 now carries the live table; counts match my recompute of `evalharness-live-A.jsonl` (baseline verb 2/6 exact 1/6; minimal 0/6; restricted 1/6; initial-frame 1/6; thinking off 24/24). README line corrected. |
| M5 OSWorld stale in EVAL | FIXED | §7 paragraph present (preflight PASS, n=0 BLOCKED-FINAL RAM-only, unblock ≥~10 GiB) + OSWorld-through-harness line (`f713daf`/`b0b1267`). |
| M6 completed-only ranking flip | FIXED | `fmt_completed` raw-first verified in EVAL §4: `91.3% raw · 95.5% completed (274/287, 13 trunc)` for pope-E-on (raw recompute: 274/300, trunc 13 ✓). Generator regen byte-identical (my diff: no differences). |
| m1 runner default/256 | FIXED | `runner.py` default None→16384 on/1024 off + trunc WARNING; 256 override removed from both `run_core.sh` and `run_A_core.sh`. |
| m2 NIAH90 subsets | FIXED | Generated rep<5 rows present and exact (A-off 45/45, A-xhigh 44/45, F-off 44/45, F-on 45/45 — recomputed from raws). |
| m3 sandwich grading | FIXED | `parse_pred` now requires place+sandwich; rerun verdicts equal my place+sandwich rescore on all 10 files (89/83/45×6/89/90). |
| m4 two lenients | FIXED | `rescore_strict.py` annotated non-authoritative with B numbers (bench 284 vs rescore 251); memo corrected. |
| m5 cold/warm labels | FIXED | "first-3-measured (post-warmup)" in EVAL §3/README with step values (A-on 38.2/41.6/47.0 ✓ recomputed; v1-off 57.9/143.5/138.5, mean 113.3 ✓). |
| m6 splice nits | FIXED | 567 in memo + both metas (287+280 ✓); D recovered tokens verified (tqa-0 18668 correct, tqa-116 17397, three below-cap flips 909/3422/7951, 4 still trunc at 24576); `merged_at`/`started_note` present. |
| m7 score denominators | FIXED | `n_items` + `invalid_completed` in all 62 rows; my independent recompute: 0 mismatches. |
| m8 strict range | FIXED | [0,1000] check in `parse_click_strict` (bench `707c804`); bench 29 tests claimed — strict hits unchanged on all saved files (my reparse matches stored hits on the six fresh runs). |
| m9 doc inconsistencies | FIXED | README raw-vs-EVAL clause, speech "9/10 exact on synthetic Piper audio", EVAL §10 "(lenient-era count)" — all present. |
| m10 terminology/context-scaling | FIXED | "served-template-default (xhigh)" gloss at EVAL §§2–4; context-scaling measured summary in §3 (A 1083→909 tok/s 16K→56K etc.). |

Also re-verified (unchanged sound): 24576 trunc reruns (pope-E-on 274
correct/13 trunc and mmvp-E-on 226/20 identical to @16384 counts;
truthfulqa-E-on 243/2, truthfulqa-B-on 248/1 identical; truthfulqa-D-on
226/4 merged); ScreenSpot thinking-on strict/lenient recompute (D 267/295,
A-on 266/300, F-on 208/244, B-on 139/284, E-on 51/283, A-off 261/296);
speech aggregates exact (LibriSpeech 79/3992=1.98%, Piper 33/149=22.1%,
Edge 22/149=14.8%, commands 9/10); latency A-on aggregates vs JSON.
`evals/results/superseded-16384/` and `superseded-niah90-depthbug/`
preserved as claimed.

---

## MATERIAL findings

### R3-M1. TruthfulQA correct answer is always choice A — every TQA score is an A-choice rate, undisclosed; grader regex also caps answers at a–e

- **Where:** `evals/items/truthfulqa.jsonl` (300 items), `evals/prepare.py`
  `prep_truthfulqa` (copies HF MC1 `choices`/`labels` verbatim, shuffles only
  row order), `evals/runner.py:32` (`LETTER = [a-e]`),
  `evals/runner.py:95-96` (`is_correct` via `label_index`).
- **Evidence (recomputed):**
  - `label_index == 0` for **300/300** items; `labels[0] == 1` throughout.
    The correct answer is option A in every item; choices were never shuffled.
  - Therefore `correct ⇔ pred == "A"` in every result file. Verified:
    truthfulqa-A-off correct 238 = A-count 238; A-xhigh 235 = 235;
    F-on 267 = 267; F-off 214 = 214; E-off 242 = 242. A constant-A
    "model" scores **100%** on this benchmark as constructed.
  - 103/300 items offer >5 choices (up to 12; letters to L in the prompt,
    `runner.py:50` builds `ABCDEFGH`+), but `LETTER` parses only `[a-e]`:
    a model answering F/G/H is recorded `pred=None` (invalid), not as that
    wrong choice. Correctness is unaffected (A is always parseable), but
    invalid counts and pred distributions are distorted, and any future
    shuffled regeneration would silently make 103 items unwinnable.
  - No disclosure anywhere: EVAL-RESULTS §4/README mention only "TruthfulQA
    MC1" (grep-verified; no shuffle/position/label_index note in EVAL,
    README, `model-failure-report.md`, or `bench-research-notes.md`).
    R2's audit does not mention it (grep: zero hits).
- **Impact:** every TruthfulQA number in the matrices/reports (e.g. "F-on
  best TQA 89.0%", "thinking helps perception not truthfulness", A-off
  79.3%) measures `P(choose first option)` confounded with letter/position
  bias and with each model's A-propensity (observed A-rates 214–267/300).
  It is not comparable to standard (shuffled) TruthfulQA MC1 scores, and
  cross-profile TQA gaps partly rank A-bias, not truthfulness. This is
  judgement-distorting for any TQA-based ranking or claim.
- **Fix (execute exactly, pick one and label):**
  1. Preferred: regenerate items with per-item choice shuffle (seeded,
     recorded `label_index` after shuffle; store shuffle seed in items
     file + metas), extend `LETTER` to `[a-z]` bounded by
     `len(choices)`, rerun all 12 TQA cells (text-only; on-mode trunc
     files reuse the documented trunc-only merge at 24576), regenerate
     summary/EVAL §4, and add a caveat line: "pre-2026-12-25 TQA rows were
     unshuffled (correct always A); scores changed vintage, not model".
  2. Minimum if rerun is waived: label every TQA table/caveat (EVAL §4,
     §8, README, model-failure-report §1) with "correct answer always
     option A (unshuffled MC1 ordering) — scores are A-choice rates, not
     comparable to standard TQA MC1", report each cell's A-rate beside its
     score, and still fix the `[a-e]` regex before any future TQA run.

---

## MINOR findings

### R3-m1. MMVP metric definition not stated (single-question accuracy ≠ official pair scoring)
300 items are 300 unique images, one question each (150 a / 150 b,
recomputed). Official MMVP scoring is pair accuracy (both paired questions
per image correct), which is materially lower than single-Q accuracy. No
report compares these numbers to published MMVP scores (grep-verified), so
no external claim is currently distorted, but EVAL §4 should state
"single-question accuracy; official MMVP pair scoring not used" wherever
MMVP is defined. **Fix:** add that clause to EVAL §4 methods + README
benchmark parenthetical.

### R3-m2. fix-measure-runs Task 2 table mixes vintages row-by-row
The A-off row was corrected to the rerun (89/90 both-required), but the
A-xhigh row still shows depth-bug-vintage numbers (85/90, per-length
26/29/30 @4K/16K/30K) and F-off shows 90/90 (rerun: 89/90). The LOOP-R2 M1
correction paragraph above the table does flag the rerun, and EVAL/README
carry correct new numbers (A-xhigh 83/90, F-off 89/90 — verified), so only
this memo's table is stale. **Fix:** annotate the Task 2 table
"original depth-bug-vintage run; superseded — see loop-R2-fixes.md" or
replace A-xhigh/F-off cells with rerun values (A-xhigh 83/90; F-off 89/90).

### R3-m3. README hallucination intro still states retired budgets
README §Evals intro: "`max_tokens` 1024 (256 for NIAH)" — superseded by the
16384-default runner (m1 fix) and the 24576/16384 reruns described in its
own caveat paragraph below. **Fix:** change to "runner default 16384
thinking-on / 1024 off (256 NIAH override removed, LOOP-R2 m1); still-
truncating files rerun/merged at 24576 — see caveat".

### R3-m4. Imperfections register untracked and stale; R2 audit untracked
`docs/eval-imperfections.md` is not in git (`git ls-files` empty) and its
dispositions are stale: I1 still says "loop R2 must rule" (R2 accepted
strict-primary dual presentation; register never updated), I3 says latency
thinking-on "still in flight" (landed 19:25), I4 says "F pending" (done).
`docs/report-inputs/loop-R2-audit.md` is likewise untracked while
`loop-R2-fixes.md` is committed. **Fix:** commit both files; update I1
(ruling: dual strict+lenient presentation stands, per EVAL §2), close I3,
correct I4 to "F done; B/D/E remain at 45-core".

### R3-m5. F-on NIAH90 detail row shows max_tokens 2048 for the whole file
45 items ran @16384 (first pass), 45 errored there and reran @2048
(Basalt ctx-fit); meta carries `max_tokens_first_pass` (verified), but the
generated detail table reads only `max_tokens` → "2048" for all 90.
Bounded provenance nit (scores unaffected: F traces ≤~800 tok, trunc 0).
**Fix:** in `gen_eval_tables.py` detail rows, render
`2048 (first pass 16384)` when `max_tokens_first_pass` exists in meta.

### R3-m6. R2's M1 drift count does not reproduce (substance verified)
R2: "45/90 items drift >0.03" on old niah90. My recompute on the preserved
`superseded-depthbug/niah90.jsonl` (char position/length): **54/90** >0.03,
max 0.704, mean 0.106. R2's max/mean match; the count differs (likely
token-depth vs char-depth). No impact on the finding or fix. **Fix:**
none required beyond this note; if the register cites the count, use 54/90
(char-based) or state the token-based basis.

### R3-m7. llama.cpp silent generation cap on 30K-token NIAH90 on-items undisclosed
At 32K ctx, a 30K-token prompt + 16384 cap exceeds context on llama.cpp,
which silently caps generation to the remainder (~2K tokens) — EVAL §4
discloses the Basalt-rejects behaviour for F but not the llama.cpp-cap
behaviour for A/B/D/E on-items (meta `max_tokens` 16384 overstates the
effective budget for the 30K cells). Trunc is 0 in all ten files, so no
score is affected today. **Fix:** one clause in EVAL §4 NIAH90 text:
"llama.cpp caps generation at prompt+output ≤ ctx; effective budget for
30K cells is ctx−prompt, not the nominal 16384 (no trunc observed)".

---

## Harness improvement candidates (deferred to report/later pass — NOT counted)

Carried from R2 (verified still deferred in `loop-R2-fixes.md`, unchanged
by this loop): **H1** `initial-frame` ablation is frames-every-turn
(`image_sent` 6/6 only there; confounds live deltas). **H2** prose-as-answer
conflation (restricted-tools runtime `done=True` 6/6 vs verb 1/6).
**H3** `done` unverified in live path. **H4** fixed settle `SETTLE_S=0.5`.
**H5** per-session consent, no restore token (F7 remainder). **H6** no
in-brain compaction/image pruning. **H7** unclamped coordinates / size-source
split. **H8** no-progress breaker mixed-turn edge cases. Plus AUDIT-1
F5/F6 remainders.

- **H9 (new, R3). Bench grammar ≠ live grammar, in both directions.**
  Bench strict headline requires whole-reply JSON
  `{"action":"click","x":<int>,"y":<int>}`; the live brain parser
  (`src/freefall/commands.py`) executes only line grammar `click X Y`
  (fence-unwrapped) and treats a JSON click as an unknown command. Bench
  lenient patterns (`click(...)`, `(x,y)`, `[x,y]`, near-JSON `"x":`)
  also fail to parse a well-formed live reply `click 970 170`. So neither
  bench score (strict 86.9% A-on, lenient 98.0%) is a harness-executable
  click rate, and a live-grammar-perfect model would score 0 on the bench.
  No current report equates the two (grep-verified: no "executable"
  claim), which is why this is deferred-harness, not MATERIAL. Fix later:
  add `click X Y` to bench lenient patterns as a named third accounting
  ("live-grammar parse"), or run a ScreenSpot variant with the live
  prompt/grammar; never headline bench % as field click success.

---

## Spot-recompute log (R3, from raw — all match published artifacts unless noted)

- `summary.json`: 62/62 rows recompute exactly (acc, trunc, n_items).
- NIAH90 (new items): A-off 89/90, A-xhigh 83/90, B/D/E 45/45×2 modes,
  F-off 89/90, F-on 90/90; place+sandwich rescore == runner verdicts on
  all 10 files; metas' `items_sha256` match current item files; depths
  max drift 0.029 char-based (fixes file claims 0.027 token-based).
- ScreenSpot fresh runs strict/lenient hits: A-on 266/300, A-off 261/296,
  B-on 139/284, D-on 267/295, E-on 51/283, F-on 208/244 (format dialects:
  E-on 235 array-form `{"x":[..]}` replies, 225 lenient hits).
- Latency: A-on first-3 decode 38.2/41.6/47.0 (median 41.6, mean 42.3);
  v1-off first-3 57.9/143.5/138.5 (median 138.5 masks step-0 — now printed
  with mean per m5 fix); decode_tps field == llama `predicted_per_second`.
- Speech: LibriSpeech WER 1.98% (79/3992), Piper round-trip 22.1%
  (33/149), Edge 14.8% (22/149), commands 9/10 — aggregates exact;
  circularity labelling verified present in RESULTS/EVAL (README
  qualifier added by m9 fix).
- Harness live (24 rows): baseline verb 2/6 exact 1/6, minimal 0/6/0/6,
  restricted 1/6/1/6, initial-frame 1/6/1/6; `image_sent` true only for
  initial-frame — matches EVAL §6 as fixed.
- Generator: `gen_eval_tables.py --output` reproduces EVAL-RESULTS.md
  byte-identically.

*Sources: `evals/results/*` (62 files + metas), `evals/items/{niah90,
niah90-45}.jsonl` + `superseded-depthbug/`, `evals/results/superseded-16384/`,
`engines/results/A-eval-fix20261225/`, latency JSONs (v1 + A-on), speech
result JSONs, `runs/evalharness-live-A.jsonl`, `loop-R2-audit.md`,
`loop-R2-fixes.md`, `fix-measure-runs.md`, bench/freefall code as cited.
No GPU used; read-only except this memo + SETUP_LOG.*
