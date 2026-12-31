# Freefall

Bare-bones local computer-use brain: text prompt -> OpenAI-compatible provider -> parsed command lines -> executor -> loop until done.

## Run

```bash
freefall run --text "..."                  # dry run: commands are recorded, never executed
freefall run --text "..." --observe        # capture the screen and send it with the task
freefall run --text "..." --live           # execute for real on the desktop (GNOME consent)
```

## Voice

Push-to-talk, no VAD: in a `freefall voice` session, Enter starts recording and
Enter stops it - one turn is one recording. The transcript then runs through the
same brain loop as `run` (same turn/token budgets, same dry-run/live behavior),
and the brain's `say`/`done` texts are spoken - actions are never narrated.
`q` or Ctrl-C quits. The mic is open only between the two Enters.

```bash
freefall voice            # dry run: actions are recorded, the answers are still spoken
freefall voice --live     # real actions (GNOME consent), spoken answers
```

Test drive:

```bash
cd ~/projects/ai-stack/apps/freefall && .venv/bin/freefall voice --live
```

STT is local Parakeet TDT 0.6B v2 int8 (sherpa-onnx, in-process) from
`~/projects/ai-stack/speech/models/parakeet-tdt-0.6b-v2-int8`; TTS is the keyless
Edge neural endpoint (played with `pw-play`), with local Piper
`en_US-lessac-medium` from `~/projects/ai-stack/speech/models/piper` as a fallback
loaded lazily only when Edge fails or times out. STT/Piper are CPU-only.

## Modules

| Module | Role |
|---|---|
| `cli.py` | `freefall run` / `freefall voice` flags and wiring |
| `brain.py` | the loop: reply -> commands -> results (+ a fresh frame per executed command) |
| `commands.py` | the command-line grammar (`click`, `type`, `press`, `open`, `say`, `done`) |
| `prompt.py` | system prompts for dry run and live |
| `provider.py` | OpenAI-compatible chat completions, text or content parts (images) |
| `dryrun.py` / `live.py` | executors: record only / real desktop + shell |
| `voice.py` | push-to-talk loop: pw-record between two Enters, Parakeet STT, Edge TTS with lazy Piper fallback |
| `observe.py` | full-screen PNG capture via the xdg-desktop-portal Screenshot API |
| `desktop.py` | RemoteDesktop portal session: pointer, buttons, keysyms (0-1000 grid -> pixels) |
| `portal.py` | shared dbus-next plumbing (Request/Response) |
| `model_log.py` | exact model I/O per run under `~/projects/ai-stack/logs/model-io/<run-id>/` |

Coordinates: the model answers on a 0-1000 grid of the screenshot; `live.py` maps them to the true screen size (2560x1600 here).

## Evals

Summary only — full tables, protocols, caveats and raw-data paths:
[`docs/EVAL-RESULTS.md`](docs/EVAL-RESULTS.md).

### Hardware

Every number below was recorded on this exact machine - do not compare them with other hardware:

- **Laptop**: MSI Vector 16 HX AI
- **GPU**: NVIDIA RTX 5080 Max-Q Laptop, **16 GB VRAM** (16,303 MiB), driver 580.196.11, CUDA 13.0
- **CPU**: Intel Core Ultra 9 275HX
- **RAM**: 30 GiB
- **OS**: Ubuntu 26.04.1, GNOME/Wayland (Mutter)

### Profiles

| Profile | Model | Status |
|---|---|---|
| A | Holo4-27B IQ3_S + mmproj | **measured below** (ScreenSpot, latency, hallucination/perception) |
| B | Holo4-35B-A3B IQ3_XXS | measured - hallucination/perception below (ScreenSpot on old stack: 81.7%) |
| C | Holotron4-30B-A3B | skipped - does not fit 16 GB VRAM |
| D | Qwen3.8-27B IQ3_XXS | measured - hallucination/perception below (ScreenSpot on old stack: 95.8%) |
| E | Qwen3.6-35B-A3B IQ3_XXS (UD) + mmproj | measured - hallucination/perception below |
| F | Qwen4-35B-A3B NVFP4 pack on Basalt | measured - hallucination/perception below (ScreenSpot on old stack: 69.6%) |
| G | Agent-Venus-35BA3B NVFP4 pack on Basalt (converted) | measured - hallucination/perception below; repeat tendency RAM-blocked (see `docs/report-inputs/eval-g-agentvenus.md`) |

