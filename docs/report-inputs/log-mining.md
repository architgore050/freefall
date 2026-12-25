# Log mining inventory — Freefall runs (HARNESS-REPORT-1, Phase 1 evidence)

Date: 2026-12-25. Scope: evidence inventory only. Labeled observations, no interpretation,
no recommendations. Downstream report compilation is a separate workstream.

## Corpus

| Source | Contents | n |
|---|---|---|
| `apps/freefall/runs/*.jsonl` (session traces) | 2026-12-23T191552 … 2026-12-24T002316 | 10 files, 57 `reply` turns |
| `~/projects/ai-stack/logs/model-io/<run-id>/requests.jsonl` | exact chat JSON per model call + `img-*.png` assets | 8 dirs: 5 with requests (21 calls), 3 empty |
| `apps/freefall/runs/evalharness-mock-20261224.jsonl` | scripted-mock harness eval rows | 24 rows (6 tasks × 4 ablations) |
| `apps/freefall/runs/frames/<run-id>/f*.png` | per-command screenshots | present for 8 live/observe runs |

Overlap: the 5 non-empty model-io runs (`20261223T223435`, `20261223T230249`, `20261223T234041`,
`20261224T000726`, `20261224T002316`) are a subset of the 10 traces. Unique sessions counted once below.

## Method / detectors (operational definitions)

- All replies re-parsed with the shipped parser (`freefall.commands.parse`, default toolset).
  Parser defaults and code era are labelled per run where commits matter:
  settle `7a39240` (2026-12-23 23:02), prose-is-answer `ea0a489` (2026-12-23 23:59),
  initial-frame-for-live `abb1527` (2026-12-24 00:22).
- `repeat_identical`: two consecutive executed ok commands (flattened across turns) with identical
  `line`. `repeat_near`: consecutive clicks differing by ≤2 px per axis, lines not identical.
  `repeat_nonconsec`: click line seen earlier in the run but not immediately preceding.
- `prose_turn`: reply non-empty with zero ok commands under `parse`. `parse_error`: a parsed
  `Command` with `error != None`.
- `blind_first_turn`: first model request of a live run whose messages contain no image part
  (checked in model-io requests; trace-only runs checked via presence of an `initial` frame entry).
- `done_unverified`: run terminated by a `done` command. No runtime predicate exists in
  `brain.run`; verification status below is from SETUP_LOG final-frame checks where recorded.
- Frame identity: SHA-256 of PNG bytes. Frame change: fraction of pixels with per-channel
  summed abs diff > 24 between consecutive frames (Pillow/numpy, system python3), full frame.

## Per-run records (traces, chronological)

| run | mode* | task (first user text) | turns | verbs (ok) | parse errs | prose turns | ident / near / nonconsec repeats | terminal | done text |
|---|---|---|---|---|---|---|---|---|---|
| 20261223T191552 | dry | open the calculator and compute 2+2 (inferred from replies) | 4 | open1 type1 press1 done1 | 0 | 0 | 0/0/0 | done | "Calculator opened and 2+2 computed (dry run - commands recorded but not executed)" |
| 20261223T221847 | dry+observe | describe the screen (inferred) | 2 | say1 done1 | 1 | 1 (t1) | 0/0/0 | done | describes split terminal+monitor view |
| 20261223T222317 | live | open the calculator and compute 2+2 | 10 | open3 click7 | 0 | 0 | 4/0/0 | none (10-turn cap) | — |
| 20261223T222721 | live | open the calculator and compute 2+2 | 10 | open2 click8 | 0 | 0 | 4/0/1 | none (10-turn cap) | — |
| 20261223T223048 | live | open the calculator and compute 2+2 | 10 | open2 click8 | 0 | 0 | 1/2/2 | none (10-turn cap) | — |
| 20261223T223435 | live | Task: open the calculator and compute 2+2 | 9 | open2 click6 done1 | 0 | 0 | 1/1/1 | done | "Successfully opened the calculator and computed 2+2=4" |
| 20261223T230249 | live | Task: open the calculator and compute 2+2 | 7 | open2 click4 done1 | 0 | 0 | 0/0/1 | done | "Successfully opened the calculator and computed 2+2=4" |
| 20261223T234041 | live | Task: So what do you see on the screen? | 3 | open1 type1 | 1 | 1 (t1) | 0/0/0 | none (3 turns, < cap) | — |
| 20261224T000726 | live | Task: What do you see on the screen? | 1 | — | 1 | 1 (t1) | 0/0/0 | prose-as-answer (`said:`) | — |
| 20261224T002316 | live | Task: What do you see? (+initial-frame text) | 1 | — | 1 | 1 (t1) | 0/0/0 | prose-as-answer (`said:`) | — |

