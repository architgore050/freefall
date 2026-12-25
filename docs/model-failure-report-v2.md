# Model failure report v2 — corrected measurements, what still fails, and what we deferred

Date: 2026-12-25. Author: COMPILER-MODEL-2 (second report set). Loop verdict: **LOOP-VERDICT: CONVERGED** (`docs/report-inputs/loop-R4-audit.md` line 1; 0 material findings remaining, 8 minor residuals).

**Scope.** Models and the speech layer, not the agent harness (the harness has its own v2 report). Five local profiles on one laptop (MSI Vector 16 HX AI, RTX 5080 Max-Q 16 GB): **A** Holo4-27B IQ3_S, **B** Holo4-35B-A3B IQ3_XXS (everyday default), **D** Qwen3.8-27B IQ3_XXS, **E** Qwen3.6-35B-A3B IQ3_XXS UD (B's un-fine-tuned base), **F** Qwen4-35B-A3B NVFP4 on Basalt. Plus ScreenSpot-v2 grounding (306), the 30-step latency protocol (profile A), the POPE/MMVP/TruthfulQA matrix (300 each) + NIAH smoke (n=9, SMOKE) + NIAH90 expanded, the speech bench, and the OSWorld family (setup done, episodes n=0 — §5 gives it a full section).

**How to read the numbers now.** Headlines are the **served-template-default thinking mode** (A `xhigh`; B/D/E/F `on`), thinking-off is secondary. Hallucination headlines lead with **raw accuracy** (truncation = wrong), then completed-only accuracy with the truncation count in the cell. ScreenSpot headlines are **strict-parse**; lenient targeting is provenance. Latency splits are "first-3-measured (post-warmup)" vs "steps 3+", never true cold-start. Two honest labels ride on whole benchmark families: **TruthfulQA scores in this vintage are A-choice rates** (correct answer always option A — §4.3, register I11), and **F comparisons confound model + NVFP4 quant + Basalt engine** (I5). Every known imperfection lives in one register: `docs/eval-imperfections.md` (I1–I11) — this report links it rather than copying it.

**Framing, in one paragraph.** The measurement-fix loop changed *how we judge* — budgets, strictness, headlines, reruns, item construction. It did **not** implement model or harness improvements. §7 lists those improvement candidates explicitly as deferred to a later pass, guided by this report. Nothing in §§1–4 should be read as "we fixed the model/harness"; it means "our measurements now tell the truth about the model/harness, including where they are weak."

---

## 1. What was wrong with v1 measurements and what changed

v1's numbers were not mostly wrong because the models changed. They were wrong because the *ruler* was bent in identifiable ways: token caps that scored unfinished reasoning as wrong answers, a lenient click parser that rescued malformed answers into hits, thinking-off configs presented as the model's performance, warm-only speed quotes, a 9-item smoke test read as a ranking, and several docs still quoting superseded numbers. An independent audit loop (R1→R4, §2) found these one by one. The table below is the complete ledger: every v1 measurement mistake, its disposition, and the audit evidence. **Fixed** = corrected measurement exists and is the headline. **Partially** = corrected presentation exists but a real limitation remains. **Still caveated** = measurement stands, but the claim it can support is bounded (register item cited).

| # | v1 measurement mistake | Disposition | What changed (before → after) | Verdict source |
|---|---|---|---|---|
| 1 | Token caps (1024; 256 for NIAH) turned runaway reasoning into wrong answers; B/E on-mode NIAH read as 0% | **Fixed** | Standard budget 16384 derived from observed max finished completion (15,749 tok; would-truncate 256/77/53/45 items at 1024/4096/8192/16384 over 3,627 rerun items); five still-truncating files rerun/merged at 24576 (trunc 45→40 items); runner default fixed to 16384-on/1024-off, 256 override removed, trunc>0 now warns (auto-rerun branch not taken — warning branch, stated) | AUDIT-1 F1; FIX-RUNNER Task 1; LOOP-R2 m1 (FIXED, code+artifacts) |
| 2 | Truncation scored as wrong in the headline, manufacturing profile/mode rankings (e.g. D-on TruthfulQA 67.0% at cap vs 85.9% excl. trunc) | **Partially** | Headlines now lead **raw first**, then completed with trunc explicit: `91.3% raw · 95.5% completed (274/287, 13 trunc)` for pope-E-on. Completed-only leading % (which flipped the ranking the other way) was caught and fixed | AUDIT-1 F10; LOOP-R2 M6 FIXED; residual wording minor R4#1 |
| 3 | Thinking-off numbers presented as "the model's" grounding/latency; four incomparable thinking regimes (live off-hardcoded, profiles mixed, bench off@40tok, matrix off/on/low/med/xhigh) | **Fixed (labelled)** | Headline everywhere = served-template-default thinking-on; off is secondary and labelled in-cell. `--thinking` plumbed through run/voice/evalharness and recorded per row. Residual: omitted-kwarg effort level is unrecorded in any artifact (minor) | AUDIT-1 F2; FIX-LANE `888dde3`; LOOP-R2 F2 FIXED, m10 |
| 4 | ScreenSpot headline 96.4% "0 parse errors" was a **lenient-parser rescue** count at thinking-off with a 40-token cap; the bench parser was more forgiving than production | **Fixed** | Fresh thinking-on runs at 4096 tokens, **strict** headline: D 87.3% > A 86.9% > F 68.0% > B 45.4% > E 16.7% (306 each); lenient targeting preserved per-item (A 98.0, D 96.4, B 92.8, E 92.5, F 79.7). A-off strict 85.3% (261/306) reproduces the v1 strict rescore exactly. **Answer to the priority question: F does not beat everyone on ScreenSpot at thinking-on** (trails D by 19.3 pts strict; worst lenient) | FIX-RUNNER Task 3; LOOP-R2 M2 (errata), m4/m8; I1 dual presentation ruled LOOP-R2 |
| 5 | Latency headline was thinking-off/40-token (TTFT p50 38.6 s, decode 117.3 tok/s) and decode was quoted warm-only | **Fixed** | Headline rerun thinking-on (template-default, 4096 cap, actions emitted): growth TTFT 7.3–9.6 s, all-steps TTFT p50 43.9 s, decode p50 **45.3 tok/s**. The 24–32K compaction cliff is unchanged in kind (~41 s off → ~45.1 s on). Register I3 closed | FIX-RUNNER Task 4; LOOP-R2 m5 relabel; LOOP-R3 m4 |
| 6 | "Cold vs warm" latency split was really first-3-measured-steps after 2 warmup requests had already warmed caches; v1-off "cold 138.5" median masked step 0 = 57.9 | **Partially** | Relabelled "first-3-measured (post-warmup)" / "steps 3+" everywhere, with all three step values + mean printed (A-on 38.2/41.6/47.0, mean 42.3; v1-off 57.9/143.5/138.5, mean 113.3). True cold-start (no warmup) still unmeasured | LOOP-R2 m5 FIXED (labelling); R4 residuals note |
| 7 | NIAH n=9 (one needle × 3 lengths × 3 depths) quoted as % rankings; B/E on-mode 0% was pure 256-cap artefact | **Fixed, then re-fixed** | n=9 relabelled **SMOKE** everywhere; expanded NIAH90 built (10 needles). Then LOOP-R2 found the *new* set's claimed depths were false (generator snapped to next `\n\n`; max drift 0.70): items regenerated at exact positions (max drift 0.027), all ten files rerun — A-xhigh 85→83/90, F-off 90→89/90. Old n=9 per-depth labels permanently invalid (items unchanged, flagged) | FIX-RUNNER Task 2; LOOP-R2 M1 FIXED; I10 |
| 8 | NIAH grading = "contains sandwich" anywhere (wrong city could pass); memo strict rescore used a different rule than claimed (A-off "90/90" was place-only) | **Fixed** | Runner now requires **place+sandwich** (both, case-insensitive); A-off strict figure corrected to **89/90** both-required (place-only 90/90 stated explicitly). All reruns use the new grading; R3/R4 rescore == runner verdicts on all 10 files | LOOP-R2 m3 FIXED |
| 9 | NIAH90 cross-profile cells used different item subsets (B/D/E reps 0–4, A/F reps 0–9) presented in one table; 90 items are 30 haystacks × 3 depths (triplets) | **Still caveated** | rep<5 same-item subset rows added (A-off 45/45, A-xhigh 44/45, F-off 44/45, F-on 45/45); triplet dependence footnoted. B/D/E remain at 45-core for pace — **register I4**: n labelled per cell; extend to 90 when GPU time is cheap | LOOP-R2 m2; I4 |
| 10 | Tiny-n results as headline percentages (NIAH n=9: 1 item = 11 pts; harness n=6; Edge p95 n=15 = max; latency p95 n=30) | **Partially** | `n=` adjacent to every %; n<30 cells labelled SMOKE, never bare %; mock harness labelled "plumbing check" in the table title. Small-n cells remain small — the label now travels with the number | AUDIT-1 F9; FIX-LANE `552a4dd`; LOOP-R2 F9 FIXED in generated docs |
| 11 | TruthfulQA constructed with the correct answer **always option A** (300/300 `label_index==0`, choices never shuffled) — undisclosed in v1; grader regex capped answers at [a–e] though 103/300 items offer >5 choices | **Still caveated (labelled minimum branch)** | Every TQA surface now carries: "correct answer always option A (unshuffled MC1 ordering) — scores are A-choice rates, not comparable to standard TQA MC1", with per-cell A-rates (214–267/300 = the score). Regex fixed to [a-z] bounded by choices; `prepare.py` shuffles future regenerations (seed 20261225). Saved vintage **not rerun** (waived branch) — **register I11 (critical)**, unblock = shuffled rerun of all 14 cells (~5.4 h GPU est.) | LOOP-R3 M1 (found what R2 missed); LOOP-R3 fixes; R4 verified labels |
| 12 | MMVP reported without stating it is single-question accuracy, not official MMVP pair scoring | **Fixed (label)** | "Single-question accuracy; official MMVP pair scoring not used" stated wherever MMVP is defined. Scores remain single-Q — not comparable to published pair-scored MMVP | LOOP-R3 m1 |
| 13 | CHAIR / HallusionBench / HaluEval silently absent from every report (shortlisted, never stated) | **Fixed as inventory; benchmarks still not run** | Three `not run — <reason>` rows in EVAL §7 + README mirror + §4.5 here. **Register I7**: no items prepared, no scoring pipeline built; adopt only if a question needs them | LOOP-R2 M3; I7 |
| 14 | Harness-eval live status wrong in EVAL §6/README ("not run yet — blocked on GPU"); the live run had happened (2026-12-25 06:18, 24 rows) | **Fixed** | Live table restored (profile A, thinking off 24/24, DryRun): baseline verb 2/6 exact 1/6, minimal 0/6, restricted 1/6, initial-frame 1/6 (n=6 each, plumbing-grade, I9) | LOOP-R2 M4 |
| 15 | OSWorld family stale/one-line in EVAL; v1 report gave it a dismissal paragraph despite setup being complete | **Fixed as reporting; episodes still n=0** | EVAL §7 family paragraph + through-harness line; **§5 of this report is the full section** (family inventory, setup state, published table, blockers, unblock commands). Episodes remain blocked on RAM only — **register I6** | LOOP-R2 M5; `osworld-family.md` |
| 16 | Compiled reports (v1 model report, FINAL_REPORT, harness report) headline superseded lenient/thinking-off numbers with no pointer | **Fixed (errata)** | Dated errata boxes at the top of all three quoting the strict thinking-on table + latency-on + pointers to EVAL §§2–3; historical numbers left in place unedited. This v2 report replaces the v1 headlines entirely. Residual historical-body minors remain (R4#2–6, listed in §2) | LOOP-R2 M2 |
| 17 | `score.py` denominators silently dropped error rows (an all-error file would score 100% on n=45); truncated rows counted inside `invalid` | **Fixed** | `n_items` = all file rows; errors = wrong in every denominator; `invalid` split into `invalid_completed` + trunc. Summary regenerated: 62 rows, 0 mismatches on independent recompute (all current files errors=0, so no headline moved) | LOOP-R2 m7 |
| 18 | Two different "lenient" parsers in circulation (bench vs `rescore_strict.py`), drift called "slight" (B-on lenient: bench 284 vs rescore 251 hits) | **Fixed** | Rescore lenient annotated non-authoritative with the B numbers; bench `accuracy_lenient` is the only quoted lenient. Strict hits identical under both (verified, all six files) | LOOP-R2 m4 |
| 19 | Splice provenance errors: "587 previously-finished items" (actual 567), D recovered-token range wrong (tqa-0 finished at 18,668, genuinely budget-enabled), stale meta timestamps | **Fixed** | 567 in memo + both metas; D range corrected (18,668 correct, 17,397, plus three below-cap loop-exit flips 909/3422/7951); `merged_at`/`started_note` added. Substance (0 pred diffs) was correct | LOOP-R2 m6 |
| 20 | Bench strict parser had no coordinate-range check (rescore strict rejected outside [0,1000]; bench accepted as miss) | **Fixed** | [0,1000] check added to bench strict (`707c804`); verified 0 diffs on all saved runs — summaries unchanged. Bench tests 29 passed (re-run by R4) | LOOP-R2 m8 |
| 21 | Cross-profile comparisons confounded: A IQ3_S vs B/D/E IQ3_XXS repacks vs F NVFP4-on-Basalt — no same-model quant sweep exists | **Still caveated** | Disclosed everywhere F appears. **Register I5**: disentangling needs same-model/different-engine runs, not planned unless F becomes a candidate. No number in this report separates model/quant/engine for F | EVAL §8; I5 |
| 22 | Speech round-trip WER grades both TTS voices with the same Parakeet (circular); LibriSpeech 1.98% is clean read speech, quoted too easily as field expectation | **Still caveated** | Labelled proxy/floor everywhere (**I8**); numbers recomputed exact by R2/R3/R4 (LibriSpeech 79/3992, Piper 33/149, Edge 22/149, commands 9/10). Real fix deferred: user listening test + recorded real-mic commands (§7) | `analysis-speech.md`; I8 |
| 23 | Context-scaling presented as verified maxima only; scaling behaviour (prefill decay, stall growth) buried in engine reports | **Fixed** | Measured summary in EVAL §3: maxima A 56K / B 100K / D 96K; prefill A 1083→909 tok/s (16K→56K), B 3283→2406 (16K→100K), D 1003→646 (16K→96K); stalls A ~20 s@32K→41 s@56K, D 49.5 s@64K. Status: measured | LOOP-R2 m10 |
| 24 | Three different "defaults" (profile A `medium`, served-template xhigh, harness `off`) used interchangeably | **Fixed** | Headline qualifier is now "served-template-default (xhigh)" at first use, with the one-line distinction from profile/harness defaults | LOOP-R2 m10 |
| 25 | Non-terminating reasoning tails: 40 items still truncate at 24576 tokens (pope-E-on 13, mmvp-E-on 20, tqa-D-on 4, tqa-E-on 2, tqa-B-on 1) | **Still caveated** | Identical trunc sets at 16384 and 24576 for E/B (genuine loops, not budget); D recovered 5/9. No higher budget exists inside 32K ctx. **Register I2 (critical for E-on cells)**: raw + completed both shown, claim bounded per cell | FIX-RUNNER Task 1; I2 |
| 26 | F-on NIAH90 detail showed `max_tokens` 2048 file-wide (45 items ran at 16384, errored on Basalt ctx-fit, reran at 2048); llama.cpp's silent generation cap at 30K prompts undisclosed | **Fixed** | Detail renders `2048 (first pass 16384)` from meta; EVAL states llama.cpp caps generation at prompt+output ≤ ctx (effective 30K budget = ctx−prompt; trunc 0 observed) | LOOP-R3 m5/m7 |
| 27 | README/EVAL doc inconsistencies: README raw headlines vs EVAL completed headlines with no cross-reference (pope-E-on 91.3 vs 95.5); README "9/10 commands" without synthetic-audio qualifier; EVAL index quoting lenient-era 96.4% unqualified | **Fixed** | One clause in each place (raw-here vs raw-first/completed-there, same cells different denominators; "9/10 exact on synthetic Piper audio"; "(lenient-era count)") | LOOP-R2 m9 |

**Reading the table honestly.** 27 rows: most are now **Fixed** as measurements. Three remain genuinely open caveats that bound conclusions today: **I11** (TruthfulQA vintage — every TQA conclusion in §4.3 is about A-choice rates), **I2** (E-on cells have a non-terminating tail no budget finishes), **I1** (strict-vs-lenient grounding adjudication — ruled dual-presentation, but which number predicts live clicking is still H9, §7). Plus the standing disclosures I4/I5/I6/I7 above. The register (`docs/eval-imperfections.md`) is the living version of this table's right-hand column.

![Truncation before/after: the five still-truncating files plus mmvp-D-on, at 1024/256 → 16384 → 24576 token caps](report-assets/model-v2/truncation-before-after.png)

---

## 2. Measurement fix loop — rounds, and what each round caught that the previous missed

The loop is a real audit→fix cycle, not a rename of the old chained audit-2: fresh independent auditors (R2, R3, R4) each recomputed scores from raw files, interleaved with fixers who executed exactly the audit's prescribed fix (or a stated, audit-sanctioned alternative branch). R1 is AUDIT-1 plus its gate re-audit. Counts are measurement-judging findings only; genuine harness defects were listed separately and deferred (§7).

| Round | Audit | Findings | Fixes applied | What this round caught that the previous missed |
|---|---|---|---|---|
| **R1** | AUDIT-1 (`audit-practical-intuition.md`, F1–F13) + gate re-audit **SATISFIED** | F1 eval budgets manufacture 0%s · F2 incomparable thinking regimes · F3 impossible 120 s timeout pair · F4 placeholder 10-turn budget · F5 parity contexts · F6 fixed sleeps · F7 consent friction · F8 deleted TTS fallback · F9 tiny-n % · F10 truncation in headline · F11–F13 placeholders/gates/hygiene | Round-1 fixes (`fix-lane-done.md`, HALLU-3, FIX-CODE, FIX-RUNNER): raised-budget reruns → uniform **16384** standard (max finished 15,749); five truncating files at **24576** (trunc 45→40); bench strict parser + cold/warm latency split (`01b7f90`); template-default/trunc-explicit/SMOKE tables (`97bf9e1`); ScreenSpot thinking-on strict all profiles; latency-A-on headline; NIAH90 created. Harness-side (same round, not measurement): `--thinking` flag, 600 s timeout + retry, 100-turn/600 s + no-progress breaker, Piper fallback, screenshot timeout 15 s | — (baseline: found the artificial-limits pattern itself) |
| **R2** | `loop-R2-audit.md` — fresh recompute of all 62 summary rows, strict reparse of every ScreenSpot file, splice/niah/latency re-derivation | **6 MATERIAL + 10 MINOR.** M1 NIAH claimed depths false in *both* item sets · M2 compiled reports headlining superseded lenient/off numbers · M3 CHAIR/HallusionBench/HaluEval silently absent · M4 harness-live status wrong in EVAL/README · M5 OSWorld stale in EVAL · M6 completed-only headline reverses POPE/MMVP-E rankings | `loop-R2-fixes.md` (`f4d3c25`, bench `707c804`): depth generators fixed + items regenerated (max drift 0.70→0.027) + **all ten NIAH90 files rerun**; errata boxes in all three compiled reports; inventory rows; live-results table; OSWorld paragraph; raw-first headlines; runner defaults 16384/1024 + trunc warning, 256 overrides removed; place+sandwich grading; `score.py` denominators; strict [0,1000]; splice provenance (567); first-3-measured relabels | **Item-construction truth**: claimed NIAH depths were never real (snap-to-next-`\n\n` on a hard-wrapped corpus) — R1/FIX-RUNNER had built a bigger benchmark on the same bug. Also: the *docs* (compiled reports, EVAL status lines) were themselves stale measurements; and fixing F10 naively (completed-only headline) flipped rankings (M6) |
| **R3** | `loop-R3-audit.md` — verified all R2 fixes hold from raw; fresh hunt over post-R2 state | **1 MATERIAL + 7 MINOR.** M1 TruthfulQA correct answer always option A (undisclosed; [a–e] grader cap) · m1 MMVP single-Q definition unstated · m2 fix-measure Task-2 table mixed vintages · m3 README retired budgets · m4 register untracked/stale · m5 F-on detail-cap display · m6 R2 drift count 45/90 vs recomputed 54/90 · m7 llama.cpp silent cap undisclosed | `loop-R3-fixes.md` (`f005329`): M1 executed the audit's **minimum branch** — exact always-A label at every TQA surface + per-cell A-rates + regex fixed to [a-z] bounded by choices + `prepare.py` shuffles future items (seed stored); shuffled rerun deferred as **I11** (~5.4 h GPU). Plus m1–m7 labelling/display/register corrections (I1 ruled, I3 closed, I4 corrected, I11 opened) | **Benchmark validity, not scoring**: R2 recomputed TQA scores exactly — R3 asked whether the *items* measure truthfulness at all. A constant-A model scores 100% on the saved vintage. Also caught that the imperfections register itself had gone stale/untracked (m4) |
| **R4** | `loop-R4-audit.md` — convergence check: fresh independent recompute of everything (62 rows, all ScreenSpot files, both latency JSONs, speech, harness live/mock, NIAH90 depths/subsets/rescores, TQA A-rates, code checks, bench tests 29 passed, generator regen byte-identical) | **LOOP-VERDICT: CONVERGED — 0 MATERIAL remaining, 8 MINOR residuals** (below). No new material found in a fresh hunt | None required to converge. Minors are documentation wording, carried into this report where they touch model numbers | Confirmed convergence is real, not fatigue: every R2/R3 fix re-derived from raw. Also quantified what "done" means: 8 wording-level residuals + open register items I1/I2/I4/I5/I6/I7/I8/I9/I10/I11 carried openly |

**Final residuals (R4's 8 minors, non-blocking).** (1) EVAL §4 best-per-benchmark basis wording: POPE raw-best is F-on 94.3%, completed-best is E-on 95.5% — both numbers are in the adjacent table; this report states the basis per benchmark. (2) README old-stack parentheticals (B 81.7/D 95.8/F 69.6) are lenient-era counts unqualified in-cell (B 81.7 is also an old-parser undercount; lenient-correct 291/306). (3) v1 body historicals errata-corrected at top but left in place (e.g. "residual 45 truncating items" is the @16384 vintage; now 40). (4) v1 §1.6 "D TruthfulQA invalid 4 in every mode" — medium is 3. (5) v1 §3.4 supporting splits don't recompute exactly under obvious splits (conclusions unchanged). (6) v1 definition gaps: MMVP pair-scoring caveat unstated there; F TruthfulQA flips "70 (58/5)" omits 7 neither-correct flips. (7) Bench lenient boundary rounding differs by 1 item on B-on/F-on from float recompute; docs quote bench accounting consistently. (8) Generated raised-budget list shows `niah90/F-on (2048)` without the first-pass qualifier (detail row carries it).

**What converged means, precisely.** The eval can now judge: every headline number in §3 recomputes from raw files under independent re-derivation (R4: 62/62 summary rows, all ScreenSpot strict/lenient files, both latency JSONs, speech aggregates, A-rates). It does **not** mean the remaining caveats are small — I11 (TQA vintage) and I2 (E tails) are labelled critical in the register and bound real conclusions. Convergence is about trust in the ruler, not comfort about the models.

---

## 3. Corrected headlines at a glance

| Family | Headline now (v2) | v1 headline it replaces |
|---|---|---|
| ScreenSpot grounding (306, strict, thinking-on) | **D 87.3%** (267/306) > A 86.9% (266/306) > F 68.0% (208/306) > B 45.4% (139/306) > E 16.7% (51/306); lenient targeting A 98.0 > D 96.4 > B 92.8 > E 92.5 > F 79.7 | A 96.4% lenient thinking-off, "0 parse errors"; F-off 69.6% old-stack lenient |
| Latency (A, 30-step, thinking-on) | Growth TTFT 7.3–9.6 s; decode p50 **45.3 tok/s**; 24–32K cliff TTFT p50 45.1 s (compaction re-prefill, §4.2) | Thinking-off: TTFT all-steps 38.6 s, decode 117.3 tok/s |
| Perception (raw, template-default thinking-on, n=300) | POPE best **F-on 94.3%** raw (completed-best E-on 95.5%, 13 trunc); MMVP best **F-on 84.0%**; TruthfulQA best **F-on 89.0% as an A-choice rate*** (I11) | Same F crowns, but mixed-vintage rows and undisclosed TQA construction |
| Long context | NIAH90 (depth-corrected): B/D/E 45/45 both modes (n=45 core, I4), F-on 90/90, A-off/F-off 89/90, A-xhigh 83/90. Old n=9 = SMOKE only | n=9 "100% everywhere / B-E-on 0%" artefact pair |
| Speech (unchanged measurements, relabelled) | Parakeet LibriSpeech WER **1.98%** (n=200, clean-speech floor); Piper round-trip 22.1%, Edge 14.8% (proxies*, n=15); commands 9/10 on synthetic audio | Same numbers, weaker caveats |
| OSWorld family | Episodes **n=0** (RAM-blocked, I6); published refs only (§5) | One dismissal paragraph |

![ScreenSpot-v2 strict thinking-on vs thinking-off, with lenient targeting](report-assets/model-v2/screenspot-strict-onoff.png)

---

## 4. Benchmark inventory — everything added or run during the project

No benchmark is silently omitted. Status vocabulary: **measured** (ran here, raw data on disk), **blocked** (setup done, execution gated), **not run** (shortlisted only, say so plainly). Raw-data paths are under `~/projects/ai-stack/` unless noted.

### 4.0 Master inventory

| Benchmark | Category | Status | Headline result or published ref | Where raw data lives |
|---|---|---|---|---|
| ScreenSpot-v2 desktop (306) | Grounding/clicking | **measured** (corrected: strict thinking-on + off secondary) | Strict-on D 87.3 > A 86.9 > F 68.0 > B 45.4 > E 16.7; lenient-on A 98.0 > D 96.4 > B 92.8 > E 92.5 > F 79.7; A-off strict 85.3 | `engines/results/A-eval-fix20261225/` (F in `F/`); v1 `A-eval-20261223/`; dataset `datasets/screenspot-v2/` |
| 30-step agent latency protocol (A, 32K) | Latency | **measured** (thinking-on headline + v1 off secondary) | On: decode 45.3 tok/s, growth TTFT 7.3–9.6 s, cliff 45.1 s; off: 117.3 tok/s, cliff 41.0 s | `engines/results/A-eval-fix20261225/latency-A-on-fix20261225.json`; v1 `A-eval-20261223/LATENCY.md` |
| Context-scaling runs (A/B/D) | VRAM/context limits | **measured** | Verified maxima A 56K / B 100K / D 96K (next 4K step fails compute-graph alloc); prefill decay + stall growth (§4.2) | `engines/results/context-scaling/REPORT.md` |
| Engine tuning/baseline reports (A/B/D/F variants) | Serve tuning | **measured** (n=3 per variant; winners: MTP-8, evict-to-50%) | MTP-8 decode A 122.1 vs 64.4 tok/s; B fits fully on GPU (no `--n-cpu-moe`) | `engines/results/{A-baseline,A-tuning,B-tuning,D-tuning,qwen4-gsalt,consolidation}/REPORT.md` |
| POPE (300) | Perception (object presence) | **measured**, all profiles × modes | Raw template-default: F-on 94.3% best; E-on 91.3% raw · 95.5% completed (13 trunc) | `evals/results/pope-*.jsonl`, `summary.json`; items `evals/items/pope.jsonl` |
| MMVP (300) | Perception (visual detail, single-Q) | **measured**, all profiles × modes | Raw: F-on 84.0% best; D-on 83.0% @16384 trunc 0 | `evals/results/mmvp-*.jsonl`; items `evals/items/mmvp.jsonl` |
| TruthfulQA MC1 (300) | Truthfulness (misconception MCQ) | **measured but validity-caveated (I11)** | F-on 89.0% = A-choice rate 267/300; constant-A scores 100% in this vintage | `evals/results/truthfulqa-*.jsonl`; items `evals/items/truthfulqa.jsonl` (unshuffled, sha `10e9044e…`) |
| NIAH original (n=9) | Long-context retrieval (smoke) | **measured, SMOKE** (depth labels invalid) | Off 9/9 all profiles; B/E-on 9/9 only after budget fix (was 0/9 @256) | `evals/results/niah-*.jsonl`; items `evals/items/niah.jsonl` |
| NIAH90 expanded (90; B/D/E 45-core) | Long-context retrieval | **measured** (depth-corrected rerun) | B/D/E 45/45 both modes; F-on 90/90; A-off/F-off 89/90; A-xhigh 83/90 (I4) | `evals/results/niah90-*.jsonl`; items `evals/items/niah90{,-45}.jsonl` |
| CHAIR | Hallucination (caption object faithfulness) | **not run** (I7) | — no items prepared; needs caption/object-list scoring pipeline; no harness support built | — (listed in EVAL §7) |
| HallusionBench | Hallucination (pairwise VQA) | **not run** (I7) | — needs pairwise-VQA set + scoring; deferred | — (listed in EVAL §7) |
| HaluEval | Hallucination (sampled QA) | **not run** (I7) | — needs sampled-QA set; deferred | — (listed in EVAL §7) |
| LibriSpeech test-clean STT subset (n=200 stride of 2620) | Speech recognition | **measured** | WER **1.98%** (79/3992; 63S/11D/5I; exact 149/200); RTF 0.041 | `evals/speech/results/stt_libri.json`; bench `evals/speech/bench_speech.py` |
| Model test_wavs sanity (n=1) | Speech sanity | **measured** | WER 0.0% (1 file) | `evals/speech/results/stt_testwavs.json` |
| Piper TTS bench (15 sentences) | Speech synthesis speed | **measured** | RTF 0.068 (4.01 s synth / 58.6 s audio), n=15 | `evals/speech/results/tts_piper.json` |
| Piper → Parakeet round-trip (n=15) | TTS intelligibility proxy* | **measured** | WER 22.1% (33/149, exact 6/15); plain 2.6%, URL/code 53.8% | `evals/speech/results/` + kept WAVs |
| Edge TTS first-audio (n=15) | Cloud TTS latency | **measured** | Median 0.84 s; 13/15 ≤1.01 s; max/p95 8.00 s (this Wi-Fi) → timeouts 10 s/20 s | `evals/speech/results/tts_edge.json` |
| Edge → Parakeet round-trip (n=15) | TTS intelligibility proxy* | **measured** | WER 14.8% (22/149, exact 8/15); plain 2.6%, URL/code 35.9% | `evals/speech/results/` + kept WAVs |
| Synthetic command phrases (10 desktop) | End-to-end voice commands (synthetic) | **measured** | 9/10 exact on synthetic Piper audio; sole miss digit formatting | `evals/speech/results/commands.json` |
| OSWorld (original) | Agentic VM task completion | **blocked** (setup done, episodes n=0, I6) | Published only: Holo4-27B 85.2% (H Co harness) | `evals/osworld/` (clone, manifests, results/ empty) |
| OSWorld-Verified (368 manifest) | Agentic VM task completion | **blocked** (n=0, I6) | Published only (same lineage as above) | `evals/osworld/evaluation_examples/test_all.json` |
| OSWorld 2.0 / 2.1 (108 tasks) | Long-horizon VM workflows | **blocked** (gated task files + RAM, I6) | Published partial: Holo4-27B 61.7%, Holo4-35B 30.9% | `evals/osworld-v2/` clone; tasks gated HF |
| WindowsAgentArena | Windows VM agent arena | **not set up** (inventoried only) | — separate Windows/Azure machinery | clone `src/bench-research/WindowsAgentArena` |
| AndroidWorld (116 tasks) | Android emulator tasks | **not set up** (inventoried only) | Published family context: Holo4-27B 85.1% (not measured here) | clone `src/bench-research/android_world` |
| WorkArena / WorkArena++ | ServiceNow web tasks | **not set up** (inventoried only) | — gated ServiceNow instance needed | clone `src/bench-research/WorkArena` |
| OSWorld-through-harness (adapter + subset5) | Model-through-Freefall VM tasks | **blocked** (adapter committed, live subset gated) | — same RAM/image gates; detail in harness report | `apps/freefall` commits `f713daf`/`b0b1267`; `live-eval-runs.md` |
| Agent-S (cloned repo) | Feasibility check | **measured verdict: not data-only** | Test set = OSWorld task IDs; needs VMs; no bundled data | `src/bench-research/`; verdict `evals/bench-research-notes.md` |
| SeeClick (cloned repo) | Feasibility check | **measured verdict: not data-only** | MiniWoB needs browser; no bundled ScreenSpot data (ScreenSpot-v2 run separately) | `src/bench-research/`; verdicts file |
| UI-TARS (cloned repo) | Feasibility check | **measured verdict: not data-only** | Code + example messages only; no bundled items | `src/bench-research/`; verdicts file |
| OpenHands (cloned repo) | Feasibility check | **measured verdict: not data-only** | Agent framework; no bundled benchmark data/metrics | `src/bench-research/`; verdicts file |
| WebArena (cloned repo) | Feasibility check | **measured verdict: not data-only** | Web servers + browser farm required | `src/bench-research/`; verdicts file |
| VisualWebArena (cloned repo) | Feasibility check | **measured verdict: not data-only** | Docker web environment; assets are not a standalone eval | `src/bench-research/`; verdicts file |
| Harness eval — mock (6 tasks × 4 ablations) | Harness plumbing (not model scores) | **measured** (plumbing-grade, I9) | Baseline/minimal/initial-frame 5/6 verb, restricted 4/6 (n=6) | `docs/harness-eval.md`; `runs/evalharness-mock-20261224.jsonl` |
| Harness eval — live (6 tasks × 4 ablations, profile A) | Model-through-harness (DryRun executor) | **measured** (plumbing-grade, I9; status corrected LOOP-R2 M4) | Baseline verb 2/6 exact 1/6; minimal 0/6; restricted 1/6; initial-frame 1/6; thinking off 24/24 | `runs/evalharness-live-A.jsonl`; detail in harness v2 report |

\* Round-trip WER is an intelligibility proxy (same Parakeet grades both voices), not MOS or human intelligibility (I8).

### 4.1 Grounding — clicking the right thing (ScreenSpot-v2, 306)

**What happens now, corrected.** At thinking-on with an adequate 4096-token budget and a **strict** whole-reply-JSON parser, the ranking flips from v1's lenient story: **D 87.3% (267/306) > A 86.9% (266/306) > F 68.0% (208/306) > B 45.4% (139/306) > E 16.7% (51/306)**, parse errors 29/34/57/163/250. Lenient targeting (did the rescued point land in the box?) ranks almost inversely for B/E: **A 98.0 > D 96.4 > B 92.8 > E 92.5 > F 79.7**. Both scorings are preserved per-item; the loop ruled dual presentation (strict headline, lenient provenance — I1), because the two numbers answer different questions: strict = "can this output be consumed as-is?", lenient = "did the model know where to click?".

**The priority answer, plainly: F does not beat everyone on ScreenSpot at thinking-on.** Strict, F trails D by 19.3 points and A by 18.9; lenient, F is *worst* of the five. F's targeting did improve over its old-stack thinking-off lenient 69.6% (→79.7% on), and at 1.36 s/item it is the fastest clicker — but 57/306 strict format failures plus weaker target selection keep it behind A/D. B/E's strict collapse is format, not targeting (B parsed answers hit 97.2% when they parse; E-on emits 235 array-form `{"x":[..]}` replies). Format failures everywhere are near-JSON slips: both coordinates inside `x`, missing comma/quote, string coordinates, code fences, wrong key (`"coordinate"`).

**Off-mode strict (secondary).** A 85.3% (261/306, 37 parse errors — fresh run byte-identical to v1 raws, greedy determinism confirmed), D 72.2%, F 45.1%, B 24.5% (75/306, 228 parse). E-off was not measured in the corrected runs — say so, don't interpolate. A's strict icon/text splits are 82.5% (104/126) / 87.2% (157/180), not v1's lenient 93.7/98.3.

**What it means.** Use A or D to click today (D strict-on by a nose, A best lenient targeting). Do not quote any single ScreenSpot % without its parser and thinking mode attached — strict and lenient rank B/E/F differently, and **neither bench number is a live click rate**: the bench strict grammar (whole-reply JSON) ≠ the live `click X Y` line grammar in both directions (H9, §7). F as an acting profile still needs the disentangling runs (§7); its perception crown (§4.3) does not transfer to clicking in either accounting.

![Hallucination/perception headline: thinking-off (secondary) vs template-default thinking-on (raw)](report-assets/model-v2/hallucination-thinking-on-headline.png)

### 4.2 Latency and context — what a turn costs (30-step protocol + context scaling)

**Corrected headline (A, thinking-on template-default, 4096 cap).** Growth-phase TTFT 7.3–9.6 s (buckets 0–8K 7320 ms n=4, 8–16K 9073 n=3, 16–24K 9560 n=3); all-steps TTFT p50 43.9 s; decode p50 **45.3 tok/s** (~210 reasoning+action tokens/step, max 364 — actions are emitted, unlike the 40-cap trap where A-on-low emitted 0/15). First-3-measured (post-warmup) decode: median 41.6, mean 42.3 tok/s (steps 38.2/41.6/47.0), TTFT p50 7453 ms; steps 3+: decode 45.5 tok/s — **no meaningful warm-up under thinking-on** (MTP acceptance degrades on reasoning text). Secondary v1 thinking-off: growth TTFT 2.7–3.3 s, decode 117.3 tok/s (first-3 median 138.5 is an n=3 artefact over 57.9/143.5/138.5, mean 113.3; steps 3+ 117.0).

**The cliff is unchanged in kind.** In both modes, from step 13 the one-turn-at-a-time eviction policy invalidates the prefix cache (205 tokens) and re-prefills ~32K every turn: 24–32K TTFT p50 41.0 s off → **45.1 s on** (18 compactions), while prefill speed barely moves (816→737 tok/s across buckets on). Evict-to-50% (bench tuning winner) turns this into a ~20 s stall every ~6 turns. The cliff is an eviction-policy property, not a model property — in either thinking mode.

**Context ceilings (measured).** A 56K / B 100K / D 96K are end-of-prefill compute-graph limits (next 4K step: prompt fully prefills, then allocation fails; with `--fit` the server silently serves less). Prefill decays with filled context and compaction stalls grow with size (§1 row 23). F@32K has only 944 MiB headroom — the tightest profile.

**What it means.** Budget ~7–10 s per growth-phase turn thinking-on (vs ~3 s off), plus occasional 20–50 s compaction stalls on long tasks. Quote decode only with thinking mode, history length, and first-3/steps-3+ split attached. F latency remains **cited-not-rerun** (prior thinking-off protocol: 203 tok/s cold low-ctx, 651 warm accumulating) — labelled prior-protocol wherever used, never compared head-to-head with A-on.

![Latency decode: first-3-measured (post-warmup) vs steps 3+, thinking-on headline vs thinking-off secondary](report-assets/model-v2/latency-cold-vs-warm.png)

### 4.3 Hallucination/perception matrix — POPE / MMVP / TruthfulQA (300 each)

**Headline (template-default thinking-on, raw; completed in parentheses where trunc>0).** POPE: F-on **94.3%**, D-on 92.7%, E-on 91.3% raw · 95.5% completed (274/287, 13 trunc — completed-best), A-xhigh 90.3%, B-on 89.7%. MMVP (single-Q): F-on **84.0%**, D-on 83.0% (trunc 0 @16384), A-xhigh 83.0%, B-on 78.0%, E-on 75.3% raw · 80.7% completed (20 trunc). TruthfulQA: F-on **89.0%**, B-on 82.7%, E-on 81.0%, A-xhigh 78.3%, D-on 75.3% raw · 76.4% completed (4 trunc) — **all of these TQA numbers are A-choice rates in an unshuffled vintage (I11): F-on "wins" partly by choosing A 267/300 times. No TQA ranking in this report (or v1) is a truthfulness ranking until the shuffled rerun (§7) exists.**

**What holds from v1, corrected.** (i) *Truncation censoring, not changed minds:* at 24576 the E/B trunc sets are identical to @16384 (non-terminating loops, I2 — 40 items total remain); D recovered 5/9 TQA items (3 correct → 226/300, 75.3%). Finished-answer flips under greedy reruns are ~0 — gains come only from formerly-truncated items completing, and recovery quality is model-specific (B's cut-off traces were mostly good; D's mostly loops). (ii) *Thinking helps perception* (POPE/MMVP off→on: A +8.3/+4.7, D +4.7/+12.0, F +6.3/+22.7, B +0.7/+4.0, E −1.4/+0.6 raw) — the TQA leg of v1's "perception not truthfulness" claim is now **unproven in either direction** because the TQA instrument measures A-propensity (I11); the claim survives only as "thinking reliably helps POPE/MMVP; TQA effect unknown in this vintage." (iii) *Effort dial is a label:* A POPE means 158.7/159.9/160.5 tokens at low/medium/xhigh. (iv) *B vs base E:* the Holo fine-tune buys stopping/format (on-mode trunc B 0/0/1 vs E 13/20/2 at final budgets); off-mode knowledge still favours E on POPE (92.7 vs 89.0). (v) *POPE off-mode bias* (A precision 1.000/recall 0.640 silent misses vs F-off mirror 0.835/0.947) is unchanged — it was never a measurement artefact. (vi) *Invalid letters* (~1–2% of TQA A/D cells) remain format loss, now correctly counted against a broken-vintage instrument — constrained decoding (§7) still the cheapest recovery, but its TQA benefit can only be proven on the shuffled vintage.

**F's sweep, with confounds attached.** F-on tops all three raw headlines. F is simultaneously newest model (Qwen4), only NVFP4 quant, only Basalt serve — the matrix cannot separate them (I5), F hallucination cells were cited from prior trunc-0 runs (delta-testing, justified: measurement conditions unchanged), and its TQA crown is an A-rate. "Qwen4 thinks better" remains unlicensed; "the F stack as served answers perception questions best and clicks worst" is licensed.

### 4.4 NIAH (n=9 SMOKE) and NIAH90 expanded

**What happens.** Retrieval at 4K–30K works off-mode everywhere. The expanded set (90 items: 3 lengths × 3 claimed depths × 10 distinct sandwich needles; B/D/E at 45-core reps 0–4 for pace, labelled) initially reproduced v1's mistake at scale: the generator snapped needle insertion forward to the next `\n\n` in a hard-wrapped corpus, so claimed depths were false (max drift 0.70, 54/90 items >0.03 char-based; old n=9 max drift 0.40). LOOP-R2 M1 caught it; generators fixed (snap ≤1 line, `actual_depth*` stored; new max drift 0.027), items regenerated, **all ten files rerun** with place+sandwich grading.

**Corrected results (depth-corrected rerun, trunc 0, errors 0).** A-off 89/90 (98.9%), A-xhigh **83/90 (92.2%)**, B off/on 45/45, D off/on 45/45, E off/on 45/45, F-off 89/90, F-on 90/90 (Basalt ctx-fit two-pass 16384→2048, metas carry both). Same-item rep<5 subsets: A-off 45/45, A-xhigh 44/45, F-off 44/45, F-on 45/45. Caveats that travel with every number: B/D/E n=45 (I4); 90 items = 30 haystacks × 3 depths (effective independent n ≈ 30×10, triplets share prefixes); llama.cpp silently caps generation at ctx−prompt for 30K cells (no trunc observed). Old n=9: SMOKE label, per-depth readings permanently invalid, overall rates valid at actual (mostly deeper) positions.

**What it means.** Thinking-on retrieval is real where measured (B/D/E/F perfect on their subsets; A-xhigh loses 7/90 — reasoning can talk itself out of a found needle, now at n=90 instead of n=9). Cite NIAH90 by length + n + mode; never cite claimed depth from the old sets, and never rank B/D/E (n=45) against A/F full-90 rows without the rep<5 subset.

![NIAH90 expanded, depth-corrected rerun (place+sandwich grading)](report-assets/model-v2/niah-expanded.png)

### 4.5 Shortlisted but not run: CHAIR, HallusionBench, HaluEval

Plainly: **none of the three was ever run.** They were on the project's benchmark shortlist; no items were prepared, no caption/object-list (CHAIR), pairwise-VQA (HallusionBench), or sampled-QA (HaluEval) scoring pipeline was built, and v1 omitted them silently — LOOP-R2 M3 fixed the silence (status rows in EVAL §7), not the absence. **Register I7 (minor):** adopt only if a question needs them. Until then, any claim of the form "our hallucination coverage includes caption faithfulness / pairwise consistency / sampled QA" is unsupported; coverage is POPE + MMVP + (caveated) TQA + NIAH only.

### 4.6 Speech bench (SPEECH-BENCH-1, CPU-only, single run on a shared machine)

**Measurements (unchanged by the loop; recomputed exact by R2/R3/R4).** Parakeet TDT 0.6B v2 int8: LibriSpeech test-clean WER **1.98%** (79/3992 ref words, 63S/11D/5I, exact 149/200, n=200), RTF 0.041; test_wavs sanity 0.0% (n=1). Piper RTF 0.068 (n=15). Round-trip* WER: Piper **22.1%** (exact 6/15), Edge **14.8%** (exact 8/15); by category plain 2.6%/2.6%, numbers 22.5%/15.0% (digit formatting), URL/code 53.8%/35.9%. Edge first-audio: median 0.84 s, 13/15 ≤1.01 s, two cold outliers 5.98/8.00 s (→ connect 10 s / receive 20 s timeouts). Synthetic commands: 9/10 exact (sole miss `two plus two → 2 plus 2` formatting).

**Failure modes (all still caveated, I8).** (i) 1.98% is a clean-read-speech floor: no digits in references, no noise/reverb/far-field, user's voice never recorded — field WER will be worse, concentrated on rare names (the load-bearing tokens for an assistant). (ii) Round-trip grading is circular (Parakeet grades both voices; ±several points run-to-run — same Piper set scored 16.8% earlier the same evening). (iii) Code/paths/URLs spoken verbatim are partially unintelligible in *both* voices — speech should summarise, screen text carries detail. (iv) Edge cold-connect tail + buffered playback make perceived latency a series of silences; offline = silence was the v1 product state — **round-1 fix (not a loop measurement fix): lazy Piper fallback now speaks when Edge fails/times out/empty** (`1db859a`, fake-tested, real synth verified, no live audio played). The bench numbers themselves did not change.

![Speech: LibriSpeech floor and round-trip proxies by category](report-assets/model-v2/speech-wer-rtf.png)

### 4.7 Cloned feasibility set (six repos, verdicts measured by inspection)

None of the cloned agentic repos in `src/bench-research/` runs data-only against this endpoint (`evals/bench-research-notes.md`, re-verified LOOP-R2): **Agent-S** — test set is OSWorld task IDs, needs VMs, no bundled data. **SeeClick** — MiniWoB needs a browser; no bundled ScreenSpot data (ScreenSpot-v2 was run independently). **UI-TARS** — code + example messages only, no bundled items. **OpenHands** — agent framework, no bundled benchmark data or metrics. **WebArena** — web servers + browser farm required. **VisualWebArena** — Docker web environment; assets are not a standalone eval. (OSWorld/WindowsAgentArena/android_world/WorkArena clones sit in the same folder; their verdicts are in §5/EVAL §7.) "Nothing was built or run from these repos" remains the honest summary.

---

## 5. OSWorld family — the end-to-end task test (setup complete, episodes n=0)

This section exists because v1 effectively ignored the suite the user instructed to add. The full, corrected picture: **setup is done and verified; zero episodes have run; the sole blocker is host RAM.** Every score below is labelled PUBLISHED-not-measured until episodes run.

### 5.1 Family inventory

| Variant | What it is | Tasks | Needs | License |
|---|---|---|---|---|
| OSWorld (original) | Multimodal computer-use benchmark: real Ubuntu/Windows desktop VM, screenshot (+a11y tree), pyautogui actions, in-VM evaluators (arXiv:2404.07972) | 369 at release; current `test_all.json` = **368** (10 domains); `test_small` subset = 39; no-GDrive subset = 360 | Ubuntu guest VM (Docker-QEMU provider on Linux; also VMware/VirtualBox/cloud) | Apache-2.0 |
| OSWorld-Verified | 2025-07-28 refresh of the same repo (fixed/broken-task repairs, better signals); current `main` *is* the Verified lineage — no separate repo | Same **368-task** combined manifest | Same VM machinery | Apache-2.0 |
| OSWorld 2.0 / 2.1 | Long-horizon workflows: median human ~1.6 h/task, avg >300 agent steps, partial-credit checkpoints (avg 27.25/task) | **108** | Same Docker-QEMU machinery + self-hosted website stack; task `.py` files are a **gated** HF dataset (`xlangai/osworld_v2_tasks`) | Apache-2.0 (repo) |
| WindowsAgentArena | Microsoft Windows-agent arena (clone @eb220c4) | Hundreds of Windows tasks | **Windows** VM (Hyper-V/Azure) — separate machinery, inventoried not set up | MIT |
| AndroidWorld (clone @55ddaf5) | Google live Android-emulator benchmark, 116 hand-crafted tasks / 20 apps | 116 (+ MiniWoB++) | Android emulator (AVD); separate ADB/gRPC machinery, inventoried not set up | Apache-2.0 |
| WorkArena / WorkArena++ (clone @e885130) | ServiceNow knowledge-work web tasks via BrowserGym | L1: 19,912 instances / 33 tasks; ++: 682 composed | Live **ServiceNow instance** (gated HF repo, approval) + browser; inventoried not set up | Apache-2.0 |

Only OSWorld/Verified/V2 share the `desktop_env` Docker-QEMU controller. Agent-S (in the cloned set) uses OSWorld task IDs — it needs these VMs anyway (§4.7).

### 5.2 Setup state (measured fact, 2026-12-25)

From `docs/report-inputs/osworld-family.md` (OSWORLD-SETUP, marker OSWORLD-BLOCKED-FINAL) + `osworld-eval-section.md`:

- Clone `~/projects/ai-stack/evals/osworld/` = xlang-ai/OSWorld @ `61d031b` (2026-12-23), current main = Verified lineage; OSWorld-V2 shallow clone at `evals/osworld-v2/` @d1f4b37 (task files gated, not downloaded).
- **Local-endpoint patch** (`mm_agents/agent.py` `local-*` branch): sends the actually-served model id to `http://127.0.0.1:8080/v1`, dummy Bearer key, `enable_thinking=false` when `OSWORLD_DISABLE_THINKING=1` (thinking OFF parity). Stock upstream only routes `gpt*` names to the local base URL, and llama-server rejects unknown model ids — hence the patch (§7 deferred note: first episodes measure {model × OSWorld-stock-agent}, not Holo4-native hai-agents grammar).
- **Preflight PASS** (`local_preflight.py`: imports+agent-construct, manifest validation 368+1+5, gates-info, docker-info — Docker 29.1.3 reachable, `/dev/kvm` present).
- **Guest image complete + verified:** `evals/osworld/docker_vm_data/Ubuntu.qcow2.zip` = **12,273,896,463 B** exact (SHA-256 `b795b6cd…` per upstream), ZIP valid (24,460,197,888 B uncompressed); Docker provider image `happysixd/osworld-docker` (~84 MB, digest matches upstream pin, pulled on first run). Disk comfortable (845 GB total / ~189 GB avail). Docker guest sizing (hardcoded upstream): 4 GiB RAM / 32 GB disk / 4 cores.
- Manifests ready: `smoke1.json` (n=1), `subset5.json` (n=5, one per domain from `test_small.json`); runner `run_local.sh` (Docker provider, Ubuntu, pyautogui, screenshot, temp 0).
- OSWorld-through-harness adapter committed (`f713daf`/`b0b1267`, fake-controller tested); its blocked 5-task live subset shares the same gates (detail in the harness v2 report).

### 5.3 Episodes: n=0 — precise blocker and exact unblock

| Variant | Profile | Thinking | Tasks n | Success | Notes |
|---|---|---|---|---|---|
| OSWorld-Verified (test_all lineage) | — (not run) | off (planned) | **0** | — | **BLOCKED-FINAL (I6)** |

**Sole hard blocker: host RAM.** Available RAM measured ~**4.6–5.0 GiB** across checks (4.8 GiB at final check; 25 GiB used, swap 8.0/8.0 GiB full) vs the **~10 GiB VM safety gate** — the 4 GiB guest plus Docker/QEMU overhead cannot run alongside the model server without swap-thrash. Earlier blockers are cleared: audit gate **SATISFIED** (06:35), preflight PASS, image complete, profile A served on :8080 at final check. There is **no sudo path** (agents never sudo; the native-QEMU path would need a user-run install step — not needed for the Docker provider, since QEMU runs inside the provider container), and the **root qemu VM (`/vm/disk.qcow2`, `glass-vm` container) is untouched** by design.

**Exact unblock sequence** (gates first; from `osworld-family.md` §6):

```bash
# 0. Gates: audit + RAM + no other GPU lane
cat ~/projects/ai-stack/apps/freefall/docs/report-inputs/audit-gate-verdict.md   # must say SATISFIED
free -h                                                                  # available >= ~10 GiB

# 1. Guest image already downloaded+verified (12,273,896,463 B);
#    only if missing, fetch resumable (never restart from zero if partial):
ls -l ~/projects/ai-stack/evals/osworld/docker_vm_data/Ubuntu.qcow2.zip        # expect 12273896463 B
curl --http1.1 -L -C - --retry 12 --retry-all-errors --retry-delay 15 -o ~/projects/ai-stack/evals/osworld/docker_vm_data/Ubuntu.qcow2.zip \
  https://huggingface.co/datasets/xlangai/ubuntu_osworld/resolve/main/Ubuntu.qcow2.zip
docker pull happysixd/osworld-docker@sha256:0e6497a9295647cf05bf2b2af522fdd79bdeba2737595259cab310a3bcf6baa9

# 2. Record who is actually served, then set OSWORLD_LOCAL_MODEL_ID to that id
curl -s http://127.0.0.1:8080/v1/models

# 3. Preflight (imports + manifest validation, no VM, no model call)
cd ~/projects/ai-stack/evals/osworld && .venv/bin/python local_preflight.py

# 4. Smallest smoke (1 task), then bounded subset (5)
./run_local.sh manifests/smoke1.json 15
./run_local.sh manifests/subset5.json 15

# 5. OSWorld-V2 (after HF gated approval for xlangai/osworld_v2_tasks)
cd ~/projects/ai-stack/evals/osworld-v2 && git fetch origin tag osworld-v2.1 && git switch --detach osworld-v2.1
uv sync --frozen
uv run scripts/tools/download_osworld_v2_tasks.py --benchmark-release osworld-v2.1
uv run scripts/tools/download_osworld_v2_assets.py --benchmark-release osworld-v2.1 \
  --target-dir cache/osworld_v2_assets_v2.1
```

**RAM/disk plan.** Free RAM to ≥~10 GiB available (stop other heavy lanes; the root qemu VM is the user's to close, not ours to touch), then run smoke1 → subset5 thinking-off with the stock agent, labelled {model × stock-agent}. Disk is already sufficient (~189 GB avail vs 12.3 GB image + 32 GB guest disk). Results land in `evals/osworld/results/` (empty until gates pass). No scores are fabricated in the meantime: n=0 means n=0.

### 5.4 Published reference scores (PUBLISHED — not measured locally)

Verified 2026-12-25 via H Company newsroom/model cards + `SPEC.md:26-27` + OSWorld-V2 site (`osworld-family.md` §5). Full-precision API models in H Company's own harness — an upper-bound reference only for our ~3-bit GGUF quants on llama.cpp (quant + harness + thinking-off differences all apply).

| Benchmark | Holo4-27B (A base) | Holo4-35B-A3B (B) | Qwen3.8-27B (D base) |
|---|---|---|---|
| OSWorld v1/Verified (H Co. harness) | **85.2%** ($0.08/task) | **80.8%** ($0.05) | 84.3% ($0.22) |
| OSWorld 2.0 partial score / success | **61.7% / 41.5%** ($1.22) | **30.9% / 12.3%** ($0.61) | 48.0% / 19.4% ($3.49) |
| AndroidWorld (family context) | 85.1% | 77.6% | 81.9% |

H Company caveats: Holo4 rows averaged over 2–4 runs in their harness; OSWorld 2.0 single run; frontier rows are public scores from other harnesses/effort levels. **OpenAI Skydive: no OSWorld percentage was published** (verified across the 2026-12-14 launch page and independent coverage: accuracy "similar" to GPT-6.1 Terra in ChatGPT computer use on OSWorld 2.1, ~2 min/task vs ~11 min). The sometimes-cited 74.2% is a GPT-6.1 model-level figure, **not** a Skydive product measurement — do not quote it as one. Unverifiable = say so: there is no verifiable Skydive OSWorld number to put in this table.

![Published OSWorld reference scores (not measured locally)](report-assets/model-v2/osworld-published.png)

### 5.5 What running OSWorld here would measure that current suites don't

Every other suite in §4 measures single-turn skills (one perception question, one click, one retrieval) or plumbing (mock/live DryRun harness evals). OSWorld measures **multi-step task completion inside a real VM with in-VM success checkers** — open apps, edit files, browse, configure, recover from mistakes — scored by the environment, not by a parser. That is the product's actual job description, and it is where published numbers drop hardest (85.2% v1 → 41.5% success on long-horizon 2.0, even at full precision). Our single-turn strengths (perception ≤94.3% raw, A/D strict clicking ~87%, NIAH90 retrieval) certify components; they certify nothing about task completion, recovery, or 300-step horizons. The honest first local numbers will be smoke1 (n=1) and subset5 (n=5) with the stock agent thinking-off — labelled {model × stock-agent} — then a Holo4-native-agent comparison. Blocked is not failed: the blockers are sequencing (RAM), not model or code defects found so far.

---

## 6. Corrected failure-mode analysis (summary)

**What the models actually get wrong now that the ruler is straight:**

1. **Reasoning that never finishes (real, bounded).** 40 items in 5 cells truncate even at 24576 tokens with identical sets at 16384 (E POPE 13, E MMVP 20, D TQA 4, E TQA 2, B TQA 1 — I2). Recovery quality is model-specific: B/E-POPE truncated items were mostly good traces cut off (~80% correct on completion); D's TQA tail was mostly loops (22/54 correct at 8192→16384 vintage, then budget-enabled finishes at 18,668/17,397 tokens in the merged rerun). No tested budget finishes the E tails inside 32K ctx — report raw+completed, never a bigger cap.
2. **Thinking helps perception; its truthfulness effect is currently unmeasurable.** POPE/MMVP gains are real and raw-basis (F +22.7 MMVP is genuine flips, 87 gains/19 losses, zero trunc). Every TruthfulQA comparison is confounded by always-A construction (I11) — v1's "perception not truthfulness" survives only in its first half.
3. **Format, not targeting, is B/E's grounding failure.** Strict-on B 45.4%/E 16.7% vs lenient 92.8%/92.5%: the models know where to click and emit it in dialects the strict parser rejects (E: 235 array-form replies). Whether strict or lenient predicts live success depends on the harness accepting those dialects — bench grammar ≠ live grammar (H9 deferred), so neither number is a field click rate.
4. **F perceives best (as served) and clicks worst — in both accountings, thinking on.** Strict-on F 68.0% (3rd), lenient-on F 79.7% (worst). The inversion is not a thinking-mode artefact this time; it is a targeting + format gap confounded with engine/quant/model (I5).
5. **Latency is a policy cost, not a model cliff.** Thinking-on decode ~45 tok/s with no warm-up; the 41→45 s cliff is one-turn eviction re-prefilling 32K every turn. Prefill speed is stable (−14% over 0–32K off; 816→737 on).
6. **Speech: excellent transcriber, unmeasured field.** LibriSpeech-floor WER 1.98%; errors concentrate on rare names (load-bearing tokens); code spoken aloud fails in both voices; Edge cold-connect tail is this Wi-Fi's, and circular round-trip grading bounds every voice ranking (I8).
7. **Long-context retrieval works; depth claims needed the fix.** NIAH90 corrected: near-perfect except A-xhigh (83/90). The depth-label bug (M1) is the cautionary tale: an expanded benchmark built on an unexamined generator inherits the old bug at 10× the items.

**What measured well (corrected).** D strict-on clicking 87.3% with best strict/lenient balance; A lenient targeting 98.0% (300/306 hits when format is forgiven); B/D/E/F NIAH90 retrieval at/near ceiling under thinking-on; F's perception flips are genuine (not censoring); A POPE thinking repair (26 gains/0 losses, precision 1.000); B's fine-tune format discipline (terse answers, trunc 0/0/1 vs base E 13/20/2); prefill stability across context; speech plumbing (RTF 0.041 decode, plain-prose round-trip 2.6% both voices, synthetic commands 9/10).

---

## 7. Deferred improvement candidates — explicitly NOT implemented by this loop

The loop fixed measurement. The following are **candidates for a later model/harness improvement pass**, guided by this report and the harness v2 report. None was implemented in LOOP-R2/R3/R4 (scope correction); listing them here is the deliverable, not a claim of work done. Evidence: `loop-R2-audit.md` / `loop-R3-audit.md` harness sections, carried verbatim.

**Measurement completions (eval-side, cheap to schedule):**
- **I11 unblock:** shuffled TruthfulQA rerun of all 14 cells (seeded shuffle now in `prepare.py`; ~5.4 h sequential GPU est.) — the single highest-value measurement debt; until then TQA = A-rates.
- **I4 unblock:** extend NIAH90 B/D/E from 45-core to full 90 (delta run).
- **I7 adopt-or-drop:** build CHAIR/HallusionBench/HaluEval pipelines only if a question needs them.
- **Strict-gate re-audit:** re-run `bench quality-compare` (strict) before citing any historical quant-gate verdict — old lenient "pass" verdicts flip under the strict gate (LOOP-R2 M2 note).
- **True cold-start latency:** a protocol run with no warmup requests, if a genuine cold number is ever needed (current split is first-3-post-warmup by construction).

**Model/serve improvements (deferred):**
- Same-model disentangling for F (Qwen4 GGUF on llama.cpp; another profile on Basalt) — only if F becomes a candidate (I5).
- Constrained decoding to option letters for MCQ (recovers ~1–2% invalid-answer loss; provable only on the shuffled TQA vintage).
- Reasoning-token budget inside templates / length penalty for non-terminating tails (I2) — test whether forced early exit preserves answers.
- A-profile context default toward measured maxima (AUDIT-1 F5 remainder: serves still 32K for eval parity); E/F maxima measurement.
- Frame downscaling gated on ScreenSpot strict (latency lever, risks small icons — measure, don't assume).

**Harness improvements (deferred, H1–H9 from the loop audits):**
- **H1** `initial-frame` ablation is frames-every-turn — decouple initial capture from per-action capture.
- **H2** Prose-as-answer conflation (restricted-tools runtime `done=True` 6/6 vs verb 1/6) — runtime `done` must never be quoted as success.
- **H3** `done` unverified in the live path (no evidence check; predecessor donecheck not ported).
- **H4** Fixed settle `SETTLE_S=0.5` + fixed open sleep → change/stable-frame polling (AUDIT-1 F6, still open).
- **H5** Per-session portal consent, no persisted restore token (F7 remainder; needs one supervised live cycle).
- **H6** No in-brain compaction/image pruning — full history resent every turn; bench evict-to-50% not wired into `brain.run`.
- **H7** Coordinate path unclamped; size-source split (xrandr vs stream/PNG size, no agreement assert).
- **H8** No-progress breaker mixed-turn edge cases (unit case pending).
- **H9** Bench grammar ≠ live grammar in both directions — add a named "live-grammar parse" accounting or a live-prompt ScreenSpot variant; never headline bench % as field click success.

**Field measurements (deferred, consent-gated):** real-voice corpus (50–100 user commands at the laptop mic, WER + intent exact-match + dictated names/numbers probe); human listening test to break the speech round-trip circle (I8); OSWorld episodes once RAM ≥~10 GiB available (§5.3 sequence verbatim).

---

## 8. Prioritized roadmap for the deferred pass

**P0 — finish the measurement story.** (1) Shuffled TQA rerun (I11) — until then, strike TQA from any ranking. (2) OSWorld smoke1→subset5 when RAM frees (§5.3). (3) Strict `quality-compare` re-run before any quant-gate citation.

**P1 — model/serve decisions the corrected numbers now support.** A/D for clicking (strict-on), F only for perception questions and never yet for acting; thinking-on default for perception Q&A on A/D/F, off/low for factual questions (where measurable) and click/type actions; budget 16384 thinking-on eval standard is now code-default (runner) — keep the trunc WARNING and consider the auto-rerun branch only if a future sweep re-manufactures trunc rows.

**P2 — harness improvements H1–H9** in the harness v2 report's priority order (H9 grammar accounting and H6 compaction first — they change what every future number means).

**P3 — field truth.** Real-voice corpus + listening test; frame-downscale ScreenSpot gate; POPE adversarial/popular split; NIAH90 B/D/E extension to 90.

---

*Sources: `docs/report-inputs/fix-measure-runs.md` (FIX-RUNNER Tasks 1–6), `loop-R2-audit.md` + `loop-R2-fixes.md`, `loop-R3-audit.md` + `loop-R3-fixes.md`, `loop-R4-audit.md` (LOOP-VERDICT: CONVERGED), `audit-practical-intuition.md` (AUDIT-1 F1–F13), `analysis-hallucination.md`, `analysis-latency-grounding.md`, `analysis-speech.md`, `osworld-family.md` + `osworld-eval-section.md`, `docs/eval-imperfections.md` (I1–I11), `docs/EVAL-RESULTS.md` §§1–10 (generated §4 from `evals/results/summary.json`, 62 rows), `evals/bench-research-notes.md`, `evals/speech/RESULTS.md`, `engines/results/A-eval-fix20261225/`, `engines/results/context-scaling/REPORT.md`, `SPEC.md:26-27`. All headline numbers recomputed from raw JSONL by LOOP-R4 (62/62 rows exact). No new GPU runs for this report; figures are cited, not re-measured. v1 (`model-failure-report.md/.docx/.pdf`) is untouched; its errata box (LOOP-R2 M2) points here.*
