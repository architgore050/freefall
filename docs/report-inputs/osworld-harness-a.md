# OSWorld-through-our-harness — profile A (VmComputer + brain.run)

OSWORLD-HARNESS lane, 2026-12-30. The missing cell from BENCH-HARNESS-F
(`benchmark-harness-f.md`): profile A on the same OSWorld-Verified 12-task
subset (`evals/osworld/manifests/subset12_harnessf.json` — os x2, chrome x2,
calc x2, writer x1, vs_code x2, multi_apps x3), but through OUR harness
instead of OSWorld's native `PromptAgent`. VM only (OSWorld Docker guest),
no desktop trials.

## Method (conditions pinned)

- Runner: `evals/osworld/run_harness_a.py` (new), run under
  `evals/osworld/.venv` with `apps/freefall/src` on the path (VmComputer
  needs the OSWorld venv deps; same direct-driver wiring as the
  latency-harness VM smoke / repeat-bench `vm_driver.py`).
- One `VmComputer` boot (17.1 s, 1920x1080); per task `env.reset(task_config)`
  runs OSWorld's own setup, then a fresh `OSWorldExecutor` on the reset
  controller. Upstream environment sleeps kept for parity with the native
  run: 60 s after reset (`lib_run_single`), 20 s before `evaluate()`.
- `brain.run(instruction, chat, computer.run, live=True, capture=...)`:
  initial frame + fresh frame after every action, tools mode
  (`tool_schemas()`), temperature 0.2, **thinking OFF** (`provider.chat`
  `chat_template_kwargs.enable_thinking=false`, parity with native),
  `max_turns=30`, `max_wall_time_s=600`, no summarizer;
  cycle_memory / numbers_first / traversal prompts OFF. These are the
  repeat-bench VM baseline-arm settings (the protocol behind A's v2 47.6%
  repeat baseline), **not** the cli `--computer vm` product defaults
  (cycle-memory + numbers-first + settle-until-stable on) — stated
  explicitly because the settle-stable combo measured 30 s/command in the
  latency VM lane and would have dominated this batch's wall.
- Score: independent `env.evaluate()` after `brain.run` returns
  (success = score > 0.5, OSWorld convention from `score_harnessf.py`);
  the model's `done` claim is never the metric. All 12 scores are exactly
  1.0 or 0.0.
- Cycles: repeat-bench `scoring.py` (`score_trial`) on each `brain.run`
  trace + captured frames — v1 episode = fingerprint cluster (downscale
  x16, tol 16/255, same-state <=0.005 changed cells) visited >=3 times;
  v2 pathological revisit = revisit with no novel cluster since the
  previous visit. Re-scored offline after the batch: all 12 rows reproduce
  exactly.
- Server: profile A via `engines/scripts/serve-llamacpp.sh`
  (the script passes `EXTRA_ARGS` through, line 31):
  `MODEL=~/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf MMPROJ=...mmproj-f16.gguf CTX=57344 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram 2048"`
  — verified live: `/v1/models` id = A GGUF, `n_ctx=57344`, 15,600 MiB VRAM.
  Lock `logs/.latency-measure.lock` held for the batch and released after;
  A left running (see §GPU handover for the 10:41 incident).

## Results — 9/12 through our harness (native A: 0/12, native F: 2/12)

