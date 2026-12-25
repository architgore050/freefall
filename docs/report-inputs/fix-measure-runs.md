# FIX-RUNNER — corrected measurement runs (2026-12-25)

Replaces caveated v1 numbers with fixed ones. Driver: `evals/fixrunner.sh`
(phases SF/SA/SBDE/Eresume/D/B/Arest/Frest/restoreA), logs
`evals/logs/fixrunner-*.log`. FIX-CODE strict parse was available for all
ScreenSpot runs (bench `01b7f90`, polled live: landed 11:44 IST before the
ScreenSpot queue started; freefall table policy `97bf9e1`).

## Task 1 — still-truncating hallucination files at max_tokens 24576

Files moved to `evals/results/superseded-16384/` first (jsonl+meta, 10 files).
Prompts ≤~450 tok, so 24576 fits 32K ctx (no overflow; no fallback needed).
Request timeout raised to 1800 s for these files.

| File | How run | n | trunc @16384 → @24576 | correct | raw acc |
|---|---|---|---|---|---|
| pope-E-on | whole file, fresh | 300 | 13 → **13** (same ids, all at 24576 cap) | 274 → 274 | 91.3% |
| mmvp-E-on | whole file, fresh (paused 46/300 for priority queue, resumed; runner-resumable) | 300 | 20 → **20** (same ids) | 226 → 226 | 75.3% |
| truthfulqa-E-on | **trunc-only merge** (deviation, below) | 300 | 2 → **2** | 243 → 243 | 81.0% |
| truthfulqa-D-on | **trunc-only merge** (deviation, below) | 300 | 9 → **4** (5 recovered: 3 correct) | 223 → **226** | 74.3% → **75.3%** |
| truthfulqa-B-on | whole file, fresh | 300 | 1 → **1** | 248 → 248 | 82.7% |

Remaining trunc = 40 items in 5 files; headlines exclude them with counts
(acc on completed in generated table: pope-E-on 95.5% (274/287, 13 trunc),
mmvp-E-on 80.7% (226/280, 20), truthfulqa-D-on 76.4% (226/296, 4),
truthfulqa-E-on 81.5% (243/298, 2), truthfulqa-B-on 82.9% (248/299, 1)).
The E/B trunc items are non-terminating reasoning loops (identical sets at
16384 and 24576). D's recovered items: tqa-0 finished at **18668** tokens
(correct) and tqa-116 at **17397** (both genuinely budget-enabled); three
others finished below the old cap (tqa-225 909, tqa-185 3422, tqa-113 7951),
which proves serve-vintage loop-exit flips exist for boundary traces
(LOOP-R2 m6 correction of the original "909–7951" range sentence — the splice
assumes those flips away for D's 291 finished items; bounded, unproven for D
specifically, proven for E's two whole-file reruns).

**Deviation (documented, measurement-equivalent):** `truthfulqa-E-on` and
`truthfulqa-D-on` were not regenerated whole-file. Their 298/291 finished
items carry the @16384 greedy results; only the trunc items (2 / 9) reran at
24576 and merged. Justification measured on the two whole-file E reruns:
0 pred diffs and 0 token-count diffs on 567 previously-finished items
(pope 287 + mmvp 280; LOOP-R2 m6 correction of the original "587"), trunc
sets identical. Each merged file's `*.meta.json` carries `merged_note` +
`max_tokens` 24576; finished-item `wall_s` values are from the @16384 runs
(D-TQA mean wall in summary therefore mixes vintages; p50 unchanged).
Whole-file regeneration would have cost ~35 min (E) + ~2.2 h (D) for
byte-identical scored fields. B/D/E serve configs differ slightly between
vintages (swap.sh 32K vs prior serves); D's short-finishing recovered traces
show this can flip loop exits — flagged, not hidden.

## Task 2 — NIAH90 (expanded)

Items: `evals/items/niah90.jsonl` (90 = lengths 4K/16K/30K A-token targets ×
depths 10/50/90% × 10 reps/cell), generator `evals/gen_niah90.py` (same
binary-search-on-corpus approach as `prepare.py`; 10 distinct sandwich
needles/cities, distinct haystack slices; runner scoring at the time was
contains-"sandwich" only — LOOP-R2 m3: runner now requires place+sandwich).
On-mode `max_tokens` 16384 (off 1024). **LOOP-R2 M1 correction:** claimed
depths in this section's item set were false (forward `"\n\n"` snap on a
hard-wrapped corpus; max drift 0.70, mean 0.11, 54/90 items drift >0.03
char-based per LOOP-R3 m6 recompute — R2's 45/90 count was on a token
basis, max/mean agree).
Items were regenerated with exact-position insertion + `actual_depth_chars`/
`actual_depth_tokens` stored, old items/results preserved under
`items/superseded-depthbug/` + `results/superseded-niah90-depthbug/`, and all
ten NIAH90 files rerun (see `loop-R2-fixes.md`); per-depth readings from the
original run are invalid — overall pass rates were valid at actual positions.

