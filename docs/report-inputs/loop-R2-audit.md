# LOOP-R2 audit — independent re-audit after FIX-CODE + FIX-RUNNER

Date: 2026-12-25 (audit window 11:44–20:10 IST; polled for
`fix-measure-runs.md`, landed 19:54, commit `cd9b247`). Auditor: LOOP-AUDITOR-R2
(fresh; wrote none of the code/runs audited). No code/data changed, no GPU used
by me. All scores below were **recomputed from raw JSONL**, never copied from
`summary.json`/README (then cross-checked against them).

Method: recomputed all 62 `evals/results/summary.json` rows from
`results/*.jsonl` (all match exactly, 0 errors, 0 dup ids); strict-reparsed
every ScreenSpot items file with bench `01b7f90` parsers; verified spliced
files record-by-record against `superseded-16384/`; recomputed latency
aggregates from per-step rows; re-derived NIAH needle positions from item
texts; re-scored NIAH90 contents with a strict place+sandwich rule; checked
metas (`mode_label`, `chat_template_kwargs`, `max_tokens`, served model)
against filenames and raw records for every file.

**Findings count: 6 MATERIAL, 10 MINOR** (measurement-judging only).
Genuine harness defects are listed separately at the end (uncounted, for the
later improvement pass, per scope clarification).

What FIX-RUNNER got right (verified, not assumed): 24576 reruns are real
(pope-E-on and mmvp-E-on whole-file fresh/resumed; trunc sets identical to
@16384, 0 gained/lost); summary regeneration is exact (62 rows); ScreenSpot
thinking-on strict runs are real fresh runs (A-off raws byte-identical to the
v1 run, 306/306 — greedy determinism confirmed, strict 261/306); latency
A-on buckets/cold/warm in docs match the JSON aggregates exactly; F-on
NIAH90 ctx-fit rerun is real (90/90 ok after rerun); splices are documented
in-file via `merged_note` and score-neutral (see m6 for nits).

---

## MATERIAL findings

### R2-M1. NIAH claimed depths are false in both item sets (generation bug) — per-depth results uninterpretable

- **Where:** `evals/prepare.py:148-153` (`prep_niah`, old n=9) and
  `evals/gen_niah90.py` (same algorithm copied): `pos=int(len(text)*d)`, then
  snap **forward to the next `"\n\n"`**. The Paul Graham corpus is hard-wrapped
  with single `\n`; whole essays often contain no `"\n\n"` for thousands of
  chars, so the snap jumps to the next essay boundary.
- **Evidence (recomputed needle char position / total text length):**
  old `niah.jsonl`: claimed 0.10 → actual 0.419 (`niah-4096-d10`), 0.50 → 0.898,
  0.50 → 0.769, 0.50 → 0.617, 0.90 → 0.969; max drift 0.40, mean 0.13.
  New `niah90.jsonl`: max drift **0.70**, mean 0.11; e.g. `niah90-4096-d10-r0`
  claimed 0.10 → actual 0.419 (first `"\n\n"` after the target sits 5,663 chars
  past it — verified in text), `niah90-4096-d10-r5` 0.10 → 0.804.
  45/90 items drift >0.03. Needle counts and lengths are fine (exactly one
  needle and one "sandwich" per item; token lengths within −1.2%/+7.8% of
  target, identical prompt-token counts across llama profiles).
  Side effect: needles land at essay boundaries (between `\n\n` separators),
  a segmentation landmark the claimed mid-paragraph positions don't have.
- **Impact:** any statement of the form "retrieval holds at depth 10%/50%"
  (old n=9 per-cell readings, any future NIAH90 per-depth table) is wrong;
  the d10 cell is mostly a mid/deep test. Overall pass rates remain valid
  retrieval measurements at *actual* (mostly deeper) positions. FIX-RUNNER's
  memo itself only breaks down by length (valid), but `fix-measure-runs.md`
  Task 2 and generated tables preserve the false depth labels unflagged.
