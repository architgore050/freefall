# Qwen4 "Looper" v2.2 — identity, mechanism, Basalt support, feasibility

Date: 2026-12-30. Lane: LOOP-RESEARCH (CPU/web only; profile A on :8080 untouched, no GPU used).
Local trees inspected: `engines/src/basalt` (upstream mirror @ `a4cfc94`, Basalt 0.10.0, 2026-12-19)
and `engines/src/basalt-fork` (that + 2 streaming-conversion commits `11e8126`, `19952d6`).
Venus pack inspected: `~/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt`
(43 GiB) and its BF16 source `~/models/skydive/agent-venus-35ba3b-bf16/config.json`.

## 1. Identity (verified, not assumed)

The "v2.2 self-described, extra ~24 MB file" is **Looped-Qwen4-35B-A3B v2.2**, a recurrent-depth
("looped transformer") adapter by **Jason Titus** (`sliderforthewin` on Hugging Face,
`jasontitus` on GitHub), released **MIT**, created 2026-12-05, v2.2 revision `bdabe89e`
(7 Dec 2026 controlled re-test). It is **not** a new base model and not a Qwen release: it is a
12.8M-parameter between-pass bridge that sits on top of the frozen official base
`Qwen/Qwen4-35B-A3B` (BF16) / `Qwen/Qwen4-35B-A3B-FP8`. Base weights are 100% frozen
(`lora_rank = 0`, `coda_lora_rank = 0`); at `T=1` output is claimed bit-for-bit stock.

| Artifact | Link | Size / license |
|---|---|---|
| Canonical adapter repo | https://huggingface.co/sliderforthewin/Looped-Qwen4-35B-A3B | MIT; created 2026-12-05, updated 2026-12-07 |
| Canonical checkpoints | `ckpt_best.safetensors` (looped-qwen4-exp-v1), `ckpt_best_alesha_v3.safetensors` (v3 schema, used by Basalt PR) | 51,253,688 B each (FP32, 46 tensors, 12,812,288 params, sha256 in sidecar `.json`) |
| MLX bundles (the "~24 MB file") | `mlx/default_t2/loop_adapter_mlx.safetensors` (23,891,136 B), `mlx/default_t3/loop_adapter_mlx.safetensors` (24,515,568 B) | BF16 projections + FP32 gates; verified locally 2026-12-30 (54 tensors incl. raw+`_tanh` gate copies, 11.89M unique params counted) |
| Sushi bundles | `sushi/default_t2|t3/` | 23.6 / 23.9 MB, pre-folded gates for `beamivalice/sushi` |
| GGUF loop file | `netprojects/Looped-Qwen4: Qwen4-35B-A3B/looped-qwen4-loop.gguf` | 94 MB F32 (same weights, FP32) |
| Trainer + vLLM plugin | https://github.com/jasontitus/loopedqwen | MIT |
| MLX reference impl | https://github.com/jasontitus/loopedqwen-next (`looped_qwen_next/mlx_sidecar.py`) | MIT |
| Controlled scorecard | https://github.com/jasontitus/loopedqwen/blob/main/docs/SCORECARD_QWEN4_35B.md ; blog https://blog.tiltastech.com/projects/looped-qwen4-controlled-reanalysis/ | 5 arms × 8 suites, 4,305 rollouts, raw `.jsonl` in `eval_v22/` |
| Mac/GGUF runner (community) | https://github.com/internet-projects/looped-qwen4 (fork `DonMaEn/looped-qwen4`), HF mirror `netprojects/Looped-Qwen4` | MIT; MLX via mlx-vlm/oMLX, GGUF via patched llama.cpp (`qwen4exp-loop.patch`, ~400 lines) |