\* mode from trace observations (`[dry-run]` prefix = dry) and model-io system prompt
(`THIS IS A DRY RUN` vs `EXECUTE FOR REAL`) where available.

### Empty model-io directories (no requests.jsonl rows, no matching trace)

- `20261223T232808`, `20261223T232920`, `20261224T000656` — 0 requests, 0 images each. No
  corresponding `runs/<id>.jsonl`. Cause not recorded in any artifact inspected.

### Per-run detail (citations)

- **20261223T191552**: t1 `open Calculator`, t2 `type "2+2"`, t3 `press return`,
  t4 `done … (dry run …)`. Frames: 0. Model-io: none (predates `9d5c519` logging).
- **20261223T221847**: initial frame entry present (`where: initial`). t1 prose reply →
  1 parse error (`unknown command 'the'`), observation `[dry-run] … ERROR`. t2
  `say "…split view…"` + `done "Described the screen: …"`. Frames: f0001 (initial), f0002.
- **20261223T222317**: t1 `open calculator` → "cannot open 'calculator': not on PATH…";
  t2 `open gnome-calculator` → opened. Clicks t3–t4 `click 473 650` ×2 (identical),
  t6–t8 `click 493 680` ×3, t9–t10 `click 546 680` ×2. Observations read `clicked 473 650`
  (no mapped-pixel text) for all 7 clicks. Ends t10, no `done`.
- **20261223T222721**: t1 `open Calculator` → cannot-open; t2 `open gnome-calculator`.
  Identical pairs t3→t4 (`click 473 650`), t5→t6 (`click 527 647`), t8→t9→t10 (`click 473 650`);
  `click 473 650` also at t3 (non-consecutive repeat count 1). Observations show mapped pixels
  e.g. `clicked 1211 1040 (grid 473 650)`. Ends t10, no `done`.
- **20261223T223048**: t1 `open calculator` → cannot-open; t2 `open gnome-calculator`.
  Identical pair t6→t7 (`click 472 648`); near pairs t4→t5 (`526 648`→`527 650`),
  t8→t9 (`447 558`→`448 557`); `click 472 648` at t3,t6,t7,t10. Ends t10, no `done`.
- **20261223T223435** (model-io 9 calls, escrow `ea0a489`/`abb1527` both after this run):
  t1 `open Calculator` → cannot-open; t2 `open gnome-calculator`; t3 `click 473 648`;
  t4 `click 526 649`; t5 `click 526 649` (identical repeat); t6 `click 473 648`;
  t7 `click 553 661`; t8 `click 553 662` (near repeat, Δy=1); t9 `done "Successfully …2+2=4"`.
  First image in request 2 of 9. Frames f0001–f0008.
- **20261223T230249** (model-io 7 calls; post-date settle `7a39240` 23:02, pre-date prose/initial fixes):
  t1 `open Calculator` → cannot-open; t2 `open gnome-calculator`; t3 `click` (2-button),
  t4 `click` (+), t5 `click` (2), t6 `click` (=), t7 done (same text as 223435 t9).
  `click 473 648` line recurs non-consecutively (detector count 1). Identical repeats 0.
  First image in request 2 of 7. Frames f0001–f0006.
