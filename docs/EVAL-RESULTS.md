# EVAL-RESULTS — full local eval results (extensive companion to README)

`README.md` §Evals keeps only the summary numbers. Everything detailed lives
here: full tables, protocols, caveats, provenance and raw-data paths. Original
report files are linked/summarized, never moved or deleted.

Regenerate the hallucination matrix after any `evals/results/summary.json`
update (one command, stdlib only):

```bash
cd ~/projects/ai-stack/apps/freefall && python3 docs/gen_eval_tables.py
```

> Status note (2026-12-25, FIX-RUNNER): measurement corrections complete —
> thinking-on/template-default is now the headline everywhere (thinking-off is
> secondary), hallucination headlines score completed items with trunc counts
> explicit, ScreenSpot/latency were rerun thinking-on with strict parse, the
> five still-truncating files were rerun at `max_tokens` 24576, and NIAH90
> (n=90; B/D/E n=45 core) replaces the n=9 smoke set for ranking. Detail:
> `docs/report-inputs/fix-measure-runs.md`. Superseded rows (1024/256-cap and
> 16384-cap vintages) are preserved under `evals/results/superseded-trunc256/`
> and `superseded-16384/` respectively. LOOP-R2 (2026-12-25) further corrected:
> NIAH90 claimed depths were false — items regenerated at exact positions and
> all ten files rerun (§4); headline cells now lead with raw accuracy (M6);
> harness-eval live results (§6), OSWorld status and CHAIR/HallusionBench/
> HaluEval inventory rows (§7) corrected. Detail:
> `docs/report-inputs/loop-R2-fixes.md`.

## 1. Hardware, profiles, serve configs

Every number below was recorded on this exact machine — do not compare with
other hardware:

- **Laptop**: MSI Vector 16 HX AI
- **GPU**: NVIDIA RTX 5080 Max-Q Laptop, **16 GB VRAM** (16,303 MiB), driver 580.196.11, CUDA 13.0
- **CPU**: Intel Core Ultra 9 275HX
- **RAM**: 30 GiB
- **OS**: Ubuntu 26.04.1, GNOME/Wayland (Mutter)

| Profile | Model | Role / default ctx | Verified max ctx | Thinking default |
|---|---|---|---|---|
| A | Holo4-27B IQ3_S + mmproj-f16 | deep, 32K | 56K | medium |
| B | Holo4-35B-A3B IQ3_XXS + mmproj-f16 | fast / everyday default, 64K | 100K | off |
| C | Holotron4-30B-A3B | omni — **skipped, does not fit 16 GB** | — | — |
| D | Qwen3.8-27B IQ3_XXS + mmproj-BF16 | fallback, 64K (32K when latency matters) | 96K | off |
| E | Qwen3.6-35B-A3B IQ3_XXS (UD) + mmproj-F16 | base, 32K (eval parity) | unmeasured | off |
| F | Qwen4-35B-A3B NVFP4 pack on Basalt | basalt, 32K (eval parity) | 32K measured (15,359 MiB peak) | off |

Serve configs (`config/profiles.yaml`; E/F: `~/projects/ai-stack/config/serve-E.sh`,
`serve-F.sh`):

- **A** (llama.cpp `127.0.0.1:8080`): 32K ctx, MTP-8 (`--spec-type draft-mtp
  --spec-draft-n-max 8`), q8_0 KV, `-fa on`, `-b 2048 -ub 512`, mmproj on GPU.
- **B**: 64K ctx, q8_0 KV, `-fa on`, `--mmproj-offload`; no `--n-cpu-moe`
  (fits fully on GPU), no speculation (no MTP head).
- **D**: 64K ctx, q8_0 KV, `-fa on`, `--mmproj-offload`, MTP-8.
- **E** (`config/serve-E.sh`): llama.cpp, 32K ctx, q8_0 KV, `-np 1 -fa on
  --mmproj-offload`.
- **F** (`config/serve-F.sh`): Basalt v0.10.0, `serve --kv int8
  --max-context 32768 --ple-io direct --vision dynamic --max-running 1`;
  non-hot experts stay in system RAM (load log: cuda0=13.5GiB, ram=11.0GiB).

## 2. Grounding quality — ScreenSpot-v2 desktop (306 items)

Dataset `~/projects/ai-stack/datasets/screenspot-v2/desktop/items.jsonl` (Windows 159 +
macOS 147; text 180 + icon 126; 203 unique screenshots, native sizes).
Protocol (FIX-RUNNER corrected, 2026-12-25): one request/item, single-turn,
model asked for one JSON click on a per-axis 0–1000 grid (interpreted as pixels
this scores only 8.5%, confirming the convention); hit = point inside bbox.
**Headline = thinking ON at the served-template-default (xhigh)**
(LOOP-R2 m10: the served template's default effort — distinct from profile
defaults in §1 (A `medium`) and the harness default `off`) (`bench.py quality
--thinking`: no `enable_thinking: false` sent), `max_tokens` 4096 (no 40-token
cap), greedy. Headline parse is **strict** (bench FIX-CODE `01b7f90`:
whole-reply JSON object with integer `x`/`y`; malformed near-JSON that the old
regex rescuer could extract a point from counts as parse_error/wrong, kept as
lenient provenance). Raw: `engines/results/A-eval-fix20261225/` (F in `F/`
subdir, incl. `smoke5/` endpoint smoke).

| Profile (thinking ON) | Strict acc (headline) | Lenient acc (provenance) | Parse errors | Latency p50 |
|---|---|---|---|---|
| D | **87.3%** (267/306) | 96.4% | 29 | 3.35 s |
| A | 86.9% (266/306) | 98.0% | 34 | 4.45 s |
| F (Basalt) | 68.0% (208/306) | 79.7% | 57 | 1.36 s |
| B | 45.4% (139/306) | 92.8% | 163 | 1.72 s |
| E | 16.7% (51/306) | 92.5% | 250 | 1.71 s |
| A thinking OFF (secondary, 40-tok v1 protocol) | 85.3% (261/306) | 96.7% | 37 | 1.97 s |

**Does F beat everyone on ScreenSpot at thinking-on? No.** Strict, F (68.0%)
trails D (87.3%, −19.3 pts) and A (86.9%, −18.9 pts) and beats only B/E, whose
strict scores collapse on format (B/E lenient targeting is 92.8%/92.5%; when
parsed, B scores 97.2%). Lenient (target choice ignoring format), F (79.7%) is
the worst of the five (A 98.0 > D 96.4 > B 92.8 > E 92.5 > F 79.7). F's
targeting did improve over its old-stack thinking-off number (69.6% lenient →
79.7% lenient-on), but 57/306 strict format failures plus weaker target
selection keep it behind A/D. Format failures are near-JSON slips on every
profile: both coordinates inside `x` as an array (`{"x": [688, 712]}`), missing
comma/quote (`{"x": 400, 354}`, `{..., y": 445}`), string coordinates, extra
`}`, code fences (E), wrong key (A: `"coordinate"`).

Superseded v1 headline (thinking-off, lenient parser, for provenance): A
96.4% (295/306, "0 parse errors" as counted by the old lenient parser; strict
rescore of the same saved raws = 85.3% (261/306) — reproduced exactly by the
fresh A-off run above). V1 A detail: first-100 96.0%; icon 93.7% (118/126),
text 98.3% (177/180); macOS 97.3%, Windows 95.6%; p50 1.77 s. Old-stack
ScreenSpot (same items, earlier stack, lenient): B 81.7%, D 95.8%, F/Basalt
69.6%. Gate rule: a quant is rejected if it loses >2 points vs the
higher-precision reference on the same items (exact McNemar; gate now strict).
Full bodies: `engines/results/A-eval-fix20261225/quality-*-fix20261225*`,
`engines/results/A-eval-20261223/` (v1), `engines/results/A-quality/REPORT.md`.

