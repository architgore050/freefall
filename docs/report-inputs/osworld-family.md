# OSWorld family — setup/preflight/blockers (OSWORLD-SETUP, 2026-12-25)

Scope: OSWorld and family included honestly — run what genuinely runs; for
what cannot, completed setup + precise blockers. No fabricated scores.
Machine: Ubuntu 26.04, GNOME/Wayland, RTX 5080 Max-Q 16 GB, 30 GiB RAM
(swap ~full). Endpoint: whatever profile is served on 127.0.0.1:8080 at run
time; never started/stopped/swapped by this workstream.

## 1. Family inventory (verified 2026-12-25)

| Variant | What it is | Tasks | VM/emulator needs | License | Model endpoint |
|---|---|---|---|---|---|
| OSWorld (original) | Multimodal computer-use benchmark: real Ubuntu/Windows desktop VM, screenshot (+a11y tree), pyautogui actions, in-VM evaluators. arXiv:2404.07972. Repo https://github.com/xlang-ai/OSWorld | 369 at release (paper); current `test_all.json` = 368 (10 domains), `tests_small` subset `test_small.json` = 39, no-GDrive subset = 360 | Ubuntu guest VM (QEMU via Docker provider on Linux, VMware/VirtualBox, AWS/Azure/GCP/Modal/Daytona) | Apache-2.0 | OpenAI-compatible via `PromptAgent` (model-name routing in `mm_agents/agent.py`) |
| OSWorld-Verified | 2025-07-28 refresh of the same repo: fixed/broken-task repairs, better signals, AWS parallelization (README updates 2025-07-28; blog xlang.ai/blog/osworld-verified). Current `main` IS the Verified lineage — there is no separate repo | Same `evaluation_examples/` set as above (368 in `test_all.json`) | Same as OSWorld | Apache-2.0 | Same |
| OSWorld 2.0 / 2.1 | Long-horizon workflows: 108 tasks, median human ~1.6 h, avg >300 agent steps, 31 self-hosted websites, partial-credit checkpoints (avg 27.25/task). Publicly released: https://github.com/xlang-ai/OSWorld-V2 (initial 2026-06-24, `v2026.08.08`, recommended `osworld-v2.1`); paper arXiv:2606.29537; site osworld-v2.xlang.ai | 108 | Same Docker-QEMU guest machinery (provider images pinned per release) + self-hosted website stack; task `.py` files are a **gated** HF dataset `xlangai/osworld_v2_tasks` (download script in repo) | Apache-2.0 (repo) | OpenAI-compatible (V2 harness in repo) |
| WindowsAgentArena (clone `src/bench-research/WindowsAgentArena` @eb220c4) | Microsoft scalable Windows-agent arena, Azure ML parallel eval. https://github.com/microsoft/WindowsAgentArena arXiv:2409.08264 | Hundreds of Windows tasks (normal/hard modes) | **Windows** VM (Hyper-V/Azure); **not** OSWorld's controller — separate client/server, shares only the concept (own Navi/OmniParser agent) | MIT | Own agent config (`--model` etc. in its container client) |
| android_world (clone @55ddaf5) | Google live Android-emulator benchmark, 116 hand-crafted tasks / 20 apps, dynamically instantiated variants. https://github.com/google-research/android_world arXiv:2405.14573 | 116 (+ MiniWoB++) | Android emulator (AVD, API 33; Docker support experimental 2025-06); ~2 GB RAM / 8 GB disk claimed. Separate machinery (ADB/gRPC), not OSWorld's | Apache-2.0 | OpenAI-compatible agents (M3A etc.) |
| WorkArena / WorkArena++ (clone @e885130) | ServiceNow knowledge-work web tasks via BrowserGym. https://github.com/ServiceNow/WorkArena | L1: 19,912 instances / 33 tasks; ++: 682 composed tasks | Live **ServiceNow instance** (gated HF instances repo, approval) + browser. No VM; unrelated machinery | Apache-2.0 | BrowserGym/AgentLab agents |

Also present in clones: Agent-S (uses OSWorld task IDs — needs these VMs),
SeeClick/UI-TARS/WebArena/VisualWebArena/OpenHands (bench-research-notes.md
verdicts stand). Shared-machinery note: **only OSWorld/V1-Verified/V2 share**
the `desktop_env` controller + Docker-QEMU guest; WAA/AndroidWorld/WorkArena
each need their own environment stack (Windows activation/Azure, Android
SDK emulator, gated ServiceNow instance respectively) and are inventoried
here, not set up.