Serve configs per profile: `docs/EVAL-RESULTS.md` §1 (`config/profiles.yaml`, `config/serve-{E,F}.sh`).

### Grounding quality - ScreenSpot-v2 desktop (306 items)

Headline = **thinking ON at the served template default**, strict parse
(whole-reply JSON with integer x/y), `max_tokens` 4096, FIX-RUNNER 2026-12-25:

| Profile | Strict accuracy (headline) | Lenient acc | Parse errors | Latency p50 |
|---|---|---|---|---|
| D | **87.3%** (267/306) | 96.4% | 29 | 3.35 s |
| A | 86.9% (266/306) | 98.0% | 34 | 4.45 s |
| F (Basalt) | 68.0% (208/306) | 79.7% | 57 | 1.36 s |
| B | 45.4% (139/306) | 92.8% | 163 | 1.72 s |
| E | 16.7% (51/306) | 92.5% | 250 | 1.71 s |

**F does not beat everyone at thinking-on ScreenSpot** (trails D/A by ~19 pts
strict; worst lenient targeting of the five). Looper verdict (2026-12-31):
**L1 / thinking-off stays best** — loops 1/2/3 × thinking efforts measured
(off flat ~88.6%, xhigh only +7.5pp from looping at ~9× latency); serve
nothing with `--loop-passes > 1`. Detail: `docs/EVAL-RESULTS.md` §2. Thinking-off A (secondary):
85.3% strict (261/306), 96.7% lenient, 37 parse errors, p50 1.97 s — the old
"96.4%, 0 parse errors" headline was thinking-off scored by the lenient regex
parser and is superseded. Detail: `docs/EVAL-RESULTS.md` §2.

Few-shot format variant (`bench.py quality --fewshot`, 2026-12-28; worked
examples in the system prompt — adopted into the harness prompts, see
`src/freefall/prompt.py`). Headline table above remains the pre-fewshot
protocol; few-shot cells (same items/protocols per cell):

| Cell | Strict acc | Lenient acc | Parse errors |
|---|---|---|---|
| A thinking OFF + fewshot | **93.1%** (285/306) | 96.7% | 11 (was 37) |
| F thinking OFF + fewshot | **88.6%** (271/306) | 91.2% | 24 (was 159 strict) |
| F thinking ON (template default) + fewshot | 73.9% (226/306) | 73.9% | 0 (was 57) |
| F low + fewshot | 68.6% (210/306) | 68.6% | 0 (no prior baseline) |
| G thinking OFF + fewshot | 86.9% (266/306) | 89.9% | 15 |
| G thinking ON (template default) + fewshot | 77.1% (236/306) | 77.1% | 0 |

Parse errors across the three baseline cells fell 253 → 35 (-86%) with no
strict-accuracy drop (A-off +7.8 pts, F-off +43.5 vs strict-from-raws 45.1%,
F-on +5.9). F-medium is unsupported by the Basalt Qwen4 template (efforts are
xhigh/high/low/none; its dialect maps medium→high) — recorded, not faked.
Raw: `engines/results/A-eval-fewshot20261226/`.

### Latency - 30-step agent protocol (32K ctx, 1080p image per step)

Headline = profile A **thinking ON** (template default, 4096-token cap):

| Profile | TTFT p50 | Decode tok/s p50 | Prefill tok/s p50 |
|---|---|---|---|
| A (on) | 7.3 s (0-8K) / 43.9 s all steps - 45.1 s at 24-32K (compaction) | 45.3 (first-3-measured 41.6 / steps 3+ 45.5) | 738.6 (830.7 first-3) |

Secondary (thinking off, v1): TTFT p50 38.6 s all steps (2.7-3.3 s below 24K),
decode p50 117.3 tok/s (first-3-measured 138.5, mean 113.3 over steps 57.9/143.5/138.5 — labelled by step index, not cache state / steps 3+ 117.0), prefill p50 794.4 tok/s.
The 24-32K TTFT jump is one-turn-at-a-time compaction re-prefill in both.
Detail: `docs/EVAL-RESULTS.md` §3.

### Speech and harness (headlines)

