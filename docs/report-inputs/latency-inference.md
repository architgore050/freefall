# Latency inference — provider segment measurement (LATENCY-INF lane)

Date: 2026-12-28. Lane: LATENCY-INFERENCE (server-timings segment of
`latency-logging-design.md`). Branch `lat-inf` in
`~/projects/ai-stack/apps/freefall-lat-inf`, instrumentation commit below;
this doc + data were committed after the batch.

## What was implemented (my segment only)

Design: `docs/report-inputs/latency-logging-design.md` §§1–5. Scope here is
the **provider segment**; brain-side per-turn records are a later lane.

- `src/freefall/provider.py`: `chat(..., on_timings=...)` — called once per
  successful call with one record (`_timings_record`): server `timings`
  verbatim (`prompt_ms`, `predicted_ms`, `prompt_n`, `cache_n`,
  `predicted_n`, `draft_n`, `draft_n_accepted`), `usage`, harness-side
  `time.monotonic_ns()` stamps (`send_ns` = first attempt, `recv_ns` =
  successful attempt), `client_prep_ms`, `harness_http_ms` (summed over
  attempts), `retry_wait_ms`, `attempts`, derived `server_residual_ms`
  (= http − prompt − predicted; durations only, clocks never mixed) and
  the flattened design fields (`server_prompt_ms`, `cache_n`,
  `prompt_tokens`, …). Absent server fields are `None`, never 0.
  Tools mode also returns `timings`. Model-io `requests.jsonl` payload is
  **unchanged** (design §1: sidecar-only in v1; verified below — response
  keys remain `content/finish_reason/reasoning/tool_calls/usage`).
- `src/freefall/cli.py`: `_provider_latency_sink` appends one
  `{"v":1,"kind":"provider_call","turn":N,"ts":…}` JSONL record per call,
  never raising (stderr once on failure). Wired in `_Session.chat`
  (path derived from trace: `<trace-stem>.latency.jsonl`, printed in the
  banner), the evalharness-live chat (`runs/<stamp>-evalharness.latency.jsonl`,
  printed), and `_summarizer` (negative turns).
- Tests: 5 new in `tests/test_provider.py` (deterministic-clock stamp math,
  retry folding, missing-timings nulls, tools-mode return, sink JSONL +
  never-raises). Full suite: **229 passed**
  (`umask 022 && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider`).

Idle-gap inputs are exactly `send_ns`/`recv_ns` per call; the derivation
(design §4.4) is `idle_gap_ms(n) = (send_ns_n − recv_ns_{n−1}) / 1e6`,
computed in the analysis below, not in provider code.

## Measurement protocol (as executed)

- **Lock**: `~/.local/share/agent-coordination/resources/gpu.lock`. Acquired
  12:40–13:35 contention with the other latency lanes rotating through it
  (tool-host → tool-vm → harness-live2). At 13:35 the harness-live2 lock
  was 42 min old (>30 min stale threshold), the slot idle, and profile A
  restored (see below), so it was stolen per protocol, held for the whole
  batch, and released on exit (`lat-inf … workload=evalharness-baseline`).
- **Wrong-server guard**: at ~12:51 the harness lane had swapped `:8080`
  to basalt serving Qwen4-35B-A3B (~12:51–13:27, slot actively
  processing). No measurement was taken against it. The batch script
  aborts unless `/v1/models` id == the profile-A GGUF path, and was only
  run after A was verified served again (~13:27:29). I did not restart or
  switch any server. Note the restored A reported `n_ctx=32768`
  (`/props` default) vs 57344 at design-probe time — context was nowhere
  near either ceiling in this workload (max 1141 prompt tokens).
- **Pre-flight**: `/health` ok, `/v1/models` = profile-A GGUF path,
  `total_slots=1`, GPU 14,568 MiB used by llama-server, no other freefall
  driver processes. One probe parse hiccup recorded honestly in
  `probes-before.txt` (`/slots` shape error on the pre-flight read);
  slot idleness was independently observed idle for 7+ min before the
  steal and `is_processing=false` after.
- **`/metrics`**: probed before and after per brief; both **501**
  ("does not support metrics endpoint. Start it with `--metrics`") —
  unavailable on this llama-server, exactly as design §1 states. Not used.
- **Batch** (one lock hold = design §6 Workload A back-to-back passes;
  pass1 13:35:04, pass2 13:35:17 IST, both exit 0):

```bash
cd ~/projects/ai-stack/apps/freefall-lat-inf   # worktree venv per brief
.venv/bin/freefall evalharness --live \
  --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off \
  --ablation baseline \
  --out runs/latency-inf-20261228T133504/pass{1,2}.jsonl
```

  Same invocation as the recorded baseline (`live-eval-runs.md`) plus
  `--ablation baseline` and a per-pass `--out`; DryRun executor, thinking
  off, text-only (baseline has no frames by design — capture/settle are
  absent, which is the point of Workload A). All other flags are current
  code defaults.

- **Outputs**: 6 rows/pass (verb 1/6 each pass — plumbing-grade n=6, the
  latency records are the subject here); 22 provider calls/pass;
  model-io dirs `logs/model-io/20261228T133504-evalharness/` and
  `…133517-evalharness/` (22 calls each, 0 errors, no retries —
  `attempts=1`, `retry_wait_ms=0` on all 44 records; no summarize calls).
  Cross-check: latency `cache_n`/`prompt_tokens` match model-io
  `usage…cached_tokens`/`prompt_tokens` on **44/44** calls.

