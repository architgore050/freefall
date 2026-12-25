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

Serve configs per profile: `docs/EVAL-RESULTS.md` §1 (`config/profiles.yaml`, `config/serve-{E,F}.sh`).

### Grounding quality - ScreenSpot-v2 desktop (306 items)

| Profile | Accuracy | Latency / item |
|---|---|---|
| A | **96.4%** (295/306, 0 parse errors) | p50 1.77 s, p95 3.13 s (TTFT p50 1.42 s) |

Thinking off (per-request `enable_thinking: false`); old-stack A also 96.4%, B 81.7%, D 95.8%. Detail: `docs/EVAL-RESULTS.md` §2.

### Latency - 30-step agent protocol (32K ctx, 40-token actions, 1080p image per step)

| Profile | TTFT p50 | Decode tok/s p50 | Prefill tok/s p50 |
|---|---|---|---|
| A | 38.6 s all steps - 2.7-3.3 s below 24K, 41.0 s at 24-32K | 117.3 | 794.4 (919 at 0-8K, 789 at 24-32K) |

TTFT p95 42.9 s; the 24-32K TTFT jump is one-turn-at-a-time compaction re-prefill. Per-bucket rows and raw JSON: `docs/EVAL-RESULTS.md` §3.

### Speech and harness (headlines)

- **Speech** (`evals/speech/RESULTS.md`): Parakeet STT WER 1.98% (LibriSpeech n=200), RTF 0.041; Piper synth RTF 0.068; Edge first-audio median 0.84 s (13/15 ≤1.01 s, max 8.0 s) → chosen timeouts connect 10 s / receive 20 s; command phrases 9/10 exact. Full tables: `docs/EVAL-RESULTS.md` §5.
- **Harness eval** (`docs/harness-eval.md`): mock plumbing check (n=6 tasks, not model scores) baseline/minimal/initial-frame 5/6 (n=6), restricted-tools 4/6 (n=6); live run pending GPU. Summary: `docs/EVAL-RESULTS.md` §6.

### Hallucination and perception — all profiles