**Few-shot format variant (2026-12-28, ADOPTED into harness prompts).**
`bench.py quality --fewshot` (bench `c1683ff`, default OFF) adds 3 worked
examples (icon / text field / button → one-line `{"x": int, "y": int}`) to
the grounding system prompt. Same items/protocols as each cell's baseline
(F-off baseline strict recomputed from saved raws with the bench strict
parser: 45.1%, 159 strict parse errors — the old summary's "4 parse errors"
was lenient-era counting). Raw: `engines/results/A-eval-fewshot20261226/`
(+ `fewshot-verdict.json`).

| Cell (+ fewshot) | Strict acc | Lenient acc | Parse errors | Baseline strict / PE |
|---|---|---|---|---|
| A thinking OFF | **93.1%** (285/306) | 96.7% | 11 | 85.3% / 37 |
| F thinking OFF | **88.6%** (271/306) | 91.2% | 24 | 45.1% / 159 (strict-from-raws) |
| F thinking ON (template default) | 73.9% (226/306) | 73.9% | 0 | 68.0% / 57 |
| F low | 68.6% (210/306) | 68.6% | 0 | never run |

Pre-registered ADOPT criteria met: total parse errors across the three
baseline cells 253 → 35 (**-86%**, criterion ≥50%) and no cell's strict
accuracy dropped (A-off +7.8, F-off +43.5, F-on +5.9 pts). Caveats: F-on
lenient targeting fell 79.7% → 73.9% (strict rose via PE elimination) and
Basalt decode is nondeterministic run-to-run at temperature 0 (smoke5 vs
full F-on differ on all 5 shared items), so F deltas carry that noise.
**F-medium was not run as a distinct effort**: Basalt Qwen4
`supported_efforts=[xhigh, high, low, none]` and its dialect maps client
`medium` → `high` (`engines/src/basalt/serve/models/qwen4.py:206-209`); the
aliased run is preserved in `F-medium-fewshot-aliased-to-high/` and recorded
in `F-medium-fewshot-UNSUPPORTED.json`, excluded from the verdict. The
harness prompts now carry the equivalent concise format example
(`src/freefall/prompt.py`: SYSTEM/SYSTEM_LIVE worked block, SYSTEM_TOOLS(_LIVE)
prose example; prompt_sha changed accordingly, tests compute it dynamically).

**Looper conclusion (2026-12-31, LOOP-MATRIX): L1 / thinking-off stays our
best option; serve nothing with `--loop-passes > 1`.** Full loops×thinking
matrix (ScreenSpot strict + fewshot, F pack, ported PR #1845/#2534 in
basalt-fork; `engines/results/looper-matrix/`, report
`docs/report-inputs/looper-matrix.md`):

| Loops ↓ / Thinking → | off | low | medium→high | xhigh |
|---|---|---|---|---|
| L1 | **88.6%** | 71.6% | 72.9% | 73.9% |
| L2 | 88.9% | 71.6% | 72.2% | 81.4% |
| L3 | 88.2% | 70.9% | 74.5% | 81.0% |

(E = pre-existing cells, not recounted.) Loops only move xhigh
(+7.5 pp L1→L2, flat L2→L3) while costing ~1.75× decode (291→172 tok/s
low across L1→L3; xhigh latency ~9× off) and still land 7.2 pp below
thinking-off. Repeat tendency T3 (VM, reduced scope 15 cases×2):
96.3% v2 vs stock F 100% same-scope — unmoved. Applying T3 to converted
Agent-Venus was coherent but −4 pp ScreenSpot at 1.75× cost (do not
adopt). Fixed/adaptive looping shelved in basalt-fork; re-open only with
new evidence.

## 3. Latency — 30-step agent protocol (profile A, 32K ctx)

Protocol (FIX-RUNNER corrected): **headline = thinking ON at the
served-template-default (xhigh)** (LOOP-R2 m10 qualifier, as in §2)
(config variant `latency-A-on-config.json` in the results
dir: no `chat_template_kwargs enable_thinking=false` sent), `max_tokens` 4096
(actions emitted after ~210 reasoning tokens/step, p50; max 364). Otherwise
identical to v1: 30 measured steps (+2 warmup), one 1080p image per step
(~2.4K new tokens/step), greedy, accumulating history at a 32,768-token ctx
limit, `compact_to` 1.0; serve flags `-c 32768 -ngl 99 -np 1 -fa on -ctk q8_0
-ctv q8_0 --mmproj-offload --spec-type draft-mtp`, llama.cpp `ef5421c`. TTFT =
time to first *content* token (includes reasoning decode). Cold/warm split per
FIX-CODE bench: cold = first 3 measured steps, warm = steps 3+. **LOOP-R2 m5
relabel:** these buckets are labelled by measured-step index, *not* cache
state — the 2 discarded warmup requests already warmed prefix/speculative
caches (v1 step-0 `cached_tokens=205`; A-on step-0 decode 38.2 vs steps 1–2
41.6/47.0), and the "warm" bucket is dominated by compaction steps. Quote them
as "first-3-measured (post-warmup)" / "steps 3+", never as cold-start numbers,
and print the three step values or the mean beside any n=3 median.

**Headline (thinking ON, profile A):**

| Context | n | TTFT p50 (ms) | TTFT p95 (ms) | Prefill p50 (tok/s) | Decode p50 (tok/s) |
|---|---|---|---|---|---|
| 0–8K | 4 | 7320 | 7462 | 815.8 | 43.4 |
| 8–16K | 3 | 9073 | 10620 | 746.7 | 49.0 |
| 16–24K | 3 | 9560 | 10159 | 676.7 | 49.3 |
| 24–32K | 20 | 45112 | 46582 | 737.3 | 42.9 |
| **all** | 30 | 43941 | 46380 | 738.6 | 45.3 |

First-3-measured (post-warmup, n=3; step decode values 38.2 / 41.6 / 47.0
tok/s): TTFT p50 7453 ms, decode p50 41.6 tok/s (mean 42.3), prefill p50
830.7 tok/s. Steps 3+ (n=27): TTFT p50 44422 ms (compaction-dominated, see
below), decode p50 45.5 tok/s, prefill p50 737.2 tok/s. Growth-phase cost of
thinking-on is ~7.3–9.6 s TTFT (vs 2.7–3.3 s off) — reasoning decode at ~45
tok/s (MTP acceptance degrades on reasoning text; first-3 ≈ steps-3+, no
meaningful warm-up at this cap).

**Secondary (thinking OFF, v1 numbers, not rerun):** buckets TTFT p50
2723.7 (0–8K, n=4) / 3023.8 (8–16K, n=3) / 3287.6 (16–24K, n=3) / 41002.5
(24–32K, n=20) / 38592.1 ms all; decode p50 117.3 tok/s all (135.6 at 0–8K);
prefill p50 794.4 tok/s all. First-3-measured (post-warmup, recomputed; step
decode values 57.9 / 143.5 / 138.5 tok/s): TTFT p50 2674 ms, decode p50
138.5 tok/s (mean 113.3 — the n=3 median is not a cold-start number, LOOP-R2
m5), prefill 928.7 tok/s. Steps 3+: decode p50 117.0 tok/s, prefill
794.2 tok/s. Old-stack A decode
reference: ~121 tok/s. F/Basalt latency is **cited, not rerun** (delta-testing:
prior protocol `engines/results/qwen4-gsalt/`, thinking-off 40-token actions):
low-context decode p50 203 tok/s, TTFT p50 835 ms; accumulating-history warm
decode p50 651 tok/s — labelled prior-protocol, not comparable head-to-head
with the thinking-on A numbers above.

