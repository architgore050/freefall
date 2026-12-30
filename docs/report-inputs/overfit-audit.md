# Overfit audit — OVERFIT-AUDIT lane (fresh independent auditor)

Date: 2026-12-30. Read-only audit + one small inference-only delta probe (locked,
profile A as served, no desktop/VM boot). Question: do the recent shipped changes
improve *actual* capability with generalized solutions, or fit harness
behavior/prompting to exact benchmark tests?

Method per change: claim → motivating benchmark/incident → independent evidence
(different benchmark, harness eval, or live run) → verdict
GENERALIZED / FITTED-TO-BENCH / NEUTRAL → keep / revert / keep-but-flag with
expected user-visible impact. Recommendations only; nothing reverted.

Evidence timeline (freefall commits vs runs actually exercising them):

| Change | Commit | First model-io run with the shipped text active |
|---|---|---|
| Window rules (MRU, super, workspace) | 0c6f102, c22fc0b, 36ddb7d (Dec 26 12:12) | 20261226T151601 (partial), 161420 |
| Scroll ruler (8 units/tick, ~100px, ~16/screen) | 152a137, 47e331e (Dec 26 13:54) | 161420 (tools schema only) |
| FINDING WINDOWS strong rule + alt+tab guard | eaab8c5 (Dec 26 15:19) | 161420 (16:14) |
| Compaction v1 actual-usage trigger | 81142e2 (Dec 26 16:33) | scripted liveverify only |
| Compaction v2 summarize-then-drop | 6dfa149 (Dec 26 18:50) | scripted liveverify only (see §7) |
| Combo DEFAULTS ON (cycle-memory, settle-stable, numbers-first) | c968e8b (Dec 28 02:40) | Dec 28 evalharness 0237xx runs; VM confirmation pre-dates flip |
| Few-shot worked examples (harness prompt) | 4fb011b (Dec 28 13:28) | **none until 20261230T104315-osworld-harnessA** |
| Chaining rule | 63d08e7 (Dec 28 15:13) | **none until 20261230T104315** |
| Fresh-frame rules (3) | 3cb839f (Dec 29 02:14) | **none until 20261230T104315** |
| Central prompt (all above in one SYSTEM) | 5d0c9cf (Dec 28 21:42) | 20261230T104315 |

That last column is the audit's structural finding before any per-change verdict:
the Dec 28–29 prompt changes (fewshot block, chaining, fresh-frame) shipped into
the central prompt but were exercised by **zero** harness live runs between
adoption and Dec 30. The single Dec 30 run through our harness (OSWorld subset12,
A 9/12, `osworld-harness-a.md`) is confounded for prompt purposes: native-harness
framing elicited prose narration every turn, cycle-memory/numbers-first/settle
were explicitly OFF in that driver, and bb40ed3 records A-native grammar
incompatibility. Prompt-rule evidence below therefore rests on (a) the Dec 26
host live runs, (b) the interleaved VM confirmation (§12 of repeat-experiments),
(c) harness-eval rows, and (d) the new probe in §8.

---

## 1. Few-shot examples

**Claim → motivating benchmark.** Bench `quality --fewshot` (bench c1683ff) adds 3
worked JSON examples to the ScreenSpot grounding prompt. Pre-registered adopt
criteria met: total parse errors 253→35 (−86%), no strict drop
(`engines/results/A-eval-fewshot20261226/fewshot-verdict.json`):
A-off PE 37→11, strict 85.3→93.1 (lenient targeting *unchanged* 96.7→96.7);
F-off PE 159→24, strict 45.1→88.6, lenient 69.6→91.2; F-on PE 57→0, strict
68.0→73.9 (lenient *fell* 79.7→73.9, Basalt nondeterminism caveat recorded).
Mechanism is visible in the numbers themselves: where targeting is held fixed
(A-off), the entire strict gain is format. That is generalized format-teaching
*for that grammar*, not target memorization — examples use fixed dummy values,
items/protocols identical to baseline.