- **Fix (execute exactly):** (1) In `gen_niah90.py`/`prepare.py`, insert at the
  exact char position (snap only to the nearest single `\n`, ≤1 line away),
  then store `actual_depth_chars` and `actual_depth_tokens` (tokenize prefix
  with the served tokenizer). (2) Regenerate `niah90.jsonl` (+90-45 core) with
  corrected positions, rerun the affected NIAH90 files (A/B/D/E/F — all are
  fast except A), or if rerun is waived, relabel every existing NIAH90 result
  by actual depth in EVAL-RESULTS §4 and never quote claimed depths. (3) Add
  the same correction note to the old n=9 items file header/docs.

### R2-M2. Compiled top-level reports still headline superseded lenient/thinking-off numbers, with no errata pointer

- **Evidence:** `FINAL_REPORT.md:85` still bolds A ScreenSpot **96.4%
  (295/306)** and thinking-off decode 121.2 tok/s as the measured table;
  `apps/freefall/docs/model-failure-report.md` headlines A 96.4% ("11 misses",
  icon/text splits from the lenient point set) and F-off 69.6%; 
  `harness-failure-report.md` repeats "96.4% (n=306)" and "1 in 27 clicks".
  Strict recomputes from the same saved raws: A-off **85.3% (261/306, 37 parse
  errors, 8 misses)**, B-off 24.5% (75/306, 228 parse), D-off 72.2% (221/306,
  79 parse), F-off 45.1% (138/306, 159 parse). New thinking-on strict:
  D 87.3, A 86.9, F 68.0, B 45.4, E 16.7. The miss-distance/icon analyses in
  the compiled reports describe the lenient point set (e.g. A icon 93.7% →
  strict 82.5%; text 98.3% → 87.2%) and change under strict accounting.
  EVAL-RESULTS §2 and README were correctly updated by FIX-RUNNER; these three
  compiled deliverables were not, and contain no superseded pointer.
  Related: historical quant-gate verdicts in tuning reports were lenient;
  under the now-strict gate (`quality.gate`, `01b7f90`) paired verdicts flip
  (e.g. B/E/F vs an A/D reference lose 19–70 points). Any reuse of an old
  "pass" verdict without re-running `quality-compare` on the saved raws
  (which now re-parses strictly) is invalid.
- **Fix:** Add a dated errata box at the top of `FINAL_REPORT.md`,
  `model-failure-report.md`, `harness-failure-report.md` quoting the corrected
  headlines (ScreenSpot strict table above; latency thinking-on A decode
  45.3 tok/s, growth TTFT 7.3–9.6 s) and pointing to EVAL-RESULTS §§2–3 +
  `fix-measure-runs.md`; or regenerate the affected sections. Do not edit the
  historical numbers in place without the errata note. Re-run
  `bench.py quality-compare` (strict) before citing any gate verdict.

### R2-M3. CHAIR / HallusionBench / HaluEval silently omitted from every report (benchmark-inventory gap)

- **Evidence:** zero occurrences of `CHAIR` (benchmark sense),
  `HallusionBench`, or `HaluEval` in EVAL-RESULTS, README, FINAL_REPORT, both
  failure reports, `evals/bench-research-notes.md`, TODO, or SETUP_LOG
  (grep-verified). They were on the project's benchmark shortlist (user
  checklist) but no report states measured / blocked / not-run+why for any of
  the three. Per the inventory rule this is MATERIAL regardless of intent.
