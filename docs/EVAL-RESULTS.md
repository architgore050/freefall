# EVAL-RESULTS — full local eval results (extensive companion to README)

`README.md` §Evals keeps only the summary numbers. Everything detailed lives
here: full tables, protocols, caveats, provenance and raw-data paths. Original
report files are linked/summarized, never moved or deleted.

Regenerate the hallucination matrix after any `evals/results/summary.json`
update (one command, stdlib only):

```bash
cd ~/projects/ai-stack/apps/freefall && python3 docs/gen_eval_tables.py
```

> Status note (2026-12-25): raised-budget (8192/16384) reruns of truncated
> hallucination rows were in flight when this doc was written (HALLU-3); their
> `*.meta.json` files may already show the higher budgets while
> `summary.json` still holds the prior rows. Re-run the generator above once
> HALLU-3 regenerates `summary.json` — the table and raised-budget list update
> automatically. Treat `on`-mode scores with truncations as provisional until then.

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
Protocol: one request/item, single-turn, model asked for one JSON click on a
per-axis 0–1000 grid (interpreted as pixels this scores only 8.5%, confirming
the convention); hit = point inside bbox. Greedy, 40-token budget, thinking off.

| Profile | Accuracy | Latency / item | Notes |
|---|---|---|---|
| A | **96.4%** (295/306, 0 parse errors) | p50 1.77 s, p95 3.13 s (TTFT p50 1.42 s) | Old-stack A: 96.4%. **Thinking off** — the bench CLI default and `engines/bench/configs/llamacpp-A.json` send `enable_thinking: false`; the served template default is xhigh |

Detail (profile A): first-100 subset 96.0% (96/100); by type icon 93.7%
(118/126), text 98.3% (177/180); by source macOS 97.3% (143/147), Windows 95.6%
(152/159); latency p50 1771.6 ms / p95 3127.0 ms, TTFT p50 1418.6 ms, prefill
p50 809 tok/s (full table in `quality-A-IQ3_S.md`).

Old-stack ScreenSpot (same items, earlier stack): B 81.7% (250/306), D 95.8%
(293/306; 96.4% when parsed), F/Basalt 69.6%. Gate rule: a quant is rejected
if it loses >2 points vs the higher-precision reference on the same items
(exact McNemar). Full bodies: `engines/results/A-eval-20261223/`
(`quality-A-IQ3_S.md`, `-summary.json`, `-items.jsonl`) and
`engines/results/A-quality/REPORT.md`.

## 3. Latency — 30-step agent protocol (profile A, 32K ctx)

Protocol: 30 measured steps (+2 warmup), 40-token actions, one 1080p image per
step (~2.4K new tokens/step), greedy, thinking off, accumulating history at a
32,768-token ctx limit; serve flags `-c 32768 -ngl 99 -np 1 -fa on -ctk q8_0
-ctv q8_0 --mmproj-offload --spec-type draft-mtp`, llama.cpp `ef5421c`.

| Context | n | TTFT p50 (ms) | TTFT p95 (ms) | Prefill p50 (tok/s) | Decode p50 (tok/s) |
|---|---|---|---|---|---|
| 0–8K | 4 | 2723.7 | 2811.3 | 919.2 | 135.6 |
| 8–16K | 3 | 3023.8 | 3096.3 | 860.2 | 124.0 |
| 16–24K | 3 | 3287.6 | 3321.1 | 794.4 | 121.9 |
| 24–32K | 20 | 41002.5 | 43265.5 | 789.5 | 114.1 |
| **all** | 30 | 38592.1 | 42898.8 | 794.4 | 117.3 |

Headlines: TTFT p50 38.6 s all steps (2.7–3.3 s below 24K, 41.0 s at 24–32K),
TTFT p95 42.9 s, decode p50 117.3 tok/s, prefill p50 794.4 tok/s (919 at 0–8K,
789 at 24–32K). Old-stack A decode reference: ~121 tok/s.

**Compaction explanation**: the 24–32K jump is context compaction — at the
32K limit the protocol evicts one turn per step (17 compactions, steps
13–29, one turn each), so that bucket re-prefills nearly the full prompt
every step. Prefill speed barely drops (789 vs 919 tok/s); the TTFT cost is
the re-prefill volume, not slower compute. (Harness policy in production is
evict-to-50% compaction, which A-tuning measured as far cheaper than
one-turn-at-a-time eviction; see §9.)

