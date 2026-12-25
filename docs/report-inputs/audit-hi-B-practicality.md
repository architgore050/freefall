# AUDIT-HI-B — Personal-tool practicality audit of the harness-improvement compilation

Date: 2026-12-26. Workstream: AUDIT-HI-B (read-only; no code changed, no GPU used).
Lens: would a senior dev building a **personal, single-user** tool actually ship each
item, in the compilation's order? Attacked from maintenance burden, moving parts,
commercial-scale thinking leaking in (configurability nobody needs, abstractions for
one user, premature frameworks), Rams #10 "as little design as possible", benefits
that only show in benchmarks, and microdecision load.
Context honoured throughout: `AGENTS.md` §0 (bare bones first; add complexity only
when something breaks; every microdecision through the user — but see §3 below on
what that gate did last time), `TODO.md` Upcoming plan (step 2 = user tests the
tool themselves; steps 3–5 come after), profile **A is the daily default**, F is
the clicking case. Sources: the compilation (HI-01..26, MD-1..54, §§4–5),
`apps/freefall/docs/report-inputs/audit-practical-intuition.md` (AUDIT-1, F1–F13),
`apps/freefall/docs/harness-failure-report-v2.md` (skimmed).

**One-line summary:** the compilation is an honest, well-labelled inventory, but
its draft ranking schedules measurement infrastructure and speculative platforms
ahead of the user's own first real test (TODO step 2, not yet done). Ship a small
batch of S-sized daily-friction fixes, then put the tool in the user's hands.
Kill the F-clicking aid workstream: using A (or D) for clicking tasks dominates it
on every axis that matters to one user (§4).

---

## 1. Verdicts per HI

Scope cuts are part of the verdict where stated — "SHIP-FIRST (steps 1–2 only)"
means the rest of that entry is *not* approved by implication.