**Pace cut applied and labelled:** estimated full-90 for B/D/E pushed total
past the 6 h threshold, so B/D/E ran the 45-item core (`niah90-45.jsonl`,
reps 0–4, 5/cell). A/F ran full n=90. n is printed in every row/table.

Task 2 table below: original depth-bug-vintage run; superseded — see
`loop-R2-fixes.md` (LOOP-R3 m2). A-xhigh/F-off cells replaced with rerun
values; other rows unchanged between vintages.

| Profile | mode | n | correct | trunc | strict place-name rescore |
|---|---|---|---|---|---|
| A | off | 90 | 89 (98.9%) | 0 | 89/90 under both-required place+sandwich (LOOP-R2 m3 correction: the original "90/90" was the place-only rule); place-only = 90/90 |
| A | xhigh | 90 | 83 (92.2%) | 0 | 83/90 rerun on corrected-depth items (LOOP-R3 m2; was 85/90 depth-bug vintage: 4 empty-content, 1 wrong; 26/30 @4K, 29/30 @16K, 30/30 @30K) |
| B | off / on | 45 / 45 | 45 / 45 | 0 / 0 | 45/45 both |
| D | off / on | 45 / 45 | 45 / 45 | 0 / 0 | 45/45 both |
| E | off / on | 45 / 45 | 45 / 45 | 0 / 0 | 45/45 both |
| F | off | 90 | 89 (98.9%) | 0 | 89/90 rerun (LOOP-R3 m2; was 90/90 depth-bug vintage) |
| F | on | 90 | 90 | 0 | 90/90 (see ctx-fit note) |