## Results (n=22 calls/pass, 44 combined; percentiles linear-interpolation)

| segment (ms) | pass1 p50 / p95 / max | pass2 p50 / p95 / max | combined p50 / p95 / max |
|---|---|---|---|
| `server_prompt_ms` | 262.8 / 347.2 / 1384.1 | 239.0 / 264.6 / 271.1 | 245.4 / 324.0 / 1384.1 |
| `server_predicted_ms` | 208.6 / 619.5 / 852.9 | 119.2 / 283.8 / 398.4 | 170.9 / 490.6 / 852.9 |
| `harness_http_ms` | 506.2 / 1111.8 / 1565.7 | 378.8 / 525.3 / 640.5 | 414.6 / 921.5 / 1565.7 |
| `server_residual_ms` | 3.3 / 4.5 / 6.3 | 3.3 / 3.5 / 6.4 | 3.3 / 4.4 / 6.4 |
| `client_prep_ms` | 0.017 / 0.026 / 0.037 | 0.017 / 0.018 / 0.024 | — |

Raw per-call records: `latency-inference-data/evalharness-baseline-pass{1,2}.latency.jsonl`;
full stats (min/mean, correlations, per-turn tables): `…/stats.json`.

### Server segments

- The pass1 prompt max (1384.1 ms) is the **cold first call**: `cache_n=0`,
  `prompt_n=924` (full system prompt processed). Remove it and pass1
  prompt p95 is ~347 ms, max 348 ms.
- Warm `prompt_ms` has a hard floor: subsequent turns process only
  `prompt_n`=36–86 new tokens yet cost 233–348 ms (pass1) / 233–271 ms
  (pass2) — fixed per-call cost dominates, matching the design's warm-probe
  note (§1). `prompt_ms` tracks `prompt_n` (r=0.99 pass1 with the cold
  point, r=0.74 pass2), not total context (r=−0.15 / +0.54).
- `predicted_ms` tracks reply length (`predicted_n` 2–19): pass1 replies
  ran longer (mean completion higher) than pass2. MTP draft acceptance
  88/432 (pass1) and 92/472 (pass2) drafted tokens.
- `server_residual_ms` is single-digit on every call (mean 3.5/3.4 ms) —
  localhost queue+transfer+JSON, as the design predicted. It is **not**
  TTFT (no streaming/first-token timestamp exists in this wire format).

### Cache behaviour across turns

- First call of pass1: `cache_n=0`. Every later first-in-task call
  (tasks 2–6, both passes): `cache_n=901` — the shared system-prompt
  prefix survives across tasks. Cache share of first-in-task prompts
  ≈98% (pass2; pass1 excluding the cold call).
- Subsequent turns within a task: cache share ≈95% (`cache_n` 926→1103 as
  history grows; `prompt_n` only the new turn's tokens). No compaction
  fired (contexts ≤1141 tokens), so no FM-1/FM-2 collapse was exercised.
- Pass2 first call: `cache_n=920`, `prompt_n=4`, `prompt_ms=143.0` — the
  prefix cache persisted across the 13 s between passes (design §6
  acceptance `pass2 cache_n ≥ pass1` holds per-call-position; pass2
  prompt p95/max drop accordingly).

### Idle gaps (design §4.4 formula, from the stamps)

`idle_gap = send_n − recv_{n−1}`, classified by whether call n starts a
new task (task boundaries from the eval rows' turn counts):

| gap class | n | p50 | p95 | max | mean |
|---|---|---|---|---|---|
| within-task (turn n>1) | 32 | 0.326 ms | 0.410 ms | 0.545 ms | 0.344 ms |
| cross-task (first call of tasks 2–6) | 10 | 0.565 ms | 0.631 ms | 0.644 ms | 0.561 ms |

Within-task, this whole interval (brain parse + DryRun executes + history
append + queue wait) is **≤0.55 ms** in the text-only baseline — the
provider-side bound on harness overhead between turns; splitting it
(parse vs exec vs history) is the brain lane's segment work. Cross-task
gaps additionally carry task teardown/setup and are still sub-ms.

### Growth with context

Prompt context grew 919→1141 tokens across turn-in-task 1→5 (means by
turn, both passes pooled: 922/971/1027/1082/1117) while warm `prompt_ms`
showed no monotone growth (per-turn means 212–324 ms excluding the cold
first call) because the *new-token* count
(`prompt_n`) did not grow — prefix cache absorbed the growth. This
workload (≤5 turns, text-only, ~1.1k tokens) does **not** exercise
long-context growth; that needs Workload B / compaction-scale runs.

## Caveats

- n=22/pass is small by design (design §6); percentiles are descriptive.
- One batch, one profile (A), thinking off, temperature 0.2 (provider
  default), DryRun — no portal/capture/settle/TTS time exists here.
- Server was restored mid-session by another lane (basalt interlude);
  measurements were taken only in the verified-A window above.
- `idle_gap` proxies "server finished" with harness `recv` (design §4.4);
  the pure server-idle remainder needs the brain lane's sub-segments.

## Data files (`docs/report-inputs/latency-inference-data/`)

`evalharness-baseline-pass{1,2}.latency.jsonl` (raw provider records),
`…pass{1,2}.rows.jsonl` + `.summary.md` (eval rows), `stats.json`
(analysis), `probes-before.txt`, `probes-after.txt`, `pass{1,2}.log`.
Model-io ground truth: `~/projects/ai-stack/logs/model-io/20261228T133504-evalharness/`
and `…133517-evalharness/` (0600, not committed).