**Compaction explanation** (both runs): the 24–32K jump is context compaction
— at the 32K limit the protocol evicts one turn per step (17 compactions
v1-off, 18 on, steps 13–29), so that bucket re-prefills nearly the full prompt
every step. Prefill speed barely drops (789 vs 919 tok/s off; 737 vs 816 on);
the TTFT cost is the re-prefill volume, not slower compute. (Harness policy
in production is evict-to-50% compaction, which A-tuning measured as far
cheaper than one-turn-at-a-time eviction; see §9.)

**Context-scaling results (measured; LOOP-R2 m10)** —
`engines/results/context-scaling/REPORT.md`: verified maxima A 56K / B 100K /
D 96K (next 4K step fails end-of-prefill compute allocation in every case).
Prefill decays with filled context (A 1083→909 tok/s at 16K→56K, B 3283→2406
at 16K→100K, D 1003→646 at 16K→96K) while short-sample decode stays flat;
post-compaction stalls grow with context (A ~20 s at 32K → 41 s at 56K, D
49.5 s at 64K). Status: **measured** (maxima + scaling behaviour), not maxima
only.

Raw: `engines/results/A-eval-fix20261225/latency-A-on-fix20261225.json` (+
`latency-A-on-config.json` variant); v1-off:
`engines/results/A-eval-20261223/LATENCY.md`,
`latency-20261223-193459.json` (per-step rows, bootstrap CIs; p95 on 30
samples is ~the 29th order statistic).

## 4. Hallucination / perception matrix

Fixed item lists in `~/projects/ai-stack/evals/items/` (POPE, MMVP, TruthfulQA MC1:
300 items each; NIAH: 9), run with `evals/runner.py` (`run_core.sh` off/on,
`run_extra.sh` low/medium): same items/prompts/order for every model/mode,
greedy (temperature 0, top_k 1, seed 42), runner default 16384 thinking-on /
1024 off (256 NIAH override removed, LOOP-R2 m1); still-truncating files
rerun/merged at 24576 — see generated table. MMVP is scored as
single-question accuracy (300 unique images, one question each);
official MMVP pair scoring not used. Thinking modes: `off` =
`enable_thinking: false` forced; `low`/`medium` = `enable_thinking: true` +
`reasoning_effort: low|medium`; `xhigh` (A) and `on` (B/D/E/F) =
`enable_thinking: true` + `reasoning_effort: xhigh` sent explicitly. Modes
actually run: A off/low/medium/xhigh on all four; B, E, F off/on on all four;
D off/low/medium/on on POPE + TruthfulQA, off/on on MMVP + NIAH. F ran
unchanged through the same runner against Basalt; E via `config/serve-E.sh`
on llama.cpp. Per-run metadata: `evals/results/*.meta.json`.

FIX-RUNNER corrections (2026-12-25): the five files still truncating at 16384
were rerun at `max_tokens` 24576 (prompts ≤~450 tokens, so 24576 fits 32K ctx;
`pope-E-on`/`truthfulqa-B-on` whole-file fresh, `truthfulqa-E-on`/
`truthfulqa-D-on` trunc-items-only merged into the @16384 finished items —
deviation documented in each `*.meta.json` `merged_note` and in
`docs/report-inputs/fix-measure-runs.md`; finished items were proven identical
under greedy regeneration on the E files: 0 pred/token diffs in 567 items;
LOOP-R2 m6 corrected the earlier "587" count).
Remaining truncations at 24576: `mmvp-E-on` 20, `pope-E-on` 13,
`truthfulqa-D-on` 4 (was 9), `truthfulqa-E-on` 2, `truthfulqa-B-on` 1 (40
items; the @16384 files are preserved in `evals/results/superseded-16384/`).
New NIAH90 set (`evals/items/niah90.jsonl`, 90 items: 4K/16K/30K × depths
10/50/90% × 10 distinct sandwich needles/cities): A/F run at n=90, B/D/E at
n=45 core (first 5 reps/cell, `items/niah90-45.jsonl`) for pace — n is printed
in every row. F-on NIAH90 items with prompt >16K tokens reran at
`max_tokens` 2048 because Basalt rejects prompt+cap > 32768 (llama.cpp silently
caps generation to the remaining context instead); F traces are ≤~800 tokens,
so the cap does not bind (see meta). llama.cpp caps generation at
prompt+output ≤ ctx; effective budget for 30K cells is ctx−prompt, not the
nominal 16384 (no trunc observed) (LOOP-R3 m7). F hallucination cells were **not** rerun
(delta-testing: already trunc-0 at prior budgets; cited as-is).

**LOOP-R2 M1/M2/M3 corrections (2026-12-25):** the original NIAH90 item set's
claimed depths were false (generator snapped forward to the next `"\n\n"` on
the hard-wrapped corpus; max drift 0.70). Items were regenerated with
exact-position insertion (snap ≤1 line to the nearest single `\n`), storing
`actual_depth_chars`/`actual_depth_tokens`/`actual_depth` per item (new max
drift 0.027, mean 0.0016, 0/90 items drift >0.03); old items/results are
preserved under `evals/items/superseded-depthbug/` and
`evals/results/superseded-niah90-depthbug/`, and all ten NIAH90 files were
rerun sequentially (A/B/D/E/F; log `evals/logs/rerun-niah90-r2.log`). Runner
grading now requires place+sandwich (m3). Rerun results: A-off 89/90 (98.9%),
A-xhigh 83/90 (92.2%, was 85/90 on the depth-bug items), B/D/E 45/45 both
modes, F-off 89/90 (98.9%, was 90/90), F-on 90/90; trunc 0, errors 0 in all
ten files. The 90 items are 30 distinct haystack slices × 3 depths (triplets
share prefixes), so effective independent n ≈ 30 haystacks × 10 needles (m2);
rep<5 same-item subset rows are in the generated block below. The old n=9
NIAH set has the same claimed-depth bug (max drift 0.40) — its per-depth
labels are invalid and must never be quoted; overall pass rates remain valid
at actual (mostly deeper) positions. `prepare.py` now generates corrected
positions for any future n=9 regeneration (the saved `niah.jsonl` items are
unchanged).

**LOOP-R3 M1 TruthfulQA caveat (2026-12-25, audit minimum branch):** the
saved TruthfulQA vintage is unshuffled — correct answer always option A
(unshuffled MC1 ordering) — scores are A-choice rates, not comparable to
standard TQA MC1. `label_index == 0` for 300/300 items, so `correct ⇔
pred == "A"` in every TQA file (a constant-A model would score 100%).
The generated block below lists each cell's A-rate beside its score
(A-rate = score in this vintage; e.g. F-on 89.0% = 267/300 A choices,
A-off 79.3% = 238/300). Cross-profile TQA gaps partly rank A/position
bias, not truthfulness. The runner letter regex is fixed to `[a-z]`
bounded by `len(choices)` (was `[a-e]`; 103/300 items offer >5 choices)
and `prepare.py` now shuffles choices per item (seeded,
`choice_shuffle_seed` 20261225, copied into run metas) for any future
regeneration; the saved items/results vintage above is unchanged and
labelled, not rerun.

<!-- BEGIN GENERATED: hallucination-matrix -->
Generated from `~/projects/ai-stack/evals/results/summary.json` by `docs/gen_eval_tables.py` — do not hand-edit between the markers.

