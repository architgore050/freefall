# IMPROVE-F: harness-side aids for profile F (raw Qwen4-35B-A3B on Basalt)

Date: 2026-12-30. Lane: IMPROVE-F (VM/bench only, no desktop, model unchanged).
F context: best perception in matrix (POPE 94.3 / MMVP 84.0 thinking-on) but
worst clicking (ScreenSpot strict fewshot: off 88.6%, on 73.9%) and worst
cycling (repeat v2 82.3%). All F measurements below: Basalt served via
`config/serve-F.sh` config + `--fit-max-tokens` (repeat driver sends
max_tokens=32768), locked under `logs/.latency-measure.lock` for the lane.

## Verdicts

| Lever | Measured delta | Decision |
|---|---|---|
| 1. Grid overlay, thinking off | 88.6% → 89.2% (+2 items, PE 24→12), paired +22/−20 churn | **Not adopted as off-mode default** (below +3pt bar; net neutral) |
| 1. Grid overlay, thinking on | 73.9% → 88.9% (+46); same-session control 74.8% → +43 net paired (+62/−19) | **Adopted, scoped**: cli default grid-on only for Basalt-F + thinking≠off (explicit `--grid-overlay`/`--no-grid-overlay` override anywhere) |
| 2. Crop-zoom second look (bench experiment only) | subset: recovered 12/27 non-hits, lost 4/65 hits → extrapolated universal net ≈ −5 items, 2× calls | **Rejected** (experiment script only, no product code) |
| 3. Repeat combo on F | screening infra-invalidated (Basalt RAM floor, 26/32 HTTP500); valid n=3/arm slice: tendency unchanged 100%, episodes/turns directionally down | **Inconclusive — no code change** (defaults already set by REPEAT-EXP-2/overfit lanes; rerun when host RAM freer) |
| 4. Basalt effort alias | live probe: `medium` ≡ `high` on Basalt (both wire paths) | **Fixed in provider**: medium→high when model id is Basalt F, so logs never claim medium on Basalt |

## 1. Grid overlay

Implementation (freefall, landed in-tree): `provider.draw_grid_overlay` +
`image_part(grid_step=...)`, `brain.run(grid_step=...)` (system-prompt grid
rules appended only when set; captured frames/fingerprints untouched),
cli `--grid-overlay` threaded through run/voice/evalharness. Default per
`cli._grid_step`: unset → on iff model id matches Basalt F
(`provider._BASALT_F_MODEL_IDS`) and thinking ≠ off; explicit flag wins.
Draw cost (CPU, this host): 23ms @960×540, 84ms @1920×1080, 179ms
@2560×1600 per frame — charged to observe_ms by brain's timed image_part.

Measurement: `evals/improve_f_screenspot.py` replicates the fewshot bench
protocol exactly (temp 0, `GROUNDING_SYSTEM_FEWSHOT`, strict parse;
off = enable_thinking:false + 40 tok; on = template default + 4096 tok),
drawing with the product `draw_grid_overlay(.,100)` and appending the
product `grid_rules(100)`. Results dir `evals/improve-f-results/`.

| cell (306 items, strict) | baseline | grid | Δ |
|---|---|---|---|
| F off fewshot | 88.6% (271, PE 24) | 89.2% (273, PE 12) | +0.7pt |
| F on fewshot (Dec-28 baseline) | 73.9% (226, PE 0) | 88.9% (272, PE 2) | +15.0pt |
| F on fewshot (same-session control, original bench.py, no grid) | 74.8% (229, PE 2) | 88.9% | **+14.1pt** |

Paired vs baselines: off +22 gained / −20 lost (19 of the gains are
PE→hit; PE halved 24→12, but 20 baseline hits flipped to miss/PE — high
churn, net +2); on vs Dec-28 +62/−16, on vs same-session control +62/−19
(net +43). The control matters: Basalt is documented nondeterministic at
temp 0 across runs, and the no-grid control reproduced the Dec-28 baseline
within 3 items (229 vs 226), so the +43 net is not session drift. F-off
churn shows run-to-run/grid-induced flipping is ±20 items even where the
net is ~0 — single-run ±3pt claims on 306 items for F should be read with
that noise floor in mind; +43 net is well beyond it.

Latency (my script timing includes draw): grid-off p50 506ms vs baseline
561ms; grid-on p50 2021ms vs baseline 1748ms (draw + longer outputs on
recovered items; no separate latency claim beyond this).

## 2. Crop-zoom second look (rejected)

Experiment only (`improve_f_screenspot.py --mode crop`): from stored
F-off-fewshot first predictions, crop ±150 grid units around the point
(strict point, else lenient-rescued), re-ask thinking-off on the crop
(crop-local coordinates), map back. Subset: all 27 usable non-hits
(35 non-hits − 8 with no point at all) + 65 seeded hit controls = 92 calls.

Result: recovered 12/27 non-hits (8 PE-rescued, 4 misses); lost 4/65 hit
controls (3 crop-prompt parse errors, 1 miss). Universal application
extrapolates to +12 gained − ~17 lost (6.2% × 271) ≈ **net −5 items**
plus doubled calls — the flattering subset net (+8) is a sampling
artefact (hits undersampled 65/271). No confidence signal exists to
select when to trust the crop, so no product code was added. Revisit
only with a selective-confidence mechanism and a fresh measurement.

## 3. Effort routing + repeat combo on F

