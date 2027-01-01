# Latency harness lane (LATENCY-HAR) — brain-loop instrumentation + measurement

Worktree `apps/freefall-lat-har`, branch `lat-har`, commit `9946973`.
Design: `latency-logging-design.md` (this directory). This lane owns the
**brain** segments (§2 #0a queue-wait/compact, #6 parse, #7 per-command
exec around `execute()`, #8 settle, #9 capture aggregates, #10 observe,
#11 history, #12 total/idle/unaccounted) plus cli/evalharness plumbing.
Provider-owned segments (send/recv stamps, `client_prep_ms`,
`harness_http_ms`, server `prompt_ms`/`predicted_ms`/`cache_n`, residual)
belong to the provider lane: brain accepts an optional `on_timings` chat
callback (same inspect pattern as `on_usage`; cli chat wrappers forward it
only when `provider.chat` accepts it) and copies those fields when present.
**Until that lane merges, `server_*`/`client_prep_ms` are null below and
`harness_http_ms` is brain's around-the-chat-call fallback** (includes cli
wrapper + HTTP + server; do not read it as server time).

## Implementation (behavior-identical)

- `brain.run(..., latency_path=None, latency_header=None)`: explicit path
  wins, else derived from `trace_path` (`<stem>.latency.jsonl`); one
  `kind:"header"` at start, `kind:"turn"` per completed turn (incl.
  early-return turns: done/answer/prose/no_progress) and `turn:0` for the
  initial frame; `server_call` emitted for a provider-timed overflow
  first attempt. Sink errors are swallowed (stderr once) and never break
  a turn. Absent segments are `null`, never 0; settle sleeps are inside
  `settle_ms` only, captures inside settle are also summed in
  `capture_ms` (nested, §2 note), image encodes are in `observe_ms`
  (subtracted from `history_ms`), refused commands keep
  `executed:false, tool_exec_ms:null`.
- Timed sites: parse (text `parse()` / tool-call conversion), every
  `execute()` dispatch (parsed commands, errored commands, synthetic
  `say`, `done`), settle fixed sleep+capture and stable poll loop
  (sleeps+captures+fingerprints), every brain `capture()` call
  (initial/guard/polls; count+sum), fingerprint/digest/gradient +
  cycle/no-progress checks + trace `record()` writes → `observe_ms`,
  `_append_history` → `history_ms`, compaction check block → `compact_ms`
  (nested in `harness_queue_wait_ms`), `turn_complete` mark after history
  → next turn's queue-wait/`idle_gap_ms`.
- cli: `_Session` derives/passes the latency path + header
  (model/base_url/thinking/computer), banner prints it; evalharness gets
  `--latency-out` (live default `runs/<stamp>-evalharness.latency.jsonl`,
  mock `runs/evalharness-mock-<stamp>.latency.jsonl`) threaded through
  `run_all`/`run_task`. No cli request-send stamps (design assigns those
  to `provider.chat`).
- Tests: 5 new (derivation, turn0+settle/capture, provider-timings copy,
  explicit-path/no-trace, evalharness sidecar). Full suite **229 passed**
  (`umask 022`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, main venv python with
  `PYTHONPATH=src` in the worktree).

## Measurement protocol as-run (deviations labelled)

Lock `~/.local/share/agent-coordination/resources/gpu.lock` acquired via
`flock` (poll-retry; sibling latency-tool lane held it 12:44–12:50 and
released). Runs (raw in `lat-har-raw/`):

1. **Mock** `evalharness --ablation baseline --thinking off` (scripted
   chat, DryRun; overhead baseline). 6 headers, 10 turns.
2. **Live attempt 1** (failed, superseded): all 6 tasks errored in 0.2 s —
   server context was 32768 (sibling had switched :8080 to
   Qwen4-35B-A3B for its VM workload) so default `--max-tokens 32768`
   always 400s. Headers only, no turns. Kept in raw for honesty.
3. **Live2** `evalharness --live --ablation baseline --thinking off
   --max-tokens 2048`. 19 turns, mean 3.2/task, verb 0/6 (Qwen prose/done
   behaviour, not a harness failure; all rows terminate cleanly).
   **Served model was Qwen4-35B-A3B-NVFP4 (`/props` model_path at run
   time), not profile A** — the header's `model` field is the requested
   string `holo4-27b`. Harness segments are model-independent;
   `harness_http_ms` (brain fallback) is not comparable to profile-A
   server numbers.
4. **VM (user correction: no host portal/desktop was opened in this
   lane)** — one `--computer vm`-equivalent run via a direct
   `VmComputer` driver (osworld venv lacks `dbus_next` for the cli import
   chain; direct `brain.run` + VM controller, same wiring as cli
   `--computer vm`): calculator task, initial frame, stable-settle
   (8/1.6/4.5/0.9), `max_tokens=2048`, 8 turns, stopped budget with the
   calculator showing 4. **VM numbers are OSWorld-controller (HTTP
   `get_screenshot`/`execute_action`) timings, not host RemoteDesktop
   portal/D-Bus timings — never averaged with host numbers.** A first
   cli `--computer vm` attempt failed at import (above), no VM booted.

