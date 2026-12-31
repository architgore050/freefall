# LOOP-MATRIX — ScreenSpot loops×thinking matrix + repeat tendency at T=3

Date: 2026-12-31. Lane: LOOP-MATRIX. Inputs: `looper-experiments.md` (fork port, serve
commands, T3-off cell), `qwen4-looper.md` (effort dialect), `repeat-f-results.md`.
New artifacts: `engines/results/looper-matrix/` (9 ScreenSpot cells, bench `quality
--fewshot`, n=306/cell), `evals/repeat-bench/results-looper/20261231T051315/` (repeat VM).

Protocol: Basalt loop-port binary (`engines/src/basalt-loop-port/bin/basalt`), stock F
pack (`~/models/skydive/qwen4-35b-a3b/Qwen4-35B-A3B-NVFP4.basalt`), serve config =
`serve-looper.sh` (`--kv int8 --max-context 32768 --ple-io direct --vision dynamic
--fit-max-tokens`, plus `--loop-adapter ckpt_best_alesha_v3.safetensors --loop-passes N`
for N>1), under `logs/.latency-measure.lock` + coordination `gpu.lock`. Thinking cells:
off = `enable_thinking:false`, max_tokens 40; low/medium/xhigh = `reasoning_effort`
via bench `--effort`, max_tokens 4096. **"medium" is not a distinct Basalt effort**:
the Qwen4 dialect maps medium→high (`supported_efforts=[xhigh,high,low,none]`,
`models/qwen4.py` effort_level; golden fixture render[19]). Medium cells below are
labelled `medium→high` and are the high effort under its alias name.

## ScreenSpot-v2 desktop 306, strict + fewshot — full 3×4 matrix

Strict accuracy % (lenient % / parse errors in parentheses). **[E]** = pre-existing
cell from earlier lanes (not recounted), **[N]** = measured in this lane.

| loops \ thinking | off | low | medium→high | xhigh (=on) |
|---|---|---|---|---|
| **L1** (stock) | 88.6 **[E]** (91.2 / PE24) | 71.6 **[N]** (71.6 / PE1) | 72.9 **[N]** (72.9 / PE4) | 73.9 **[E]** (73.9 / PE0) |
| **L2** | 88.9 **[N]** (90.8 / PE20) | 71.6 **[N]** (71.6 / PE0) | 72.2 **[N]** (72.2 / PE1) | **81.4 [N]** (81.4 / PE1) |
| **L3** | 88.2 **[E]** (89.2 / PE20) | 70.9 **[N]** (70.9 / PE1) | 74.5 **[N]** (74.5 / PE1) | 81.0 **[N]** (81.0 / PE3) |

Existing-cell provenance: L1×off and L1×xhigh are the gsalt-stock F fewshot cells
(`engines/results/A-eval-fewshot20261226/quality-F-off/on-fewshot-summary.json`);
L3×off is the loop-port cell from LOOP-EXPERIMENT (`/tmp/opencode/looper/ss-F-T3-off/`).
For reference the gsalt L1×low cell was 68.6% (PE0) and L1×medium→high 71.2% (PE2) —
the loop-port L1 cells above differ by +3.0/+1.7 pp, within the documented
run-to-run nondeterminism of Basalt at temperature 0 (smoke5 vs full-run divergence
in `fewshot-verdict.json`). All [N] cells ran back-to-back per loop level on one
server boot each (L1: 02:06–02:26, L2: 02:27–03:38, L3: 03:38–05:06 IST).

Reading the matrix:

- **Thinking-off column is flat**: 88.6 / 88.9 / 88.2 — loops do nothing measurable
  without thinking tokens to compress (replicates the T3-only tie).
- **low/medium columns are flat-to-noise**: L1 71.6/72.9, L2 71.6/72.2, L3 70.9/74.5.
  No loop level rescues the mid efforts back toward off-level accuracy.