**Harness adoption is analogical, not identical.** 4fb011b did *not* copy the JSON
examples; it added `click 500 300 / wait 2` worked block to text prompts and one
prose example to tools prompts. Different grammar, same teaching idea. Whether
that transfers was unmeasured until this audit's probe (§8): on held-out real
frames from live run 20261226T161420 (never ScreenSpot items), removing just that
block drops parse-valid clicks from 12/12 to 5/12 (Fisher p≈0.005, pilot n=12/arm,
2 frames clustered) — every failure the identical bracket-array form
`click [590, 428]`, the same failure family as the bench's `{"x":[688,712]}` parse
errors. When replies parse, coordinates are equally accurate in both arms
(hits 11/12 vs 5/5 parsed) — format-only effect, exactly as on the bench.
Corroboration: the Dec 30 harness-A run (fewshot active) shows 58/58 parse-valid
clicks; the pre-fewshot Dec 26 tools-mode live run was grammar-enforced and
cannot speak to text-mode validity either way.

**Verdicts.** Bench fewshot: **GENERALIZED**. Harness text block: **GENERALIZED**
(probe transfer, mechanism-identical). Harness tools-mode prose example:
**NEUTRAL** (tool-call grammar is server-enforced; the example cannot teach what
the decoder already guarantees; harmless).

**Recommendation: KEEP all.** Expected user-visible impact: fewer wasted turns on
text-mode bracket-form replies in real screenshots — the probe suggests this
failure is otherwise common (7/12 replies). This is the one prompt addition with
direct held-out transfer evidence.

## 2. Combo defaults (cycle-memory, settle-until-stable, numbers-first)

**Claim → motivating benchmark.** REPEAT-EXP-2 (33-case VM fixture study +
interleaved screening + 3-arm confirmation, repeat-experiments.md §7–12).
Pre-registered flip criterion was v2 tendency materially lower. Confirmation
(138 scored, interleaved): v2 tendency baseline 70.0% vs combo 68.2% vs
combo-nothinking 67.4% (p=1.0/0.82) — **criterion unmet, decision recorded NO**
(§12.4, c73572f). The flip to DEFAULT ON (c968e8b, Dec 28 02:40) happened hours
later on an explicitly changed criterion — user directive on efficiency grounds:
strict success 77→91–93%, median turns 23→13.5–15, v1 episodes 2.67→1.27, budget
deaths 5→2. That criterion change is honestly recorded in SETUP_LOG; it is not
hidden overfitting, but any user-facing claim must be "fewer turns / higher
completion on sweeps", **not** "less looping" — tendency is unchanged on both
metric v1 and v2, and §11–12 show why (structural list-hub floor).

Ingredient attribution (confirmation + screening):

- **settle-until-stable — GENERALIZED.** Mechanism verified mechanically:
  loading/skeleton frames never enter history (episodes 3.33→1.31 interleaved
  screening; turns halve). Caveat: part of the episode-metric gain is
  measurement-side — frames not sent are frames the scorer never clusters.
  Turns and strict success gains are real and interleaved-confirmed. Cost is
  real: VM median trial wall 123→156s (+26%), per-turn ~2× (flip-check
  recomputed from stored trials); on the host portal the settle-poll cost is
  still unmeasured (LATENCY lanes measured VM-controller artifacts, p50 29.9s,
  not portal cost).
- **cycle-memory — GENERALIZED but weak.** Feedback verifiably fires (327
  `cycle_revisit` events / 104 confirmation traces; 87% verb-change next turn
  per §10 R2s post-mortem) and completions rise, but tendency is null in every
  arm that isolates it (E1). It survives compaction by design (state kept
  outside `messages`) — a principled mechanism, small effect.
- **numbers-first — FITTED-TO-BENCH (inert at best).** Never isolated in any
  arm: it entered stacked in R3 and stayed stacked through confirmation, so its
  effect is unattributable; combo==combo-nothinking exonerates thinking but
  says nothing about numbers-first. Its one falsifiable mechanism — shortcut
  via numbers already visible on list cards (C02/C05) — was directly observed
  *not* to fire in R3 ("the model still opens every post; task wording wins",
  §10 R3s). The flip regression check found one concrete harm signal: combo-on
  evalharness flipped `done 4` for `say 4` reproducibly (2/6→1/6 verb, n=6
  noise band, Fisher p=1.0) — plausibly primed by "finish once every needed
  number is recorded". On the very frame from run 161420, the real LinkedIn
  list *does* show per-post impressions (104/255/655/626), so the shortcut
  exists in the wild and the rule still didn't take it in R3's fixture analogue.

