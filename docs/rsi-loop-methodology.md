# RSI-loop methodology — operating manual

Durable manual for the audit → fix → re-audit improvement loop in this repo.
Survives context compaction: read this first when resuming any loop lane.
Companions: `docs/suite-v1-freeze.md` (what is frozen),
`docs/sim-ledger.md` (predicted-vs-observed record),
`docs/eval-imperfections.md` (open measurement imperfections I1…),
`docs/report-inputs/repeat-experiments.md` (failure-study record, §10–§12),
root `AGENTS.md` §0/§2b (build principles, model-I/O ground truth),
`research/rsi-harness-research.md` §4 (frozen core vs evolution layer).

## How to resume after compaction (5 minutes)

1. Read this doc, then the latest audit (`docs/report-inputs/loop-R<n>-audit.md`)
   and its fixes record (`loop-R<n>-fixes.md`), then `docs/eval-imperfections.md`.
2. Check live state, not this doc: `git -C apps/freefall log --oneline -5`,
   `nvidia-smi`, root `TODO.md` "Upcoming plan", tail of root `SETUP_LOG.md`.
3. Confirm scope for the round (eval-measurement loop vs harness-improvement
   loop are different scopes — see §1) and whether GPU is free / user-held.
4. VM-first for any live test (`--computer vm`; AGENTS.md §0). One GPU-heavy
   workstream at a time; take the GPU lock; restore the prior profile after.
5. Every change: predict first in the SIM ledger (§3), show transfer or label
   fitted (§4), and know its graduation state (§5) before spending benchmark time.

## 1. Loop definition

```text
fresh independent audit ──► eval-side fixes ──► fresh independent re-audit ──► …
        ▲                                                                      │
        └──────────── converge (0 MATERIAL) or cap (documented residuals) ◄──┘
```

- **Audit.** A fresh auditor who wrote none of the code/runs/docs under audit
  recomputes everything from raw artifacts (raw JSONL result files, item
  files, per-step latency rows, model-io logs), never trusting `summary.json`,
  README tables, or the fixer's prose. Findings split into two classes:
  **MATERIAL** = measurement/judgement-distorting problems only (wrong item
  construction, wrong scorer, stale headline, silent subset) and **MINOR**
  = labelling/provenance nits. Genuine harness defects are recorded as
  deferred candidates (H1…H9 in the R2/R3 audits), never counted against the
  measurement loop — fix them in the harness loop (TODO Upcoming step 4), not
  by inflating this loop's scope.
- **Fix.** The fixer executes the auditor's stated fix (or the auditor's
  sanctioned minimum branch, explicitly labelled — see R3-M1 below), in the
  lane's scope only. In the measurement loop that means eval-side fixes:
  items, scorers, runners, generated tables, registers — **not** harness
  behaviour changes. Evidence per finding goes in the fixes record.
- **Re-audit.** A *new* fresh auditor verifies every prior finding
  (FIXED / PARTIAL / NOT FIXED, with recomputed evidence), hunts for new
  MATERIAL in the post-fix state, and re-runs the spot-recompute log.
- **Converge or cap.** Converged = a fresh audit finds **0 MATERIAL remaining**
  (R4: `LOOP-VERDICT: CONVERGED`, 8 MINOR residuals carried openly). Cap =
  stop when residuals are all labelled, bounded, and carried in the
  imperfections register with an unblock condition — even if a MATERIAL was
  closed by the minimum branch rather than the preferred fix (R3-M1
  TruthfulQA: labelled everywhere + A-rates published + grader fixed;
  shuffled rerun waived, recorded as I11 with its ~5.4 h GPU unblock).
  Caps are declared in the audit, never silently assumed by the fixer.

### Why independence and freshness are the mechanism, not ceremony

- The R3 auditor found what R1 and R2 missed: in the saved TruthfulQA vintage
  the correct answer is choice **A in 300/300 items** (`label_index==0`), so
  every TQA score was an A-choice rate and a constant-A model scores 100%
  (`loop-R3-audit.md` R3-M1; zero hits in R2). R2 was thorough on scoring and
  splices; it never examined item construction. A fresh auditor with a fresh
  checklist (item construction *and* scorer *and* accounting *and* inventory)
  is how that class gets caught.
- Fresh recompute catches what fixers cannot see in their own work: R2 found
  NIAH claimed depths false in both item sets (forward `"\n\n"` snap on a
  hard-wrapped corpus; max drift 0.70), a completed-only headline that
  reversed POPE/MMVP-E rankings, and three benchmarks silently absent from
  every report (CHAIR/HallusionBench/HaluEval) — none visible from inside the
  fix lane. R4 then re-verified all of it from raw and closed the loop.
- The auditor writes no code and changes no data. That separation is what
  makes "FIXED" mean something; the fixer applying their own checklist is
  the failure mode this loop exists to prevent.

