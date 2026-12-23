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
cd ~/ai-stack/apps/freefall && .venv/bin/freefall voice --live
```

STT is local Parakeet TDT 0.6B v2 int8 (sherpa-onnx, in-process) from
`~/ai-stack/speech/models/parakeet-tdt-0.6b-v2-int8`; TTS is local Piper
`en_US-lessac-medium` from `~/ai-stack/speech/models/piper`, played with
`pw-play`. Both are CPU-only, no cloud calls.

## Modules

| Module | Role |
|---|---|
| `cli.py` | `freefall run` / `freefall voice` flags and wiring |
| `brain.py` | the loop: reply -> commands -> results (+ a fresh frame per executed command) |
| `commands.py` | the command-line grammar (`click`, `type`, `press`, `open`, `say`, `done`) |
| `prompt.py` | system prompts for dry run and live |
| `provider.py` | OpenAI-compatible chat completions, text or content parts (images) |
| `dryrun.py` / `live.py` | executors: record only / real desktop + shell |
| `voice.py` | push-to-talk loop: pw-record between two Enters, Parakeet STT, Piper TTS |
| `observe.py` | full-screen PNG capture via the xdg-desktop-portal Screenshot API |
| `desktop.py` | RemoteDesktop portal session: pointer, buttons, keysyms (0-1000 grid -> pixels) |
| `portal.py` | shared dbus-next plumbing (Request/Response) |
| `model_log.py` | exact model I/O per run under `~/ai-stack/logs/model-io/<run-id>/` |

Coordinates: the model answers on a 0-1000 grid of the screenshot; `live.py` maps them to the true screen size (2560x1600 here).

## Evals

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
| A | Holo4-27B IQ3_S + mmproj | **measured below** |
| B | Holo4-35B-A3B IQ3_XXS | not yet measured on the new stack |
| C | Holotron4-30B-A3B | skipped - does not fit 16 GB VRAM |
| D | Qwen3.8-27B IQ3_XXS | not yet measured on the new stack |

Profile A serve config: llama.cpp on `127.0.0.1:8080`, 32K ctx, MTP-8, q8_0 KV, `-fa on`, `-b 2048 -ub 512`, mmproj on GPU.

### Grounding quality - ScreenSpot-v2 desktop (306 items)

| Profile | Accuracy | Latency / item | Notes |
|---|---|---|---|
| A | **96.4%** (295/306, 0 parse errors) | p50 1.77 s, p95 3.13 s (TTFT p50 1.42 s) | Old-stack A: 96.4%. **Thinking off** - the bench CLI default and `engines/bench/configs/llamacpp-A.json` send `enable_thinking: false`; the served template default is xhigh |

### Latency - 30-step agent protocol (32K ctx, 40-token actions, 1080p image per step)

| Profile | TTFT p50 | Decode tok/s p50 | Prefill tok/s p50 |
|---|---|---|---|
| A | 38.6 s all steps - 2.7-3.3 s below 24K, 41.0 s at 24-32K | 117.3 | 794.4 (919 at 0-8K, 789 at 24-32K) |

TTFT p95 42.9 s. The 24-32K jump is context compaction: it evicts one turn per step at the 32K limit, so that bucket re-prefills nearly the full prompt every step. Old-stack A decode reference: ~121 tok/s.

Full protocol rows by context bucket, per-item records and raw JSON: `engines/results/A-eval-20261223/` (`LATENCY.md`, `latency-20261223-193459.json`, `quality-A-IQ3_S.md`, `-summary.json`, `-items.jsonl`).