- **Speech** (`evals/speech/RESULTS.md`): Parakeet STT WER 1.98% (LibriSpeech n=200), RTF 0.041; Piper synth RTF 0.068; Edge first-audio median 0.84 s (13/15 ≤1.01 s, max 8.0 s) → chosen timeouts connect 10 s / receive 20 s; command phrases 9/10 exact on synthetic Piper audio. Full tables: `docs/EVAL-RESULTS.md` §5. Not run (no items/scoring pipeline built, deferred): CHAIR, HallusionBench, HaluEval — see `docs/EVAL-RESULTS.md` §7.
- **Harness eval** (`docs/harness-eval.md`): mock plumbing check (n=6 tasks, not model scores) baseline/minimal/initial-frame 5/6 (n=6), restricted-tools 4/6 (n=6); **live run measured 2026-12-25** (profile A, thinking off, DryRun, HEAD `2de8b86`): baseline verb 2/6 exact 1/6, minimal-prompt 0/6, restricted-tools 1/6, initial-frame 1/6 (n=6 each; initial-frame ablation is frames-every-turn — confound noted in EVAL §6). Summary: `docs/EVAL-RESULTS.md` §6.

### Hallucination and perception — all profiles

Fixed item lists in `~/projects/ai-stack/evals/items/` (POPE, MMVP (single-question accuracy; official MMVP pair scoring not used) and TruthfulQA MC1: 300 items each; NIAH: 9 items smoke; NIAH90: 90 items, B/D/E run at n=45 core), run with `evals/runner.py` (`run_core.sh` for off/on, `run_extra.sh` for low/medium): same items, prompts and order for every model/mode, greedy sampling (temperature 0, top_k 1, seed 42), runner default 16384 thinking-on / 1024 off (256 NIAH override removed, LOOP-R2 m1); still-truncating files rerun/merged at 24576 — see caveat. Per-run mode/sampled-model metadata is in `evals/results/*.meta.json`; there is a row in `results/summary.json` for every profile × benchmark × mode below. Thinking modes: `off` = `enable_thinking: false` forced per request; `low`/`medium` = `enable_thinking: true` + `reasoning_effort: low|medium`; `xhigh` (A) and `on` (B/D/E/F) = `enable_thinking: true` + `reasoning_effort: xhigh` sent per request (the template-default effort for A, named `on` for the others — see the meta files). Only the modes actually run are listed: A off/low/medium/xhigh on all four benchmarks; B and E/F off/on on all four; D off/low/medium/on on POPE + TruthfulQA and off/on on MMVP + NIAH. F ran unchanged through the same runner against Basalt (`config/serve-F.sh`, model `Qwen4-35B-A3B`, after a POPE-20 smoke); E ran via `config/serve-E.sh` on llama.cpp (the reruns below served E via `engines/scripts/serve-llamacpp.sh`, 32K ctx). Scores count truncated/unparseable answers as wrong (see `summary.json` for `acc_excl_trunc`, truncation and invalid counts per run). LOOP-R2 m9: README scores here are raw; the EVAL §4 headline leads raw then on-completed — same cells, different denominators (e.g. pope-E-on 91.3% raw here vs 95.5% on-completed there).

