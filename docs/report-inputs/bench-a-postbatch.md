# BENCH-A post-batch — profile A (default) only, in-tool harness eval

Date: 2026-12-26 ~04:57–05:00 IST. Lane: BENCH-A (morning benchmark, DEFAULT PROFILE ONLY).
Subject: quality change from the overnight harness-improvement batch (HI W1–W7)
on profile A, measured with the same in-tool evalharness protocol as the
2026-12-25 baseline (`docs/report-inputs/live-eval-runs.md`): 6 tasks × 4
ablations, thinking off, DryRun executor (commands recorded, never executed).

## Gate and HEAD

- Waited for `docs/report-inputs/integration-done.md`, then per HOLD UPDATE
  waited until it recorded `hi-w7-tts` merged (full W1–W7 batch).
- Code HEAD at bench: `3392110` (INTEGRATOR record for W7 merge `70addc1`).
  Integrator-reported suite in main venv: 158 passed (153 after W6 + 5 W7
  `test_cli_speak`); this lane did not re-run the suite.
- Pillow parity verified in main `.venv`: Pillow 13.0.0 importable
  (declared `Pillow>=10` from W6 `framediff.py`; integrator installed it).
- Baseline comparator: live run 2026-12-25, code HEAD `2de8b86`, raw
  `runs/evalharness-live-A.jsonl` — not overwritten by this lane.

## Server (profile A only, started and stopped by this lane)

```bash
cd ~/projects/ai-stack
MODEL=~/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
MMPROJ=~/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.mmproj-f16.gguf \
CTX=32768 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8" \
  setsid nohup engines/scripts/serve-llamacpp.sh > logs/engine-A-openskydive.log 2>&1 &
```

- `/health` ok ~10 s after start; `/v1/models` id =
  `/home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf`
  (same served id as baseline); VRAM 14,570 MiB under load.
- **Stopped at end of this lane** (`kill` llama-server PID 1146387): no
  `llama-server` process, `/health` down, `nvidia-smi` 18 MiB used
  (gnome-shell only). Server left **OFF** deliberately, as instructed.

## Commands run

Mock (full, all ablations; scripted provider, plumbing only):

```bash
cd ~/projects/ai-stack/apps/freefall
.venv/bin/freefall evalharness --thinking off \
  --out runs/evalharness-mock-postbatch-20261226T045706.jsonl
```

Live (flags exactly as the 2026-12-25 baseline run in `live-eval-runs.md`,
only `--out` timestamped/differently named):

```bash
.venv/bin/freefall evalharness --live \
  --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off \
  --out runs/evalharness-live-A-postbatch-20261226T045706.jsonl
```

Live run: 24 rows, wall 64 s, exit 0. Model-io ground truth:
`~/projects/ai-stack/logs/model-io/20261226T045711-evalharness/` (88 calls,
88/88 with `chat_template_kwargs.enable_thinking=false`, 0 responses
containing an error). Defaults as baseline: `--max-turns 5`,
`--max-tokens 32768`, `--timeout 600`. No retries needed at provider level.

Sanity (see § Sanity below):
`freefall run --text "open the calculator and compute 2+2"` in dry-run
(no `--live`, no consent), with explicit `--base-url`/`--model`/`--thinking off`
matching the live eval and `--no-speak` (rationale in Sanity).

## Live before/after (n=6 tasks per ablation; 1 task = 17 points/cell)

| ablation | verb 2026-12-25 → post-batch | exact 2026-12-25 → post-batch | mean turns → | errors (total) → |
|---|---|---|---|---|
| baseline | 2/6 → **2/6** | 1/6 → **1/6** | 3.3 → 3.3 | 0 → 1 |
| minimal-prompt | 0/6 → **1/6** | 0/6 → **0/6** | 3.7 → 4.2 | 0 → 3 |
| restricted-tools | 1/6 → **1/6** | 1/6 → **1/6** | 1.8 → 3.3 | 0 → 4 |
| initial-frame | 1/6 → **2/6** | 1/6 → **1/6** | 3.2 → 3.8 | 0 → 4 |
| **all 24 rows** | 4/24 → **6/24** | 3/24 → **3/24** | 3.0 → 3.7 | 0 → 12 |