- **20261223T234041** (model-io 3 calls; pre-`ea0a489`): t1 prose describing desktop, "vertical
  dock", time `"13:05"`, date `"Tue, May 20,"`, `"18°C"`, `"Partly Cloudy"` → 1 parse error,
  observation `ERROR: unknown command 'the' (not executed)`; t2 `open firefox` → opened;
  t3 `type "https://www.google.com"` → typed. First image in request 3 of 3. Frames f0001–f0002.
  No terminal entry; trace ends at t3.
- **20261224T000726** (model-io 1 call; post-`ea0a489`, pre-`abb1527`): single prose reply
  ("purple background and a dock on the left side…"), 0 images in request, observation
  `said: <same text>`. Frames: 0.
- **20261224T002316** (model-io 1 call; post-`abb1527`): single prose reply, image present in
  request 1. Reply text byte-identical to `20261224T000726` reply (335 chars, verified by
  direct comparison). Frames: frames/f0001.png present in trace.

## Pattern counts (trace corpus: 10 runs, 57 turns; model-io: 8 dirs, 21 calls)

| # | pattern (detector) | count | runs affected | example citation |
|---|---|---|---|---|
| 1 | identical consecutive command repeats | 10 | 4 (222317×4, 222721×4, 223048×1, 223435×1) | 223435 t4→t5 `click 526 649` |
| 2 | near-identical click repeats (≤2 px, not identical) | 3 | 2 (223048×2, 223435×1) | 223435 t7→t8 `553 661`→`553 662` |
| 3 | non-consecutive repeated click lines | 5 | 4 (222721×1, 223048×2, 223435×1, 230249×1) | 222721 `click 473 650` at t3,t4,t8,t9,t10 |
| 4 | runs ending at 10-turn cap without `done` | 3 runs | 222317, 222721, 223048 | all end at t10 |
| 5 | runs ending < cap without `done`/answer | 1 run | 234041 (t3) | trace ends, no terminal entry |
| 6 | `cannot open … not on PATH` observations | 5 | 5 (every live calculator run, t1) | 223435 t1 `open Calculator`; recovery `open gnome-calculator` t2 in 5/5 |
| 7 | prose turns (0 ok commands, non-empty) | 4 turns | 4 runs | 234041 t1; 000726 t1 |
| 8 | parse-error commands | 4 | 4 runs | all 4 are prose first lines (`unknown command 'the'`/`'i'`) |
| 9 | blind first turn (live, no image in first request) | 7 of 8 live runs | 222317, 222721, 223048, 223435, 230249, 234041, 000726 | model-io first-image turns: 223435→2, 230249→2, 234041→3, 000726→none, 002316→1 |
| 10 | screen descriptions emitted with zero images received | 2 replies | 234041 t1, 000726 t1 | 234041 t1 invents time/date/weather values |
| 11 | replies mentioning "dock" | 3 replies | 234041 t1, 000726 t1, 002316 t1 | 000726 reply == 002316 reply (byte-identical) |
| 12 | `done` terminations (runtime-unverified) | 4 runs | 191552, 221847, 223435, 230249 | 223435/230249 final frames show `4` per SETUP_LOG 2026-12-23 frame checks |
| 13 | type-vs-press misuse (strict: keyname typed, or >3-word press arg) | 0 | — | total `type`/`press` commands in corpus: 3 (191552 t2/t3, 234041 t3), all correctly formed |
| 14 | empty replies (whitespace-only) | 0 | — | every reply ≥1 line |
| 15 | clicks outside 0–1000 grid | 0 | — | parser performs no range check (code observation, `commands.py`) |
| 16 | provider errors (`response.error` in requests.jsonl) | 0 of 21 calls | — | recorded responses carry content only |
| 17 | empty model-io dirs (0 requests) | 3 dirs | 232808, 232920, 000656 | no matching trace files |
| 18 | byte-identical consecutive captured frames (live traces) | 0 pairs | — | see pixel-diff table below |
| 19 | live calculator task outcomes | 2 done / 3 budget-exhausted of 5 attempts | done: 223435 (9 turns), 230249 (7 turns) | tasks identical text across the 5 runs |