Thinking routing (no change, documented): cli/brain default thinking=off,
which is the right F clicking default (88.6% off vs 73.9% on plain; with
grid on, on-mode reaches 88.9% — §1's scoped adoption covers that cell).

Repeat-combo timing question answered from artifacts: the recorded F
repeat batch (`results-f/20261228T133656`, v2 82.3%) ran with
`cycle_memory=false, settle_until_stable_s=null, numbers_first_prompt=false`
in its results header — vm_driver passes arm flags explicitly to
`brain.run`, bypassing cli defaults (the combo flip c968e8b landed
2026-12-28 02:40, the F batch ran 13:36 the same day, but the driver
never sees cli defaults; brain.run's own defaults are also all-off).
So the 82.3% does **not** include the combo. Current cli defaults at
measurement time (post overfit-audit 3aacd8a): cycle-memory ON,
settle-until-stable 8/1.6/4.5/0.9 ON, numbers-first OFF (opt-in),
thinking OFF.

Screening run (this lane): cases C02/C05 (F1) + C27/C29 (F5), n=4/arm,
interleaved baseline vs current-defaults combo (thinking off both arms,
combo = cycle-memory + settle-until-stable, numbers-first off) in one VM
boot via `vm_driver_f.py`. Recorded F baseline on these cases (n=2,
combo-off era): valid 7/7 cycling (v2 100%, ep2/tr 2.00), strict 0/7,
median turns 3 (no_progress deaths at turn 3 dominate).

Outcome: **infra-invalidated, not a screening result.** 26/32 trials died
at turn 0 with Basalt HTTP 500 `RAM critical (976 MiB free < 1024 MiB hard
floor)` — the 4G VM guest plus concurrent host load (a robo-arm lane's
orchestrator grew to ~3GB RSS mid-batch) pushed MemFree under Basalt's
hard floor; the Dec-28 F batch ran at ~2.8GiB available and passed.
Errors were symmetric across arms (13/16 each; C29 lost entirely), so no
arm bias, but only trial-1 of C02/C05/C27 survived per arm (valid n=3/arm):
baseline v2 3/3 (ep2/tr 4.33, median 30 turns, strict 0/3) vs combo v2 3/3
(ep2/tr 2.00, median 8 turns, strict 1/3). Direction matches the
REPEAT-EXP-2 combo signature (episodes/turns down, binary tendency
unchanged) but n=3/arm is anecdote-grade. Batch:
`evals/repeat-bench/results-f/20261230T124859/` (status complete as a
driver run; analysis here supersedes its raw aggregate).

Verdict for lever 3: the recorded 82.3% excludes the combo (proven
above), and this lane did not obtain a valid F screening of it. No
default change is made from this lane — cycle-memory/settle defaults
already belong to the REPEAT-EXP-2 flip and overfit-audit kept them.
To close the question: rerun this exact command when MemFree with the
guest up stays >1GiB (check Basalt log for RAM-critical lines; the
driver's 6GiB MemAvailable gate does not cover Basalt's MemFree floor).

## 4. Basalt effort alias (fixed)

Live probe on Basalt F (this lane): `reasoning_effort=medium` via
`chat_template_kwargs` and top-level both behave identically to `high`
(same answer, 18 reasoning tokens on the probe prompt) — the Basalt
Qwen4 dialect maps medium→high server-side
(`engines/src/basalt/serve/models/qwen4.py:209`, supported efforts
[xhigh, high, low, none]). Before this lane the harness sent `medium`
verbatim for F and logs would have claimed an effort never served.
Fix: `provider._thinking_kwargs(mode, model)` rewrites medium→high iff
the model id matches Basalt F (`_BASALT_F_MODEL_IDS`); llama.cpp ids
keep medium. Unit-tested (`tests/test_improve_f.py`).

## Tests, artifacts, GPU

- `tests/test_improve_f.py` (grid draw/integration, brain validation +
  prompt opt-in, cli default resolution, alias) — green.
- Full suite: 273 passed, 0 failed (2026-12-30, lane end; earlier
  same-day failures in test_evalharness were the concurrent
  overfit-audit lane's mid-flight numbers-first default flip, resolved
  by that lane before lane end).
- ScreenSpot raws: `evals/improve-f-results/{F-grid-off-fewshot,
  F-grid-on-fewshot,F-crop2nd-off}-items.jsonl` + summaries;
  control `control-on/quality-F-on-fewshot-control-*`.
  Experiment script: `evals/improve_f_screenspot.py`.
- Repeat screening batch: `evals/repeat-bench/results-f/20261230T124859/`
  (infra-invalidated, §3); model-io `logs/model-io/20261230T124859-repeatvm/`.
- GPU: Basalt under latency lock for the lane (lock free on arrival,
  taken with flock holder, released after restore). A restored via
  `engines/scripts/serve-llamacpp.sh` CTX=57344, SPEC=draft-mtp,
  `--spec-draft-n-max 8 --cache-ram 2048`; first launch aborted racing
  Basalt's VRAM drain (same failure shape as repeat-f-results), second
  launch clean: `/health` ok, `/v1/models` = A GGUF n_ctx=57344,
  chat completion verified. A left running on :8080.
- Note on commits: the grid/alias implementation itself landed in-tree
  during this lane via the concurrent overfit-audit lane's commit
  3aacd8a (which swept all uncommitted freefall files); this lane's own
  commits add the cli scoped-default adoption, its tests, and this doc.
