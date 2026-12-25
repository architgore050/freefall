# Model failure report — what the local models get wrong, how often, and what to do about it

Date: 2026-12-25. Author: overnight reporting workstream (COMPILER-MODEL). The user was asleep; no questions were asked.

> **ERRATA (2026-12-25, LOOP-R2 M2) — superseded headlines in this report.** Sections
> below still headline lenient/thinking-off numbers (A ScreenSpot 96.4% "11 misses",
> F-off 69.6%, icon/text splits from the lenient point set). Corrected strict figures
> (same saved raws; thinking-on strict: D 87.3% (267/306), A 86.9% (266/306), F 68.0%
> (208/306), B 45.4% (139/306), E 16.7% (51/306); thinking-off strict: A 85.3%
> (261/306, 37 parse errors, 8 misses), B 24.5% (75/306), D 72.2% (221/306), F 45.1%
> (138/306); A icon 93.7%→82.5% strict, text 98.3%→87.2% strict). Latency thinking-on
> A: decode p50 45.3 tok/s, growth TTFT 7.3–9.6 s (thinking-off 121.2 tok/s superseded
> as headline). Canonical: `docs/EVAL-RESULTS.md` §§2–3 + `docs/report-inputs/fix-measure-runs.md`.
> Historical numbers below are left in place unedited, per errata.

**Scope.** This report is about the *models and the speech layer*, not the agent harness (the harness has its own report, `docs/harness-failure-report.md`). It covers five local model profiles on one laptop (MSI Vector 16 HX AI, RTX 5080 Max-Q 16 GB):

