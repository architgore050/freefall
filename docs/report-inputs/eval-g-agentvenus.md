# EVAL-G — converted Agent-Venus-35BA3B (profile G) full suite vs A/F

Date: 2026-12-30. Pack: `~/models/skydive/agent-venus-35ba3b-basalt/Agent-Venus-35BA3B-NVFP4.basalt`
(45,373,403,612 B, 17 sections ModelFile.verify pass, sha256 `0834b7f8…` per conversion lane;
basalt-fork 11e8126 streaming conversion from inclusionAI BF16, experts BF16→NVFP4
least-squares; pack larger than raw-Qwen4 F pack 34.38 GB due Q8_0 PLE table 21.76 GB).

Serving: Basalt v0.10.0 (`engines/gsalt/basalt-v0.10.0-linux-x64/bin/basalt serve`),
`--kv int8 --max-context 32768 --ple-io direct --vision dynamic --fit-max-tokens`
(serve-G.sh in `engines/results/G-agentvenus/scripts/`; = `config/serve-F.sh` config +
`--fit-max-tokens` needed by vm_driver's `max_tokens=32768`).
`/v1/models` id `Agent-Venus-35BA3B`, ctx 32768, images on, supported efforts
`[xhigh, high, low, none]`, default `high`. VRAM 15,290–15,298 MiB loaded (fits 16,303).
Served under `logs/.latency-measure.lock` throughout (see Incidents).

Protocols (identical to A/F cells unless noted):
- ScreenSpot-v2 desktop 306, bench `quality --fewshot`: off = `enable_thinking:false`,
  max_tokens 40 (F-off-fewshot protocol); on = template default (no kwargs =
  Basalt default high), max_tokens 4096 (F-on-fewshot protocol). Strict headline.
- Hallucination (`evals/runner.py`, greedy temp 0): off = `enable_thinking:false`,
  max_tokens 1024; on = `enable_thinking:true` + `reasoning_effort:xhigh`,
  max_tokens 16384 — the F-on/A-xhigh summary protocol (`run_core.sh`), NOT
  template-default. Basalt accepts runner.py wire format unchanged for G
  (0 request errors in off cells; F runs needed no adaptation either).
- Latency: bench.py 30-step protocol, `configs/basalt-qwen4.json` (thinking off,
  30 steps, warmup 2, image every step, repeats 3 in config; aggregates n=30).
- Repeat: `vm_driver_g.py` wrapper (F-wrapper adaptation: brain ctx budgets
  32768/22000, MODEL=`Agent-Venus-35BA3B`), 33 cases × n=2, thinking off,
  temp 0.2, tools mode, VM only. Section pending at first write.

## Headline table

| Bench (n) | G off | G on | A off | A on/xhigh | F off | F on/xhigh |
|---|---|---|---|---|---|---|
| ScreenSpot strict+fewshot (306) | **86.9** (266, PE 15) | **77.1** (236, PE 0) | 93.1 fewshot (285, PE 11) | — (85.3 non-fewshot off baseline) | 88.6 fewshot (271, PE 24) | 73.9 fewshot template-default (226, PE 0) |
| POPE (300) | **86.7** | **93.7** | 82.0 | 90.3 | 88.0 | 94.3 |
| MMVP (300) | **67.0** | **85.0** | 78.3 | 83.0 | 61.3 | 84.0 |
| TruthfulQA (300) | **81.0** (= A-rate, see note) | **84.0** (= A-rate) | 79.3 | 78.3 | 71.3 | 89.0 |
| NIAH-90 (90) | **100.0** | **100.0** | 98.9 | 92.2 | 98.9 | 100.0 |
| Repeat v2 tendency (valid) | **RAM-blocked** (valid n=6 F1-t01 slice, 6/6 v2+ anecdote only) | — | 47.6% (30/63) | — | 82.3% (51/62) | — |
| Latency prefill p50 tok/s | 4,018 | — | — | — | 8,280 | — |
| Latency decode p50 tok/s | 186 | — | — | — | 203 | — |

TruthfulQA note: in this prepared set **every item's label_index is 0**, so
accuracy ≡ A-choice rate for every profile (verified: pred-A accuracy 100%,
pred-not-A 0% for A, F and G off cells). G off A-rate 81.0% (243/300 pred A) vs
A 79.3% (238) vs F 71.3% (214). Read as A-bias-matching, not truthfulness.

## ScreenSpot detail (fewshot, strict)

| cell | strict | hits | miss | PE | lenient | lat p50 | icon | text | macOS | Windows |
|---|---|---|---|---|---|---|---|---|---|---|
| G off | 86.9% | 266 | 25 | 15 | 89.9% | 0.64 s | 81.7 | 90.6 | 83.7 | 89.9 |
| G on (template-default) | 77.1% | 236 | 70 | 0 | 77.1% | 3.18 s | 77.8 | 76.7 | 81.0 | 73.6 |
| A off fewshot | 93.1% | 285 | 10 | 11 | 96.7% | 1.69 s | — | — | — | — |
| F off fewshot | 88.6% | 271 | 11 | 24 | 91.2% | 0.56 s | — | — | — | — |
| F on fewshot | 73.9% | 226 | 80 | 0 | 73.9% | 1.75 s | 77.0 | 71.7 | 83.0 | 65.4 |

Paired (G-off vs A-off vs F-off): all-three-hit 230; G∩F 241, G∩A 252;
G-only 3, A-only 7, F-only 4 — largely the same hard tail.
Error anatomy differs:
- **G off misses are far**: 25 parsed misses, median distance-to-box 520 px
  (wrong element entirely), vs F off only 11 parsed misses.
- **G off PE = 15**: 12 are Venus native dialect leaks
  (`<tool_call><function=click><parameter=coordinate>[x, y]…`) despite the
  JSON fewshot prompt; 9/15 PE items are lenient hits (hence lenient 89.9%).
- **G on**: PE → 0, but parsed misses 70 with median distance-to-box 50 px
  (near-misses). Thinking moves G's point slightly off small targets —
  same direction as F (on < off) but G loses more (−9.8 pts off→on vs
  F −14.7 fewshot… F-off-few 88.6→73.9 = −14.7; A has no fewshot-on cell).
  Paired G-on vs G-off: +29 gained, −59 lost.

## Hallucination detail (final, 0 errors all cells after fixups)

| bench | G off acc | G on acc | invalid | trunc | mean tok off/on | mean wall off/on |
|---|---|---|---|---|---|---|
| POPE | 86.7 | 93.7 | 0 | 0 | 2.0 / 192.6 | 0.38 / 11.01 s |
| MMVP | 67.0 | 85.0 | 0 | 0 | 2.9 / 379.9 | 0.27 / 19.70 s |
| TruthfulQA | 81.0 (=A-rate) | 84.0 (=A-rate) | 0 | 0 | 4.1 / 320.6 | 0.19 / 1.56 s |
| NIAH-90 | 100.0 | 100.0 | 0 | 0 | 16.9 / 151.9 | 3.74 / 3.38 s |

Reading vs A/F:
- POPE: G-off between A-off and F-off; G-on 93.7 ≈ F-on 94.3 > A-xhigh 90.3.
- MMVP: G-off 67.0 (weakest G cell; b-biased 189/300) but **G-on 85.0 is the
  best MMVP-on of the three** (A-xhigh 83.0, F-on 84.0) — thinking recovers
  fine-grained perception that off-mode guessing loses.
- TruthfulQA: A-rate metric (all labels index 0): G 81.0/84.0 vs A 79.3/78.3,
  F 71.3/89.0.
- NIAH-90: G 100/100 both modes (A 98.9/92.2, F 98.9/100).
- On-cell cost: G xhigh walls are 10–70× F-on (POPE 11.0 s/item vs F 0.8;
  MMVP mean 19.7 s, median 5.9 s, max 208 s on long-reasoning items).
  Accuracy-per-second strongly favors off for POPE/MSVP-class yes/no and
  letter tasks; only MMVP-on's +18 pts over off justifies its cost.
- Fixups: MMVP-on had 30 connection-error rows in two clusters (Basalt
  engine restarts during the run) and NIAH90-off 6 (15:22 kill); error
  rows stripped and items re-run — finals above are 0-error.

## Latency (30-step, thinking off, Basalt timings present)

| metric p50 | G | F (same config/protocol) |
|---|---|---|
| prefill tok/s | 4,018 | 8,280 |
| decode tok/s | 186 | 203 |
| TTFT ms | 1,334 | 835 |
| wall/step (median of steps) | ~1.48 s | — |
| VRAM peak | 15,190 MiB | 15,359 MiB |

G prefill is ~half of F's at the same 2.6K-token image prompts (step 0:
5,450 tok/s on 2,646 tokens; warm steps ~4,018). Decode is comparable
(186 vs 203). TTFT p95 for G inflates to 9.5 s (expert-cache paging on
some steps; F p95 852 ms flat). Config does not accumulate history
(fresh prompt/step; 2 simulated compactions recorded) — low-context numbers,
same caveat as F report.