Training (card claim): 180 steps on xhigh competition-math + pre-2024 Codeforces frontier traces,
focal `d=1` weighting, zero-LoRA retrain after community audits (`bojieli/looped-qwen-controlled`,
HF discussion #8, `jasontitus/loopedqwen#7`) invalidated the v1.0 headline. Held-out: loop gain
`+0.0167` nats at T=2 (−5.49% NLL), `max|tanh(g_state)| = 24.69%`.

**Do not confuse with derivatives** (same geometry/name space, different weights): `jayyun98/Looped-Qwen4-35B-A3B-MLX`
(own T2 trainings), `junafinity/...-Uncensored`, `shibing624/SelfLoop-...`, and the adaptive sidecar below.
All cite Titus as the design source.

### The "decides intelligently how many times to loop" Mac variant

That is a **second, derivative artifact**: `rapid-mlx/Adaptive-Looped-Qwen4-35B-A3B` (HF, created
2026-12-09) and its turnkey Mac pack `rapid-mlx/Adaptive-Looped-Qwen4-35B-A3B-4bit-MLX`
(4-bit MLX base from `mlx-community/Qwen4-35B-A3B-4bit-text`, 34.12 GB unified memory), served by
**Rapid-MLX** https://github.com/raullenchai/Rapid-MLX (Apache-2.0; PR #6137 merged 2026-12-09,
`rapid_mlx/models/qwen4_loop.py` + loop block in `qwen4_exp.py`). License **Apache-2.0**; its card
says the sidecar geometry was "warm-started from sliderforthewin/Looped-Qwen4-35B-A3B" (it mislabels
Titus as Apache-2.0 — Titus is MIT; treat Rapid's provenance/eval claims as author-reported, not
independently audited). Locally verified `loop_sidecar.safetensors`: 46 tensors, 11,993,088 params,
23.92 MB, same targets (entry rank-128, mixers L15/19/23/27 rank-128) but different tensor schema
(`cross_pass_mixers.*`, gates decomposed base/pass/rem). Other consumers of this sidecar:
`cglab-public/warpgrid` (`--loop-sidecar --loop-mode auto|t1|t2|t3`), `afsozer/hexagon-qwen4`.
On Macs **without** Rapid-MLX, loop count is simply a user flag (`--passes 1|2|3`, per-request
`loop_passes`) — there is no intelligence in Titus's own MLX bundles.

## 2. Mechanism — what the 24 MB file actually is

Base Qwen4-35B-A3B: 40 layers, hidden 2048, **4 hyper-connection (HC) streams**, hybrid
3× GatedDeltaNet + 1× QSA per 4-layer macro-block, 256 experts (top-8) + shared, PLE n-gram table
at L1, 1M context. The adapter splits the stack into **prelude L0–11 → core L12–27 (16 layers,
4 macro-blocks) → coda L28–39** and runs the core `T` times per token (T=1: 40, T=2: 56, T=3: 72
effective layers). All base layer weights/experts are reused every pass. Mechanically the file is:

- **No embeddings, no LM head, no LoRA, no new layer weights.** It is only:
  - `workspace_entry` (rank-128 low-rank 16384→128→8192 over the flattened 4 streams, + per-stream
    norms `norm_a`/`norm_s`): maps [prelude anchor, previous core exit] to the core re-entry state.
    Entry = `anchor + gs·(rms_match(norm_s(prev)) − anchor) + gm·rms_match(lowrank([norm_s(prev), norm_a(anchor)]))`,
    gates `gs/gm` per-pass vectors (tanh-folded).
  - **4 cross-pass mixers** at the QSA layers **L15, 19, 23, 27** (rank-128, input = previous pass's
    core exit): `h ← (1+tanh(κ−1))·h + tanh(γ)·rms_match(lowrank(norm(prev_exit)))`, per-pass gates.
  - Per-pass gate vectors for passes 2..T (`pass.{1,2}.workspace_entry.{gs_tanh,gm}`, `pass.{p}.mixer.{lid}.{gamma,one_plus_dkappa}`).
- Optional **LoopCD** contrastive extrapolation (`loop_cd_omega`, default 0 = off in v2.2 tests):
  `rms_match(s_T + ω(s_T − s_ref), s_T)` entering the coda. Not part of the quality claim.
- State: each extra pass needs its **own** GDN recurrent states + QSA KV/indexer caches for the 16
  core layers in the naive/multi-pass formulation (72 cache layers at T=3). Rapid/Basalt-#2497
  `commit_p1` avoids this (below).