Errors = sum of per-row `n_errors` (parse/rejected commands; executed-ok
`lines` in the JSONL exclude them — same scorer accounting as baseline).
Thinking recorded `off` in 24/24 post-batch rows; `image_sent` 6/6
initial-frame rows (portal captures succeeded, as baseline).

Only 2 of 24 rows changed verb score (both fail→pass, none pass→fail):

- `minimal-prompt/click-target`: baseline `click 100 100`, `say done`
  (answer stop) → post-batch `click 300 150`, `done "Clicked the blue
  button …"` (after a rejected bare `done`, retried with text; n_errors 1).
- `initial-frame/click-target`: baseline `click 959 35`, `say done` →
  post-batch `click 527 714`, `done "Clicked the blue button …"`
  (same bare-done retry pattern; n_errors 1).

No row changed exact score. Stopped reasons renamed by design: post-batch
16/24 rows stop `done_unverified` (was `done` 6/24 + `answer` 9/24 in
baseline accounting); scorer verb/exact matching is unchanged.

## Mock results (scripted provider; plumbing validation, not model scores)

`runs/evalharness-mock-postbatch-20261226T045706.jsonl` (+ `.md`):

| ablation | verb | exact | mean turns | errors |
|---|---|---|---|---|
| baseline | 5/6 | 5/6 | 1.7 | 0 |
| minimal-prompt | 5/6 | 5/6 | 1.7 | 0 |
| restricted-tools | 4/6 | 4/6 | 1.7 (was 1.5 on 2026-12-24) | 1 (was 0) |
| initial-frame | 5/6 | 5/6 | 1.7 | 0 |

Pass counts identical to the 2026-12-24 mock. The restricted-tools delta
is mechanical and expected post-W3: the scripted bare `done` for
`click-target` is now rejected (1 error) and retried (+1 turn), exactly
the plumbing change the mock exists to expose. Prompt sha changed
(full `644135ad…` → `67b0acea…`; minimal `1531c3d5…` → `f27ded33…`),
proving the new prompt text is what was sent; rows gained
`done_claimed` / `per_action_frames` fields and `thinking: "off"`.

## Sanity — `freefall run` tool path post-merge

```bash
.venv/bin/freefall run --text "open the calculator and compute 2+2" \
  --base-url http://127.0.0.1:8080/v1 \
  --model /home/archit-gore/models/skydive/A-holo4-27b/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf \
  --thinking off --no-speak
# trace: runs/20261226T045822.jsonl ; stdout log: runs/sanity-postbatch-20261226T045706.log
# model-io: ~/projects/ai-stack/logs/model-io/20261226T045822/requests.jsonl
```

- Result: 5 turns, all recorded dry-run (not executed, no consent sought):
  `open Calculator`, `click 200 200`, `type "2+2"`, `press return`,
  `done Opened Calculator and computed 2+2`; parse_errors 0; trace elapsed
  2.16 s; stopped `done_unverified`; process exit 1 by design
  (`cli.py`: unverified done on an action task is not success).
- `--no-speak` deviation, deliberate: post-W7 `run` speaks say/done by
  default via Edge→Piper TTS to the speakers. The brief's sanity purpose
  is proving the tool path, so TTS audio/network was excluded; TTS wiring
  itself is covered by integrator/W7 tests, not by this bench. Without
  `--no-speak` the same commands would have been attempted aloud.

## What changed in code since baseline

