# Harness improvement — final compiled report (HI-01..26, two audits adjudicated)

Date: 2026-12-26. Workstream: FINAL-COMPILER-HI. Inputs: `docs/report-inputs/harness-improvement-compilation.md`
(HARNESS-COMPILE: HI-01..26, MD-1..54, draft ranking §5, F-clicking §4),
`docs/report-inputs/audit-hi-A-engineering.md` (AUDIT-HI-A: engineering/correctness —
SOUND 5 / SOUND-WITH-CHANGES 14 / SPECULATIVE 6 / REJECT 1) and
`docs/report-inputs/audit-hi-B-practicality.md` (AUDIT-HI-B: personal-tool practicality —
SHIP-FIRST 9 / SHIP-LATER 8 / MERGE 5 / SKIP 4). Design only — **no code changed, no GPU used**.
Every number below is taken from those three inputs; nothing is invented here. Where the
auditors disagree, this report adjudicates (§4) instead of listing both.

> Source-integrity note: Audit A's own ranking list is **truncated in its source file**
> (it ends mid-item at "1. Honesty bundle … HI-17 CPU accounting ·…"). Its item 0 (probe
> batch) and the per-HI verdicts + nine ranking-attack points are complete, and this report
> derives Audit A's implied order from those. No ranks beyond that derivation are attributed
> to Audit A.

Charts (in `docs/report-assets/harness-improvement/`): `verdict-matrix.png` (HI × Audit A ×
Audit B), `ranking-comparison.png` (draft §5 vs Audit A tiers vs Audit B, per HI),
`ship-order.png` (consensus waves below).

---

## 1. Executive summary

- **The inventory is honest; the draft order was not.** Both auditors independently attack
  draft §5 the same way: it ranks by failures-prevented-per-evidence and thereby buries the
  measurement prerequisites (observability, frame decoupling, live-grammar accounting,
  structured errors) under builds whose mechanisms are unproven on GNOME Wayland.
- **The systematic engineering fact (Audit A, headline):** there is **no sanctioned
  window-raise or window-enumeration API for a portal client on GNOME Wayland** —
  `_NET_ACTIVE_WINDOW`/wmctrl/xdotool see XWayland clients only, Mutter exposes no
  foreign-toplevel protocol to regular clients, and the RemoteDesktop portal has no
  activation verb. Every entry built on the X11-era predecessor's assumptions (HI-03 raise,
  HI-14 frontmost check, half of HI-06) must be re-derived from that fact. The predecessor
  is evidence of *what* is broken, not that Wayland equivalents exist.
- **Two load-bearing findings neither auditor lets the compilation bury:**
  (1) the unchanged-frame breaker is **dead code today** — `brain.frame_hash` is SHA-256 of
  PNG *file bytes*, static-screen frames through the Screenshot portal are never
  byte-identical (Audit A spot-check: run `20261226T013832` frames f0005/f0006 differ in
  only 18 pixels yet have different hashes; 0 byte-identical consecutive pairs in the whole
  corpus). Only the command-streak half of the breaker works. This undermines the premises
  of HI-10's frame-aware variants and HI-11's "two hashes match" settle as drafted.
  (2) **No guaranteed key/button release**: `Desktop._click/_keys/_type_text` have no
  finally-release; a mid-sequence portal error can leave a button or Super/Alt held.
  Any entry teaching Super/Alt-Tab (HI-04) or drag (HI-23) inherits this (§8).
- **Consensus shape:** a probe batch first (Audit A's #1 — one supervised session that
  kills or validates HI-02/03/04/06/12/14 before any is scheduled), in parallel with a
  small S-sized "batch 1" of portal-independent trust/honesty fixes that need no probe
  answers (Audit B's ship-first core, re-sequenced per Audit A's attacks). Then the
  probe-gated wave. The F-clicking aid workstream is **closed as a build** — route clicks
  to profile A (D fallback) and keep only the cheap CPU snap sweep as falsification (§5).