## Results (ms; p50/p95/max, n small by design)

### Mock overhead baseline (n=10 turns)
Whole turn p50 0.064 (total_turn_wall), `harness_http` (scripted chat)
p50 0.016, parse p50 0.007, queue-wait p50 0.085, compact-check p50
0.002, exec per verb 0.014–0.050, `unaccounted` p50 0.014 / max 0.042.
Instrumentation overhead is ≪1 ms/turn (design budget met); `observe_ms`
is null here because evalharness passes no trace (record() writes
nothing to time).

### Live2 baseline, DryRun executor, no frames (n=19 turns, wall+idle 25.4 s)
| segment | p50 | p95 | max |
|---|---|---|---|
| harness_http (brain fallback, incl. server) | 1175.8 | 2303.1 | 2579.1 |
| harness_parse | 0.015 | 0.037 | 0.057 |
| compact (check) | 0.003 | 0.005 | 0.009 |
| harness_queue_wait | 0.074 | 0.167 | 0.193 |
| idle_gap (n=13) | 0.166 | 0.417 | 0.431 |
| history | 0.004 | 0.007 | 0.009 |
| exec per verb (DryRun) | 0.017–0.060 | — | 0.096 |
| unaccounted | 0.031 | 0.075 | 0.098 |

- **Flagged >50 ms median: only `harness_http_ms`** (server-dominated;
  split pending provider lane). Every pure-harness segment is sub-ms.
- **Settle:** baseline has no capture/per-action frames by design, so
  measured `settle_ms` is null (share 0%). Counterfactual fixed settle:
  500 ms × 12 executed-non-say turns = 6.0 s = **23.6% of the 25.4 s**
  wall+idle — i.e. fixed settle would have been ~1/4 of this workload's
  wall. (In the current combo defaults settle is the stable poll, see VM.)
- **Parse vs payload:** parse p95 0.037 ms over reply-command chars
  4–281, corr 0.14 (n=19) — no material scaling; parse is never a
  bottleneck at these sizes. Mock corr 0.65 over chars 6–42 is the same
  sub-0.03 ms regime.

### VM run (n=8 turns + turn0; controller timings, stable settle)
Turn pattern was `[action, wait]` per turn; settle is **per command**,
so each turn pays the settle block twice (action + wait).
| segment | p50 | p95 | max |
|---|---|---|---|
| harness_http (fallback) | 6334 | 14207 | 14473 |
| settle_ms | 29930 | 31173 | 31335 |
| capture_ms (18 captures/turn) | 12028 | 12989 | 13170 |
| observe_ms | 158 | 224 | 243 |
| idle_gap | 30320 | 31369 | 31490 |
| exec click/open/press/type (n≤3 each) | 100–217 | — | 217 |
| exec wait (VM controller dispatch) | 0.014 | 0.016 | 0.016 |
| parse / compact / queue_wait / history | ≤0.31 | — | — |
| unaccounted | 1.2 | 1.6 | 1.6 |

- **Settle measured: 197.1 s of 262.0 s turn wall (75.2%)**, 42.7% of
  wall+idle (idle_gap contains the previous turn's post-response work by
  construction). Turn0 initial capture alone: `capture_ms` 1149.5
  (one VM-controller screenshot) + observe 68.5.
- VM-controller screenshot ≈ 0.67 s each (12028 ms / 18) — corroborates
  the sibling tool lane's standalone ~0.52 s p50. Fingerprint/digest/
  gradient observe work on 1920×1080 frames: ~158 ms median/turn.
- **Flagged >50 ms median (VM):** settle, capture, idle_gap (contains
  settle), harness_http, observe, exec open/press/type/click.
- Finding (not fixed here — semantics frozen): `wait` commands also run
  the settle block, doubling settle+captures per `[action, wait]` turn;
  and VM `wait` dispatch itself is ~0 ms (controller `wait` action does
  not block the harness the way host `Live.wait` sleeps).

## Acceptance checks
- Partition: `unaccounted_ms` max 0.098 (live2), 1.6 (VM), 0.042 (mock).
- Turn counts: mock latency turns = row turns (10); live2 = 19 (rows sum
  19); VM = 8 + turn0 (trace terminal turns=8).
- `Σtotal + Σidle_gap` vs trace terminal `elapsed_s`: VM trace present in
  raw (`lat-har-vm.trace.jsonl`); spot-check consistent (461.2 s combined
  latency vs driver wall 295.8 s for brain.run excluding VM boot+close —
  elapsed_s in trace is the run-internal span; quote latency sums, n=8).
- Provider/server segments and profile-A numbers: **pending provider
  lane merge + a profile-A re-run** (server was Qwen4 at our lock time).