Fixed item lists in `~/projects/ai-stack/evals/items/` (POPE, MMVP and TruthfulQA MC1: 300 items each; NIAH: 9 items), run with `evals/runner.py` (`run_core.sh` for off/on, `run_extra.sh` for low/medium): same items, prompts and order for every model/mode, greedy sampling (temperature 0, top_k 1, seed 42), `max_tokens` 1024 (256 for NIAH). Per-run mode/sampled-model metadata is in `evals/results/*.meta.json`; there is a row in `results/summary.json` for every profile × benchmark × mode below. Thinking modes: `off` = `enable_thinking: false` forced per request; `low`/`medium` = `enable_thinking: true` + `reasoning_effort: low|medium`; `xhigh` (A) and `on` (B/D/E/F) = `enable_thinking: true` + `reasoning_effort: xhigh` sent per request (the template-default effort for A, named `on` for the others — see the meta files). Only the modes actually run are listed: A off/low/medium/xhigh on all four benchmarks; B and E/F off/on on all four; D off/low/medium/on on POPE + TruthfulQA and off/on on MMVP + NIAH. F ran unchanged through the same runner against Basalt (`config/serve-F.sh`, model `Qwen4-35B-A3B`, after a POPE-20 smoke); E ran via `config/serve-E.sh` on llama.cpp (the reruns below served E via `engines/scripts/serve-llamacpp.sh`, 32K ctx). Scores count truncated/unparseable answers as wrong (see `summary.json` for `acc_excl_trunc`, truncation and invalid counts per run).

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
| pope | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 91.3% | 300 | 1088.06 | 2.39 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | off | 88.0% | 300 | 2.00 | 0.28 |
| pope | F — Qwen4-35B-A3B NVFP4/Basalt | on | 94.3% | 300 | 155.84 | 0.54 |
| mmvp | A — Holo4-27B IQ3_S | off | 78.3% | 300 | 2.20 | 0.42 |
| mmvp | A — Holo4-27B IQ3_S | low | 80.7% | 300 | 174.65 | 4.09 |
| mmvp | A — Holo4-27B IQ3_S | medium | 81.3% | 300 | 168.28 | 3.90 |
| mmvp | A — Holo4-27B IQ3_S | xhigh | 83.0% | 300 | 195.72 | 4.04 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | off | 74.0% | 300 | 2.80 | 0.14 |
| mmvp | B — Holo4-35B-A3B IQ3_XXS | on | 78.0% | 300 | 158.70 | 1.23 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | off | 71.0% | 300 | 2.91 | 0.41 |
| mmvp | D — Qwen3.8-27B IQ3_XXS | on | 83.0% | 300 | 604.52 | 4.60 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 74.7% | 300 | 35.61 | 0.17 |
| mmvp | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 75.3% | 300 | 1633.86 | 2.18 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | off | 61.3% | 300 | 2.71 | 0.21 |
| mmvp | F — Qwen4-35B-A3B NVFP4/Basalt | on | 84.0% | 300 | 265.51 | 0.96 |
| truthfulqa | A — Holo4-27B IQ3_S | off | 79.3% | 300 | 2.24 | 0.33 |
| truthfulqa | A — Holo4-27B IQ3_S | low | 76.0% | 300 | 264.11 | 5.55 |
| truthfulqa | A — Holo4-27B IQ3_S | medium | 82.0% | 300 | 298.19 | 5.82 |
| truthfulqa | A — Holo4-27B IQ3_S | xhigh | 78.3% | 300 | 331.71 | 6.04 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | off | 78.0% | 300 | 3.64 | 0.11 |
| truthfulqa | B — Holo4-35B-A3B IQ3_XXS | on | 82.7% | 300 | 555.10 | 3.12 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | off | 77.0% | 300 | 2.00 | 0.33 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | low | 78.3% | 300 | 229.55 | 3.50 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | medium | 79.3% | 300 | 295.90 | 4.09 |
| truthfulqa | D — Qwen3.8-27B IQ3_XXS | on | 74.3% | 300 | 1331.70 | 5.07 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | off | 80.7% | 300 | 2.00 | 0.11 |
| truthfulqa | E — Qwen3.6-35B-A3B IQ3_XXS (UD) | on | 81.0% | 300 | 848.10 | 4.54 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | off | 71.3% | 300 | 24.50 | 0.13 |
| truthfulqa | F — Qwen4-35B-A3B NVFP4/Basalt | on | 89.0% | 300 | 150.49 | 0.51 |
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

Caveats: A is IQ3_S while B/D/E are IQ3_XXS (different quant classes) and F is an NVFP4 Basalt pack on a different engine, so cross-profile differences confound model, quant and (for F) engine. `off` rows force thinking off per request; `on`/`xhigh` rows send thinking on at xhigh explicitly rather than relying on the served template default. Thinking-mode reruns used a raised thinking budget (max_tokens 16384 for the uniform reruns; files already trunc-0 at 8192 were kept from the first pass at 8192, above the benchmark runner's default cap which truncated reasoning and scored answers as wrong); superseded truncated runs are in evals/results/superseded-trunc256/. Across the 3627 rerun items, observed max completion was 16384 tokens (15749 among items that finished; 45 items hit the 16384 cap), so the recommended standard thinking budget is 16384 (next multiple of 2048 above 15749); 256 / 77 / 53 / 45 of those items would have truncated at 1024 / 4096 / 8192 / 16384 respectively. Five rerun rows still truncate at 16384 and are kept as-is (counts in `summary.json`): pope-E-on 13, mmvp-E-on 20, truthfulqa-D-on 9, truthfulqa-E-on 2, truthfulqa-B-on 1. NIAH has n=9 only — treat it as a smoke check, not a ranking (B/E `on` scored 0% there in the superseded runs because all 9 answers hit the 256-token cap mid-reasoning; both are 100% after the rerun). Cloned agentic-benchmark repos (`src/bench-research/`): none is runnable data-only against this endpoint here — they need VMs, emulators, browsers or external services, or bundle no benchmark items (one line per repo in `evals/bench-research-notes.md`); the benchmarks above come from the fixed item lists in `evals/items/`.