- **xhigh is the only thinking column where loops move the number**: L1 73.9 →
  L2 81.4 (+7.5 pp) → L3 81.0 (+7.1 pp). L2≈L3 (1 item apart). This is the looper's
  designed effect (trained on xhigh traces; think-token compression at xhigh), and
  it still lands **7.2 pp below thinking-off** (88.6) at ~9× the item latency
  (p50 5.38 s vs 0.56 s). The L1×xhigh cell is gsalt-stock while L2/L3 are loop-port,
  so part of the +7.5 pp could be binary/nondeterminism rather than loops; the
  L2→L3 flatness bounds the pure-loop effect at ≤ the L2 step.

## Speed cost per loop level

Server-reported decode tok/s p50 from each cell's bench summary (decode window;
short-output `off` cells are window-dominated, so also give mean item latency):

| cell | decode p50 (tok/s) | latency p50 (s) | latency mean (s) | items/s (mean) |
|---|---|---|---|---|
| L1×low [N] | 291.1 | 1.02 | 1.44 | 1.06 |
| L1×medium→high [N] | 283.9 | 1.50 | 2.45 | 0.74 |
| L2×off [N] | 185.0 | 0.58 | 0.74 | 1.96 |
| L2×low [N] | 212.4 | 1.39 | 2.50 | 0.73 |
| L2×medium→high [N] | 205.2 | 1.96 | 2.85 | 0.60 |
| L2×xhigh [N] | 214.7 | 5.38 | 7.82 | 0.39 |
| L3×low [N] | 172.0 | 1.60 | 2.67 | 0.62 |
| L3×medium→high [N] | 175.3 | 2.43 | 4.92 | 0.64 |
| L3×xhigh [N] | 180.0 | 6.39 | 9.52 | 0.32 |
| L1×off [E, gsalt] | 271.1 | 0.56 | 0.71 | 2.16 |
| L3×off [E] | 149.5 | 0.70 | 0.86 | 1.68 |
| L1×xhigh [E, gsalt] | 264.1 | 1.75 | 2.64 | 1.18 |

Within-column loop-port decode cost: low 291→212→172 tok/s (L2 = 0.73×, L3 = 0.59×
of L1); medium→high 284→205→175 (0.72× / 0.62×); off 185 (L2) → 150 (L3). Pure-decode
30-step bench from LOOP-EXPERIMENT: T1 181.5 → T3 103.6 tok/s (1.75× cost). Item
latency mean scales worse than decode tok/s at thinking efforts because loop passes
also run over the visible-token decode window after reasoning.

## Repeat tendency at T=3 (the previously blocked measurement)

**Scope actually run (labelled, not silently shrunk): cycle-positive 15 cases × n=2**
(C02,C05,C06,C08,C09,C12,C14,C19,C21,C22,C24,C27,C28,C29,C30 — the 15 cases that
cycled under profile A), thinking off, temp 0.2, tools mode, 30 turns/300 s, scorer v2
primary. Batch: `evals/repeat-bench/results-looper/20261231T051315/`, complete,
68.1 min driver wall.

Why reduced scope + reduced guest RAM (both documented, neither silent):

1. Full 33×2 attempt `20261231T050631` with `OSWORLD_GUEST_RAM=2G --allow-low-ram`
   **boot-timeout** (300 s, guest never returned a screenshot) at host MemAvailable
   1.9 GiB with Basalt L3 up — same block as the two prior lanes, now with the
   guest-RAM reduction applied (provider honours `OSWORLD_GUEST_RAM`, default 4G).
2. Fresh L3 restart (host avail 3.0 GiB at boot check) + guest 2G + the sanctioned
   15-case scope **booted in 18.7 s** and ran to completion. Reduced scope was taken
   at that point because a 66-trial batch at ~1–3 GiB host headroom (avail 0.8 GiB
   after boot) risked mid-batch death with no salvageable protocol; the 15-case
   subset is exactly the A-cycle-positive set, and F/A rates below are recomputed
   on the identical subset from their stored trials (A rescored with scorer v2 on a
   copy of its batch; F from its stored v2 fields).