### How loop count is decided

- **Titus v2.2 (canonical): fixed.** `T` is a runtime flag (server/request), trained for T≤3
  (`max_trained_passes=3`; schema allows clamping `slot=min(p, num_passes−1)`). No halting head,
  no confidence threshold. Author guidance: T=3 for structured agentic planning/tool/bug-fix work,
  T=1 (stock) for olympiad math/competition code.
- **Rapid-MLX adaptive (Mac): per-token zero-parameter early exit.** After pass 1 (and pass 2),
  compute the 4-stream HC pairwise unit-residual **syndrome** at core exit L27 in FP32,
  `s = 4 − ‖Σₐ uₐ‖²/4 ∈ [0,4]` (uₐ = unit-normalized streams; identical streams → 0, orthogonal → 3).
  Continue iff `s > τ_p` with shipped thresholds `tau_p1=2.536153`, `tau_p2=2.607781`
  (`loop_adapter_mlx.json: syndrome_early_exit`). Inactive rows keep the earlier hidden state
  (`mx.where`); the pass still computes vectorized unless *all* rows exit. Reported mean passes
  `T̄≈1.80–1.92` general/math/agent, `≈2.19–2.22` coding (author-reported). Crucially this is paired
  with **`commit_p1` 1× cache**: only pass-1 core KV/GDN state is committed; passes 2–3 run against
  read-only shadow snapshots of the pre-pass-1 cache — so early exit never corrupts committed state
  and KV stays 1× (40 cache layers) instead of 3×.

### Published performance vs base (author-reported; note protocol differences)