## 2. Setup state (this workstream, 2026-12-25)

- Fresh clone: `~/projects/ai-stack/evals/osworld/` = xlang-ai/OSWorld @
  `61d031b59b60e8fa350181fbcb522d116552a789` (2026-12-23). The older
  `src/bench-research/OSWorld` clone (@c357695, 2026-12-22) is superseded by
  this one; left untouched.
- OSWorld-V2 shallow clone: `~/projects/ai-stack/evals/osworld-v2/` @d1f4b37
  (2026-12-15, `main`; recommended tag `osworld-v2.1`). Task files gated —
  not downloaded (needs HF approval; see next commands).
- Venv: `evals/osworld/.venv` = uv CPython 3.12.15 (repo `pyproject.toml`
  requires >=3.12). Minimal controller dependency set installed (see
  preflight); full-fidelity install is `uv sync --frozen` (uv.lock = 1720
  packages incl. torch/paddle — multi-GB, not pulled on hostel Wi-Fi for a
  smoke that is VM-blocked anyway). Exact minimal list is reproducible from
  the pip commands in SETUP_LOG entry.
- Local-endpoint wiring (our commit on top of upstream):
  - `mm_agents/agent.py`: new `local-*` branch in `PromptAgent.call_llm` —
    sends `OSWORLD_LOCAL_MODEL_ID` (the id actually served) to
    `OPENAI_BASE_URL` (default `http://127.0.0.1:8080/v1`), dummy Bearer key,
    and `chat_template_kwargs.enable_thinking=false` when
    `OSWORLD_DISABLE_THINKING=1` (parity with prior matrix, thinking OFF).
    Upstream's stock branch only routes model names starting with `gpt` to
    `OPENAI_BASE_URL`, and llama-server rejects unknown model ids, hence
    this patch. Results dirs are labelled by the `local-<profile>` name.
  - `local.env.example` / `local.env`: profile-A config first —
    `OSWORLD_LOCAL_MODEL_ID=/home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf`
    (per `config/profiles.yaml` A), `NO_PROXY=localhost,127.0.0.1`. At run
    time the served id MUST be re-read from `GET /v1/models` and recorded —
    early on 2026-12-25 :8080 served profile **D**, later (06:56 check,
    after HALLU-3 restore) profile **A** again — the original sentence continues:
    (`Qwen3.8-27B-GSQ-RCO-IQ3_XXS-mtp.gguf`, llama-server pid 1705498,
    HALLU-3 active); this workstream did not touch it.
  - Caveat: Holo4 models are trained for H Company's hai-agents
    prompt/grammar; OSWorld's stock `PromptAgent` uses its generic
    screenshot→pyautogui-code prompts. First episodes therefore measure
    {model × OSWorld-stock-agent} — the honest v1 baseline. A Holo4-native
    agent port is a follow-up, not silently assumed.
- Manifests: `manifests/smoke1.json` (1 task: rename `todo_list_Jan_1` →
  `todo_list_Jan_2`, evaluator `compare_terminal_and_txt`) and
  `manifests/subset5.json` (5 tasks, one each from os/chrome/calc/writer/
  multi_apps, from `test_small.json`).
- Runner: `run_local.sh <manifest> [max_steps]` (docker provider, Ubuntu,
  pyautogui, screenshot, temp 0, local label) + `local_preflight.py`.

## 3. Preflight (no VM start, no model call)

`cd ~/projects/ai-stack/evals/osworld && .venv/bin/python local_preflight.py`
(run 2026-12-25 ~02:11 IST; rerun after deps settle):

- OK imports+agent-construct (after deps settled): easyocr+torch 2.16,
  wrapt-timeout-decorator, odfpy, mutagen, pyacoustid, librosa, fastdtw,
  PyPDF2, pytz installed into `.venv`; `desktop_env.desktop_env`,
  `mm_agents.agent.PromptAgent` (constructed, model=`local-profileA`) and
  `run.py --help` all import cleanly. Earlier FAILs were download-timeouts
  (180 s loop vs 521.8 MiB torch wheel on hostel Wi-Fi), resolved by
  retrying without the timeout. Full preflight rerun: **PREFLIGHT PASS**.