- **Fix:** Add three one-line status rows to EVAL-RESULTS §7 (or §8): each
  benchmark, status `not run — <reason>` (e.g. "no items prepared; needs
  caption/object-list scoring pipeline (CHAIR), pairwise-VQA set
  (HallusionBench), sampled-QA set (HaluEval); deferred, no harness support
  built"). Mirror one line in README's eval index if space allows.

### R2-M4. Harness-eval live status is wrong in EVAL-RESULTS §6 and README (says not-run; it ran)

- **Evidence:** `EVAL-RESULTS.md:391` still reads "**Live results: not run
  yet** — blocked on GPU (HALLU-3)"; README harness line still says "live run
  pending GPU". The live run happened 2026-12-25 06:18
  (`runs/evalharness-live-A.jsonl`, 24 rows; recomputed: baseline verb 2/6
  exact 1/6, minimal-prompt 0/6, restricted-tools 1/6, initial-frame 1/6,
  thinking=off 24/24, no_progress breaker fired 2×). `live-eval-runs.md` and
  the harness failure report carry the correct status; the canonical eval
  index contradicts them.
- **Fix:** Replace EVAL-RESULTS §6 "not run yet" sentence with the live
  results table (per ablation: verb n=6, exact n=6, thinking off, DryRun
  executor, HEAD `2de8b86`) and the initial-frame confound note (see Harness
  candidates H1). Fix the README harness line the same way.

### R2-M5. OSWorld-through-harness and the OSWorld family are absent/stale in EVAL-RESULTS

- **Evidence:** EVAL-RESULTS §7 gives OSWorld one generic line ("VM task
  configs — not data-only") and never mentions: setup/preflight PASS
  (2026-12-25 07:05, `osworld-family.md`), episodes n=0 BLOCKED-FINAL on RAM
  only (4.8 GiB avail < ~10 GiB gate), OSWorld-Verified (n=368 manifest),
  published 2.0/2.1 numbers, or the OSWorld-through-harness adapter + blocked
  5-task subset (`live-eval-runs.md`, harness-failure-report §8). WAA /
  AndroidWorld / WorkArena do have honest one-liners in §7 (verified present).
  The family detail exists in `osworld-family.md` and the model failure
  report, but the canonical eval index presents a superseded status.
- **Fix:** Add to EVAL-RESULTS §7: one OSWorld paragraph (status: setup +
  preflight PASS, episodes n=0 blocked on RAM only, unblock condition
  `available ≥ ~10 GiB`) and one line for OSWorld-through-harness (adapter
  committed `f713daf`/`b0b1267`, live subset blocked, same RAM/image gates).
  Keep the existing one-liners for WAA/AndroidWorld/WorkArena as-is.

### R2-M6. Completed-only headline % reverses rankings for truncating cells

- **Evidence:** Generated headline (`gen_eval_tables.py`, EVAL-RESULTS §4)
  leads with `acc_excl_trunc` %. For pope-E-on that is **95.5% (274/287
  completed, 13 trunc)** vs E-off 92.7% (278/300) — headline ordering says
  thinking-on beats off, while raw accuracy (trunc=wrong) says the opposite
  (91.3% < 92.7%) and 13 items never produced an answer at any budget
  (identical trunc set at 16384 and 24576, verified). Same pattern smaller
  for mmvp-E-on (80.7% completed vs 75.3% raw). The trunc count is in the
  cell (good), but the leading % is the number readers rank by. F10 asked for
  trunc *out* of the headline; as implemented the verbosity tax now flips
  sign instead of being shown neutrally.
- **Fix:** In `fmt_completed`, print both: `"91.3% raw · 95.5% completed
  (274/287, 13 trunc)"` (raw first). Regenerate EVAL-RESULTS §4. One-function
  change in `docs/gen_eval_tables.py`.

---

## MINOR findings

### R2-m1. F1 pipeline code still unfixed — next `run_core.sh` regenerates the bug

`evals/runner.py` default `max_tokens=1024` and `evals/run_core.sh:10` still
force NIAH `256`. All current artifacts were repaired by manual reruns
(16384/24576), so no current headline is affected, but the documented sweep
entry point re-manufactures truncated 0% rows. **Fix:** set runner default
to 16384 for thinking-on (drop the NIAH 256 override in `run_core.sh`), and
add the F1 auto-rerun (trunc item → one retry at 4×) or a hard warning when a
file finishes with trunc>0.

### R2-m2. NIAH90 cross-profile headline cells use different item subsets; items are dependent

B/D/E ran reps 0–4 (n=45, needles San Francisco/Chicago/New York/Seattle/
Austin); A/F ran reps 0–9 (n=90). EVAL §4 prints both in one table with n
labelled (good), but the %s are not same-item comparisons — A/F include five
extra needles. Also the 90 items are 30 distinct haystack slices × 3 depths
(verified: all 30 (length,rep) triplets share >1000-char identical prefixes
after needle removal), so effective independent n ≈ 30 haystacks × 10 needles,
not 90. **Fix:** add rep<5 subset rows for A/F in EVAL §4 (computable from
saved raws, no rerun: A-off 44/45? — recompute from `niah90-A-*.jsonl` by
`rep<5`), and footnote the triplet dependence where NIAH90 is first described.

### R2-m3. NIAH grading is "contains sandwich" (latent); memo's strict rescore uses a different rule than claimed

Runner pass (`runner.py` `parse_pred` niah) = substring "sandwich" anywhere,
regardless of city/place. In all seven NIAH90 files the runner verdict equals
a strict place+sandwich verdict (verified) — no current score changes. But
`fix-measure-runs.md:58` claims A-off strict rescore **90/90**; under
place+sandwich it is **89/90** (the one miss names Central Park but omits
"sandwich" — place-only counting gives 90/90). **Fix:** make the runner grade
on place+sandwich (both substrings, case-insensitive) so future wrong-place
sandwich answers cannot pass; correct the memo/EVAL strict figure for A-off
to 89/90 under the both-required rule, or state the place-only rule explicitly.

### R2-m4. Two different "lenient" parsers in circulation; drift understated for B

Bench `parse_click_lenient` (current regex, optional quotes) vs FIX-RUNNER's
`rescore_strict.py` lenient (old regex + numeric-JSON path) disagree by up to
33 items on new runs (B-on lenient hits: bench 284, rescore 251) and 43 on
old B files (bench-new 291 vs rescore 248 vs stored-era 250). Strict hits are
identical under both (verified on all six new files). Memo line 97 calls the
drift "slight". **Fix:** delete/annotate `rescore_strict.py`'s lenient as
non-authoritative (or import bench's), and change the memo wording to give
the B numbers. Keep bench `accuracy_lenient` as the only quoted lenient.

### R2-m5. Cold/warm latency split is labelled by measured-step index, not cache state

`COLD_STEPS=3` counts measured steps after `warmup=2` discarded requests that
already warmed prefix/speculative caches (v1 file step 0 `cached_tokens=205`
from warmup; A-on step-0 decode 38.2 vs steps 1–2 41.6/47.0). The "warm"
bucket is dominated by compaction steps (A-on warm TTFT p50 44.4 s), so the
split mostly proxies growth-vs-compaction. Docs now report A-on cold≈warm
decode (41.6 vs 45.5) honestly and disclose TTFT = first content token; the
remaining risk is quoting v1-off "cold decode 138.5" (median of
[57.9, 143.5, 138.5], n=3) as a cold-start number. **Fix:** relabel in
EVAL §3/README as "first-3-measured (post-warmup)" wherever the cold numbers
appear, and always print the three step values or the mean (113.3) beside
the n=3 median.

### R2-m6. Splice provenance nits (score-neutral, documentation only)

(a) `merged_note` in `truthfulqa-E-on.meta.json` / `truthfulqa-D-on.meta.json`
and memo line 35 claim "0 diffs on 587 previously-finished items" — verified
actual: **567** (pope 287 + mmvp 280; 0 pred/token/content diffs, trunc sets
identical — the substance is correct, the count is +20). (b) Merged metas keep
stale `started` timestamps from the @16384 runs (E: 2026-12-25T05:41:17)
under `max_tokens` 24576. (c) Memo line 28 says D's recovered items finished
at "909–7951 tokens (below the old cap)" — actually tqa-0 finished at **18668**
correct and tqa-116 at **17397** (both genuinely budget-enabled); three others
(909/3422/7951) finishing below the old cap prove serve-vintage loop-exit
flips exist for boundary traces, which the splice assumes away for D's 291
finished items (bounded, unproven for D specifically; proven for E's two
whole-file reruns). Per delta-testing this citation is acceptable — provenance
is explicit — but the range sentence must be corrected. (d) `niah90-F-on`
detail rows show `max_tokens` 2048 for the whole file though 45 items ran at
16384 (`max_tokens_first_pass` is in the meta, not the table). **Fix:**
correct 587→567 and the D range sentence in memo + both metas; add `started`
superseded note or a `merged_at` field in metas.

### R2-m7. `score.py` denominators silently drop error rows; invalid overlaps trunc

`evals/score.py` computes n over non-error records only (errors excluded from
every denominator) and counts truncated rows inside `invalid` (pred None).
Current files all have errors=0 (verified), so no headline is affected today;
the first-pass F-on NIAH90 file (45 error rows) would have scored n=45 at
100% had it been summarized before the strip-rerun. **Fix:** report
`n_items` (file rows) and compute acc over items with errors=wrong, or refuse
to write summary rows for files with errors>0; split invalid into
`invalid_completed` and trunc.

### R2-m8. Bench strict parser has no coordinate-range check (latent divergence from rescore strict)

`parse_click_strict` accepts any integers (negative, >1000 → miss, not
parse_error); `rescore_strict.py` rejects outside [0,1000] as parse failures.
Verified zero occurrences in all current files, so numbers agree today.
**Fix:** add the [0,1000] check to bench strict (one line) so the two strict
definitions are the same function; re-verify summaries unchanged.

### R2-m9. Residual doc inconsistencies (README/EVAL §10/speech qualifier)

README hallucination table still headlines raw acc ("scores count
truncated/unparseable as wrong") while EVAL §4 headlines completed-only —
both disclosed in-place, but a reader meeting both gets two different
"scores" for pope-E-on (91.3 vs 95.5) with no cross-reference. README speech
line quotes command phrases "9/10 exact" without the synthetic-audio
qualifier (present in `evals/speech/RESULTS.md`). EVAL §10 index still
describes `A-quality/REPORT.md` as "96.4% (295/306), 0 parse errors" without
the lenient qualifier. **Fix:** one clause in each place ("README scores are
raw; EVAL §4 headline is on-completed — same cells, different denominators";
"9/10 exact on synthetic Piper audio"; "(lenient-era count)").

### R2-m10. Terminology: "template-default" vs profile defaults; context-scaling results absent

EVAL §1 lists A thinking default `medium` (profiles.yaml) while §§2–4 call
`xhigh` the "template-default" headline and the harness default is `off` —
three different "defaults", only implicitly distinguished. Omission-runs
(ScreenSpot/latency `--thinking`) behaviorally confirm thinking-on
(~200 reasoning tok/step in latency decode counts; hallucination `on` rows
send xhigh explicitly) but no artifact records the effort actually served
when the kwarg is omitted. Separately, context-scaling is presented in EVAL
only as verified maxima; its measured scaling results (stalls, prefill
decay) live only in `engines/results/context-scaling/REPORT.md`. **Fix:**
rename the headline qualifier to "served-template-default (xhigh)" at first
use in §§2–4 with a one-line distinction from profile/harness defaults; add
a 3-line context-scaling results summary to EVAL §3 or §8 with status
`measured`.

---

## Round-1 (AUDIT-1) F1–F10 verification against current artifacts

Current corrected headlines (recomputed): ScreenSpot thinking-on strict —
D **87.3%** (267/306), A 86.9% (266/306), F 68.0% (208/306), B 45.4% (139/306),
E 16.7% (51/306); A thinking-off strict 85.3% (261/306). Latency A thinking-on:
decode p50 45.3 tok/s (cold 41.6 / warm 45.5), growth TTFT 7.3–9.6 s,
24–32K TTFT 45.1 s. Hallucination truncating cells (completed / raw):
pope-E-on 95.5% (274/287, 13 trunc) / 91.3%; mmvp-E-on 80.7% (226/280, 20) /
75.3%; truthfulqa-D-on 76.4% (226/296, 4) / 75.3%; truthfulqa-E-on 81.5%
(243/298, 2) / 81.0%; truthfulqa-B-on 82.9% (248/299, 1) / 82.7% — 40 trunc
items total, all other 57 rows trunc-0. NIAH90: A-off 89/90, A-xhigh 85/90,
B/D/E 45/45 (both modes), F 90/90 (both modes).

| F | Verdict | Evidence |
|---|---|---|
| F1 budgets | **PARTIAL** — artifacts fixed, code not | 5 files rerun @24576 (trunc 45→40 items; D-TQA correct 223→226); runner default/`run_core.sh` 256 unchanged (m1). |
| F2 thinking comparability | **FIXED** (labelled) | `--thinking` plumbed + recorded (live rows off 24/24 verified); modes labelled per surface in EVAL §8. Residual: omitted-kwarg effort level unrecorded (m10). |
| F3 timeout pair | **FIXED (scaled)** | 600 s + 1 logged retry (`cli.py` derivation, `provider.py` retryable). Streaming/3 retries not implemented — gate verdict accepted the scaled form; judgement unaffected. |
| F4 turn budget | **FIXED** | 100 turns / 600 s wall + no-progress breaker (`brain.py`); fired live 2× (night-mode baseline/initial-frame, `stopped=no_progress`). |
| F5 context defaults | **NOT FIXED** (deferred) | swap/serve still 32K for all eval profiles; profiles.yaml untouched. Honest deferral recorded in gate verdict; remains a product follow-up. |
| F6 settle sleeps | **NOT FIXED** (deferred) | `SETTLE_S=0.5` (`brain.py:29`), fixed open sleep (`live.py`) unchanged. |
| F7 consent/portal | **PARTIAL** | Screenshot timeout 15 s fixed (`observe.py:27`); restore-token deferred with in-code blocker note (`desktop.py:231-236`). |
| F8 TTS fallback | **FIXED in code** | Lazy `PiperFallback` (`voice.py:147`), fake-tested (`tests/test_voice.py:239-268`); no live offline end-to-end artifact — acceptable, cited prior synth verified. |
| F9 tiny-n | **FIXED in generated docs** | SMOKE labels n<30 (EVAL §4), n printed on NIAH90 rows, harness n= labels. README niah rows still bare % with adjacent n=9 column + "smoke" text — acceptable. |
| F10 trunc headline | **PARTIAL** | EVAL §4 now completed-headline with trunc explicit + raw in detail (but see M6 ranking flip); README retains raw headline with disclosure (m9); `acc_excl_trunc` in summary for all 62 rows (verified). |

F11–F13 remain open as before (not re-audited; no loop claim made for them).

Delta-testing judgements (per user principle): spliced finished items
(TQA-E/D), prior-protocol F latency citation, and old-stack ScreenSpot rows
labelled lenient-provenance in EVAL §2 are **accepted** — unaffected cells with
explicit provenance (metas/`merged_note`, memo Task 5). Flagged only where a
cited-prior cell *is* affected by the change under review (strict parse:
compiled reports, M2; depth labels: M1) or provenance is vague/wrong in
detail (m3, m6).

---

## Harness improvement candidates (for later report, NOT to fix in this loop)

Evidence only; these do not change any eval judgement above and are not loop
fix items.

- **H1. `initial-frame` ablation is frames-every-turn.** Live rows:
  `image_sent` true only for initial-frame (6/6 rows), false for all other
  ablations (`cli.py` capture factory + `brain.py` shared capture callable).
  Any live "initial frame" delta is confounded with post-action frames.
  Fix later: decouple initial capture from per-action capture.
- **H2. Prose-as-answer conflation.** Restricted-tools live rows: runtime
  `done=True` 6/6 with 5 `stopped=answer` (model's rejected command spoken as
  text) while verb_match is 1/6; `shortcut-claim` runtime-done but scorer-fail
  in baseline. Runtime `done` must never be quoted as success.
- **H3. `done` unverified.** No evidence check on `done` in the live path
  (mock shortcut-claim done=True 4/4 ablations); predecessor donecheck not
  ported. Verbatim-counted in `analysis-harness.md` §5.
- **H4. Fixed settle.** `SETTLE_S=0.5` + fixed open sleep instead of
  change/stable-frame polling (AUDIT-1 F6, still open). Stale-frame repeats
  were the original loop cause in log-mining.
- **H5. Consent per session, no restore token** (F7 remainder): fresh
  RemoteDesktop+ScreenCast session per `--live` start; unattended drive runs
  impossible. Deferred with blocker note; needs supervised live cycle.
- **H6. No in-brain compaction / image pruning.** Full history re-sent every
  turn (8 images by turn 9 in log-mining); at 32K the run walks into the
  provider limit as an error, not a budget stop. Bench evict-to-50% exists
  only in the bench protocol.
- **H7. Coordinate path unclamped and size-source split.** Parser accepts
  out-of-range grid ints; live mapping uses xrandr display size, not stream/
  PNG size, with no agreement assert (analysis-harness §8). Single-monitor
  corpus verifies correct mapping; multi-monitor/scaled setups unmeasured.
- **H8. No-progress breaker edge cases.** Identical-tuple streak requires the
  whole turn's ok-command tuple to match; frame streak persists across
  frame-less turns (`brain.py:179-205`). Works for single-command loops
  (fired live), worth a unit case for mixed turns when next touched.

---

## Benchmark-inventory checklist (user-added target)

Status as presented in EVAL-RESULTS/README/reports at audit close:

| Benchmark | Status presented | Verdict |
|---|---|---|
| ScreenSpot-v2 | measured, strict headline + lenient provenance (EVAL §2, README) | OK here; stale in compiled reports (M2) |
| 30-step latency | measured A-on headline + A-off secondary (EVAL §3) | OK (m5 labelling) |
| context-scaling | maxima only (EVAL §1/§10 index) | MINOR gap (m10) |
| POPE / MMVP / TruthfulQA | measured n=300, 62-row matrix | OK |
| NIAH (n=9) | measured, SMOKE-labelled | OK as smoke (depth labels: M1) |
| NIAH90 | measured n=90/45 labelled | OK with M1/m2/m3 caveats |
| CHAIR / HallusionBench / HaluEval | **absent everywhere** | **MATERIAL (M3)** |
| LibriSpeech STT | measured WER 1.98% n=200 (recomputed exact) | OK |
| Piper/Edge round-trips | measured n=15, labelled proxy in RESULTS/EVAL §5 | OK (circularity caveated in docs; residual in m9) |
| Command phrases | measured 9/10 (synthetic) | OK in EVAL §5; README qualifier missing (m9) |
| OSWorld / Verified / 2.0 / 2.1 | generic §7 line only in EVAL; detail in memo/model report | **MATERIAL (M5)** |
| WAA / AndroidWorld / WorkArena | one-line not-data-only verdicts (EVAL §7) | OK |
| Cloned feasibility repos | per-repo verdict table (EVAL §7) | OK |
| harness-eval mock | measured (plumbing, labelled) | OK |
| harness-eval live | **EVAL §6/README say not-run; actually measured** | **MATERIAL (M4)** |
| OSWorld-through-harness | absent from EVAL/model report; blocked in harness report | **MATERIAL (M5)** |

Speech spot-checks (recomputed from stored rows): LibriSpeech WER 1.98%
(79/3992, exact 149/200), Piper round-trip 22.1% (33/149, exact 6/15), Edge
14.8% (22/149, exact 8/15, first-audio median 0.84 s, sorted tail
[5.98, 8.00]), commands 9/10 exact (sole miss digit formatting) — all match
published aggregates exactly. No speech numbers were changed by this loop;
round-trip circularity (same Parakeet grades both TTS voices; Piper-generated
command audio; 16.8%↔22.1% same-evening swing) remains caveated in
`analysis-speech.md`/RESULTS and is not presented as MOS anywhere checked.

*Sources: `evals/results/*.jsonl|*.meta.json|summary.json` (62 rows,
recomputed), `superseded-16384/`, `engines/results/A-eval-fix20261225/`
(Fix files + `rescore_strict.py`), v1 ScreenSpot items (A/B/D/F),
`latency-20261223-193459.json` + `latency-A-on-fix20261225.json`,
`evals/items/{niah,niah90,niah90-45}.jsonl`, `evals/speech/results/*.json`,
`runs/evalharness-live-A.jsonl`, bench/freefall code as cited,
`fix-measure-runs.md`. No GPU used; read-only except this memo + SETUP_LOG.*
