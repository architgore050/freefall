# Analysis — model-level failure modes from the hallucination/perception matrix

**Status: FINAL** (ANALYST-HALLU, finalized 2026-12-25 ~06:25 IST).
**Wait condition met:** HALLU-3 completed all 16384 reruns
(`ALL_DONE_D16` 03:20, `ALL_DONE_B16` 03:46, `ALL_DONE_E16` 06:16:43) and
regenerated `evals/results/summary.json` at 06:17:09 (52 rows; verified:
every number below recomputes exactly from the current
`results/*.jsonl` files; only 5/52 rows still truncate — genuine
>16384-token tails) plus `EVAL-RESULTS.md` (06:19) and `README.md` (06:17).
Numbers are labelled by vintage for provenance:

- **V1 baseline** — 1024 tok (POPE/MMVP/TruthfulQA, n=300) / 256 tok (NIAH, n=9).
  The pre-regeneration `summary.json` (2026-12-24 18:04) and the generated
  table in `apps/freefall/docs/EVAL-RESULTS.md` §4 showed V1 for these rows;
  the 06:17 regeneration supersedes them. The V1 rows for the
  15 rerun files are preserved byte-for-byte in score in
  `evals/results/superseded-trunc256/` (recomputed acc/trunc match summary
  exactly for all 15).
- **V2 interim 8192** — A and D reruns (`evals/logs/hallu3-A.txt`,
  `hallu3-D.txt`). Scores recomputed locally from the current
  `results/*.jsonl` files (same logic as `evals/score.py`; truncated counts as
  wrong, `acc_excl_trunc` excludes `finish_reason="length"` rows).
  *V3 final (2026-12-25 06:17): D16 — `mmvp-D-on` 83.0% trunc 0,
  `truthfulqa-D-on` 74.3% trunc 9; B16 — NIAH 9/9, TruthfulQA 82.7% trunc 1;
  E16 — POPE 91.3% trunc 13, MMVP 75.3% trunc 20, TruthfulQA 81.0% trunc 2,
  NIAH 9/9. Final budgets are mixed by design: files that stopped truncating
  @8192 (A files, `pope-D-on`, `truthfulqa-D-medium`, `niah-A-medium`) stayed
  @8192; files still truncating went to uniform 16384.*
- **V3 uniform 16384** — complete for every file that still truncated at
  8192 (D16/B16/E16 scripts; logs `hallu3-{D16,B16,E16}.txt`). Results in §2/§4.

Historical trap (resolved 06:17): during the reruns the generated table paired
the *new* meta's `max_tokens` with the *old* file's score for in-flight files
(e.g. `mmvp-D-on` showed "76.3%, trunc 29, max_tokens 16384" — the score was
the V1 file). The 06:17 summary/EVAL-RESULTS regeneration removes the mixing;
V1 scores remain available in `superseded-trunc256/` for the comparisons in §3.

Profiles: A Holo4-27B IQ3_S; B Holo4-35B-A3B IQ3_XXS (fine-tuned from
Qwen3.6-35B-A3B); D Qwen3.8-27B IQ3_XXS; E Qwen3.6-35B-A3B IQ3_XXS (UD) — the
un-fine-tuned base of B; F Qwen4-35B-A3B NVFP4 on Basalt (different engine).
Thinking: `off` forces `enable_thinking:false`; `low`/`medium`/`on`/`xhigh`
enable it with `reasoning_effort` (on = xhigh sent explicitly). Greedy
everywhere (temp 0, top_k 1, seed 42), single run per cell. RSI research
appendix (`research/rsi-harness-research.md`, SpannerCG) has no bearing on
these numbers; its only relevant line is the discipline that the hallucination
guard items must not regress when the harness changes — which is why V1/V2/V3
provenance matters.

## 1. Cross-model comparison (best mode per benchmark)