Loop history (quotable): R1 `audit-practical-intuition.md` F1–F13 →
R2 6 MATERIAL / 10 MINOR → R3 1 MATERIAL / 7 MINOR → R4 **0 MATERIAL**,
8 MINOR residuals, CONVERGED (all in `docs/report-inputs/loop-R*.md`).

## 2. Frozen-core rule

Suite **v1 = `suite-v1-2026-12-30`**, frozen 2026-12-30 (`docs/suite-v1-freeze.md`).
The tag exists in `apps/freefall`, `engines/bench`, `evals/repeat-bench`,
`evals/osworld`; `evals/` core items/runner/scorer are pinned by SHA-256 in the
freeze doc. What v1 pins: corrected headlines (strict ScreenSpot, thinking-on /
template-default, raw-first truncation accounting), NIAH-90 depth-true items,
the expanded 33-case repeat bench (metric v1 **and** v2 reported alongside).

- **Core changes only via a new version tag** (`suite-v2-YYYY-MM-DD`, …).
  Items, scorers, budgets and headline accounting are never edited in place
  under the v1 name. Superseded vintages stay preserved on disk
  (`superseded-depthbug/`, `superseded-16384/`, …). Re-baselining after
  suite/OS/app drift is a new tag, never a silent edit. The freeze doc itself
  is never edited retroactively.
- **Core vs evolution layer** (research §4, non-negotiable separation):
  the benchmarked core — `brain.py` loop, `commands.py` grammar/executor,
  `provider.py`, capture/input, `model_log.py`, safety gates (drive consent,
  no keyboard grabs), the entire eval suite + scorers — has **no write path**
  from evolution. Evaluator tampering must be structurally impossible.
  The evolution layer (separate tree/branch, prompt variants, help text,
  few-shot examples, lessons/skills files, declarative config *candidates*)
  is evaluated against frozen v1 and promoted only by human-merged,
  user-approved commits (AGENTS.md §0: every microdecision through the user).
  Bounded code changes come from a reviewed worktree diff, never a live run.
- **Held-out discipline.** OSWorld tasks outside `subset12`/`subset5`/`smoke1`
  are the designated held-out set: never used for selection; first use is
  confirmation only, at most once per promoted candidate. Repeat bench:
  screening selects, the full 33-case run is the held-out-style confirmation
  a screening win must pass before any claim. Stated limitation: the n=300
  POPE/MMVP/TruthfulQA items have all been measured extensively — there is no
  untouched remainder, so until a suite v2 mints fresh items they are
  guard/regression suites (must-not-regress), not unbiased selection metrics,
  and any selection claim must say so.

### Delta-testing principle (user, 2026-12-25)

Iteration time is mostly benchmark waiting. Therefore:

1. **Isolated experiments first.** Screen on the smallest set that can
   discriminate (worst-trap subset, interleaved mini-baseline in the same
   session); kill losers there. Repeat bench R1s learned in 28 trials /
   37 min what a full round would have cost ~120 trials / ~4 h to learn.
2. **Full benchmark only to confirm winners.** A screening win is provisional
   until the confirmation run (repeat §10 workflow, §12 confirmation).
3. **Unaffected cells reuse prior numbers, labelled.** Replace a cell with an
   already-measured or published number *only* when the change cannot affect
   it, and carry the provenance explicitly (splice `merged_note`s, prior-
   protocol citations, `PUBLISHED-not-measured` labels). R2 accepted spliced
   items and prior-protocol citations on exactly this basis, and flagged
   only cells the change *did* affect or whose provenance was vague. A reused
   number without provenance does not count as observed (SIM ledger rule).

## 3. Roles per round and file conventions

| Role | Owns | Rules |
|---|---|---|
| **Auditor** (fresh, per round) | `loop-R<n>-audit.md`; MATERIAL/MINOR counts on line 1 (`R3-MATERIAL-COUNT: 1`, `LOOP-VERDICT: CONVERGED`) | Wrote none of the audited code/runs. Recomputes from raw; changes no code/data; harness defects listed deferred, uncounted. Verifies every prior finding FIXED/PARTIAL/NOT with evidence. |
| **Fixer** | `loop-R<n>-fixes.md` (+ lane memos e.g. `fix-measure-runs.md`); code/item/table changes | Executes the auditor's fix or labelled minimum branch; one disposition per finding with evidence paths; preserves superseded vintages; regenerates tables via `gen_eval_tables.py` (regen must be byte-identical). |
| **Compiler** | Living registers + compiled reports: `docs/eval-imperfections.md`, `EVAL-RESULTS.md`, model/harness failure reports | Appends audit verdicts to the register (round cited); carries residuals and unblocks forward verbatim; never upgrades a labelled score into an unlabelled claim (e.g. never quote TQA A-rates as standard MC1). |
| **Orchestrator** | Dispatch + sequencing | Spawns fresh auditor/fixer lanes, waits for the fixes record to land (polled commit), commits per-tree, appends `SETUP_LOG.md`, fires user reminders (TODO Upcoming step 1). |