Result (valid trials primary: stopped != error; 3 errors: C02-t01 HTTP503 Basalt
engine-restart on first image request, C29-t01 + C21-t02 OSWorldCaptureError —
same transient classes as the F/A baselines' 4/3 errors):

| same-15 subset | T3 (this lane) | F stock (T1) | A (Holo4) |
|---|---|---|---|
| valid n | 27 | 28 | 28 |
| repeat tendency v2 | **96.3% (26/27)** | 100% (28/28) | 82.1% (23/28) |
| repeat tendency v1 | 92.6% (25/27) | 92.9% (26/28) | 89.3% (25/28) |
| strict success (done + ≥2 seeded numbers) | 29.6% (8/27) | 14.3% (4/28) | 57.1% (16/28) |
| cycle episodes v2 / trial | 2.74 | 2.54 | 1.11 |
| turns median | 25 | 19 | 24 |
| stopped mix | budget 12, done_unv. 8, no_progress 7 | — | — |

Full-scope anchors for reference: F v2 82.3% (51/62) / strict 29.0%; A v2 47.6%
(30/63) / strict 58.7% (`repeat-f-results.md`). **The subset rates must not be
compared against those full-scope numbers** — the 15 cases were selected because
they cycle under A; on this subset every model is near ceiling.

Verdict on repeat: at T=3/off, looping does **not** reduce repeat tendency. On the
identical hard subset T3 (96.3% v2, 2.74 ep/trial) sits between F-stock (100%,
2.54) and A (82.1%, 1.11) — i.e. indistinguishable from stock F within n=27/28
noise, and far from A. Strict success 29.6% vs F 14.3% is a 4-trial difference at
this n — not evidence of a loop benefit. Caveat: guest RAM was 2G vs the baselines'
4G (infra-only difference; fixture, settle, prompts, scorer unchanged; guest-side
slowness would if anything slow screenshots, not change policy).

## Verdict: any loop×thinking sweet spot?

**No.** The only cell where loops buy accuracy is xhigh (L2/L3 ≈ 81% vs L1 73.9%),
and that cell remains 7+ pp below the deployment cell (thinking-off, any loop
level ≈ 88–89%) at 7–9× the latency and 1.4–1.75× decode cost. At low/medium→high
loops are flat; at off they are flat. Repeat tendency at T3/off is unmoved vs stock
F on the hard subset. There is no (loops, thinking) combination that beats
L1×off on quality, and none that beats L2/L3×off on speed-at-off-quality. Recommendation
unchanged from LOOP-EXPERIMENT: serve nothing with `--loop-passes > 1`; keep the fork
port parked (T=1 path is the stock fast path).

## GPU handover

Profile A restored on :8080 via `engines/scripts/serve-llamacpp.sh` with
`CTX=57344 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram 2048"`
(byte-identical cmdline to the pre-swap live A, pid 2258922, captured before kill);
`/health` ok, `/v1/models` n_ctx=57344, 15,602 MiB VRAM. Locks
(`logs/.latency-measure.lock` flock + coordination `gpu.lock`) released after restore.

## Artifacts

- ScreenSpot cells: `engines/results/looper-matrix/quality-looper-L{1,2,3}-*-fewshot-{summary.json,items.jsonl,.md}` + per-cell `.log`.
- Repeat: `evals/repeat-bench/results-looper/20261231T051315/` (complete 15×2, label `looper-T3-cycle15`); failed full attempt `20261231T050631/` (boot timeout, no trials).
- Logs: `/tmp/opencode/looper-matrix/{serve-L1,L2,L3,L3b}.log`, `run_L2.out`, `run_L3.out`, `repeat-T3.log`, `repeat-T3-15.log`.
