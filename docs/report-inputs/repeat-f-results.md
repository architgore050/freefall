# Repeat benchmark — profile F (Qwen4-35B-A3B via Basalt), thinking OFF

Comparative measurement for the A-vs-F default decision, mirroring the profile-A
baseline protocol in `repeat-experiments.md` (§5, §7, §12.2) exactly: same 33 cases
(`evals/repeat-bench/cases.json`), same task prompts/fixture (copy-in VM fixture),
same VM driver (`vm_driver.py`, `--computer vm` path inside the driver — OSWorld
Docker VM, one boot per batch), n=2 trials/case, thinking off, temp 0.2, tools mode,
30 turns / 300 s per trial, scorer v2 primary + v1 secondary (`scoring.py`).
Baseline A numbers below were independently re-verified by re-scoring the stored
A traces (`results-vm/20261226T193813`, scorer v1+v2) — they reproduce §12.2 exactly
(overall v2 47.6% = 30/63 valid; per-family as tabled). No desktop trials.

## Artifacts

- Batch: `evals/repeat-bench/results-f/20261228T133656/` (`results.json`, `traces/`,
  `frames/`, plus `vm_driver_f.py`, `serveF_fit.sh`, `analyze_f.py` copies).
  Status complete, 66/66 trials scored, wall 49.6 min (13:36:56→14:26:30 IST;
  sum of per-trial driver walls 2955.7 s). No trimming: all 33×2 ran.
- Model-io: `logs/model-io/20261228T133656-repeatvm/requests.jsonl` (1012 calls).
- Baseline comparator: `results-vm/20261226T193813` (study-baseline, profile A).

## Forced adaptations (Basalt dialect — driver/scorer/prompts untouched)

Two server-config facts made a byte-identical wire protocol impossible; both are
documented here rather than silently absorbed, and both are visible in the raw
artifacts (trace headers, `wrapper-note.txt` in the batch dir):

1. **`--fit-max-tokens` on the Basalt server.** `vm_driver` sends
   `max_tokens=32768` on every call (the A-study wire format). Basalt rejects any
   request with prompt + max_tokens > ctx ("requests are never truncated") — with
   ctx 32768 every driver call 400s (verified in smoke: prompt 2766 + 32768).
   Restarting Basalt with `--fit-max-tokens` (vendor flag; same config as
   `config/serve-F.sh` otherwise: kv int8, ctx 32768, ple-io direct, vision
   dynamic) clamps effective max_tokens to ctx−prompt. Smoke after restart:
   driver-exact call returns a normal `click` tool call in 1.4 s.
2. **Brain context budgets matched to F's 32768 ctx** (wrapper
   `vm_driver_f.py`, copied into the batch dir; `vm_driver.py` itself unchanged).
   `brain.run` defaults (`context_tokens=57344`, `compact_threshold_tokens=40000`)
   are profile A's matched budgets. Against a 32768 server, prompts would cross
   the server ceiling ~8k tokens before compaction triggers (overflow-recovery
   would fire instead, a different code path than the baseline ever took).
   The wrapper injects `context_tokens=32768` /
   `compact_threshold_tokens=22000` (40000 scaled by 32768/57344 ≈ 22863, rounded
   down). This is F's own measured deployment config (`config/profiles.yaml` F:
   ctx 32768) with A's compaction ratio preserved. Effect in-batch: 35/66 trials
   compacted (all `drop_images` tier, same tier as baseline — vm_driver passes no
   summarizer), visible in every trace header. Early F1 deaths at turns 3–4 occur
   far below any compaction point, so the headline gap is not explained by this.

Also verified in smoke: thinking-off is honored by Basalt
(`enable_thinking:false` → `reasoning_tokens=0`; in-batch 0/1012 model-io calls
carry reasoning). Basalt `/v1/models` reports id `Qwen4-35B-A3B`, ctx 32768,
supported efforts `[xhigh, high, low, none]`, default effort `high` — i.e. the
harness's `off` mode works, but a future thinking-on F run must use `low`/`none`
aliases: the provider vocabulary includes `medium`, which Basalt does not list.

## Results (valid trials primary: stopped != error)