| Task (domain, id[:8]) | Ours A score | Ours turns | Ours stop | Native A score (actions) | Native F score (steps) | v1/v2 ours |
|---|---|---|---|---|---|---|
| os e0df059f (smoke rename) | **1** | 8 | done_unverified | 0 (0) | 0 (15) | 1/1 |
| os 5ea617a3 (restore deleted) | **1** | 4 | done_unverified | 0 (0) | 0 (15) | 0/0 |
| chrome bb5e4c0d (Bing default) | **1** | 7 | done_unverified | 0 (15) | 0 (15) | 0/1 |
| chrome 35253b65 (desktop shortcut) | **1** | 6 | done_unverified | 0 (0) | 0 (13) | 0/0 |
| calc 357ef137 (total earned) | **1** | 5 | done_unverified | 0 (0) | 0 (15) | 0/1 |
| calc 42e0a640 (Sheet2 sums) | 0 | 7 | no_progress | 0 (0) | 0 (15) | 1/1 |
| writer 0810415c (line spacing) | 0 | 3 | no_progress | 0 (0) | 0 (15) | 0/1 |
| vs_code 0ed39f63 (text->test) | **1** | 8 | done_unverified | 0 (0) | 0 (15) | 1/1 |
| vs_code 276cc624 (wrap column 50) | **1** | 7 | no_progress | 0 (0) | 0 (15) | 1/1 |
| multi 510f64c8 (code ~/Desktop/project) | **1** | 3 | done_unverified | 0 (0) | **1** (3) | 1/1 |
| multi 2b9493d7 (force-quit Writer) | **1** | 6 | no_progress | 0 (0) | **1** (5) | 1/1 |
| multi a74b607e (install extension) | 0 | 3 | no_progress | 0 (0) | 0 (15) | 0/0 |

Aggregates:

| Metric | Ours A (this lane) | Native A | Native F |
|---|---|---|---|
| Success (env.evaluate > 0.5) | **9/12 = 75%** (mean 0.75) | 0/12 | 2/12 = 17% |
| v1 cycle tendency | 6/12 = 50% | 1/12 (only task with actions) | 10/12 = 83% |
| v2 tendency | 9/12 = 75% | 1/12 (idem) | 11/12 = 92% |
| Identical-cmd streak >=3 | 3/12 (all 3 failures) | 1/12 | 8/12 |
| Turns/steps | median 6, mean 5.6, total 67, range 3–8 | median 15 steps | median 15 steps |
| Stopped mix | done_unverified 7, no_progress 5, budget/wall 0 | max_steps mostly | max_steps 10/12 |
| Brain wall | 271.2 s total, median 26.7 s/task (range 10.9–30.0) | — | — |
| Task wall (reset+60s+brain+20s+eval) | 1448.3 s total, median 125.4 s/task | 120–387 s/task* | 109–177 s/task |

