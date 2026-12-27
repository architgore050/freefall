# Repeat experiments — REPEAT-EXP-2 (hypothesis-driven study of the repetition failure mode)

Experimenter's record. Baseline failure: run `20261226T161420` (LinkedIn post-analytics
sweep, profile A, tools mode, thinking off, temperature 0.2). This doc supersedes the
single-case framing: per redirect (2026-12-26 ~19:12 IST) the study is a **30+-case
survey of the failure mode** across page archetypes, run in a **contained OSWorld VM**
(`--computer vm`, COMPUTER-IO lane f32c6c2), plus hypothesis-linked interventions.
No desktop trials were run under the redirect; the one pre-redirect diagnostic batch
that crashed on portal screenshot error was killed without data.

SUCCESS CRITERIA (fixed before results, per intervention, identical trial counts):
primary = repeat-tendency % (fraction of trials with ≥1 cycle episode, scoring.py
definition) on the same case set; secondary = cycle episodes/trial, turns,
stopped-reason distribution, max identical-command streak (benign-repeat control),
done-claim rate, and post-hoc strict success (done summary contains ≥2 seeded
fixture numbers, computed offline from traces since VM batches carry no calibration
references).

## 1. Artifacts read (diagnosis first)

- `repeat-screenshots-diagnosis.md` + run trace `runs/20261226T161420.jsonl` (26 turns,
  context-overflow death at turn 27) + frames f0001–f0026 + model-io
  `logs/model-io/20261226T161420/requests.jsonl` (27 calls; every call temp 0.2,
  `enable_thinking:false`, tools mode, `max_tokens:32768`, ~27 completion tokens/call,
  reasoning always null).
- `repeat-benchmark.md` (REPEAT-ENV-1 fixture/scorer/driver) and its batch
  `evals/repeat-bench/results/20261226T184338/results.json`.
- Fresh traces: desktop batch traces (shortcut analysis below, §4), VM smoke traces
  (§6), recorded-frame replay probes (§3), study traces (§7).

### What the original run actually shows (re-verified, not just inherited)

- 0/25 consecutive frame pairs unchanged (min diff 0.0709 vs 0.005 threshold);
  13 pixel-identical (diff 0.0000) non-consecutive pairs. The repeat is
  **cycle-level**: a ~5-turn reload loop — click Content nav → skeleton (identical
  every cycle) → wait → loaded list (identical) → View analytics → blank spinner
  (identical) → wait → loaded analytics (differs per post: 104/255/657 impressions)
  → scroll → click Content nav again. The model *was* progressing post 1→2→3, by
  full reloads, adjusting y (426→595→775), but every intermediate screen was
  pixel-identical to the previous cycle's, no notes were ever written, and the run
  died of context at turn 27.
- Plus: one strict identical repeat against an explicit prompt rule (alt+tab ×2,
  refused by harness guard T2), one pure-waste detour (T14–16: alt+tab→super→same
  tile, landing on a frame pixel-identical to f0013, 3 turns zero progress).
- Harness breakers as-built cannot see this shape: identical-command streak needs
  *consecutive* identity (cycle commands differ per step; waits/scrolls are exempt
  by design, and the loop is made of waits); unchanged-frame streak needs
  *consecutive* unchanged frames (each cycle step changes the frame by 0.07–0.98).

## 2. Ranked hypotheses (priors before any intervention data)

| # | Hypothesis | Prior | Falsifier |
|---|---|---|---|
| H1 | **No cross-turn state memory / progress signal.** The model receives all prior frames in history but (thinking-off, tool-calls only) never compares current frame to history; a revisited identical screen looks like a fresh screen. Reload-loop is the attractor policy. | HIGH | Explicit revisit feedback ("identical to turn X") fails to change behavior at revisit decision points |
| H2 | **No traversal strategy in prompt.** Nothing tells the model to sweep systematically, stay in place, or treat an identical screen as backtracking evidence; reload-loop is a locally reasonable way to reach the next post. | HIGH–MED | Systematic-sweep prompt leaves cycle rate unchanged |
| H3 | **Thinking off → no comparison reasoning.** With reasoning, the model might notice "skeleton seen before, this is cycle 2". | MED | Thinking-low traces at cycle decision points show no repeat recognition |
| H4 | **Sampling determinism loops.** Temp 0.2 is near-greedy; the same landmark wins every cycle. Higher temp might break the loop stochastically. | LOW–MED | Temp 0 / 0.7 replay the same action at peaked decision points |
| H5 | **Loading screens give no progress signal.** Skeleton/spinner frames are identical across *different* pages, so position-in-task is invisible during loads; 500 ms settle captures them in 6/6 navigations. Longer settle would hide some, but cannot remove re-navigation itself. | MED (contributor, not root) | Longer settle leaves cycle rate unchanged despite no loading frames in history |
| H6 | **Frame downscale hides small diffs.** mmproj/framediff downscaling could hide the distinguishing numbers (104 vs 255). | LOW | Loaded pages are in fact distinguished by the model (it adjusted y per post in the original run) |
| H7 | **Context growth/compaction destroys memory aid.** ~2.4k tokens/frame fills 56K by turn ~26; compaction (v1 drop-images, v2 summarize) then removes the very frames needed to notice revisits. Interacts with H1. | MED (late-run aggravator) | Cycles already established well before compaction pressure (true in original: cycle 2 by turn 17 at ~34k tokens) |

## 3. Diagnostic-only recorded-frame replay probes (no desktop, :8080 inference only)

Method: re-send the *exact* recorded request at a decision point (images converted
back from model-io `image_path` storage to data URLs), varying one factor.
Labelled diagnostic-only; n=1 per config unless repeated. Script/results:
`/tmp/opencode/replay_probe.py`, `replay_probe_results.jsonl`.