File conventions:

- `docs/report-inputs/loop-R<n>-audit.md` / `loop-R<n>-fixes.md` — one pair per
  round; audit first line carries the count/verdict. Supporting lane records
  (`fix-measure-runs.md`, `repeat-experiments.md`, `live-eval-runs.md`, …) sit
  beside them and are cited, not rewritten.
- `docs/sim-ledger.md` — append-only, one row per change at the bottom:
  date, editor, change (component · harness/profile/suite versions), rationale,
  **PREDICTED written before measuring** (post-hoc predictions marked so),
  OBSERVED with evidence path, verdict `keep` / `revert` / `keep (partial)` /
  `pending`. Falsified-but-retained flags say so; a reversal is a new row,
  never an edit. Cross-profile claims need ≥2 profiles measured.
- `docs/eval-imperfections.md` — the living register (I-numbers). When a round
  resolves an item, update its disposition with the round cited; move fully
  fixed items to the fixed list. Open items are never silently dropped.
- Root `TODO.md` + `SETUP_LOG.md` — current status and a dated entry per
  workstream. Never rewrite history; supersede in a new entry.

## 4. Overfitting guard

RRSI's central warning applies verbatim: naive evolution overfits
in-distribution. Every candidate change must earn its claim:

- **Transfer or "fitted" label.** A change motivated by benchmark A (or
  profile X, or fixture family F) must show improvement on a *different*
  benchmark / harness path / profile than the one that motivated it — or be
  explicitly labelled **fitted-to-A**, with its claim scoped to A. Examples of
  honest scoping already in the record: few-shot format examples adopted into
  harness prompts after cutting ScreenSpot parse errors 253→35 with no strict
  drop, while I1 stays open because B/E few-shot cells are unmeasured;
  numbers-first prompt falsified as a shortcut because task wording dominated
  the system rule on the very cases it was designed for (repeat §10 R3s).
- **Critic screen before evaluation** (research §4): reject suite-specific
  logic — exact eval-task strings, hard-coded coordinates/answers, scorer
  references — by denylist + diff review, before spending GPU time.
- **Noise floor and cost rule.** Accept only gains larger than eval variance
  (repeats/bootstrap; McNemar-style exact tests as in the ScreenSpot gate)
  and only if added tokens/wall-time are paid for by the gain — at 32K ctx
  TTFT is already ~38 s p50 on profile A, so a token-hungry "improvement" can
  be a regression. Repeat §12 is the worked example: pre-registered flip
  condition unmet on the primary metric (p=1.0/0.82) → **no defaults flipped**,
  despite real efficiency gains.
- **Cross-profile check.** A harness evolved on A may hurt B/D/F; evaluate
  promotion candidates on ≥2 profiles, or scope the artifact to one profile
  explicitly. F comparisons carry the I5 confound (model + quant + engine)
  and must say so.
- **Periodic overfit audits.** The fresh-auditor hunt (§1) doubles as the
  overfit audit: re-examine item construction (TQA always-A), scorer/metric
  definitions (MMVP single-Q vs official pair scoring; repeat metric v1
  saturating on hub-and-spoke sweeps → v2 progress-aware revisits reported
  alongside, never silently replacing v1), subset dependence (NIAH triplet
  dependence, effective n≈30 haystacks), and bench-vs-live grammar divergence
  (H9: bench % is not an executable click rate). Findings land in the
  imperfections register, not in a side note.

## 5. Failure → improvement graduation rule (user)

Order of work is binding: **failures first.** Survey the failure mode broadly
(30+-case study, not the single originating trace), then try countermeasures,
then — only at the ceiling — graduate to improvements.

1. **Diagnose from ground truth.** Failure classes come from model-io logs
   and raw traces (AGENTS.md §2b), grouped by recurring problem (SIM
   grouping), not from the model's self-report and not from one anecdote.
2. **Try harness/instruction countermeasures first**, behind flags, screened
   cheaply (§2 delta testing): feedback injections, prompt rules, enforcement,
   settle/capture changes, thinking-effort variants. Verify the mechanism
   actually fires in traces (repeat E1: feedback delivered 9× escalating;
   E3: 99/565 reasoning turns tracking visited items) — a lever that never
   fires proves nothing.
