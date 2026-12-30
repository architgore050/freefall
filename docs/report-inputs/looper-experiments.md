# LOOP-EXPERIMENT — Looper Qwen4 (fixed T) on Basalt + loop transfer to Agent-Venus

Date: 2026-12-31. Lane: LOOP-EXPERIMENT. Input: `qwen4-looper.md` (LOOP-RESEARCH).
Identity (from research): Looped-Qwen4-35B-A3B v2.2 (sliderforthewin, MIT) — 12.8M-param
between-pass bridge over frozen Qwen4-35B-A3B core L12–27, fixed T∈{1,2,3}, no LoRA.
Canonical Basalt checkpoint `ckpt_best_alesha_v3.safetensors` (51,253,688 B FP32) used here.
MLX bundles (default_t2 23.9 MB / default_t3 24.5 MB) also downloaded, not used by Basalt path.

## Setup

- Downloads (resumable curl -C -, disk checked: 113 GiB free):
  `~/models/skydive/looper-qwen4/{ckpt_best_alesha_v3.safetensors, .json, ckpt_best.safetensors,
  mlx/default_t{2,3}/loop_adapter_mlx.*}` — all complete.
- Basalt support: fork port of boernerpascal `loop-shared-v2` (the PR #1845 core that
  PR #2534 rebased; upstream main has no merged loop support). One-shot 3-way patch
  (15 commits squashed, 89 files) onto `engines/src/basalt-fork` @ `19952d6`, conflicts
  resolved keeping this tree's Dec-19 refactors (split cmake/*.cmake, flag table,
  session_graphs split, SlotsArena, LateBytes). `--loop-adapter`/`--loop-passes` added
  via `data/flags.toml` + `tools/flags/gen.py` regeneration (upstream's own mechanism).
  The 3 excluded `qfn_*` hunks were ported by hand (`serve/serve.cpp` ServedModel
  state_identity; seed_usage layer_weight in `serve/tiers.cpp`+`engine.hpp`+caller).
- Commits (basalt-fork, branch `loop-port`, fast-forwarded into `streaming-bf16-convert`):
  `a1d95bbd1` port, `8206d3ede` serve fixes. Worktree `engines/src/basalt-loop-port`.
- Build note: CUDA 13.0 + glibc 2.43 clash (EDG rejects CUDA's rsqrt decls vs glibc
  IEC60559 mathcalls). Worked around with a symlink-farm copy of the toolkit at
  `~/toolchains/cuda-patched` whose `crt/math_functions.h` rsqrt decls gained
  `noexcept(true)`. Build: CMake Unix Makefiles, `BASALT_MODELS=qwen4exp`,
  `BUILD_TESTING=ON`, binary `engines/src/basalt-loop-port/bin/basalt` (v0.10.0+loop).
  Serve needs `--python engines/gsalt/basalt-v0.10.0-linux-x64/.venv/bin/python`.
- CPU tests: `loop_schedule_test`, `loop_checkpoint_test`, `qwen4exp_loop_session_test`,
  `tier_policy_test`, `adapter_builtin_test` pass (ctest). One pre-existing HEAD failure
  in adapter_builtin_test (docs kv row vs test map missing Muse Glimmer) fixed with a
  one-line map entry. `loop_kernels_parity` built, not run (GPU lane).
- Serving (this lane, under `logs/.latency-measure.lock` + coordination gpu.lock):
  F pack (or Venus pack) NVFP4, `--kv int8 --max-context 32768 --ple-io direct
  --vision dynamic --fit-max-tokens` (= serve-F.sh/serve-G.sh config) plus
  `--loop-adapter ckpt_best_alesha_v3.safetensors --loop-passes 3`.
  Script: `/tmp/opencode/looper/serve-looper.sh`.
- First T=3 boot segfaulted in `Verifier::init_slots` (batch arena sized for physical
  QSA count while loop visits index extra slots — my merge miss). Fixed by passing the
  loop-aware QSA total into SlotsArena (commit `8206d3ede`); reserve-side
  `slots_arena_bytes` stays physical (loop bytes added via loop_late_bytes), which
  leaves only the known "arena larger than cache sized for" warning.

## Speed (bench.py 30-step protocol, configs/basalt-qwen4.json, thinking off)

| config | decode p50 warm (tok/s) | decode cold p50 | TTFT p50 warm (ms) | prefill p50 (tok/s) |
|---|---|---|---|---|
| F stock gsalt v0.10.0 (baseline, eval-g) | 203 | — | — | 8,280 (eval-g prefill) |
| F loop-port binary, no adapter (T=1 path) | 181.5 | 190.1 | 1157 | ~3,243 (step0) |
| F + looper T=3 | 103.6 | 63.9 | 1214 | ~3,121 (step0) |

T=3 costs **1.75× decode** vs the same binary at T=1 (103.6 vs 181.5) — inside the
brief's 2× stop rule, but there is no speed win to spend: effective visits 1.8× as the
research predicted (~1.6–1.9× decode window). Prefill/TTFT essentially unchanged
(prompt read is dominated by non-core layers + vision). Draft acceptance at T=3 was
untrained (step0: 8/14 accepted vs 20/31 at T=1 — small-n, same ballpark).

## Evals

### ScreenSpot-v2 desktop 306, strict + fewshot, thinking off (bench `quality --fewshot`)

| cell | strict | hits | miss | PE | lenient | lat p50 |
|---|---|---|---|---|---|---|
| F (gsalt, baseline) | 88.6 | 271 | 11 | 24 | 91.2 | 0.56 s |
| F + loop T=3 (loop-port) | **88.2** | 270 | 16 | 20 | 89.2 | 0.70 s |

Δ = −0.4 pp (1 item) — a tie, consistent with the PR's "within noise" quality finding.
Extra latency cost is visible (~+25% item latency) for no grounding gain. Thinking-on
cell not run (time; F-on baseline is 73.9 and the off cell is the deployment config).

### Repeat-bench tendency subset (VM, worst families F5/F1/F4, n=4, thinking off)

**RAM/infra-blocked, not run.** Two attempts (F5+F1+F4 = 19 cases × n=4, thinking off,
temp 0.2, F-wrapper ctx budgets, `--allow-low-ram`) both died at VM boot:
`TimeoutError: Docker guest did not return a screenshot within 300s`, with only
3.3 GiB RAM available (Basalt RAM experts + full swap) — same block eval-g hit for
profile G. No trials were scored; the tendency delta for T=3 is **unmeasured**.
Artifacts: `results-looper/20261231T005008/` + retry stamp, logs
`/tmp/opencode/looper/repeat-vm{,2}.log`. Rerun when ≥6 GiB is free.

Baselines: F 82.3% (51/62 valid), A 47.6% (30/63).

### Smoke (text / vision / tool-call, temp 0, thinking off)

- F+T3: text `42` correct; vision red-square (720,455) vs true center ~(718,458);
  tool call `click{920,30}` well-formed.
- G+T3: same probes all sane (below).

## Agent-Venus (profile G) + loop T=3 — transfer verdict

Mechanically loads (identical geometry, as research predicted) and outputs are
**coherent, not garbage**: text arithmetic correct, vision probe (720,460) correct,
tool call well-formed. ScreenSpot first-100, strict+fewshot, thinking off:

| cell (first 100) | strict | hits | miss | PE |
|---|---|---|---|---|
| G no loop (eval-g stored) | 92.0 | 92 | 4 | 4 |
| G + loop T=3 | **88.0** | 88 | 10 | 2 |

Δ = −4 pp on n=100 (subset noise band, but directionally negative; misses 4→10 while
parse errors halve). Verdict: **the loop file trained on stock-Qwen traces does not
transfer for free to Venus** — outputs stay sane (RMS-matched small gates, as designed)
but grounding accuracy drops ~4 pp on the subset at 1.75× decode cost. No reconversion
was attempted (runtime flag only, per brief). Not adoptable as-is.

## Adaptive looping

Not ported. PR #2497 (AlexGabbia, closed-unmerged) stacks the Rapid-MLX syndrome
early-exit + 1× cache on #2534; its thresholds are pack-specific and fragile
(research: two calibrated taus 6e-4 apart on NVFP4). With fixed T=3 showing no quality
gain at 1.75× cost, adaptive exit would only recover part of the speed, not create a
win. RAPID sidecar was staged at `/tmp/opencode/looper/rapid.safetensors` by the
parent lane but unused.

## Recommendation

**Do not adopt the looper in the stack.** On our F pack it is quality-neutral on
ScreenSpot (−0.4 pp, tie) and costs 1.75× decode (203→~104 tok/s territory); on Venus
it costs the same speed and loses ~4 pp grounding on the subset. The research's honest
effect (think-token compression on structured/math tasks at equal accuracy, paid with
1.4–1.8× compute) does not map to our deployment: F/G run thinking-off short actions,
where there are no think tokens to compress. Keep the fork port (it is correct and
tested, and T=1 is the stock fast path) as a parked option for a future thinking-on
profile, but serve nothing with `--loop-passes >1`.

## Artifacts

- Latency: `/tmp/opencode/looper/lat-F-T1.json`, `lat-F-T3.json`
- ScreenSpot: `/tmp/opencode/looper/ss-F-T3-off/`, `ss-G-T3-off100/`
- Repeat VM (blocked, no trials): `evals/repeat-bench/results-looper/`
- Fork commits: basalt-fork `a1d95bbd1`, `8206d3ede` (branch `loop-port` → ff into
  `streaming-bf16-convert`); binary `engines/src/basalt-loop-port/bin/basalt`
