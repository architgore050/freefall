# Latency baseline — unified per-segment measurements (LATENCY-INTEGRATOR)

Date: 2026-12-28. Integrator lane: merged `lat-inf`, `lat-har`, `lat-tool`
sequentially into `main` (merges `3a76737`, `eddb2f3`, `7ceb26e`), resolving
one conflict in `src/freefall/cli.py` (both lanes wired the provider
`on_timings` callback differently; resolution keeps both behaviors: the
record goes to the inf sidecar sink *and* is forwarded to the brain's
per-turn callback). Full suite green after each merge and at the end:
**229 → 234 → 244 passed** (`umask 022`,
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q`).
Design: `latency-logging-design.md` (committed here). Numbers below were
recomputed by the integrator from the raw sidecars, not copied from lane
prose; lane docs are the primary sources cited per row.

## Lane status (what was present at integration)

| Lane | Doc | Code branch | Measurement actually obtained |
|---|---|---|---|
| LATENCY-INF (inference) | `latency-inference.md` **present** | merged | Profile-A llama.cpp, text-only baseline, 2 passes × 22 calls. No long-context, no compaction, no image/ViT split. |
| LATENCY-HAR (harness) | `latency-harness.md` **present** (written to main tree; committed here with `lat-har-raw/`) | merged | Mock (n=10), live2 DryRun (n=19, served model was **Qwen4-35B-A3B**, not profile A), VM `--computer vm` (n=8, OSWorld controller timings). Provider segments are null there (pre-merge brain fallback). |
| LATENCY-TOOL (tool) | `latency-tool.md` **present** | merged | **VM fallback only.** Host portal verbs and host Screenshot captures were **not** obtained (focus-rule dialog refusal; user-cancelled retry). Host numbers = session-setup requests only. |
| LATENCY-DESIGN | `latency-logging-design.md` **present** (committed here) | — | Schema/segment taxonomy all lanes used. |

No lane is missing its doc. What is missing is *coverage*, labelled in
§6: host per-verb/portal/capture timings, profile-A image turns,
long-context prompt growth, and any compaction event. All three lanes'
measurements were taken pre-merge on separate branches; the combined
sidecar (brain turn records + provider_call records in one file, via the
cli.py conflict resolution above) is covered by unit tests (244 passed)
but was **not** re-run end-to-end live during integration — first combined
smoke is still owed (see §5, R9).

Server note: `:8080` changed identity several times during the
measurement/integration window (external workstreams: profile-A llama.cpp
→ basalt Qwen4-35B-A3B → back; basalt again at integration end). Lanes
guarded with `/v1/models` checks and a measure lock; no lane measured
against the wrong server knowingly. The integrator did not restart or
switch `:8080`; it is left running as found.

## 1. Unified per-segment table (ms; p50 / p95 / max)

Percentiles are linear-interpolation over the n shown. "—" = segment
absent by design in that workload. VM and host portal numbers are
different transports and are **never averaged** (design §6).

| Segment | Text-only, profile A (INF, n=44 calls) | Live2 DryRun, Qwen4 (HAR, n=19 turns) | VM, OSWorld controller (HAR n=8 / TOOL n=10·verb) | Host portal (TOOL) |
|---|---|---|---|---|
| server `prompt_ms` | **245.4 / 324.0 / 1384.1** (cold first call; warm max 348) | null pre-merge | null pre-merge | — |
| server `predicted_ms` | **170.9 / 490.6 / 852.9** | null pre-merge | null pre-merge | — |
| server residual (http − prompt − predicted) | 3.3 / 4.4 / 6.4 | null pre-merge | null pre-merge | — |
| `client_prep_ms` | 0.017 / 0.024 / 0.037 | null | null | — |
| `harness_http_ms` (whole call) | **414.6 / 921.5 / 1565.7** | 1175.8 / 2303.1 / 2579.1 (brain fallback incl. wrapper; Qwen) | 6334 / 14207 / 14473 (brain fallback; image turns; Qwen) | — |
| idle gap (`send_n − recv_{n−1}`) | within-task 0.326 / 0.410 / 0.545; cross-task 0.565 / 0.631 / 0.644 | 0.166 / 0.417 / 0.431 (n=13) | **30320 / 31369 / 31490** (contains previous turn's exec+settle by construction) | — |
| `harness_queue_wait_ms` | (inside idle gap above) | 0.074 / 0.167 / 0.193 | 0.305 / 0.600 / 0.632 | — |
| `compact_ms` (check only) | — (no compaction; ctx ≤1141 vs 40k threshold) | 0.003 / 0.005 / 0.009 | 0.019 / 0.048 / 0.057 | — |
| `harness_parse_ms` | — | 0.015 / 0.037 / 0.057 | 0.026 / 0.034 / 0.034 | — |
| exec, DryRun verbs | ≤0.06 (inside idle gap) | 0.017–0.060 p50 by verb | — | — |
| exec, real verbs | — | — | click 179.6, scroll 171.8, type 178.0, press 172.3 (p50, direct TOOL n=10); brain-run HAR: press ≈201, type ≈184–188, click 217 (n≤3) | **unmeasured** (blocked, §6) |
| exec `open` | — | — | TOOL direct: **120063** median (n=3, controller-ceiling artifact); HAR brain-run: 100.3 (n=1) — discrepancy unresolved, do not average | unmeasured; host design = gtk-launch + 1.5 s `open_wait_s` sleep |
| exec `wait` | — | 0.032 (DryRun) | 0.014 dispatch (VM controller wait does not block) | designed as explicit sleep; unmeasured |
| `settle_ms` (stable-settle 8/1.6/4.5/0.9) | — (baseline: no frames; counterfactual fixed 0.5 s × 12 turns = 6.0 s = 23.6% of that workload's wall) | — (null; no per-action frames) | **29930 / 31173 / 31335 per turn** (2 settle blocks/turn: action + wait; captures nested inside, next row) | unmeasured (capture cost unknown ⇒ settle wall unknown) |
| capture (per screenshot) | — | — | TOOL direct **522.9 / 710.3 / 710.3** (n=10, 1920×1080 PNG 1.37 MB); HAR polls: 12028 ms / 18 captures per turn | **failed from agent context** (Screenshot portal response 2, ~6–8 ms error latency); no success measured |
| capture, initial frame (turn 0) | — | — | 1149.5 (HAR VM turn0, one controller screenshot) | unmeasured |
| `observe_ms` (fingerprint/digest/gradient/record) | — | null (no trace in evalharness) | 157.6 / 223.8 / 242.6 (turn0: 68.5) | — |
| `history_ms` | — | 0.004 / 0.007 / 0.009 | 0.013 / 0.024 / 0.025 | — |
| `unaccounted_ms` | — | 0.031 / 0.075 / 0.098 | 1.2 / 1.6 / 1.6 | — |
| `total_turn_wall_ms` | ≈ `harness_http_ms` (415 p50) | 1175.9 / 2303.3 / 2579.2 | **34911 / 44687 / 44792** | unknown (settle+capture+verbs unmeasured) |
| one-time session setup | — | — | VM open 20.3 s (boot, TOOL) | requests 1–9 ms; `request:start` incl. human consent 187549 ms (approved) / 3048 ms (cancelled) — human wait, not machine latency |

Mock overhead baseline (HAR, scripted chat, n=10): whole turn p50
0.064 ms — instrumentation overhead is ≪1 ms/turn. Partition check:
`unaccounted_ms` max ≤1.6 ms in every workload.

## 2. Per-turn stacked breakdown (median turn)

![Median-turn waterfall](../report-assets/latency/median-turn-waterfall.png)

- **Text-only profile-A median call** (p50 components, n=44): prompt
  245 ms + predicted 171 ms + residual 3 ms ≈ 415 ms (`harness_http_ms`
  p50 414.6). Everything harness-side — idle gap, parse, DryRun exec,
  history — sums to <1 ms. The turn *is* the server call.
- **VM median turn** (actual turn 3 of HAR VM run, `total_turn_wall`
  33.35 s vs p50 34.91 s; pattern `[press, wait]`): http 6.44 s
  (Qwen fallback incl. wrapper — **not** a profile-A number) + settle
  26.59 s, of which captures nested 8.75 s (18 screenshots) and
  sleeps/poll overhead 17.83 s + observe 0.13 s + exec 0.20 s. Settle
  sums to 197.1 s of 262.0 s total VM turn wall (**75.2%**). Note the
  preceding idle gap (median 30.3 s) is *previous* turn's
  exec+settle by the design boundary — recv→recv cycle median
  ≈ idle 30.3 + http 6.3 ≈ 36.6 s.
- **Host median turn: cannot be stacked yet** — settle wall depends on
  host capture cost, which is unmeasured (§6). Do not extrapolate the
  VM bar to host: transports differ (controller HTTP ~0.52 s/screenshot
  vs portal).

Why VM settle is ~30 s when the bound is 8 s: verified in
`brain.py` — `_waited` accumulates only the *sleep* steps; captures
and fingerprints add wall time on top of the bound, unchecked. Per
command worst case ≈ 8 s sleeps + ~9 polls × ~0.67 s captures ≈
14–15 s; two settle blocks per turn (the `wait` command settles too)
≈ 30 s. This is the single largest measured wait in the system.

## 3. Server prompt growth vs context

![prompt_ms vs context](../report-assets/latency/prompt-ms-growth.png)

Within the exercised range (prompt context 919→1141 tokens, ≤5
turns/task) warm `prompt_ms` does **not** grow with context: the
prefix cache absorbs it (`cache_n` ≈ 95% of prompt; `prompt_n` only
36–86 new tokens). What `prompt_ms` *does* track is new tokens
(cold first call: 924 new tokens, `cache_n=0`, 1384 ms = 1.50 ms/tok)
plus a hard fixed floor of 233–348 ms per warm call (pass2 first
call, `prompt_n=4`: 143 ms). Extrapolation caution: at the cold rate,
a 32k-token cold prefill ≈ 48 s — consistent with the recorded
32k-compaction TTFT p95 of 42.9 s (`docs/EVAL-RESULTS.md` §3, cited in
`cli.py`). Long-context *warm* growth and the post-compaction
`cache_n` collapse (FM-1/FM-2) remain unmeasured (Workload B owed).
Cache persistence is load-bearing already at this scale: the shared
system prefix survived across all 12 task starts and across the
13 s between passes (pass2 first call `prompt_ms` 143 ms vs cold
1384 ms), on a server started with `--cache-ram 2048`.

## 4. Ranked waits (what waits for how long)

Per-turn wall share, worst first. One-time/human waits listed
separately after.

1. **Settle polling after actions — VM median 29.9 s/turn, 75% of turn
   wall.** Two blocks per `[action, wait]` turn; bound counts sleeps
   only; each poll costs a full screenshot. Host cost unknown.
2. **Server predicted (decode)** — text-A p50 171 ms, p95 491 ms,
   max 853 ms. Scales with reply tokens (2–19 here; thinking-off,
   `--max-tokens` uncapped by default at 32768 ⇒ worst-case reply
   alone can reach ~280 s at profile-A decode rates).
3. **Server prompt (warm floor)** — p50 245 ms even for 36–86 new
   tokens; cold 1384 ms at 924 tokens. Fixed per-call + ViT cost
   dominates warm turns; image turns' ViT share is not separable in
   the wire format (VM/Qwen http p50 6.3 s is the only image-turn
   number, and it is not profile A).
4. **Captures inside settle** — VM 523 ms/screenshot × 18/turn =
   12.0 s median per turn, *nested inside* wait #1 (≈40% of it).
   Polls are 17 of those 18 captures.
5. **VM tool-exec floor** — ~172–217 ms per verb, all verbs alike:
   the controller HTTP endpoint, not the action. (Host Notify*
   round-trips unmeasured; setup requests suggest single-digit ms.)
6. **Observe (fingerprint/digest/gradient)** — VM p50 158 ms/turn on
   1920×1080 frames (18 polls worth of fingerprints ride along).
7. **Everything else is sub-ms to single-digit ms:** idle gap
   (text) ≤0.64 ms, queue-wait ≤0.63 ms, residual ≤6.4 ms, parse
   ≤0.06 ms, history ≤0.03 ms, compact-check ≤0.06 ms, client prep
   ≤0.04 ms. Pure-harness overhead is not a latency problem anywhere
   measured.

*Artifact, not a wait to optimize around:* VM `open` direct =
120.1 s median (TOOL) vs 100 ms in HAR's brain-run — the controller's
`execute_python_command` waits out its ~120 s ceiling because the
launched child holds its pipe (and plausibly why TOOL's brain-phase
calculator never appeared). VM-boot (20.3 s) and host consent
(187.5 s human wait inside `request:start`) are one-time session
costs, correctly excluded from per-turn ranks.

## 5. Optimization recommendations

Each: lever · expected saving · risk · effort. Savings are anchored
to the numbers above; none is a promise without a re-measurement.

| # | Lever | Expected saving | Risk | Effort |
|---|---|---|---|---|
| R1 | **Don't settle after `wait`** (its own sleep *is* the wait; settle block currently runs per ok non-`say` command, `brain.py`) | VM pattern `[action, wait]`: removes ~half of settle ≈ **15 s/turn** there; host: one bound (≤8 s sleeps + captures) per such turn | Low–med: `wait` semantics change (model issuing `wait` expects dwell, which the sleep already provides); keep settle for state-changing verbs. R2/R3 evidence supports settle after actions, not after waits | S |
| R2 | **Make the settle bound wall-clock** (deadline checks including capture+fingerprint time, not sleep accumulation) | Caps per-command settle at the configured 8 s: VM worst-case saving ≈6–7 s/command (~40% of settle) | Med: on slow-capture transports fewer polls fit before deadline ⇒ may exit on a loading frame; quiet+gradient gates still guard. Host captures (unknown cost) decide real impact | S |
| R3 | **Downscale settle-poll captures** (fingerprint/gradient on a thumbnail; only the final frame full-res for the model). Screenshot scaling exists for model input (`--screenshot-scale`, video-impl); polls currently capture full-res | Polls are 17/18 captures/turn: even 2× cheaper polls save ≈4–6 s/turn VM, and most of observe's 158 ms | Med: fingerprint/gradient thresholds (incl. 4.5 gate) were calibrated full-res; recalibrate on thumbnails | M |
| R4 | **Settle poll backoff / adaptivity** (e.g. poll interval grows 0.9→1.8 s while screen keeps changing; or skip settle when the action is idempotent/previous frame static) | ~30–40% fewer poll captures on unsettled screens ≈ 2–4 s/turn VM | Med: slower reaction to fast loads; skeleton false-stable is exactly what quiet+gradient gates exist to prevent — keep both | M |
| R5 | **Compaction interplay: protect the prefix cache.** Keep the system prompt byte-stable (prompt-sha discipline already in evalharness), and measure Workload B before tuning the 40k threshold | Avoids the cold-prefill cliff after compaction: ~1.5 ms/tok cold ⇒ multi-second to ~43 s stalls at 32k ctx (recorded p95) | Med: raising the threshold trades stall risk for context-quality risk; measure first, tune second | S (measure) – M (tune) |
| R6 | **Cache-ram sizing** (server currently `--cache-ram 2048`): keep prefix+history resident across tasks/restarts | Observed: warm first-after-gap call 143 ms vs 1384 ms cold at ~1k ctx — up to ~1.2 s/call saved at this scale, more at long ctx | Low–med: RAM/swap pressure (swap nearly full on this host; llama RSS is the binding constraint) — verify headroom before raising | S (flag) + check |
| R7 | **Cap reply length on action turns** (`--max-tokens` default 32768 also 400s against a 32k-ctx server; HAR live2 used 2048) | Bounds predicted_ms tail: p95 491 ms at ≤19 tok today, but an uncapped reply can dominate a whole turn (~280 s worst case) | Low: truncation of a legitimately long answer; 2048–4096 is ample for action verbs | S |
| R8 | **Fix VM `open` launch** (detach child/stdout so the controller pipe isn't held; VM-executor path only) | VM `open` 120.1 s → ~0.1–1 s in that path; also unblocks VM brain phases that depend on the app appearing | Low (VM-only; host open unaffected) | S–M |
| R9 | **Close the host measurement gap**: verbs-first host run with user present for one consent; captures from a focused terminal (Screenshot portal refuses unfocused callers). Then one combined post-merge live smoke (brain+provider sidecar in one file) | No direct saving; replaces the two biggest unknowns (host capture ms ⇒ host settle wall; host verb ms) with numbers | Low (needs user present ~3 min for consent) | S |
| R10 | (Future) **Streaming provider** for real TTFT + parse overlap | Unknown until measured; today TTFT is unobservable (residual ≠ TTFT) | Med–high: wire-format change across provider/brain | L |

Deliberately *not* recommended: optimizing parse/queue/history/
compact-check (all ≤0.63 ms), or shaving the 3–6 ms server residual
(localhost queue+JSON). Instrumentation overhead is ≪1 ms/turn
(mock baseline), so the sidecar itself is free to keep.

## 6. Unmeasured / caveats (labelled gaps)

- **Host portal verbs + host capture: unmeasured.** TOOL host session 1
  approved (187.5 s human consent) then Screenshot failed instantly
  (portal-wants-dialog focus rule); session 2 cancelled by user.
  Host `open` segment split (resolve/gtk-launch/wait) is instrumented
  post-merge but has no numbers. Consequently there is **no host
  median-turn stack** in §2.
- **Profile-A image turns: unmeasured as a server segment.** HAR's
  image-bearing runs served Qwen4 (server swap during its lock
  window); its `harness_http_ms` is a pre-merge brain fallback
  (includes cli wrapper), not server `timings`. INF's profile-A
  numbers are text-only by design (Workload A). ViT encode has no
  separate server timing (FM-5) even when measured.
- **Long-context prompt growth + compaction: unmeasured.** Max
  context exercised: 1141 tokens (INF) / evalharness-scale (HAR).
  The 40k compaction threshold never fired anywhere.
- **Small n everywhere by design** (mock 10, live2 19, VM 8 turns,
  INF 44 calls, TOOL 10/verb): percentiles are descriptive, not
  guarantees. VM numbers are one VM, one snapshot, idle desktop
  mostly (TOOL brain phase hit an idle desktop — calculator never
  appeared, see R8).
- **Pre-merge provenance:** HAR live2/VM ran before the provider lane
  merged, so their `server_*` fields are null and `harness_http_ms`
  is the brain fallback — the §1 table keeps those columns separate
  rather than back-filling. Post-merge, cli forwards provider records
  to both sink and brain; a combined live re-run is owed (R9).
- **Server identity churn:** `:8080` was swapped by external
  workstreams during the window (basalt interlude ~12:51–13:27 and
  again at integration end, python/basalt pid 1502660 at last check).
  All lane measurements carry guards/probes for this; the integrator
  left `:8080` exactly as found and restarted nothing.

## Charts / data

- `../report-assets/latency/median-turn-waterfall.png` — §2 stacks.
- `../report-assets/latency/prompt-ms-growth.png` — §3 (44 calls;
  warm floor vs cold point; context ≤1141 tok).
- `../report-assets/latency/tool-verb-timings.png` — §1 VM verbs +
  host setup requests (VM `open` annotated off-scale).
- Raw: `latency-inference-data/` (INF sidecars + stats),
  `lat-har-raw/` (HAR mock/live2/VM sidecars + trace). TOOL raw
  JSONs are in `latency-tool.md` appendix.
  Charts were generated with matplotlib in a temporary venv
  (`/tmp/opencode/reporting-lat/`), deleted after generation.