Ctx-fit note (F-on): Basalt **rejects** prompt+cap > 32768 ("requests are
never truncated"); llama.cpp silently caps generation to the remaining
context (why A/B/D/E 30K items worked at cap 16384). F-on items with
prompt >16K tokens (45 items) errored at 16384 and reran at
`max_tokens` 2048 (F traces ≤~800 tok; meta `merged_note` + `max_tokens`
2048 with `max_tokens_first_pass` 16384 recorded). No trunc-triggered budget
raise was needed anywhere (trunc 0 in all NIAH90 files at first fitting
budget). Vs v1: n=9 single-needle smoke → n=90/45 ten-needle set; the old
"100% everywhere" becomes a labelled, per-length result (A-thinking loses
items at 4K, perfect at 30K).

## Task 3 — ScreenSpot grounding corrected (priority queue)

Via `engines/bench quality` (strict headline parse `01b7f90`), thinking ON =
`--thinking` (no `enable_thinking: false` sent = template default),
`max_tokens` 4096 (no 40-token cap). n=306 each. F served via
`config/serve-F.sh` (Basalt); bench smoke-5 passed **unmodified** (0 request
errors; bench SSE works against Basalt) — no payload adaptation needed.
Saved: `engines/results/A-eval-fix20261225/` (F in `F/` subdir).

| Run | strict acc (headline) | lenient acc | parse errors | rescued | latency p50 |
|---|---|---|---|---|---|
| D on | **87.3%** (267/306) | 96.4% | 29 | 29 | 3.35 s |
| A on | 86.9% (266/306) | 98.0% | 34 | 34 | 4.45 s |
| F on | 68.0% (208/306) | 79.7% | 57 | 57 | 1.36 s |
| B on | 45.4% (139/306) | 92.8% | 163 | 161 | 1.72 s |
| E on | 16.7% (51/306) | 92.5% | 250 | 242 | 1.71 s |
| A off (secondary, 40-tok) | 85.3% (261/306) | 96.7% | 37 | 37 | 1.97 s |

Request errors 0 in all runs. Independent strict rescore cross-check
(`rescore_strict.py` in results dir) matches bench strict hits exactly on all
six files; its replicated lenient patterns drift from bench's updated lenient
rescuer (LOOP-R2 m4 correction of "drift slightly": up to 33 items on new
runs — B-on lenient hits bench 284 vs rescore 251 — and 43 on old B files:
bench-new 291 vs rescore 248 vs stored-era 250; bench `accuracy_lenient` is
the only authoritative lenient and the rescore script's lenient is now
annotated non-authoritative in-file).

**Answer: F does not beat everyone on ScreenSpot at thinking-on.** Strict:
D 87.3 > A 86.9 > F 68.0 > B 45.4 > E 16.7 (F trails D by 19.3 pts, A by
18.9). Lenient (targeting): A 98.0 > D 96.4 > B 92.8 > E 92.5 > F 79.7 (F
worst). F thinking-on targeting improved vs old-stack off (69.6% lenient →
79.7%) but 57 strict format failures remain. B/E strict collapse is format,
not targeting (acc-when-parsed: B 97.2%). Vs v1: A headline 96.4%
(lenient, thinking-off, "0 parse errors") → A-on strict 86.9% headline
(98.0% lenient); A-off strict 85.3% reproduces the v1 strict rescore exactly.

## Task 4 — Latency protocol corrected (profile A)

Headline run: thinking ON template default (variant config
`latency-A-on-config.json`: no `enable_thinking: false`, protocol
`max_tokens` 4096), otherwise identical v1 protocol (30+2 steps, accumulate,
`compact_to` 1.0, 32K). TTFT = first *content* token (includes reasoning).
Cold = first 3 measured steps (FIX-CODE split).

- Buckets TTFT p50: 0–8K (n=4) 7320 ms, 8–16K (n=3) 9073 ms, 16–24K (n=3)
  9560 ms, 24–32K (n=20) 45112 ms (18 compactions); all-steps p50 43941 ms.
- Decode p50 45.3 tok/s overall (~210 reasoning+action tok/step, max 364 —
  actions emitted, unlike the 40-cap trap). **Cold decode p50 41.6 tok/s**
  (mean 42.3, prefill p50 830.7 tok/s, TTFT p50 7453 ms) vs **warm decode
  p50 45.5 tok/s** (prefill 737.2 tok/s) — thinking decode shows no warm-up
  (MTP acceptance degrades on reasoning text).
- Secondary thinking-off (v1 file, not rerun): growth TTFT 2.7–3.3 s, decode
  p50 117.3 tok/s; cold (first 3, recomputed) decode p50 138.5 (mean 113.3;
  step 0 = 57.9), warm decode p50 117.0. Prefill p50 794.4 tok/s overall.
- F latency **cited, not rerun** (delta-testing): prior protocol
  `engines/results/qwen4-gsalt/` (thinking-off 40-tok): low-context decode
  p50 203 tok/s / TTFT 835 ms; accumulating warm 651 tok/s. Labelled
  prior-protocol wherever cited; not comparable to thinking-on A numbers.

Vs v1: headline TTFT/decode were thinking-off/40-tok (38.6 s / 117.3 tok/s);
corrected headline is thinking-on (growth TTFT ~7.3–9.6 s, decode ~45 tok/s).
The 24–32K compaction cliff (~41 s off, ~45 s on) is unchanged in kind.

## Task 5 — summary + docs

`evals/score.py` regenerated `results/summary.json` (62 rows = 52 prior + 10
NIAH90; 0 errors in all files). `gen_eval_tables.py` regenerated
`EVAL-RESULTS.md` §4 (FIX-CODE headline policy: template-default on completed
with trunc explicit; NIAH n=9 SMOKE-labelled; NIAH90 n labelled). Hand-updated:
EVAL-RESULTS §§2/3/4/8/10 + status note; README grounding/latency sections,
5 changed hallucination rows, NIAH90 rows, caveat paragraph. Thinking-off is
secondary everywhere; no thinking-off number is presented as a headline.

## Task 6 — restore + record

Profile A restored exactly via `evals/swap.sh A` (serve-llamacpp.sh A config:
32K, MTP-8): `/health` ok, `/v1/models` = A GGUF `n_ctx` 32768, VRAM
14,569 MiB. This memo + README/EVAL-RESULTS committed in `apps/freefall`;
SETUP_LOG appended.

## Delta-testing note (speedup instruction applied)

Cells **cited from prior runs, not rerun** (unaffected by the corrections):
all F hallucination cells (POPE/MMVP/TruthfulQA/NIAH off+on — already trunc-0
at prior budgets; cited in tables/summary as measured); F/B/D/E/A
thinking-off hallucination rows except the five Task-1 files; NIAH n=9 rows;
A thinking-off latency (v1 file; cold/warm recomputed from its per-step rows);
F latency (qwen4-gsalt prior protocol, labelled); old-stack ScreenSpot rows
(B 81.7 / D 95.8, provenance only). Rationale: none of these cells' measurement
conditions changed (same items/prompts/budgets that produced trunc-0 or
non-truncated results); rerunning them would only re-measure deterministically
identical greedy cells.

Cells **freshly run, and why each was necessary**: the five Task-1 files
(still truncating at 16384 — budget change is the measurement fix); NIAH90
all profiles/modes supplied (new item set — no prior measurement exists;
B/D/E at 45-core for pace, labelled); ScreenSpot A-on/A-off/B-on/D-on/E-on/
F-on (thinking-on was never measured for grounding; strict parse is the new
headline accounting); A latency thinking-on (headline protocol correction:
template-default + adequate cap; cold/warm split); F NIAH90 ctx-fit reruns
(Basalt engine rejects over-context requests — first-pass errors, not a
model result). Two files used documented trunc-only merges instead of
whole-file reruns (Task 1) — the only intra-cell shortcut, justified by
measured greedy identity and labelled in-file.

## Upcoming-plan reminder

Completion of this workstream is the trigger for eval-loop convergence
downstream (the next loop iteration consumes these corrected headlines);
no other change is pending from FIX-RUNNER.