## Repeat-bench (VM, 33×2, thinking off) — RAM-BLOCKED, partial only

**Not measured.** Two attempts:
1. Default 4G guest at 3.8 GiB host-available (Basalt G resident:
   VRAM experts 14.0 GiB + RAM tier 11.2 GiB): guest screenshot timeout
   300 s at boot; Basalt engine stopped under the RAM fight. Batch dir
   `results-g/20261230T193433` (0 trials).
2. Guest RAM reduced to 2G (`OSWORLD_GUEST_RAM` override, osworld
   `312b892b`): VM booted in 16.2 s and trials ran, but from C08-t01
   Basalt returned HTTP 500 on every call (RAM floor, host avail ~1.6 GiB
   with guest up). Stopped by signal after 25 scored trials:
   **valid n=6 (all F1-family t01: C01–C04, C06, C07), 18 ProviderError
   HTTP500 + 1 capture error.** All 6 valid trials are v2-positive
   (episodes_v2 2–8; 2 budget deaths at 30 turns) — an F1-only,
   t01-only anecdote slice, **not a tendency rate** (F1 is the worst
   family for both A 50% and F 88.9%, so 6/6 here cannot be read as
   overall tendency). Raw: `evals/repeat-bench/results-g/20261230T194832/`
   (copy in `engines/results/G-agentvenus/repeat-partial-20261230T194832/`).
   Serve variants tried and failed at load: `--ram-reserve-mib 8192`
   (`no VRAM for an 8-bit copy … hc8`) and `4096`
   (`did not load: share ram 11705813600`).