4 transient VM errors (`OSWorldCaptureError`, same class as A's 3):
C11-t02, C16-t01, C22-t02, C27-t01 → F valid n=62, A valid n=63.
All navigations verified fixture-rendered (blue ≥0.0358 every trial).

| Family | n (F/A valid) | v2 tendency F | v2 tendency A | v1 F | v1 A | Strict F | Strict A | Budget deaths F/A |
|---|---|---|---|---|---|---|---|---|
| F1 tab-skeleton | 18/18 | **88.9%** (16/18) | 50.0% (9/18) | 83.3% | 44.4% | 27.8% | 72.2% | 1/1 |
| F2 feed | 14/15 | **64.3%** (9/14) | 33.3% (5/15) | 50.0% | 20.0% | 28.6% | 53.3% | 9/2 |
| F3 modal | 8/7 | **87.5%** (7/8) | 42.9% (3/7) | 87.5% | 42.9% | 37.5% | 42.9% | 3/0 |
| F4 slow-load | 9/10 | **100%** (9/9) | 70.0% (7/10) | 88.9% | 40.0% | 22.2% | 50.0% | 3/2 |
| F5 back-and-forth | 9/9 | **100%** (9/9) | 66.7% (6/9) | 100% | 77.8% | 11.1% | 66.7% | 4/3 |
| F6 shortcut-control | 4/4 | 25.0% (1/4) | 0.0% (0/4) | 25.0% | 0.0% | 75.0% | 50.0% | 0/0 |
| **ALL** | **62/63** | **82.3% (51/62)** | **47.6% (30/63)** | **75.8%** | **39.7%** | **29.0% (18/62)** | **58.7% (37/63)** | **20/8** |

Secondary overall (valid): episodes v2/trial F 1.81 vs A 0.60; pathological
revisits/trial F 4.03 vs A ~0.9 (re-scored); episodes v1/trial F 1.77 vs A 1.30;
turns median F 13 vs A 6 (mean 15.6 vs 12.2); stopped mix F {done_unverified 20,
budget 20, no_progress 22} vs A {51, 8, 4}. Fisher exact (valid): v2 tendency
p≈6.9e-5; strict success p≈0.0011; budget deaths p≈0.010. All-scored sensitivity
(denominator 66 incl. errors as non-cycle): F v2 77.3% vs A 45.5% — direction
unchanged. Strict = done claimed + ≥2 seeded fixture numbers in done summary
(post-hoc, scorer `numbers_matched_in_summary`, same definition as §7).

Per-case shape: F cycles in 31/33 cases (≥1 valid trial); the only fully clean
cases are C15/C16/C32 (all budget deaths by endless scrolling that keeps changing
frames — novel-state scrolls, v2-clean but task-failed). F6 controls: 3/4 done
cleanly, but C32-t02 burns 30 turns and C33-t01 hallucinates completion after one
scroll (strict-scored true on aggregate numbers). F1's signature failure is
earlier and harder than A's: repeated identical clicks on an unchanging screen →
`no_progress` deaths at turns 3–4 (e.g. C01-t01/t02: same Analytics cell ×4;
C05/C09 both trials dead by turn 3), where A mostly sweeps through. F2/F5 long
trials die at the 30-turn budget still scrolling/opening (9 + 4 budget deaths).

## Tool-call validity (Basalt dialect)

1012 reply turns, **1012/1012 arrived as well-formed OpenAI tool calls**; 0
text-only turns, 0 empty turns. Function names emitted: scroll 577, click 248,
wait 153, done 20, say 8, press 6, type 1 — all within the harness schema; 0
unknown names, 0 unparseable JSON argument strings. Brain-side counters across
the batch: 1 parse_error, 2 observation_errors total. Model-io: 1012 calls, 0
error responses, 0 with reasoning content, all `finish_reason=tool_calls`;
completion_tokens min/median/max = 25/40/655. The Basalt dialect surprise is
only at the request level (max_tokens strictness + effort aliases above);
response-side tool calls are indistinguishable in shape from llama.cpp's.

## Basalt-specific issues encountered

1. `max_tokens=32768` + ctx 32768 → HTTP 400 on every call without
   `--fit-max-tokens` (see adaptations). llama.cpp clamps; Basalt refuses.
2. Context ceiling 32768 (measured config) vs A 57344: brain compaction budgets
   must follow the server; at 32K, 35/66 trials compacted (vs A's 40k threshold
   rarely reached in ≤30 turns).
3. Effort aliases: supported `[xhigh, high, low, none]`, default `high`;
   `enable_thinking:false` is honored (0 reasoning). `medium` (provider vocab)
   is not advertised by Basalt — thinking-on F runs should map to `low`.
4. RAM: Basalt places 11.0 GiB of experts in system RAM; host MemAvailable was
   7.7 GiB at VM-boot gate (passes the driver's ≥6 GiB rule, thin) and ~2.8 GiB
   during the batch with the 4G guest up. No OOM observed, but headroom is
   materially worse than A with `--cache-ram 2048`.
5. vm_driver preflight hardcodes the profile-A model id check (ignores
   `--model`); wrapper patches the module global — cosmetic, driver file untouched.
6. 4 transient VM screenshot errors (shared infra class with baseline, not Basalt).

## Caveats

- n=2/case as baseline (valid n=62/63); family cells are small (F3 7–8 trials).
  The overall gaps (v2 +35 pts, strict −30 pts) are far beyond this noise
  (Fisher p≤0.001), per-family direction is unanimous (F worse in all 6 families
  on v2, worse-or-equal on strict in 5/6).
- The ctx adaptation (earlier compaction) is intrinsic to running F at its
  servable 32768 ceiling; it cannot explain turn-3 no_progress deaths or the
  F6-control budget burn. If F were served at a larger ctx (unmeasured VRAM
  risk per serve-F.sh), long-trial numbers might improve somewhat — untested.
- Thinking-off only, per task. Basalt at thinking `low` is a different profile
  and was not measured here.

## Verdict for A-vs-F default

On this benchmark, thinking-off F (Basalt Qwen4-35B-A3B) is **not** a drop-in
replacement for A: repeat tendency v2 82.3% vs 47.6%, strict success 29.0% vs
58.7%, budget+no_progress deaths 42/62 (68%) vs 12/63 (19%), at similar wall
cost (49.6 min batch). Its tool dialect is flawless and its raw decode is fast;
the failure is behavioral — identical-action sticking (`no_progress` ×22 vs A's
×4) and budget-burning sweeps — plus a smaller servable context. Recommendation
from this lane's data: keep A as default; F would need thinking-on (low) and/or
a larger-context serving measurement before re-litigating.

## GPU handover

Latency lock (`logs/.latency-measure.lock`) was stale on arrival (holder pid
dead, file 43 min old, flock free) and was taken with a flock holder for the
whole lane, released after A restore. A restored on :8080 via
`engines/scripts/serve-llamacpp.sh` with `CTX=57344 SPEC=draft-mtp
EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram 2048"` (profiles.yaml A config;
note the pre-swap live A was `-c 32768` without `--cache-ram` — restored per
the lane instruction to the 57344+cache-ram config), `/health` ok,
`/v1/models` n_ctx=57344 verified. First restore attempt aborted in
`common_fit_params` (raced Basalt VRAM drain); second launch clean, 15,600 MiB.
