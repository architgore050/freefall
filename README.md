# Freefall

A local, voice + vision computer-use agent for Linux. You speak or type a
task ("open the calculator and compute 2+2", "rename these files"), a
vision-language model running **on your own GPU** looks at your screen,
and Freefall acts on the real desktop — clicks, typing, scrolling,
key presses — until the task is done, then tells you what happened.

Everything runs locally by default: the model serves from
`127.0.0.1` over an OpenAI-compatible endpoint, speech-to-text is a local
Parakeet model, and the microphone is open only while you are
push-to-talk recording. The loop is deliberately bare-bones:

```
task → model sees screen → model replies with commands → executor runs them
     → fresh screenshot → … → done
```

> **⚠ Hardware: currently optimized for a single 16GB VRAM NVIDIA GPU
> (RTX 5080 Max-Q reference); generalized support comes later.**
> Every model profile, context length, and latency number in this repo was
> tuned and measured on one machine: MSI Vector 16 HX AI, RTX 5080 Max-Q
> Laptop (16,303 MiB VRAM), Intel Core Ultra 9 275HX, 30 GiB RAM,
> Ubuntu + GNOME/Wayland. Other GPUs may work with smaller models or
> shorter context, but that is unmeasured — treat it as bring-your-own-tuning.

## Features

- **Voice + text** — `freefall voice` is push-to-talk: Enter starts
  recording, Enter stops it, one turn is one recording. No always-on
  listening, no wake word, no VAD. Local Parakeet STT (sherpa-onnx, CPU),
  Edge TTS with a local Piper fallback; only the model's `say`/`done`
  texts are spoken, never its actions.
- **Live desktop** — real input on GNOME/Wayland through the
  `xdg-desktop-portal` Screenshot and RemoteDesktop APIs (consent dialog
  included; Freefall never bypasses it). The model answers on a 0–1000
  grid over the screenshot; the executor maps it to true pixels.
- **Two model dialects** — the default **text grammar**
  (`click X Y`, `type "…"`, `press ctrl+a`, `scroll`, `open`, `wait`,
  `say`, `done`, plus a `python` escape hatch) or experimental
  **JSON tool calling** (`--tools`) against the same executor.
- **VM mode** — `--computer vm` drives a contained OSWorld (Docker) VM
  instead of your desktop: the safe way to reproduce, test, and eval.
  It implies live control of the VM only.
- **Long-task compaction** — when a task's history outgrows the context
  window, the dropped segment (screen frames included — they carry the
  information) is summarized by the same model and the task continues
  instead of dying at the context wall.
- **Full-fidelity logs** — every model request/response is logged verbatim
  (`requests.jsonl` + the exact screenshots sent), plus a per-run trace
  and latency sidecar, so "why did it click that?" is always answerable.
  These logs contain your prompts and screen images: keep them private.

## Quickstart

### 1. Install

Freefall is not on PyPI (yet); install it from this repo with pip:

```bash
git clone https://github.com/architgore050/freefall.git
cd freefall
python3 -m venv .venv && . .venv/bin/activate

pip install .                       # core: text-only, dry-run works
pip install ".[portal]"             # + GNOME/Wayland capture & input (dbus-next)
pip install ".[voice]"              # + push-to-talk voice (numpy, sherpa-onnx, piper-tts, edge-tts)
pip install ".[portal,voice]"       # the full desktop experience
# or, without cloning:  pip install "freefall[portal,voice] @ git+https://github.com/architgore050/freefall.git"
```

Requirements: Python ≥ 3.11, Linux. Live host mode needs a
GNOME/Wayland session with `xdg-desktop-portal`; voice needs PipeWire's
`pw-record`/`pw-play`. Nothing is executed on your desktop until you pass
`--live` (host) — the default is a dry run.

### 2. Get a model and serve it

Freefall talks to any OpenAI-compatible `/v1/chat/completions` server.
Two serve stacks are measured; pick one:

**Profile A — Holo4-27B on llama.cpp** (the deep/long-task profile,
57K context verified on the reference GPU):

