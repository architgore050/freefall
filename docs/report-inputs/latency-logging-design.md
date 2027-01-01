# Latency logging design (LATENCY-DESIGN lane — design only, no code yet)

Single strategy for every lane (brain / provider / live / desktop / evalharness):
measure the full turn pipeline with `time.monotonic_ns()`, copy the server's
own `timings` verbatim, and write **one JSON record per turn** to a sidecar
`runs/<run-id>.latency.jsonl`. Model-io (§2b of `~/projects/ai-stack/AGENTS.md`)
is untouched: latency is a measurement sidecar, not prompt/content ground
truth, and gets its own retention/permissions.

Evidence base (read 2026-12-28): `src/freefall/{brain,provider,cli,voice,live,
desktop,observe,model_log,framediff,commands,dryrun,computer,evalharness}.py`,
live probes of profile A on `:8080`, and the existing
`docs/report-inputs/analysis-latency-grounding.md` (FM-1…FM-10).

---

## 1. Server facts (probed live, profile A, llama.cpp `b1-ef5421c`)

| Probe | Result | Consequence for the design |
|---|---|---|
| `GET /props` | `n_ctx=57344`, `total_slots=1`, `endpoint_metrics=false`, `endpoint_props=false`, model `Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf`, default params incl. `timings_per_token=false`, `stream=false` | One slot: any second client serialises behind us → the measure lock (§6) is load-bearing. Record `n_ctx`/model in the latency header. |
| `GET /metrics` | `501`: *"This server does not support metrics endpoint. Start it with `--metrics`"* | **Unavailable on the running server.** Do not design against it. (Enabling it needs a server restart — out of scope for this lane; revisit only if per-request `timings` prove insufficient.) |
| `GET /slots` | Works: `is_processing`, `n_prompt_tokens`, `n_prompt_tokens_cache`, params | Useful as a pre-flight "server idle" check only. Polling it for timing is racy (misses short turns) — timing comes from responses, not polling. |
| `POST /v1/chat/completions` response | Top-level **`timings`** object present on every reply (below), plus `usage` | The server segments are free and exact — copy them, never re-derive them client-side. |

`timings` fields (verified with two back-to-back probes, `max_tokens=8`):

```json
// cold (cache_n=0):  harness wall 479.5 ms
{"cache_n": 0, "prompt_n": 57, "prompt_ms": 320.421,
 "prompt_per_token_ms": 5.62, "prompt_per_second": 177.89,
 "predicted_n": 8, "predicted_ms": 151.343,
 "predicted_per_token_ms": 21.62, "predicted_per_second": 46.25,
 "draft_n": 11, "draft_n_accepted": 5}
// warm (same prompt again): harness wall 242.2 ms
{"cache_n": 53, "prompt_n": 4, "prompt_ms": 100.492, /* … predicted_ms 135.37 … */ }
```

Semantics that the schema must preserve:

- `prompt_n` = tokens actually processed this call; `cache_n` = prefix-cache
  hits. `usage.prompt_tokens = prompt_n + cache_n`;
  `usage.prompt_tokens_details.cached_tokens = cache_n`. Log both `prompt_n`
  and `cache_n` — their ratio is the compaction-stall detector (FM-1/FM-2:
  post-compaction `cache_n` collapses to the system prefix).
- `prompt_ms` covers processing of `prompt_n` only (incl. ViT encode for
  image tokens — llama.cpp exposes no separate vision timing, FM-5). Cached
  tokens are *not* in `prompt_ms`, which is why the warm probe's
  `prompt_ms` (100 ms for 4 tokens) is dominated by fixed per-call cost.
- `predicted_ms` = decode of `predicted_n` tokens (incl. MTP draft/verify;
  `draft_n`/`draft_n_accepted` kept for that reason).
- **Residual** `harness_http_ms − prompt_ms − predicted_ms` ≈ 7–8 ms on both
  probes (localhost, idle server, text-only): connection, queueing behind the
  single slot, JSON serialisation both ways. This residual is the
  `server_residual_ms` segment (§2). It is also an upper bound on TTFT
  overhead: with `stream=False` and `timings_per_token=false` there is **no
  first-token timestamp**, so true TTFT is unobservable in the current wire
  format. Do not label the residual "TTFT"; label it residual. (If a future
  lane switches to streaming, first-chunk arrival gives real TTFT and the
  schema gains a field — additive, `v` bump.)

