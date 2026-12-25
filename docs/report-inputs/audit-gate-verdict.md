VERDICT: SATISFIED

# AUDIT-GATE verdict — re-audit of model evals + fix-lane (F1–F10)

Date: 2026-12-25 (~06:20–06:35 IST, after both signals landed).
Signals waited for: `fix-lane-done.md` (03:26) and HALLU-3 final
`evals/results/summary.json` regenerated 06:17:09 after `ALL_DONE_E16`
(SETUP_LOG 2026-12-25T06:18). Read-only re-audit; no code changed, no GPU
inference by me (one `GET /v1/models` liveness read). Tests re-run
independently on CPU: **92 passed** (`umask 022`,
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q`).
Standard applied: trustworthy, not perfect.

## 1. Are the MODEL EVALS now trustworthy? — yes, with the stated caveats

- **Budget caveat + standard-budget analysis: present** (README:164, the
  regenerated hallucination caveat): 3627 rerun items; max completion 16384
  (15749 among finished items, `mmvp-D-on mmvp-41`); recommended standard
  thinking budget 16384 (next multiple of 2048 above 15749); items that would
  truncate at 1024/4096/8192/16384 = 256/77/53/45. This is exactly the analysis
  AUDIT-1 F1 asked for, derived from the rerun data rather than asserted.
- **Truncation handling: honest and quantified.** The 15 formerly-truncated rows
  were rerun at 8192/16384; 45 items across 5 rows still hit the 16384 cap and
  are named with counts in the README caveat (pope-E-on 13, mmvp-E-on 20,
  truthfulqa-D-on 9, truthfulqa-E-on 2, truthfulqa-B-on 1). I re-counted from
  the JSONLs/summary: 52 rows, 0 errors; those five rows are the only ones with
  `trunc>0` in the new summary, counts match. Spot-checked fix-lane claims
  exactly: mmvp-D-on@16384 trunc 0 correct 249/300; truthfulqa-A-low@16384
  trunc 0 correct 228; truthfulqa-D-on@16384 trunc 9 correct 223;
  niah-B-on and niah-E-on now 9/9 trunc 0 (were 0% at the 256 cap).
  Residual censoring on E-on rows is real but disclosed where the scores print,
  and `acc_excl_trunc` is in `summary.json` for every row.
- **Thinking-mode comparability: stated.** README:107 defines off/low/medium/
  xhigh/on wire formats per request and names the confounds (trying not to rely
  on served template defaults; A IQ3_S vs B/D/E IQ3_XXS vs F-on-Basalt). Modes
  actually run per profile are enumerated, including D's partial low/medium coverage.
- **Tiny-n labelled:** NIAH n=9 is called "a smoke check, not a ranking" in the
  table caveat, with the superseded-0% explanation. (Harness/speech rows are not
  part of the model matrix; see F9 below.)
- **Superseded runs preserved:** `evals/results/superseded-trunc256/` holds the
  15 moved files + metas (30 files, verified present, nothing deleted);
  interim 8192 versions backed up under `/tmp/opencode/hallu3-backup/`.
- **One stale doc (must fix before citing, not a gate blocker):**
  `docs/EVAL-RESULTS.md` still carries the 01:09 generated matrix (e.g.
  niah-B-on 0.0% trunc 9; mmvp-D-on 76.3% trunc 29) and its own "provisional
  until HALLU-3 regenerates" status note, i.e. it now contradicts the final
  `summary.json` (06:17) and the regenerated README (committed by HALLU-3,
  SETUP_LOG 06:18). The one-command regen exists (`docs/gen_eval_tables.py`,
  documented at EVAL-RESULTS.md:7-12). Live harness evals do not depend on it;
  final-report numbers must not be cited from EVAL-RESULTS until regen runs.

## 2. Fix-lane vs AUDIT-1 F1–F10 — resolved or honestly deferred (spot-checked)

| Finding | Judgement | Evidence |
|---|---|---|
| F1 eval budgets | **Resolved (via HALLU-3 reruns)** | §1 above; fix-lane correctly marked verified-only (evals/ outside its tree, GPU-gated). |
| F2 thinking comparability | **Resolved** | Commit `888dde3` verified: `provider.THINKING_MODES` (`provider.py:70`), `--thinking` on run/voice/evalharness, per-row recording; harness-eval.md documents remaining bench-vs-harness differences (max_tokens, temperature 0.2 vs greedy). |
| F3 timeout coherence | **Resolved (scaled-down form, acceptable)** | Commit `026f053`: `DEFAULT_TIMEOUT_S=600` (`cli.py:30`) with in-code derivation (TTFT p95 42.9 s + 32768 tok @117 tok/s ≈323 s); one retry on timeout/connection only (`provider.py:28-61,104`). Audit asked streaming + 3 retries; 600 s + 1 logged retry removes the impossible-pair failure mode. Not perfect, trustworthy. |
| F4 turn budget | **Resolved** | Commit `563b25f`: default 100 turns **or** 600 s wall-clock (`cli.py:251-252`; evalharness 5/task now labelled eval protocol `cli.py:278`); no-progress breaker in `brain.run` (`brain.py:60-78`, `stopped="wall_time"\|"no_progress"`, 3 identical-command turns / 3 unchanged frames). |
| F5 context defaults | **Deferred — honest, non-blocking here** | Untouched: fix-lane scope excluded it (profiles.yaml is another tree). Live evalharness runs are 5 turns/task at 32K (~2.4K tok/frame) — compaction regime not reached. Stands as a product follow-up, not a gate item. |
| F6 settle sleeps | **Deferred — honest, non-blocking here** | Untouched per scope. Fixed 0.5 s settle remains (now visible in logs); live evals are DryRun-executor with at most initial-frame capture, so it cannot invalidate scores. Product follow-up. |
| F7 consent friction | **Partly fixed; remainder honestly deferred** | Commit `5ffbfb4`: screenshot portal timeout 300 s→15 s (`observe.py:27,38`, verified). Restore-token persistence deferred with in-code blocker note (`desktop.py:231-236`, verified): needs a supervised live dialog cycle with the user present — a legitimate reason, not an excuse invented after the fact. Does not block model-through-harness live evals (DryRun executor, no RemoteDesktop input). |
| F8 TTS fallback | **Resolved** | Commit `1db859a`: lazy `PiperFallback` (`voice.py:147`, constructed only on Edge failure at `:224`); Edge remains sole primary. Tests re-run green. |
| F9 tiny-n reporting | **Resolved (outputs/docs it touched)** | Commit `552a4dd`: `evalharness.py:475` prints `(n=<group>)` beside every pass count; mock labelled plumbing check in harness-eval.md/README. Model-matrix n labelling is §1. |
| F10 truncation headline | **Resolved as far as its lane owns** | `evals/score.py` already emitted `acc_excl_trunc` + trunc counts (verified); HALLU-3 reruns cut truncation to 45 items/5 rows, all disclosed in the README caveat next to the scores. Headline still counts truncated as wrong (README:107 states so) — disclosed policy, no longer the manufactured-ranking problem of AUDIT-1. |

F11–F13 were outside the fix-lane expected-items list and remain open product
follow-ups (placeholder provenance, frames retention, git granularity); none
affects the trustworthiness of the eval numbers or the validity of a live
harness run. Commits `888dde3`/`026f053`/`563b25f`/`552a4dd`/`1db859a`/`5ffbfb4`
all verified present with the claimed diffs; fix-lane test claim (85 at its last
commit, 92 at HEAD incl. concurrent OSWorld-session tests) independently
reproduced at HEAD `6d6e904`: **92 passed**.

## 3. Remaining blockers for starting live harness evals

**No hard blockers.** Conditions to honour at start (operational, not validity):

1. Profile A is currently served on :8080 (verified: `/v1/models` names the
   A GGUF path; HALLU-3 restore note, SETUP_LOG 06:18) — matches the
   `harness-eval.md` live command's expectation. Use the served model id
   actually returned (full GGUF path, as in the fix-lane smoke `6d6e904`
   era) rather than assuming the `holo4-27b` alias resolves.
2. Record code HEAD (+ dirty docs state) in the live-run record; the working
   tree has uncommitted compiler-lane docs, which do not affect runs but must
   not be silently attributed.
3. Keep live evals on the DryRun executor as designed (no desktop input);
   F7's deferred restore token means unattended real-`--live` drive runs
   still need the user present for consent — out of scope for this gate.
4. Before citing EVAL-RESULTS.md numbers in any final report, rerun
   `python3 docs/gen_eval_tables.py` — its generated matrix is stale (§1).

With those honoured, live harness evals may start: the model numbers they will
be compared against are reproducible from `summary.json` + metas, the budget
caveats travel with the scores, and the harness-side breakers/timeouts that
AUDIT-1 flagged (F3/F4/F9) are fixed and test-verified.