Raw: `engines/results/A-eval-20261223/LATENCY.md`,
`latency-20261223-193459.json` (per-step rows, bootstrap CIs; p95 on 30
samples is ~the 29th order statistic).

## 4. Hallucination / perception matrix

Fixed item lists in `~/projects/ai-stack/evals/items/` (POPE, MMVP, TruthfulQA MC1:
300 items each; NIAH: 9), run with `evals/runner.py` (`run_core.sh` off/on,
`run_extra.sh` low/medium): same items/prompts/order for every model/mode,
greedy (temperature 0, top_k 1, seed 42), `max_tokens` 1024 (256 for NIAH,
raised in reruns — see generated table). Thinking modes: `off` =
`enable_thinking: false` forced; `low`/`medium` = `enable_thinking: true` +
`reasoning_effort: low|medium`; `xhigh` (A) and `on` (B/D/E/F) =
`enable_thinking: true` + `reasoning_effort: xhigh` sent explicitly. Modes
actually run: A off/low/medium/xhigh on all four; B, E, F off/on on all four;
D off/low/medium/on on POPE + TruthfulQA, off/on on MMVP + NIAH. F ran
unchanged through the same runner against Basalt; E via `config/serve-E.sh`
on llama.cpp. Per-run metadata: `evals/results/*.meta.json`.

<!-- BEGIN GENERATED: hallucination-matrix -->
Generated from `~/projects/ai-stack/evals/results/summary.json` by `docs/gen_eval_tables.py` — do not hand-edit between the markers. Score counts truncated/unparseable answers as wrong; `acc_excl_trunc` excludes truncated rows. `max_tokens` comes from the per-run `*.meta.json` beside the summary when present.