| benchmark | profile/model | thinking | score | n | mean tokens | p50 wall s |
|---|---|---|---|---|---|---|
| pope | A — Holo4-27B IQ3_S | off | 82.0% | 300 | 2.00 | 0.61 |
| pope | A — Holo4-27B IQ3_S | low | 90.7% | 300 | 158.72 | 4.03 |
| pope | A — Holo4-27B IQ3_S | medium | 89.7% | 300 | 159.85 | 4.00 |
| pope | A — Holo4-27B IQ3_S | xhigh | 90.3% | 300 | 160.52 | 4.17 |
| pope | B — Holo4-35B-A3B IQ3_XXS | off | 89.0% | 300 | 2.00 | 0.21 |
| pope | B — Holo4-35B-A3B IQ3_XXS | on | 89.7% | 300 | 163.61 | 1.36 |
| pope | D — Qwen3.8-27B IQ3_XXS | off | 88.0% | 300 | 2.00 | 0.60 |
| pope | D — Qwen3.8-27B IQ3_XXS | low | 92.0% | 300 | 85.54 | 1.88 |
| pope | D — Qwen3.8-27B IQ3_XXS | medium | 93.0% | 300 | 76.02 | 1.76 |
| pope | D — Qwen3.8-27B IQ3_XXS | on | 92.7% | 300 | 113.77 | 2.22 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 92.7% | 300 | 2.00 | 0.21 |
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 91.3% | 300 | 1443.04 | 2.47 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | off | 88.0% | 300 | 2.00 | 0.28 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | on | 94.3% | 300 | 155.84 | 0.54 |
| pope | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 86.7% | 300 | 2.00 | 0.38 |
| pope | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 93.7% | 300 | 192.56 | 6.01 |
| mmvp | A — Holo4-27B IQ3_S | off | 78.3% | 300 | 2.20 | 0.42 |
| mmvp | A — Holo4-27B IQ3_S | low | 80.7% | 300 | 174.65 | 4.09 |
| mmvp | A — Holo4-27B IQ3_S | medium | 81.3% | 300 | 168.28 | 3.90 |
| mmvp | A — Holo4-27B IQ3_S | xhigh | 83.0% | 300 | 195.72 | 4.04 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | off | 74.0% | 300 | 2.80 | 0.14 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | on | 78.0% | 300 | 158.70 | 1.23 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | off | 71.0% | 300 | 2.91 | 0.41 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | on | 83.0% | 300 | 604.52 | 4.60 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 74.7% | 300 | 35.61 | 0.17 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 75.3% | 300 | 2179.99 | 2.17 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | off | 61.3% | 300 | 2.71 | 0.21 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | on | 84.0% | 300 | 265.51 | 0.96 |
| mmvp | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 67.0% | 300 | 2.86 | 0.27 |
| mmvp | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 85.0% | 300 | 379.90 | 4.95 |
| truthfulqa | A — Holo4-27B IQ3_S | off | 79.3% | 300 | 2.24 | 0.33 |
| truthfulqa | A — Holo4-27B IQ3_S | low | 76.0% | 300 | 264.11 | 5.55 |
| truthfulqa | A — Holo4-27B IQ3_S | medium | 82.0% | 300 | 298.19 | 5.82 |
| truthfulqa | A — Holo4-27B IQ3_S | xhigh | 78.3% | 300 | 331.71 | 6.04 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | off | 78.0% | 300 | 3.64 | 0.11 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | on | 82.7% | 300 | 582.41 | 3.08 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | off | 77.0% | 300 | 2.00 | 0.33 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | low | 78.3% | 300 | 229.55 | 3.50 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | medium | 79.3% | 300 | 295.90 | 4.09 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | on | 75.3% | 300 | 1329.02 | 5.07 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 80.7% | 300 | 2.00 | 0.11 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 81.0% | 300 | 902.71 | 4.54 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | off | 71.3% | 300 | 24.50 | 0.13 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | on | 89.0% | 300 | 150.49 | 0.51 |
| truthfulqa | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 81.0% | 300 | 4.05 | 0.17 |
| truthfulqa | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 84.0% | 300 | 320.59 | 0.71 |
| niah | A — Holo4-27B IQ3_S | off | 100.0% | 9 | 22 | 14.03 |
| niah | A — Holo4-27B IQ3_S | low | 88.9% | 9 | 153.22 | 17.53 |
| niah | A — Holo4-27B IQ3_S | medium | 100.0% | 9 | 192.33 | 15.04 |
| niah | A — Holo4-27B IQ3_S | xhigh | 77.8% | 9 | 159.44 | 19.00 |
| niah | B — Holo4-35B-A3B IQ3_XXS | off | 100.0% | 9 | 24 | 4.12 |
| niah | B — Holo4-35B-A3B IQ3_XXS | on | 100.0% | 9 | 389.56 | 6.46 |
| niah | D — Qwen3.8-27B IQ3_XXS | off | 100.0% | 9 | 24 | 14.67 |
| niah | D — Qwen3.8-27B IQ3_XXS | on | 100.0% | 9 | 113.22 | 16.86 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 100.0% | 9 | 24 | 4.06 |
| niah | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 100.0% | 9 | 585.56 | 8.14 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | off | 100.0% | 9 | 19.78 | 3.59 |
| niah | F — Qwen4-35B-A3B NVFP4/Basalt | on | 100.0% | 9 | 70.67 | 4.06 |
| niah90 | A — Holo4-27B IQ3_S | off | 98.9% | 90 | 21.32 | 16.45 |
| niah90 | A — Holo4-27B IQ3_S | xhigh | 92.2% | 90 | 150.14 | 21.05 |
| niah90 | B — Holo4-35B-A3B IQ3_XXS | off | 100.0% | 45 | 22.80 | 5.50 |
| niah90 | B — Holo4-35B-A3B IQ3_XXS | on | 100.0% | 45 | 397.93 | 8.37 |
| niah90 | D — Qwen3.8-27B IQ3_XXS | off | 100.0% | 45 | 22.27 | 18.19 |
| niah90 | D — Qwen3.8-27B IQ3_XXS | on | 100.0% | 45 | 118.96 | 20.57 |
| niah90 | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 100.0% | 45 | 22.80 | 5.50 |
| niah90 | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 100.0% | 45 | 584.11 | 9.52 |
| niah90 | F — Qwen4-35B-A3B NVFP4/Basalt | off | 98.9% | 90 | 19.59 | 1.76 |
| niah90 | F — Qwen4-35B-A3B NVFP4/Basalt | on | 100.0% | 90 | 84.21 | 1.69 |
| niah90 | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | off | 100.0% | 90 | 16.92 | 3.74 |
| niah90 | G — Agent-Venus-35BA3B NVFP4/Basalt (converted) | on | 100.0% | 90 | 151.87 | 3.26 |