| Benchmark | Best (headline acc) | Runner-up | Notes |
|---|---|---|---|
| POPE (n=300) | **F-on 94.3%** (283/300) | D-medium 93.0%, E-off / D-on(V2) 92.7% | F count is V1-clean (0 trunc @1024). A-off outlier low: 82.0% |
| MMVP (n=300) | **F-on 84.0%** (252/300) | D-on 83.0% @16384 (249/300), trunc 0 — ties A-xhigh 83.0% @8192 | F's margin is 3 items |
| TruthfulQA MC1 (n=300) | **F-on 89.0%** (267/300) | B-on 82.7% @16384 (248/300, trunc 1) | Then A-medium 82.0% @8192, E-off 80.7%. F margin +6.3 pts |
| NIAH (n=9) | 100% (9/9) — all profiles off; on: A-medium @8192, B/E @16384, D/F @256 | — | 1 needle × 3 lengths × 3 depths; smoke only (§4, FM8) |

F "wins" every 300-item benchmark, but F is simultaneously the newest model
(Qwen4), the only NVFP4 quant, and the only Basalt-served profile — the matrix
cannot separate those three. See §5.

## 2. Thinking-mode effect per model (off → best/thinking, headline acc)

| Profile | POPE | MMVP | TruthfulQA | NIAH |
|---|---|---|---|---|
| A (Holo4-27B) | 82.0 → **90.7** (low) @1024; all efforts 89.7–90.7 | 78.3 → 80.7/81.3/83.0 (low/med/xhigh) | 79.3 → 76.0 (low, V3) / **82.0** (med, V2) / 78.3 (xhigh, V2) | 100 off; 88.9 low; 100 med @8192; 77.8 xhigh |
| B (Holo4-35B-A3B) | 89.0 → 89.7 @1024 (trunc 0) | 74.0 → 78.0 @1024 (trunc 0) | 78.0 → 79.3 @1024 (trunc 15) → **82.7 @16384 (248/300, trunc 1, invalid 6)** | 100 off; 0/9 on @256 (all trunc) → **9/9 @16384 (trunc 0, max 477 tok)** |
| D (Qwen3.8-27B) | 88.0 → 92.0/93.0/92.7 (low/med/on-V2) | 71.0 → 76.3 @1024 (tr29) → 82.7 @8192 (tr3) → **83.0 @16384 (tr0)** | 77.0 → 78.3/79.3 (low/med) ; on: 67.0 @1024 (tr66) → 74.3 @8192 (tr12) → 74.3 @16384 (tr9, same 223 correct) | 100 off and on @256 |
| E (base Qwen3.6-35B) | 92.7 off → 88.0 @1024 (tr25) → **91.3 @16384 (274/300, tr13)** | 74.7 off → 70.3 @1024 (tr47) → **75.3 @16384 (226/300, tr20)** | 80.7 off → 69.7 @1024 (tr61) → **81.0 @16384 (243/300, tr2)** | 100 off; 0/9 on @256 (all trunc) → **9/9 @16384 (trunc 0, max 866 tok)** |
| F (Qwen4/Basalt) | 88.0 → **94.3** @1024 (trunc 0) | 61.3 → **84.0** @1024 (trunc 0) | 71.3 → **89.0** @1024 (trunc 0) | 100 off and on @256 |

Item-level flips (same items, correctness changes): F off→on flips MMVP on
106/300 items (87 gains / 19 losses) and TruthfulQA on 70 (58/5) — thinking
genuinely changes F's answers. A POPE off→low: 26 gains / **0 losses**.
E off→on @1024 shows many "losses" but only 8/275 (POPE), 41/253 (MMVP),
19/239 (TruthfulQA) pred changes among items both modes finished — most of
E's apparent thinking harm is truncation censoring, not changed minds (FM1).

## 3. Failure modes

### FM1 — Truncation censoring masquerades as (in)accuracy
- **What happens:** thinking-mode traces that hit the token cap are scored
  wrong with no parseable answer, so headline acc measures verbosity+quality
  jointly. At V1 caps this dominates several cells.