**Verdicts.** Settle: GENERALIZED. Cycle-memory: GENERALIZED (weak).
Numbers-first: FITTED-TO-BENCH. The flip itself: legitimate user criterion
change (efficiency), recorded — but bench-a-postbatch is the standing warning
that harness-eval headlines can stay flat while plumbing changes (HI batch:
verb 4→6/24, exact flat 3/24); the flip-check evalharness (off 2/6 vs on 1/6)
shows no harness-eval gain for the combo either. Host live evidence for the
combo as shipped defaults: none yet (Dec 30 harness-A run had the combo OFF).

**Recommendations.** Settle + cycle-memory: **KEEP defaults ON** (expected
impact: sweeps finish in ~half the turns with higher completion; ~+26% wall on
VM-class captures — watch host-portal settle cost on first long live run).
Numbers-first: **REVERT default to opt-in** (keep the flag). Expected impact of
reverting: ~nil on measured sweeps (settle carries the gains; numbers-first was
observed inert), removes the premature-`done` priming risk on collect/report
tasks. If the user prefers keeping it, minimum change is removing the
"finish once…" sentence that primes `done` over `say`.

## 3. Fresh-frame rules (act on latest frame / verify before repeating / verify before done)

**Claim → source.** 3cb839f (Dec 29): permanent rules from a NOCA video, user-kept;
no benchmark, no measurement at adoption. Generic agent-hygiene statements —
true of any GUI agent, fitted to no test set. That cuts both ways: nothing to
overfit *to*, and also no evidence they change behavior.

**Independent evidence.** None unconfounded. The only run with the text active
(Dec 30 harness-A, 67 calls) contains a direct violation of rule 2: identical
`click 337 364` three turns running with identical narration (t38–40), and the
run's three failures are all same-action streaks ending in `no_progress`
(OSWORLD-HARNESS SETUP_LOG). The framing is confounded (native harness elicits
prose; no drag verb exists for that task), so this is absence-of-evidence, not
disproof. Pre-rule live runs show the failure class is real (161420's stale
detour t14–16; premature-done class from 2026-12-25 runs), which is why the
rules are plausible — but plausibility here is prior, not measurement.

**Verdict: NEUTRAL. Recommendation: KEEP-BUT-FLAG.** Cost is ~150 prompt tokens
(cached prefix, negligible latency); risk is over-caution (extra wait/look turns)
which no run has yet measured. Flag = do not cite these rules as a capability
gain; check on the next supervised live session whether stale-action repeats and
premature dones actually drop.

## 4. Chaining rule (chain feedback-free steps in one turn)

**Claim → source.** 63d08e7 (Dec 28 15:13): latency-motivated prompt rule, no
measurement at adoption (the commit's doc payload is the Qwen4-finetunes lane;
no chaining experiment is cited). Motivating intuition is sound for the
type→return pattern.

**Independent evidence.** Negative-to-absent. Dec 30 harness-A (rule active):
type and return remain split across turns (t27→t28, t43–45, t51–57), prose
narration between every action; zero multi-action turns observed. The Dec 30
BATCH-MEASURE lane (different flag, same model habit) found **0/156 multi-call
turns** even with BATCH_RULES explicitly instructing batching and the mechanism
unit-proven — this model, in tools mode, emits one call per turn regardless of
prompt instruction. In text mode the parser accepts multi-line turns, so the
rule *could* engage there; no post-adoption text-mode live run exists to test it.

**Internal conflict (audit finding).** The rule's own example — "scroll then
click a target you can already see" — instructs clicking coordinates chosen
from the *pre-scroll* frame, which is exactly what the fresh-frame rule (shipped
four days later, §3) forbids. The two rules as written contradict each other on
any scroll-then-click sequence.