- weights: `Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf` +
  `Holo4-27B-MTP-Repacked.mmproj-f16.gguf` from
  [mradermacher/Holo4-27B-MTP-Repacked-i1-GGUF](https://huggingface.co/mradermacher/Holo4-27B-MTP-Repacked-i1-GGUF)
  on Hugging Face;
- serve:

```bash
llama-server -m Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --mmproj Holo4-27B-MTP-Repacked.mmproj-f16.gguf \
  --host 127.0.0.1 --port 8080 \
  -c 57344 -ctk q8_0 -ctv q8_0 \
  -np 1 -fa on -b 2048 -ub 512 --mmproj-offload \
  --spec-type draft-mtp --spec-draft-n-max 8
```

**Profiles F/G — Qwen4-35B-A3B / Agent-Venus on Basalt** (NVFP4 packs;
these do not fit llama.cpp quantizations on 16 GB — Basalt keeps the
non-hot experts in system RAM, peak ≈15.4 GB VRAM at 32K context):

```bash
# F: Qwen4-35B-A3B NVFP4 pack. G: same command, Agent-Venus-35BA3B NVFP4 pack.
basalt serve Qwen4-35B-A3B-NVFP4.basalt \
  --kv int8 --max-context 32768 --ple-io direct --vision dynamic \
  --host 127.0.0.1 --port 8080
```

Base weights for the Basalt packs come from their upstream releases
(Qwen4-35B-A3B; Agent-Venus-35BA3B) — the NVFP4 Basalt pack is a local
conversion, see `docs/report-inputs/qwen4-finetunes.md` and
`docs/report-inputs/eval-g-agentvenus.md`. One model at a time: check
`nvidia-smi` before loading another.

For voice you also need the speech models (loaded lazily, CPU-only):
Parakeet TDT 0.6B v2 int8 (`parakeet-tdt-0.6b-v2-int8`, from the
sherpa-onnx model zoo) for STT and a Piper voice
(`en_US-lessac-medium.onnx`) as the offline TTS fallback. By default
they are read from `~/projects/ai-stack/speech/models/`
(`STT_MODEL_DIR`/`PIPER_MODEL` in `src/freefall/voice.py`) — adjust
those constants to wherever you put them.

### 3. First runs

```bash
export FREEFALL_BASE_URL=http://127.0.0.1:8080/v1   # default already

freefall run --text "describe the screen" --observe        # dry run, model sees the screen
freefall run --text "open the calculator and compute 2+2"  # dry: commands recorded, never executed
freefall run --text "open the calculator and compute 2+2" --live   # real desktop (GNOME consent)
freefall run --text "…" --computer vm                      # contained OSWorld VM instead
freefall voice                                             # push-to-talk (dry-run actions, spoken answers)
freefall voice --live                                      # push-to-talk with real actions
```

Add `--model <served-model-id>` when your server names the model
something other than the default `holo4-27b` (e.g. Basalt packs), and
`--tools` to try the JSON tool-calling dialect instead of the text
grammar. `--help` on any subcommand lists the rest.

## Configuration

| Setting | Default | Notes |
|---|---|---|
| `FREEFALL_BASE_URL` (env) / `--base-url` | `http://127.0.0.1:8080/v1` | OpenAI-compatible endpoint |
| `--model` | `holo4-27b` | Model id your server expects |
| `FREEFALL_MODEL_LOG_DIR` (env) | `~/projects/ai-stack/logs/model-io` | Verbatim model I/O logs (prompts + screens; keep private) |
| `FREEFALL_RESTORE_TOKEN_PATH` (env) | `~/projects/ai-stack/state/portal-restore-token.json` | Portal consent token (0600); never commit it |
| `--live` / `--computer host\|vm` | dry-run / host | `--computer vm` always controls the VM, never your desktop |
| `--observe` | off | Send a screenshot with the task (also implied live) |
| `--thinking off\|on\|low\|medium\|xhigh` | off | Reasoning effort sent per call; measured best off for action tasks |
| `--tools` | off | JSON tool calling instead of text grammar (experimental) |
| `--max-turns` / `--max-wall-time` / `--max-tokens` | 500 / 3600 s / 32768 | Per-task budgets |
| `--compact-threshold-tokens` / `--context-tokens` | 40000 / 57344 | Compaction trigger / hard context budget (0 disables) |
| `--trace` | `runs/<timestamp>.jsonl` | Run trace; latency sidecar sits next to it |

Copy [`.env.example`](.env.example) for the environment variables.
Optional dependencies are pip extras: `[portal]` = `dbus-next`
(GNOME portal capture/input), `[voice]` = `numpy`, `sherpa-onnx`,
`piper-tts`, `edge-tts`, `[dev]` = `pytest`. A core install
(`pip install .`, Pillow only) runs `--help` and text-only dry runs.

## Development

```bash
pip install -e ".[dev,portal,voice]"
umask 022 && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -p no:cacheprovider
```

The suite is fully headless (no GPU, no desktop, no portal, no mic) —
290+ tests covering the command grammar, brain loop, providers,
executors, voice plumbing, and prompt rules. Both the `umask 022` and
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` matter on the original dev machines
(trust tests; a system ROS plugin breaks collection) and are harmless
elsewhere. CI runs the same command on every push/PR
([`.github/workflows/test.yml`](.github/workflows/test.yml)).

Code layout (`src/freefall/`): `cli.py` wiring · `brain.py` the loop
(+ compaction, settle/cycle detection) · `commands.py` the grammar and
tool schemas · `prompt.py` system prompts · `provider.py` the
OpenAI-compatible client · `computer.py` host/VM backends ·
`dryrun.py`/`live.py` executors · `desktop.py`/`observe.py`/`portal.py`
GNOME portals · `voice.py` push-to-talk STT/TTS · `model_log.py`
verbatim I/O logging · `evalharness.py` scripted-task scoring.
Heavy deps (portal, voice) are imported lazily so `--help` and dry runs
work without them.

Measured quality (reference hardware only — see the banner above):
profile A reaches 86.9% strict ScreenSpot-v2 grounding (93.1% thinking-off
+ few-shot prompts), with the full benchmark tables, protocols, and
caveats in [`docs/EVAL-RESULTS.md`](docs/EVAL-RESULTS.md).

## License

Freefall's code is MIT-licensed (see [`LICENSE`](LICENSE)).

**Model weights are not covered by this repo's license:**

| Model | License | Note |
|---|---|---|
| Holo4 (profiles A/B) | upstream terms — **non-commercial, personal use** | Do not use commercially; check the upstream model card before any other use |
| Qwen4-35B-A3B (profile F) | Apache-2.0 | Upstream Qwen license |
| Agent-Venus-35BA3B (profile G) | Apache-2.0 | Upstream license |

Speech models (Parakeet, Piper voices) likewise carry their own
upstream licenses. You are responsible for complying with the license
of every model you download and run with Freefall.
