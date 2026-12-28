# BATCHPY — batched sequences (--batch-capture) + python escape hatch

Branch: `hi-batch-python` (worktree `apps/freefall-batchpy`, off main `d1001d9`).
NOT merged; main tree untouched. Morning-review item: all MDs below are assumed.

## Feature 1 — --batch-capture (default OFF)

- `brain.run(..., batch_capture=False)`; CLI `run`/`voice` `--batch-capture`;
  evalharness `--batch-capture` + `Ablation.batch_capture` + row field `batch_capture`.
- Semantics: in a turn with MULTIPLE ok calls (`say`/`done` excluded from the
  target count), commands execute sequentially but settle+capture runs ONCE
  after the LAST target. Intermediate results carry no frame. Text mode: the
  last `Result:` message carries the frame (existing shape). Tools mode:
  intermediate tool results are bare text; the final tool result is followed
  by the existing frame user-message. Single-call turns are byte-identical
  to today (settle+capture per action).
- Implementation: the per-action settle block was refactored verbatim into
  `_settle_and_capture()` inside `brain.run` (fixed-settle and
  settle-until-stable paths unchanged; 244 pre-existing tests pass unmodified
  on this behaviour). Deferral is decided pre-loop from the parsed commands.
- Prompt (MD-B2): `BATCH_RULES` appended ONLY when the flag is on:
  "independent steps can be sent together in one turn (multiple tool calls /
  multiple lines); you will see one frame after the batch — batch only steps
  whose later ones don't depend on seeing intermediate screens."
- Prompt-hash note: evalharness rows record `batch_capture` and the sha
  includes BATCH_RULES when on (appended after numbers-first, matching brain).

Assumed microdecisions (Feature 1):
- MD-B1: an ok `done` short-circuits the batch exactly as today — no
  post-done frame is ever sent, trailing calls after `done` never execute.
  A REFUSED `done` (HI-09) captures the deferred single frame and attaches
  it to the refusal result, so the retry sees the post-batch screen.
- MD-B2: batch guidance appended only when the flag is on (default prompt
  unchanged).
- MD-B3: if the last target is guard-refused (blind-click / cycle-block /
  alt-tab), no frame is captured that turn — same as that command alone today.
- MD-B4: `say` never counts as a target and never triggers capture (existing
  screen-neutral rule kept); a batch ending in `say` captures after the last
  non-say target.

Tests (tests/test_batchpy.py): multi-call text turn captures exactly 1
(frame count via counting capture), OFF captures 3, single-call turns
unchanged (1 each), tools-mode history shape (bare intermediate + one frame
after final tool result), done mid-batch (trailing call unexecuted, 0
captures), BATCH_RULES presence only when on, evalharness row+capture count.

## Feature 2 — python escape hatch

- New verb/tool `python`: text `python <code>` (rest of line, single-line,
  semicolons ok); tools `python{code:string}` (multiline ok). Added to
  `VERBS` (end), `TOOL_SCHEMAS`, parser, `command_from_tool_call`. Restricted
  toolset does NOT include it (TOOLSETS["restricted"] unchanged).
- Execution (`src/freefall/pyexec.py`): `ComputerAPI` desugars every call to
  a `Command` run through the SAME backend executor, so host and VM share one
  adapter: `move(x,y)` (internal verb, grid 0-1000; Live `desktop.move` via
  pixel mapping, OSWorld `MOVE_TO`), `click(x,y)`, `scroll(direction,ticks)`,
  `press(chord)`, `type(text)`, `wait(seconds)`, `open(name)`,
  `screen_size()`. Bound as `computer` (alias `api`) in the script namespace.
  Live binds `ComputerAPI(self.run, geometry size)`; OSWorld binds
  `ComputerAPI(self.run, self._size)`; `ComputerAPI.from_computer(computer)`
  binds any `computer.Computer`.
- DryRun: records only, NEVER executes (`[dry-run] python -> recorded, NOT
  executed`); no API calls possible.
- Observation: success `python executed (N computer call(s)) [posted]` +
  stdout (truncated at 2000 chars, MD-PY1); exception → `python -> ERROR:
  <Type>: <last traceback line> [error: python]` (+ any stdout so far);
  timeout → `[error: python-timeout]`.