**Current code drops all of this.** `provider._response()` keeps only
`content`/`reasoning`/`tool_calls`/`finish_reason`/`usage`, and `on_usage`
passes only `usage`. The latency design threads `timings` out through a new
callback (same pattern as `on_usage`) **without** changing what
`model_log.write()` stores — §2b's `requests.jsonl` shape
(`{turn, ts, request, response}`) stays byte-compatible. Adding `timings`
into the model-io `response` later is a separate, additive decision for the
model-io owner; this design does not require it.

## 2. Segment taxonomy (one turn n, exact boundaries)

All boundaries are `time.monotonic_ns()` reads at the points named. Intervals
partition the turn: every nanosecond between `send_n` and the next turn's
`send_{n+1}` belongs to exactly one segment (plus the explicit
`unaccounted_ms` check, §4). Per-command segments are an array; their sum is
inside the turn total, never double-counted.

| # | Segment (field suffix `_ms`) | Boundary: start → end | Owner (file · function) |
|---|---|---|---|
| 0 | `idle_gap_ms` (turn n>1) | `recv_{n−1}` → `send_n` (whole inter-request gap; harness clock both ends) | derived in `brain.run` from provider timestamps of turns n−1, n |
| 0a | └ `harness_queue_wait_ms` | `turn_complete_{n−1}` (history appended, loop iterates) → `send_n`. Contains top-of-loop wall check + compaction check; if compaction fires, `compact_ms` breaks its share out | `brain.run` loop top → `provider.chat` entry |
| 0b | └ `compact_ms` | compaction block entry → exit (incl. any `summarize()` model call, whose server time also appears as its own `server_call` record, §3) | `brain.run` · `_try_summarize_then_drop` call site |
| 1 | `client_prep_ms` | `provider.chat` entry → `_post` entry (payload `json.dumps`, header build) | `provider.chat` |
| 2 | `server_residual_ms` | derived: `harness_http_ms − server_prompt_ms − server_predicted_ms` (queue + transfer + JSON). Server clock inside, harness clock outside — subtraction is valid because both terms are *durations* | derived in `provider.chat` |
| 3 | `server_prompt_ms` | verbatim `timings.prompt_ms` (+ `prompt_n`, `cache_n` logged alongside) | server → copied in `provider.chat` |
| 4 | `server_predicted_ms` | verbatim `timings.predicted_ms` (+ `predicted_n`, `draft_n`, `draft_n_accepted`) | server → copied in `provider.chat` |
| 5 | `harness_http_ms` | `_post` entry → `_post` return (`json.load` done), **summed over attempts**; `retry_wait_ms` (the 2 s retry sleep) and `attempts` logged separately so retries never pollute server segments | `provider._post` (timed in `provider.chat` around the call) |
| 6 | `harness_parse_ms` | `_invoke_chat` return → `commands` list built (text `parse()` or tool-call conversion loop) | `brain.run` |
| 7 | `tool_exec_<verb>_ms` (per command) | `execute(cmd)` entry → return: **includes the verb's own sleep** (`Live` `wait` sleeps inside `run`; `open` sleeps `open_wait_s=1.5` after launch). `DryRun` never sleeps (records only) — its `wait` shows ~0 ms by design | `brain.run` around `execute()`; inside: `cli._Session.execute` → `dryrun.DryRun.run` / `live.Live.run` → `desktop.Desktop.*` / `computer.OSWorldExecutor.run` |
| 8 | `settle_ms` | post-command settle start → settled frame ready. Fixed mode: `sleep(settle_s)`; stable mode: whole poll loop (poll sleeps + captures + fingerprints — captures inside are *also* summed into `capture_ms` detail, §8 note) | `brain.run` settle block |
| 9 | `capture_ms` | each `capture()` call entry → return (portal Screenshot round-trip + file move on host; controller `get_screenshot` + write on VM). Poll captures counted individually: log `capture_ms` (sum), `capture_n`, and per-poll detail only as aggregate (count+max) to keep records small | `brain.run` calls it; timed around `cli._Session.capture` → `computer.HostComputer.capture`/`VmComputer.capture` → `observe.capture` |
| 10 | `observe_ms` | all frame bookkeeping in the turn: `frame_fingerprint`, `frame_digest` (sha256), `content_gradient`, no-progress/cycle checks, `model_log.note_capture` (read+base64), model-io asset writes, `image_part` (read + optional PIL resize + base64) in `_append_history`, trace `record()` writes | `brain.run` (+ `framediff.*`, `model_log.*`, `provider.image_part`) timed at call sites |
| 11 | `history_ms` | `_append_history()` build (message dicts assembled; image encodes charged to `observe_ms` above to avoid double-count) | `brain.run` |
| 12 | `total_turn_wall_ms` | `send_n` → `turn_complete_n` (monotonic). For n=1, `send_1` is the first request; the pre-first-request initial capture is charged to a `turn: 0` record (§3) | `brain.run` |