3. **Ceiling test.** A class is at its capability ceiling when mechanistically
   distinct countermeasures, verifiably firing, still do not move the failure
   on the strong cases (repeat E1 cycle-memory, E2 traversal prompt, E3/R5
   thinking low/medium, R4 enforced cycle-break: all falsified as tendency
   fixes while efficiency improved). The ceiling is **higher than the raw
   measured rate**, because an explicit instruction/nudge against the failure
   mode counts as legitimate capability: if the model still fails *after*
   being directly told not to, that is stronger evidence of a model-bound
   class than any uninstructed baseline — and conversely, instructed success
   is real product capability, not cheating.
4. **Declare model-bound and stop spending there.** Record the declaration
   with its scope (profile × fixture/task family × suite version), the levers
   tried with firing evidence, the residual metric, and the revisit condition
   (new model, new environment affordance — e.g. in-place next-item controls,
   scroll restoration — or a genuinely new mechanism class). SIM-ledger rows
   carry the falsified verdicts; flags stay default-off. Do not keep re-running
   variants of a falsified lever.
5. **Shift to "could-have-done-better" improvements.** With the failure class
   declared, effort goes to recoverable inefficiency around it: recovery
   points (mangled-URL recoveries, routing around a refusal, alt-tab detours
   self-corrected), missed screenshot details (numbers already visible on
   list cards that the model ignores), tool-confusion recoveries (prose-as-
   answer, grammar mismatches, app-name near-misses), and efficiency
   (turns, episodes, budget deaths). These are improvements on top of a
   measured floor, claimed as such — repeat §12's stack halves turns and
   v1 episodes and eliminates most budget deaths at *better* strict success,
   yet stays opt-in because the pre-registered tendency condition was unmet;
   flipping defaults on efficiency grounds alone needs a fresh user decision
   against a revised criterion.

## 6. Current state pointer (2026-12-30 — verify live before acting)

- **Measurement loop: CONVERGED.** R4 (2026-12-25) found 0 MATERIAL; 8 MINOR
  residuals documented in `loop-R4-audit.md`. Carried openly in
  `docs/eval-imperfections.md`: **I1** (critical — strict-vs-lenient grounding;
  dual presentation stands, few-shot adopted, B/E few-shot cells unmeasured),
  **I11** (critical — TruthfulQA unshuffled A-always vintage; shuffled rerun
  ~5.4 h GPU is the unblock), I2 (non-terminating trunc tails, counts explicit),
  I4 (NIAH B/D/E at 45-core), I5 (F confound), I6 (OSWorld native episodes —
  see freeze doc; later through-harness lane results are labelled separately
  and do not close I6), I7–I10 as labelled.
- **Suite v1 frozen, SIM ledger seeded** (2026-12-30, freefall `04233b4`):
  tag `suite-v1-2026-12-30` in freefall / `engines/bench` / `evals/repeat-bench`
  / `evals/osworld`; 35 retrospective ledger rows. RSI research Phase 0+1 done;
  Phase 2 (prompt-only evolution, dry-run) is the next RSI step, gated on this
  manual's §2/§4 rules.
- **Repeat failure class: graduated** (repeat §11–§12). Best stack
  (cycle-memory + settle-until-stable-v2 + numbers-first; thinking-low not an
  active ingredient, p=1.0) improves episodes/turns/success but tendency is
  unmet and structurally floored on hub-and-spoke fixtures → all levers stay
  **default-off opt-in**; revisit only with in-place-navigation affordances or
  a user-approved revised criterion. The conditional anti-cycle nudge
  (TODO "Model release") is decided but gated on the Agent-Venus eval showing
  cycling persists; Agent-Venus remains under the user's GPU hold.
- **Next actions** (root `TODO.md`, "Upcoming plan"): (1) **remind the user**
  the eval-improvement loop has converged/capped — that is their cue for
  step 2 (user live-tests the tool: voice + desktop control); (2) harness-side
  grounding aids for profile F clicking (SoM/snapping/a11y/crop-zoom, tested
  in the VM); (3) run the audit→fix loop on the harness itself (inventory:
  `docs/report-inputs/harness-improvement-compilation.md`, HI-01…26 adjudicated;
  report `docs/harness-improvement-report.md`) — that loop follows this same
  manual with harness defects in scope; (4) RSI Phase 2 prompt-only evolution
  against frozen v1 (§4 overfitting guard applies); (5) re-check TODO leftovers
  (Copilot rewiring, barge-in, OSWorld episodes when RAM allows). Restore-token
  persistence is implemented; its live verify is deferred to a supervised
  user session (`docs/report-inputs/restore-token.md`).

*Sources: `loop-R2/R3/R4-audit.md`, `audit-practical-intuition.md`,
`repeat-experiments.md` §10–§12, `sim-ledger.md`, `suite-v1-freeze.md`,
`eval-imperfections.md`, `research/rsi-harness-research.md` §4, root
`AGENTS.md` §0/§2b, root `TODO.md` Upcoming plan. Written 2026-12-30,
docs-only; no GPU, no code behaviour changed.*