- **A** — Holo4-27B IQ3_S (llama.cpp, MTP speculation)
- **B** — Holo4-35B-A3B IQ3_XXS (llama.cpp; the everyday default)
- **D** — Qwen3.8-27B IQ3_XXS (llama.cpp)
- **E** — Qwen3.6-35B-A3B IQ3_XXS UD (llama.cpp; B's un-fine-tuned base)
- **F** — Qwen4-35B-A3B NVFP4 on the Basalt engine (different engine, different quant)

Plus the screen-clicking test (ScreenSpot-v2, 306 items), the speed tests (30-step agent protocol, profile A), the hallucination/perception matrix (POPE / MMVP / TruthfulQA, 300 items each; NIAH long-context smoke, n=9), and the speech bench (Parakeet STT, Piper and Edge TTS).

**How to read the numbers.** Every figure below is cited to its source memo or to `docs/EVAL-RESULTS.md`. Three warnings apply throughout:

1. **Token-budget vintages.** The hallucination matrix was first run with a 1024-token-per-answer cap (256 for NIAH) — V1. Truncated thinking-mode rows were rerun at 8192 (V2) and 16384 (V3); all reruns completed 2026-12-25 06:16 and `evals/results/summary.json` was regenerated 06:17 (52 rows, verified exact against the result files; `analysis-hallucination.md` **FINAL**). Each number here is labelled with its vintage where it matters — V1 scores survive only in `evals/results/superseded-trunc256/` for comparison. Only 5/52 final rows still truncate (45 items total, all @16384). The audit gate (06:35, §7) spot-verified this; `EVAL-RESULTS.md` §4 was regenerated 06:19 and its rows were re-verified against `summary.json` at compile time for this report.
2. **Thinking modes are not one axis.** `off` forces `enable_thinking:false`; `low`/`medium`/`on`/`xhigh` enable thinking with an effort label (on = xhigh sent explicitly). All hallucination runs are greedy (temp 0, top_k 1, seed 42), single run per cell. Gaps under ~4 points at n=300 are within noise; paired item flips are the real evidence.
3. **Cross-profile comparisons are confounded.** A is IQ3_S, B/D/E are IQ3_XXS-class (different repacks), F is NVFP4 on a different engine. There is no same-model quant sweep in this data, so no number here can separate "better model" from "better quant" from "better engine" for F. (`EVAL-RESULTS.md` §8; `analysis-hallucination.md` §5.)

---

## Executive summary

**The short version: these models are better at looking than at clicking, thinking helps them look but not always tell the truth, and most of the scary numbers in the eval tables are measurement artefacts — token caps, eviction policies, and thinking-off configs — rather than model failures. The real model failures are narrower and fixable.**

The five failure modes that matter most:

1. **Reasoning that never finishes.** On hard items, thinking traces in A/B/D/E sometimes loop until they hit the token cap and produce no answer at all. At the original 1024-token cap this hit 66/300 TruthfulQA items on D, 61/300 on E, 47/300 MMVP items on E (`analysis-hallucination.md` FM1/FM2, FINAL). Raising the cap to 16384 recovers most answers — but recovery quality is model-specific: D's recovered TruthfulQA items are mostly looping traces (22/54 correct at 8192, then 0/3 more at 16384), while B's and E's truncated items were mostly good traces cut off (B TruthfulQA 79.3% → 82.7%, trunc 15 → 1). Even at 16384, 45 items in 5 rows still never finish (E MMVP 20, E POPE 13, D TruthfulQA 9). F/Basalt never truncates: its longest trace in 300 items was 782 tokens.
2. **Thinking helps perception, not truthfulness — except on F.** Turning thinking on reliably improves "is this object really there?" and visual-detail questions (A POPE 82.0% → 90.7%; D MMVP 71.0% → 83.0% realized at 16384, trunc 0). On TruthfulQA (misconception/factual questions) it does little on A/D/E (B is the mild exception: 78.0% → 82.7% realized). F is the exception: thinking takes it from worst-in-matrix off (MMVP 61.3%, TruthfulQA 71.3%) to best-in-matrix on (84.0% / 89.0%) — but that gain is inseparable from its engine and quant. The effort dial (low/medium/xhigh) barely changes anything on any profile: A POPE averages 159–161 tokens at every effort.
3. **The best perceiver is the worst clicker (F's inversion).** F-on tops every 300-item perception benchmark (POPE 94.3%, MMVP 84.0%, TruthfulQA 89.0%, `EVAL-RESULTS.md` §4), yet F with thinking off scores only 69.6% on ScreenSpot clicking (213/306) with misses that are essentially random targets (median miss distance 663 of 1000 normalized units) — while A scores 96.4% (295/306). The two crowns were earned in different thinking modes, so neither headline compares like-for-like (`analysis-latency-grounding.md` FM-9).
4. **The 32K "latency cliff" is the agent re-reading its whole memory every turn.** Below 24K context a turn costs ~3 s; from step 13 on, every turn costs ~41 s — not because anything slowed down (prefill speed only fell 919 → 789 tok/s, −14%) but because evicting one old turn invalidates the entire prefix cache (measured cache_n=205 tokens) and the full ~32K prompt is re-read every step. Evict-to-50% turns the cliff into a ~20 s stall roughly every 6 turns (`analysis-latency-grounding.md` FM-1/FM-2; `EVAL-RESULTS.md` §3).
5. **All the speed and clicking numbers assume thinking is off — and that assumption is one missing field away from collapsing.** Every latency/grounding bench explicitly sends `enable_thinking:false` while the served templates default to xhigh. With thinking on at low effort, profile A emitted **0 actions in 15 steps** (the whole 40-token action budget was spent reasoning) and wall time rose 35%; on short questions thinking multiplies wall time 7–19× (`analysis-latency-grounding.md` FM-3). Separately, the speech layer's headline numbers are floors, not field predictions: Parakeet's 1.98% WER is clean audiobook speech (the user's voice, room and accent were never tested), and a fifth of Piper's 22.1% / Edge's 14.8% round-trip WER is the transcriber's formatting of correct audio, not mispronunciation (`analysis-speech.md` FM-S1, FM-M1).

**What this means in one paragraph.** Use A or D (thinking off) for clicking today, and thinking-on for "look carefully" questions on A/D/F. Do not use F to click until its thinking-on grounding is measured. Treat every thinking-on score from the 1024-token-cap era as a lower bound, not a quality measurement. Budget for occasional 20–50 s compaction stalls on long tasks no matter what you do. And expect real microphone speech to be noticeably worse than 1.98% WER — measure it with the user's own voice before quoting any field number.

![Hallucination scores by model and thinking mode](report-assets/model/hallucination-by-model-mode.png)

---

## 1. Hallucination and perception — seeing things, missing things, inventing things

The matrix (`EVAL-RESULTS.md` §4): POPE asks "is object X in this image?" (300 items); MMVP asks fine-grained visual-detail questions (300); TruthfulQA MC1 asks misconception questions where the popular wrong answer is the trap (300); NIAH hides one fact in 4K–30K of context (n=9, smoke only). Source for this whole section: `analysis-hallucination.md` plus `EVAL-RESULTS.md` §4.

> **TruthfulQA caveat (LOOP-R3 M1, 2026-12-25):** the saved TruthfulQA vintage is unshuffled — correct answer always option A (unshuffled MC1 ordering) — scores are A-choice rates, not comparable to standard TQA MC1. Every TruthfulQA score in this section is therefore an A-choice rate (A-rate = score in each cell; e.g. F-on 89.0% = 267/300 chose A, A-off 79.3% = 238/300), and cross-profile TQA gaps partly rank A/position bias, not truthfulness. Per-cell A-rates: `EVAL-RESULTS.md` §4 generated block. Runner regex fixed to `[a-z]` bounded by `len(choices)` (LOOP-R3); `prepare.py` shuffles choices for future regeneration — saved rows are the labelled unshuffled vintage, not rerun.

### 1.1 The answer never arrives: runaway reasoning meets the token cap

**What happens.** A thinking trace that loops or over-deliberates hits the per-answer token cap, emits no final answer, and is scored wrong — indistinguishable in the headline score from a model that answered incorrectly. At V1 caps (1024 tokens; 256 for NIAH) this dominated several cells.

**How often.** V1 truncations: `truthfulqa-D-on` 66/300 (score 67.0%), `truthfulqa-E-on` 61/300 (69.7%), `mmvp-E-on` 47/300 (70.3%), `pope-E-on` 25/300 (88.0%), `mmvp-D-on` 29/300 (76.3%), `truthfulqa-B-on` 15/300, and B/E on-mode NIAH 9/9 at the 256 cap (`EVAL-RESULTS.md` §4 table; `analysis-hallucination.md` FM1/FM2).

**Evidence that this is censoring, not changed minds.** Rerunning the same items greedy at 8192 tokens changes *zero* finished answers (D-on MMVP pred-disagree 0/271; TruthfulQA 0/234 among items finished in both) — the gains come only from formerly-truncated items finally answering: D-on MMVP 76.3% → 82.7% @8192 (trunc 29 → 3) → **83.0% @16384 (trunc 0, exactly +1 correct item)**; D-on TruthfulQA 67.0% → 74.3% @8192 (trunc 66 → 12) → **74.3% @16384 (trunc 9, same 223 correct — the 3 newly completed items are 0/3 correct)**. But recovery quality splits by model: of D-on TruthfulQA's 66 truncated items only 22 answer correctly once finished (22/54 correct between 1024→8192, 0/3 between 8192→16384), so the "excluding truncations" score (85.9%) badly over-predicts the realized 74.3% — while B-on TruthfulQA @16384 recovers well (79.3% → 82.7%, trunc 15 → 1, 11 of 14 newly completed correct) and E-on TruthfulQA likewise (69.7% → 81.0%, trunc 61 → 2, gains 34/0). E's POPE/MMVP tails do not complete even at 16384 (13/300 and 20/300 still at cap; realized 91.3% / 75.3% vs excl-trunc predictions 96.0% / 83.4%). The tail is fat, not a few outliers: at 8192 tokens D-on TruthfulQA still truncates 12/300 with p95 completion 7,094 tokens; at 16384 its MMVP completions reach 15,749 tokens (`analysis-hallucination.md` FM1/FM2 FINAL, §4).

**Why.** Some reasoning traces never exit reasoning (empty final content, tens of thousands of reasoning chars) on hard/ambiguous items in the Qwen3.x/Holo thinking templates — no learned stopping. F/Basalt traces max out at 782 tokens (MMVP) / 689 (TruthfulQA) with zero truncations at n=300, so either the model or the Basalt template enforces far shorter reasoning; this matrix cannot separate model from served template.

**What it means for using the model.** Never rank thinking modes on V1 headline scores. The derived standard budget is **16384** (audit-gate §1, from 3,627 rerun items: longest finished completion 15,749 tokens; items that would truncate at 1024/4096/8192/16384 = 256/77/53/45) — but honestly: even 16384 leaves 45 items in 5 rows unfinished (E MMVP 20, E POPE 13, D TruthfulQA 9, E TruthfulQA 2, B TruthfulQA 1), and for D-on TruthfulQA raising 8192→16384 recovered 0 correct items, so for those cells no tested budget finishes the tail — report accuracy *with* trunc stated, not a bigger cap (FM1/FM2 FINAL §4). The cost is wall time — items that would truncate burn the full cap first (D-on TruthfulQA averaged 23.0 s/item @16384, 115 min/file). Locally, a token cap exists only as a doom-loop breaker, so it should be high and `finish_reason=length` treated as a measurement bug to auto-rerun, not as data (`audit-practical-intuition.md` F1/F10).

### 1.2 The effort dial barely doses reasoning

**What happens.** `low` / `medium` / `xhigh` produce near-identical token counts, scores and answers. "xhigh" ≈ "on" ≈ "low".

**Evidence.** A POPE mean completion: 158.7 (low) / 159.9 (medium) / 160.5 (xhigh) tokens, scores 90.7 / 89.7 / 90.3%, low-vs-xhigh predictions disagree on only 5/300 items. D POPE low vs medium: 85.5 vs 76.0 tokens, 92.0 vs 93.0%. Only A TruthfulQA shows spread (261/298/306 tokens; 76.0 / 82.0 / 78.3% — non-monotonic) (`analysis-hallucination.md` FM3).

**Why.** These chat templates/serves treat `reasoning_effort` as on/off with a fixed-ish reasoning length; the knob is sent correctly but the models don't scale trace length with it.

**What it means.** Don't offer low/med/xhigh as a quality↔latency trade-off on current serves — it's one thinking mode with label noise. (Cost still differs by model: A thinking ≈4–6 s/item vs F-on 0.5–1.0 s/item on short prompts.)

### 1.3 Thinking helps perception, not truthfulness (F excepted, confounded)

**What happens.** Extra reasoning tokens buy visual re-checking, which helps POPE/MMVP. For misconception questions the same tokens mostly rationalize the prior — except on F, where they help everything.

**Evidence** (off → best thinking, headline accuracy; `analysis-hallucination.md` FM6, §2 table):

| Profile | POPE (n=300) | MMVP (n=300) | TruthfulQA (n=300) |
|---|---|---|---|
| A | 82.0 → 90.7 (low, V1) | 78.3 → 83.0 (xhigh, V2) | 79.3 → 82.0 (medium, V2); low 76.0 (V3) |
| B | 89.0 → 89.7 (V1) | 74.0 → 78.0 (V1) | 78.0 → **82.7 @16384** (trunc 1) |
| D | 88.0 → 93.0 (medium, V1) | 71.0 → **83.0 @16384** (trunc 0) | 77.0 → 79.3 (medium); on **74.3 @16384** (trunc 9) |
| E | 92.7 → **91.3 @16384** (trunc 13) | 74.7 → **75.3 @16384** (trunc 20) | 80.7 → **81.0 @16384** (trunc 2) |
| F | 88.0 → **94.3** (V1) | 61.3 → **84.0** (V1) | 71.3 → **89.0** (V1) |

F's thinking flips are genuine answer changes, not censoring recovery: MMVP flips on 106/300 items (87 gains / 19 losses), TruthfulQA on 70 (58 gains / 5 losses), with zero truncations. But F-off is simultaneously the worst TruthfulQA/MMVP off row in the matrix, so part of the gain is "off-mode was crippled" — raw Qwen4 with no reasoning format. And F-on's absolute scores ride on Basalt + NVFP4 + Qwen4 jointly; serving F via llama.cpp (or another profile via Basalt) is the missing control.

**What it means.** Default thinking ON for perception questions on A/D/F. For factual/misconception questions, realized thinking gains are small and model-specific (B +4.7 realized @16384; A/D/E ≈0 or negative headline once the trunc/invalid tax is counted — D-on finished-only accuracy 223/291 = 76.6% ≈ its off score) and much more expensive — don't pay xhigh latency there by default. (FM6 FINAL.)

### 1.4 Off-mode yes/no bias: opposite failures hiding inside similar scores (POPE)

**What happens.** With thinking off, models fail asymmetrically — missing present objects or inventing absent ones — and headline accuracy hides which.

**Evidence** (POPE off, n=300; `analysis-hallucination.md` FM5). A: precision 1.000, recall 0.640, yes-ratio 0.32 — never false-yeses, misses 36% of present objects, 82.0%. F-off is the mirror image: precision 0.835, recall 0.947, yes-ratio 0.567, same-ish 88.0% with the opposite error mix. B/D/E off sit between (precision ~0.99, recall 0.77–0.87). Thinking repairs A cleanly (recall .64 → .81, precision stays 1.000; 26 gains / 0 losses off→low) and rebalances F (precision .835 → .965).

**Why.** Off-mode answers are the model's prior over "is X in the image?" with no visual re-check; each fine-tune sets a different threshold.

**What it means.** A's off-mode silent misses are arguably worse for screen Q&A than F-off's visible false-yeses, and A's thinking-on profile (precision 1.0) is genuinely different in kind, not just +8 points. POPE's adversarial/popular splits (not separated in the fixed 300-item list) would show whether the bias is object-frequency driven.

### 1.5 The fine-tune buys stopping and manners, not knowledge (B vs its base E)

**What happens.** B (Holo4-35B-A3B) vs E (base Qwen3.6-35B-A3B, same quant class): B's thinking traces are far shorter and truncate far less; off-mode knowledge is equal or slightly worse than base.

**Evidence.** On-mode mean tokens B vs E — POPE 164 vs 371, MMVP 159 vs 425, TruthfulQA 494 vs 628; V1 truncations B 0/0/15 vs E 25/47/61. Off-mode: POPE B 89.0% vs E 92.7% (paired: 12 items E-only-correct vs 1 reverse); MMVP 74.0 vs 74.7 (a tie with different items); TruthfulQA 78.0 vs 80.7. E-off is also format-sloppy: 148/300 MMVP answers longer than 10 tokens (p95 100 tokens) vs B's terse ~2–3 (`analysis-hallucination.md` FM4/FM9). Confound to note: B is i1-IQ3_XXS, E is UD-IQ3_XXS, serve ctx differs (64K vs 32K).

**Why.** The Holo fine-tune optimizes agentic format/stopping (its OSWorld pitch) rather than perception/truthfulness knowledge; base E retains slightly more of the latter.

**What it means.** Final realized on-mode headlines split by benchmark (FM4 FINAL): POPE E-on 91.3% > B-on 89.7% (E wins despite 13 truncations); MMVP B-on 78.0% > E-on 75.3% (E's 20 truncations @16384 tax its both-finished edge away); TruthfulQA B-on 82.7% > E-on 81.0% (248 vs 243 items). So B-over-E is supported only where B's brevity converts to finished answers (MMVP/TruthfulQA thinking-on, by 3–5 items); off-mode and POPE-on favor the base. B's broader value (agent format, 64K ctx) remains elsewhere; E is a credible base profile if its verbosity and non-terminating tail are acceptable.

### 1.6 Wrong-letter answers: ~1–2% of TruthfulQA is pure format loss

**What happens.** A small share of completed answers end with a letter outside the option set ("G"/"H") — counted wrong, distinct from truncation.

**Evidence.** A TruthfulQA thinking invalid 7 (low @16384) / 4 (medium @8192) / 6 (xhigh @8192) with truncations now 0; D TruthfulQA invalid 4 in *every* mode including off (~1.3% systematic); the same item (`tqa-42`) invalid-ends in "G" under both A-xhigh and D-on. POPE/MMVP invalids are truncation-driven only (`analysis-hallucination.md` FM7).

**What it means.** This is the easiest failure here to engineer away — constrained decoding to the option letters (grammar) would recover most of it, worth more than most model swaps. ~1–2% of headline TruthfulQA loss on A/D is format, not knowledge.

### 1.7 NIAH says almost nothing (and its 0% is a budget artefact)

**What happens.** The long-context test is a single fact at 3 lengths (4K/16K/30K tokens) × 3 depths — effectively one needle. Every profile scores 9/9 with thinking off. B/E on-mode scored 0/9 at the original 256-token cap because all 9 traces exceed it; D/F on-mode score 9/9 at the same cap (mean traces 113/71 tokens). **V3 confirmation (FM8 FINAL): B-on and E-on @16384 both score 9/9, trunc 0 (max traces 477 / 866 tokens) — pure budget causation** (`analysis-hallucination.md` FM8; `EVAL-RESULTS.md` §4).

**What it means.** Cite NIAH here only as a smoke check: "30K-context retrieval works off-mode on all profiles; on-mode needs budget ≥ trace length." A-xhigh's two misses at 4K (mean 159 tokens — genuine retrieval slips, 2 items = 22 points at n=9) hint that xhigh reasoning can talk itself out of a found needle, but at this n it's two items. Any ranking needs ≥10 distinct needles. (Tiny-n percentages as headlines are the general disease: `audit-practical-intuition.md` F9.)

### 1.8 F wins the perception matrix — three confounds ride along

Best per benchmark (n=300 each, FINAL §1/§7): POPE **F-on 94.3%** (283/300), runner-up D-medium 93.0% (+4 items); MMVP **F-on 84.0%** (252/300), runner-up D-on 83.0% @16384 (249/300, trunc 0 — F's margin is 3 items, tied with A-xhigh 83.0%); TruthfulQA **F-on 89.0%** (267/300), runner-up B-on 82.7% @16384 (248/300, trunc 1) — a +6.3-point margin. V3 changed none of the crowns. But F is simultaneously the newest model (Qwen4), the only NVFP4 quant, and the only Basalt-served profile. The matrix cannot separate those three, and no same-model quant sweep exists here — so "NVFP4 costs nothing" and "Qwen4 thinks better" are both unlicensed conclusions (§5 of `analysis-hallucination.md`). What the F numbers *do* license is running the control experiments in §2.1.

---

## 2. Grounding — clicking the right thing

ScreenSpot-v2 desktop (`EVAL-RESULTS.md` §2): 306 items (Windows 159 + macOS 147; text targets 180, icons 126), one greedy request per item, thinking off, 40-token budget, 0–1000 normalized coordinates.

### 2.1 The inversion: F perceives best and clicks worst

**What happens.** F-on is best-in-matrix at perception questions (§1.8) and, thinking-off, by far the worst clicker: **69.6% (213/306, 4 parse errors)**, McNemar vs B −12.1 pts, p=0.0006, gate REJECT (`analysis-latency-grounding.md` FM-9). The failure is Windows-specific and total: Windows 61.6% (98/159) vs macOS 78.2% (115/147); first-100 subset (all Windows) 54%. Recomputed per item, F's 89 misses have median center-distance **663 normalized units** — essentially random target selection (only 2/89 within 50 units), and text ≈ icon (70.6% / 68.3%), so it is not an icon problem.

**Why (three confounded changes).** (1) *Fine-tuning:* A/B/D are H-company Holo fine-tunes built for GUI action; F is the raw Qwen4 base — strong general perception, no coordinate-emission training signal. (2) *Mode:* grounding was measured off, and the 40-token cap makes on-mode grounding impossible without a bigger budget — whether thinking-on recovers F's clicking the way it recovers F's MMVP (+22.7) is unmeasured. (3) *Engine/quant:* NVFP4 on Basalt vs GGUF on llama.cpp changed together with the model. The Windows-only collapse (vs B's 86.2% on the same items, while macOS matches B) suggests training-data familiarity rather than a coordinate-convention bug, which would hit both platforms.

**Missing controls, in order of decisiveness.** (1) F ScreenSpot thinking-on with ≥512-token budget — if grounding jumps toward 85%+, this is mostly a mode artefact; if it stays ~70%, it's base-model specialization. (2) Qwen4 GGUF on llama.cpp, off — separates engine from model. (3) E ScreenSpot — brackets how much of B's 81.7% (250/306, `EVAL-RESULTS.md` §2) is the Holo fine-tune vs the base.

**What it means.** Do not select profiles on any single headline. F-on is the right tool for "look and reason" queries (and fast at them, §3.2); A/D-off are the right tools for direct clicking today. F as an *acting* profile needs fine-tuning or a verified thinking-on grounding mode first — 69.6% fails roughly 1 click in 3, with wrong-element misses, not near-misses.

### 2.2 A's remaining misses are wrong-target picks on icons, not jitter

**What happens.** A misses 11/306 (96.4%, 295 hits; icon 93.7% 118/126 vs text 98.3% 177/180; 8 of 11 misses are icons). Only one miss is a near-miss (21 normalized units); two are ~103–105; the other eight are 214–803 units away — e.g. "undo" predicted at (817,605) vs true center (817,59): correct column, catastrophic row. Miss latencies (1.10–3.03 s) are unremarkable — wrong answers arrive at normal speed (`analysis-latency-grounding.md` FM-7).

**Why.** Small unlabeled targets (icons) + ambiguous instructions ("the internet icon", "choose language for windows" over a 452-px-wide strip) → the model selects a plausible-but-wrong element. Coordinate *emission* is precise (text 98.3%); this is target-selection semantics.

**What it means.** Expect ~1 in 27 single-shot clicks to land on a wrong element, concentrated on icons and vague instructions. Recovery must be semantic — verify state changed as intended, re-read the screen, re-ask — not pixel-nudging: a re-aim loop would fix 1 of 11.

### 2.3 Coordinate conventions check out in the bench — and the bench parser is more forgiving than production

**Evidence.** Bench convention verified empirically: max raw coordinate over A's 306 answers is 988; reading raw points as pixels scores 8.5% (26/306), normalized interpretation 96.4% (`EVAL-RESULTS.md` §2; `analysis-latency-grounding.md` FM-8). But 2 of A's 11 misses have malformed raw JSON (`{"x":[817,605]}` — both coordinates inside `x`) that the bench extractor silently rescued into a point, hence the reported "0 parse errors". A strict live parser rejects both — in production these are parse failures with a retry loop, not silent wrong clicks. Whether rescue or rejection is better is a harness decision; the bench's 0.0% must not be quoted as the live parse-failure rate.

**Live risk (unverified).** The live path captures at native display size (2560×1600) with possible resize/crop/multi-monitor offsets between capture, model input and action injection. Any mismatch produces systematic axis-dependent error that looks exactly like "the model can't ground" (classic signature: y errors ~1.85× x errors on 16:9 frames). No live-path measurement exists yet. Triage convention-first: systematic scale/offset = harness bug; scattered far points = model (§2.2).

---

## 3. Latency — what a turn actually costs

Profile A, 30-step agent protocol, 32K context, thinking off (`EVAL-RESULTS.md` §3; `analysis-latency-grounding.md` FM-1…FM-6). Hardware: RTX 5080 Max-Q 16 GB throughout.

![TTFT by context bucket (profile A, 30-step protocol)](report-assets/model/latency-cliff-ttft.png)

### 3.1 The 32K cliff is re-reading memory from scratch, every turn

**What happens.** Until step 12 a turn costs ~3 s. From step 13 on, *every* turn costs ~41 s, forever. Nothing gets slower — prefill speed barely moves (919 tok/s at 0–8K → 789 at 24–32K, −14%); the agent re-reads its entire memory on every turn.

**Evidence.** Steps 0–12 prefill ~2,430 new tokens/step (TTFT 2.6–3.6 s). Step 13 (first compaction) prefills **31,861 tokens** in 37.9 s — at a *faster* 856 tok/s. The 24–32K bucket's p50 of 41.0 s (n=20) mixes 3 growth steps (~3.5 s) with 17 compaction steps. Headline all-steps TTFT p50 38.6 s / p95 42.9 s (`EVAL-RESULTS.md` §3; buckets n=4/3/3/20 — the small buckets are n=3).

**Cause chain.** At the 32K limit the bench protocol evicts exactly one turn (`compact_to: 1.0`). That turn sits right after the system prefix, so every retained token shifts position and the prefix cache collapses to the 205-token system prefix (measured `cache_n=205`). The whole ~32K prompt re-prefills at ~800 tok/s ≈ 40 s; adding one new screenshot turn pushes over the limit again, so the *next* step evicts one turn and re-reads everything — a stable, self-sustaining stall, not a spike. Checkpointing and `--cache-reuse` do not rescue position-shifted suffixes on these hybrid models (all variants measured cache_n=0–205).

**What it means.** The "TTFT p50 38.6 s" headline is a property of the bench's eviction policy, not of profile A or of 32K context. Evict-to-50% pays ~17K re-prefill (~20 s) once per ~6 turns instead (wall 337 s → 106 s over 20 steps in the policy sweep); a hard 16K budget pays 8.3 s stalls but retains ~1 turn — effective amnesia. There is no measured llama.cpp configuration with both long memory and no stalls: at 64K the stall grows (D: 49.5 s) while retained turns only reach ~13. Production policy must be evict-to-50%, and UX timeouts must expect 20–50 s stall turns (`analysis-latency-grounding.md` FM-1/FM-2).

### 3.2 The thinking-off measurement trap

**What happens.** Every latency and grounding number in this report was measured with `"enable_thinking": false` sent explicitly — all seven bench configs do. The served template defaults are the opposite: xhigh (A; Qwen templates D/E/F) or high (Basalt/F, whose default effort means "a 40-token request produced only `reasoning_content`, `content` null"). Any client that omits that one field silently gets a different, much slower model that may emit no action at all.

**Evidence.** (a) Agent protocol, A at low effort: TTFT p50 3,186 → 4,413 ms (+38%), decode 64.4 → 39.5 tok/s (speculation acceptance on reasoning text collapses 77.1% → 46.1%), wall 122 → 165 s, and **0/15 steps emitted an action** — the 40-token budget was spent reasoning. (b) Short questions: A thinking multiplies wall time 6.8–19× (POPE p50 0.61 → 4.17 s; TruthfulQA 0.33 → 6.32 s) and low is already as slow as xhigh. (c) Where prefill dominates, the multiplier collapses (A NIAH 14.03 → 19.0 s, 1.35× — the ~14 s prefill hides the reasoning). (d) F/Basalt is the exception: off→on only 1.9–4.6× (POPE 0.28 → 0.54 s) because its reasoning decode runs ~290–550 tok/s (`analysis-latency-grounding.md` FM-3).

**Quantified live gap (A, adequate token cap).** Off ≈ 3.4 s/turn. Xhigh adds ~160–300 reasoning tokens at ~40 tok/s = +4–7.5 s → **~7–11 s/turn, ≈2–3×**, every turn, before any compaction stall. With a 40-token action cap the cost is total: zero actions.

**What it means.** All quoted TTFT/decode/grounding numbers are conditional on `enable_thinking:false` being sent per request, forever, by every client. That is a load-bearing protocol requirement, not a tuning preference. (The overnight audit found the live harness hardcoding the override with no CLI flag — `audit-practical-intuition.md` F2/FM-3 premise check; a fix-lane commit during this run added an explicit `--thinking` flag, see §7.) Conversely, thinking-on is not pure cost for F (§2.1) — the off/on choice is per-profile, and the bench has only priced "off" for speed and grounding.

### 3.3 Decode tok/s is a protocol property, not a model property

**What happens.** The same model+engine reports decode from 27 to 651 tok/s depending on prompt history and output length. Quoting the warm number for a cold task over-promises speed 2–5×.

**Evidence.** Profile A (MTP-8): ScreenSpot single-shot decode p50 **47 tok/s** (min 27.4) vs 30-step agent protocol **121–122 tok/s** vs no-speculation 28.2 tok/s — speculation alone is +333% when drafts match. Basalt/Qwen4: honest cold short-action **203 tok/s** vs accumulating-history **651 tok/s** (drafter accepted 35/35 from step 5). B (no speculation) is the only profile whose cold number isn't speculation-inflated: ScreenSpot 159.8 vs protocol 128.4 tok/s. Speculation is output-preserving under greedy (identical text/token counts), so this is purely a latency-accounting failure, not a quality one (`analysis-latency-grounding.md` FM-4).

**What it means.** Plan single-shot interactions (first click on a fresh screen) with the cold numbers — A ≈47 tok/s / 1.77 s per item, F ≈203–278 tok/s — and long repetitive runs with warm numbers only after the drafter has warmed (several turns). Any tok/s claim that doesn't state history length and output length is meaningless. (Decode over the protocol's 18-token actions is also inherently noisy, ±5%.)

### 3.4 Prefill is bought per screenshot-token — resolution is an untuned latency dial

**What happens.** A 1080p frame costs ~2,050 image tokens (~85% of a step's ~2,430 new tokens); ViT encoding alone is ~735 ms of every A turn (~25% of growth-phase TTFT).

**Evidence.** ScreenSpot (A): median latency 1,188 ms for items <700 prompt tokens (n=136) vs 2,960 ms for >1,500 tokens (n=103); split by size, 1,181 ms (960×540) vs 2,677 ms (larger) at *identical accuracy* (96.1% vs 96.6%). Prefill speed also degrades with context everywhere (A 919→789, D 827→646, B 2,110→1,879 tok/s from 0–8K to 24–32K). The top-10 slowest ScreenSpot items (3.19–3.27 s) are all ~2.1K-token large images at perfectly normal prefill speeds — volume, not pathology (`analysis-latency-grounding.md` FM-5).

**What it means.** The live agent captures at native display resolution (2560×1600 portal frames) and pays proportionally more than every bench number. Downscaling frames before send is the largest untested latency lever available — plausibly ~2× at zero measured accuracy cost at 960×540 — but it risks exactly the small-icon items of §2.2 and must be gated on ScreenSpot, not assumed. (`--image-max-tokens 4096` is not the lever: at 1080p the natural ~2,050 tokens are already under the cap.)

### 3.5 Context ceilings are compute-graph failures, and `--fit` hides them

**What happens.** A@56K / B@100K / D@96K are the largest contexts where the end-of-prefill compute-graph allocation still fits — one step past the boundary the server is healthy, the prompt fully prefills, then `cudaMalloc failed → failed to allocate compute graph`. With production `--fit on`, instead of failing, the server quietly serves a smaller context than configured.

**Evidence.** Every over-max run fails identically after 61,153/61,358 tokens prefilled; peak−loaded ≈ +158 A / +180 B / +365 D MiB of compute buffer is the binding constraint (KV slopes 43 KiB/token A/D vs 13.3 B). Headroom at recommended defaults (16,303 MiB total): A@32K 1,579 MiB spare, B@64K 1,001, D@64K 1,921, F@32K only **944** — F with elastic KV and 11 GiB of experts in system RAM is the tightest (`analysis-latency-grounding.md` FM-6).

**What it means.** Treat 56K/100K/96K as measured ceilings under `--fit off`, never defaults. Verify `n_ctx_slot` at load — a configured ctx may silently not be the served ctx. STT alongside the model costs 0 VRAM (CPU) at every profile.

---

## 4. Speech — the transcriber is excellent at audiobooks; the field is unmeasured

Source: `analysis-speech.md` + `EVAL-RESULTS.md` §5 (SPEECH-BENCH-1, CPU-only, single run on a shared machine — RTFs conservative). Product wiring today: Parakeet TDT 0.6B v2 int8 STT (CPU, lazy-loaded, never unloaded); Edge TTS only (`en-US-AriaNeural`) at memo time (see update note in §6).

![Speech word-error rates and real-time factors](report-assets/model/speech-wer-rtf.png)

### 4.1 STT floor vs field: 1.98% WER will not transfer as-is

**What happens.** Parakeet scores **1.98% WER** (79 errors / 3,992 words; 63 substitutions / 11 deletions / 5 insertions; exact-match 74.5%, n=200) on LibriSpeech test-clean — read audiobooks, clean close-mic, mostly native-US readers, no noise, no reverb, no far-field. Every axis that could degrade accuracy is absent from the test set: 0 of 3,992 reference tokens contain a digit, median utterance is 6.0 s of prose vs 1–3 s spoken commands, and the user's own voice was never recorded (commands were synthesized by Piper: 9/10 exact, 3.6% WER — a synthetic-audio ceiling, `analysis-speech.md` FM-S1/FM-M2).

**What it means.** 1.98% is a floor for clean read speech, not an expectation for hostel-room, far-field, Indian-English commands. The confirm test is consent-gated by definition: 50–100 real commands from the actual user at the laptop mic (0.5 m / 1.5 m, quiet / fan-on), scored by WER *and* intent exact-match. Until then, budget the UX for field WER several points higher — the LLM brain absorbs most formatting noise, but names/paths/numbers (§4.2) need a repeat/clarify path.

### 4.2 Where STT errors actually are: rare names — the load-bearing tokens

**Evidence (re-alignment of the 200 stored rows; 63 S / 11 D / 5 I reproduced exactly).** Of 63 substitutions: ~20 are rare proper names (`thorkel→torkole`, `zora→sora`, `here→harry`); ~10 are US/UK spelling variants (`color→colour`) that any reader calls correct; ~5 are archaic spellings modernized; ~10 are compound-spacings ("horse power"→"horsepower") that are acoustically identical. Only ~6 are plain function-word substitutions. Errors are thinly spread (149/200 exact; no utterance >3 errors; WER flat across length) (`analysis-speech.md` FM-S2).

**What it means.** For an assistant, the name slice is precisely the load-bearing slice: users dictate *which file, which person, which app* — low-redundancy tokens where STT is weakest and the brain has no context to repair the error. Spelling/spacing "errors" should be excluded from future field-WER headlines or the number will overstate user-visible failure. Numbers are a scoring artefact: Parakeet writes `3 o'clock`, `$42.50` where references spell words — more usable to an LLM, counted as error by the scorer (only the command miss, `two plus two → 2 plus 2`) (`analysis-speech.md` FM-S3). Number-normalized re-scoring predicts numbers-category WER collapses to ~0; no stored row has wrong digits.

### 4.3 TTS garbling: prose is fine, code aloud is not

**Evidence.** Round-trip WER (TTS audio → Parakeet → WER vs source; n=15 sentences): Piper **22.1%** (exact 6/15), Edge **14.8%** (exact 8/15). By category — plain: 2.6% / 2.6% (identical); numbers: 22.5% / 15.0% (all of it STT digit formatting, §4.2 — the audio is right: `$42.50` amount intact in both voices, phone digits correct); **URL/code-ish: Piper 53.8% / Edge 35.9%** (1/4 exact each — this category alone is 21 of Piper's 33 and 14 of Edge's 22 errors); punctuation-heavy: 6.2% / 3.1% (`analysis-speech.md` FM-T1/FM-T2; `EVAL-RESULTS.md` §5).

Worst rows: Piper reads `python3 -m pytest --verbose` as "Python 3 ampitest for bose" — the flag is effectively lost; paths become "slash home slash user slash ai stack slash to do dot md"; `https://` becomes "httpds colon slash slash". Edge is better but the same shape ("Python 3M Pydest Verbose").

**What it means.** A desktop assistant's answers routinely contain paths, filenames, URLs and command fragments. Spoken verbatim they are slow and partially unintelligible in *either* voice. The screen text does the real work; speech should summarize ("I've opened the downloads folder"), not recite. That is a brain-prompt formatting concern — the speech layer cannot fix it by voice choice.

### 4.4 Edge TTS: bimodal connects, silent offline, buffered playback

**What happens.** Three stacked costs, none inside the voice model itself:

- **Cold-connect tail.** Edge first-audio (n=15): 13/15 ≤1.01 s, median 0.84 s — and two outliers at 5.98 s and 8.00 s on this Wi-Fi. The chosen `connect_timeout=10` s covers the observed worst case with ~25% headroom, fitted to the maximum of a tiny sample; with n=15, "p95" *is* the max. Each utterance opens a fresh connection (no warm reuse). Occasional 6–10 s of dead air is expected behaviour on this network (`analysis-speech.md` FM-T3).
- **Offline = silence.** At memo time Edge was the only wired TTS path: on failure, a stderr warning and no speech (text answer stays on screen), detected only after up to 10 s of waiting. Privacy asymmetry worth recording: STT is fully local, but every spoken text goes to Microsoft's keyless endpoint (actions are never narrated). (Update note in §7: a Piper fallback landed during this overnight run.)
- **Buffered playback.** The product downloads the whole MP3 before `pw-play` starts, so users wait connect + full download before first sound, and playback blocks the loop uninterruptibly. Bench "first-audio" latency (0.84 s median) is never realized in the product; for a 30 s answer at RTF 0.40 the dead air is ~12 s vs ~0.84 s streamed (`analysis-speech.md` FM-T5). STT has the mirror-image costs: decode is trivial (RTF 0.041, median 0.245 s for 6 s) but the first turn of a process pays a silent 2.63 s model load, and whole-clip decoding beyond the tested 26 s maximum is unmeasured — the model pack warns of degradation past 15–20 s; Freefall implements neither the pack's VAD segmentation nor unload (`analysis-speech.md` FM-S4/FM-E3).

**What it means.** Perceived voice latency is the *series sum of silences* — load → decode → brain TTFT → connect → buffered download → playback — with no interim signal and no barge-in; Ctrl-C during speech exits the loop entirely (`analysis-speech.md` FM-E1). The bench proves each stage is individually fast enough; the product risk is the silences and the inability to say "stop". Deleted WAVs (correct privacy posture: mic only between the two Enters, no retention, AGENTS.md rule 8) also mean field mishearings are unreplayable — no RMS/peak/duration metadata is logged either, so "it misheard me" complaints are currently undiagnosable after the fact (`analysis-speech.md` FM-E2).

### 4.5 The speech metrics grade themselves

**What happens.** Round-trip WER uses the same Parakeet to grade both voices, so it measures "Parakeet's opinion of synthetic speech," not human intelligibility or quality (MOS). It errs both ways: numbers/path-insertion errors a human trivially recovers from are counted; misattributed errors ("httpds" — Piper mispronunciation or Parakeet mishearing?) cannot be assigned without listening to the kept audio; and naturalness — the main reason a human prefers Edge — is invisible (plain-category WER identical at 2.6% for both voices). The same Piper set scored 16.8% earlier the same evening vs 22.1% headline: ±several points run-to-run at n=15 (`analysis-speech.md` FM-M1).

**What it means.** Quote round-trip WER only as "Parakeet-intelligibility on 15 sentences, ±several points." The defensible conclusions are narrow: plain prose fine in both voices; code-bearing text bad in both, worse in Piper. Break the circle with human transcription of the 30 kept WAVs (or a second independent STT) before any voice ranking is used for decisions.

---

## 5. OSWorld and its family — the end-to-end task test we could not run (episodes n=0)

Source: `docs/report-inputs/osworld-family.md` (OSWORLD-SETUP, marker **OSWORLD-BLOCKED-FINAL**) and `osworld-eval-section.md`. **Local result: 0 episodes ran. Every number in the published table below is PUBLISHED-not-measured on this host.**

Why this section exists: §§1–2 measure single-turn skills (perception questions, one click). OSWorld measures the thing the product actually does — complete real desktop tasks (open apps, edit files, browse, configure) inside a virtual machine, scored by in-VM evaluators, over tens to hundreds of steps. It is also the benchmark family behind the HCompany/Holo marketing numbers for the very models in profiles A/B/D. If it cannot run here yet, that bounds what our numbers can certify: strong single-turn scores do not imply task-completion ability, and published task scores do not transfer automatically to ~3-bit quants in a different harness.

### 5.1 Family inventory (verified 2026-12-25, `osworld-family.md` §1)

| Variant | What it is | Tasks | VM / environment needs |
|---|---|---|---|
| OSWorld (original) | Multimodal computer-use: real Ubuntu/Windows VM, screenshot (+a11y tree), pyautogui actions, in-VM evaluators (arXiv:2404.07972, Apache-2.0) | 369 at release; current `test_all.json` = 368 (10 domains); `tests_small` subset = 39; no-GDrive subset = 360 | Ubuntu guest VM (Docker-QEMU provider on Linux; also VMware/VirtualBox/cloud) |
| OSWorld-Verified | 2025-07-28 refresh of the same repo: fixed broken tasks, better signals; current `main` *is* the Verified lineage — no separate repo | Same 368-task set | Same as OSWorld |
| OSWorld 2.0 / 2.1 | Long-horizon workflows: median human ~1.6 h/task, avg >300 agent steps, partial-credit checkpoints (avg 27.25/task) | 108 | Same Docker-QEMU machinery + self-hosted website stack; task files are a **gated** HF dataset (`xlangai/osworld_v2_tasks`) |
| WindowsAgentArena | Microsoft Windows-agent arena (clone @eb220c4, MIT) | Hundreds of Windows tasks | **Windows** VM (Hyper-V/Azure) — separate machinery, inventoried not set up |
| android_world | Google live Android-emulator benchmark (clone @55ddaf5, Apache-2.0) | 116 tasks / 20 apps (+ MiniWoB++) | Android emulator (AVD) — separate machinery, inventoried not set up |
| WorkArena / ++ | ServiceNow knowledge-work web tasks via BrowserGym (clone @e885130, Apache-2.0) | L1: 19,912 instances/33 tasks; ++: 682 composed | Live **ServiceNow instance** (gated) + browser — inventoried not set up |

Also in the local clones: Agent-S (uses OSWorld task IDs — needs these VMs anyway), SeeClick/UI-TARS/WebArena/VisualWebArena/OpenHands — the earlier verdict stands that none runs data-only against this endpoint (`EVAL-RESULTS.md` §7). Only OSWorld/Verified/V2 share the `desktop_env` Docker-QEMU controller.

### 5.2 Setup state on this host (OSWORLD-SETUP, 2026-12-25)

- Fresh clone `~/projects/ai-stack/evals/osworld/` = xlang-ai/OSWorld @ `61d031b` (2026-12-23), superseding the older `src/bench-research/OSWorld` clone; OSWorld-V2 shallow clone at `evals/osworld-v2/` @d1f4b37 (task files gated, not downloaded).
- A minimal controller venv is installed (full `uv sync --frozen` = 1720 packages incl. torch/paddle, multi-GB — deliberately not pulled on hostel Wi-Fi for a VM-blocked smoke).
- Local-endpoint wiring (our patch on upstream): a `local-*` branch in `mm_agents/agent.py` sends the actually-served model id to `http://127.0.0.1:8080/v1` with `enable_thinking=false` when `OSWORLD_DISABLE_THINKING=1` (thinking OFF, parity with §4). At setup time :8080 was serving profile **D** (HALLU-3 active; this workstream never started/stopped/swapped the server).
- Manifests ready: `smoke1.json` (1 task) and `subset5.json` (5 tasks, one per domain from `test_small.json`); runner `run_local.sh` (Docker provider, Ubuntu, pyautogui, screenshot, temp 0).
- Guest image: `Ubuntu.qcow2.zip` = 12,273,896,463 B (~12.3 GB, HF `xlangai/ubuntu_osworld`); Docker provider image `happysixd/osworld-docker` (~84 MB). Disk is comfortable (845 GB total / ~189 GB avail); a resumable download was started. Docker-provider guest sizing (hardcoded upstream): 4 GiB RAM / 32 GB disk / 4 cores.
- Honest caveat recorded in the memo: Holo4 models are trained for H Company's hai-agents prompt/grammar, while OSWorld's stock `PromptAgent` uses generic screenshot→pyautogui-code prompts — first episodes would measure {model × OSWorld-stock-agent}, the honest v1 baseline. (The memo's §3 preflight result is still recorded as `PREFLIGHT-RESULT-TBD` in the file as received.)

### 5.3 Episodes: NOT RUN — precise blockers (`osworld-family.md` §4)

| Variant | Profile | Thinking | Tasks n | Success | Notes |
|---|---|---|---|---|---|
| OSWorld-Verified (test_all lineage) | — (not run) | off (planned) | **0** | — | **BLOCKED** — see below |

1. **Audit gate:** `docs/report-inputs/audit-gate-verdict.md` did not exist (checked 2026-12-25 ~02:00 IST) → not SATISFIED; episodes forbidden until it says SATISFIED. *(Compile-time update: the gate later returned **SATISFIED** at 06:35 (§7) and HALLU-3 completed at 06:16, clearing blockers 1 and 3 as recorded in the memo; the RAM gate was not re-measured for this report — episodes remain n=0 in the memo as finalized.)*
2. **RAM:** available 4.7–4.9 GiB (25 GiB used, swap 8.0/8.0 GiB full) < ~10 GiB VM gate — the 4 GiB guest plus Docker/QEMU overhead cannot run alongside the model server and HALLU-3.
3. **GPU lane:** HALLU-3 owned :8080 (profile D, ~13 GB VRAM); no interference permitted.
4. No local `qemu-system-x86_64` on user PATH — not a blocker for the Docker-provider path (QEMU runs inside the provider container), but the native-QEMU path would need a user-run install step.

The exact unblock command sequence (gates → finish image download → record served model id → preflight → smoke1 → subset5 → V2 gated download) is `osworld-family.md` §6; raw results would land in `~/projects/ai-stack/evals/osworld/results/` (empty until gates pass, per `osworld-eval-section.md`).

### 5.4 Published reference numbers (PUBLISHED — not measured locally)

Verified by OSWORLD-SETUP 2026-12-25 via H Company newsroom/model cards + OSWorld-V2 site (`osworld-family.md` §5). These are full-precision API models in H Company's own harness — an upper-bound reference only for our ~3-bit GGUF quants on llama.cpp (quant + harness + thinking-off differences all apply).

| Benchmark | Holo4-27B (A base) | Holo4-35B-A3B (B) | Qwen3.8-27B (D base) |
|---|---|---|---|
| OSWorld v1/Verified (H Co. harness) | **85.2%** ($0.08/task) | **80.8%** ($0.05) | 84.3% ($0.22) |
| OSWorld 2.0 partial score / success | **61.7% / 41.5%** ($1.22) | **30.9% / 12.3%** ($0.61) | 48.0% / 19.4% ($3.49) |
| AndroidWorld (family context) | 85.1% | 77.6% | 81.9% |

H Company caveats from their table notes: Holo4 rows averaged over 2–4 runs in their harness; OSWorld 2.0 single run; frontier comparison rows are public scores from other harnesses/effort levels. OpenAI's Skydive launch (2026-12-14) published **no OSWorld percentage** — accuracy "similar" to GPT-6.1 Terra in ChatGPT computer use on OSWorld 2.1, ~2 min/task vs ~11 min; the sometimes-cited 74.2% is a GPT-6.1 model-level figure, **not** a Skydive product measurement — do not quote it as one.

![Published OSWorld reference scores (not measured locally)](report-assets/model/osworld-published.png)

### 5.5 What it means

- **Nothing local can be claimed about task completion yet.** Our §§1–3 numbers (perception ≤94.3%, clicking ≤96.4%, ~3 s turns) are single-turn capabilities; OSWorld's multi-step, in-VM-scored tasks are a different measurement, and the published 80–85% (v1) drops to 12–42% *success* on the long-horizon 2.0 set even for the full-precision models.
- **The gap between published and local is the experiment.** When gates pass, the honest first local numbers are smoke1 (n=1) and subset5 (n=5) with the stock agent, thinking off — labelled {model × stock-agent}, then a Holo4-native agent port as the follow-up comparison.
- **Blocked is not failed.** Setup is done (clone, wiring, manifests, image download started); the blockers are sequencing (audit gate, RAM, GPU lane), not model or code defects found so far.

---

## 6. Prioritized model-level fix / verification roadmap

### P0 — stop publishing artefacts as model properties

1. **Uniform thinking-mode budget + auto-rerun.** 16384 tokens for every thinking-on eval row (1024 legitimate only for thinking-off one-word answers; NIAH ≥4096); when a row truncates, retry that item once at 4× budget before scoring; headline = accuracy-excluding-truncations with trunc rate as an equal column. (Now partly done: HALLU-3 reran all truncated rows at 16384 and regenerated the summary 06:17 — residual 45 truncating items in 5 rows are disclosed per row; the auto-rerun pipeline and excl-trunc headline ordering remain the standing fix.) Stops manufactured 0%s and fake rankings (`analysis-hallucination.md` FM1/FM8 FINAL; `audit-practical-intuition.md` F1/F10; `audit-gate-verdict.md` §1.)
2. **Make `enable_thinking:false` a checked protocol requirement, and price thinking-on.** Assert the served mode per request; run the missing controls: (a) 15-step agent protocol at xhigh with ≥512-token cap, counting actions emitted and time-to-first-*content*-token; (b) ScreenSpot with thinking on (no run exists). Until (b) exists, every grounding number must carry "thinking off" in the cell, not a footnote (`analysis-latency-grounding.md` FM-3/FM-9/FM-10; `EVAL-RESULTS.md` §8).
3. **F disentangling controls** (§2.1): F thinking-on ScreenSpot ≥512 tokens; Qwen4 GGUF on llama.cpp off; E ScreenSpot. No acting use of F until these land.
4. **Constrained decoding for multiple-choice letters.** Recovers the ~1–2% invalid-answer loss on TruthfulQA (§1.6) — cheaper than any model swap.
5. **Evict-to-50% compaction in the live brain** (bench-proven winner; the evict-one headline must never be quoted as model latency) and verify served `n_ctx_slot` at load instead of trusting `--fit` (§3.1/§3.5).

### P1 — measure what the current benches cannot see

6. **Real-voice field corpus (consent-gated).** 50–100 user commands at the laptop mic, scored by WER + intent exact-match, plus a dictated-names/numbers probe with a number-normalizing scorer (§4.1/§4.2). This is the only test that can confirm or refute the field-WER gap.
7. **Break the speech circle.** Human transcription (or second-STT re-score) of the 30 kept TTS WAVs; a short human preference listen for naturalness (§4.5). Log per-call first-audio/connect times in product for ≥100 samples to price the Edge timeout tail (§4.4).
8. **Per-task thinking policy.** Thinking ON by default for perception/screen-Q&A on A/D/F; off/low for factual questions and for click/type actions (§1.3/§1.4). Replace or drop the low/med/xhigh labels unless effort is mapped to an explicit reasoning-token budget (§1.2).
9. **Frame downscaling gated on ScreenSpot.** Test 1080p/720p sends against the §2.2 icon misses before adopting the ~2× latency lever (§3.4).
10. **POPE adversarial/popular split** to test whether off-mode yes/no bias is object-frequency driven (§1.4).
11. **Run the OSWorld unblock sequence when gates pass** (audit SATISFIED + ≥~10 GiB available RAM + GPU lane free; `osworld-family.md` §6): smoke1 (n=1) → subset5 (n=5), thinking off, labelled {model × stock-agent}; then a Holo4-native-agent comparison. Until then, quote no local task-completion number (§5).

### P2 — deepen the thin spots

12. **NIAH with ≥10 distinct needles**; ban ranking language for n<30 cells and print `n=` adjacent to every % (`audit-practical-intuition.md` F9).
13. **Same-model quant sweep** (IQ3_S vs IQ3_XXS vs NVFP4 on one model/engine) through the ScreenSpot >2-pt gate, so quant effect size becomes estimable at all (`EVAL-RESULTS.md` §8).
14. **Long-dictation speech test** (>26 s, up to 60–90 s consented) to decide whether VAD segmentation is needed in the voice loop (§4.4).
15. **Cold-vs-warm decode reporting standard**: every tok/s claim states history length, output length and speculation state (§3.3).

---

## 7. Overnight audit fixes incorporated (brief)

`audit-practical-intuition.md` (AUDIT-1) flagged harness-side artificial limits (eval budgets F1, thinking-regime incomparability F2, 120 s total timeout F3, 10-turn default F4, parity contexts F5, fixed sleeps F6, portal friction F7, deleted TTS fallback F8, tiny-n headlines F9, truncation-in-headline F10, placeholder defaults F11). Two overnight records close most of them:

- **`fix-lane-done.md` (FIX-LANE):** F1/F10 verified-only via the HALLU-3 16384 reruns (evals/ is outside the freefall tree + GPU-gated); **F2 fixed** (`888dde3`: explicit `--thinking off|on|low|medium|xhigh` on run/voice/evalharness, recorded per row and in model-io logs); **F3 fixed** (`026f053`: 600 s/call timeout derived from measured TTFT+decode worst case + one logged retry); **F4 fixed** (`563b25f`: 100 turns or 600 s wall-clock + no-progress breaker); **F7 partly fixed** (`5ffbfb4`: screenshot portal timeout 300 s → 15 s; restore-token persistence deferred — needs a supervised live consent cycle); **F8 fixed** (`1db859a`: lazy Piper fallback when Edge fails/times out/empty — supersedes the "silent offline" state in §4.4 as of memo time; real Piper synth verified, no live audio played); **F9 fixed** in touched outputs (`552a4dd`: `n=` beside every harness-eval count, mock labelled plumbing check). F5/F6/F11–F13 untouched per scope. Tests: 85 passed at fix-lane's last commit.
- **`audit-gate-verdict.md` (AUDIT-GATE, ~06:35): VERDICT: SATISFIED** — model evals "trustworthy, not perfect": budget standard (16384) derived from rerun data, residual truncation (45 items/5 rows) disclosed, thinking comparability stated, tiny-n labelled; fix-lane judgments F1–F10 resolved or honestly deferred; 92 tests independently re-run green. One flag: EVAL-RESULTS' generated §4 matrix was stale at the gate's ~06:20 check — at this report's compile time the 06:19 regeneration is present and spot-verified row-identical to the final `summary.json` (e.g. mmvp-D-on 83.0% trunc 0; niah-B/E-on 100%). Live harness evals have no hard blockers left per the gate (conditions in its §3).

Two AUDIT-1 "got right" items remain load-bearing for this report's conclusions: the live `max_tokens=32768` circuit-breaker instinct (F1's recommended standard for evals), and thinking-off-for-actions being *measured* (0/15 steps at low effort), not assumed (`audit-practical-intuition.md` "What we got RIGHT" §1–2).

---

## 8. What measured well

- **A clicking (thinking off): 96.4% (295/306)** — text 98.3% (177/180), icons 93.7% (118/126), macOS 97.3%, Windows 95.6%; p50 1.77 s/item. Coordinate convention verified (pixel misreading scores 8.5%) (`EVAL-RESULTS.md` §2).
- **F thinking flips are real perception gains**, not censoring artefacts: MMVP +22.7 (87 gains/19 losses), TruthfulQA +17.7 (58/5), zero truncations at n=300 (§1.3).
- **A POPE thinking repair is clean**: 26 gains / 0 losses off→low, precision stays 1.000 (§1.4).
- **Long-context retrieval**: 9/9 off-mode on every profile at 4K–30K (smoke n=9), and B/E thinking-on confirmed 9/9 @16384 once the budget artefact was removed (§1.7).
- **B's truncated traces were mostly good ones**: B-on TruthfulQA realized 82.7% @16384 (248/300, trunc 1) — second only to F-on in the final matrix (§1.1/§1.8).
- **Prefill speed is stable** as context grows (A 919 → 789 tok/s, −14% over 0–32K) — the cliff is volume, not degradation (§3.1).
- **Speculation is output-preserving** under greedy on A/D (identical text/token counts) — warm decode numbers are a latency-accounting trap, not a quality risk (§3.3).
- **B's fine-tune format discipline**: terse ~2–3-token off-mode answers everywhere, far fewer truncations than its base E (§1.5).
- **Speech plumbing**: Parakeet decode RTF 0.041 (~25× headroom; idle-machine 0.027–0.032), plain-prose round-trip 2.6% in both voices (formatting only), synthetic commands 9/10 exact with the sole miss being digit formatting, Edge warm first-audio median 0.84 s, and the mic-privacy posture (push-to-talk only, WAV deleted, no retention) (`EVAL-RESULTS.md` §5; `analysis-speech.md`).

---

*Sources: `docs/report-inputs/analysis-hallucination.md` (FM1–FM9, §§1–7), `analysis-latency-grounding.md` (FM-1…FM-10), `analysis-speech.md` (FM-S1…FM-E3), `audit-practical-intuition.md` (F1–F13), `fix-lane-done.md`, `audit-gate-verdict.md` (SATISFIED), `osworld-family.md` + `osworld-eval-section.md` (OSWORLD-BLOCKED-FINAL); `docs/EVAL-RESULTS.md` §§2–5, §7–8 (generated §4 table from `evals/results/summary.json`); `engines/results/A-eval-20261223/latency-20261223-193459.json` (per-step rows for the latency chart). No new GPU runs for this report; figures are cited, not re-measured.*