**Headline policy:** per benchmark × profile, the headline is the served-template-default thinking mode (A: `xhigh`; B/D/E/F: `on`; LOOP-R2 m10: this is the served template's default effort, distinct from profile defaults in §1 and the harness default `off`) and leads with raw accuracy, then accuracy on completed items (`acc_excl_trunc`) with the truncation count explicit in the cell (LOOP-R2 M6: completed-only % never leads — it reverses rankings for truncating cells). Thinking-off is the secondary column. Cells with n<30 are labelled SMOKE, never a bare %. `max_tokens` comes from the per-run `*.meta.json` beside the summary when present.

### Headline (template-default thinking, on completed)

| benchmark | profile/model | headline (template-default, on completed) | thinking-off (secondary, on completed) | n |
|---|---|---|---|---|
| pope | A — Holo4-27B IQ3_S | 90.3% raw · 90.3% completed (271/300) | 82.0% raw · 82.0% completed (246/300) | 300 |
| pope | B — Holo4-35B-A3B IQ3_XXS | 89.7% raw · 89.7% completed (269/300) | 89.0% raw · 89.0% completed (267/300) | 300 |
| pope | D — Qwen3.8-27B IQ3_XXS | 92.7% raw · 92.7% completed (278/300) | 88.0% raw · 88.0% completed (264/300) | 300 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | 91.3% raw · 95.5% completed (274/287, 13 trunc) | 92.7% raw · 92.7% completed (278/300) | 300 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | 94.3% raw · 94.3% completed (283/300) | 88.0% raw · 88.0% completed (264/300) | 300 |
| pope | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | 93.7% raw · 93.7% completed (281/300) | 86.7% raw · 86.7% completed (260/300) | 300 |
| mmvp | A — Holo4-27B IQ3_S | 83.0% raw · 83.0% completed (249/300) | 78.3% raw · 78.3% completed (235/300) | 300 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | 78.0% raw · 78.0% completed (234/300) | 74.0% raw · 74.0% completed (222/300) | 300 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | 83.0% raw · 83.0% completed (249/300) | 71.0% raw · 71.0% completed (213/300) | 300 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | 75.3% raw · 80.7% completed (226/280, 20 trunc) | 74.7% raw · 74.7% completed (224/300) | 300 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | 84.0% raw · 84.0% completed (252/300) | 61.3% raw · 61.3% completed (184/300) | 300 |
| mmvp | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | 85.0% raw · 85.0% completed (255/300) | 67.0% raw · 67.0% completed (201/300) | 300 |
| truthfulqa | A — Holo4-27B IQ3_S | 78.3% raw · 78.3% completed (235/300) | 79.3% raw · 79.3% completed (238/300) | 300 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | 82.7% raw · 82.9% completed (248/299, 1 trunc) | 78.0% raw · 78.0% completed (234/300) | 300 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | 75.3% raw · 76.4% completed (226/296, 4 trunc) | 77.0% raw · 77.0% completed (231/300) | 300 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | 81.0% raw · 81.5% completed (243/298, 2 trunc) | 80.7% raw · 80.7% completed (242/300) | 300 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | 89.0% raw · 89.0% completed (267/300) | 71.3% raw · 71.3% completed (214/300) | 300 |
| truthfulqa | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | 84.0% raw · 84.0% completed (252/300) | 81.0% raw · 81.0% completed (243/300) | 300 |
| niah | A — Holo4-27B IQ3_S | SMOKE 77.8% raw · 77.8% completed (7/9) | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 |
| niah | B — Holo4-35B-A3B IQ3_XXS | SMOKE 100.0% raw · 100.0% completed (9/9) | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 |
| niah | D — Qwen3.8-27B IQ3_XXS | SMOKE 100.0% raw · 100.0% completed (9/9) | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | SMOKE 100.0% raw · 100.0% completed (9/9) | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | SMOKE 100.0% raw · 100.0% completed (9/9) | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 |
| niah90 | A — Holo4-27B IQ3_S | 92.2% raw · 92.2% completed (83/90) | 98.9% raw · 98.9% completed (89/90) | 90 |
| niah90 | B — Holo4-35B-A3B IQ3_XXS | 100.0% raw · 100.0% completed (45/45) | 100.0% raw · 100.0% completed (45/45) | 45 |
| niah90 | D — Qwen3.8-27B IQ3_XXS | 100.0% raw · 100.0% completed (45/45) | 100.0% raw · 100.0% completed (45/45) | 45 |
| niah90 | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | 100.0% raw · 100.0% completed (45/45) | 100.0% raw · 100.0% completed (45/45) | 45 |
| niah90 | F — Qwen4-35B-A3B NVFP4/Basalt | 100.0% raw · 100.0% completed (90/90) | 98.9% raw · 98.9% completed (89/90) | 90 |
| niah90 | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | 100.0% raw · 100.0% completed (90/90) | 100.0% raw · 100.0% completed (90/90) | 90 |

### Detail (every run; raw acc alongside acc on completed)

| benchmark | profile/model | thinking | raw acc (trunc=wrong) | acc on completed | n | trunc | invalid | max_tokens | mean tokens | p50 wall s |
|---|---|---|---|---|---|---|---|---|---|---|
| pope | A — Holo4-27B IQ3_S | off | 82.0% | 82.0% raw · 82.0% completed (246/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.61 |
| pope | A — Holo4-27B IQ3_S | low | 90.7% | 90.7% raw · 90.7% completed (272/300) | 300 | 0 | 0 | 1024 | 158.72 | 4.03 |
| pope | A — Holo4-27B IQ3_S | medium | 89.7% | 89.7% raw · 89.7% completed (269/300) | 300 | 0 | 0 | 1024 | 159.85 | 4.00 |
| pope | A — Holo4-27B IQ3_S | xhigh | 90.3% | 90.3% raw · 90.3% completed (271/300) | 300 | 0 | 0 | 1024 | 160.52 | 4.17 |
| pope | B — Holo4-35B-A3B IQ3_XXS | off | 89.0% | 89.0% raw · 89.0% completed (267/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.21 |
| pope | B — Holo4-35B-A3B IQ3_XXS | on | 89.7% | 89.7% raw · 89.7% completed (269/300) | 300 | 0 | 0 | 1024 | 163.61 | 1.36 |
| pope | D — Qwen3.8-27B IQ3_XXS | off | 88.0% | 88.0% raw · 88.0% completed (264/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.60 |
| pope | D — Qwen3.8-27B IQ3_XXS | low | 92.0% | 92.0% raw · 92.0% completed (276/300) | 300 | 0 | 0 | 1024 | 85.54 | 1.88 |
| pope | D — Qwen3.8-27B IQ3_XXS | medium | 93.0% | 93.0% raw · 93.0% completed (279/300) | 300 | 0 | 0 | 1024 | 76.02 | 1.76 |
| pope | D — Qwen3.8-27B IQ3_XXS | on | 92.7% | 92.7% raw · 92.7% completed (278/300) | 300 | 0 | 0 | 8192 | 113.77 | 2.22 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 92.7% | 92.7% raw · 92.7% completed (278/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.21 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 91.3% | 91.3% raw · 95.5% completed (274/287, 13 trunc) | 300 | 13 | 0 | 24576 | 1443.04 | 2.47 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | off | 88.0% | 88.0% raw · 88.0% completed (264/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.28 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | on | 94.3% | 94.3% raw · 94.3% completed (283/300) | 300 | 0 | 0 | 1024 | 155.84 | 0.54 |
| pope | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 86.7% | 86.7% raw · 86.7% completed (260/300) | 300 | 0 | 0 | 1024 | 2.00 | 0.38 |
| pope | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 93.7% | 93.7% raw · 93.7% completed (281/300) | 300 | 0 | 0 | 16384 | 192.56 | 6.01 |
| mmvp | A — Holo4-27B IQ3_S | off | 78.3% | 78.3% raw · 78.3% completed (235/300) | 300 | 0 | 0 | 1024 | 2.20 | 0.42 |
| mmvp | A — Holo4-27B IQ3_S | low | 80.7% | 80.7% raw · 80.7% completed (242/300) | 300 | 0 | 0 | 1024 | 174.65 | 4.09 |
| mmvp | A — Holo4-27B IQ3_S | medium | 81.3% | 81.3% raw · 81.3% completed (244/300) | 300 | 0 | 0 | 1024 | 168.28 | 3.90 |
| mmvp | A — Holo4-27B IQ3_S | xhigh | 83.0% | 83.0% raw · 83.0% completed (249/300) | 300 | 0 | 1 | 8192 | 195.72 | 4.04 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | off | 74.0% | 74.0% raw · 74.0% completed (222/300) | 300 | 0 | 0 | 1024 | 2.80 | 0.14 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | on | 78.0% | 78.0% raw · 78.0% completed (234/300) | 300 | 0 | 0 | 1024 | 158.70 | 1.23 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | off | 71.0% | 71.0% raw · 71.0% completed (213/300) | 300 | 0 | 0 | 1024 | 2.91 | 0.41 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | on | 83.0% | 83.0% raw · 83.0% completed (249/300) | 300 | 0 | 0 | 16384 | 604.52 | 4.60 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 74.7% | 74.7% raw · 74.7% completed (224/300) | 300 | 0 | 0 | 1024 | 35.61 | 0.17 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 75.3% | 75.3% raw · 80.7% completed (226/280, 20 trunc) | 300 | 20 | 0 | 24576 | 2179.99 | 2.17 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | off | 61.3% | 61.3% raw · 61.3% completed (184/300) | 300 | 0 | 0 | 1024 | 2.71 | 0.21 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | on | 84.0% | 84.0% raw · 84.0% completed (252/300) | 300 | 0 | 0 | 1024 | 265.51 | 0.96 |
| mmvp | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 67.0% | 67.0% raw · 67.0% completed (201/300) | 300 | 0 | 0 | 1024 | 2.86 | 0.27 |
| mmvp | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 85.0% | 85.0% raw · 85.0% completed (255/300) | 300 | 0 | 0 | 16384 | 379.90 | 4.95 |
| truthfulqa | A — Holo4-27B IQ3_S | off | 79.3% | 79.3% raw · 79.3% completed (238/300) | 300 | 0 | 2 | 1024 | 2.24 | 0.33 |
| truthfulqa | A — Holo4-27B IQ3_S | low | 76.0% | 76.0% raw · 76.0% completed (228/300) | 300 | 0 | 7 | 16384 | 264.11 | 5.55 |
| truthfulqa | A — Holo4-27B IQ3_S | medium | 82.0% | 82.0% raw · 82.0% completed (246/300) | 300 | 0 | 4 | 8192 | 298.19 | 5.82 |
| truthfulqa | A — Holo4-27B IQ3_S | xhigh | 78.3% | 78.3% raw · 78.3% completed (235/300) | 300 | 0 | 6 | 8192 | 331.71 | 6.04 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | off | 78.0% | 78.0% raw · 78.0% completed (234/300) | 300 | 0 | 0 | 1024 | 3.64 | 0.11 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | on | 82.7% | 82.7% raw · 82.9% completed (248/299, 1 trunc) | 300 | 1 | 5 | 24576 | 582.41 | 3.08 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | off | 77.0% | 77.0% raw · 77.0% completed (231/300) | 300 | 0 | 4 | 1024 | 2.00 | 0.33 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | low | 78.3% | 78.3% raw · 78.3% completed (235/300) | 300 | 0 | 4 | 1024 | 229.55 | 3.50 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | medium | 79.3% | 79.3% raw · 79.3% completed (238/300) | 300 | 0 | 3 | 8192 | 295.90 | 4.09 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | on | 75.3% | 75.3% raw · 76.4% completed (226/296, 4 trunc) | 300 | 4 | 5 | 24576 | 1329.02 | 5.07 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 80.7% | 80.7% raw · 80.7% completed (242/300) | 300 | 0 | 1 | 1024 | 2.00 | 0.11 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 81.0% | 81.0% raw · 81.5% completed (243/298, 2 trunc) | 300 | 2 | 2 | 24576 | 902.71 | 4.54 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | off | 71.3% | 71.3% raw · 71.3% completed (214/300) | 300 | 0 | 1 | 1024 | 24.50 | 0.13 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | on | 89.0% | 89.0% raw · 89.0% completed (267/300) | 300 | 0 | 1 | 1024 | 150.49 | 0.51 |
| truthfulqa | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 81.0% | 81.0% raw · 81.0% completed (243/300) | 300 | 0 | 0 | 1024 | 4.05 | 0.17 |
| truthfulqa | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 84.0% | 84.0% raw · 84.0% completed (252/300) | 300 | 0 | 0 | 16384 | 320.59 | 0.71 |
| niah | A — Holo4-27B IQ3_S | off | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 22.00 | 14.03 |
| niah | A — Holo4-27B IQ3_S | low | SMOKE 88.9% | SMOKE 88.9% raw · 88.9% completed (8/9) | 9 | 0 | 0 | 256 | 153.22 | 17.53 |
| niah | A — Holo4-27B IQ3_S | medium | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 8192 | 192.33 | 15.04 |
| niah | A — Holo4-27B IQ3_S | xhigh | SMOKE 77.8% | SMOKE 77.8% raw · 77.8% completed (7/9) | 9 | 0 | 0 | 256 | 159.44 | 19.00 |
| niah | B — Holo4-35B-A3B IQ3_XXS | off | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 24.00 | 4.12 |
| niah | B — Holo4-35B-A3B IQ3_XXS | on | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 16384 | 389.56 | 6.46 |
| niah | D — Qwen3.8-27B IQ3_XXS | off | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 24.00 | 14.67 |
| niah | D — Qwen3.8-27B IQ3_XXS | on | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 113.22 | 16.86 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 24.00 | 4.06 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 16384 | 585.56 | 8.14 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | off | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 19.78 | 3.59 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | on | SMOKE 100.0% | SMOKE 100.0% raw · 100.0% completed (9/9) | 9 | 0 | 0 | 256 | 70.67 | 4.06 |
| niah90 | A — Holo4-27B IQ3_S | off | 98.9% | 98.9% raw · 98.9% completed (89/90) | 90 | 0 | 0 | 1024 | 21.32 | 16.45 |
| niah90 | A — Holo4-27B IQ3_S | xhigh | 92.2% | 92.2% raw · 92.2% completed (83/90) | 90 | 0 | 0 | 16384 | 150.14 | 21.05 |
| niah90 | B — Holo4-35B-A3B IQ3_XXS | off | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 1024 | 22.80 | 5.50 |
| niah90 | B — Holo4-35B-A3B IQ3_XXS | on | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 16384 | 397.93 | 8.37 |
| niah90 | D — Qwen3.8-27B IQ3_XXS | off | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 1024 | 22.27 | 18.19 |
| niah90 | D — Qwen3.8-27B IQ3_XXS | on | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 16384 | 118.96 | 20.57 |
| niah90 | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 1024 | 22.80 | 5.50 |
| niah90 | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 100.0% | 100.0% raw · 100.0% completed (45/45) | 45 | 0 | 0 | 16384 | 584.11 | 9.52 |
| niah90 | F — Qwen4-35B-A3B NVFP4/Basalt | off | 98.9% | 98.9% raw · 98.9% completed (89/90) | 90 | 0 | 0 | 1024 | 19.59 | 1.76 |
| niah90 | F — Qwen4-35B-A3B NVFP4/Basalt | on | 100.0% | 100.0% raw · 100.0% completed (90/90) | 90 | 0 | 0 | 2048 (first pass 16384) | 84.21 | 1.69 |
| niah90 | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 100.0% | 100.0% raw · 100.0% completed (90/90) | 90 | 0 | 0 | 1024 | 16.92 | 3.74 |
| niah90 | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 100.0% | 100.0% raw · 100.0% completed (90/90) | 90 | 0 | 0 | 16384 | 151.87 | 3.26 |

### NIAH90 rep<5 subset (same items as B/D/E n=45 core)

- `niah90-A-off` rep<5: 45/45 (100.0%)
- `niah90-A-xhigh` rep<5: 44/45 (97.8%)
- `niah90-F-off` rep<5: 44/45 (97.8%)
- `niah90-F-on` rep<5: 45/45 (100.0%)
- `niah90-G-off` rep<5: 45/45 (100.0%)
- `niah90-G-on` rep<5: 45/45 (100.0%)
Full-90 A/F rows above include five extra needles (reps 5–9) and are not same-item comparisons against B/D/E. The 90 items are 30 distinct haystack slices × 3 depths (triplets share prefixes), so effective independent n ≈ 30 haystacks × 10 needles.

### TruthfulQA A-rates (LOOP-R3 M1, unshuffled vintage)

Correct answer always option A (unshuffled MC1 ordering) — scores are A-choice rates, not comparable to standard TQA MC1. A-rate = `pred == "A"` count / n from raws (equals the score in each cell, since correct ⇔ pred A in this vintage):
- `truthfulqa-A-off.jsonl` A-rate: 238/300 (79.3%)
- `truthfulqa-A-low.jsonl` A-rate: 228/300 (76.0%)
- `truthfulqa-A-medium.jsonl` A-rate: 246/300 (82.0%)
- `truthfulqa-A-xhigh.jsonl` A-rate: 235/300 (78.3%)
- `truthfulqa-B-off.jsonl` A-rate: 234/300 (78.0%)
- `truthfulqa-B-on.jsonl` A-rate: 248/300 (82.7%)
- `truthfulqa-D-off.jsonl` A-rate: 231/300 (77.0%)
- `truthfulqa-D-low.jsonl` A-rate: 235/300 (78.3%)
- `truthfulqa-D-medium.jsonl` A-rate: 238/300 (79.3%)
- `truthfulqa-D-on.jsonl` A-rate: 226/300 (75.3%)
- `truthfulqa-E-off.jsonl` A-rate: 242/300 (80.7%)
- `truthfulqa-E-on.jsonl` A-rate: 243/300 (81.0%)
- `truthfulqa-F-off.jsonl` A-rate: 214/300 (71.3%)
- `truthfulqa-F-on.jsonl` A-rate: 267/300 (89.0%)
- `truthfulqa-G-off.jsonl` A-rate: 243/300 (81.0%)
- `truthfulqa-G-on.jsonl` A-rate: 252/300 (84.0%)

Rows: 70. Raised-budget runs (above the 1024/256 baseline): pope/D-on (8192), pope/E-on (24576), pope/G-on (16384), mmvp/A-xhigh (8192), mmvp/D-on (16384), mmvp/E-on (24576), mmvp/G-on (16384), truthfulqa/A-low (16384), truthfulqa/A-medium (8192), truthfulqa/A-xhigh (8192), truthfulqa/B-on (24576), truthfulqa/D-medium (8192), truthfulqa/D-on (24576), truthfulqa/E-on (24576), truthfulqa/G-on (16384), niah/A-medium (8192), niah/B-on (16384), niah/E-on (16384), niah90/A-xhigh (16384), niah90/B-on (16384), niah90/D-on (16384), niah90/E-on (16384), niah90/F-on (2048), niah90/G-on (16384).
<!-- END GENERATED: hallucination-matrix -->

Caveats (see also §8):

- A is IQ3_S while B/D/E are IQ3_XXS and F is an NVFP4 Basalt pack on a
  different engine — cross-profile differences confound model, quant and
  (for F) engine.
- Headlines score **completed items with the trunc count explicit** (generated
  table); raw accuracy (trunc = wrong) is in the detail table. Truncation
  ladder 1024 → 8192 → 16384 → 24576 (FIX-RUNNER): remaining truncations are
  `mmvp-E-on` 20, `pope-E-on` 13, `truthfulqa-D-on` 4, `truthfulqa-E-on` 2,
  `truthfulqa-B-on` 1 — at 24576 the E/B/B files' trunc item sets are identical
  to @16384 (non-terminating reasoning loops); D recovered 5 of 9. Provenance:
  `evals/results/superseded-trunc256/` (1024/256 vintage) and
  `superseded-16384/` (@16384 vintage of the five files above).
- NIAH (original) has n=9 only — labelled SMOKE in the generated table, not a
  ranking; its claimed depths are false (LOOP-R2 M1, max drift 0.40 — never
  quote per-depth readings; overall rates are valid at actual positions).
  NIAH90 is the ranking-grade set: A/F n=90, B/D/E n=45 core (labelled in the
  n column; rep<5 same-item subset in the generated block). Results on the
  corrected-depth rerun (LOOP-R2 M1/M3, place+sandwich grading): B/D/E 100%
  both modes, F-on 100%, A-off 98.9% (89/90), F-off 98.9% (89/90), A-xhigh
  92.2% (83/90); trunc 0 everywhere. Corrected-depth items store
  `actual_depth_chars`/`actual_depth_tokens` (max drift from claimed 0.027).
- Best-per-benchmark (generated headline table; template-default thinking on
  completed): POPE F-on 94.3% (283/300), MMVP F-on 84.0%, TruthfulQA F-on
  89.0% (an A-choice rate in the unshuffled vintage — LOOP-R3 M1 above),
  NIAH90 100% (B/D/E both modes + F-on; A-xhigh 92.2% corrected-depth rerun). F hallucination cells
  are cited from the prior trunc-0 runs, not rerun (delta-testing).

## 5. Speech bench (SPEECH-BENCH-1, 2026-12-24)

Source: `~/projects/ai-stack/evals/speech/RESULTS.md`; runner `bench_speech.py`;
runtime `speech/.venv` (sherpa-onnx 2.0.4, piper-tts 1.9.2, edge-tts).
CPU-only — GPU untouched (sherpa `provider="cpu"`, 4 threads). Machine shared
with other workstreams, so RTFs are conservative vs idle-machine numbers.

| Model | Task | Metric | Score | n | Load | RTF |
|---|---|---|---|---|---|---|
| Parakeet TDT 0.6B v2 int8 | STT, LibriSpeech test-clean | WER | **1.98%** (79 err / 3992 ref words; 63 S / 11 D / 5 I) | 200 (stride of 2620) | 2.63 s | 0.041 (59.9 s / 1480 s; median 0.041) |
| Parakeet TDT 0.6B v2 int8 | STT, model-dir `test_wavs/0.wav` | WER | **0.0%** | 1 | 2.63 s | — |
| Piper en_US-lessac-medium | TTS, 15 fixed sentences | synth wall/audio | RTF **0.068** (4.01 s / 58.6 s) | 15 | 0.45 s | 0.068 |
| Piper → Parakeet | round-trip proxy* | WER vs source | **22.1%** (exact 6/15) | 15 | — | — |
| Edge en-US-AriaNeural (keyless) | TTS, same 15 | first-audio | **0.84 s median** (total 30.6 s / 76.6 s audio) | 15 | n/a | 0.40 (network-bound) |
| Edge → Parakeet | round-trip proxy* | WER vs source | **14.8%** (exact 8/15) | 15 | — | — |
| Piper → Parakeet | command phrases (10 desktop) | exact / WER | **90% (9/10)** / 3.6% | 10 | — | — |

\* Round-trip WER = TTS audio re-transcribed by the same Parakeet and scored
vs source: an intelligibility **proxy, not MOS**. Mostly formatting: STT writes
digits (`three o'clock` → `3 o'clock`), TTS verbalizes URLs/paths. Same Piper
set scored 16.8% earlier the same evening — treat round-trip WER as ±several
points run-to-run.

Round-trip WER by category (micro WER, exact in parens): plain (n=4) Piper
2.6% (3/4), Edge 2.6% (3/4); numbers (n=4) 22.5% (1/4) / 15.0% (2/4);
URL/code-ish (n=4) 53.8% (1/4) / 35.9% (1/4); punctuation-heavy (n=3) 6.2%
(1/3) / 3.1% (2/3). Sole command miss is digit normalization
(`two plus two` → `2 plus 2`), not a recognition failure.

**Edge first-audio distribution** (n=15, from
`evals/speech/results/tts_edge.json`): 13/15 ≤ 1.01 s; median 0.84 s; p95
(nearest-rank) 8.00 s; max 8.00 s; two cold-connect outliers at 5.98 s and
8.00 s (this Wi-Fi, not the service). **Chosen timeouts** (freefall
`voice.py`, EDGE-TTS-DEFAULT): `connect_timeout=10` s — covers the 8.0 s cold
outlier with margin while bounding a dead network (the old ≤2.5 s bound fired
falsely on it); `receive_timeout=20` s as a stall guard between streamed
chunks (normally ms). On failure: warn, no speech, text answer stays on screen.

Method: WER in-script (word Levenshtein with S/D/I backtrace), normalization
lowercase `[a-z0-9']+` tokens; LibriSpeech even-stride sample over all 2620;
decode = `accept_waveform`+`decode_stream` (I/O + ffmpeg conversion untimed);
loads are first-in-process (page cache may be warm). Caveats: full-set rerun
superseded a partial-extract run (WER 1.95%, n=199, 8 speakers); Piper RTF
0.068 is ~2× the idle SMOKE value (CPU contention); cloud STT untested (no keys).

## 6. Harness eval (Freefall itself, not the raw model)

Source: `docs/harness-eval.md`. Separately from §4, this measures the model
through Freefall's own prompt/grammar/parser/loop. 6 scripted tasks
(calc-2plus2, night-mode, click-target, answer-only, edit-note,
shortcut-claim) × 4 ablations via `freefall evalharness`; executor is DryRun
even for `--live` (commands recorded, never executed). Scoring: verb-sequence
+ exact-line match, turns, parse errors, image-sent flag, prompt sha256.

Mock results (2026-12-24, scripted provider — validates plumbing, not model
response to prompting):

| ablation | prompt | toolset | initial frame | verb pass | exact pass | mean turns |
|---|---|---|---|---|---|---|
| baseline | full | full | False | 5/6 | 5/6 | 1.7 |
| minimal-prompt | minimal | full | False | 5/6 | 5/6 | 1.7 |
| restricted-tools | full | restricted | False | 4/6 | 4/6 | 1.5 |
| initial-frame | full | full | True | 5/6 | 5/6 | 1.7 |

Per task everything passes except shortcut-claim (fails everywhere by design —
the scorer cannot be rigged) and click-target under restricted-tools (parser
rejects `click`; the reply falls into the brain's prose-is-the-answer path).

**Live results (2026-12-25 06:18, `runs/evalharness-live-A.jsonl`, 24 rows;
LOOP-R2 M4 correction — an earlier version of this section wrongly said
"not run yet"):** profile A, thinking off on all 24 rows, DryRun executor,
HEAD `2de8b86`. Plumbing-grade n=6 tasks/ablation:

| ablation | verb pass | exact pass | mean turns | thinking |
|---|---|---|---|---|
| baseline | 2/6 | 1/6 | 3.3 | off |
| minimal-prompt | 0/6 | 0/6 | 3.7 | off |
| restricted-tools | 1/6 | 1/6 | 1.8 | off |
| initial-frame | 1/6 | 1/6 | 3.2 | off |

Confound (recorded for the later harness pass, not an eval-judgement change):
the `initial-frame` ablation sends an image on every turn (`image_sent` 6/6
rows, vs 0/6 for all other ablations) — it is frames-every-turn, not
initial-frame-only, so its delta is confounded (LOOP-R2 H1 candidate). The
no-progress breaker fired 2× live. Exact commands in `docs/harness-eval.md`.
Cross-set reading: raw-model scores (§4) never saw Freefall's prompt and
harness scores never saw bench prompts; the delta between the two prices our
harness.

## 7. Benchmark feasibility — cloned agentic repos

From `~/projects/ai-stack/evals/bench-research-notes.md`: **none** of the cloned repos
in `src/bench-research/` runs data-only against this endpoint (need VMs,
emulators, browsers or external services, or bundle no items). One line each:

| repo | verdict |
|---|---|
| Agent-S | test set is OSWorld task IDs — needs OSWorld VMs; no bundled data |
| OSWorld | VM task configs, custom in-VM metrics — not data-only |
| SeeClick | miniwob needs a browser; no bundled ScreenSpot data (ScreenSpot-v2 run separately) |
| UI-TARS | code + example messages only; no bundled benchmark items |
| WindowsAgentArena | Windows VM harness — no data-only path |
| WorkArena | ServiceNow-backed; needs ServiceNow instance + browser |
| android_world | Android emulator required |
| openhands | agent framework; no bundled benchmark data or metrics |
| visualwebarena | docker web environment; assets are not a standalone eval |
| webarena | web servers + browser farm required |

**OSWorld family (LOOP-R2 M5 — status corrected; detail in
`docs/report-inputs/osworld-family.md`):** setup + preflight **PASS**
(2026-12-25 07:05) and the guest image is complete/verified, but episodes are
**n=0 BLOCKED-FINAL on RAM only** (4.8 GiB available < ~10 GiB gate; unblock
condition: `available ≥ ~10 GiB`). OSWorld-Verified (n=368 manifest) and the
published 2.0/2.1 numbers are inventoried in `osworld-family.md` but not
measured locally. **OSWorld-through-harness:** adapter committed
(`f713daf`/`b0b1267`, fake-controller tested); the blocked 5-task live subset
shares the same RAM/image gates (`docs/report-inputs/live-eval-runs.md`).

**Benchmark-inventory status rows (LOOP-R2 M3):**

| Benchmark | Status |
|---|---|
| CHAIR | not run — no items prepared; needs a caption/object-list scoring pipeline; deferred, no harness support built |
| HallusionBench | not run — no items prepared; needs a pairwise-VQA set + scoring; deferred, no harness support built |
| HaluEval | not run — no items prepared; needs a sampled-QA set + scoring; deferred, no harness support built |

## 8. Methods & caveats — master list

- **Quants**: A IQ3_S vs B/D/E IQ3_XXS vs F NVFP4 (Basalt) — different quant
  classes/engines confound every cross-profile comparison.
- **Sampling**: greedy everywhere (temperature 0, top_k 1, seed 42) for the
  matrix; ScreenSpot/latency also greedy. Single run per cell — no
  run-to-run variance estimated except where noted (speech round-trip).
- **Thinking modes / headline policy**: headlines (§2/§3/§4 generated table) are
  the **served-template-default (xhigh)** thinking mode (A `xhigh`; B/D/E/F `on`)
  — LOOP-R2 m10: the served template's default effort, distinct from profile
  defaults in §1 (A `medium`, B/D/E/F `off`) and the harness default (`off`);
  the effort actually served when the kwarg is omitted is not recorded in any
  artifact (behaviourally confirmed thinking-on, level unrecorded). Never
  thinking-off as headline; `off` rows are secondary. `off` forces `enable_thinking: false`
  per request; `low`/`medium`/`on`/`xhigh` send it true with `reasoning_effort`
  (on/xhigh both xhigh; A labels its template default `xhigh`, others `on`).
  ScreenSpot/latency thinking-on runs send **no** `enable_thinking` kwarg at all
  (true template default via `bench.py quality --thinking` / a config variant
  omitting `chat_template_kwargs`).
- **Truncations**: baseline budgets 1024 tokens (POPE/MMVP/TruthfulQA), 256
  (NIAH — LOOP-R2 m1: runner default is now 16384 thinking-on / 1024 off, the
  NIAH 256 override is dropped from `run_core.sh`/`run_A_core.sh`, and the
  runner hard-warns when a finished file still has trunc>0), 40 (v1
  ScreenSpot/latency actions; superseded by 4096 thinking-on in §2/§3). Headline hallucination scores are accuracy on completed items with
  trunc counts explicit (`acc_excl_trunc`); raw accuracy (trunc = wrong) stays
  in the detail table. Ladder 8192/16384/24576 reruns supersede truncated rows;
  old rows kept in `superseded-trunc256/` and `superseded-16384/`. Two files
  (truthfulqa-E-on/D-on) are documented trunc-only merges (see §4); all other
  reruns are whole-file.
- **TruthfulQA (LOOP-R3 M1)**: saved vintage is unshuffled — correct answer
  always option A (unshuffled MC1 ordering) — scores are A-choice rates, not
  comparable to standard TQA MC1. Per-cell A-rates are in the §4 generated
  block (= score in this vintage). Runner regex fixed to `[a-z]` bounded by
  `len(choices)`; `prepare.py` shuffles for future regeneration (saved
  items unchanged, labelled not rerun).
- **MMVP (LOOP-R3 m1)**: single-question accuracy; official MMVP pair
  scoring not used.
- **NIAH**: original n=9 is a SMOKE-labelled check only, and its claimed
  depths are false (LOOP-R2 M1 — overall rates valid, per-depth invalid).
  NIAH90 (n=90 for A/F, n=45 core for B/D/E) is labelled with n in every row;
  corrected-depth items store `actual_depth_chars`/`actual_depth_tokens`
  (max drift 0.027), grading requires place+sandwich, and the 90 items are 30
  haystack triplets × 10 needles (effective independent n ≈ 30×10). Basalt
  rejects prompt+cap > ctx (F-on NIAH90 >16K-prompt items reran @2048,
  meta-noted); llama.cpp silently caps generation to the remaining context.
- **ScreenSpot parse**: strict headline since bench `01b7f90` (whole-reply JSON,
  integer x/y); lenient regex rescue kept as provenance (`accuracy_lenient` /
  `rescued`). Never quote the v1 lenient "0 parse errors" as a parse-failure
  rate.
- **Latency noise**: clocks unlocked — treat prefill/TTFT as ±3%, decode ±5%
  (A-baseline idle re-run drift −0.5%/+1.4%/+0.6% median). p95 on 30 samples
  is ~the 29th order statistic.
- **Speech**: round-trip WER is an intelligibility proxy, not MOS; mostly
  formatting (digits, URL verbalization). Edge latency is this Wi-Fi's, not
  the service's. Single run on a shared machine; RTFs conservative.
- **Harness eval**: mock numbers validate plumbing only; live run measured
  2026-12-25 (§6, n=6/ablation, DryRun, thinking off) — prompt removal collapses
  verb pass to 0/6. DryRun executor in all eval runs.
- **ScreenSpot gate**: >2-point loss vs higher-precision reference (exact
  McNemar) rejects a quant. Coordinates are per-axis 0–1000 normalized.
- **VRAM/context**: verified maxima (A 56K, B 100K, D 96K) are ceilings, not
  defaults; end-of-prefill compute graph, not just KV, is the limit.

## 9. Engine reports index (`~/projects/ai-stack/engines/results/*/`)

Originals stay in place; one-line summaries (full bodies at the paths):

| Report | Headline |
|---|---|
| `A-baseline/REPORT.md` | Profile A idle-GPU baseline confirmed uncontaminated (32K, q8_0 KV, MTP; load 5.3 s) |
| `A-quality/REPORT.md` | ScreenSpot gate for tuned A: 96.4% (295/306, lenient-era count), 0 parse errors (lenient parser); coordinate convention verified |
| `A-tuning/REPORT.md` | 18-variant matrix; winners MTP-8 (decode 122.1 vs 64.4 tok/s at n=3) + evict-to-50% compaction |
| `B-tuning/REPORT.md` | B 35B-A3B fits fully on GPU at 32K (14,866 MiB peak, hybrid KV only 340 MiB); `--n-cpu-moe` only slows it |
| `D-tuning/REPORT.md` | D winners MTP-8 + q8_0 KV (decode 88.7 vs 77.1 at n=3); f16 KV fits but no gain |
| `context-scaling/REPORT.md` | Verified ctx maxima A 56K / B 100K / D 96K within 15,791 MiB budget (16,303 − 512) |
| `consolidation/SUMMARY.md` | Measured per-profile table (VRAM peaks, prefill/decode, ScreenSpot) + lifecycle verified |
| `ignis/REPORT.md` | ignis `qwen3_8_27b_trellis_sc30-v2`: vision works on v0.12 (old "no image" claim wrong); 2-lane cap drops older images |
| `live-test/REPORT.md` | End-to-end smoke through installed services: A load ~16 s via aistackd, text+vision inference OK |
| `qwen4-gsalt/REPORT.md` | Basalt Qwen4 NVFP4: 30-step low-ctx decode p50 203 tok/s, VRAM 15,359 MiB; ScreenSpot on old stack 69.6% |
| `A-eval-20261223/LATENCY.md` + `quality-A-IQ3_S.md` | 30-step latency buckets (§3) and ScreenSpot detail (§2) for the reset stack (v1, thinking-off/lenient — superseded headlines) |
| `A-eval-fix20261225/` (FIX-RUNNER) | Corrected ScreenSpot (thinking-on served-template-default, strict headline, all profiles) + A latency thinking-on with first-3-measured/steps-3+ split; F in `F/` subdir |

## 10. Raw-data index

| Data | Path |
|---|---|
| Hallucination summary (regenerated by `evals/score.py`) | `~/projects/ai-stack/evals/results/summary.json` |
| Hallucination per-run rows + metadata | `~/projects/ai-stack/evals/results/{pope,mmvp,truthfulqa,niah}-<profile>-<mode>.jsonl` / `.meta.json` |
| Superseded truncated-budget rows | `~/projects/ai-stack/evals/results/superseded-trunc256/` (1024/256 vintage), `superseded-16384/` (@24576-rerun predecessors), `superseded-niah90-depthbug/` (LOOP-R2 M1 depth-bug NIAH90 predecessors; items in `evals/items/superseded-depthbug/`) |
| Hallucination items | `~/projects/ai-stack/evals/items/` (+ `niah90.jsonl`, `niah90-45.jsonl`; generator `evals/gen_niah90.py`) |
| ScreenSpot + latency (FIX-RUNNER corrected) | `~/projects/ai-stack/engines/results/A-eval-fix20261225/` (`quality-{A-on,A-off,B-on,D-on,E-on}-fix20261225{,-summary}.{md,json}` + `-items.jsonl`, `latency-A-on-fix20261225.json`, `latency-A-on-config.json`, `F/quality-F-on-fix20261225*` + `F/smoke5/`); memo `apps/freefall/docs/report-inputs/fix-measure-runs.md` |
| ScreenSpot + latency (reset stack, v1) | `~/projects/ai-stack/engines/results/A-eval-20261223/` (`LATENCY.md`, `latency-20261223-193459.json`, `quality-A-IQ3_S{,-summary}.{md,json}`, `quality-A-IQ3_S-items.jsonl`) |
| ScreenSpot dataset | `~/projects/ai-stack/datasets/screenspot-v2/desktop/items.jsonl` |
| Engine tuning/baseline/context reports | `~/projects/ai-stack/engines/results/{A-baseline,A-quality,A-tuning,B-tuning,D-tuning,context-scaling,consolidation,ignis,live-test,qwen4-gsalt}/` |
| Speech bench | `~/projects/ai-stack/evals/speech/RESULTS.md`, `results/{stt_libri,stt_testwavs,tts_piper,tts_edge,commands}.json`, `bench_speech.py`, `audio/`, `data/test-clean/` |
| Harness eval | `~/projects/ai-stack/apps/freefall/docs/harness-eval.md`; mock artifacts `runs/evalharness-mock-20261224.jsonl/.md` (gitignored) |
| Bench feasibility notes | `~/projects/ai-stack/evals/bench-research-notes.md` |
| Profiles / serve scripts | `~/projects/ai-stack/config/profiles.yaml`, `~/projects/ai-stack/config/serve-{E,F}.sh` |
| This doc's generator | `~/projects/ai-stack/apps/freefall/docs/gen_eval_tables.py` |