| HI | Verdict | Why (one line) |
|---|---|---|
| HI-01 `wait` | **SHIP-FIRST** | S-sized verb; without it a refused premature `done` dead-ends instead of recovering. |
| HI-02 `scroll` | SHIP-LATER | Real task class (feeds/documents) but zero observed attempts — both user runs died earlier; 10-min portal probe first, prompt `Page_Down` interim. |
| HI-03 foreground existing window | SHIP-LATER | Observed explicit-task failure, but Wayland raise is probe-dependent rabbit-hole risk; ship reuse-inside-`open` slice only if the probe works in an hour, else park with honest `could not foreground`. |
| HI-04 shortcut semantics | MERGE-INTO-HI-03 | Prompt-only lines; belongs in HI-03's batch, gated on the same keysym probe — not its own workstream. |
| HI-05 app-name resolution | **SHIP-FIRST** | Highest-certainty item in the inventory: 7/7 observed cold `open`s wasted turn 1; pure resolution, no portal risk. |
| HI-06 SoM/a11y marks + ids | **SKIP** | L effort on sparse Wayland AT-SPI (`elements: 0` in predecessor), permanent maintenance, benefit almost entirely for F — a profile the user should not default to (§4). |
| HI-07 crop-zoom second look | SHIP-LATER | Plausible daily help for **A** on small targets and needs no a11y; but +1 image/turn cost is unmeasured — earn it on live A tasks after batch 1. |
| HI-08 snap / re-ranking | SHIP-LATER | Conditional only: run the CPU snap sweep on stored raws first (hours); build OCR-box snap for text targets only if the sweep shows recoverable near-misses in **A**, not just F. |
| HI-09 done-verification | **SHIP-FIRST** (ladder steps 1–2 only) | `done_unverified` + the two cheap refusal rules stop false success (live 6/6 vs 1/6); step-3 predicate library is HI-24 territory — declined, see there. |
| HI-10 warn-on-2nd-repeat | **SHIP-FIRST** | S text injection into a breaker that already works; recovers live runs mid-loop instead of amputating at 3. |
| HI-11 stable settle | **SHIP-FIRST** (near-term slice only) | Per-verb settle caps + skip capture for `say` now; full hash-stable polling pays the hard cap on every animated screen — defer until the slice proves insufficient. |
| HI-12 consent restore token | SHIP-LATER | Daily friction is real, but it needs a supervised session with the user present — schedule it *inside* TODO step-2 testing, not as a ranked code task. |
| HI-13 parser hardening | **SHIP-FIRST** | S bundle: range check + named error kinds; absorb HI-21/HI-22/HI-19-phase-1 (below) into one test pass instead of four entries. |
| HI-14 focus verification | SHIP-LATER | Scary failure class, but on native Wayland the check reads `unknown` often; ship warn-only (print frontmost app) first, refuse-on-mismatch custom machinery later if at all. |
| HI-15 prose-as-answer split | **SHIP-FIRST** | Pair with HI-09: a rejected known verb must never be spoken as a successful answer (mock 4/4, live 5× `stopped=answer`). |
| HI-16 initial-frame decoupling | **SHIP-FIRST** (default-on slice only) | Library default `initial_frame=True` when capture present is a one-line sensible default; the evalharness decoupling is measurement hygiene — fine to do, but it is not why this ships first. |
| HI-17 live-grammar accounting | SHIP-LATER | CPU re-score on stored raws is cheap and honest — do that slice; the GPU live-prompt ScreenSpot variant is benchmark theatre unless the F-aid question is revived. |
| HI-18 context/image management | SHIP-LATER | Ship the retention-cap slice (latest + initial, placeholders) when long tasks arrive; 50%-eviction compaction (20–50 s stalls in the lived loop) and downscale-gating are premature — no live run has died at the context wall yet. |
| HI-19 structured observations | MERGE-INTO-HI-13 | Phase-1 `[error: …]` suffixes only, inside the parser bundle; Phase-2 `Observation` dataclass across three executors is framework-for-one-user — skip permanently unless suffixes measurably fail. |
| HI-20 observability header/terminal | **SHIP-FIRST** | ~Zero risk, and the maintainer *is* the user: this pays for itself in every debugging session from day one (draft rank #7 undervalues it — see §2). |
| HI-21 geometry assert | MERGE-INTO-HI-13 | Same test pass, same MD-28/45 neighbourhood; a standalone entry for a startup assert is inventory inflation. |
| HI-22 type-vs-press guard | MERGE-INTO-HI-13 | Two prompt lines + the shared MD-29 flag rule; not a workstream. |
| HI-23 extended pointer verbs | **SKIP** | Compilation itself labels it pattern-only, 0 corpus instances; AGENTS §0 says wait until a task breaks. Revisit the day a real task needs a right-click. |
| HI-24 task-success suite | MERGE-INTO-HI-09 | Decline the platform (task-spec format, predicates library, frozen suite, dev/held-out split, OSWorld staging); keep only cheap evidence predicates inside HI-09 and eyeball-check scripted tasks as a user, not a lab. |
| HI-25 thinking sweep + streaming | **SKIP** | Five-mode GPU sweep prices a dial the daily user will not turn (A-default actions already measured: thinking-off was "got right" in AUDIT-1); streaming reopens a landed scaled solution (600 s + retry) and churns the provider contract for 7-turn tasks. |
| HI-26 RSI evolution layer | **SKIP** | Phases 2–4 are a commercial ML platform (critic, noise floor, promotion gates) for one laptop; Phase-1 "SIM ledger" duplicates the existing SETUP_LOG habit with extra paperwork. Kill the layer, keep the log. |

**Counts: SHIP-FIRST 9 · SHIP-LATER 8 · MERGE-INTO 5 · SKIP 4 = 26.**

### Kill outright (not "later", not "maybe")

- **HI-06** (live SoM/a11y build), **HI-23** (until a task breaks), **HI-25**
  (streaming half outright; sweep half unless a daily latency complaint appears),
  **HI-26** (evolution layer). Also killed as designed: HI-19 Phase 2, HI-24 as a
  frozen-suite platform, HI-17's GPU live-prompt variant, HI-18's compaction half.
  Each of these is a permanent maintenance surface bought with speculation.

---

## 2. My ranking (daily-use leverage, profile-A voice + live desktop)

The compilation's draft (§5) is ordered by leverage/effort for *correctness and
measurement*. Re-ordered by "what makes tomorrow's voice/live session with profile
A succeed more often, per hour of maintenance-burden added":

1. **HI-05** — saves a guaranteed wasted cold-open turn on ~every task that opens
   an app. Cheapest certainty available.
2. **HI-09 (steps 1–2) + HI-15** — one trust fix in two halves: false `done` and
   spoken rejected commands stop being believed. A personal tool the user cannot
   trust to say "I didn't finish" is worse than a slow one.
3. **HI-01** — `wait` is what makes #2 recoverable instead of a dead-end refusal.
4. **HI-20** — no user-visible failure prevented, but the user is also the
   maintainer; header/terminal provenance halves every future debugging session.
   The draft's #7 is too low for a one-person project.
5. **HI-16 (default-on)** — blind first turns (7/8 live runs) are a one-line
   default; do it with batch 1, don't gate it on ablation purity.
6. **HI-13 bundle** (incl. merged HI-21, HI-22, HI-19-phase-1) — named errors,
   range check, startup geometry assert, type/press prompt sentence, suffixes:
   one S pass, several latent traps closed.
7. **HI-11 (near-term slice)** — stale frames caused the original repeat loops;
   per-verb caps + skip-`say` capture is the cheap 80%.
8. **HI-10** — warn-on-2nd salvages runs the breaker would amputate; pairs with #7.
9. **HI-12** — do it during the step-2 supervised test session (MD-27); its rank is
   set by the calendar, not by leverage.
10. **HI-03 + HI-04** — reuse-inside-`open` if the raise probe works quickly;
    prompt shortcut block rides along. Probe-gated, timeboxed.
11. **HI-02** — portal-wheel probe; verb if it works, taught `Page_Down` if not.
12. **HI-18 (retention-cap slice)** — will matter once #3/#10/#11 make long tasks
    actually reachable; not before.
13. **HI-14 (warn-only slice)** — frontmost-app name in observations; refusal
    machinery only if warn-only demonstrably insufficient in daily use.
14. **HI-07** — crop-verify for A, measured on live tasks; earns its keep or drops.
15. **HI-17 (CPU slice) / HI-08 (sweep-gated OCR snap)** — cheap falsification
    measurements; build nothing until they return.
16. **Parked/killed:** HI-06, HI-23, HI-24-as-platform, HI-25, HI-26 (see §1).

Explicit disagreements with draft §5: (a) HI-20 up from #7 — maintainer-time is
daily-use leverage when the maintainer is the user; (b) HI-11/HI-10 down from
#5/#6 only because batch 1 must be *small enough to ship before testing* — they
are in batch 1, just not its headline; (c) HI-03 down from #4 — one run, explicit
task phrasing, Wayland-raise uncertainty; probe first, rank after; (d) HI-06/07/08
as "one measured workstream" at #10 — split them: HI-07 is a possible A feature,
HI-06 is killed, HI-08 is a sweep-gated maybe. Bundling them lets F-justification
smuggle in an a11y platform.

---

## 3. Where the compilation repeats AUDIT-1's mistakes

Credit first: the compilation does **not** repeat F1/F9/F10 (it headlines strict
with n labelled, keeps lenient/live-grammar as provenance, labels evidence tiers
honestly for HI-02/HI-23, and flags the H1/H9 confounds rather than selling
deltas). The repeats are procedural and architectural:

1. **F11 redux — the approval gate freezes again, now with 54 locks.** AUDIT-1's
   root cause was §0's "every microdecision through the user first" converting a
   one-user tool into a gated pipeline while placeholders hardened into defaults.
   The compilation faithfully applies §0 and produces MD-1..54 — needed nothing
   implemented, decided nothing. Applied literally, batch 1 waits on ~20 numeric
   answers (wait seconds, snap radius, crop fraction, K frames…) that a senior
   dev would set from measurement, log with provenance, and let the user veto
   *while using the tool*. §5 below triages which MDs truly need the user.
   The compilation never makes this distinction — that is the repeat.
2. **F1/F9 redux — measurement perfectionism before product use.** HI-16
   decoupling, HI-17 third accounting, HI-24 frozen suite, HI-25 thinking sweep,
   HI-26 ledger: five entries whose benefit is cleaner future numbers, scheduled
   (draft #8/#15/#16/#19) around a step-2 user test that has not happened yet.
   AUDIT-1's lesson was that manufactured precision (0% rows, n=9 rankings)
   misleads; the softer repeat here is spending the project's scarcest resource —
   GPU hours and maintainer attention — refining rulers for aids (HI-06/08) and
   dials (HI-25) the daily tool may never use.
3. **F13 redux — team/lab hygiene scaled to one laptop.** Frozen suites with
   dev/held-out splits and hashed scorers (HI-24), an evolution layer with critic
   screens and noise floors (HI-26), a three-executor `Observation` contract
   (HI-19 Phase 2), token-capped element-table budgets (HI-06 MD-13): each is a
   reasonable platform choice for a benchmark lab; for one user on one laptop
   each is a permanent second system to maintain alongside the tool itself.
4. **F3 redux — completionism on a landed scaled solution.** AUDIT-1 asked for
   streaming + stall breaker + 3× backoff; the fix-lane deliberately landed a
   scaled form (600 s + 1 retry) and the gate audit accepted it. HI-25 re-lists
   the unscaled form as a "completion gap". On ~7-turn daily tasks the remaining
   risk is a hung call, which the 600 s cap already bounds; streaming is
   provider-contract churn bought with speculativeness.
5. **Preemptive complexity against §0's own bare-bones rule.** The compilation is
   honest about evidence tiers (HI-23 "stay parked", HI-02 "not observed"), but
   the draft ranking still front-loads probes and platforms (HI-03 probe at #4,
   F-aid workstream at #10) before the backbone has survived ordinary daily use
   by its only user. Bare bones first means: batch 1, user test, *then* let real
   breakage reorder the rest.

---

## 4. Profile F clicking (compilation §4, TODO Upcoming step 3): plain answer

**Not worth it. Use A for clicking tasks (D as fallback); close TODO step 3 after
one cheap CPU falsification pass.**

- The numbers don't support the premise. F-on strict 68.0% with **57 parse
  errors**, lenient targeting **79.7% — worst of five** (A 98.0, D 96.4). §4's
  hope is "right element, approximate point"; worst-of-five *targeting* says a
  large share of F's misses are wrong-element, which snap/id-selection cannot
  fix, and the format share is HI-17 accounting, not an aid. How much is
  near-miss is currently unmeasured — the compilation says so itself.
- The alternative is free and immediate: A strict 86.9 / lenient 98.0, D strict
  87.3 — both already served, profile switch is seconds. Weeks of AT-SPI/snap
  engineering (HI-06 L-effort, sparse Wayland trees, permanent upkeep) to maybe
  drag a non-default Basalt-served profile (I5 confound: aids would be tuned to
  "the F stack as served", not a model) toward what A already does today is a
  negative-expected-value project for one user.
- Keep only the cheap part: the §4 CPU snap sweep on stored F raws (and the same
  on A raws) to price recoverable near-misses, plus HI-17's CPU re-score. Hours,
  no live code. **Decision rule:** if the sweep shows a large recoverable
  near-miss share in **A's** live-relevant misses, build the narrow OCR-text-box
  snap slice (HI-08) as an A improvement. If it only shows F near-misses, do
  nothing — that is the null result that kills the workstream cheaply, which is
  what the measurement is for.
- TODO step 3 wording ("harness-side aids evaluated against ScreenSpot + live
  tasks for F") should be amended to the sweep + "default clicking to A/D"
  outcome, so the step closes instead of spawning a workstream.

---

## 5. Microdecision triage (MD-1..54)

Rule applied: **must-ask-user** only where the choice changes trust, safety,
physical presence, or what the tool may do to the desktop without the user
watching; everything numeric/measurable gets a **sensible default** (set it, log
provenance next to the value per AUDIT-1 F11's remedy, user vetoes during use).
Probes that merely *measure* capability (MD-3/5/8) are sensible-default-approve:
a 10-minute probe commits to nothing.

### Must ask the user (12)

| MD | Decision | Why it needs the user |
|---|---|---|
| MD-7 | HI-03 probe-failure degrade: launch-new vs refuse `type` | Determines whether the tool silently works in the wrong window or refuses to act. |
| MD-19 | HI-09 refusal rules + refuse-count | False refusals of true dones are a trust/UX policy, not a number. |
| MD-20 | Unverified-`done` exit/reporting semantics | What "success" means to the user; exit codes feed downstream habits. |
| MD-21 | Second-model verification call ever allowed | Doubles inference cost/latency per check — explicit user decision or never (compilation's own caution stands). |
| MD-26 | Consent token path/permissions (+ one-vs-two files) | Credential-equivalent file placement is a user safety call. |
| MD-27 | Schedule the supervised consent cycle | Requires the user's physical presence; cannot be defaulted. |
| MD-32 | Focus-mismatch policy: refuse vs warn-and-type | Typing into the wrong app is the scariest failure class; user owns the risk appetite. |
| MD-34 | Prose retry budget + stop wording/exit for action tasks | Decides when the tool gives up speaking and stops — user-visible behaviour. |
| MD-35 | Who declares answer-allowed; CLI default | A misdeclared default silences real actions (or resurrects fake successes). |
| MD-45 | Geometry mismatch: hard-fail vs proceed-with-warning | Hard-fail can block every session under fractional scaling/multi-monitor. |
| MD-53 | F-aid success bar — **only if revived** | Moot under §4's recommendation; ask only alongside a decision to revive F work. |
| MD-54 | F measurement order — **only if revived** | Same: moot if step 3 closes with A/D defaulting. |

### Sensible default — decide, log provenance, move on (the rest)

- **Waits/budgets:** MD-1 (`wait` default 5 s, max 30 s), MD-2 (waits don't count
  toward no-progress; cap 3 consecutive), MD-22 (near-repeat ≤2 grid px,
  non-consecutive ≥3), MD-24 (poll caps: click/type ~2 s, open ~5 s), MD-25
  (send latest frame with "still changing" note), MD-40 (keep latest + initial).
- **Grammar shapes:** MD-4 (UI-TARS point+direction, harness-fixed amount),
  MD-6 (reuse-inside-`open` first; explicit `focus` verb only if reuse proves
  insufficient), MD-10 (prompt-only for HI-04), MD-14/MD-15 (moot with HI-06
  killed; if revived: off by default), MD-17 (crop automatic-only), MD-46 (no
  new pointer verbs in v1).
- **Policies with safe defaults:** MD-11 (exact+alias auto-resolve; fuzzy =
  suggestion in error text, never silent launch), MD-12 (≤5 near-matches; no
  installed-apps prompt list), MD-28 (out-of-range = hard named error, not
  clamp), MD-29 (**flag, don't reject/remap** — analysis §7's variant can't
  corrupt a literal-text case; TODO's "reject" wording loses), MD-30 (no
  recovery heuristics), MD-31 (record dropped-after-`done` lines only), MD-33
  (target app = last resolved `open`), MD-36 (initial frame on when capture
  present), MD-37 (refuse-and-capture a blind first click), MD-39 (strict stays
  headline), MD-43 (suffixes yes; Phase-2 dataclass no), MD-44 (harness-fixed
  exhaustion wording).
- **Measurement knobs:** MD-9 (teach only probe-proven chords), MD-13/MD-16/MD-18
  (caps/radius/crop fraction — set generous-safe values, tune from logs; snap, if
  ever built, always visible in observation), MD-23 (harness-fixed warn text,
  shown in DryRun rows and labelled), MD-38 (CPU re-score first; GPU variant
  only on revival), MD-41/MD-42 (moot unless HI-18's deferred halves revive:
  50% / no downscale without its ScreenSpot gate).
- **Moot by SKIP verdict:** MD-47/MD-48 (HI-24 platform declined), MD-49/MD-50
  (HI-25 skipped), MD-51/MD-52 (HI-26 killed). No user attention needed; do not
  ask.
- **Probes:** MD-3, MD-5, MD-8 — approve by default, timeboxed, report-only.

This reduces the user's actual decision load from 54 to 12 (10 live + 2 dormant),
which is the difference between a gate that unblocks batch 1 this week and one
that re-creates F11's frozen placeholders.

---

## 6. Bottom line for the sequencing question

Batch 1 (ship-first, §2 items 1–8): HI-05, HI-09+HI-15, HI-01, HI-20, HI-16
default, HI-13 bundle, HI-11 slice, HI-10 — nine entries, mostly S, one test
pass. Then TODO step 2: the user drives it live by voice. Let *that* reorder
HI-02/HI-03/HI-12/HI-18. Close TODO step 3 with the CPU sweep + A/D defaulting.
Everything killed in §1 stays killed until a named daily failure revives it —
which, for a personal tool, is the only honest resurrection policy.