**Verdict: NEUTRAL, leaning FITTED-to-latency-hope. Recommendation:
KEEP-BUT-FLAG, and narrow the example** to feedback-free pairs that cannot
invalidate coordinates (type→return, press combos). Expected impact today:
~none (rule not observed to engage); the narrowed version removes the
fresh-frame contradiction risk.

## 5. Window/workspace rules + alt+tab guard

**Claim → source.** Dec 26 commits from the two user live runs themselves
(20261226T013832 ctrl+tab spiral; 151601 alt+tab ×3). Prompt facts: alt+tab is
MRU-pair only, `super` opens overview, workspace chords (ctrl+alt+arrows,
super+1–9). Guard (eaab8c5): brain refuses a second *consecutive* alt+tab with
the overview procedure in the observation.

**Independent evidence — the two named user runs discriminate cleanly:**

- 151601 (15:16, MRU facts in prompt, guard not yet shipped): alt+tab executed
  3× consecutively → `no_progress` stop. Prompt fact present, behavior absent.
- 161420 (16:14, FINDING WINDOWS + guard): t1 alt+tab executed, t2 **refused by
  the guard** with procedure, t3 model correctly pressed `super`, t4 clicked
  the tile — recovery works when the refusal scaffolds it. But t14–16 repeat
  the original failure unaided: alt+tab → super → click the *same* tile,
  landing on a pixel-identical frame (3 turns, zero progress). Self-initiated
  use of the taught procedure is unreliable; scaffolded use works.
- Workspace chords: **zero uses** in the mined corpus — 0 in both host runs and
  0 in ~2,600 VM calls (20261227T134107 + 20261228T133656 model-io presses are
  return/end/pagedown/etc.). `super` appears exactly twice in 161420 (both
  guard-adjacent). The workspace paragraph is memorized text with no observed
  behavioral footprint.
- Guard firings across all VM traces: exactly 1 (single-window fixture rarely
  produces consecutive alt+tab) — the guard's value is host-multiwindow-specific,
  and its one host firing is the t2→t3 recovery above.

**Verdicts.** Guard: **GENERALIZED** (deterministic mechanism, works every time
it fires; the prompt rule alone demonstrably does not). Prompt facts:
**NEUTRAL** (memorized, scaffold-dependent). Workspace paragraph: **NEUTRAL**
to fitted-to-nothing — taught because a human knows the chords exist, never
observed used.

**Recommendation: KEEP guard. KEEP-BUT-FLAG prompt text** (cost is tokens only;
keep the FINDING WINDOWS line since scaffolded recovery uses it; workspace
paragraph is the first candidate to prune if prompt budget ever bites — no
user-visible impact expected either way).

## 6. Scroll ruler (~100px/tick, ~16 ticks/screen)

**Claim → source.** 152a137/47e331e (Dec 26): *measured* calibration on this
screen (portal units regressed against frame motion: 1 unit ≈ 12px, 8 units ≈
one wheel notch), then stated in prompt + tool schema. This is the opposite of
benchmark fitting: a local instrument calibration, honestly machine-specific.

**Independent evidence.** 161420 (tools schema ruler active): six scrolls, all
`down 5` — the low end of the schema's "use 5–15 ticks to move through a feed";
every scroll changed the frame and made progress (no overshoot/undershoot
pathologies, no lost place). Corpus-wide (VM batches): tick distribution is
anchored at 5 (556) and the default 3 (433), with 10/15 used sparingly — the
ruler is adopted as a range, not used as a measuring instrument, but nothing in
2,600 calls shows scroll-size errors causing harm. The "~16 ticks/screen" claim
is display-specific and will silently lie on any other resolution/VM guest
(1920×1080 VM vs 2560×1600 host already differ).

**Verdict: GENERALIZED (locally calibrated). Recommendation: KEEP**, with the
numbers understood as this-laptop constants. Expected impact: feed traversal
works at sane step sizes (already the observed behavior); recalibrate the two
constants if the display changes.

## 7. Compaction summarize-then-drop