- OK manifest-validation: `test_all.json` 368 tasks + `smoke1.json` 1 +
  `subset5.json` 5 — every task file present and JSON-parses.
- OK gates-info: available RAM 4.2–5.0 GiB across checks (< 10 GiB VM gate);
  audit-gate **SATISFIED=True** — `audit-gate-verdict.md` landed ~06:35 IST
  (VERDICT: SATISFIED, line 1; HALLU-3 final summary 06:17, ALL_DONE_E16).
  Re-verified by reading the file at 06:56 IST.
- OK docker-info: Docker 29.1.3 daemon reachable (user), `happysixd/osworld-docker`
  image absent locally (pulled on first run), `/dev/kvm` present.
  No userland `qemu-system-x86_64` on PATH (Docker provider runs QEMU
  inside its container, so this is not a Docker-path blocker).

Guest image: Ubuntu x86 qcow2 zip = 12,273,896,463 B (~12.3 GB, HF
`xlangai/ubuntu_osworld`, SHA-256 `b795b6cd…` per upstream
`docs/guest-image-status.md`); Docker provider also pulls
`happysixd/osworld-docker` (84,258,814 B compressed, digest
`sha256:0e6497a9…` matches upstream pinned guideline). Disk: 845 GB total /
~189 GB avail — comfortable. Resumable download started 2026-12-25:
`curl -L -C -` → `evals/osworld/docker_vm_data/Ubuntu.qcow2.zip`
(manager reuses this zip; note: `docker_vm_data/` is gitignored, file is
local-only). Status at 05:57 IST: **download COMPLETE** — exact size
12,273,896,463 B verified, ZIP central directory valid (member
`Ubuntu.qcow2`, 24,460,197,888 B uncompressed). Path taken: first curl
died at 1.9 GB (HTTP/2 stream error 92 after ~35 min at ~0.95 MB/s);
resumed with `--http1.1 --retry-all-errors` and finished without restart.
The Docker manager extracts it atomically on first run — no manual
extraction needed (and none done: VM boot remains gate-blocked).
Docker provider
guest sizing (hardcoded upstream): RAM_SIZE=4G, DISK_SIZE=32G, CPU_CORES=4.

## 4. Episodes: NOT RUN — precise blocker (updated 06:56 IST)

1. ~~Audit gate~~ **CLEARED**: `audit-gate-verdict.md` line 1 =
   `VERDICT: SATISFIED` (landed ~06:35 IST after fix-lane-done 03:26 +
   HALLU-3 final `summary.json` 06:17). HALLU-3/fix-lane activity is over;
   :8080 now serves **profile A** (pid 2712668, A GGUF path — exactly the
   `local.env` model id; re-read via `/v1/models` 06:56, server untouched).
2. **RAM (sole remaining hard blocker)**: `free -h` available = 4.8 GiB
   (25 GiB used, swap 8.0/8.0 GiB ~full) < ~10 GiB gate. Docker guest is
   hardcoded RAM_SIZE=4G + QEMU/Docker overhead on top of the profile-A
   server's host footprint — booting now would swap-thrash. VM start
   forbidden by brief until available RAM clears ~10 GiB (e.g. other lanes
   release memory / idle machine). Everything else (image, deps, preflight
   PASS) is ready, so episodes can start immediately once RAM clears.
4. No local `qemu-system-x86_64` binary on user PATH (root VM
   `/vm/disk.qcow2` runs via Docker `glass-vm` container — untouched, per
   brief). Not a blocker for the Docker provider path (QEMU runs inside
   `happysixd/osworld-docker`), but the native-QEMU path would need an
   install step (sudo-steps, user-run).

Exact unblock sequence is in §6.

## 5. Published reference context (PUBLISHED, not measured)

Verified 2026-12-25 via H Company newsroom/model cards + OSWorld-V2 site:

| Benchmark | Holo4-27B (profile A base) | Holo4-35B-A3B (profile B) | Qwen3.8-27B (D base) |
|---|---|---|---|
| OSWorld (v1/Verified, H Co. harness) | **85.2%** ($0.08/task) | **80.8%** ($0.05) | 84.3% ($0.22) |
| OSWorld 2.0 (partial score / success) | **61.7% / 41.5%** ($1.22) | **30.9% / 12.3%** ($0.61) | 48.0% / 19.4% ($3.49) |
| AndroidWorld (for family context) | 85.1% | 77.6% | 81.9% |