Baseline launch code HEAD `2de8b86`; bench HEAD `3392110`. The pure
harness-improvement batch is `5b21dec..3392110` (pre-batch code diff
`2de8b86..5b21dec` is only path-move touches in `model_log.py`/`voice.py`).
Batch diff (src+tests+pyproject): 22 files, +1949/−153. Merges (all
ancestors verified by integrator): W1 app-name resolution `5424f7a`,
W2 wait verb `0dabe2c`, W3 trust (`done_unverified`, prose split) `8cb43c4`
+ fix `04fa2d5`, W4 honesty (trace header/terminal, lazy ModelLog,
initial-frame decoupling) `d3b4e91`, W5 parser hardening `ed9952a`,
W6 framediff breaker `fc09093`, W7 TTS say/done + `--no-speak` `70addc1`.
New files include `src/freefall/framediff.py` (+Pillow dep),
`src/freefall/grounding.py`, `tests/test_cli_speak.py`. Prompt text changed
(new system-prompt sha above: wait grammar, trust rules, press-not-type).

## Honest interpretation

- **Flat headline.** The baseline ablation is numerically identical
  (2/6 verb, 1/6 exact, 3.3 turns). Across all 24 rows verb passes went
  4→6 and exact stayed 3→3. At n=6 per cell this is plumbing-grade:
  one task flipping is 17 points of a cell, and both flips are the same
  task (`click-target`) in two ablations via the same retry mechanism.
  No quality-improvement claim is supported by these numbers alone.
- **Visible cost of the new trust semantics.** Mean turns rose 3.0→3.7
  overall (restricted-tools 1.8→3.3) and row errors 0→12. Model-io shows
  8 bare `done` replies now rejected as errors, with the model usually
  retrying `done` with text (its summaries sometimes narrate the
  rejection). That is the intended HI-09 behaviour — a bare claim no
  longer counts as verified success — but under this scorer it buys no
  verb/exact points; it buys an extra turn and an error count.
- **New tools exercised — wait yes, app-resolution no.**
  `wait` was executed 4 times in live rows (restricted night-mode
  `wait 3`, restricted edit-note `wait 2`, initial-frame calc-2plus2 and
  shortcut-claim `wait 2`). None is in a passing sequence; in both
  initial-frame cases the wait consumed budget and the run stopped at
  budget before any `done` (both rows failed before the batch too).
  App-resolution (W1) is **not** exercised by this bench: the eval
  executor is DryRun, which records `open …` without resolving or
  launching — e.g. initial-frame edit-note's invented `open text_editor`
  is recorded ok here and says nothing about Live resolution success.
- **Breaker, suggestive only.** Consecutive-repeat executed lines fell
  4→1 across live rows; initial-frame night-mode repeated
  `click 947 12` twice then changed action, instead of the baseline's
  triple-repeat `no_progress` stop. One row, with prompt also changed —
  not evidence framediff alone did it.
- **Not measured here:** TTS output (W7, disabled in sanity, absent from
  evalharness path), Live app launching, real desktop execution, and any
  profile other than A. Live execution remains gated on consent/portal
  paths none of these runs used.

## Raw artifacts

- Live post-batch: `runs/evalharness-live-A-postbatch-20261226T045706.jsonl` (+ `.md`)
- Mock post-batch: `runs/evalharness-mock-postbatch-20261226T045706.jsonl` (+ `.md`)
- Baseline (untouched): `runs/evalharness-live-A.jsonl`, `runs/evalharness-mock-20261224.jsonl`
- Model-io: `logs/model-io/20261226T045711-evalharness/` (live eval),
  `logs/model-io/20261226T045822/` (sanity)
- Sanity: `runs/20261226T045822.jsonl`, `runs/sanity-postbatch-20261226T045706.log`
- Server log: `~/projects/ai-stack/logs/engine-A-openskydive.log`
- Comparator record: `docs/report-inputs/live-eval-runs.md`; protocol: `docs/harness-eval.md`
- Server stopped, VRAM 18 MiB, `/health` down — left OFF.