- **Decision load:** of MD-1..54, **12 must-ask** (Audit B's triage, adopted in §6);
  the rest get sensible defaults, logged with provenance, vetoable in use. Audit A adds one
  decision the register missed: approving new venv dependencies (pyatspi/Pillow are absent),
  which belongs to the probe batch.

## 2. Consensus ship order

Waves, not a single rank list — probe answers legitimately reorder everything after wave 3.
(Chart: `ship-order.png`. Adjudication detail per HI in §4.)

- **Wave 0 — Probe batch, no build (one supervised desktop session, user present).**
  §3. Kills or validates HI-02/03/04/06/12/14. Schedule inside Audit B's "step-2 user test"
  session; it does not block wave 1.
- **Wave 1 — Batch 1 (S-sized, portal-independent; ship before the step-2 user test):**
  1. **HI-05** app-name resolution (exact+alias auto-resolve; fuzzy = suggestions only).
  2. **HI-09(1) + HI-15** trust pair, shipped together: `done_unverified` semantics +
     per-line prose split (a rejected known verb is an error, never synthesised speech).
  3. **HI-01** `wait` — what makes a refused premature `done` recoverable instead of a
     dead-end. Waits **reset**, not feed, the breaker streaks (Audit A's correction).
  4. **HI-20 / HI-16 / HI-17-CPU honesty bundle:** header + terminal trace entries
     (incl. an `error` stop kind), initial-frame decoupling with a `None` sentinel
     (explicit `False` stays legal as the ablation), live-grammar CPU accounting on
     stored raws (strict stays headline).
  5. **HI-13 bundle** (one test pass): HI-13 range-check + error kinds, **HI-21** merged
     in — but as *stream-canonicalised* mapping (size+origin from `Desktop`), not an
     equality assert — **HI-22** merged in as execute-with-flag (never reject/remap),
     **HI-19 phase 1** merged in with suffixes meaning `[posted]`, not `[ok]`-effective.
  6. **HI-11 slice, then HI-10:** per-verb settle caps + skip capture for `say` +
     fold `Live._open`'s 1.5 s sleep into the poll — using Audit A's **thresholded
     downscaled pixel-diff** stability definition from the start (exact-hash polling
     would always hit its cap on this capture path); then HI-10 warn-on-2nd on top of
     the fixed signal. Full stable-poll deferred until the slice proves insufficient.
- **Wave 2 — Retention slice:** **HI-18 retention cap only** (placeholders for evicted
  frames; keep latest + previous per Audit A, not latest + initial). Compaction-to-50%
  and downscale deferred until measured (§7).
- **Wave 3 — Probe-gated wave** (order set by probe outcomes, not by this report):
  **HI-02** scroll (grammar (a) point+direction, harness-fixed amount — Audit A's gdbus
  introspection found `NotifyPointerAxis{,Discrete}` present on this host, so this is
  stronger than a coin-flip); **HI-03 reuse-inside-`open` slice only if** a raise
  mechanism is found per app class (unique match or refuse — never "most-recent"), with
  **HI-04**'s prompt block riding along (Super taught only if the hold-semantics probe
  passes *and* the key-release fix has landed); **HI-12** only if the token-acceptance
  probe is positive for RemoteDesktop; **HI-14 warn-only** (frontmost *app name* in
  observations; refuse only `type` on high-confidence mismatch).
- **Wave 4 — Measured A improvements:** **HI-07** crop second-look (only on
  no-visible-change-after-click or on `look` request — never automatic-every-click;
  grid-extent label mandatory; A/B with click-accuracy scoring before default-on), and
  **HI-08 OCR-box snap for text targets only if** the CPU snap sweep (§5) shows
  recoverable near-misses in **A** (inside-bounds-only snapping, default OFF).
- **Parallel falsification (CPU, hours):** HI-17 CPU slices and the §5 snap sweep on
  stored A+F raws run alongside wave 1 — they price waves 3–4 and close step 3.

## 3. Probe-batch plan (Audit A's #1 — one supervised session, no build)

Purpose: replace four coin-flips with measurements before HI-02/03/04/06/12/14 are
scheduled. Everything in rows 1–4 needs the user present at the desktop; rows 5–6 are
CPU/read-only and can run unattended. **USER-PRESENT** marks steps that stop and wait.

| # | Probe (MD) | What is tested | Pass / kill criterion | USER-PRESENT |
|---|---|---|---|---|
| 1 | Scroll axis (MD-3) | `NotifyPointerAxisDiscrete` live: discrete ticks in Brave (Chromium) vs a GTK app; lines-per-tick; hover side-effects | Ticks honoured with sane amounts → HI-02 verb is S; ignored/wild → prompt-only `Page_Down` idioms, HI-02 becomes prompt text | Yes — watch the screen scroll |
| 2 | Raise per app class (MD-5) | Per class: singleton Chromium/Brave, GApplication, multi-instance, XWayland. Mechanisms: process-handling honesty, AT-SPI active reads, dock-icon click. Question per class: can the *existing* window (not a new one) be foregrounded, and can we tell? | Any class with a reliable, identifiable raise → that class gets the HI-03 reuse slice. None → HI-03 build stays unrankable; honest `could not foreground` reporting only. "Impossible on this session" is an acceptable outcome | Yes |
| 3 | Super / Alt-Tab hold semantics (MD-8) | Portal key events are down/up back-to-back with no dwell: alt+tab tap vs hold-release with 2 and 3+ windows; `super` tap → overview?; dwell time needed; **stuck-modifier recovery** (does a dropped/reordered call leave Super/Alt held?) | Hold semantics work + recovery known → prompt may teach them (with the §8 release fix). Tap swallowed/cycles back → prompt must not claim Super; teach only probe-proven chords (ctrl+tab, ctrl+l, Page_Down…) | Yes |
| 4 | Restore-token acceptance (MD-27) | One supervised consent cycle per portal, **separately**: does a persisted ScreenCast token skip the picker on restart? Does a RemoteDesktop token skip the "Allow Remote Interaction" dialog, or only the source pick? Token↔`app_id` binding (CLI python has no stable desktop id) | RD token skips consent → HI-12 proceeds (two token files, MD-26/27). RD still dialogs → HI-12's benefit is capture-only; drive consent stays per-session, and that is the answer | Yes — clicks the GNOME dialogs |
| 5 | AT-SPI coverage census | Walk the a11y trees of the user's actual apps: calculator, Brave, Firefox, gedit, Settings. Count usable elements per screen | Rich trees → HI-06's census objection falls (still needs the dependency decision, and B's kill stands unless revived per §4). Empty/sparse → HI-06 stays killed with evidence, not opinion | No (CPU/read-only) |
| 6 | Dependency decision | `pyatspi` (and `gi` typelibs) absent from the venv; Pillow absent. Decide: approve adding them (which ones, system typelibs = a sudo-step the user runs) or rule the AT-SPI/OCR entries out of scope | Absent approval, HI-06/HI-08-live/HI-24-OCR stay dep-blocked regardless of census | No — but the *decision* is the user's |

Session rules: timeboxed (Audit B's "one hour" for the HI-03 slice applies to the whole
batch's spirit — this is measurement, not building); report-only (no code lands from probe
results without the wave-3 re-rank); a failed probe is a successful probe if it kills an
entry cheaply.

## 4. Per-HI merged verdicts (adjudicated)

Verdict key — A: **SND** sound · **SWC** sound-with-changes · **SPC** speculative ·
**REJ** reject. B: **SF** ship-first · **SL** ship-later · **MG** merge-into · **SK** skip.
**Merged** is this report's adjudication. Chart: `verdict-matrix.png`.

| HI | A | B | Merged verdict — who wins, why |
|---|---|---|---|
| HI-01 `wait` | SWC | SF | **SHIP (wave 1).** A wins the semantics: waits reset both breaker streaks (draft MD-2's "count, capped" framing inverts — legit loading produces unchanged frames by design, and repeated literal `wait` lines would trip the command streak). B wins the priority: it is what makes HI-09 refusals recoverable. Caps checked against the 600 s wall budget. |
| HI-02 `scroll` | SWC | SL | **PROBE → likely SHIP (wave 3).** A wins on evidence strength: gdbus introspection shows `NotifyPointerAxis{,Discrete}` present on this host — feasibility is narrower than MD-3 implies. Grammar (a) point+direction, harness-fixed amount (both auditors over draft's option (b) raw DX/DY). Hover side-effects reported in the observation. |
| HI-03 foreground existing | SPC | SL | **PROBE-GATED; build unrankable.** A wins outright: the draft misdiagnoses the mechanism — for singleton apps a second launch *does* foreground a window (97.9% frame change in run `20261226T013832`), so process checks cannot distinguish reuse from new-window, and native-Wayland raise likely has no API. B's reuse slice survives only as "if the probe finds a mechanism, in an hour". MD-6 default "most-recent" is rejected by both: unique match or refuse. |
| HI-04 shortcut semantics | SWC/probe | MG→HI-03 | **SPLIT (A's structure, B's packaging).** Prompt block (ctrl+tab = tabs-in-focused-browser, ctrl+l, Page_Down) ships with the HI-03 batch — those chords already deliver (run 2 proves delivery; semantics failed). Super/Alt-Tab taught **only** after the hold-semantics probe **and** the §8 key-release fix. No `switch` verb (both agree). |
| HI-05 app-name resolution | SND | SF | **SHIP FIRST (wave 1, item 1).** Unanimous #1 daily fix (7/7 observed cold `open`s wasted turn 1). Binding constraints from both: exact+alias auto-resolve, fuzzy = suggestions in error text only, launch via `gtk-launch <id>` only (never shell-exec a parsed `Exec=`), report the resolved id (duplicate Brave desktop ids exist on this host). No installed-apps prompt list (MD-12: no). |
| HI-06 SoM/a11y marks | SPC | SK | **KILLED as a build — B wins; census is the only resurrection path.** A shows three unpriced holes (pyatspi/gi absent and no MD covers the dependency; Chromium trees commonly empty without forced a11y; `stale_target` identity undefined across re-reads). B: L-effort, permanent maintenance, benefit almost entirely for F, which §5 retires. The §3 census costs ~nothing inside the probe batch; only a surprisingly rich census reopens discussion, and then A-shaped (role/name/bounds fingerprint, values masked, hard row cap). |
| HI-07 crop second look | SWC | SL | **SHIP-LATER, A-shaped (wave 4).** Most buildable F-aid (pure image op, no a11y) — but A wins the shape: crop only when the post-click frame shows no visible change near the click, or on model request (`look`); automatic-every-click doubles vision tokens on the hottest path, and crop-space coordinate confusion is a known CUA failure needing an accuracy A/B, not assumption. For **A** on small targets (B's framing), measured on live tasks. |
| HI-08 snap/re-rank | SPC live / SND sweep | SL | **SPLIT — both win their half.** Offline CPU snap sweep: do it now (§5) — unanimous. Live snapping: A wins the safety objections (centre-distance snapping teleports intentional between-widget clicks; the visible report arrives *after* the irreversible click). If ever built: inside-bounds-only, unique candidate, default OFF. B wins the trigger: build only if the sweep shows recoverable near-misses in **A**, not just F. |
| HI-09 done-verification | SWC | SF (steps 1–2) | **SHIP steps (1)+(2-mechanical) with HI-15 (wave 1); step (3) predicates stay caller-supplied.** A wins the narrowing: the motivating run-1 case had **no preceding ERROR and did have** an intervening (mid-load, 10%-changed) frame — neither draft rule triggers on it, and the "settled frame showing target state" guard smuggles the predicate problem back in. Ship only: `done_unverified` relabel (contract change — exit non-zero/distinct on action tasks, MD-20) + done-after-unacknowledged-ERROR refusal keyed on structured suffixes, refuse-once-then-accept, with a **refused `done` exempted from the identical-command streak** (else it trips `no_progress` instead of the accept path — an interaction the draft never mentions). No second-model verification (MD-21: no). |
| HI-10 warn-on-2nd-repeat | SWC | SF | **SHIP after the HI-11 hash fix (wave 1, item 6). A wins sequencing, B wins priority.** Both draft and B assume a working frame signal; there isn't one (§8). With a thresholded diff: warn text only (never skip — legitimate idempotent repeats are common), keyed per-line not whole-tuple (H8). Honest framing (A): the warn fires *after* the 2nd harmful action already executed — HI-10 prevents the 3rd+, it does not make repeats safe. |
| HI-11 stable settle | SWC | SF (slice) | **SHIP THE SLICE with A's definition (wave 1, item 6).** B wins scope (per-verb caps + skip-`say` now; full polling deferred), A wins definition: "two consecutive hashes match" as drafted will *always* hit the cap here — stability must be downscale+quantise+changed-fraction < ε (ε is the real MD-24). Fold `Live._open`'s 1.5 s into the poll; budget the extra captures explicitly (live initial-frame wall was capture-dominated, 70 s/6 tasks); skip-`say` must also stop say-only turns feeding frame streaks. Pre-action revalidation (§8) folds in here. |
| HI-12 restore token | SPC | SL | **PROBE DECIDES (wave 3). A wins the expectations:** for RemoteDesktop the benefit is unproven and possibly zero — a persisted token may skip the picker but still show the per-session security consent (the in-code blocker note says exactly this; the draft's "second runs need no dialog" overclaims). Two portals = two tokens/files (MD-26). If it works, the honest security statement is *standing drive-consent for any future freefall process* — a user decision (MD-26/27 are must-ask §6), never a default. |
| HI-13 parser hardening | SND | SF | **SHIP (wave 1, HI-13 bundle).** Both halves of (a) binding: 0–1000 range hard-error + pixel clamp to `[0,w-1]` (grid 1000 maps to pixel `w` otherwise — MD-28). Dropped-after-`done` lines are already in the trace: reduces to counting them in HI-20's terminal entry. Fold in: parser breaks on an *errored* `done` too (`commands.py:87-88` keys on verb, not ok) or HI-15 will be surprised by it. |
| HI-14 focus verification | SPC | SL (warn-only) | **CONVERGED POSITION: warn-only now, refuse narrowly (wave 3).** A flips draft MD-32's default (refuse) → warn-by-default, refuse only `type` (the irreversible case) on high-confidence app mismatch; `press` warns only. B's warn-only-first slice is the shipping form. A's privacy correction adopted: report frontmost **app name only** (never title — titles leak document names/URLs into model context and logs), and only when known. Refusal must prescribe the remedy ("click the target window in-frame, then retry") or it dead-ends while HI-03 has no mechanism. |
| HI-15 prose split | SWC | SF | **SHIP with HI-09(1) (wave 1).** A wins the implementation notes: split must key **per-line** (current `not any(c.ok)` misclassifies mixed replies; prose starting with a verb word will classify as known-verb — acceptable, noted); errored-only turns need explicit prose-budget counting to a visible `stopped="prose_budget"` feeding HI-20; answer-allowed is per-caller (voice describe-screen and evalharness `answer-only` must declare it or become unpassable by design). MD-34/35 are must-ask (§6). |
| HI-16 initial-frame decoupling | SND | SF (default slice) | **SHIP (wave 1 honesty bundle).** A wins the `None`-sentinel correction: draft's "fail loudly if capture set but initial declined" conflates default with ablation intent — `None`+capture ⇒ default-on; explicit `False` must remain legal or the baseline ablation becomes inexpressible. Blind-click guard scoped to live mode only (in DryRun it silently redefines the `click-target` task). |
| HI-17 live-grammar accounting | SND | SL (CPU slice) | **SHIP CPU slice now (wave 1); GPU live-prompt variant KILLED unless F is revived — B wins that half.** A wins the definition discipline: "live-parseable" = exactly the shipped parser accepting the reply as a valid `click`, with multi-line/fenced/multi-click handling specified *before* coding, or the third number becomes a fourth lenient. Strict stays headline (MD-39). |
| HI-18 context/image mgmt | SWC (split) | SL (retention) | **SPLIT — unanimous: retention cap in wave 2; compaction + downscale deferred.** Adjudicated minor: keep-set is **latest + previous** (A), not latest + initial (draft/B) — after turn 20 the initial frame is the least useful evidence, previous gives change evidence. Compaction's 20–50 s re-prefill stalls land inside the 600 s wall budget unmeasured; downscale's ScreenSpot gate is insufficient evidence for in-loop frames (small crops ≠ 2560×1600 live frames) — gate must include live scripted tasks. One kept-frame policy table owns HI-07 crops too. |
| HI-19 structured observations | SWC (P1) / REJ (P2) | MG (P1 only) | **SHIP phase 1 inside the HI-13 bundle; phase 2 REJECTED (both auditors).** A's honesty correction adopted: suffix `[posted]`, not `[ok]` — D-Bus delivery ≠ effect on the intended widget, and the contract must not teach the model to trust unverifiable claims. Identical vocabulary in DryRun/Live/OSWorld with parity tests, or counters key on divergent strings. |
| HI-20 observability | SND | SF | **SHIP (wave 1 honesty bundle).** Unanimous promotion over draft #7 — A: prerequisite for measuring everything else (R2–R4 proved the cost three rounds running); B: the maintainer *is* the user, so provenance is daily-use leverage. A's corrections: terminal entry needs an `error` stop kind (exceptions propagate out of `brain.run` today), and the lazy-dir/session-start tension is resolved by emitting the session record at `brain.run` entry (a hang in portal-open still needs HI-12's consent-waiting trace field). |
| HI-21 coordinate integrity | SWC | MG→HI-13 | **MERGE into HI-13 bundle (B wins packaging), A wins shape.** The draft's `display == stream == PNG` equality assert will false-fail legimately (workspace composite ≠ single stream; fractional scaling; screenshot-path sizes). Correct shape: canonicalise pointer mapping on the **stream** (size+origin already recorded by `Desktop`, currently unused by `Live` — the latent wrong-monitor bug is real in code); assert/report all three sizes + origin + chosen mapping in HI-20's header; hard-fail only when *no consistent mapping exists*. Mismatch policy itself is must-ask MD-45 (§6). |
| HI-22 type-vs-press guard | SWC | MG→HI-13 | **MERGE into HI-13 bundle; MD-29 = execute-with-flag (A wins over the TODO's "reject" wording).** Reject converts a benign observable mistake (typing the literal word "return" in a search box) into a burned inference turn; remap-with-notice silently changes user text — worse than the bug. Flag = execute + `[warning: looks-like-keyname]` suffix feeding HI-09. Evidence is 0-in-corpus: prompt sentence + flag, nothing more (proportionate). |
| HI-23 extended pointer verbs | REJ | SK | **KILLED/PARKED — unanimous.** 0 corpus instances; the compilation itself proposes "none in v1". Re-enter only on an observed task failure. If ever revived: right/double are near-free, drag needs the §8 stuck-button fix first and measured inter-click timing; hover is trivial motion. |
| HI-24 task-success suite | SWC | MG→HI-09 (decline platform) | **PLATFORM DECLINED (B wins); cheap predicates live in HI-09.** A wins the guardrails for what's kept: predicates local and reversible only (no real-world side effects — the user's "connect 30 people" task must never become a regression test); no OCR predicates without a dependency decision; n≈8 dev/held-out splits are statistical theatre — don't pretend. A's "start the paper task-spec design early (S)" is adopted as an optional one-pager, not a workstream. Labelling discipline (OSWorld-through-harness labelled apart) kept. |
| HI-25 thinking sweep + streaming | SWC (split) | SK | **DEFERRED/KILLED in practice (B's outcome, A's conditions recorded).** Measurement half: n=6 × modes yields plumbing smoke, not an effect claim — run only labelled as such, and only if a daily latency complaint appears (0 provider errors in 72 live calls + user runs = no stall evidence; §0: add when something breaks). Streaming: deferred — it rewrites the provider contract for a risk the landed 600 s + retry already bounds; if ever built, the stall breaker must distinguish first-token latency (TTFT 7–10 s, compaction 45 s) from mid-stream stall. |
| HI-26 RSI evolution layer | SPC | SK | **KILLED as a layer (B wins); one paperwork compromise.** Phases 2–4 are unbuildable responsibly until HI-24 exists with a noise floor — at n=6–8 evolution selects on noise, and laptop GPU rounds are too slow to average it out (A). Phase-1 SIM ledger for *every* manual tweak is bureaucratic noise §0 doesn't need (B) — scoped by A to score-moving changes only, that reduces to: **a predicted-vs-observed line in the existing SETUP_LOG entry for changes that move eval scores.** No new ledger, no ladder commitment. Verifier-never-evolves + human-merged-only stay hard rules if ever revisited. |

**Ranking adjudication (draft §5 vs A vs B — chart `ranking-comparison.png`):**
draft HI-20 at #7 and HI-16/17 at #8 are the clearest inversions — both auditors promote
them into wave 1 as prerequisites (a criterion of "prevents no user-visible failure" is wrong
for measurement enablers when every later benefit must be measured). Draft HI-03 at #4 is
demoted by both to probe-gated (observed failure, defeated mechanism). Draft's HI-06/07/08
bundle at #10 is split by both (crop and the CPU sweep dominate SoM on Wayland). Draft
HI-13/21 at #12 and HI-19-phase-1 at #17 are promoted into wave 1 (enablers precede their
consumers; a certain S closing a silent-mis-click class outranks a speculative M).
Draft HI-09+HI-15 at #2 is half-right: the *scorer-honesty* halves belong in wave 1, the
*behaviour* refusal half belongs after HI-01+HI-11 (A's split of draft assumption (a)).
Draft #1 (HI-05) and #3 (HI-01) survive every audit unchanged.

## 5. F-clicking verdict — route to A/D, keep only the CPU snap sweep

**Verdict: B wins, with A's evidence behind it. Close TODO step 3 as a build; route
clicking tasks to profile A (D fallback); keep the CPU snap sweep as the falsification
measurement.** The compilation §4 ranked SoM id-selection #1 for F; both auditors demolish
the premise independently:

- F lenient targeting is **79.7% — worst of five** (A 98.0, D 96.4; n=306, strict F 68.0
  with 57 parse errors vs D 87.3 / A 86.9). Worst-of-five *targeting* contradicts §4's
  "right element, approximate point" hope: a large share of F's misses are wrong-element,
  which snap/id-selection cannot fix, and the format share is HI-17 accounting, not an aid.
  How much is near-miss is currently *unmeasured* — the compilation says so itself.
- The alternative is free: A and D are already served, a profile switch is seconds. Weeks
  of AT-SPI/snap engineering (HI-06: L-effort, sparse Wayland trees, missing dependency,
  permanent upkeep) to maybe drag a non-default, Basalt-served profile (I5 confound: aids
  tuned to "the F stack as served", never "the model") toward what A already does today is
  negative-expected-value for one user. A independently reaches the same practical place:
  live snapping as specified is unsafe, HI-06 is speculative pending a census, and only
  the offline sweep is sound.

**Measurement plan (the part that survives — CPU, hours, no live code, no GPU):**

1. **HI-17 CPU re-score** of stored raws (A and F): live-grammar accounting per the shipped
   parser, splitting each profile's strict gap into format-loss vs targeting-loss per item.
2. **Snap sweep:** re-score stored A+F points against element/OCR boxes per item image —
   how many lenient-misses fall within radius R of the *correct* element? (Radius sweep,
   not one radius.) This prices snap before any live code exists; a null result kills
   HI-08 cheaply for F.
3. **Decision rule (pre-registered):** if the sweep shows a large recoverable near-miss
   share in **A's** misses → build the narrow inside-bounds-only OCR-text-box snap slice
   (HI-08, default OFF) as an A improvement. If it shows only **F** near-misses → do
   nothing; that null result is the measurement working as intended, and TODO step 3
   closes on "default clicking to A/D + sweep done".
4. Explicitly **not** in the plan: SoM ScreenSpot pass (GPU), live F aid A/Bs, MD-53/54 —
   all dormant unless step 3 is deliberately revived (§6). No aid ships globally on
   F-only evidence (both auditors + compilation agree).

## 6. The 12 must-ask microdecisions (user decision list — plain language)

Audit B's triage rule, adopted: **must-ask** only where the choice changes trust, safety,
physical presence, or what the tool may do to the desktop unwatched; everything
numeric/measurable gets a sensible default (set it, log provenance, veto in use).
Probes that merely measure (MD-3/5/8) are default-approved and timeboxed — they are in
§3, not this list. MD-53/54 are dormant: asked only if F work is revived against §5.

| MD | The decision, plainly | Options | Recommendation |
|---|---|---|---|
| MD-7 | If we **can't reliably bring an existing window to the front**, what should `open` do when the app is already running? | (a) Launch new anyway, with a visible "could not foreground — a new window may have opened" note. (b) Refuse to type/press until a window is confirmed focused. | **(a)** — with the note naming what happened. (b) dead-ends every task on native-Wayland apps where the check reads "unknown"; silent launch-new without the note is the run-2 failure and is not on the table. |
| MD-19 | When the model says "done" but the run's own recent commands **errored**, how hard do we push back before accepting it? | Refuse-once-then-accept-unverified (recommended) · refuse twice · accept immediately with the unverified label only. | **Refuse once**, with feedback ("your last commands errored — check or `wait`"), exempt from the repeat streak (Audit A). False refusals of true dones are a trust cost the user owns — hence must-ask. |
| MD-20 | What does an **unverified done** mean at the command line — success exit code or failure? | (a) Exit non-zero / distinct code on action tasks; verified or answer-allowed exits 0. (b) Exit 0, label only. | **(a)** (Audit A's contract fix). (b) trains every downstream habit (scripts, voice) to believe false completions — the exact failure HI-09 exists to kill. Wording of the user-visible summary is part of this decision. |
| MD-21 | May the harness ever spend a **second model call** just to double-check "done"? | (a) Never by default; separate explicit decision required per use. (b) Allowed as a slower, opt-in check. | **(a)** — doubles inference cost/latency on the hottest path for a check that cheap predicates + refusal rules cover first. Revisit only with evidence predicates demonstrably fail. |
| MD-26 | Where do consent **restore tokens** live, and how protected? One file or two (capture vs drive)? | Mirror aistackd: `state/portal-restore-token*`, mode 0600 · other path/permissions. One token vs two (one per portal). | **Two files, 0600, under `state/`**, never logged or committed. A token is credential-equivalent standing consent — placement is the user's safety call. Only matters if the §3 probe says RD tokens work at all. |
| MD-27 | **When** do we spend one supervised session clicking through GNOME's consent dialogs to test token restore (and the rest of the probe batch)? | Schedule it (date) inside the step-2 user test · defer the probe batch. | **Schedule inside the step-2 test session.** It cannot be defaulted — it needs the user's hands on the dialogs — and §3's probes 2–4 all ride the same sitting. |
| MD-32 | If the tool **knows** the wrong app is focused, may it type anyway? | (a) Warn-and-type (print frontmost app in the observation). (b) Refuse `type` on known mismatch; warn-only for `press` navigation keys. (c) Refuse all on mismatch. | **(b)** (Audit A's flip of the draft default; Audit B's warn-only slice is the shipping form of (a) until confidence is high). Text into the wrong app is the irreversible case; navigation keys are recoverable. On "unknown" (common on Wayland): always proceed and say so. |
| MD-34 | When the model **narrates instead of acting** on an action task, how many retries before the tool stops — and how does that stop read/word? | Retry budget 2 (analysis proposal) · 1 · 3; stop = visible `stopped="prose_budget"` + non-zero exit + harness-fixed summary sentence. | **Budget 2, visible non-zero stop.** The current silent exit-0 on prose is the restricted-tools fake-success (runtime-done 6/6 vs verb 1/6). The exact number is the user's — it's when the tool visibly gives up. |
| MD-35 | **Who declares** "this run may answer in words instead of acting" (voice Q&A may; action tasks must not), and what's the `run` CLI default? | Per-caller flag, default action-required on `run`; voice/describe-screen and evalharness `answer-only` declare it explicitly. Alternatives: default answer-allowed; global setting. | **Per-caller flag, action-required default.** A misdeclared default either silences real actions or resurrects fake successes — user-visible behaviour, hence must-ask. |
| MD-45 | If the three screen-size sources **disagree** (display vs stream vs screenshot), hard-fail the session or proceed with a warning? Single-monitor-only v1? | (a) Proceed-with-warning naming the divergent source; hard-fail only when no consistent mapping exists. (b) Hard-fail on any mismatch, propose-original. Plus: v1 scope single-monitor-only vs scaled/multi supported. | **(a), single-monitor v1 stated explicitly** (Audit A's correction: equality hard-fail false-fails legitimately under fractional scaling/multi-monitor and could block every session). The sizes + chosen mapping are always reported in the trace header (HI-20). |
| MD-53 *(dormant)* | **Only if F work is revived:** what improvement bar must harness aids clear before shipping for F? | Pre-registered points bar + McNemar noise rule (compilation §4: lenient targeting toward A/D, or id-selection beating point accuracy outside noise). | Dormant under §5 — ask only alongside a decision to revive F. If revived: bar set *before* measuring, strict stays headline. |
| MD-54 *(dormant)* | **Only if F work is revived:** measurement order? | Stored-raw re-score (CPU) → snap sweep (CPU) → SoM pass (GPU) → live set (GPU+consent), each gated separately. | Dormant under §5. If revived, this order — the cheap falsifications first, each stage gated. |

Plus one decision **Audit A found missing from the register**: approving new venv
dependencies (pyatspi/gi/Pillow, §3 row 6). Treated as part of the probe batch; absent
approval, the AT-SPI/OCR entries stay dep-blocked. Everything else (MD-1/2/4/6/9–18/22–25/
28–31/33/36–44/46) takes the sensible defaults the auditors list, logged with provenance.

## 7. Deferred / killed, with reasons

**Killed (no resurrection without a named daily failure):**
- **HI-06 live SoM/a11y build** — B's kill (§4 above); census is its only resurrection path.
- **HI-23 extended pointer verbs** — 0 corpus instances, pattern-only (both auditors REJECT/SKIP).
- **HI-19 phase 2** (`Observation` dataclass across three executors) — framework-for-one-user; suffixes suffice until they measurably don't.
- **HI-24 as a frozen-suite platform** (task-spec format, predicates library, dev/held-out split) — lab hygiene scaled to one laptop; cheap local predicates inside HI-09 survive.
- **HI-17 GPU live-prompt ScreenSpot variant** — benchmark theatre unless F is revived.
- **HI-26 RSI evolution layer** (phases 2–4, and phase 1 as a separate ledger) — slot-machine on noise at n=6–8; replaced by a predicted-vs-observed line in SETUP_LOG for score-moving changes only.

**Deferred (evidence-gated, in this order of unblocking):**
- **HI-25 both halves** — thinking sweep (smoke-labelled only; run on a daily latency complaint) and streaming/stall timeout (0 provider errors in 72 live calls; the landed 600 s + retry bounds the risk; A’s first-token-vs-mid-stream conditions recorded for any future build).
- **HI-18 compaction-to-50% and downscale** — until the retention cap's measurements show the context wall actually bites (no live run has died there yet) and a live-task gate passes for downscaling.
- **HI-11 full stable-poll** — until the wave-1 slice proves insufficient on live tasks.
- **HI-09 step (3) predicate library** — caller-supplied predicates only, until HI-24-shaped evidence exists.
- **HI-03/HI-14 full builds, HI-12 build, HI-04 Super teaching** — until §3 probe answers exist, plus the §8 key-release fix for HI-04.

## 8. Risks (load-bearing)

1. **No guaranteed key/button release — gates HI-04 (and any future drag).**
   `Desktop._click` (motion→down→up), `_keys` (down…up) and `_type_text` (per-char chords)
   have **no finally-release**. A portal error mid-sequence can leave a mouse button held or
   Super/Alt held in Mutter's virtual keyboard; subsequent `type` silently becomes shortcuts.
   Required companion fix (tiny, safety, before Super is ever taught): guaranteed release
   sequences + release-all on session close/error, tested with a fake portal that fails
   mid-chord. HI-04's probe (§3 row 3) must include stuck-modifier recovery for the same reason.
2. **Exact-hash breaker dead code — undermines HI-10/HI-11 as drafted.**
   `brain.frame_hash` = SHA-256 of PNG file bytes. Audit A's verified spot-checks: run
   `20261226T013832` static frames f0004–f0006 all have distinct hashes (f0005 vs f0006:
   18 differing pixels); the corpus contains **0 byte-identical consecutive pairs**. The
   "3 unchanged-frame turns" breaker therefore essentially never fires through the
   Screenshot portal — only the identical-command half works (it did fire correctly live:
   2/24 eval rows + run 2 at T5). Consequences: HI-11's drafted stability test always
   hits its cap; HI-10/HI-11 benefit estimates extrapolate from a pre-settle-fix era
   (all 10 identical + 3 near repeats are pre-fix; post-fix n=1 clean run) — measure
   repeat-rate before/after instead of assuming. Fix: thresholded downscaled pixel-diff
   (the predecessor's content-digest lesson; here the noise is encoder/clock, ~18 px).
3. **No Wayland window API** (§1) — HI-03/14/06 mechanisms may simply not exist; the probe
   batch (§3) is designed so "impossible on this session" is a cheap, acceptable answer.
4. **Pre-action staleness (missing entry, Audit A).** Coordinates are computed for a frame
   captured seconds earlier (model latency; ~45 s/turn thinking-on); the user, a toast, or
   the app may move things meanwhile. HI-11 fixes post-action staleness only. A cheap
   execution-time guard (re-capture, diff the click neighbourhood, re-observe instead of
   clicking a moved UI) belongs in HI-11/HI-14's shape — without it, HI-08 snapping can snap
   confidently onto a moved UI.
5. **Check-then-act is not atomic.** Focus checks (HI-14), `stale_target` re-reads (HI-06)
   and foregrounding (HI-03) race the user's own hands and the model-latency window; portal
   sessions offer no transaction. Refusals must be advisory unless check-and-act are
   back-to-back inside one executor call — which the merged HI-14 shape (§4) respects.
6. **Duplicate execution precedes any warn.** Brain executes a turn's commands sequentially;
   HI-10's warn-on-2nd fires after the 2nd identical action (double-submit, double-Delete,
   typed twice) already executed. Provider retry on pure inference (HI-25) is safe;
   repeat-execution is not — the compilation's silence on this trade-off is corrected in §4.
7. **Standing consent is a security posture, not a convenience.** If HI-12 works, a
   persisted RemoteDesktop token is drive-consent for any future freefall process. MD-26/27
   (§6) exist precisely so that posture is the user's explicit choice; geometry validation
   + discard-once on invalid token are mandatory mitigations, and the token file is
   credential-equivalent (0600, never logged, never committed).
8. **A11y/element data extends the leak surface.** Element *values* fed to the model carry
   page text and field contents. Any HI-06 revival masks password/text values and caps
   rows hard (far below OSWorld's 10k-token table) — another reason the census (§3 row 5)
   precedes any build discussion.
9. **Measurement-integrity risks carried from the audits:** three-accounting cherry-picking
   (mitigated: strict headline, fixed presentation order); eval comparability breaks when
   defaults change (old rows stay labelled confounded, never rewritten); HI-10's warn text
   changes DryRun scores (label rows that include it); refused-`done` × breaker interaction
   (§4 HI-09) and say-only frame streaks (§4 HI-11) — both fixed by construction in the
   merged shapes, both easy to reintroduce if implemented from the draft text alone.

---

*Inputs: `harness-improvement-compilation.md` · `audit-hi-A-engineering.md` ·
`audit-hi-B-practicality.md` (all in `docs/report-inputs/`). Design only; per AGENTS §0
nothing here is implemented and the §6 decisions are the user's to make.*