**Claim → source.** 81142e2 (actual-usage trigger, tiered drop) + 6dfa149
(summarize-then-drop, user correction: "frames are the main information,
condense BEFORE removing"). Motivating incident: 161420 died at turn 27 with
request 58003 > 57344 tokens (trace terminal: `exceed_context_size_error`) —
a genuine, general failure (any long run hits it), not a benchmark artifact.
Trigger design is principled (actual `prompt_tokens`, pre-send, honest
`stopped="context"`).

**Independent evidence — this is where the audit found the weakest link:**

- The summarize tier has **never fired in a model-driven run**. Its only live
  exercise is the scripted liveverify (fake capture cycling 161420 frames,
  scripted scroll×28 + done, real summarizer call; peak 41256 < 57344,
  SETUP_LOG COMPACTION-V2) — plumbing proof on a deliberately constructed
  scroll loop. The recorded summary excerpt preserved **zero numbers** from
  the motivating run's per-post impressions (104/255/657) — for the exact
  collect-numbers task class that motivated everything, that is the failure
  mode that matters, and it is untested.
- In all VM evidence (the basis for §2's combo verdicts), compaction fired 67
  times (32/104 confirmation traces, 14/31 top-up, 20/66 study) and **every
  firing was `summary_failed_fallback_drop` with `summary_error="summarize
  unavailable"`** — because `evals/repeat-bench/vm_driver.py` never wires a
  summarizer (grep: no `summarize` in vm_driver). The repeat-experiment
  numbers were therefore measured under silent frame-dropping compaction in
  both arms (interleaved ⇒ arm comparison remains fair; absolute rates include
  drop-induced memory loss).
- In product paths (cli run/voice, evalharness-live) the summarizer *is* wired
  (cli._summarizer), but no post-Dec 26 host live run in `runs/` shows a
  summarize-then-drop firing — the mechanism is armed but has never been
  exercised where it matters.

**Verdict: mechanism GENERALIZED, evidence FITTED-TO-SCENARIO** (validated only
on the constructed scroll-loop replay). **Recommendation: KEEP-BUT-FLAG.**
Keep the code (trigger honesty and tiering are strictly better than dying at
the context wall; fallback drop is the same behavior the VM evidence used).
Flag = do not claim summarize-then-drop as a measured capability gain anywhere;
next long live sweep should be watched for (a) first real firing, (b) whether
the summary preserves collected numbers — if it doesn't, the fix is a
numbers-explicit summarizer instruction or structured progress notes, tested
on a collect-task, not on scrolls.

---

## 8. Delta probe run by this audit (fewshot transfer discriminator)

Smallest check that discriminates generalized format-teaching from
benchmark-format fitting for §1, run under `logs/.latency-measure.lock`,
inference-only against profile A as served (no desktop, no VM boot, server
left running untouched):

- Items: 6 click targets on 2 held-out real frames from live run
  20261226T161420 (Content list + Post analytics), annotated from the frames
  themselves (bounding boxes in audit notes; model's own successful clicks in
  the source run corroborate T1/T2/T4 regions).
- Arms: current central SYSTEM *with* vs *without* only the worked-example
  block (`click 500 300 / wait 2`). Product settings: thinking off, temp 0.2,
  text grammar; replies scored with the shipped `freefall.commands.parse`.
- Result (2 rounds × 6 items × 2 arms = 24 calls): with-block 12/12 parse-valid
  clicks, 11/12 in-box; without-block 5/12 parse-valid, 5/5 parsed in-box.
  Fisher exact two-sided p≈0.005. All 7 invalid replies: bracket-array form
  (`click [590, 428]` …), parser error "click coordinates must be integers".
- Script/results: `/tmp/opencode/overfit_probe.py`,
  `/tmp/opencode/overfit_probe_results_all.json` (not committed; method here
  is the record).
- Caveats: pilot scale, 2 unique frames (items clustered), single temp.
  The mechanism match (bench PE family → same bracket failure on live frames)
  is the evidence, not the point estimate. A powered version would use
  VM-fixture frames at n≥24/arm — recommended as follow-up only if the block
  is ever proposed for removal.

No VM delta run was spent on numbers-first: existing interleaved evidence
(R3 non-shortcut observation + never-isolated stacking) already discriminates
its mechanism, and a fresh VM isolation would cost ~1h for a verdict the
record supports.

## 9. Cross-cutting findings

1. **Prompt accretion without per-rule adoption checks.** The central prompt
   (5d0c9cf) now stacks rules shipped Dec 26–29 (3983 chars in the Dec 30 run).
   Of the Dec 28–29 additions, only the fewshot block has post-adoption
   transfer evidence (this audit's probe); chaining and fresh-frame have none,
   and chaining's scroll-then-click example contradicts fresh-frame rule 1.
   System-prefix caching (~95% hit measured, LATENCY-INF) makes the latency
   cost small; the behavioral-interference cost is unmeasured.
2. **Metric-side gains need labeling.** Settle-until-stable improves the
   cycle-episode metric partly by not recording loading frames; tendency (v1
   and v2) is unchanged by the whole combo. The repeat-experiments doc is
   honest about both; external summaries should quote turns/completion, not
   tendency, for the combo.
3. **Criterion changes must stay visible.** The combo flip overrode a
   pre-registered NO on a new efficiency criterion by user directive — recorded
   in SETUP_LOG, legitimate. The audit flag is narrower: numbers-first rode
   along unisolated, and its one observed effect is a premature-`done` priming
   hint. Reverting its default (§2) is the only "revert" recommended here.
4. **Unwired-in-eval mechanisms produce evidence gaps.** Compaction's
   summarizer was never wired in vm_driver, so 67 compaction events in the
   flagship study silently used the fallback. Any future mechanism whose
   evidence comes from vm_driver should grep the driver for the wiring first.

## 10. Summary table

| Change | Verdict | Recommendation | Expected user-visible impact |
|---|---|---|---|
| Fewshot bench (JSON) | GENERALIZED | keep (bench-side, default-off opt-in) | grounding-quality claims now reflect format-fixed scores |
| Fewshot block in harness text prompt | GENERALIZED (probe) | **keep** | fewer invalid bracket-form clicks wasting turns in text mode |
| Fewshot prose example in tools prompt | NEUTRAL | keep (harmless) | none measurable |
| Settle-until-stable default ON | GENERALIZED | **keep** | sweeps: ~½ turns, higher completion; +26% VM wall — watch host settle cost |
| Cycle-memory default ON | GENERALIZED (weak) | keep | modest completion gain on loops; tendency unchanged |
| Numbers-first default ON | FITTED-TO-BENCH | **revert default to opt-in** (keep flag) | ~nil on sweeps (inert under settle); removes premature-done priming risk |
| Fresh-frame rules | NEUTRAL | keep-but-flag | unmeasured; possible small over-caution cost |
| Chaining rule | NEUTRAL (lean fitted-to-hope) | keep-but-flag; narrow example to type→return | ~none today (not observed to engage); removes fresh-frame contradiction |
| Alt+tab guard | GENERALIZED | **keep** | blocks MRU bounce loops deterministically (161420 t2→t3 recovery) |
| Window/workspace prompt facts | NEUTRAL | keep-but-flag | scaffold-dependent use; workspace chords never observed used |
| Scroll ruler | GENERALIZED (local calibration) | keep | sane feed step sizes; recalibrate per display |
| Compaction summarize-then-drop | GENERALIZED mechanism, FITTED evidence | keep-but-flag | prevents context-wall death (v1 trigger proven); summary number-fidelity unproven — verify on first real long run |

**Fitted-only findings (the actual overfits):** numbers-first as a default
(never isolated, mechanism falsified in R3, one premature-done hint);
compaction's *validation* (scripted scroll-loop only; summarizer unwired in
the VM evidence base); chaining's scroll-then-click example (contradicts the
fresh-frame rule and was never observed to engage). Everything else either
transfers with independent evidence or is an honest local calibration /
deterministic guard. The dominant risk found is not benchmark-fitting of
mechanisms — it is **prompt rules adopted without adoption checks**, which is
fixable by the keep-but-flag discipline above rather than by reverts.