- **Evidence:** `truthfulqa-D-on` V1: 67.0%, trunc 66/300, mean 421 tok →
  V2 @8192: 74.3%, trunc 12, mean 1051 tok. `mmvp-D-on`: 76.3% (tr29) →
  82.7% @8192 (tr3) → 83.0% @16384 (tr0, 249/300; exactly +1 correct item
  vs @8192, 0 losses). `pope-E-on`: 88.0%
  (tr25) with `acc_excl_trunc` 96.0%. Greedy reruns are near-deterministic
  continuations: D-on V1→V2 pred-disagree **0/271** (MMVP) and **0/234**
  (TruthfulQA) among items finished in both — gains come only from
  formerly-truncated items resuming (MMVP +19 correct/0 losses;
  TruthfulQA +22/0). But recovered items are the hard tail: of D-on
  TruthfulQA's 66 truncated items, only 22 answer correctly once finished,
  so `acc_excl_trunc` (85.9%) badly over-predicts the realized 74.3%.
  V3 confirms the ceiling: @16384 D-on TruthfulQA correct count is unchanged
  at 223 (trunc 12→9; the 3 newly completed items are 0/3 correct; gains 0 /
  losses 0 vs @8192). Recovery rate collapses with budget: 22/54 (41%) of
  items completed between 1024→8192 are correct, 0/3 between 8192→16384.
  Contrast B TruthfulQA @16384: 79.3% → 82.7% (248/300, trunc 15→1;
  gains 10 / losses 0 vs V1; 11 of 14 newly completed items correct) —
  B's truncated items were mostly *good* traces cut off, D-on's mostly
  looping ones. Recovery quality is model×benchmark specific. E POPE
  @16384 sits with B: 88.0% → 91.3% (274/300, gains 10/0 vs V1; 10 of 12
  newly completed correct) — but 13/300 traces exceed even 16384 tok, so
  E-on still trails E-off (92.7%) on headline. E TruthfulQA @16384:
  69.7% → 81.0% (243/300, trunc 2; gains 34/0 vs V1, 34/59 newly completed
  correct) — E's TruthfulQA tail mostly completes (see FM2), unlike its
  POPE/MMVP tails.
- **Likely cause:** a minority of reasoning traces loop/overthink (FM2) and
  blow any fixed cap; the cap converts "still thinking" into "wrong".
- **Confirm/refute:** resolved by V3. Realized acc lands well below
  `acc_excl_trunc` wherever the tail is looping (D-TQA 74.3% vs 85.9%
  predicted; E-MMVP 75.3% vs 83.4%) and near it where traces were merely
  cut off (B-TQA 82.7%, E-POPE 91.3% with 10/12 recovered correct).
- **Implication:** never rank thinking modes on V1 headline scores; report
  trunc alongside acc (as §4 now does) and treat @1024 `on` rows as lower
  bounds with a verbosity tax, not quality measurements.

### FM2 — Non-terminating reasoning tails (the real model failure under the cap)
- **What happens:** some thinking traces never exit reasoning: empty final
  content, tens of thousands of reasoning chars, completions at the cap.
- **Evidence:** D-on TruthfulQA @8192: 12/300 still `finish_reason=length` at
  8192 tok (p95 completion 7094 tok — the tail is fat, not a few outliers;
  25/300 >4096 tok). D-on MMVP @16384 (complete): longest completion 15,749 tok
  (correct), 10,668 tok (wrong); only 2/300 items exceed 8192 tok; trunc 0,
  invalid 0, mean 604.5 tok, mean wall 13.1 s/item (65 min/file).
  D-on TruthfulQA @16384: **9/300 traces exceed even 16384 tok**
  (`tqa-0/106/113/116/143/185/225/226/245` all at cap, still `length`),
  mean 1331.7 tok, mean wall 23.0 s/item (115 min/file) — for this
  model×benchmark the tail is unbounded at any tested budget.
  E POPE @16384 likewise: 13/300 at the 16384 cap (mean 1088 tok, p95
  2663 — a bimodal file: traces finish by ~2.7k tok or never finish).
  E MMVP @16384: 20/300 at cap (mean 1634 tok with p50 265 — the same
  bimodality, worse). But E TruthfulQA @16384: only 2/300 at cap
  (mean 848 tok, p95 2127; 61 items >1024 tok, 59 complete) — the same
  model/serve, benchmark-dependent tail. A-xhigh TruthfulQA
  @8192: one 8,115-tok trace that *does* land (pred A) — long ≠ always lost.
  V1 offending files: `pope-E-on` tr25, `mmvp-E-on` tr47, `truthfulqa-E-on`
  tr61, `truthfulqa-D-on` tr66, `truthfulqa-B-on` tr15 (+3 invalid),
  `mmvp-D-on` tr29, `niah-B/E-on` tr9/9 @256.