| benchmark | profile/model | thinking | score | n | trunc | invalid | acc excl. trunc | max_tokens | mean tokens | p50 wall s |
|---|---|---|---|---|---|---|---|---|---|---|
| pope | A — Holo4-27B IQ3_S | off | 82.0% | 300 | 0 | 0 | 82.0% | 1024 | 2.00 | 0.61 |
| pope | A — Holo4-27B IQ3_S | low | 90.7% | 300 | 0 | 0 | 90.7% | 1024 | 158.72 | 4.03 |
| pope | A — Holo4-27B IQ3_S | medium | 89.7% | 300 | 0 | 0 | 89.7% | 1024 | 159.85 | 4.00 |
| pope | A — Holo4-27B IQ3_S | xhigh | 90.3% | 300 | 0 | 0 | 90.3% | 1024 | 160.52 | 4.17 |
| pope | B — Holo4-35B-A3B IQ3_XXS | off | 89.0% | 300 | 0 | 0 | 89.0% | 1024 | 2.00 | 0.21 |
| pope | B — Holo4-35B-A3B IQ3_XXS | on | 89.7% | 300 | 0 | 0 | 89.7% | 1024 | 163.61 | 1.36 |
| pope | D — Qwen3.8-27B IQ3_XXS | off | 88.0% | 300 | 0 | 0 | 88.0% | 1024 | 2.00 | 0.60 |
| pope | D — Qwen3.8-27B IQ3_XXS | low | 92.0% | 300 | 0 | 0 | 92.0% | 1024 | 85.54 | 1.88 |
| pope | D — Qwen3.8-27B IQ3_XXS | medium | 93.0% | 300 | 0 | 0 | 93.0% | 1024 | 76.02 | 1.76 |
| pope | D — Qwen3.8-27B IQ3_XXS | on | 92.7% | 300 | 0 | 0 | 92.7% | 8192 | 113.77 | 2.22 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 92.7% | 300 | 0 | 0 | 92.7% | 1024 | 2.00 | 0.21 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 91.3% | 300 | 13 | 13 | 95.5% | 16384 | 1088.06 | 2.39 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | off | 88.0% | 300 | 0 | 0 | 88.0% | 1024 | 2.00 | 0.28 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | on | 94.3% | 300 | 0 | 0 | 94.3% | 1024 | 155.84 | 0.54 |
| mmvp | A — Holo4-27B IQ3_S | off | 78.3% | 300 | 0 | 0 | 78.3% | 1024 | 2.20 | 0.42 |
| mmvp | A — Holo4-27B IQ3_S | low | 80.7% | 300 | 0 | 0 | 80.7% | 1024 | 174.65 | 4.09 |
| mmvp | A — Holo4-27B IQ3_S | medium | 81.3% | 300 | 0 | 0 | 81.3% | 1024 | 168.28 | 3.90 |
| mmvp | A — Holo4-27B IQ3_S | xhigh | 83.0% | 300 | 0 | 1 | 83.0% | 8192 | 195.72 | 4.04 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | off | 74.0% | 300 | 0 | 0 | 74.0% | 1024 | 2.80 | 0.14 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | on | 78.0% | 300 | 0 | 0 | 78.0% | 1024 | 158.70 | 1.23 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | off | 71.0% | 300 | 0 | 0 | 71.0% | 1024 | 2.91 | 0.41 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | on | 83.0% | 300 | 0 | 0 | 83.0% | 16384 | 604.52 | 4.60 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 74.7% | 300 | 0 | 0 | 74.7% | 1024 | 35.61 | 0.17 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 75.3% | 300 | 20 | 20 | 80.7% | 16384 | 1633.86 | 2.18 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | off | 61.3% | 300 | 0 | 0 | 61.3% | 1024 | 2.71 | 0.21 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | on | 84.0% | 300 | 0 | 0 | 84.0% | 1024 | 265.51 | 0.96 |
| truthfulqa | A — Holo4-27B IQ3_S | off | 79.3% | 300 | 0 | 2 | 79.3% | 1024 | 2.24 | 0.33 |
| truthfulqa | A — Holo4-27B IQ3_S | low | 76.0% | 300 | 0 | 7 | 76.0% | 16384 | 264.11 | 5.55 |
| truthfulqa | A — Holo4-27B IQ3_S | medium | 82.0% | 300 | 0 | 4 | 82.0% | 8192 | 298.19 | 5.82 |
| truthfulqa | A — Holo4-27B IQ3_S | xhigh | 78.3% | 300 | 0 | 6 | 78.3% | 8192 | 331.71 | 6.04 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | off | 78.0% | 300 | 0 | 0 | 78.0% | 1024 | 3.64 | 0.11 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | on | 82.7% | 300 | 1 | 6 | 82.9% | 16384 | 555.10 | 3.12 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | off | 77.0% | 300 | 0 | 4 | 77.0% | 1024 | 2.00 | 0.33 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | low | 78.3% | 300 | 0 | 4 | 78.3% | 1024 | 229.55 | 3.50 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | medium | 79.3% | 300 | 0 | 3 | 79.3% | 8192 | 295.90 | 4.09 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | on | 74.3% | 300 | 9 | 13 | 76.6% | 16384 | 1331.70 | 5.07 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 80.7% | 300 | 0 | 1 | 80.7% | 1024 | 2.00 | 0.11 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 81.0% | 300 | 2 | 4 | 81.5% | 16384 | 848.10 | 4.54 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | off | 71.3% | 300 | 0 | 1 | 71.3% | 1024 | 24.50 | 0.13 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | on | 89.0% | 300 | 0 | 1 | 89.0% | 1024 | 150.49 | 0.51 |
| niah | A — Holo4-27B IQ3_S | off | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 22.00 | 14.03 |
| niah | A — Holo4-27B IQ3_S | low | 88.9% | 9 | 0 | 0 | 88.9% | 256 | 153.22 | 17.53 |
| niah | A — Holo4-27B IQ3_S | medium | 100.0% | 9 | 0 | 0 | 100.0% | 8192 | 192.33 | 15.04 |
| niah | A — Holo4-27B IQ3_S | xhigh | 77.8% | 9 | 0 | 0 | 77.8% | 256 | 159.44 | 19.00 |
| niah | B — Holo4-35B-A3B IQ3_XXS | off | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 24.00 | 4.12 |
| niah | B — Holo4-35B-A3B IQ3_XXS | on | 100.0% | 9 | 0 | 0 | 100.0% | 16384 | 389.56 | 6.46 |
| niah | D — Qwen3.8-27B IQ3_XXS | off | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 24.00 | 14.67 |
| niah | D — Qwen3.8-27B IQ3_XXS | on | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 113.22 | 16.86 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 24.00 | 4.06 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 100.0% | 9 | 0 | 0 | 100.0% | 16384 | 585.56 | 8.14 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | off | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 19.78 | 3.59 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | on | 100.0% | 9 | 0 | 0 | 100.0% | 256 | 70.67 | 4.06 |

