# BATCH-MEASURE — `--batch-capture` ON vs OFF in the VM (hi-batch-python)

Date: 2026-12-30. Branch `hi-batch-python`, worktree
`~/projects/ai-stack/apps/freefall-batchpy`. **Not merged.** Prior live
attempt was blocked (host Screenshot portal outside a Desktop session;
:8080 serving profile F); this run uses the contained OSWorld VM
(`VmComputer`), so no host desktop/portal is involved.

## Method

- Driver: `evals/batch_measure.py` (this worktree; minimal adaptation of
  `evals/repeat-bench/vm_driver.py`: freefall sources = this worktree,
  arm = `brain.run(batch_capture=False/True)` only). ONE VM boot for the
  whole batch; fixture copied into the guest; navigation verified by the
  blue-pixel probe before each trial.
- Scenarios (the 2 capturing repeat-bench cases): **C06** F1-tab-skeleton
  (tab-cycle: open each post in turn, read analytics) and **C13** F2-feed
  (`scroll=1800`, scroll-traversal). n=4 trials/arm/case = 16 trials,
  arms interleaved per trial with rotating order.
- Arms: OFF = per-action settle+capture (today's behaviour);
  ON = `--batch-capture` (settle+capture once after last ok action of a
  multi-call turn + `BATCH_RULES` prompt appended).
- Fixed: thinking off, temperature 0.2, tools mode, max_turns 30,
  max_wall_time 300 s/trial, cycle_memory/traversal off, settle default.
- Server: profile A identity verified before the run
  (`/v1/models` id == `…/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf`,
  the driver refuses otherwise) under lock
  `~/.local/share/agent-coordination/resources/gpu.lock`. Server ctx 32768 for
  this run; driver compaction budget matched (`context_tokens=32768`).
- Metrics per trial: driver wall (incl. ~3–8 s navigation), turns,
  commands, brain captures (closure counter; navigation probes excluded),
  multi-call turns + python calls (parsed from trace `tool_calls`),
  stopped/done_claimed, fixture numbers matched in the final summary
  (score_trial `success` is null in VM batches — no reference frames).
- Raw data: `runs/batch-measure/run1/results.json` (+ traces/frames,
  worktree-local); committed copy `batch-measure-results.json` beside
  this doc. Model I/O: `logs/model-io/20261230T102113-batchmeasure/`.
- Unit proof re-run today: `tests/test_batchpy.py` 15 passed
  (3-command turn: 3 captures OFF → 1 capture ON, tools-mode shape).

## Results

| arm | n | wall mean (s) | wall median (s) | turns mean | captures mean | done_claimed | multi-call turns | python calls |
|---|---|---|---|---|---|---|---|---|
| OFF | 8 | 71.9 | 65.4 | 8.5 | 8.6 | 7/8 | 0 | 0 |
| ON  | 8 | 71.8 | 70.2 | 11.0 | 11.1 | 7/8 | 0 | 0 |

Per case (median wall / turns / done):

| case | OFF | ON |
|---|---|---|
| C06 tab-cycle | 30.2 s / 5 / 3-4 | 29.0 s / 5 / 4-4 |
| C13 feed scroll | 82.5 s / 11.5 / 4-4 | 95.0 s / 14.5 / 3-4 |

Full per-trial rows are in `batch-measure-results.json`. Failure shape is
arm-symmetric: one `no_progress` stop per arm (C06-t03-off, C13-t03-on),
all other trials `done_unverified` with claimed done; fixture numbers
matched in summaries are comparable (medians: C06 12 vs 12, C13 41 vs 39).

## Why there is no saving: the mechanism never engaged

- **Multi-call turns: 0 of 156 turns in both arms.** Commands == turns
  in every trial — profile A in tools mode emitted exactly one tool call
  per turn, even with `BATCH_RULES` in the prompt. Verified live: the
  batch-rule text ("you will see one frame after the batch") appears in
  exactly 88 model-io requests = the ON arm's 88 turns, and in 0 OFF
  requests — so the ON prompt really reached the model; it simply does
  not change its one-call-per-turn habit.
- Captures therefore track turns 1:1 in both arms (69 vs 68 OFF
  captures/turns incl. initial frames; 89 vs 88 ON). The ON arm's higher
  mean turns/captures is ordinary sampling variance (one 23-turn
  C13-t02-on outlier), not a batching effect — with multi=0 the two arms
  are the same code path except prompt text.
- Wall means are identical (71.9 vs 71.8 s); wall/turn is dominated by
  model latency, not settle+capture.
- **Python tool usage: 0 calls** in 156 tool calls across both arms
  (the prompt teaches it in both arms on this branch; the model never
  emitted it unprompted-by-force).

Code-verified upper bound if a model *did* batch: each deferred action
saves one settle+capture = 0.5 s settle + one VM capture (~0.2–1 s) per
skipped frame, i.e. a k-call turn saves (k−1)×(0.5 s+capture). Unit
proof: 3→1 captures. But at k=1 (observed), saving = 0 by construction.

## Verdict: SKIP merging this branch on latency grounds

Batching does **not** save wall time here, because the model never sends
a multi-call turn for the SAVING to act on — and it does not harm success
either (7/8 done both arms), because with k=1 the ON path is identical
to OFF. The feature is inert-but-harmless default-OFF; the python tool
was never used live (0 calls) and its in-process-`exec` safety decision
(MD-PY2 in `batchpy-report.md`) remains open. Recommendation: **do not
merge `hi-batch-python` as a latency win.** Park it; revisit only if a
future prompt/model/test shows multi-call turns actually occurring, then
re-run this driver — expected saving is then (k−1) settle+captures per
multi-call turn, measurable directly from the captures column.

## Server/lock incident (honest record)

At 10:41:38 the OSWORLD-HARNESS lane took the lock (their
`workload=osworld-harness-a … ctx=57344`), replaced my just-finished
batch server, and started profile A (-c 57344, --cache-ram 2048) minutes
after my last trial completed (my server served all 16 trials, verified
in `logs/batch-measure-engine-A.log`; theirs served zero inference
requests). My cleanup `pkill` then mistakenly killed their
just-started server ~3 s after it loaded. I restored it with their exact
args (log `logs/engine-A-openskydive.log`), verified `/health` ok and
`/v1/models` == A GGUF, and left their lock file untouched — A is
running on :8080 as the osworld lane left it.