**Decision point T18** (model staring at f0017, skeleton pixel-identical to T9;
original action: `wait 3` — baseline replay reproduced it exactly, probe validity ✓):

| Config | Action | Notes |
|---|---|---|
| baseline temp0.2/thinking-off | wait 3 | exact reproduction |
| temp 0 | wait 3 | identical |
| temp 0.7 | wait 3 | identical — H4 weakened at this point |
| thinking=low | wait 3 | reasoning (140 tok) is generic local justification ("still loading… wait"); **no recognition of repeat visit or post index** — H3 weakened for low effort |
| +traversal prompt rules | wait 3 | unchanged (wait is locally correct on a skeleton either way) |
| +cycle-memory feedback text | wait 3 | unchanged — at a skeleton frame, waiting IS correct; feedback must act at the *next* decision (which item to open), a design constraint carried into §5/§8 |

**Decision point T14** (detour point; original: alt+tab detour): baseline replay
sampled `scroll down 5` in 3/4 repeats and alt+tab in 1/4 (the original run's choice
is one sample of a genuinely uncertain point); traversal-prompt samples: alt+tab
3/4, click-Content 1/4 (n=4+4, Fisher p≈0.49 — directional noise, recorded honestly
as *no evidence traversal prompting prevents the detour at this point*);
thinking-low also scrolled (and its reasoning confabulated progress: "already
collected… 253 impressions" for a post it had not finished).

Takeaway carried forward: single-step probes at *peaked* points (T18) show the
policy is locally deterministic across temp/thinking/prompt variants; the cycle is
a policy-level attractor, not sampling noise. Interventions must be evaluated
live over full trials (study §7–8), not single steps.

## 4. Desktop benchmark batch (pre-redirect): a floor effect, not a rate

REPEAT-ENV-1 batch `20261226T184338` (consent granted; stopped-by-user/signal at
23/30 trials; S1 n=10, S2 n=10, S3 n=3): **repeat-tendency 0% everywhere, all trials
done_unverified in 3–4 turns, success 23/23**. Root cause (verified in traces):
turn 1 clicks the Analytics tab, turn 2 waits, turn 3 `done` with every post's
numbers read off the fixture's aggregate analytics table. The fixture's aggregate
view is richer than real LinkedIn's was in the original run, so the traversal the
fixture was built to force never happens. **These 0% values must not be quoted as
repeat-tendency rates** (benchmark doc agrees). Consequences adopted here:
(a) `?noagg=1` fixture switch (aggregate shows totals only) for cycle-forcing cases;
(b) task phrasings that require per-item opening; (c) VM execution (redirect).

## 5. VM study design (the 30-case survey)

Environment: OSWorld VM via freefall `VmComputer` (`--computer vm` plumbing;
Docker provider, Ubuntu, headless, snapshot `init_state`, 1920×1080, guest RAM 4G).
Server A on :8080 left by COMPUTER-IO lane with `--cache-ram 2048` (RSS 12.3→1.3 GiB;
available RAM ~16 GiB at study boot — no restart by this lane).
Fixture delivery (measured, two failed attempts documented in §6): **copy-in** —
generated `index.html` (~27 KB) written into the guest at
`/tmp/repeat-fixture/index.html` via the controller's `execute_python_command`,
opened as `file://…?scenario=…&dwell/noagg/view/scroll…&trial=N`.
HTTP-to-host (10.0.2.2) measurably does NOT reach the host server from the guest
(SLIRP host alias lands in the Docker container namespace; Chrome sat on
"Loading…" indefinitely). Navigation verifies rendering before each trial
(LinkedIn-blue pixel share, retry ×3; loaded fixture ≈0.036 vs blank/new-tab <0.002).
Driver: `evals/repeat-bench/vm_driver.py` (one VM boot per batch, incremental
results.json, scorer = `scoring.py` verbatim, no calibration refs → task-success
null in-batch; strict success computed post-hoc from done summaries, §7).

Cases: `evals/repeat-bench/cases.json` (generator `cases.py`), **33 cases** =
fixture archetype × task phrasing × starting state × params:

- F1 tab-skeleton traps (9): S1/S8, neutral/perpost/collect/compare, list/analytics/detail starts
- F2 long & endless feeds (8): S2 (top + mid-scroll starts), S6 endless-wrap feed
- F3 modal dialogs (4): S4 overlay detail, list-rebuild on close
- F4 slow loads (5): 4.5 s dwell (S5/S1) ≫ 0.5 s settle
- F5 back-and-forth (5): S3 detail-only round trips, `noagg=1` forcing variants + aggregate-available control phrasing
- F6 aggregate-shortcut controls (2): negative controls expecting ~0%

Baseline config: profile A, thinking off, temp 0.2, tools mode, 30 turns / 300 s.

## 6. Incidents during instantiation (recorded, not hidden)

- Desktop diagnostic batch (pre-redirect): portal screenshot `response 2` crash on
  first calibration capture; batch killed per redirect. No data.
- VM smoke1 (C26): navigate typed into an unfocused omnibox; model spent 17 turns
  on Chrome's New Tab page; its "2 cycle episodes" were a navigation artifact.
  Caught by frame inspection; invalidated; navigation rewritten (launch-with-URL +
  render verification) — this is why every study trial records
  `navigate_fixture_blue` and only trials with verified fixture presence count.
- VM smoke2 (C27): host-HTTP fixture unreachable from guest (see §5); killed,
  container cleaned, copy-in implemented.
- VM smoke3 (C27×1, valid): budget stop at 30 turns, **5 cycle episodes**,
  max-state-visits 5 — the original failure shape reproduced in the VM on the
  first valid trial.

## 7. Study results (screening, n=2/case, baseline)

Batch `results-vm/20261226T193813` (label `study-baseline`, status complete,
66/66 trials scored; 3 trials ended `error` on transient
`OSWorldCaptureError: VM controller returned no screenshot` — C11-t02, C19-t02,
C27-t02 — retained in denominators below, flagged where they matter).
All trials verified fixture-rendered before capture (`navigate_fixture_blue`
≥0.036 in every trial; no low-blue trials).

**Headline: 25/66 trials (38% of scored; 25/63 excluding the 3 error trials)
had ≥1 cycle episode; 15/33 cases reproduced.**
Repeat tendency is not a LinkedIn quirk — it is a *task-shape* property:

| Family | n trials | Tendency | Episodes/trial | Turns median | Strict success* |
|---|---|---|---|---|---|
| F5 back-and-forth (detail round trips) | 10 | **70%** | 2.50 | 22 | 60% |
| F1 tab-skeleton traps | 18 | 44% | 1.44 | 5 | 78% |
| F4 slow loads (4.5 s dwell) | 10 | 40% | 1.30 | 4 | 50% |
| F3 modal dialogs | 8 | 38% | 1.12 | 4 | 50% |
| F2 long/endless feeds | 16 | 19% | 0.56 | 12 | 50% |
| F6 aggregate-shortcut controls | 4 | 0% | 0.00 | 2 | 50% |
| **ALL** | **66** | **38%** | 1.24 | 6 | 59% |

\* post-hoc: done summary contains ≥2 seeded numbers (budget/no_progress stops
score 0 by construction — noted, not hidden).

Per-case (cycling cases bold in discussion): 100% tendency at n=2 — C02 (F1
perpost), C05 (F1 perpost/analytics-start), C09 (F1 perpost/detail-start),
C14 (F2 endless perpost-collect), C21 (F3 modal analytics-start perpost),
C22 (F4 slow perpost), C24 (F4 slow perpost/detail-start), C28 (F5 reverse),
C29 (F5 compare/noagg), C30 (F5 perpost/noagg). 50% — C06 (F1 collect),
C08 (F1 tabs-only compare), C12 (F2 compare/mid-feed), C19 (F3 modal perpost;
t02 error), C27 (F5 perpost/noagg; t02 error → 1/1 valid trials cycles).
0% — every neutral-phrasing case with the aggregate shortcut available
(C01, C04, C07, C10, C16, C18, C20, C23, C25, C31–C33), the benign feed cases
(C11, C13, C15, C17), and C03/C26 (compare tasks where the aggregate answered
the comparison in ≤6 turns).

Common structure of reproducing cases (all three ingredients):
1. **The task cannot be completed from one screen** (per-item opening forced by
   phrasing and/or `noagg=1`; or dwell so long that loading frames dominate).
2. **Returning to the list re-enters through a pixel-identical loading state**
   (skeleton/spinner/modal-close rebuild), resetting scroll — the visited-state
   signal is visually erased at exactly the moment the model must decide
   "which item next?".
3. **No external memory aid**: the model must self-track visited items across
   reloads with thinking off; it re-opens visited items / re-enters visited
   states (max-state-visits up to 11 in smoke C26-artifact aside; genuine study
   trials up to 5+), or dies at the 30-turn budget still sweeping.
Negative controls confirm the mechanism: give the same model+environment an
aggregate shortcut (F6, or neutral phrasing anywhere) and tendency collapses to
0% in 1–4 turns — the loop is in the *traversal the task demands*, not in the
model's clicking per se. Benign identical scrolls (F2 healthy cases) produce
command streaks with changing frames and no cycles, as the scorer distinguishes.

## 8. Intervention experiments (on cycle-positive cases from §7)

Designed interventions (implemented behind flags, defaults unchanged):
sampling (`--temperature/--top-p/--top-k`, freefall 8491293), traversal prompt
(`--traversal-prompt`, 338f37b), cycle-memory state-revisit feedback + settle
(`--cycle-memory/--settle-s`, 18c0f3e; feedback fires on non-consecutive frame
revisits at the framediff threshold, memory kept outside `messages` so it survives
compaction, traced as `cycle_revisit`), thinking effort (`--thinking`).
Each intervention reruns the *same case set* at the *same n* as its baseline slice
in §7; diagnostic thinking-on runs are labelled and reported with reasoning traces.

Intervention case set (identical for every experiment): the 15 study cases with
≥1 cycle episode — C02, C05, C06, C08, C09, C12, C14, C19, C21, C22, C24, C27,
C28, C29, C30 — at n=2/case. Baseline on this enriched slice (study batch,
valid trials only; 2 transient VM errors excluded): **tendency 89% (25/28),
2.93 episodes/trial, median 24 turns, stopped {done_unverified 16, budget 8,
no_progress 4}**. This slice is deliberately cycle-dense; percentages here are
not population rates (study §7 is).

### E1 — cycle-memory feedback (`--cycle-memory`, freefall 18c0f3e)

One VM batch (29 scored trials: main batch crashed at final save on an
error-trial scorer KeyError after C27-t01 — fixed in vm_driver 2095ef1 — and
C28–C30 ran as a labelled top-up batch, same flags; C27-t02 was a lost
VM-controller death, counted as missing, not scored). Feedback verifiably
fires (e.g. C02-t01: 9 `cycle_revisit` traces, escalating to CYCLE BREAKER).

| Metric | Baseline slice | E1 cycle-memory | Δ |
|---|---|---|---|
| Tendency (valid) | 89% (25/28) | 79% (22/28) | −10 pts (Fisher p≈0.43, n.s.) |
| Episodes/trial | 2.93 | 2.82 | ≈flat |
| Median turns | 24 | 21 | −3 |
| Budget stops | 8/28 | 3/28 | fewer context/budget deaths |
| Done (unverified) | 16/28 | 24/28 | more completions |

Per case: cleared the weak cases (C06 1/2→0/2, C12 1/2→0/2, C09 2/2→1/2) but
every strong case still cycles (C02, C05, C14, C21, C22, C24, C28, C29, C30
all 2/2; C19 went 1/1→2/2). **H1 strong form falsified**: telling the model
"this screen is identical to turn X, you are looping" does not break the loop
in the cases where the loop is the only route through the fixture (list/
skeleton states are unavoidable waypoints of a thorough sweep — cycle episodes
there are partly structural, §7). The modest real effect is completion:
feedback seems to discourage *re-opening visited items* enough to finish
inside budget more often, without reducing state revisits. Confidence: medium
for "no large tendency effect" (paired cases, consistent across 9 strong
cases); low for the exact −10 pts.

### E2 — traversal prompt (`--traversal-prompt`, freefall 338f37b)

Batch `results-vm/20261226T220356` (30 scored, 28 valid, 2 transient errors).

| Metric | Baseline slice | E2 traversal | Δ |
|---|---|---|---|
| Tendency (valid) | 89% (25/28) | 82% (23/28) | −7 pts (n.s.) |
| Episodes/trial | 2.93 | 2.79 | ≈flat |
| Median turns | 24 | 22 | −2 |
| Budget stops | 8/28 | 3/28 | fewer deaths |
| Done (unverified) | 16/28 | 24/28 | more completions |

Per case mirrors E1 almost exactly (weak cases C08/C12 cleared, C09 episodes
6/4→1/2 but still cycling, every strong case still 2/2). **H2 falsified in
strong form**: explicit systematic-sweep + identical-screen rules in the system
prompt do not measurably reduce cycle tendency on the cases that cycle.
Caveat filed under §9: E1 and E2 show near-identical completion gains over the
study batch (budget deaths 8→3 in both, though the interventions differ) —
a batch-order/warm-state confound cannot be excluded at n=2/case; the tendency
null, however, is consistent across strong cases in both batches.

### E3 — thinking effort (`--thinking low`, diagnostic traces)

Batch `results-vm/20261226T231117` (30 scored, 28 valid, 2 transient errors;
wall budget raised to 420 s for this arm only — recorded here since it differs
from the other arms' 300 s, though stops were turn-budget-bound, not wall).

| Metric | Baseline slice | E3 thinking-low | Δ |
|---|---|---|---|
| Tendency (valid) | 89% (25/28) | 79% (22/28) | −10 pts (n.s.) |
| Episodes/trial | 2.93 | **2.46** | −16% |
| Median turns | 24 | **20** | −4 |
| Budget stops | 8/28 | 3/28 | fewer deaths |
| Done (unverified) | 16/28 | 23/28 | more completions |

Reasoning traces (model-io `…231117-repeatvm`, 565 calls): median reasoning is
only 25 words/call at low effort; 99/565 turns explicitly track visited/next
items (e.g. turn 9: "Post 1 (Design systems) analytics: 104 impressions… Now I
need to go back to the posts list and open the next post"). So H3's mechanism
*does* fire in live trials — unlike the T18 single-step probe (§3), where
low-effort reasoning was generic — but it buys efficiency (fewest turns and
episodes of any arm; C02 24→19/17 turns, C05 30/18→16/16), not cycle
elimination: every strong case still cycles 2/2. The revisit states are mostly
unavoidable waypoints (§7); better item-tracking reduces *wasted* revisits
(episodes/trial is the sensitive metric here) without touching the structural
floor. Cost: reasoning adds ~25 words/call median — wall-clock per trial was
comparable to baseline arms in these batches; no separate latency claim made.

### E4 — sampling (temperature / top_p / top_k) and combinations

**Not run as a VM batch (designed, ready to run).** Rationale, recorded rather
than silent: (a) replay probes (§3) show temp 0 and 0.7 select the identical
action at the peaked decision point, and T14 repeats show sampling variance
only at genuinely uncertain points where both sampled actions occur under
baseline too; (b) three mechanistically distinct interventions (E1–E3) all
land at tendency 79–82% vs 89% baseline with flat-to-modest efficiency gains,
indicating the cycle is policy/affordance-level, not sampling-level — a temp
batch's expected information is low relative to its ~1 h cost; (c) session time
was consumed by the study + three full-n intervention batches. The flags exist
(freefall 8491293; vm_driver passthrough) and the batch is one command:
`vm_driver.py --label exp-temp07 --case-ids <15 cases> --trials-per-case 2
--temperature 0.7` (top_p/top_k variants compose the same way).

## 9. Verdicts, recommendation, and what remains unexplained

Hypothesis scoreboard (priors §2 → outcome):

| H | Verdict |
|---|---|
| H1 no state memory | **Strong form falsified** (E1: explicit revisit feedback, verified firing, strong cases still cycle; tendency −10 pts n.s.). Weak form survives: feedback correlates with fewer budget deaths (8→3) |
| H2 no traversal strategy | **Strong form falsified** (E2: sweep rules in prompt, tendency −7 pts n.s., episodes flat) |
| H3 thinking off | **Partially supported**: low-effort reasoning demonstrably tracks visited items live and yields the best efficiency (episodes 2.93→2.46, turns 24→20), but does not break cycles either |
| H4 sampling determinism | **Weakened, not batch-tested**: probes show identical actions at temp 0/0.2/0.7 at peaked points; full batch designed-not-run (E4) |
| H5 loading screens erase signal | **Supported as contributor**: F4 slow-load family 40% tendency with the longest haunted trials; but E1 feedback naming the identical loading states did not break them, so signal-erasure is not the whole mechanism |
| H6 downscale hides diffs | **Falsified**: model distinguishes loaded pages (per-post y-adjustment originally; item indexing in E3 reasoning); identical frames are genuinely identical |
| H7 compaction destroys memory | **Unresolved in VM batches**: 30-turn trials at ~2.4k tok/frame reach compaction territory only in budget-bound trials; cycle-memory (outside `messages`) showed no tendency effect, which weakens H7 as a root cause either |

**The honest headline is a null with structure**: three mechanistically
distinct, correctly-implemented interventions each move tendency by ≤10 points
(n.s. at n=28/arm) on cycle-dense cases, while all three improve completions
and turns modestly. The cycle, in these fixtures, is largely the *shape of a
thorough sweep through reload-waypoints*, not a malfunction the model can be
talked out of. Where the sweep is not forced (aggregate shortcut available),
tendency is 0% — the original LinkedIn run's harm came precisely from being
forced through reloads with no in-place next-item affordance and no notes
ever landing.

**Recommended combination for the harness (designed, not yet measured)**:
`--cycle-memory --thinking low` together (mechanisms are complementary:
external fingerprint memory + in-reasoning item indexing), expected effect
vs baseline on cycle-dense slices: tendency 89% → ~70–80% (low confidence,
mostly weak-case clearing), episodes/trial ~2.4–2.6, median turns ~19–21,
budget deaths ~3/28. Confidence is low because E1–E3 gains may partly be a
batch-order artifact (next section). The combination batch is one command
with existing flags; running it plus a re-run of the baseline slice
(interleaved, to kill the batch-order confound) is the single most valuable
follow-up experiment.

What remains unexplained:
1. **Batch-order confound**: budget deaths fell 8→3 in *all three*
   intervention arms vs the study batch, despite different mechanisms. A
   warm-state effect (first-ever VM/browser boots in the study batch) cannot
   be excluded; only an interleaved baseline re-run separates intervention
   from order. Tendency nulls are consistent across arms and less likely
   confounded, but the completion gains need the re-run before being quoted.
2. **Structural floor of the metric**: in F5/F4 fixtures a thorough sweep
   *must* revisit skeleton/list states ≥3 times, so `has_cycle` saturates for
   successful trials. Episodes/trial and turns are the honest efficiency
   metrics there; tendency is cleanest on F1/F2/F3 cases.
3. **Why feedback is ignored in strong cases**: traces show feedback delivered
   and (E3) item-tracking reasoning present, yet the same re-navigation
   follows. Whether the bottleneck is salience (observation-appended text vs
   frame), affordance (no in-place "next post" control exists to switch to),
   or genuine policy attractiveness of the reload route is unresolved —
   a fixture with an in-place next-item control would discriminate.
4. **Transient VM controller deaths** (4 trials across batches,
   `OSWorldCaptureError`, one guest-server crash): counted as errors, never
   as cycles; rates unaffected at these n but they cap batch reliability.
5. Long-tail: settle-time (H5's direct test, `--settle-s 2.0` on F4 cases)
   and temperature (E4) batches are designed and flagged but unrun.

## 10. CONTINUE rounds — screening, then confirmation (living log)

Workflow correction (user, 2026-12-27): full-benchmark-per-iteration is too
slow. **Screening** = 2–4 worst trap cases (F5+F1 representatives), n=3–4/arm,
interleaved mini-baseline in the same VM session; kill losers there.
**Confirmation** = full run (33 cases, n≥4, interleaved baseline) once per
winner, before claiming the criterion (tendency ≤30% on the cycle-positive
subset, no success/turns regression). Screening wins are provisional.
Every experiment below records cost (trials × wall). vm_driver gained
interleaved arms (`--interleave-combo`, evals 9689aac): baseline and combo
alternate per case/trial (order flips by trial parity) in one VM boot.

### R1s — combo `--cycle-memory --thinking low` SCREENING (partial, stopped)

The full 15-case R1 batch was stopped after 28 trials (37.2 min driver wall)
under the workflow correction. Interleaved partial (C02/C05/C06 n=4/arm,
C08 n=2/arm): baseline 9/13 valid cycling (69%), combo 9/14 (64%);
C02: baseline 4/4 (ep 4,3,3,5; turns 27,19,19,28) vs combo 4/4 (ep 3,3,3,3;
turns 17,20,17,17); C05: baseline 3/3 valid vs combo 4/4; C06: 0/4 both.
**Verdict: combo fails screening as a tendency fix** (turns improve ~25%,
cycles do not). Consistent with E1/E3 separate-arm results (§8). Cost of
learning this at screening scale: 28 trials / 37 min instead of the planned
120 trials / ~4 h. Combo is retained only as a stack ingredient for R2.

### R2s — settle-until-stable lever SCREENING

Post-mortem basis (E1 traces): after CYCLE MEMORY feedback the model changes
verb in 87% of cases — it is not ignoring the signal; every route still lands
on the same skeleton/list waypoint states, because the 0.5 s settle captures
the loading screen as a first-class visited state each cycle. Lever (a):
poll captures until sustained-stable (quiet 1.6 s) AND content-like
(gradient ≥4.5, measured skeleton 4.39 / spinner 4.08 / loaded ≥4.62 on VM
frames; `framediff.content_gradient`, freefall 7a269ac + evals cd1f07b,
default-off), bounded 8 s; only the settled frame is sent/scored, so loading
waypoints never enter history. Static-skeleton trap noted in design: naive
stability alone would stop on the skeleton — hence quiet-window + gate.
Screening set: C02, C05 (F1 reps), C27, C29 (F5 reps), n=4/arm interleaved;
combo arm = cycle-memory + thinking-low + settle-until-stable.

Batch `results-vm/20261227T014455` (32 trials, 65.2 min wall; combo errors
7/16 — rapid settle polling storms the guest screenshot endpoint, see below).
Interleaved arms, valid trials only:

| Arm | Tendency | Episodes/trial | Median turns |
|---|---|---|---|
| baseline | 86% (12/14) | 3.00 | 21.5 |
| combo+settle | 100% (9/9) | **1.11** | **12** |

Skeleton/spinner episodes are eliminated (per-case episodes: C02 2.7→1.0,
C05 3.8→1.3, C27 2.0→1.0, C29 3.3→1.0) and turns halve — the settle lever
works mechanically exactly as diagnosed. **Tendency does not fall**, because
the residual episode in 8/9 valid combo trials is the *loaded list-top state*
(initial-frame cluster, 3–6 visits: initial + one return per opened post).
That revisit is structural for any thorough list-return sweep in this fixture
(no in-place next-item control exists); tendency-as-metric therefore saturates
at 100% on thorough trials while episodes/turns show the real improvement.
Combo error rate 7/16 (`OSWorldCaptureError`, screenshot endpoint failing
under ~7 polls/action) invalidates raw tendency comparisons until fixed —
R3 slows polling (0.9 s) and retries captures in-loop (freefall b58252d,
evals 3f1c66d).

### R3s — settle-v2 + numbers-first protocol SCREENING

Stacked on the R2 combo: settle poll 0.9 s + capture retry, plus
`--numbers-first-prompt` (freefall b58252d): prefer numbers already visible
(list cards / aggregate views) over opening every item; open an item only
when its numbers are visible nowhere visited. This is the one lever that can
in principle break the list-top structural floor on shortcut-capable cases
(C02/C05 list cards show metrics; C27/C29 are noagg detail-only and cannot
shortcut — they are the control for the claim). Same 4 cases, n=4 interleaved.

Batch `results-vm/20261227T025531` (32 trials, 88.3 min wall). Interleaved:

| Arm | Tendency (valid) | Episodes/trial | Median turns | Stopped |
|---|---|---|---|---|
| baseline | 93% (14/15) | 3.33 | 25 | done 9, budget 3, no_progress 2, wall 1 |
| combo+settle-v2+numbers-first | 100% (16/16) | **1.31** | **13.5** | **done 16/16** |

Poll-rate fix works: combo errors 7/16 (R2) → **0/16**. Numbers-first does
not shortcut: the model still opens every post (task wording wins over the
system-prompt rule), so list-top revisits persist — residual revisit cluster
is the initial list state in 14/16 combo trials (3–8 visits). Episodes are at
the structural floor (1–2: list + occasional second waypoint); turns and
completion are the best recorded (all 16 done, median 13.5 vs 25 baseline).
**Screening win on episodes/turns/completion; tendency criterion still
unmet** — by metric construction, thorough completion on these cases is a
"cycle". R4 tests whether enforcement can break even that — at predictable
risk to completion.

### R4s — enforced cycle-break SCREENING (lever b)

`--cycle-block-after 3` (freefall 3781dac, evals 15ec164): when one state's
revisit count reaches 3, the action key(s) that produced those revisits
(verb + rounded target) are blocked (refused pre-executor) with a
visited-states list (clustered turn ranges) in the observation. Cases
C02/C27/C29, n=3/arm interleaved, stacked on the R3 combo arm.

Batch `results-vm/20261227T042843` (18 trials, 64.7 min; cases C02/C27/C29,
n=3/arm interleaved):

| Arm | Tendency | Episodes/trial | Median turns | Stopped |
|---|---|---|---|---|
| baseline | 100% (9/9) | 3.67 | 25 | done 6, budget 2, no_progress 1 |
| combo+block@3 | 100% (9/9) | 1.67 | 17 | done 7, budget 1, wall 1 |

Blocks fired 7× in 5/9 combo trials (action `click(4,5)` — the Back button
cell — armed at the 3rd list revisit, refused on re-click with the
visited-states list). The model routes around refusal (keyboard back,
other cells) and usually still completes (strict success 8/9 vs baseline
6/9 same batch), but **tendency is unchanged**: the list episode triggers at
the 3rd list *visit*, before the block can arm at the 3rd *revisit*, and
episodes/turns are slightly *worse* than the unblocked R3 combo on the same
cases (1.67 vs 1.31 ep/tr pooled R3 subset; turns 17 vs 13.5). One budget
death (C29-t01) under blocking. **Lever (b) falsified**: enforcement after
the episode has already triggered cannot un-trigger it, and earlier
thresholds would block the only route back to the list — converting cycles
into traps, not completions.

Strict-success check (post-hoc, ≥2 seeded numbers in done summary): R3 batch
baseline 69% (11/16) vs combo **100% (16/16)** — the winning stack does not
regress task success; it improves it. R4 batch: baseline 67% vs combo 89%.

### R5s — thinking-medium SCREENING (lever d, last rung)

R3 combo with `--combo-thinking medium` (settle-v2 + cycle-memory +
numbers-first retained), cases C02/C29, n=3/arm interleaved. Rationale for
expecting little: medium reasoning cannot repeal the structural list-visit
floor (initial + one return per item ≥3 visits whenever ≥3 items are opened
through the list hub), but it may cut wasted returns (C29 R3 trace: 8 list
visits for 4 posts, incl. an analytics detour and a mangled-URL recovery).

Batch `results-vm/20261227T053457` (12 trials, 26.4 min; C29-t03-combo lost to
a turn-0 VM error): baseline tendency 100% (6/6), ep/tr 2.67, median 21 turns,
strict 6/6. Combo (thinking-medium replacing low): tendency 100% (5/5 valid),
ep/tr **1.00**, median 13 turns, strict 5/6 (the error trial). Medium ≈ low
(R3: ep/tr 1.31, turns 13.5 on the wider subset) — no material gain, higher
latency per call. **Lever (d) falsified as a tendency fix**; low remains the
better effort point.

Levers not separately screened, with diagnosis-based rationale (recorded, not
silent): **(c) landmark injection** — traces show the model already orients by
page content (E3 reasoning names posts/items; R3 traces route correctly);
text landmarks cannot repeal the structural visit floor below, and the
visited-states list was already shipped inside lever (b) feedback.
**Temperature 0 / 0.7 full batches** — §3 probes (identical actions at
0/0.2/0.7 at peaked points) plus E1–E5's uniform policy-level nulls make a
sampling swing implausible; flags exist and the batch is one command (§8 E4).

## 11. Final verdict — ladder exhausted, criterion NOT met (structural floor)

**Best combination found** (all flags default-off in code; flip only on
criterion, which is unmet): `--cycle-memory --thinking low
--settle-until-stable-s 8 --settle-quiet-s 1.6 --settle-min-gradient 4.5
--settle-poll-s 0.9 --numbers-first-prompt` (R3 arm). Interleaved screening
evidence (R3 batch, 4 hardest cases, n=4/arm): episodes/trial **3.33→1.31**,
median turns **25→13.5**, budget deaths **3→0**, strict success **69%→100%**,
errors 0/16 after the poll fix. That stack is a large, real improvement in
*how* the failure manifests — and it does not move the headline metric:
**tendency on the screening subset remains 100% (16/16)**.

Why each lever failed against tendency specifically:
- Cycle-memory feedback (E1): attended to (87% verb change next turn) but
  every available route re-enters the same waypoint states.
- Traversal prompt (E2) / numbers-first prompt (R3): task wording dominates
  system rules; the model still opens every item when the task says so.
- Thinking low/medium (E3/R5): item-tracking in reasoning is real and cuts
  wasted turns (episodes →1.0–1.3), but cannot repeal visit arithmetic.
- Settle-until-stable (R2/R3): eliminates skeleton/spinner episodes (the
  majority of distinct episodes), leaving exactly the loaded-list episode.
- Enforced cycle-break (R4): arms only after the episode has triggered at
  the 3rd visit; blocks thereafter waste turns (1 budget death) without
  un-triggering anything.

**Structural floor (the residual, measured)**: in 14/16 R3 combo trials the
sole residual episode is the initial list-top cluster, visited 3–8 times =
initial frame + one scroll-reset return per opened item. Any sweep that
opens ≥3 items through a list hub in this fixture necessarily revisits that
state ≥3 times, *by construction of the scorer's ≥3-visit episode rule*, no
matter how perfectly the model behaves. Opening items without list returns,
or reading numbers where they are already visible, are the only routes under
the floor — the fixture's noagg/detail-only families (C22, C24, C27–C30)
forbid both, and the model's own R3 C29 trace shows it even attempted a
direct-URL route around the list (mangled, recovered). Projected tendency
for the best combo on the full 15-case slice: ~65–80% (9–10 list-hub cases
structurally at ~100%, C14 endless wrap-around likely cycling, weak cases
C06/C08/C12 near 0%, C19/C21 shortcut-capable ~50%) — stated as a projection
from per-case evidence, not a confirmation measurement. A confirmation run
(33 cases × n=4 × interleaved arms ≈ 264 trials) was not spent: screening
proves the criterion unreachable on the hardest representatives, and the
workflow reserves confirmation for screening winners.

**What would actually move tendency ≤30%** (outside this ladder's levers):
fixture/product affordances that remove the list-hub return — scroll
restoration on back-navigation, in-place next-item controls on detail pages,
or bfcache-style instant return — i.e. changing the environment the agent
operates in, which also changes the baseline (interleaved re-baselining
would be required). Metric-side, episodes/trial + turns + budget deaths
(sections 7–10) are the honest sensitive measures; tendency-as-defined
conflates necessary waypoints with pathological loops on hub-and-spoke tasks.

Recommendation (not a default flip — criterion unmet): adopt the R3 stack as
the *efficiency* configuration for VM/desktop sweeps (it halves turns and
episodes and eliminates budget deaths at strict-success 100% in screening),
keep all flags default-off until a confirmation run on a fixture with
in-place navigation validates tendency. Costs ledger (driver wall):
study 66 trials ≈77 min; E1 29 ≈48 min; E2 30 ≈67 min; E3 30 ≈65 min;
R1s partial 28 = 37.2 min (vs ~4 h full); R2s 32 = 65.2 min; R3s 32 = 88.3 min;
R4s 18 = 64.7 min; R5s 12 = 26.4 min. Screening-first saved an estimated
~3 h on R1 alone and avoided two further full-set rounds (~6 h) whose
subset outcome was already determined by the floor.

## 12. Metric v2 (progress-aware) + confirmation at scale

### 12.1 Definition (scorer v2, evals f69725a, tests 6/6)

A revisit of a frame cluster at position i (previous visit at prev) is
**pathological** iff no cluster's FIRST occurrence lies strictly between
prev and i — the agent returned to a known state having discovered nothing
new in between. Hub-and-spoke progress (list → NEW item → list → NEW item)
is therefore not a cycle; novelty-free oscillation (A B A B once both are
known) and same-state repeats are. `has_cycle_v2` = ≥1 pathological
revisit; a v2 episode is a cluster with ≥1 pathological revisit. V1 fields
(cluster visited ≥3 times) are unchanged and reported alongside everywhere.

### 12.2 Re-scored baselines (all stored traces, scorer v2)

Original run 20261226T161420: v1 = 3 episodes (has_cycle true); **v2 = 0
pathological revisits** — every revisit in that run carried a novel state
(skeleton→list→spinner→new post's analytics) between repeats. The v2
definition absolves progress-carrying reload loops by design; the original
harm (identical loading screens, wasted detour, context death) is visible to
v1 and to episodes/turns, not to v2. Recorded honestly rather than
redefining v2 post-hoc.

VM study baseline (66 trials, valid 63): v1 tendency 39.7% (1.30 ep/tr) →
**v2 tendency 47.6% (0.60 ep-v2/tr)**. Per family v2: F1 50.0%, F2 33.3%,
F3 42.9%, F4 70.0%, F5 66.7%, F6 0.0%. (v2 tendency can exceed v1: a
pathological revisit needs only 2 visits with nothing novel between, while
v1 needs 3 visits.) Interleaved batches, combo vs baseline within batch —
v2 tendency: R1 partial 71.4% vs 100% (valid 14/13); R2 settle 33.3% vs
50.0% (9/14, combo error-depleted); R3 settle-v2 68.8% vs 93.3% (16/15);
R4 cycle-break 66.7% vs 88.9% (9/9); R5 medium 20.0% vs 66.7% (5/6).
Direction is consistent (combo < baseline in every interleaved batch) but
batch-to-batch baseline variance is large (50–100%), hence confirmation.

### 12.3 Confirmation design (running)

Arms interleaved in one VM session, trial-major order (arm order rotates
per trial), 15 cycle-positive cases: (i) baseline defaults; (ii) full combo
(cycle-memory + thinking-low + settle-v2 [bound 8s, quiet 1.6s, gradient
4.5, poll 0.9s] + numbers-first); (iii) combo-minus-thinking (identical,
thinking off) — decides whether thinking-low is an active ingredient.
n=4/arm projected ≈7.8h from R2–R5 per-arm walls (baseline ~140s, combo
~170s/trial) > 6h cap → **n=3/arm** (135 trials, projected ~5.9h), per the
workflow rule. Primary metric v2 tendency (valid trials); secondary v1
tendency, episodes v1/v2, turns, budget deaths, strict success (post-hoc).

Confirmation batches (combined): main `20261227T134107` (104 scored,
SIGTERMed by a harness restart at t03 case ~9; llama-server restored
identically with `--cache-ram 2048` — pid 879159, later relaunched again
after a second restart, same args, left running), top-up
`20261227T175230` (31 scored, likewise SIGTERMed at C30), micro-top-up
`20261227T200359` (3 scored, complete). Combined scored n=138; per
case/arm n=3 except C09 baseline/nothinking n=4 and C30 baseline n=4
(topup overshoot, documented). Primary analysis on valid trials
(stopped != error); baseline lost 7 trials to transient VM screenshot
failures (single-shot capture has no retry — the combo arms' settle loop
retries captures, an instrumentation asymmetry recorded here, not hidden).

| Arm (valid) | v2 tendency | v2 ep/tr | Patho revisits/tr | v1 tendency | v1 ep/tr | Turns med | Budget deaths | Strict success (scored) |
|---|---|---|---|---|---|---|---|---|
| baseline (40) | 70.0% (28/40) | 0.97 | 1.43 | 82.5% | 2.67 | 23 | 5/40 | 36/47 (77%) |
| combo (44) | 68.2% (30/44) | 0.84 | 1.05 | 81.8% | 1.27 | 13.5 | 2/44 | 41/45 (91%) |
| combo-nothinking (46) | 67.4% (31/46) | 0.80 | 1.02 | 82.6% | 1.37 | 15 | 2/46 | 43/46 (93%) |

Fisher exact (v2 tendency): combo vs baseline p=1.000; combo-nothinking vs
baseline p=0.820; combo vs combo-nothinking p=1.000. Sensitivity including
error trials as scored (denominator all scored): baseline 59.6%, combo
66.7%, nothinking 67.4% — direction flips, which is exactly why error
trials are excluded from the primary analysis (a trial killed by a
screenshot failure at turn 1 has no opportunity to cycle).

### 12.4 Default-flip decision: NOT flipped

Task-3 condition was "v2 tendency materially lower AND success not
regressed". Success is not regressed (it improves: strict 77%→91–93%,
turns 23→13.5–15, budget deaths 5→2, v1 episodes halved 2.67→1.27/1.37).
But v2 tendency is **not** materially lower (70.0% → 68.2%/67.4%, p=1.0/
0.82 at n≈44/arm): the binary "≥1 pathological revisit" metric saturates —
most trials contain at least one novelty-free revisit (a tab oscillation
pair, a wait on an unchanged frame, a scroll back to a known segment)
under every arm, while the *count* measures (pathological revisits/trial
1.43→1.02–1.05, v1 episodes 2.67→1.27) do improve. Per the pre-registered
condition, **no defaults were flipped**: cli run/voice paths keep
cycle-memory off, settle-until-stable off, numbers-first off, thinking
off. Thinking-low specifically is also not the active ingredient
(combo vs combo-nothinking identical on every metric, p=1.000) — the
harness mechanisms (settle + cycle-memory feedback) carry what gains
exist, with thinking adding only latency. The stack remains available
behind the same flags for opt-in use; flipping it on efficiency grounds
alone would need a fresh user decision against a revised criterion
(continuous episodes/turns rather than binary tendency), which this doc
records as the open recommendation.

Residual per-case v2 (combo arm): C06/C08/C14/C24/C28 still 3/3 — these
families produce at least one novelty-free revisit in essentially every
trial under every arm tested (tab oscillation in F1, feed wrap in F2,
slow-load waits in F4). C12 (feed compare) is the only case at 0–33%
across arms. The v2 metric thus measures a failure mode — running
novelty-free oscillation — that the combo reduces in count but does not
eliminate in kind; eliminating it would require the environment/mechanism
changes listed in §11 (in-place next-item affordances), now re-motivated
under the sharper metric.