Titus v2.2 controlled (FP8 base, H100 vLLM, identical 28,672 think-budget forcing + 4,096 answer
reserve, avg@3 where stochastic): **T=3 macro 82.57% vs stock-xhigh 81.98% — statistical tie
(+0.59 pp, p=0.795)**; beats stock-low-effort 79.82% (+2.75 pp, p=0.0088) and own T=2 81.03%
(p=0.0334). The v1.0 "+18.3 pp LiveCodeBench" claim was retracted as single-sample variance.
Real effect is **think-token compression on structured tasks**: Agentic State Planner −48.9% mean
think tokens at equal 97.5%, HumanEvalFix −45.8% at 98.78%; on AIME/LCB median −15…−24% but mean
flat (cap saturation), ≈1.8× wall-clock there. H100 throughput: stock 2,164 tok/s, T=2 1,459, T=3 1,210.
Mac (internet-projects, M5 Max, MLX 4-bit ~21 GB peak): 90/68/54 tok/s at T=1/2/3; GGUF Metal similar.
Rapid-Mlx adaptive claims (M3 Ultra, different uncapped-32k protocol, **not** comparable to Titus's):
LCB v6 78.33% Auto/T=3 vs 73.33% base (+5 pp, Hard +15 pp at T=3), AIME24 91.11% Auto vs 90.00%,
GPQA 81.31 vs 80.30, BFCL 90.48/91.90 vs 90.48 — treat as unverified vendor numbers.
Basalt PR quality (NVFP4 pack, greedy, §3): AIME24+25 47/51/52 of 60 at T=1/2/3 (p=0.125),
BBH deduction 239/243/243 of 250 — "inside noise".

File/VRAM sizes: adapter itself negligible (24 MB MLX BF16; 51 MB FP32 canonical; 94 MB F32 GGUF).
Base pack dominates: FP8 repo 60.2 GB total; MLX 4-bit 34.1 GB; Basalt NVFP4 packs ~34.4 GB (our F)
to 43 GiB (Venus, Q8_0 PLE 21.76 GB). Looping adds **no weight VRAM**, only core-state/KV (§3) and
compute: effective visits 1.40× (T=2) / 1.80× (T=3).

## 3. Basalt support — local trees, upstream, forks

**Local (both `basalt` and `basalt-fork` @ 0.10.0): NO qwen4exp loop adapter.** Grep for
`loop-adapter|loop-passes|looped|workspace_entry|CrossPass` over both trees finds only: (a) Inkling-2
— a *different*, natively-looped architecture (`src/models/inkling2/`, `loop.start/loop.count` pack
keys, visit-weighted expert tiers — reusable concepts, not this adapter); (b) thinking-budget
"looped" wording in `serve/`; (c) one stray comment in `qwen4exp/decode/verify.hpp:428`
("a phased request runs one slot (the loop adapter does too)") — a leftover, no implementation.
There is no `src/model/loop/`, no `--loop-*` flags in `qwen4exp/cli/options.cpp`, no extra state
slots in `session_loop.cpp`/`prefill/`/`decode/verify`. The two local trees differ only by our
2 converter commits. **As-is, our Basalt cannot run the looper at all** (it would ignore/reject the
extra file; stock forward only).

**Upstream** is https://github.com/jesdga95/basalt (MIT, oracle Jesus Gulfo). Loop support exists
there only as **unmerged PRs**:

- **PR #1845** (boernerpascal, from woodsonl #1203; replaces #1439): shared `src/model/loop/` +
  qwen4exp hooks, `--loop-adapter PATH --loop-passes N`, supports canonical
  `ckpt_best_alesha_v3` (tensor sha256 `cd1328a2…c968494`), fixed T=1/2/3, multi-pass state slots,
  batch windows, split/peer modes, DFlash2/MTP drafting retained (taps from final visit).
  **Closed unmerged 2026-12-21** by maintainer: "needs a rebase on main… Rebase it and reopen."
  Evidence in PR (RTX 5090, NVFP4 pack, ABBA): T=1 ≡ main bit-for-bit (greedy identity);
  T=2 decode window 1.33–1.48× time, T=3 1.61–1.96×; KV int8 @262k 3.02→4.20→5.38 GiB (T=1/2/3),
  @1M 11.88→16.53→21.18 GiB; quality within noise (above). 90 files, +3,587/−210.
- **PR #2534** (chuSS, OPEN): "#1845 core caught up to main" — 113 files +5,879/−325, head
  `chuSS:pr-1845-m-v073 @ dd42ef1c9`. This is the current fixed-T successor.
- **PR #2497** (AlexGabbia, closed 2026-12-26 by rebase-staleness bot, unmerged): stacked on #2534,
  adds exactly the Mac adaptive design to Basalt — `--loop-adaptive` per-token syndrome early exit
  in **decode windows only** (prompt path always full T; gating prompt tokens "changed answers"),
  `--loop-cache-1x` (commit-p1 snapshot/restore of pass-0 GDN/QSA slots), `--loop-cal-dump/--loop-stats`,
  and reader support for the Rapid zero-LoRA sidecar. Its own 7 commits on #2534. Live smoke on an
  NVFP4 pack with Rapid sidecar: 18/18 checks correct; example NVFP4-calibrated taus
  `2.467120 / 2.466530` (defaults = Rapid's 2.536153/2.607781). Note those two thresholds are only
  6e-4 apart — calibration is fragile and pack-specific. No quality-suite/`basalt-bench` run yet.
- **Issue #1414** (open): feature request noting "a Basalt-format looped adapter already exists"
  (alesha-pro Flash-Next lineage, 268 MB FP32 overlay for Qwen3.8-Flash-Next — different base).

**Forks carrying working code today** (all fork-network peers of jesdga95/basalt):
`boernerpascal/basalt@loop-shared-v2` (16 commits ahead of its merge-base; 90 files vs current main),
`chuSS/basalt@pr-1845-m-v073` (= #2534 head), `AlexGabbia/basalt@qwen4-adaptive` (= #2497 head,
#2534 + adaptive), `aktor-lab/basalt` + `aktor-lab/Qwen4-Basalt-NVFP4` (loop flags + LoopCD wrapper
scripting; note aktor's loop commit `2b6685d` is **not** on any branch tip — dangling object,
fetchable by SHA from the fork network), `BenGoldfeder17/Emerald` (Basalt-derived, loop flags on).
None of this is in upstream main as of 2026-12-30 (main = `0ef033a`, v0.12.0 docs; verified no
`src/model/loop/` in tree). **Verdict: (a) no as-is; (b) yes, fork/PR code exists and is tested
(single-card greedy/batch identity, ctest loop suites) but unmerged and drifting.**

### What looping turns off in Basalt (PR #1845 docs/models/qwen4-35b-a3b.md)

Refused while T≥2: `--control-vector`, `--profile`, general `--adapter` LoRAs (per #2497),
CLI uncaptured token path, `gpu-mode split` cut inside core, peer prompt-split & peer GDN head-split,
lazy GDN commit, prompt routing snapshot/next-layer guess. Drafting (DFlash2/MTP) stays on but
acceptance is unmeasured (no trained drafter bridges). Conversations/snapshots/disk cache are keyed
by adapter content hash + effective T — a conversation cannot be resumed with a different T.

## 4. Feasibility for us

### (a) Run looper on our Basalt as-is? No.
### (b) Fork exists? Yes — port, don't write from scratch.
### (c) Implementation scope

Recommended path: **cherry-pick/rebase PR #2534 (`dd42ef1c9`, 113 files) onto `basalt-fork`**
(Dec-19 base + our 2 converter commits; do *not* chase today's upstream main, already ~2,048
commits past our base), then optionally AlexGabbia's 7 adaptive commits. The port is mechanical:
new shared `src/model/loop/` (schedule `prelude/core×T/coda`, checkpoint reader w/ shape+finiteness+
pass-limit checks, FP32 fixed-order row kernels entry/mixer/gemm) + `include/basalt/model/loop/`,
qwen4exp hooks (`loop/hooks.cpp`, `prefill/loop.cpp`, decode/verify/session state slots — each extra
pass gets its own GDN/QSA slot from the KV pool), flags in `CommonOptions/LoadRequest`
(`--loop-adapter`, `--loop-passes`), conversation/cache keying, and the "off while looping" refusals.
Expect conflicts concentrated in qwen4exp decode/verify/prefill (fused-kernel churn Dec 7→19);
the PR-series history shows exactly these conflicts were resolved once already (#2497 base took
34+9 conflicting files). Effort class: days of careful rebase + identity testing, not a research
rewrite. **Simple-safe subset first = fixed T=3** (or T=2): skip adaptive gate and 1× cache
initially; multi-pass slots cost KV (T=3 @32k ctx ≈ +0.7 GiB int8 over T=1 by PR scaling — trivial
at our 32k serve ctx, painful only ≥262k). Validate: T=1 greedy identity vs current fork build
(conv/struct/prose fixtures), T=3 ≠ T=1 outputs, batch-identity at `--max-running 2,8`,
`--spec 0` vs `--spec 8` at T=3, then quality/latency suites. Adaptive stage 2 adds:
syndrome+select kernels in decode windows, snapshot/restore for 1× cache, `--loop-cal-dump`
syndrome collection → per-pack τ calibration. Mac logic to port is Rapid-MLX's (`qwen4_loop.py:
compute_hc_syndrome`, `qwen4_exp.py` loop block: snapshot core caches pre-pass-1, per-row
`active &= syndrome > τ_p`, `mx.where` freeze) — #2497 already did this port; reuse it.

Risks: numeric drift NVFP4-vs-training-activations (Basalt PR measured within noise on stock NVFP4);
speed 1.4–1.8× visits (decode window ~1.6–1.9× at T=3 pre-drafting; drafting may claw back);
expert-tier profile was learned unlooped (visits^-0.75 weighting in PR mitigates); upstream
main moving ~200 commits/day makes the port a depreciating asset — pin to our fork base.

### Applying the Titus loop file to Agent-Venus (our G pack)

**Mechanically compatible — verified from config:** Venus BF16 (`inclusionAI/Agent-Venus-35BA3B`,
Apache-2.0, finetune of `Qwen/Qwen4-35B-A3B`) has the identical text geometry the adapter requires:
40 layers, hidden 2048, `hc_count=4`, same 3:1 layer-type pattern, 256 experts, vocab 248320.
Core L12–27, mixer layers, and tensor shapes all line up; the Basalt loader's geometry checks
(hidden/hc/core bounds) will pass. Transfer plausibility: the adapter was trained 180 steps on
stock FP8 Qwen4 math/code traces; Venus is a full agent/CUA/multimodal fine-tune, so core-exit
residual *directions* have drifted. Mitigating design: entry/mixers are RMS-matched to the anchor/
current residual per stream (`delta_rms_match`, `s_hat_mode=rms_match`) and gates are small
(`max|tanh|≈0.25`), so worst case is a gentle perturbation rather than blow-up — plausibly the
think-compression transfers partially, plausibly it does nothing, possibly it hurts tool-format
fidelity (Venus's native `<tool_call>` dialect was already our most fragile surface, eval-g §RSI-G1).
What breaks / must be measured first: (1) image-token positions flow through the core — gates/syndrome
never trained on visual hidden states, watch ScreenSpot; (2) Venus PLE is Q8_0 21.76 GB vs stock IQ4 —
prelude anchor feeding `workspace_entry` is distribution-shifted; (3) VRAM: Venus loads at
15.3 GiB on our 16 GB card — multi-pass slots displace expert-cache capacity → paging/TTFT risk
(mitigated by 1× cache or T=2 first); (4) DFlash/MTP acceptance with untrained taps; (5) τ thresholds
calibrated on stock/MLX are meaningless on Venus until recalibrated (`--loop-cal-dump`).
NVFP4 quantization transfer itself is de-risked by PR #1845's stock-pack quality parity.

## 5. Eval plan (when GPU lane frees; not run here)

1. **Port validation (stock F pack first):** build basalt-fork+loop; greedy identity T=1 vs current
   fork (must be token-identical), T=3 smoke + `tools/greedy_identity.py`/`batch_identity.py`
   equivalents; latency 30-step at T=1/2/3 (expect ~1.4×/1.8× visits; prompt read similar scale).
2. **Looper-on-stock quality:** F vs F+T2 vs F+T3 on our standard suites — ScreenSpot fewshot,
   POPE/MMVP/TruthfulQA/NIAH90, GSM8K slice; record think-token counts (the claimed win is
   compression on structured tasks, not accuracy).
3. **Venus-loop experiment:** G (Venus, no loop — existing eval-g numbers) vs G+T2 vs G+T3 fixed,
   same harness/ctx32768: ScreenSpot strict+lenient (watch PE count and dialect parses), POPE/MMVP/
   NIAH, repetition/refusal rate, TTFT/TPOT, VRAM + expert-cache paging. Decision rule: adopt only
   if structured-task think tokens drop ≥20% at ≤1 pp suite loss; else stop at T=1.
4. **Adaptive stage (only if fixed-T shows promise):** collect syndrome histograms per workload on
   F *and* Venus (`--loop-cal-dump`), pick τ_p1/τ_p2, enable `--loop-adaptive --loop-cache-1x`,
   verify mean-passes telemetry and that decode-only gating matches fixed-T quality at lower latency.

## 6. Bottom line

The v2.2 looper is real, MIT, and exactly as described — a 24 MB (MLX) between-pass
bridge (entry + 4 mixers, zero LoRA) over frozen Qwen4-35B-A3B core L12–27, fixed T∈{1,2,3} in
Titus's own bundles; the "intelligent" loop count is Rapid-MLX's derivative syndrome early-exit on
Mac (τ≈2.54/2.61, commit-p1 1× cache), whose published gains are author-reported and protocol-incomparable.
Its honest controlled effect is think-token compression on structured tasks at equal accuracy, paid
for with ~1.4–1.8× compute. Basalt upstream has **no** loop support merged (PRs #1845 closed,
#2534 open, #2497 closed-unmerged) and neither do our local trees; but a tested implementation
exists in fork branches — porting #2534 (+#2497 adaptive) onto `basalt-fork` is the scoped path,
fixed-T=3 first. Venus is geometry-compatible; transfer is an experiment, not an assumption.