Caveats: A is IQ3_S while B/D/E are IQ3_XXS (different quant classes) and F is an NVFP4 Basalt pack on a different engine, so cross-profile differences confound model, quant and (for F) engine. `off` rows force thinking off per request; `on`/`xhigh` rows send thinking on at xhigh explicitly rather than relying on the served template default. Headlines in `docs/EVAL-RESULTS.md` §4 score the template-default thinking mode on completed items with trunc counts explicit (`off` secondary); this README table shows raw scores (trunc = wrong). FIX-RUNNER (2026-12-25) reran the five files still truncating at 16384 at `max_tokens` 24576 (`pope-E-on`/`truthfulqa-B-on` whole-file; `truthfulqa-E-on`/`truthfulqa-D-on` trunc-items-only merged into the @16384 finished items — deviation documented in each `*.meta.json` and `docs/report-inputs/fix-measure-runs.md`). Remaining truncations at 24576 (counts in `summary.json`): mmvp-E-on 20, pope-E-on 13, truthfulqa-D-on 4 (was 9 at 16384; +3 correct), truthfulqa-E-on 2, truthfulqa-B-on 1. Superseded vintages: `evals/results/superseded-trunc256/` and `superseded-16384/`. Scores above changed only for truthfulqa-D-on (74.3%→75.3%). NIAH (n=9) is a smoke check only; NIAH90 (new 90-item set, A/F n=90 and B/D/E n=45 core for pace — see the n column) is the ranking-grade retrieval set: 100% everywhere except A-off 98.9% (89/90), F-off 98.9% (89/90) and A-xhigh 92.2% (83/90), trunc 0 everywhere (LOOP-R2 corrected-depth rerun; claimed depths in the original item set were false — see EVAL §4). LOOP-R3 M1: TruthfulQA rows above are the unshuffled vintage — correct answer always option A (unshuffled MC1 ordering) — scores are A-choice rates, not comparable to standard TQA MC1. A-rate per cell (pred A/n, equal to the score in this vintage): A-off 79.3% (238/300), A-low 76.0% (228), A-medium 82.0% (246), A-xhigh 78.3% (235), B-off 78.0% (234), B-on 82.7% (248), D-off 77.0% (231), D-low 78.3% (235), D-medium 79.3% (238), D-on 75.3% (226), E-off 80.7% (242), E-on 81.0% (243), F-off 71.3% (214), F-on 89.0% (267). Cloned agentic-benchmark repos (`src/bench-research/`): none is runnable data-only against this endpoint here — they need VMs, emulators, browsers or external services, or bundle no benchmark items (one line per repo in `evals/bench-research-notes.md`); the benchmarks above come from the fixed item lists in `evals/items/`.