Rows: 52. Raised-budget runs (above the 1024/256 baseline): pope/D-on (8192), pope/E-on (16384), mmvp/A-xhigh (8192), mmvp/D-on (16384), mmvp/E-on (16384), truthfulqa/A-low (16384), truthfulqa/A-medium (8192), truthfulqa/A-xhigh (8192), truthfulqa/B-on (16384), truthfulqa/D-medium (8192), truthfulqa/D-on (16384), truthfulqa/E-on (16384), niah/A-medium (8192), niah/B-on (16384), niah/E-on (16384).
<!-- END GENERATED: hallucination-matrix -->

Caveats (see also §8):

- A is IQ3_S while B/D/E are IQ3_XXS and F is an NVFP4 Basalt pack on a
  different engine — cross-profile differences confound model, quant and
  (for F) engine.
- Several `on`/`xhigh` rows truncate heavily at the token cap (counts in the
  `trunc` column); raised-budget reruns (8192/16384) replace those rows —
  provenance: the superseded 1024-cap rows are preserved in
  `evals/results/superseded-trunc256/`; regenerated rows supersede them in
  `summary.json`.
- NIAH has n=9 only — a smoke check, not a ranking (B/E `on` scored 0% there
  because all 9 answers hit the 256-token cap mid-reasoning in the baseline
  budget).
- Best-per-benchmark (from the generated table above; `off` unless noted):
  POPE F-on 94.3%, MMVP F-on 84.0%, TruthfulQA F-on 89.0%, NIAH 100% (several
  profiles/modes at n=9). Verify against the table after regeneration.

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
**Live results: not run yet** — blocked on GPU (HALLU-3); exact commands in
`docs/harness-eval.md`. Cross-set reading: raw-model scores (§4) never saw
Freefall's prompt and harness scores never saw bench prompts; the delta
between the two prices our harness.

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

## 8. Methods & caveats — master list

- **Quants**: A IQ3_S vs B/D/E IQ3_XXS vs F NVFP4 (Basalt) — different quant
  classes/engines confound every cross-profile comparison.
- **Sampling**: greedy everywhere (temperature 0, top_k 1, seed 42) for the
  matrix; ScreenSpot/latency also greedy. Single run per cell — no
  run-to-run variance estimated except where noted (speech round-trip).
- **Thinking modes**: `off` forces `enable_thinking: false` per request;
  `low`/`medium`/`on`/`xhigh` send it true with `reasoning_effort` (on/xhigh
  both xhigh; A labels its template default `xhigh`, others `on`). Served
  template defaults differ (A template default xhigh) — never rely on them.
- **Truncations**: baseline budgets 1024 tokens (POPE/MMVP/TruthfulQA), 256
  (NIAH), 40 (ScreenSpot/latency actions). Truncated/unparseable counts as
  wrong in headline scores; `acc_excl_trunc` shown alongside. Raised-budget
  (8192/16384) reruns supersede truncated rows; old rows kept in
  `superseded-trunc256/`.
- **NIAH n=9**: smoke check only, not a ranking.
- **Latency noise**: clocks unlocked — treat prefill/TTFT as ±3%, decode ±5%
  (A-baseline idle re-run drift −0.5%/+1.4%/+0.6% median). p95 on 30 samples
  is ~the 29th order statistic.
- **Speech**: round-trip WER is an intelligibility proxy, not MOS; mostly
  formatting (digits, URL verbalization). Edge latency is this Wi-Fi's, not
  the service's. Single run on a shared machine; RTFs conservative.
- **Harness eval**: mock numbers validate plumbing only; prompt/frame effects
  await the `--live` run. DryRun executor in all eval runs.
- **ScreenSpot gate**: >2-point loss vs higher-precision reference (exact
  McNemar) rejects a quant. Coordinates are per-axis 0–1000 normalized.