Verb totals (ok commands, trace corpus): click 33, open 13, done 4, type 2, press 1, say 1.
Era split — identical repeats by settle-fix date (`7a39240`, 2026-12-23 23:02):
pre-fix live runs (222317, 222721, 223048, 223435): 10 identical + 3 near;
post-fix live run (230249): 0 identical + 0 near. Prose handling era split (`ea0a489`, 23:59):
pre-fix prose turns (221847 t1, 234041 t1) produced error observations and continued;
post-fix prose turns (000726, 002316) terminated the run as answer (`stopped="answer"` path).

## Frame observations

Byte-identical consecutive PNGs: 0 pairs in all live traces (full-frame SHA-256).
Changed-pixel fraction between consecutive captured frames (detector above; includes clock/focus
rendering noise — descriptive only):

| run | frames | changed % per consecutive pair (f0002…f0010) |
|---|---|---|
| 20261223T222317 | 10 | 6.84, 5.89, 0.60, 6.09, 5.98, 0.65, 3.06, 3.06, 0.54 |
| 20261223T222721 | 10 | 8.72, 0.74, 0.79, 0.71, 0.82, 0.69, 0.85, 0.83, 0.69 |
| 20261223T223048 | 10 | 8.51, 0.60, 0.60, 0.65, 11.57, 9.81, 9.47, 17.05, 17.96 |
| 20261223T223435 | 8 | 6.11, 0.55, 0.64, 0.72, 3.09, 3.23, 1.78 |
| 20261223T230249 | 6 | 6.12, 0.07, 0.13, 0.13, 0.23 |
| 20261223T234041 | 2 | 76.67 |

Prior recorded pixel-diff (SETUP_LOG 2026-12-23, USABILITY-1): run `20261223T223435` calculator
display region changed after 5 of 6 clicks; turn-6 re-click of "+" left display unchanged
(gnome-calculator collapses `2++`). Prior recorded observation (FIX-SETTLE, SETUP_LOG 2026-12-23):
run `20261223T223435` frame f0008 still showed pre-`=` state after second `=` press.

Observation-format change: run `20261223T222317` click observations are `clicked <x> <y>` with
x,y equal to the grid values; runs from `20261223T222721` onward read
`clicked <px> <py> (grid <x> <y>)` with px,py mapped to the 2560×1600 screen.

## Mock eval rows (scripted provider; plumbing check, from `runs/evalharness-mock-20261224.jsonl`)

| ablation | verb pass | exact pass | mean turns | tasks failing verb-match |
|---|---|---|---|---|
| baseline | 5/6 | 5/6 | 1.7 | shortcut-claim |
| minimal-prompt | 5/6 | 5/6 | 1.7 | shortcut-claim |
| restricted-tools | 4/6 | 4/6 | 1.5 | shortcut-claim, click-target |
| initial-frame | 5/6 | 5/6 | 1.7 | shortcut-claim |

Row-level facts: `n_errors` = 0 in all 24 rows; `image_sent` true only in initial-frame rows
(6/6); restricted-tools click-target row: verbs `['say']`, `stopped="answer"`, turns 1;
shortcut-claim rows: verbs `['done']`, turns 1, `stopped="done"`, verb/exact match false in 4/4.

## Source list

- `apps/freefall/runs/20261223T191552.jsonl` … `20261224T002316.jsonl` (10 files)
- `~/projects/ai-stack/logs/model-io/*/requests.jsonl` (5 files) + `img-*.png` assets
- `apps/freefall/runs/frames/*/f*.png`
- `apps/freefall/runs/evalharness-mock-20261224.jsonl`
- `~/projects/ai-stack/SETUP_LOG.md` entries 2026-12-23T22:37 (USABILITY-1), 2026-12-23T23:09 (FIX-SETTLE)
- `apps/freefall/src/freefall/commands.py` (parser semantics quoted above)
