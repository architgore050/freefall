LOOP-VERDICT: CONVERGED
# LOOP-R4 audit — convergence check (cap round) after LOOP-R2/R3 fixes

Date: 2026-12-25 (audit window 11:44–22:40 IST; waited for
`loop-R3-fixes.md`, landed 22:36, commit `f005329`). Auditor: LOOP-AUDITOR-R4
(fresh; wrote none of the code/runs/docs audited). No code/data changed, no GPU
inference used by me (read-only `nvidia-smi` status queries only). All scores
below were **recomputed from raw JSONL**, then cross-checked against
`summary.json`/docs.

Scope (user clarification): MATERIAL = measurement/judgement-distorting
problems only. Genuine harness defects are listed separately (deferred,
non-blocking).

**Counts: 0 MATERIAL remaining, 8 MINOR residuals.** R2's 6 MATERIAL are
verified fixed in final artifacts; R3's 1 MATERIAL (TruthfulQA always-A) is
fixed by the audit-sanctioned minimum branch (labelled everywhere + per-cell
A-rates + grader regex fixed; register I11 carries the shuffled-rerun unblock).
No new MATERIAL found in a fresh hunt over the post-R3 state.

---

## Verification of R2 fixes (all hold)

- **M1 NIAH depths** — generators fixed (`gen_niah90.py`/`prepare.py` snap
  ≤1 line, store `actual_depth*`); new items recomputed from texts: max char
  drift **0.029**, mean 0.0025, 0/90 >0.03 (old 0.704/54-of-90); exactly one
  needle + one "sandwich" per item. All 10 NIAH90 files rerun on corrected
  items (metas' `items_sha256` match current files): A-off 89/90, A-xhigh
  83/90, B/D/E 45/45 both modes, F-off 89/90, F-on 90/90, trunc 0, errors 0.
  Old items/results preserved in `items/superseded-depthbug/` +
  `results/superseded-niah90-depthbug/`; old n=9 `niah.jsonl` unchanged
  (sha matches metas) with depths flagged invalid in EVAL §4. Runner verdicts
  equal my independent place+sandwich rescore on all files checked (0 diffs).
- **M2 compiled reports** — dated ERRATA boxes at top of `FINAL_REPORT.md`,
  `docs/model-failure-report.md`, `docs/harness-failure-report.md`; every
  errata number recomputes (thinking-on strict D 267/A 266/F 208/B 139/E 51
  of 306; thinking-off strict A 261 (37 parse, 8 parsed misses), B 75, D 221,
  F 138; A icon 104/126=82.5%, text 157/180=87.2% strict; latency-on decode
  45.3 tok/s, growth TTFT 7.3–9.6 s). Historical text left in place per R2.
- **M3 inventory** — CHAIR/HallusionBench/HaluEval `not run — <reason>` rows
  in EVAL §7 + README mirror line ✓.
- **M4 harness-live** — EVAL §6 live table + README line corrected; values
  match my recompute of `runs/evalharness-live-A.jsonl` (baseline 2/6·1/6·3.3,
  minimal 0/6·0/6·3.7, restricted 1/6·1/6·1.8, initial-frame 1/6·1/6·3.2;
  thinking off 24/24; breaker fired 2×) ✓.
- **M5 OSWorld** — EVAL §7 family paragraph (preflight PASS, n=0
  BLOCKED-FINAL RAM-only, unblock ≥~10 GiB) + through-harness line
  (`f713daf`/`b0b1267`) ✓; guest image size re-verified exact
  (12,273,896,463 B).
- **M6 ranking flip** — `fmt_completed` raw-first in generator + generated
  block (`91.3% raw · 95.5% completed (274/287, 13 trunc)` pope-E-on);
  `gen_eval_tables.py --output` regen is **byte-identical** to committed
  EVAL-RESULTS.md ✓.
- **m1–m10** — spot-verified in code/artifacts: runner default 16384-on/
  1024-off + trunc WARNING, 256 overrides removed; rep<5 rows exact
  (A-off 45/45, A-xhigh 44/45, F-off 44/45, F-on 45/45) + triplet footnote;
  place+sandwich grading (behavior-checked); rescore lenient annotated
  non-authoritative; first-3-measured relabels with step values; 567 (not
  587) in memo + both merged metas + `merged_at`/`started_note`; D recovered
  items verified record-by-record (tqa-0 18668 correct, tqa-116 17397,
  909/3422 correct, 7951 wrong, 4 still trunc; 0 pred/token diffs on
  previously-finished items in both splices); `score.py` n_items +
  invalid_completed (summary recompute 0 mismatches); bench strict [0,1000]
  check, bench tests re-run by me: **29 passed**; README/EVAL qualifier
  clauses; "served-template-default (xhigh)" gloss + context-scaling summary.

## Verification of R3 fixes (all hold)

- **M1 TruthfulQA always-A (minimum branch)** — exact label phrase verified at
  EVAL §4 caveat + §8 bullet + best-per-benchmark caveat, generated A-rates
  block, README caveat (all 14 values enumerated), model-failure-report §1
  blockquote. A-rates recomputed from raws: pred=="A" count == correct count
  in all 14 cells (238/228/246/235/234/248/231/235/238/226/242/243/214/267) ✓.
  `label_index==0` for 300/300 items; items sha256 `10e9044e…` unchanged and
  matches all 14 metas ✓. Runner regex fixed and behavior-checked by me
  (F/G/L parse on 12-choice item, out-of-range dropped, MMVP stays a/b-only,
  prompt letters full alphabet); `prepare.py` shuffles for future
  regeneration (seed 20261225 stored per item) ✓. **Compilers: never quote
  these TQA rows as standard MC1 — they are A-choice rates (register I11;
  unblock = shuffled rerun, ~5.4 h GPU est.).**
- **m1 MMVP definition** — "single-question accuracy; official MMVP pair
  scoring not used" in EVAL §4/§8 + README ✓.
- **m2 fix-measure vintages** — Task 2 table annotated superseded; A-xhigh
  83/90, F-off 89/90 rerun cells ✓.
- **m3 retired budgets** — README/EVAL intros state 16384/1024 defaults +
  24576 reruns ✓.
- **m4 register/tracking** — `docs/eval-imperfections.md` updated (I1 ruled,
  I3 closed, I4 corrected, I11 added) and committed with both loop audits
  (`git ls-files` ✓).
- **m5 F-on display** — detail row `2048 (first pass 16384)` ✓; meta carries
  `max_tokens_first_pass` + merged_note/at; all 90 completions ≤2048 tok ✓.
- **m6 drift count** — memo cites 54/90 char-based ✓.
- **m7 llama.cpp cap clause** — verbatim in EVAL §4 NIAH90 text ✓.

## Independent headline recomputes (this round, from raw)

- `summary.json`: **62/62 rows recompute exactly** (n_items, acc over items,
  trunc, invalid_completed, mean_tokens, p50 wall); total trunc now **40**
  (pope-E-on 13, mmvp-E-on 20, truthfulqa-D-on 4, -E-on 2, -B-on 1; all other
  rows trunc-0). Would-truncate pool over the 15 rerun rows still exact:
  3627 items, max finished 15,749, ≥cap counts 256/77/53/45 at
  1024/4096/8192/16384.
- 24576 files: pope-E-on 274/13 and mmvp-E-on 226/20 whole-file (0 pred diffs
  vs @16384); truthfulqa-B-on 248/1 whole-file; truthfulqa-E-on 243/2 and
  truthfulqa-D-on 226/4 documented trunc-only merges (0 diffs on finished
  items verified).
- ScreenSpot strict/lenient (bench 01b7f90 parsers): thinking-on D 267/295,
  A 266/300, F 208/244, B 139/284, E 51/283; A-off 261/296 (fresh rerun raws
  byte-identical to v1 run, 306/306 — greedy determinism; strict reproduced
  exactly). Old-file strict: A 261, B 75, D 221, F 138. Latency p50s in docs
  match bench summaries exactly.
- Latency A-on JSON aggregates match EVAL §3/README exactly (buckets TTFT
  p50 7320/9073/9560/45112 ms, all-steps 43941, decode p50 45.3, first-3
  38.2/41.6/47.0 → median 41.6 mean 42.3, steps-3+ 45.5, 18 compactions);
  v1-off buckets/p95 (interpolated percentile) also exact.
- Speech: LibriSpeech 79/3992=1.98% (63S/11D/5I, exact 149/200), Piper
  33/149=22.1% (6/15), Edge 22/149=14.8% (8/15; first-audio median 0.836 s,
  p95=max 8.0 s, 13/15 ≤1.01 s), commands 9/10 — all exact.
- Harness/log-mining: live+mock ablation counts exact (above); corpus
  10 runs/57 replies, verb totals click 33/open 13/done 4/type 2/press 1/
  say 1, prose-only 4, identical consecutive repeats 10, near-click 3,
  cannot-open 5, dock replies 3 (two byte-identical, 335 chars), blind first
  turn 7/8 live — all recomputed exact. Live model-io: 72 calls, 19 images ✓.
- README hallucination table: 62/62 rows match summary (score, n,
  mean_tokens, p50 wall) exactly.

## Residual MINOR findings (non-blocking; compilers take note)

1. **EVAL §4 best-per-benchmark basis wording stale.** The bullet frames its
   basis as "template-default thinking on completed" but names POPE F-on
   94.3% — correct on the (now headline) raw basis, while on-completed POPE
   best is E-on 95.5% (274/287, 13 trunc). Both numbers are in the adjacent
   raw-first table; fix = state basis per benchmark ("raw: F-on; completed:
   E-on 95.5%"). Same stale phrase in the generated subhead
   "Headline (template-default thinking, on completed)".
2. **README profile-table old-stack parentheticals** (B 81.7%, D 95.8%,
   F 69.6%) are lenient-era counts unqualified in-cell; superseded by the
   strict table + note in the same README §Grounding. (B 81.7% is also the
   old-parser undercount; lenient-correct is 291/306.)
3. **Model-failure-report body historicals** (errata-corrected at top, left
   in place per R2): roadmap "residual 45 truncating items" is the @16384
   vintage count (now 40 after D's 5 recoveries).
4. **Model report §1.6** "D TruthfulQA invalid 4 in every mode" — medium is
   3 (on-mode 13 incl. 9 trunc). 1-item slip, no conclusion affected.
5. **Model report §3.4 supporting stats** don't recompute exactly under
   obvious splits (resolution-split medians 1,181/2,677 ms and 96.1/96.6%
   vs 1,188–1,190/2,403–2,620 ms and 96.3/96.4% by exact-[960,540] split;
   D-TQA @8192 p95 completion 7,094 vs 6,800 recomputed). Conclusions
   (latency ≈2× at equal accuracy; fat tail) unchanged under every split.
6. **Model report definition gaps**: MMVP pair-scoring caveat unstated there
   (stated in EVAL/README); F TruthfulQA flips "70 (58 gains/5 losses)"
   omits 7 neither-correct flips (58+5+7=70).
7. **Bench lenient boundary rounding**: stored lenient hits differ by 1 item
   from float-scaling recompute on B-on (284 vs 283) and F-on (208/244 vs
   207/243) — exact-edge points where bench pixel-rounding rounds inward.
   Docs quote bench's own accounting consistently; strict headlines match.
8. **Generated raised-budget list** shows `niah90/F-on (2048)` without the
   first-pass qualifier there (the detail row carries it).

## Harness improvement candidates (deferred — NOT counted, do not block)

H1 `initial-frame` ablation is frames-every-turn (delta confounded) ·
H2 prose-as-answer conflation (runtime `done` ≠ scorer success) ·
H3 `done` unverified in live path · H4 fixed settle (`SETTLE_S=0.5`, fixed
open sleep) · H5 per-session portal consent, no restore token (F7 remainder)
· H6 no in-brain compaction/image pruning · H7 unclamped coordinates +
size-source split · H8 no-progress breaker mixed-turn edge cases ·
H9 bench grammar ≠ live grammar in both directions (bench % is not an
executable click rate; never headline it as field success). Plus AUDIT-1
F5 (32K serve defaults) / F6 remainders. Full evidence in
`loop-R2-audit.md`/`loop-R3-audit.md` harness sections.

## Loop history (quotable by compilers)

- **R1 audit** (`audit-practical-intuition.md`, F1–F13; gate re-audit
  SATISFIED): eval token caps manufactured 0%s, incomparable thinking
  regimes, impossible timeout pair, placeholder turn budgets, tiny-n %.
  **R1 fixes**: FIX-LANE (F2 thinking flag, F3 600 s+retry, F4 100-turn/
  600 s + no-progress breaker, F8 Piper fallback, F9 n-labels, F7-part),
  HALLU-3 raised-budget reruns (16384 standard derived from max finished
  15,749; would-truncate 256/77/53/45), FIX-CODE (bench `01b7f90` strict
  grounding + cold/warm latency; freefall `97bf9e1` template-default /
  trunc-explicit / SMOKE tables), FIX-RUNNER (`cd9b247`: five truncating
  files at 24576 — trunc 45→40 items — NIAH90 creation, ScreenSpot
  thinking-on strict for all profiles, latency-A-on headline protocol).
- **R2 audit** (`loop-R2-audit.md`): **6 MATERIAL** (NIAH claimed depths
  false in both item sets; compiled reports headlining superseded
  lenient/thinking-off numbers; CHAIR/HallusionBench/HaluEval silently
  absent; harness-eval live status wrong in EVAL/README; OSWorld family
  stale in EVAL; completed-only headline reversing POPE/MMVP-E rankings)
  + **10 MINOR**. **R2 fixes** (`loop-R2-fixes.md`, `f4d3c25`, bench
  `707c804`): depth generators fixed + items regenerated (max drift
  0.70→0.027) + all ten NIAH90 files rerun (A-xhigh 85→83/90, F-off
  90→89/90), errata boxes in all three compiled reports, inventory rows,
  live-results table, OSWorld paragraph, raw-first headlines, runner/
  score/bench code fixes (place+sandwich grading, n_items denominators,
  strict [0,1000] range, 567-item splice provenance).
- **R3 audit** (`loop-R3-audit.md`): verified all R2 findings fixed; found
  **1 MATERIAL** (TruthfulQA correct answer always option A in the saved
  vintage — every TQA score is an A-choice rate, undisclosed; grader regex
  capped at [a-e]) + **7 MINOR**. **R3 fixes** (`loop-R3-fixes.md`,
  `f005329`): audit-minimum branch executed — exact "correct answer always
  option A (unshuffled MC1 ordering) — scores are A-choice rates, not
  comparable to standard TQA MC1" labels at every TQA surface with per-cell
  A-rates (214–267/300), runner regex fixed to [a-z] bounded by choices,
  `prepare.py` shuffles for future regeneration (saved items untouched),
  MMVP definition, vintage/display/register corrections (I11 opened).
- **R4 (this audit)**: fresh independent recompute of all 62 summary rows,
  every ScreenSpot strict/lenient file, both latency JSONs, speech
  aggregates, harness live/mock + log-mining corpus, NIAH90 items/depths/
  subsets/rescores, TQA A-rates, code behavior checks, bench tests (29
  passed), generator regen (byte-identical). **Result: 0 MATERIAL
  remaining — loop CONVERGED**, with 8 residual minors above and the
  labelled register imperfections (I2 non-terminating tails bounded by
  explicit trunc counts; I4 B/D/E NIAH90 at 45-core; I5 F confounds;
  I6 OSWorld n=0 RAM-blocked; I11 TQA unshuffled vintage) carried openly.

*Sources: `evals/results/*` (62 files + metas, recomputed),
`evals/items/{niah,niah90,niah90-45,truthfulqa}.jsonl` + superseded sets,
`engines/results/A-eval-fix20261225/` + v1 ScreenSpot files,
`latency-20261223-193459.json` + `latency-A-on-fix20261225.json`,
`evals/speech/results/*.json`, `runs/evalharness-live-A.jsonl` +
`evalharness-mock-20261224.jsonl`, model-io logs, `loop-R2/R3` audit+fix
memos, `fix-measure-runs.md`, bench/freefall/evals code as cited. No GPU
used; read-only except this memo + SETUP_LOG.*