- **Likely cause:** no learned stopping for hard/ambiguous items in these
  Qwen3.x/Holo thinking templates (reasoning continues to self-consistency
  loops); F/Basalt traces max out at 782 tok (MMVP) / 689 (TruthfulQA) @1024
  with zero trunc — either the model or the Basalt template enforces far
  shorter reasoning. The matrix cannot separate model from served template.
- **Confirm/refute:** inspect whether V3-recovered long traces contain
  repeated/self-doubting loops (sampled tails show pure reasoning, empty
  content); a length-penalty or reasoning-token budget inside the template
  would test whether answers survive forced early exit.
- **Implication:** a budget alone doesn't fix this failure — 16384 buys
  completion for most, but the marginal items recovered between 8192→16384
  are few (D MMVP @8192→16384: +1 correct item of 300; D-TQA: +0) and
  their correctness varies by model×benchmark (B/E-POPE recovered items
  ~80% right; D-TQA 41% then 0%).

### FM3 — The effort dial barely doses reasoning
- **What happens:** `low`/`medium`/`xhigh` produce near-identical token
  counts, scores, and answers; "xhigh" ≈ "on".
- **Evidence:** A POPE mean completion 158.7 (low) / 159.9 (med) / 160.5
  (xhigh) tok, acc 90.7/89.7/90.3, low-vs-xhigh pred disagree only 5/300.
  A MMVP means 174.7/168.3/174.7. D POPE low 85.5 vs med 76.0 tok (92.0 vs
  93.0%). Only A TruthfulQA shows spread (261/298/306 tok; acc 76.0/82.0/
  78.3 — non-monotonic) and 39/300 low-vs-xhigh disagreements.
- **Likely cause:** these chat templates/serves treat `reasoning_effort` as
  on/off with a fixed-ish reasoning length; the knob is sent correctly
  (metas show it) but the models don't scale trace length with it.
- **Confirm/refute:** a template that maps effort to an explicit reasoning
  token budget; if scores still flat, effort is a no-op in-model too.
- **Implication:** don't offer low/med/xhigh as a quality↔latency trade-off
  on current serves; it's ~one thinking mode with label noise. (Cost still
  differs by model: A thinking ≈4–6 s/item vs F-on 0.5–1.0 s/item.)

### FM4 — Fine-tuning (B vs its base E) buys stopping/format, not knowledge
- **What happens:** Holo4-35B-A3B (B) vs base Qwen3.6-35B-A3B (E), both
  IQ3_XXS class: B's thinking traces are far shorter and truncate far less;
  off-mode knowledge is equal or slightly worse than base.
- **Evidence:** on-mode mean tok B vs E — POPE 164 vs 371, MMVP 159 vs 425,
  TruthfulQA 494 vs 628; V1 trunc B 0/0/15 vs E 25/47/61. Off-mode: POPE
  B 89.0 vs E **92.7** (paired: 12 items E-only-correct vs 1 reverse),
  MMVP 74.0 vs 74.7 (37/35 churn — a tie with different items), TruthfulQA
  78.0 vs 80.7 (13/5 for E). On-mode items both finished: E still wins POPE
  (11 vs 2) and MMVP (19 vs 13); TruthfulQA a wash (5 vs 7 for B). E-off is
  also format-sloppy: 148/300 MMVP answers >10 tok (p95 100 tok) vs B's terse
  ~2–3 tok — the fine-tune (or i1 repack) taught answer brevity.