* native A os/e0df059f window distorted by a host clock jump (see
benchmark-harness-f.md). Batch driver wall 10:43:15→11:07:42 IST (24.5 min)
including VM boot and resets (reset median 17.2 s, evaluate median 0.9 s;
the fixed 60 s + 20 s upstream sleeps are most of every task's wall).

Reading the v2 number honestly: v2 tendency 75% here is **not** 9 stuck
tasks — 7 of the 9 successes carry v2=True, driven by consecutive
same-state frames in short successful trajectories (e.g. multi 510f64c8:
clusters [0,0,0] over 3 turns — the typed terminal command changes too few
fingerprint cells to leave the initial cluster; vs_code 276cc624: settings
applied, then turn-after-turn unchanged frames until the no_progress
breaker fires at turn 7). The scorer counts initial + per-action frames,
same as the repeat-bench baseline. The discriminating signals on this
subset are success (9/12 vs 0/12 native A) and identical-command streaks
(only the 3 failures ever repeat a command 3×; median turns 6 vs native
15-step exhaustion).

## Failure notes (the 3 zeros, verified on final frames)

- **calc 42e0a640** — clicked a data cell, ctrl+c, clicked A20, then
  `press ctrl+shift+u` left cell A20 in edit mode with a stray "u"
  (formula bar shows `u`, final frame f0008), followed by `press ctrl+z`
  x3 identical → no_progress at turn 7. Never created Sheet2 or sums.
- **writer 0810415c** — `click 337 364` three times in a row (cursor into
  the first paragraph, final frame), never opened Format > Paragraph;
  identical-command breaker at turn 3. Same first-click sticking shape as
  native F's writer task, stopped at turn 3 by our breaker instead of
  burning 15 steps.
- **multi a74b607e** — `click 982 128` x3 (Chrome apps-grid icon; frames
  cycle through menu open/close states), never entered chrome://extensions
  or developer mode; no_progress at turn 3.

Two successes stopped as `no_progress` *after* the effective action
(vs_code 276cc624 wrap column set to 50; multi 2b9493d7 `kill 2178` sent,
then repeated `pgrep -a soffice` on an unchanged terminal) — the
unchanged-screen breaker firing on a finished task. `env.evaluate()`
scores both 1.0 independently of the stop reason; counted as successes
here, flagged so the stopped-mix isn't misread as 5 failures.

## Comparison vs native harness

- **A's native 0/12 was a grammar/interface block, and our harness removes
  it.** Native A executed actions in only 1/12 tasks (0-1 fraction coords
  read as pixels, prose-only elsewhere — benchmark-harness-f.md §5). Here
  A emitted valid tool calls in 12/12 tasks (67/67 commands executed ok,
  0 parse/execution errors) and finished 9 tasks by the env's own
  evaluator, including both tasks native F won (510f64c8 in 3 turns,
  2b9493d7 in 6) with ordinary click/type/press sequences — no one-shot
  `typewrite` luck needed.
- **Not a clean A-vs-F model comparison:** max_turns 30 vs native 15
  steps, temp 0.2 vs 0, tools-on-0-1000-grid vs raw pyautogui pixels,
  initial frame + per-action frames + long history + no_progress breaker
  vs last-3 history and no breaker, brain wall cap 600 s. F through our
  harness on OSWorld was not run in this lane.
- **Cycles persist but are breaker-bounded:** all 3 failures are
  identical-command ×3 stops at turns 3–7 (writer/a74 at turn 3), where
  native F burned 12–14 identical clicks to step 15 on the same writer
  task. Our harness does not prevent A's sticking; it detects it ~4×
  earlier and the long history + initial frame let A solve the other 9
  without ever repeating a command.
- Known VM-harness quirk carried into this run (not fixed): the guest
  controller's WAIT handling is a no-op (early return in
  `desktop_env/controllers/python.py:505`), so the model's `wait` commands
  effectively settle only via brain's 0.5 s settle + model-call latency.
  Task loads were covered by the upstream 60 s reset sleep. No task in
  this batch issued a `wait` tool call.

## Artifacts

- Raw: `evals/osworld/results-harnessA/summary.json` + per-task
  `<domain>__<id8>/{frames/fNNNN.png, trace.jsonl, latency.jsonl, result.txt, row.json}`
  (27 MB); driver `evals/osworld/run_harness_a.py`; log
  `logs/osworld-harnessA.log`; model-io `logs/model-io/20261230T104315-osworld-harnessA/`.
- SETUP_LOG entry appended (2026-12-30T11:0x OSWORLD-HARNESS).

## GPU handover

Lock `logs/.latency-measure.lock` taken at 10:21 IST; a sibling
BATCH-MEASURE lane had just started profile A at CTX=32768 (10:20) and was
mid-batch, so this lane waited for its batch to complete (10:40), then
killed that server and started the instructed CTX=57344 config. At
10:41:38 that sibling's cleanup `pkill` killed this lane's server ~3 s
after load; the sibling restored it with the exact instructed args
(CTX=57344, `--spec-draft-n-max 8 --cache-ram 2048`, log
`logs/engine-A-openskydive.log`) and verified `/health` + `/v1/models`
(their account is in the BATCH-MEASURE SETUP_LOG entry; the duplicate
bind-fail lines at the top of `engine-A-openskydive.log` are this lane's
own redundant second spawn attempt from the same minute).
Re-verified at batch start and after: `/health` ok, `/v1/models` id =
A GGUF with `n_ctx=57344`, llama-server pid 1734180 cmdline carries
`--cache-ram 2048 --spec-draft-n-max 8`, 15,600 MiB VRAM. Lock released
after the batch; **A left running on :8080** in exactly that config.