Notes on the non-obvious boundaries:

- **`tool_exec` is timed by brain, not by executors.** Executors return only
  an observation string; changing that contract to smuggle timings out would
  touch every executor and test fake. Brain already wraps every `execute()`
  call, so wrapping it with two `monotonic_ns()` reads covers DryRun, Live,
  OSWorld and fakes uniformly, and the verb split comes free from
  `cmd.verb`. Executor-internal portal timing (e.g. per-D-Bus-call inside
  `Desktop._click`, per-char awaits in `_type_text`) is a *diagnostic
  sub-tier*: if a lane wants it, executors report through an optional
  callback (the `on_usage` pattern), but the canonical `tool_exec_<verb>_ms`
  is always the brain-boundary number. Do not sum the two tiers.
- **`say`/`done` execute includes blocking TTS** in `cli._Session.execute`
  (Edge/Piper synthesis + `pw-play` run synchronously before `execute`
  returns). That time is inside `tool_exec_say_ms`/`tool_exec_done_ms` in
  v1 — correct for "when does the user hear it" accounting, but the design
  names it here so nobody misreads a 3 s `say` as executor cost. Optional
  v1.1: cli reports `tts_ms` via the same sink and latency splits it out.
- **Guards that refuse execution** (done-refusal, alt+tab guard, blind-click
  guard, cycle-block) never reach `execute()` for the refused command: their
  cost (incl. the guard's own `capture()`) lands in `observe_ms` /
  `capture_ms`, and the per-command array records the command with
  `executed: false` and its `verb`. No phantom zero-ms exec rows.
- **Settle poll captures double as progress frames.** In stable mode the
  poll loop captures every `settle_poll_s`; those captures are settle work,
  charged to `settle_ms`, with their capture time also summed into
  `capture_ms` (nested accounting: `capture_ms ⊆ settle_ms` for poll
  captures, `capture_ms ⊆ total` always). The schema keeps both so
  "portal screenshot cost" stays answerable without breaking the partition
  check (§4 states the nesting explicitly).
- **Initial frame (turn 0).** `brain.run` captures before turn 1 when
  `want_initial`. That capture + fingerprint is real latency; it gets its
  own `kind:"turn", turn:0` record (no server segments, all null) so totals
  stay honest without distorting turn-1 server numbers.

## 3. Format: one record per turn (+ header, + server_call side records)

**Choice: one `kind:"turn"` record per turn, written once at turn completion,
plus one `kind:"header"` record at run start and `kind:"server_call"` records
for model calls that do not belong to a completed turn (retries' failed
attempts are folded into the turn record's `attempts`; summarize/compaction
calls and overflow-recovery retries get their own `server_call` records
immediately at return).**

Justification over one-record-per-segment:

1. The turn is the join unit with everything else: brain trace is already
   turn-keyed (`{"turn": n, "kind": "reply", …}`), model-io is turn-keyed
   (`turn` incl. negative summarize turns), `BrainResult.turns` is
   turn-indexed. Latency joins on `(run_id, turn)` with zero restructuring.
2. Segments partition wall time; a per-turn record makes the partition check
   (`sum ≈ total`, §4) a per-line assertion instead of a cross-line join
   that silently breaks when a crash drops the last segment line.
3. Per-segment records would multiply lines ~10× (≥1 server + parse + ≥1 exec
   per command + settle + capture(s) + observe) and interleave with retries,
   making partial-write states the norm. One line per turn = one atomic
   append (single `write` of one JSON object + `\n`, same discipline as
   `model_log.write`).
4. The known loss — a crash mid-turn loses that turn's latency record — is
   acceptable and bounded: the trace `reply` record (written at recv) and
   model-io entry (written at recv) survive, and `server_call` records are
   written at recv time, so server cost is never lost, only the
   post-response split of the dying turn. Segment-per-line would only fix
   this at the price of every other property above.

### File location and naming

```
runs/<run-id>.latency.jsonl        # sibling of the brain trace runs/<run-id>.jsonl
```

- `<run-id>` is the same stamp the trace uses (`cli._Session`: `YYYYmmddTHHMMSS`;
  evalharness-live: `<stamp>-evalharness`). The latency path is **derived**
  from `brain.run`'s `trace_path` by suffix swap (`.jsonl` → `.latency.jsonl`)
  unless an explicit `latency_path` is passed — so `run`, `voice` and
  evalharness-live all land next to their trace with no new CLI surface in v1.
  Evalharness `run_task` currently traces into a tempdir; the measurement
  protocol (§6) passes an explicit `latency_path` under `runs/` so measured
  files survive the tempdir.
- **Not** inside `logs/model-io/<run-id>/`: §2b is content ground truth with
  0600/0700 permissions (prompts + screen images). Latency records contain
  no prompts or images — only durations, token counts, verbs, hashes — so
  they can be shared/committed for reports without leaking screens. Mixing
  the two stores would force latency files under 0600 and invite §2b
  consumers to (mis)trust them as content records.
- **Not** new rows in the trace `runs/<id>.jsonl`: the trace is the semantic
  event log (reply/observation/frame/stopped) that scorers and the
  repeat-experiment tooling already parse; ms-precision floats on every
  segment would churn that contract for zero benefit, since the join key
  `(run_id, turn)` already exists on both sides.
- Permissions: default umask (0644) — deliberately shareable, unlike
  model-io. `FREEFALL_LATENCY_DIR` relocation is **not** in v1 (YAGNI;
  derive-from-trace covers every current caller).

### Schema (`v: 1` on every record)

Durations are floats in milliseconds, rounded to 3 decimals (µs precision;
sub-µs timer noise is below the segment sizes that matter). Raw endpoints
(`send_ns`, `recv_ns` as `time.monotonic_ns()` ints) are kept on turn records
so any duration can be recomputed and clock discipline audited. Absent
segments (DryRun has no settle/capture; a refused command has no exec) are
`null`, never `0` — `0` means "measured zero", `null` means "did not happen".

```json
{"v":1,"kind":"header","run_id":"20261228T024015","ts":"2026-12-28T02:40:15.123+05:30",
 "model":"holo4-27b","base_url":"http://127.0.0.1:8080/v1","thinking":"off","mode":"live",
 "computer":"host","live":true,"trace_path":"runs/20261228T024015.jsonl",
 "n_ctx":57344,"total_slots":1,"settle_s":0.5,"settle_until_stable_s":8.0,
 "settle_quiet_s":1.6,"settle_poll_s":0.9,"settle_min_gradient":4.5,
 "lock":"~/.local/share/agent-coordination/resources/gpu.lock (pid 12345, workload evalharness-baseline)"}
{"v":1,"kind":"turn","run_id":"20261228T024015","turn":3,"ts":"2026-12-28T02:40:31.456+05:30",
 "send_ns":18446744073709551615,"recv_ns":18446744073709552615,
 "idle_gap_ms":2610.44,"harness_queue_wait_ms":4.21,"compact_ms":null,
 "client_prep_ms":0.83,"harness_http_ms":3120.552,"attempts":1,"retry_wait_ms":0,
 "server_residual_ms":11.21,"server_prompt_ms":2410.3,"server_predicted_ms":699.04,
 "prompt_n":2430,"cache_n":18205,"predicted_n":19,"draft_n":24,"draft_n_accepted":19,
 "prompt_tokens":20635,"completion_tokens":19,
 "harness_parse_ms":0.41,
 "commands":[{"verb":"click","line":"click 500 500","executed":true,"tool_exec_ms":38.2},
             {"verb":"wait","line":"wait 3","executed":true,"tool_exec_ms":3001.7}],
 "settle_ms":2712.9,"capture_ms":412.6,"capture_n":4,"observe_ms":96.3,"history_ms":12.7,
 "total_turn_wall_ms":8934.6,"unaccounted_ms":0.8}
{"v":1,"kind":"server_call","run_id":"20261228T024015","call_kind":"summarize","turn":-1,
 "ts":"2026-12-28T02:41:02.001+05:30","harness_http_ms":8420.1,"attempts":1,
 "server_residual_ms":9.4,"server_prompt_ms":6100.2,"server_predicted_ms":2310.5,
 "prompt_n":12040,"cache_n":0,"predicted_n":612,"prompt_tokens":12040}
```

Field notes: `prompt_tokens`/`completion_tokens` mirror `usage` (kept so the
record is self-describing without opening model-io); `cache_n`/`prompt_n`
come from `timings`. `commands[].line` duplicates the trace verb line for
standalone readability (tiny, no screen content). Numbers above are
illustrative, formatted to schema.

### Overhead budget

- Timers: ~30 `monotonic_ns()` reads/turn ≈ 2 µs total. JSON: ~1 KB/turn.
  One append + flush per turn (no fsync — same durability as trace/model-io).
- Budget: **instrumentation adds < 1 ms/turn** of unmeasured work, proven by
  the `observe_ms` segment itself (fingerprint/gradient/asset-write costs
  are measured, and `unaccounted_ms` bounds everything else). If
  `unaccounted_ms` is ever material (>5 ms sustained), the instrumentation
  — not the pipeline — is the first suspect.
- Deliberately excluded from v1: per-D-Bus-call portal timings inside
  `desktop.py`, per-token streaming timings, `/metrics` scraping, GPU clocks.
  Each is additive later via the callback pattern if a segment proves hot.

## 4. Clock discipline

1. **Durations: `time.monotonic_ns()` only.** Never subtract wall times.
   (`time.time()` is used today for the trace `t` field — kept for
   correlation, never for latency math.)
2. **Correlation: one wall timestamp per record**, `ts` =
   `datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")`
   (same idiom as `model_log._now()`, millisecond precision instead of
   seconds). `ts` answers "which run, in which order vs other logs", never
   "how long".
3. **Who timestamps what** (single owner per segment; no segment is timed in
   two places):
   - `provider.chat`/`_post`: `send_ns`/`recv_ns` per attempt, `client_prep_ms`,
     `harness_http_ms`, `retry_wait_ms`, and copies server `timings` +
     `usage` verbatim into the latency sink. Brain never re-times HTTP.
   - `brain.run`: parse, per-command exec (around `execute()`), settle,
     captures, observe ops, history build, queue-wait marks
     (`turn_complete_ns` after `_append_history`), compaction block.
   - `cli._Session.capture`/`computer.*`/`observe.capture`: no timers of
     their own in v1 — brain times the `capture()` call. (VM/host capture
     cost differences appear as `capture_ms` under identical boundaries.)
   - Executors (`Live`/`Desktop`/`OSWorldExecutor`/`DryRun`): no timers in
     v1; brain-boundary timing is canonical (§2 note).
4. **`idle_gap_ms` derivation (harness-side, two harness-clock reads):**
   `idle_gap_ms(n) = (send_ns_n − recv_ns_{n−1}) / 1e6` for n>1, `null` for
   n=1. "Server finished" is proxied by harness `recv` (localhost: transfer
   tail is inside `server_residual_ms` of turn n−1, ms-scale). It therefore
   *contains* turn n−1's post-response work; the pure server-idle remainder
   is `idle_gap − parse − Σtool_exec − settle − observe − history −
   harness_queue_wait`, which the partition check exposes as
   `unaccounted_ms` (expected ≈ 0; a large value means uninstrumented brain
   code between recv and the next send — exactly what this segment exists to
   catch). Server durations (`prompt_ms`/`predicted_ms`) are only ever
   subtracted from harness *durations* (`harness_http_ms`), never from
   harness *timestamps* — the two clocks are never mixed.
5. **Cross-check with model-io `ts`:** `model_log` timestamps are
   second-precision and anchored to the *newest image's capture time*, not
   send time (`model_log.write`). They can only verify gross ordering
   (latency `ts` within ±1–2 s of the model-io line for the same turn; turn
   counts equal). Any tighter agreement requirement would be a false
   precision bug — note it in the measurement report, don't chase it.
6. **Mapping to existing timestamps:** trace `reply.t` (epoch float at turn
   start) correlates by `(run_id, turn)` — latency does not restate it,
   but the header records `trace_path` so the join is mechanical. Trace
   `terminal.elapsed_s` (monotonic, 3-dp) should equal
   `Σ total_turn_wall_ms + idle_gap_ms` over the run within rounding —
   the end-to-end sanity check. DryRun trace rows' `t` is superseded for
   timing purposes by latency `commands[]` (trace format unchanged).

## 5. Segment table → implementation seams (for the implementing lane)

| Seam | Change (design intent; no code in this lane) |
|---|---|
| `provider.chat` | Time around `_post` per attempt; capture `raw["timings"]` + `raw["usage"]`; report via new optional callback alongside `on_usage` (e.g. `on_timings`); retry sleep excluded from HTTP sum. `model_log` payload unchanged. |
| `brain.run` | New optional `latency_path` (default: derive from `trace_path`); wrap parse/exec/settle/capture/observe/history sites in §2; keep a per-turn accumulator dict reset each iteration; emit `kind:"turn"` after `_append_history`; emit `turn:0` for initial frame; `server_call` records for summarize/overflow calls (negative `turn`, matching model-io convention). |
| `cli._Session` / evalharness-live | Pass the derived/explicit latency path; print its path in the banner next to trace + model-io paths. Evalharness measurement runs pass an explicit path under `runs/` (§6). |
| Executors / `desktop.py` / `observe.py` | No v1 changes. Optional internal portal timing later via callback. |

Failure behaviour: latency writing must never break a turn — sink errors are
caught and counted (`latency_errors` in the terminal trace entry is a later
additive option; v1: swallow + stderr once). A missing latency file means
"not instrumented", never "zero latency".

## 6. Measurement protocol

**Lock (mandatory, shared single-slot server).**
`~/.local/share/agent-coordination/resources/gpu.lock`, held for the whole
measurement run (acquire → … → release, `trap` on exit; `flock -n` or
`fcntl.flock` — fail fast if held, never queue silently: a queued second
client is precisely the contamination being measured). Holder records
`lock` info (pid + workload) in the latency header. Pre-flight under lock:
`curl /health` ok, `GET /slots` shows `is_processing:false`, no other
freefall process driving `:8080` (`ss -ltnp`, process list), GPU idle
(`nvidia-smi`, AGENTS.md rule 7). Copy the `/props` essentials (`model_path`,
`n_ctx`) into the header by hand if the runner does not fetch them.

**Workload A — harness + server, no portal** (proves `server_*`,
`harness_parse_ms`, `harness_queue_wait_ms`, `idle_gap_ms`):
`freefall evalharness --live --ablation baseline` — the 6 scripted tasks
through the real provider with the DryRun executor. Baseline has no frames,
so settle/capture are absent by design: this isolates the server+harness
path. Thinking off (product default), text mode. Run **twice back-to-back**:
pass 1 (colder prefix cache) and pass 2 (warm prefix) — report both; the
`cache_n`/`prompt_n` split between passes is itself a result. Expectation:
`tool_exec_*` ≈ sub-ms (DryRun = one file append), `server_residual_ms`
small (single-digit ms on idle localhost); anything else is a finding.

**Workload B — tool segments** (proves `tool_exec_<verb>_ms`, `settle_ms`,
`capture_ms`, `observe_ms`): one deterministic live task exercising every
verb — open calculator, type `2+2`, press return, scroll, wait 3, done —
three repetitions under `--computer vm` (contained, repeatable, no consent
dialogs, no stealing the user's desktop), then **one supervised host run**
`--live --observe` for the real portal/D-Bus numbers. VM and host numbers
are *different measurements* (HTTP controller vs D-Bus portal): report them
side by side, never averaged. VM first (safe, automatable), host second
(needs the user present for portal consent).

**Acceptance checks on the output** (before quoting any number):
`Σ segments ≈ total_turn_wall_ms` per turn (`unaccounted_ms` ≈ 0);
`Σ total_turn_wall_ms + Σ idle_gap_ms ≈ trace terminal elapsed_s`;
turn counts match across trace/model-io/latency; pass-2 `cache_n` ≥ pass-1
on workload A. Quote medians with n; n is small by design here (A: ~17
turns/pass, B: 3 reps) — say so, per AGENTS.md rule 10.

## 7. Open decisions for the implementing lane (defaults chosen above)

1. Server `timings` into model-io `response` as an additive field — deferred;
   sidecar-only in v1 keeps §2b untouched. Revisit if report consumers want
   one file.
2. `tts_ms` split for `say`/`done` — deferred (§2 note).
3. Executor-internal portal timing — deferred; brain-boundary is canonical.
4. Streaming TTFT — unavailable in current wire format (§1); revisit only if
   a lane switches `provider` to streaming for other reasons.

*Design lane only — no code changed. Implementation is a follow-up lane
touching `provider.py`, `brain.py`, `cli.py` (+ evalharness plumbing in
`cli.py`/`evalharness.py`).*