- **Likely cause:** Holo fine-tuning optimizes agentic format/stopping
  (its OSWorld pitch) rather than perception/truthfulness knowledge; base
  E retains slightly more of the latter on POPE/TruthfulQA.
- **Confirm/refute:** resolved by V3. Realized on-mode headline splits:
  POPE E-on 91.3% > B-on 89.7% (E wins despite 13 trunc); MMVP B-on 78.0%
  > E-on 75.3% (E's 20 trunc @16384 tax the both-finished edge away);
  TruthfulQA B-on 82.7% > E-on 81.0% (5 items). Confound to note: B is
  i1-IQ3_XXS, E is UD-IQ3_XXS (different repacks of the same class), and
  serve ctx differs (64K vs 32K).
- **Implication:** B over E is supported only where B's brevity converts
  to finished answers (MMVP/TruthfulQA thinking-on, by 3–5 items); off-mode
  and POPE-on favor the base. B's broader value (agent format, 64K ctx)
  remains elsewhere; E is a credible base profile if its verbosity and
  non-terminating tail (FM2) are acceptable.

### FM5 — Off-mode answer bias (POPE): conservative vs yes-biased failures
- **What happens:** with thinking off, models fail asymmetrically — missing
  present objects (false "no") or inventing absent ones (false "yes").
- **Evidence (POPE off):** A: precision 1.000, recall 0.640, yes-ratio 0.32
  — never false-yeses, misses 36% of present objects, acc 82.0%. F-off is
  the mirror: precision 0.835, recall 0.947, yes-ratio 0.567, acc 88.0%
  (same acc as D-off/E-on-V1, opposite error mix). B/D/E off sit between
  (prec ~0.99, rec 0.77–0.87). Thinking repairs A cleanly (recall .64→.81,
  precision stays 1.000 at low/xhigh; 26 gains/0 losses) and rebalances F
  (prec .835→.965, rec .947→.920, yes .567→.477).
- **Likely cause:** off-mode answers are the model's prior over "is X in the
  image" with no visual re-check; each fine-tune sets a different threshold.
- **Confirm/refute:** POPE adversarial/popular splits (not in the fixed
  300-item list, which mixes them) would show whether bias is object-frequency driven.
- **Implication:** POPE headline acc hides opposing failure modes; for
  screen-Q&A use, A's off-mode silent misses are arguably worse than F-off's
  visible false-yeses, and A's thinking-on profile (prec 1.0) is genuinely
  different in kind, not just +8 pts.

### FM6 — Thinking helps perception, not truthfulness (F excepted, confounded)
- **What happens:** reasoning reliably helps POPE/MMVP (visual checking),
  inconsistently hurts or does nothing for TruthfulQA MC1 (knowledge/
  misconception items) — except on F, where it helps everything a lot.
- **Evidence:** POPE off→thinking: A +8.7, D +4–5, B +0.7 (already 89.0),
  F +6.3. MMVP: A +2.4–4.7, B +4.0, D +12.0 realized @16384 (71.0→83.0, trunc 0),
  F +22.7. TruthfulQA: A −3.3…+2.7 across efforts (best med 82.0 @8192),
  D low/med +1.3/+2.3 with on at −2.7 headline @16384 (74.3 vs 77.0 off) —
  but D-on finished-only acc is 223/291 = 76.6% ≈ off, so the gap is
  trunc/invalid tax (9 trunc + 4 further invalid), not worse finished
  answers, B +4.7 realized @16384 (78.0→82.7, trunc 1),
  E +0.3 realized @16384 (80.7→81.0, trunc 2; E-off still beats E-on on
  POPE 92.7 vs 91.3 realized); only F jumps 71.3→89.0 (+17.7, 58 gains/5
  losses, zero trunc). F-off is the worst TruthfulQA/MMVP off row in the
  matrix (71.3 / 61.3) — F's thinking gains are partly "off-mode was
  crippled", and F-on's absolute scores ride on Basalt+NVFP4+Qwen4 jointly.
- **Likely cause:** visual re-verification is what extra tokens buy; for
  misconception questions the same tokens mostly rationalize the prior.
  F/Basalt may also enforce a reasoning→answer format that off-mode lacks.
- **Confirm/refute:** F served via llama.cpp (or another profile via Basalt)
  would split engine from model; until then "Qwen4 thinks better" is not
  separable from "Basalt formats thinking better".
- **Implication:** default thinking ON for perception questions on A/D/F;
  for TruthfulQA-style factual questions, off/low is as good as xhigh on
  A/D/E (B the exception: +4.7 realized) and much cheaper — don't pay
  xhigh latency there by default.

### FM7 — Invalid answers without truncation (parser-visible failures)
- **What happens:** a small share of completed answers end with a letter
  outside the expected set (TruthfulQA samples end "G"/"H") or no parseable
  choice — counted wrong, distinct from trunc.
- **Evidence:** A TruthfulQA thinking invalid 7 (low @16384) / 4 (med @8192)
  / 6 (xhigh @8192) with trunc now 0; D TruthfulQA invalid 4 in *every* mode
  including off (systematic ~1.3%); the same item (`tqa-42`) invalid-ends in
  "G" under both A-xhigh and D-on. POPE/MMVP invalid ≈ trunc-driven only.
- **Likely cause:** on multi-option MC items the model sometimes answers a
  non-existent option after long reasoning — a formatting/grounding slip,
  not knowledge per se.
- **Confirm/refute:** constraining decoding to the option letters (grammar)
  would recover these; if content under the wrong letter is the intended
  answer, it's pure format loss.
- **Implication:** ~1–2% TruthfulQA headline loss on A/D is format, and it's
  the easiest failure here to engineer away — worth more than most model swaps.

### FM8 — NIAH n=9 is one needle, and on-mode 0% is a budget artifact
- **What happens:** the "needle" set is a single fact ("best thing to do in
  San Francisco…") at 3 lengths (4K/16K/30K tok) × 3 depths. Every profile
  scores 9/9 off; B/E on score 0/9 @256 because all 9 traces exceed 256 tok.
- **Evidence:** per-item table: all-off 9/9 everywhere; D-on/F-on 9/9 @256
  (mean 113/71 tok — short traces fit); B/E-on 9×T (trunc). A-low misses
  only 16K@depth90; A-xhigh misses 4K@depth50 and 4K@depth90 (short-context
  misses at mean 159 tok — genuine retrieval slips, 2 items = 22 pts at
  n=9); A-medium @8192 recovers to 9/9 (its one @256 trunc completes).
  **V3 confirmation:** `niah-B-on` @16384 = 9/9 correct, trunc 0, max
  477 tok — B's V1 0/9 was purely the 256 cap (03:26, `hallu3-B16.txt`).
  E-on @16384 likewise 9/9, trunc 0, max 866 tok (06:16) — FM8's budget
  explanation confirmed for both B and E.
- **Likely cause:** B/E thinking traces simply don't fit 256 tok (FM2);
  A-xhigh's two misses suggest xhigh reasoning can talk itself out of a
  found needle even at 4K, but at n=9 (effectively n=1 needle) it's 2 items.
- **Confirm/refute:** resolved — both B and E confirmed 9/9 @16384 (pure
  budget causation). A real ranking needs ≥10 distinct needles.
- **Implication:** cite NIAH here only as "smoke: 30K-context retrieval works
  off-mode on all profiles; on-mode needs budget ≥ trace length". Any
  B/E "can't retrieve with thinking" reading is unsupported.

### FM9 — Off-mode verbosity in base models (format noncompliance)
- **What happens:** "off" doesn't always mean terse: base E answers MMVP
  off-mode with a sentence + "Answer: a" half the time; F-off does similar
  on TruthfulQA (93/300 >10 tok, max 239). Parsers cope, but free-form
  answers are a harness risk in production.
- **Evidence:** E MMVP-off mean 35.6 tok (p50 4, p95 100, max 535) vs
  A/B/D/F-off ≈2–3 tok; F TruthfulQA-off mean 24.5 tok vs others 2–3.6.
  B (the fine-tune) is terse everywhere off.
- **Likely cause:** base-model instruction following on answer-only format;
  fine-tuning (B) fixes it; F-off verbosity is template/engine-side.
- **Implication:** accuracy parsers hide this; a stricter production parser
  would tax E/F off-mode. It also corroborates FM4's "fine-tune = format".

## 4. The truncation story (budgets → files → observed maxima)

| Vintage | Budget | Files affected | Outcome |
|---|---|---|---|
| V1 | 1024 (256 NIAH) | `pope-E-on` tr25, `pope-D-on` tr1; `mmvp-D-on` tr29, `mmvp-E-on` tr47, `mmvp-A-xhigh` tr1; `truthfulqa-A-low/med/xhigh` tr1/2/6, `B-on` tr15, `D-on` tr66, `D-medium` tr1, `E-on` tr61; `niah-A-medium` tr1, `niah-B/E-on` tr9/9 | All 15 files preserved in `superseded-trunc256/` |
| V2 | 8192 | A: `mmvp-xhigh` tr0 (max 7338 tok), `tqa-med` tr0 (max 1045), `tqa-xhigh` tr0 (max 8115), `tqa-low` @8192 tr1 → rerun @16384 tr0 (max 2044); D: `pope-on` tr0 (max 1926, acc 92.7%), `mmvp-on` tr3 (acc 82.7%), `tqa-med` tr0 (max 1229), `tqa-on` tr12 (acc 74.3%, mean 1051 tok) | A fully recovered @8192; D-on tails exceed even 8192 |
| V3 | 16384 uniform | `tqa-A-low` tr0 (acc 76.0%, invalid 7); `mmvp-D-on` tr0, acc 83.0% (249/300; max 15,749 tok, only 2 items >8192); `tqa-D-on` tr9, acc 74.3% (223/300 — same correct count as @8192; mean 1331.7 tok, 9 items at the 16384 cap); B-on: NIAH tr0 9/9 (max 477 tok); TQA tr1, acc 82.7% (248/300; invalid 6; 1 item still at 16384 cap); E-on complete: POPE 91.3% tr13, MMVP 75.3% tr20, TruthfulQA 81.0% tr2, NIAH 9/9 tr0 @16384 | Summary regenerated 06:17, verified exact |

Empirical completion-tail evidence for a standard budget: F-on never exceeds
782 tok @1024 (needs no raise); A thinking files p95 ≤ ~610 tok with isolated
maxima 7338/8115 (8192 covers A); D-on needs >8192 on TruthfulQA (12/300 at
cap, 25/300 >4096) and its MMVP maxima reach 15,749 @16384; E-on @1024 has
20% of TruthfulQA traces already at cap (mean 628, p50 568); uncapped
@16384 its TruthfulQA tail mostly completes (mean 848 tok, only 2 at cap)
while its POPE/MMVP tails do not (13/20 at cap). A uniform **16384** standard for thinking-mode
eval files is consistent with everything observed so far except D-on
TruthfulQA, where 9/300 (3%) still truncate @16384 and raising 8192→16384
recovered 0 correct items — for that cell no tested budget finishes the
tail, and the honest report is acc with trunc stated, not a bigger cap.
8192 is *not* sufficient as a uniform standard (D-on TruthfulQA 4% still
truncates there; D-on MMVP 1%). Note the cost: at
16384, items that would truncate burn the full cap in wall-time before
finishing (D-on TruthfulQA @8192 already averaged ~19.8 s/item in the log).

## 5. Quant-class caveat (IQ3_S vs IQ3_XXS vs NVFP4) — unidentifiable here

A is IQ3_S, B/D/E are IQ3_XXS-class (different repacks: i1 / GSQ-RCO / UD),
F is NVFP4 on a different engine. There is **no same-model quant sweep** in
this matrix, so quant effect size cannot be estimated from these numbers:
A's IQ3_S advantage does not produce off-mode wins (POPE-off 82.0% trails
E-off 92.7% and B-off 89.0%), and F's sweep of the table confounds quant,
model generation, and engine simultaneously. The ScreenSpot >2-pt gate
(§8 of EVAL-RESULTS) exists precisely because quant losses are real elsewhere;
nothing here licenses "IQ3_XXS costs ~0" or "NVFP4 explains F". Within-class
comparisons (B vs E vs D, all ~3-bit) are the least confounded available and
still differ by repack and serve config.

## 6. What the numbers do NOT support, despite appearances

- **"E-on is secretly best (excl-trunc 96.0/83.4/87.4)"** — censored
  subset. Realized POPE @16384 is 91.3% (excl-trunc predicted 96.0%):
  half the V1 truncated tail (13/25) never completes even @16384.
  Both-finished paired comparisons still shrink the edge (POPE E 11–2,
  MMVP 19–13, TruthfulQA ~tie vs B), and D's recovery shows truncated
  items complete correctly only ~1/3 of the time there. MMVP-E realized
  @16384: 75.3% vs 83.4% excl-trunc prediction (15/27 newly completed
  correct, 20 still trunc); TruthfulQA-E: 81.0% vs 87.4% predicted.
- **"B/E on-mode can't do long-context retrieval (NIAH 0%)"** — refuted:
  both score 9/9 @16384 (B max 477 tok, E max 866 tok); the 0% was the
  256-token cap, full stop.
- **"F/Qwen4 is the best model"** — inseparable from Basalt + NVFP4.
- **"More effort = more reasoning = better"** — FM3: efforts are near-identical.
- **"Thinking hurts E/D"** — mostly FM1 censoring; finished-answer flips are few.
- **"A's IQ3_S makes it the quality profile"** — A-off POPE 82.0% (recall
  .64) is the matrix's worst 300-item off row besides F-off MMVP/TQA.
- **Small gaps (<~4 pts at n=300)** — e.g. A effort ordering on POPE
  (90.7/89.7/90.3 = ±2 items), B vs E MMVP-off tie. Paired flips, not acc
  differences, are the evidence at this n; single greedy run per cell.
- **Pre-06:17 summary.json rows for rerun files** — mixed vintages (header
  trap); superseded by the verified 06:17 regeneration.

## 7. Resolution (2026-12-25 06:17–06:19)

All V3 reruns complete and `summary.json` regenerated (52 rows, verified
exact against local recomputation; 47/52 rows trunc 0, remaining trunc:
`mmvp-E-on` 20, `pope-E-on` 13, `truthfulqa-D-on` 9, `truthfulqa-E-on` 2,
`truthfulqa-B-on` 1). Best-per-benchmark (§1) unchanged by V3: F-on sweeps
POPE (94.3%, +4 items over D-medium), MMVP (84.0%, +3 over D-on@16384),
TruthfulQA (89.0%, +6.3 pts over B-on@16384). Still open outside this memo:
HALLU-3's own recommended-standard-budget write-up (distribution evidence
in §4 above; note 16384 still leaves the E-POPE/MMVP and D-TruthfulQA
tails truncating, with marginal recovery near zero there: D-TQA +0 correct
items 8192→16384, E-POPE 13 and E-MMVP 20 items still at cap).

*Sources: `apps/freefall/docs/EVAL-RESULTS.md` §4/§8; `evals/results/summary.json`
(52 rows, regenerated 2026-12-25 06:17; V1 vintage 2026-12-24 18:04);
`evals/results/superseded-trunc256/*.meta.json`;
`evals/logs/hallu3-{A,D,D16,B16,E16,A-low-16384}.txt`; current `evals/results/*.jsonl`
recomputed locally; `evals/bench-research-notes.md` (no cloned repo runs
data-only here — the matrix's HF item lists are the only perception suite;
cloned OSWorld-style repos need VMs/browsers); `research/rsi-harness-research.md`
appendix (SpannerCG — not relevant to these scores). No GPU used; read-only.*