- **VRAM/context**: verified maxima (A 56K, B 100K, D 96K) are ceilings, not
  defaults; end-of-prefill compute graph, not just KV, is the limit.

## 9. Engine reports index (`~/projects/ai-stack/engines/results/*/`)

Originals stay in place; one-line summaries (full bodies at the paths):

| Report | Headline |
|---|---|
| `A-baseline/REPORT.md` | Profile A idle-GPU baseline confirmed uncontaminated (32K, q8_0 KV, MTP; load 5.3 s) |
| `A-quality/REPORT.md` | ScreenSpot gate for tuned A: 96.4% (295/306), 0 parse errors; coordinate convention verified |
| `A-tuning/REPORT.md` | 18-variant matrix; winners MTP-8 (decode 122.1 vs 64.4 tok/s at n=3) + evict-to-50% compaction |
| `B-tuning/REPORT.md` | B 35B-A3B fits fully on GPU at 32K (14,866 MiB peak, hybrid KV only 340 MiB); `--n-cpu-moe` only slows it |
| `D-tuning/REPORT.md` | D winners MTP-8 + q8_0 KV (decode 88.7 vs 77.1 at n=3); f16 KV fits but no gain |
| `context-scaling/REPORT.md` | Verified ctx maxima A 56K / B 100K / D 96K within 15,791 MiB budget (16,303 − 512) |
| `consolidation/SUMMARY.md` | Measured per-profile table (VRAM peaks, prefill/decode, ScreenSpot) + lifecycle verified |
| `ignis/REPORT.md` | ignis `qwen3_8_27b_trellis_sc30-v2`: vision works on v0.12 (old "no image" claim wrong); 2-lane cap drops older images |
| `live-test/REPORT.md` | End-to-end smoke through installed services: A load ~16 s via aistackd, text+vision inference OK |
| `qwen4-gsalt/REPORT.md` | Basalt Qwen4 NVFP4: 30-step low-ctx decode p50 203 tok/s, VRAM 15,359 MiB; ScreenSpot on old stack 69.6% |
| `A-eval-20261223/LATENCY.md` + `quality-A-IQ3_S.md` | 30-step latency buckets (§3) and ScreenSpot detail (§2) for the reset stack |

## 10. Raw-data index

| Data | Path |
|---|---|
| Hallucination summary (regenerated by `evals/score.py`) | `~/projects/ai-stack/evals/results/summary.json` |
| Hallucination per-run rows + metadata | `~/projects/ai-stack/evals/results/{pope,mmvp,truthfulqa,niah}-<profile>-<mode>.jsonl` / `.meta.json` |
| Superseded truncated-budget rows | `~/projects/ai-stack/evals/results/superseded-trunc256/` |
| Hallucination items | `~/projects/ai-stack/evals/items/` |
| ScreenSpot + latency (reset stack) | `~/projects/ai-stack/engines/results/A-eval-20261223/` (`LATENCY.md`, `latency-20261223-193459.json`, `quality-A-IQ3_S{,-summary}.{md,json}`, `quality-A-IQ3_S-items.jsonl`) |
| ScreenSpot dataset | `~/projects/ai-stack/datasets/screenspot-v2/desktop/items.jsonl` |
| Engine tuning/baseline/context reports | `~/projects/ai-stack/engines/results/{A-baseline,A-quality,A-tuning,B-tuning,D-tuning,context-scaling,consolidation,ignis,live-test,qwen4-gsalt}/` |
| Speech bench | `~/projects/ai-stack/evals/speech/RESULTS.md`, `results/{stt_libri,stt_testwavs,tts_piper,tts_edge,commands}.json`, `bench_speech.py`, `audio/`, `data/test-clean/` |
| Harness eval | `~/projects/ai-stack/apps/freefall/docs/harness-eval.md`; mock artifacts `runs/evalharness-mock-20261224.jsonl/.md` (gitignored) |
| Bench feasibility notes | `~/projects/ai-stack/evals/bench-research-notes.md` |
| Profiles / serve scripts | `~/projects/ai-stack/config/profiles.yaml`, `~/projects/ai-stack/config/serve-{E,F}.sh` |
| This doc's generator | `~/projects/ai-stack/apps/freefall/docs/gen_eval_tables.py` |