H Company caveats (from their table notes): Holo4 rows averaged over 2–4
runs in their harness; OSWorld 2.0/ALE-CLI single run; frontier rows are
public scores from other harnesses/effort levels. OSWorld 2.0's own
leaderboard (osworld-v2.xlang.ai, data updated 2026-12-01) uses binary
accuracy + partial score over 108 tasks, 500-step budget.

OpenAI Skydive (PUBLISHED): OpenAI's 2026-12-14 launch page says Skydive
was evaluated on OSWorld 2.1 for both completion and duration, accuracy
"similar" to GPT-6.1 Terra in existing ChatGPT computer use, ~2 min/task vs
~11 min (response 17×/26× faster Default/Fastest). **No percentage was
published** — verified across the launch page and independent coverage
2026-12-25. Nearest public figure sometimes cited (74.2% at max effort) is
a GPT-6.1 model-level result, not a Skydive product measurement; do not
quote it as Skydive's score.

Local relevance: our profiles are ~3-bit GGUF quants of A/B/D served on
llama.cpp — published full-precision-API numbers are an upper-bound
reference only (quant + harness + thinking-off differences all apply).

## 6. Exact next commands (user/operator, gates first)

```bash
# 0. Gates: audit + RAM + no other GPU lane
cat ~/projects/ai-stack/apps/freefall/docs/report-inputs/audit-gate-verdict.md   # must say SATISFIED
free -h                                                                  # available >= ~10 GiB

# 1. Guest image already downloaded+verified 2026-12-25 (12,273,896,463 B);
#    only if missing, fetch resumable (never restart from zero if partial):
ls -l ~/projects/ai-stack/evals/osworld/docker_vm_data/Ubuntu.qcow2.zip        # expect 12273896463 B
curl --http1.1 -L -C - --retry 12 --retry-all-errors --retry-delay 15 -o ~/projects/ai-stack/evals/osworld/docker_vm_data/Ubuntu.qcow2.zip \
  https://huggingface.co/datasets/xlangai/ubuntu_osworld/resolve/main/Ubuntu.qcow2.zip
docker pull happysixd/osworld-docker@sha256:0e6497a9295647cf05bf2b2af522fdd79bdeba2737595259cab310a3bcf6baa9

# 2. Record who is actually served, then set OSWORLD_LOCAL_MODEL_ID to that id
curl -s http://127.0.0.1:8080/v1/models
# profile A example (only if A is the served profile):
#   OSWORLD_LOCAL_MODEL_ID=/home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf

# 3. Preflight (imports + manifest validation, no VM, no model call)
cd ~/projects/ai-stack/evals/osworld && .venv/bin/python local_preflight.py

# 4. Smallest smoke (1 task), then bounded subset (5)
./run_local.sh manifests/smoke1.json 15
./run_local.sh manifests/subset5.json 15
.venv/bin/python show_result.py --action_space pyautogui --observation_type screenshot \
  --model local-profileA --result_dir results --detailed \
  --test_all_meta_path manifests/smoke1.json   # swap manifest/model label per run

# 5. OSWorld-V2 (after HF gated approval for xlangai/osworld_v2_tasks)
cd ~/projects/ai-stack/evals/osworld-v2 && git fetch origin tag osworld-v2.1 && git switch --detach osworld-v2.1
uv sync --frozen
uv run scripts/tools/download_osworld_v2_tasks.py --benchmark-release osworld-v2.1
uv run scripts/tools/download_osworld_v2_assets.py --benchmark-release osworld-v2.1 \
  --target-dir cache/osworld_v2_assets_v2.1
```

Marker line is appended at the end of this file by OSWORLD-SETUP.

OSWORLD-BLOCKED-FINAL — episodes n=0. Sole blocker at final check (06:56
IST): available RAM 4.8 GiB < 10 GiB VM gate (audit gate SATISFIED 06:35;
profile A served on :8080 pid 2712668; preflight PASS; guest image complete
12,273,896,463 B). Unblock = RAM frees to >=~10 GiB avail, then §6 steps
3–4 verbatim. No scores fabricated; n=0.
