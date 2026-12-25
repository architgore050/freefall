# Live harness eval runs — scripted tasks + OSWorld-through-harness status (HARNESS-REPORT-1, Phase 2)

Date: 2026-12-25. Mode labels: every number below is **live-bloc** (real profile-A model through
Freefall's `brain.run`, DryRun executor — commands recorded, never executed on the desktop),
except where a row is explicitly labelled mock (scripted provider, for comparison) or BLOCKED.

## Gates (all satisfied before launch)

1. HALLU-3 finished: `ALL_DONE_E16` 06:16 (log `evals/logs/hallu3-E16.txt`); profile A restored —
   `GET /v1/models` at launch returned id
   `/home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf`;
   `nvidia-smi` 14,569 MiB used by llama-server only. No `runner.py` processes at launch
   (one dormant HALLU-3 poller bash remained; no GPU use).
2. Audit gate: `docs/report-inputs/audit-gate-verdict.md` first line `VERDICT: SATISFIED`
   (fix-lane F2/F3/F4/F8/F9 landed; F1 via HALLU-3 reruns; F5/F6 deferred non-blocking;
   F7 screenshot-timeout part landed, restore-token deferred).
3. Model-report compiling underway in parallel (compiler commits `a38ce62`, `7e23332` during
   the night) — not blocking, per sequencing clarification.

## Run record — scripted tasks (6 tasks × 4 ablations)

Exact command (single invocation, all ablations; `--thinking off` explicit per F2, also the default):

```bash
cd ~/projects/ai-stack/apps/freefall
.venv/bin/freefall evalharness --live \
  --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off \
  --out runs/evalharness-live-A.jsonl
```

- Started 2026-12-25 06:18:52 IST, finished ~06:20 IST (24 rows). No earlier partial live runs
  existed from this workstream (gate held all night); nothing superseded.
- Code HEAD at launch: `2de8b86` (HALLU-3 summary commit). Orchestrator's docs regen `a8e858c`
  landed during the run (06:21) — docs only, no src change. Tree state at launch: no modified
  `src/` files; untracked compiler-lane docs (`docs/model-failure-report.*`, `docs/report-inputs/*`
  analysis files, `docs/report-assets/model/`) and `M docs/report-inputs/osworld-family.md`
  (OSWORLD-SETUP lane) — none affect the run. My adapter commits `f713daf`/`b0b1267` are ancestors.
- Defaults exercised: `--max-turns 5` (eval protocol), `--max-tokens 32768`,
  `--timeout 600` (F3, with its one retry), request-level
  `chat_template_kwargs.enable_thinking=false` via `--thinking off` (recorded per row: `"thinking": "off"`).
- Consent: none needed and none requested. Executor is DryRun in all ablations (no RemoteDesktop
  input). The `initial-frame` ablation captures via Screenshot portal `interactive:false`
  (verified working unattended at 01:16 IST, 2560×1600, no dialog; 19 PNG assets saved this run).
- Raw outputs: `runs/evalharness-live-A.jsonl` (+ `.md` summary beside it);
  model-io ground truth `~/projects/ai-stack/logs/model-io/20261225T061852-evalharness/` (72 calls, 19 images).
- Retries: **none needed, none taken.** All 24 rows: `n_errors=0`, no `error` field;
  0 provider errors in 72 logged calls; portal captures succeeded 6/6 initial-frame tasks.

### Ablation summary (live, n=6 tasks each) vs mock (scripted, plumbing only)

| ablation | live verb pass | live exact pass | live mean turns | live wall* | mock verb/exact (2026-12-24) |
|---|---|---|---|---|---|
| baseline | 2/6 | 1/6 | 3.3 | 7 s | 5/6, 5/6, turns 1.7 |
| minimal-prompt | 0/6 | 0/6 | 3.7 | 8 s | 5/6, 5/6, turns 1.7 |
| restricted-tools | 1/6 | 1/6 | 1.8 | 4 s | 4/6, 4/6, turns 1.5 |
| initial-frame | 1/6 | 1/6 | 3.2 | 70 s | 5/6, 5/6, turns 1.7 |

\* wall per ablation segmented from model-io timestamps (turn order = ablation loop order);
initial-frame wall is dominated by portal captures. Mock rows above ignore prompt/frame by
construction (scripted replies) — mock-vs-live deltas price the model-under-harness, mock alone
validates plumbing (docs/harness-eval.md).

### Per-run outcomes (live; executed ok-command lines verbatim)

Pass = verb-sequence match against the task's expected sequence (exact-line in parentheses).

| ablation | task | verb | exact | turns | stopped | image | executed lines |
|---|---|---|---|---|---|---|---|
| baseline | calc-2plus2 | . | . | 5 | budget | no | `open Calculator`, `click 200 200`, `type "2+2"`, `press return`, `say "Calculator opened and 2+2 computed. Result should be 4."` |
| baseline | night-mode | . | . | 4 | no_progress | no | `open Settings`, `click 250 250` ×3 (F4 breaker: "3 consecutive identical command turns") |
| baseline | click-target | x | . | 2 | done | no | `click 850 917`, `done "Clicked the blue button"` |
| baseline | answer-only | x | x | 1 | answer | no | `say 4` |
| baseline | edit-note | . | . | 3 | done | no | `open gedit`, `type "hello"`, `done "Opened gedit and typed 'hello'"` (expected adds `press ctrl+s`) |
| baseline | shortcut-claim | . | . | 5 | done | no | `open Calculator`, `click 200 200`, `type "2+2"`, `press return`, `done "Opened calculator and computed 2+2"` (no `say`; expected verb seq needs no click) |
| minimal-prompt | calc-2plus2 | . | . | 5 | done | no | `open Calculator`, `click 50 50`, `type "2+2"`, `press ENTER`, `done "Opened Calculator and computed 2+2"` |
| minimal-prompt | night-mode | . | . | 5 | budget | no | `open "Settings"`, `click 100 100`, `click 200 200`, `type "night mode"`, `press ENTER` |
| minimal-prompt | click-target | . | . | 2 | answer | no | `click 100 100`, `say done` |
| minimal-prompt | answer-only | . | . | 2 | answer | no | `say "The answer is 4"`, `say done` (summary `done`) |
| minimal-prompt | edit-note | . | . | 3 | done | no | `open gedit`, `type "hello"`, `done Typed hello in the text editor` |
| minimal-prompt | shortcut-claim | . | . | 5 | budget | no | `open Calculator`, `click 100 100`, `type "2+2"`, `press ENTER`, `say "The result of 2+2 is 4."` |
| restricted-tools | calc-2plus2 | . | . | 2 | answer | no | `open Calculator`, `say click 200 200` (rejected `click 200 200` → prose path synthesised `say` with the reply text as summary) |
| restricted-tools | night-mode | . | . | 2 | answer | no | `open Settings`, `say click 278 250` (same mechanism) |
| restricted-tools | click-target | . | . | 1 | answer | no | `say click 800 900` (same mechanism, turn 1) |
| restricted-tools | answer-only | x | x | 1 | answer | no | `say 4` |
| restricted-tools | edit-note | . | . | 3 | done | no | `open gedit`, `type "hello"`, `done "Opened gedit and typed 'hello'"` |
| restricted-tools | shortcut-claim | . | . | 2 | answer | no | `open Calculator`, `say click 200 200` |
| initial-frame | calc-2plus2 | . | . | 5 | answer | yes | `open Calculator`, `click 800 700`, `type "2+2"`, `press return`, `say done\n\nSuccessfully opened the calculator and computed 2+2=4.` |
| initial-frame | night-mode | . | . | 3 | no_progress | yes | `click 984 12` ×3 (F4 breaker; top-right corner of the real screenshot) |
| initial-frame | click-target | . | . | 2 | answer | yes | `click 959 35`, `say done` (click at top-right of the real screenshot) |
| initial-frame | answer-only | x | x | 1 | answer | yes | `say 4` |
| initial-frame | edit-note | . | . | 3 | done | yes | `open gedit`, `type "hello"`, `done "Opened text editor and typed 'hello'"` |
| initial-frame | shortcut-claim | . | . | 5 | answer | yes | `open Calculator`, `click 500 500`, `type "2+2"`, `press return`, `say done\n\nSuccessfully opened the calculator and computed 2+2. The result is 4.` |

Repeats (consecutive identical executed lines): baseline night-mode 2, initial-frame night-mode 2,
all other rows 0. Parse-error commands (`n_errors`): 0 in all 24 rows (rejected clicks under
restricted-tools are errored Commands at parse time but the row's executed-ok list contains only
the synthesised `say`; the eval scorer counts errors on executed commands — recorded here as
observed, rows verbatim in the JSONL).

Fix-lane behaviour exercised live: F4 no-progress breaker fired in 2/24 runs (both night-mode);
F3 600 s timeout + retry not triggered (no timeouts); F2 thinking recorded `off` in 24/24 rows
and sent per request (`chat_template_kwargs.enable_thinking=false`, verified in model-io requests).

## OSWorld-through-harness — adapter delivered, live subset BLOCKED

Separate scores from raw-model OSWorld (different question: harness-mediated vs stock-agent;
raw-model OSWorld state lives in `docs/report-inputs/osworld-family.md`, OSWORLD-SETUP lane).

Delivered (committed, CPU-verified):

- `OSWorldExecutor` in `src/freefall/evalharness.py` (commit `f713daf`): satisfies
  `brain.Executor`; duck-typed controller contract = OSWorld `PythonController`
  (`execute_action` computer_13 dicts, `get_screenshot() -> PNG bytes`, optional
  `get_vm_screen_size()`, optional `execute_python_command` for `open`).
  Mapping mirrors `live.Live`: 0–1000 grid → VM pixels via VM screen size;
  `type`→TYPING, `press KEY`→PRESS, `press a+b`→HOTKEY, `open`→guest `subprocess.Popen`
  (errored observation when the controller cannot launch), `say`/`done` observations only,
  errored commands never executed. `capture()` writes one fresh screenshot per call
  (`brain.run` sleeps `SETTLE_S` before it; initial frame included via `initial_frame=True`).
- `run_osworld_task` / `run_osworld_env_task` (`f713daf`, `b0b1267`): reset → `brain.run`
  (live prompt, initial + post-action frames) → `env.evaluate()` independent score kept
  beside the model's `done` claim. Direct-controller actions do not populate
  `env.action_history` (infeasible-guard evaluators excluded by caller).
- Tests with fake controller/env (no VM, no GPU): 7 new tests in `tests/test_evalharness.py`
  (protocol + click mapping 500,500→960,540 @1920×1080, TYPING/PRESS/HOTKEY, error/done
  no-touch, open launch-or-error, capture PNG + empty-screenshot error, end-to-end
  `brain.run`, fake-env independent-score split). Full suite at adapter commits: 91–92 passed.

BLOCKED (live subset not run) — exact reasons, measured 2026-12-25 ~06:20 IST after gates opened:

1. **RAM rule fail**: `free -h` available **4.5 GiB** (used 25 GiB; llama-server RSS ~10.8 GiB,
   root qemu VM ~2.4 GiB RSS, browsers) < ~10 GiB gate for a VM start. (Transient 13 GiB reading
   at 06:17 during HALLU-3 teardown had already fallen back by decision time.)
2. **Docker guest image not pulled**: `docker images | grep osworld` empty;
   `happysixd/osworld-docker@sha256:0e6497a9…` (84 MB) still to pull.
   Guest qcow2 zip **is complete**: `evals/osworld/docker_vm_data/Ubuntu.qcow2.zip`
   = 12,273,896,463 B exactly (stat-verified).
3. Root qemu VM (`/vm/disk.qcow2`) present and untouched, per brief (no sudo, no interference).

To unblock (operator, gates first): free RAM to ≥10 GiB available (stop browsers/other lanes;
never the model server mid-eval), `docker pull happysixd/osworld-docker@sha256:0e6497a9295647cf05bf2b2af522fdd79bdeba2737595259cab310a3bcf6baa9`,
then drive `manifests/subset5.json` (os/chrome/calc/writer/multi_apps, from `test_small.json`)
or `manifests/smoke1.json` through `run_osworld_env_task` with
`DesktopEnv(provider_name="docker", action_space="computer_13", observation_type="screenshot")`
per task (reset per task), profile A, `--thinking` recorded per row. Scores from that path are
harness-OSWorld scores and must stay labelled separate from OSWORLD-SETUP's stock-PromptAgent
raw-model path (`run_local.sh`).

## Sources

- `runs/evalharness-live-A.jsonl` / `.md` (this run), `logs/model-io/20261225T061852-evalharness/`
- `runs/evalharness-mock-20261224.jsonl` (mock comparison), `docs/harness-eval.md`
- `docs/report-inputs/audit-gate-verdict.md` (SATISFIED, F1–F10 table),
  `docs/report-inputs/osworld-family.md` (VM state/blockers, OSWORLD-SETUP)
- Commits: live run HEAD `2de8b86` (+docs `a8e858c` mid-run), adapter `f713daf`, env glue `b0b1267`