- Prompt: python line in SYSTEM/SYSTEM_LIVE command lists and a tools-mode
  paragraph describe the API, when to use it (custom sequences built-ins
  can't express), and "keep scripts short". SYSTEM_MINIMAL unchanged (MD-PY5:
  minimal ablation does not teach python, parser still accepts it).

Safety — honest limits (MD-PY2): `exec` runs IN-PROCESS with restricted
builtins (small safe set + common exception types) and imports limited to
math/time/random/string/json via a guarded `__import__`. Timeout is a
`signal.setitimer` 10 s hard cap in the main thread (skipped off-main-thread).
This is a power tool, NOT a sandbox: in-process exec can in principle escape
via attribute introspection on the api object/host objects, and the model
already controls the desktop through the normal tools. Do not treat the
restricted namespace as a security boundary; a subprocess jail is follow-up
work if python stays. Risks: runaway loops burn 10 s/turn; scripts can spam
many desktop actions in one turn (each desugared action still goes through
the same portal/VM path); stdout truncation can hide long output (last-line
exception text is kept). Morning decision needed: keep in-process exec, or
require subprocess isolation before any default-on?

Assumed microdecisions (Feature 2):
- MD-PY1: timeout 10 s, stdout cap 2000 chars, exception obs = type + last
  traceback line.
- MD-PY2: restricted-builtins/imports design above (not a sandbox guarantee).
- MD-PY3: API exposed as both `computer` and `api`; `open(name)` included.
- MD-PY4: `move` is an internal Command verb only (not in VERBS, no parser
  line, no tool schema) handled by Live and OSWorldExecutor.
- MD-PY5: SYSTEM_MINIMAL unchanged.

Tests: text parse (semicolons, empty→bad-args), tool schema + multiline
command, prompt coverage in all four full/tools prompts, fake-computer
move+click+scroll sequence recorded (with screen_size print), Live desktop
calls, OSWorld MOVE_TO/CLICK/scroll-launch, DryRun records-not-executes,
exception observation, timeout observation (0.2 s test cap), stdout
truncation, import restriction (math ok, os rejected), builtin restriction
(open() unavailable).

## Tests

Full suite in worktree: 259 passed (244 pre-existing + 15 new in
tests/test_batchpy.py), `umask 022 && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider`.

## Measurement

**Live part SKIPPED (pending rerun).** :8080 never served profile A during
this lane: polled `/v1/models` every 60 s from 14:04 to 14:23 (20 polls, all
`Qwen4-35B-A3B`); at 14:25 the basalt server + repeat-f VM driver batch had
been running 48 min (`repeat-f-basalt-thinkingoff`, started 13:36). Per brief
(up to ~2 h poll for A identity, else skip and say so), no live numbers were
taken against F and none are claimed. The exact rerun, once A is restored:

```bash
cd ~/projects/ai-stack/apps/freefall-batchpy
# OFF (recorded-baseline settings: latency-inference.md invocation)
.venv/bin/freefall evalharness --live --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off --ablation baseline --out runs/batchpy-live-off.jsonl
# ON (identical + flag); compare wall time, turns, verb/exact from the rows
.venv/bin/freefall evalharness --live --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off --ablation baseline --batch-capture --out runs/batchpy-live-on.jsonl
# python observe-only (DryRun tools mode; model MAY use python, not forced):
.venv/bin/freefall run --tools --text "open the calculator and compute 2+2" \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf
```

Honest caveat for that rerun: the recorded `baseline` ablation has NO frames
by design (`needs_capture=False`, DryRun), so ON-vs-OFF there isolates the
BATCH_RULES prompt effect only — capture savings cannot show. The frame
saving itself is proven at unit level (3-command turn: 3 captures OFF → 1
capture ON, tools-mode history shape asserted). A wall-time frame ablation
needs a per-action-frames config (e.g. `cli run --observe` DryRun, or a new
evalharness ablation with `per_action_frames=True`) — morning decision.

Mock-mode CLI sanity (no server): `evalharness --ablation baseline` with and
without `--batch-capture` both 5/6 verb + 5/6 exact, mean 1.7 turns (expected:
scripted replies ignore prompts; captures are off in baseline).