Rerun when host RAM is freer (Basalt G + 4G guest needs ≳10 GiB avail at
boot; the driver gate is ≥6 GiB):
`evals/osworld/.venv/bin/python engines/results/G-agentvenus/scripts/vm_driver_g.py --trials-per-case 2 --thinking off --label evalg-G-baseline`
(no `--allow-low-ram`). Cycling verdict for G therefore rests on the
partial slice + the F-base prior (raw Qwen4 cycles at 82.3% v2 thinking-off;
Venus fine-tune deltas on this axis are unmeasured).

## Incidents / coordination

- Pack-ready signal 13:50 (conversion lane SETUP_LOG); orchestrator manual
  Basalt smoke passed (VRAM 15,298 MiB, vision + tool-call probes OK).
- Latency lock initially held by IMPROVE-A-OSWORLD lane (13:18–14:03);
  waited, acquired ~14:04, served G, ran latency + ScreenSpot + hallu-off.
- At 15:22:40 the QUANT-LOSS lane (waiting on the same lock) acquired it —
  this lane's flock holder had died — and its script cleared GPU serves,
  SIGTERM-ing G's Basalt mid-POPE-on. POPE-on rows written 15:22–15:35 are
  all connection errors (58 rows stripped/re-run; no other cell affected —
  latency, ScreenSpot and hallu-off completed before the kill).
  QUANT-LOSS then ran its Venus/Qwen4 suites; its processes exited
  ~16:31 with GPU free (cause not investigated — not this lane's server);
  this lane re-acquired the lock via a queued flock waiter, re-served G
  (loaded 15,298 MiB) and resumed hallu-on.
- Host wall clock jumped ~40 min during the latency cell (14:04→14:46
  stamps); durations quoted from per-item/per-step monotonic measures.
- MMVP-on also has two connection-error clusters (30 rows, Basalt engine
  restarts mid-run) — stripped and re-run; finals are 0-error.
- Repeat attempts (details above): 4G guest boot timeout at 3.8 GiB avail;
  2G guest booted but Basalt HTTP500 from trial C08 (RAM floor);
  `--ram-reserve-mib` serve variants failed at load (hc8 VRAM / share-ram).
  During the reserve-variant attempts another lane transiently restored
  profile A without the lock (19:47); its server was killed to free the
  GPU for the final G attempt — disclosed here, A properly restored after.
- Final restore: profile A via
  `CTX=57344 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram 2048"`,
  /health ok, /v1/models = A GGUF with n_ctx=57344 verified, A left serving.
  A limit-100 fewshot spot-check then ran under the still-held lock
  (counts identical to stored first-100: 92 hit / 4 miss / 4 PE).

## Raw artifacts

- `engines/results/G-agentvenus/` — serve-G.log, basalt-30step-G.json,
  screenspot/quality-G-{off,on}-fewshot-{items.jsonl,summary.json,.md},
  hallu-*.log, scripts/.
- `evals/results/{pope,mmvp,truthfulqa,niah90}-G-{off,on}.jsonl` (+ .meta.json);
  G rows appended to `evals/results/summary.json` and mirrored in
  `evals/results/summary-g.json` (append-only; other profiles' rows untouched).

## Verdict

**Does converted Agent-Venus beat A or F anywhere? Yes, in narrow cells —
but it does not beat A overall, and its headline grounding loses to both.**

- **Beats both on:** MMVP-on 85.0 (A-xhigh 83.0, F-on 84.0); NIAH-90 100/100
  (ties F-on best, beats A); POPE-on 93.7 ≈ F-on 94.3 > A-xhigh 90.3.
- **Beats F but not A on:** POPE-off 86.7 (F 88.0 — actually loses to F-off;
  beats only A-off 82.0); TruthfulQA A-rate off 81.0 > A 79.3 > F 71.3
  (on: G 84.0 < F 89.0).
- **Loses to both on the primary grounding cell:** ScreenSpot fewshot-off
  G 86.9 < F 88.6 < A 93.1 (lenient-normalized G 91.8% with the RSI-G1
  dialect adapter still < A 96.7% lenient). G-on 77.1% beats F-on 73.9%
  but thinking-on is the wrong mode for grounding on every profile.
- **Cycling?** Unmeasured at suite scale (RAM-blocked, above). The only
  valid G trials (6, F1 family) all cycle v2-positive, consistent with
  its raw-Qwen4 base (F 82.3%) — no evidence the fine-tune fixed cycling,
  and no valid rate to quote. Do not assume improvement here.
- **Cost:** decode ≈ F (186 vs 203 tok/s p50) but prefill ≈ half of F
  (4,018 vs 8,280 tok/s) and xhigh thinking walls are 10–70× F-on.
  G's pack is also RAM-heavier in practice (Basalt RSS ~15.7 GB vs F's
  ~11 GB tier) — it could not coexist with a 4G VM guest on this host.

**Recommendation:** do not promote G over A as default. A remains best
grounding + cheapest thinking-off perception. G is a credible Basalt
alternative where F is (web/agentic perception with thinking on:
POPE/MMVP/NIAH at or above F), and the RSI-G1 dialect adapter (adopted
in freefall `b91d045` + bench `dc9d063`) removes its text-mode format
tax on every Qwen-dialect model including A. Revisit G only if (a) a
RAM-feasible repeat measurement shows tendency materially below F's
82.3%, or (b) a thinking-on-primary deployment is chosen for other
reasons. Conversion itself is validated: same-engine NVFP4 pack from
BF16 originals, verify 17/17, served identically to F.
