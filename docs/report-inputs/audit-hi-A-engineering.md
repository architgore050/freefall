# AUDIT-HI-A — engineering correctness/safety audit of the harness-improvement compilation

Date: 2026-12-26. Auditor: AUDIT-HI-A (independent; wrote none of the compilation).
Lens: does each proposed shape actually work on GNOME Wayland portals — focus
theft, consent, races, coordinate spaces, stale frames, duplicate actions,
security/privacy, complexity vs payoff. Read-only; no code changed, no GPU.

Sources read: `AGENTS.md` §0/hard rules, `TODO.md` Upcoming plan,
`harness-improvement-compilation.md` (HI-01..26, MD-1..54),
`loop-R4-audit.md`, `harness-failure-report-v2.md`, `research/cua-harness-design.md`,
`brain.py/prompt.py/commands.py/live.py/desktop.py/observe.py/cli.py/evalharness.py`
skimmed for feasibility.

Verdict counts: SOUND 5 · SOUND-WITH-CHANGES 14 · SPECULATIVE 6 · REJECT 1.

## Spot-checks I ran (cheap, decisive for several verdicts)

1. **User runs re-read from traces.** `20261225T235800`: T1 `click 500 546`
   (compilation's summary starts at T2 — minor omission), T2 `open brave`
   fails, T3 `open brave-browser`, T6 `press enter`, T7 premature `done …
   page is loading`. Post-enter frame f0007 changed 10.07% vs f0006 — the
   model *did* receive a mid-load frame and still declared done.
   `20261226T013832`: f0002→f0003 changed **97.87%** — `open brave-browser`
   *did* foreground a Brave window; it was a new window/tab, not the
   pre-existing LinkedIn one. f0004–f0006 (three `ctrl+tab`) changed
   0.08%/0.00%/0.00% — single-tab no-ops. Breaker fired on command streak.
2. **The unchanged-frame breaker is dead code today.** `brain.frame_hash`
   is SHA-256 of PNG *file bytes*. Run-2 frames f0004/f0005/f0006 (static
   screen) all have different md5s, yet f0005 vs f0006 differ in only
   **18 pixels** (4.4e-06). Log-mining found 0 byte-identical consecutive
   pairs in the whole corpus. Exact-hash "stable/unchanged" can essentially
   never fire through the Screenshot portal. This undercuts several
   premises (HI-10 frame-aware variants, HI-11 stable-poll, §0 "breaker
   works as designed" — only its command-streak half does).
3. **Portal scroll exists on this host.** `gdbus introspect` of
   `org.freedesktop.portal.RemoteDesktop` (read-only, no session opened)
   lists `NotifyPointerAxis` and `NotifyPointerAxisDiscrete`. HI-02's
   feasibility question is therefore narrower than MD-3 implies:
   interface present; Mutter honouring discrete ticks still needs a live
   probe, but this is not a coin-flip.
4. **AT-SPI Python bindings are absent.** `pyatspi` missing in both the
   venv and system python; `gi` present system-wide, absent in the venv.
   HI-06/HI-14 need a new dependency (and likely a sudo-step for typelibs)
   — **no MD in the register covers adding a dependency**, which §0
   requires the user to approve. Pillow (needed by HI-07 crop, HI-08 OCR
   boxes) is likewise not necessarily in the venv.
5. **Geometry sources really do diverge in code.** `Desktop` records
   stream `size`+`origin` (`desktop.py:240`) and `_motion` subtracts
   origin, but `Live._pixel` maps using xrandr `display_size()`
   (`cli.py:79-81`, `live.py:22-25`) and never sees origin. Screenshot PNGs
   in both user runs are 2560×1600. On this single monitor origin is
   presumably (0,0) so it works; the split is a latent wrong-monitor bug.
6. **Corpus counts accepted.** Log-mining counts (10 repeats/57 turns,
   5/5 cannot-open, 4/4 unverified done, 7/8 blind) were recomputed exact
   by R4 (0 MATERIAL). Caveat the compilation under-uses: all 10 identical
   + 3 near repeats are *pre-settle-fix* era; the post-fix sample is n=1
   clean run. Benefit estimates for HI-10/HI-11 extrapolate from a
   confounded era split.

**Overall:** the inventory is honest about evidence tiers and mostly
right about *what* is broken. Its systematic engineering weakness is
treating the X11-era predecessor (wmctrl/`_NET_ACTIVE_WINDOW`/AT-SPI
tables) as evidence that Wayland equivalents exist. On GNOME Wayland
there is **no sanctioned window-raise or window-enumeration API** for a
portal client: `_NET_ACTIVE_WINDOW`/wmctrl/xdotool see XWayland clients
only, Mutter exposes no foreign-toplevel protocol to regular clients,
and the RemoteDesktop portal has no activation verb. Every entry that
needs "find/foreground/frontmost window" (HI-03, HI-14, half of HI-06)
must be re-derived from that fact, not from the predecessor.

## Cross-cutting races the compilation does not name

- **Pre-action staleness (missing entry).** Timeline per turn: capture →
  model inference (seconds; 45 s/turn thinking-on) → execute. Coordinates
  are computed for a frame that is seconds old at execution time; the
  user, a toast, or the app itself may have moved things meanwhile.
  HI-11 fixes *post*-action staleness only. A cheap execution-time guard
  (re-capture, threshold-diff the click neighbourhood, re-observe instead
  of clicking if it moved) belongs in HI-11/HI-14's shape. Without it,
  HI-08 snapping can snap confidently onto a moved UI.
- **Check-then-act is not atomic.** HI-14's focus check, HI-06's
  `stale_target` re-read, and HI-03's foreground all race the user's own
  hands and the model-latency window above. Portal sessions offer no
  transaction. Refusals must therefore be *advisory* unless the check and
  the act are back-to-back with no inference in between (they are, within
  one executor call — that part is fine; what is not fine is assuming the
  check describes the window the user is typing in 5 s later).
- **Stuck inputs on partial failure.** `Desktop._click` (motion→down→up),
  `_keys` (down…up), `_type_text` (per-char chords) have no finally-release.
  A `PortalError` mid-sequence can leave a button held or Super/Alt held
  in Mutter's virtual keyboard; subsequent `type` then becomes shortcuts.
  Any entry that teaches Super/Alt-Tab (HI-04) or drag (HI-23) inherits
  this. Required companion fix (tiny, safety): guaranteed release
  sequences + release-all on session close/error, tested with a fake
  portal that fails mid-chord.
- **Duplicate execution is already paid before any warn.** Brain executes
  a turn's commands sequentially; HI-10's warn-on-2nd fires *after* the
  2nd identical action executed (double-submit, double-click Delete,
  typed twice). Provider retry (HI-25) is safe (pure inference), but
  repeat-execution is not. The compilation never states this trade-off.

## Per-HI verdicts

### HI-01 `wait` — SOUND-WITH-CHANGES
Shape works (executor sleep + capture; DryRun must no-op the sleep or
evals crawl; OSWorld WAIT already exists). Required changes: (a) `wait`
turns must **reset**, not feed, both breaker streaks — MD-2's framing
("count toward streak, capped") is backwards: waiting during a legit
load produces unchanged frames by design, and 3 waits → false
`no_progress` (with today's dead frame-hash it fires on cmd-streak only if
the model repeats the literal `wait` line — it will). (b) Cap per call
and per run (MD-1) must account for the 600 s wall budget, checked only
at turn start. (c) Note each `wait` costs a full model turn of latency;
settling inside the executor (HI-11) is the cheaper mechanism for short
repaints — `wait` is for page-load scale. Do not build both blind.

### HI-02 `scroll` — SOUND-WITH-CHANGES
Interface confirmed present on this host (spot-check 3), so this is
stronger than the compilation states. Required: discrete-axis semantics
probe (lines-per-tick varies wildly; Chromium vs GTK), grammar (a)
point+direction preferred — (b) raw DX/DY invites unbounded amounts.
Hover side-effects (motion to point can trigger tooltips/menus) and
wrong-pane scrolling are real; report the hovered point in the
observation. Amount must be harness-fixed per call with a max (MD-4);
model-supplied amounts are an unbounded-scroll footgun. Effort S if
Mutter honours discrete axis, else prompt-only Page_Down idioms.

### HI-03 foreground-existing-window — SPECULATIVE
Problem is real (run 2) but the compilation misdiagnoses the mechanism:
for singleton apps (Brave/Chromium, GApplication apps) a second
`Popen`/gtk-launch is handed off and a **new window foregrounds**
(97.9% frame change) — process-existence checks therefore cannot
distinguish "already running" from "new window created", and
`pgrep`-based reuse would report success while foregrounding the wrong
window. For native Wayland windows there is no sanctioned raise API
(see header). What *is* buildable: (i) honest reporting — detect
already-running, say so, and say a new window may have opened; (ii) a
visible-window click path (the model clicks the window in the frame it
can see). The `focus APP|TITLE` verb as specified needs a mechanism
that likely does not exist; MD-5's probe must be per-app-class
(singleton Chromium / GApplication / multi-instance / XWayland) and
include AT-SPI active-window reads and dock-icon clicking, with
"impossible on this session" as an acceptable, likely outcome for some
classes. MD-6 default "most-recent match" is dangerous — wrong-window
focus is worse than launch-new (compilation says this, then leaves it
as an open default); require unique match or refuse. Focus-theft:
raising a window mid-session steals the user's keyboard focus; within a
consented drive session that is accepted, but it must be *reported*,
never silent. Do the probe (cheap kill); do not schedule the build.

### HI-04 shortcut semantics — SOUND-WITH-CHANGES (prompt part) / probe-gated (Super)
Teaching `ctrl+tab` = tabs-in-focused-browser, `ctrl+l`, Page_Down etc.
is prompt-only and safe — those chords already work via existing
`press` (run 2 proves delivery; semantics were the failure). But:
`super` (0xFFEB, already in `desktop.py` KEYSYMS) and `alt+tab` are
**hold/release-semantics** keys, not taps. Current `key_events` emits
down/up back-to-back with no dwell; GNOME's switcher commits on Alt
release and a tap may cycle to MRU-and-back or be swallowed; Super
overview toggles on release of an *unmodified* Super press — a dropped
or reordered D-Bus call risks a stuck Super (see cross-cutting).
MD-8's probe must test: repeated alt+tab with 2 and 3+ windows,
super tap → overview?, stuck-modifier recovery, and dwell-time needs.
Until it passes, the prompt must not teach Super (compilation agrees —
hold it to that). MD-10: no `switch` verb needed; HI-03's problem is
window identity, not chord vocabulary.

### HI-05 app-name resolution — SOUND
Highest-certainty entry; evidence verified (5/5 calculator + 2/2 brave;
user traces re-read). Shape is correct provided: exact+alias matches
auto-resolve, fuzzy matches are suggestions only (compilation's own
mitigation — make it binding); resolution launches via `gtk-launch <id>`
only, never by shell-exec'ing a parsed `Exec=` line (quote/field-code
injection); duplicate desktop ids are real on this host
(`brave-browser.desktop` and `com.brave.Browser.desktop`, both "Brave
Web Browser") — report the resolved id so the model learns which.
MD-12 prompt-listing of installed apps: **no** (per-turn token tax,
compilation agrees). Alias table tiny; MD-11 user-owned.

### HI-06 SoM / a11y grounding aids — SPECULATIVE
Three unpriced feasibility holes. (1) Dependency: pyatspi/gi absent from
the venv (spot-check 4) — new-dep approval missing from MD register.
(2) Coverage: Chromium/Brave a11y trees are commonly empty unless
accessibility is forced (`--force-renderer-accessibility` or AT-SPI
client connection); Electron apps sparse; the predecessor itself logged
`elements: 0` on full-screen scopes. On *this* desktop the table may
usually be empty, making the whole entry a sometimes-feature with a
per-turn token tax. (3) `stale_target` identity is undefined: AT-SPI
object references are not stable ids across re-reads, and a table
captured seconds (model latency) before `click #N` executes can index
a different widget. Re-read must key on (role, name, bounds-fingerprint)
and fail closed — specified nowhere. Marks drawn at 2560×1600 then
vision-downscaled may be illegible for small targets (OSWorld's SoM
works on 1920×1080 VM frames with far fewer elements). Privacy: element
*values* fed to the model extend the injection/leak surface (page text,
field contents) — mask password/text values, cap rows hard (MD-13 far
below OSWorld's 10k). Required before any build: an AT-SPI coverage
census over the user's actual apps (calculator, Brave, Firefox, gedit,
Settings) — CPU-cheap, decides whether this entry exists at all.

### HI-07 crop-zoom second look — SOUND-WITH-CHANGES
Pure image op, portal-independent — the most buildable F-aid. Risks the
compilation understates: (a) **coordinate-system confusion** — the model
is told "click on the 0–1000 grid of the screenshot"; sending a second,
upscaled, differently-extented screenshot invites clicks in crop-space,
a well-known CUA failure. Extent labelling is necessary, not proven
sufficient; this needs an A/B with click-accuracy scoring, not
assumption. (b) Automatic-every-click doubles vision tokens on the
hottest path and interacts with HI-18. Required shape: crop only when
the post-click frame shows *no visible change near the click* (cheap
diff the harness already nearly computes) or on model request (`look`,
MD-17 — prefer requestable over automatic); grid-extent label mandatory;
measure before default-on.

### HI-08 snap-to-element — SPECULATIVE (live) / SOUND (offline sweep only)
The CPU snap sweep on stored raws (§4) is excellent cheap measurement —
do that. Live snapping as specified is unsafe: point→nearest-centre
within radius teleports intentional between-widget clicks (desktop,
canvas, gaps) onto unrelated targets, and the damage (clicked Delete
instead of Cancel) happens *before* the visible snap report the next
turn. "Visible" is not a mitigation for an irreversible click. If ever
shipped: snap only when the point lies *inside* an element's bounds
(expanded by a small margin) with a unique nearest candidate, never
centre-distance alone; default OFF (MD-18's open default must resolve
to off pending A/B); canvas/no-boxes degrade to raw (compilation
agrees). Depends on HI-06 boxes existing (see census above).

### HI-09 done-verification — SOUND-WITH-CHANGES
Step (1) relabel `done_unverified` is sound and overdue — but it is a
contract change: `BrainResult.done`, CLI exit code (`cli.py:136-140`
returns 0 on `done`), voice loop, and evalharness runtime-done metrics
all consume it. MD-20 must be: unverified done on an action task exits
non-zero/distinct; verified or answer-allowed exits 0. Step (2) cheap
refusals are weaker than stated: the motivating run-1 case had **no
preceding executor ERROR** and *did* have an intervening frame (mid-load,
10% changed) — neither proposed rule triggers on it. The
loading-guard rule as written ("without a settled frame showing the
target state") smuggles the predicate problem back in. Ship only the
mechanical rule (done-after-ERROR-unacknowledged, keyed on structured
HI-19 suffixes), refuse-once-then-accept, and **exempt a refused done
from the identical-command streak** or the model re-sending `done`
trips `no_progress` instead of the intended accept-unverified path —
an interaction the compilation never mentions. Step (3) predicates:
fine as caller-supplied checks (HI-24), not a harness guessing game.
MD-21 agree: no second-model verification by default.

### HI-10 warn-on-2nd-repeat — SOUND-WITH-CHANGES
Direction right, effort S, but three corrections. (a) **Fix the frame
hash first** (spot-check 2): near/non-consecutive counting and any
frame-aware variant built on exact PNG hashes inherit a dead signal.
Use thresholded downscaled pixel-diff (the predecessor's content-digest
lesson applies to *its* ring buffer; here the failure is encoder/clock
noise — 18px on a static screen). (b) Warn fires after the 2nd harmful
action already executed (cross-cutting); state that honestly — HI-10
prevents the 3rd+, it does not make repeats safe. (c) Legitimate repeats
are common (calculator `=` collapse — frame unchanged *because* the
action was idempotent; double-clicks; paging): warn text only, never
skip, is the right constraint — keep it binding. Mixed-turn keying
(H8): key the streak on the ok-command *multiset per verb-position*
or simply on any single repeated line; whole-tuple equality is the
known hole. Also `say`-only turns currently capture identical frames
and would feed the frame streak — fixed only if HI-11's skip-say lands
first. Sequence: HI-11 hash/skip → HI-10.

### HI-11 stable settle — SOUND-WITH-CHANGES
Needed, but "two consecutive hashes match" as specified will
*always* hit the cap on this capture path (spot-check 2: static frames
never hash-equal; clock/cursor/encoder noise). Required definition:
downscale to ~1/16, quantise, threshold changed-fraction < ε (ε is the
real MD-24 decision, not poll interval). Animated screens (video,
blinking cursor, spinner) then correctly report "still changing".
Other required changes: skip capture for `say` (and don't let say-only
turns feed frame streaks); fold `Live._open`'s fixed 1.5 s sleep into
the poll (today open pays 1.5 s + 0.5 s settle + capture serially);
polling costs +1 Screenshot call per action worst-case — live-eval
initial-frame wall was capture-dominated (70 s/6 tasks), so budget the
extra captures explicitly and consider reusing the *mandatory*
post-action capture as poll frame 1. Add the pre-action revalidation
from cross-cutting races here. The era evidence (pre/post settle-fix)
is n=1 post-fix — measure repeat-rate before/after instead of assuming.

### HI-12 restore token — SPECULATIVE
Shape (0600 token, validate geometry, discard-once) is right for
ScreenCast capture. For RemoteDesktop the benefit is unproven and
possibly zero: GNOME's "Allow Remote Interaction" consent is a
per-session security dialog; a persisted token may skip the *picker*
but still show consent (the in-code blocker note in `desktop.py`
says exactly this, and the compilation's "second runs need no dialog"
overclaims it). Token binding to portal `app_id` is another unprobed
variable (CLI-invoked python has no stable desktop id). Security model
must be stated plainly if it works: a persisted token is standing
drive-consent for any future freefall process — that is a user
decision, not a default. MD-26: two scopes (ScreenCast, RemoteDesktop)
= two tokens/files, not one. Verdict hinges entirely on the one
supervised cycle (MD-27) — schedule it inside the probe batch below;
build nothing before.

### HI-13 parser hardening — SOUND
Range-check, error kinds, dropped-after-done recording: all correct,
all S. Two refinements: (a) grid 1000 maps to pixel `w` (out of bounds)
under `round(x/1000*w)` — range check 0–1000 *plus* pixel clamp to
`[0,w-1]` (compilation's (a) says this; make both halves binding, and
MD-28 = hard-error above 1000, clamp only the 1000-edge pixel).
(b) Dropped-after-`done` lines are *already* in the trace (raw reply is
recorded verbatim) — (d) reduces to counting them in the terminal
entry (HI-20), not new recording. Note current parser breaks on an
*errored* `done` too (`commands.py:87-88` keys on verb, not ok) — fold
that into the hardening or it will surprise HI-15. MD-29: see HI-22.

### HI-14 focus verification — SPECULATIVE
The failure class is real (predecessor typed into VS Code) and
"known-mismatch-only refuse, unknown-warn" is the right *policy shape*.
But on native Wayland the check itself will mostly read `unknown`:
no frontmost-window API (header), AT-SPI focus ancestry only where
a11y exists (HI-06 census), XWayland properties blind to native
clients (Brave on Wayland invisible). Title matching is brittle
(tab titles change per navigation). Worse, refusal without remedy is
a dead-end while HI-03 has no mechanism: the model is told
`wrong-focus` and given no legal move except clicking the right window
in-frame — which is actually a viable remedy and should be the
prescribed one ("click the target window, then retry"). Printing the
frontmost *title* every observation leaks document names/URLs/subjects
into model context and 0600 logs; report app-name only, and only when
known. MD-32 refuse-default: flip it — warn-by-default, refuse only
for `type` (text into wrong app is the irreversible case) on
high-confidence app mismatch; `press` navigation keys warn only.
MD-33 last-`open` target goes stale in multi-app tasks; treat target
as advisory after any successful click elsewhere.

### HI-15 prose-as-answer split — SOUND-WITH-CHANGES
Correct diagnosis, verified live (restricted 6/6 runtime-done vs 1/6
verb; mock `say click 200 200`). Implementation notes the compilation
misses: (a) brain's answer check is `not any(c.ok)` over the whole
reply — a mixed reply (good `open` + prose) takes the execute path and
prose lines become error observations; the split must key per-line
(known-verb-errored ⇒ error observation, never synthesised `say`),
which the current `Command.verb` (first token, lowercased) supports —
but prose *starting* with a verb word ("Click the blue button…") will
classify as known-verb; acceptable, note it. (b) Errored-only turns
currently fall through to execute-loop with empty cmd_key resetting
streaks; the prose-budget path must count explicitly and terminate
`stopped="prose_budget"` feeding HI-20, non-zero exit (MD-34/35).
(c) Answer-allowed default: action-required for `run`, but the voice
describe-screen path depends on prose answers — the flag must be
per-caller with voice/Q&A declaring it, and evalharness `answer-only`
task must declare it too or that task becomes unpassable by design.
(d) Ship with HI-09(1): both change what `done` means; splitting them
across releases leaves a window where scorer and runtime disagree
differently. Effort S–M realistic.

### HI-16 initial-frame decoupling — SOUND
Evidence exact (evalharness `capture if ablation.initial_frame`, one
callable for initial+per-action; library default False while CLI passes
True). One design correction: "fail loudly if capture set but initial
declined" (MD-36) conflates *default* with *explicit ablation intent*.
Use a `None` sentinel: `initial_frame=None` + capture ⇒ default-on;
explicit `False` is the ablation and must remain legal or baseline
ablation becomes inexpressible. Blind-click guard (MD-37): scope to
live mode only — in DryRun evals a refuse-first-click guard changes
the `click-target` task's expected verb sequence and silently
redefines the benchmark. Old rows stay labelled confounded (agree).

### HI-17 live-grammar accounting — SOUND
CPU-cheap on stored raws (verified: R4 recomputed strict/lenient from
them). Define "live-parseable" precisely before coding: exactly the
shipped parser accepting the reply as a valid `click` — specify
multi-line/fenced/multi-click handling (first ok click? any ok click?
exactly-one?) or the third number becomes a fourth lenient.
Strict stays headline (MD-39 agree). The GPU live-prompt variant
measures prompt+grammar+model jointly and is *not* comparable to bench
numbers — if run, label as its own instrument (compilation agrees);
sequence it last (MD-38 order: CPU accounting → snap sweep → anything
GPU).

### HI-18 context/image management — SOUND-WITH-CHANGES (split it)
Retention cap (placeholders for evicted frames) is S and sound — but
"latest + initial exempt" (MD-40) is the wrong keep-set for long
tasks: the initial frame is the *least* useful frame after turn 20;
latest + previous (for change evidence) serves the loop better.
Compaction-to-50% is M–L with a 20–50 s re-prefill stall that lands
inside the 600 s product wall budget and breaks prefix cache on every
OpenAI-style full-history resend — defer until retention-cap
measurements show it's needed (bare-bones §0). Downscale gate:
ScreenSpot A/B is *insufficient* evidence for in-loop downscaling —
ScreenSpot frames are already small crops; a 2560×1600→960×540 live
frame loses exactly the small targets HI-07 worries about. Gate must
include live scripted tasks. Also interacts with HI-07 crops: one
kept-frame policy table (compilation says this — enforce it).

### HI-19 structured observations — SOUND-WITH-CHANGES (phase 1)
Suffixes are S and unblock HI-09(2)/HI-10/HI-14 counting — but honesty:
`Live` returns `clicked …` unconditionally after the portal call
returns; D-Bus delivery ≠ effect on the intended widget. Suffix must
mean `[posted]`, not `[ok]-effective`, or the contract teaches the
model to trust claims the harness cannot verify (§0 honest status).
Vocabulary must be implemented identically in DryRun/Live/OSWorld
executors with parity tests, or counters key on divergent strings.
Phase 2 `Observation` dataclass: **reject for now** — touches the
`Executor` protocol everywhere (`brain`, `voice`, evalharness,
recording) for benefit suffixes already provide; revisit only if
suffix parsing actually breaks. (Counts as part of HI-19 verdict.)

### HI-20 observability completion — SOUND
Zero-risk, additive, S. Two corrections: (a) terminal entry in
`finally` must include an `error` stop kind (exceptions propagate out
of `brain.run` today — provider/portal errors — and a finally that
only knows the enumerated stops would mislabel them); result state at
finally-time must be read, not assumed. (b) Lazy ModelLog dir +
session-start line are in tension: writing the session-start line
eagerly recreates the dir at start (fine — the disease was *empty*
dirs from pre-first-call crashes, e.g. consent hangs in
`Desktop.open()` which happens before `brain.run`); emit the
session-start record at `brain.run` entry, accept that a hang in
portal-open still leaves an empty dir (record consent-waiting state
there instead — HI-12's trace field). Header task text: traces are
local artifacts like existing reply records; keep posture unchanged,
note it. MD-44 harness-fixed exhaustion wording: agree.
**Ranked far too low by the compilation (see ranking attack).**

### HI-21 coordinate integrity — SOUND-WITH-CHANGES
Real latent bug (spot-check 5), wrong proposed assert. `display ==
stream == PNG` equality **will** false-fail legitimately: Screenshot
portal returns the whole workspace composite (multi-monitor ≠ single
stream), fractional scaling makes xrandr logical size ≠ stream device
pixels, and PNG size follows the screenshot path. Required shape:
canonicalise pointer mapping on the **stream** (size+origin from
`Desktop`, already recorded, currently unused by `Live`); assert/report
all three sizes + origin + chosen mapping in the HI-20 header;
hard-fail only when no consistent mapping exists (origin beyond
display, PNG aspect ≠ stream aspect) — mismatch-with-warning otherwise.
MD-45's "hard-fail (propose)" default is wrong for scaled/multi-monitor
sessions; single-monitor-only v1 must be an explicit user scope
decision, not a silent consequence of the assert. Test: synthetic
origin≠(0,0) + scaled PNG fixtures with a fake portal.

### HI-22 type-vs-press guard — SOUND-WITH-CHANGES
Prompt sentence: ship it (2 lines, predecessor-proven). Parser side:
MD-29 must resolve to **execute-with-flag**, not reject and not remap.
Reject breaks legitimate literal typing ("return" in a search box —
compilation notes this, then leaves TODO's "reject" wording as a
co-equal option; it is not: reject converts a benign, observable
mistake into a burned inference turn, and remap-with-notice silently
changes user text — the one outcome worse than the bug). Flag =
execute + suffix `[warning: looks-like-keyname]` (HI-19) so HI-09 can
refuse a following `done` cheaply. Evidence is 0-in-corpus; keep the
entry's size proportionate (prompt + flag, nothing more).

### HI-23 extended pointer verbs — REJECT (parked, correctly)
0 corpus instances; compilation itself proposes "none in v1". Agree
and go one step: an inventory entry with an effort estimate invites
building it. Engineering notes for when a task earns it: right/double
are nearly free (`Desktop.click` already takes `button`; double =
timed pair — but app-level double-click recognition over portal
round-trips needs measured inter-click timing); drag is the expensive
MECHANISM (down→settle→motion-steps→up, focus can change mid-drag,
needs the stuck-button finally from cross-cutting first); hover is
trivial motion-only. Re-enter only on an observed task failure.

### HI-24 independent task-success suite — SOUND-WITH-CHANGES
Right structural need; L effort honest. Corrections: (a) predicates
must be *local and reversible* — no suite task may perform real-world
side effects (the user's LinkedIn "connect 30 people" task is exactly
what must never become a regression test); sandbox tasks only
(calculator state, file written, gedit buffer). (b) Frame-region
OCR predicates need an OCR dependency that doesn't exist in the stack
— new-dep decision (cf. HI-06) or scope predicates to
process/window/file/exit-code first. (c) Dev/held-out split at n≈8 is
statistical theatre; freeze v1, label n everywhere, don't pretend a
held-out of 3 measures generalisation. (d) Live-desktop determinism:
provider temp 0.2 (live) vs greedy (bench) — record regime per row
(hi-25's flag discipline) or suite deltas are uninterpretable.
(e) OSWorld-through-harness labelling discipline in the compilation is
correct; keep. Start the *paper* task-spec design early (S), build
runner late — compilation says this; its rank (#15) buries the design
start.

### HI-25 thinking sweep + streaming timeout — SOUND-WITH-CHANGES (split)
Measurement half sound: DryRun thinking sweep is minutes of GPU, prices
the F2 hazard (omitted kwarg → template xhigh; note `provider.chat`
defaults `thinking="off"` explicitly, so the hazard is only for
callers bypassing provider — narrower than stated). But n=6 tasks ×
modes yields pricing/plumbing smoke, not an effect claim — label it
so. Streaming half: **defer**. 0 provider errors in 72 live calls +
user runs gives no stall evidence (§0: add when something breaks);
streaming rewrites the provider contract, model-log assembly, and
retry semantics (partial-stream retry = duplicate inference cost,
partial text must never reach the parser). If ever built, MD-50's
no-token stall must distinguish first-token latency (growth TTFT
7–10 s, compaction 45 s, cold load ≫) from mid-stream stall, or it
false-fires on exactly the slow turns it protects.

### HI-26 RSI evolution layer — SPECULATIVE
Phase 1 (SIM ledger) as *documentation practice for prompt/config
changes only* is cheap and sound-with-changes: ledger entries for
every manual tweak (bugfix or not) become bureaucratic noise §0
doesn't need; scope it to changes that move eval scores. Phases 2–4:
not buildable responsibly until HI-24 exists with a noise floor —
at n=6–8, evolution rounds select on noise, and laptop GPU rounds are
too slow to average it out. The compilation's phasing already says
this; the risk is only that "Phase 1 now" reads as commitment to the
ladder. It isn't. Human-merged-only promotion preserves §0; keep
verifier-never-evolves as a hard rule if ever revisited.

## Attack on the DRAFT ranking (§5)

The draft ranks by "failures prevented per evidence" and thereby
systematically buries prerequisites and promotes builds whose
mechanisms are unproven. Specific inversions:

1. **#7 HI-20 and #8 HI-16/HI-17 are prerequisites, ranked as
   afterthoughts.** "Prevents no user-visible failure directly" is the
   wrong criterion for observability/decoupling when every subsequent
   item's benefit must be *measured* (and R2–R4 just proved, three
   rounds running, what missing provenance costs). HI-11/HI-10 at
   #5/#6 cannot even be evaluated until HI-16's confound is removed
   and the dead frame-hash (HI-11) is fixed. Measurement-honesty items
   (HI-20, HI-16, HI-17-CPU, HI-15, HI-09-step1, HI-19-phase1) are one
   S-sized bundle and go first, together.
2. **#4 HI-03 is a probe masquerading as a build.** Ranked above scroll
   (#9) because run-2 is "observed failure" — but the observed failure's
   mechanism (singleton new-window handoff) defeats the proposed fix,
   and the native-Wayland raise API likely doesn't exist. Rank the
   *probe* high (it is cheap and kills/validates four entries at once:
   MD-3/5/8/27 + AT-SPI census, one supervised session); rank the build
   after its outcome, i.e. currently unrankable.
3. **#2 HI-09+HI-15 before #5 HI-11 — half right.** The draft's own
   attack question (a) is well-aimed: stale frames → repeats → false
   done is the causal chain, so refuse-done without wait/settle
   dead-ends (draft admits this for HI-01, not for HI-11). Resolution:
   HI-15 + HI-09(1) are *scorer honesty* → bundle #1 above. HI-09(2)
   refusal rules are *behaviour* → after HI-01+HI-11. The draft bundles
   them at one rank and gets both halves' sequencing wrong.
4. **#12 HI-13+HI-21 buried.** Range-check + geometry canonicalisation
   are S-effort safety (wrong-monitor clicks can hit destructive UI;
   the predecessor's half-coordinate incident is in evidence). There
   is no leverage argument for putting a speculative M (HI-03) above a
   certain S that closes a silent-mis-click class. Bundle with #1.
5. **#17 HI-19 phase 1 is an enabler ranked after its consumers.**
   HI-09(2), HI-10 counting, HI-14 refusal all key on structured
   errors. Enablers precede consumers; phase 1 belongs in bundle #1,
   phase 2 stays rejected.
6. **#13 HI-18 unsplit.** Retention cap is S and becomes load-bearing
   the moment HI-01/02/03 enable longer tasks (draft concedes the
   growth); compaction/downscale are M–L and unproven. Split ranks:
   retention early, compaction deferred-until-measured.
7. **#14 HI-12 friction vs gating.** For TODO Upcoming step 2 (user
   tests the tool themselves) per-run double dialogs are the top daily
   cost — but only the probe batch can say if tokens help RD at all.
   Rank = probe-batch member, opportunistically scheduled, not #14
   of a build list.
8. **#10 HI-06/07/08 bundled equal.** §5(d)'s self-attack is correct:
   on Wayland, crop (HI-07, no a11y dependency) and the offline snap
   sweep (HI-08-CPU) dominate SoM (HI-06, missing dependency + likely
   sparse trees). Sequence inside the bundle: census/sweep → crop A/B
   → SoM only if census says trees exist.
9. **#11 HI-14+HI-04 safety pair** — both probe-gated; the prompt-only
   half of HI-04 (ctrl+tab semantics) is S and safe today, the
   Super-teaching half is unbuildable until MD-8 passes and the
   stuck-modifier fix lands. Split, as with HI-09.

## My ranking (engineering lens)

0. **Probe batch** (no build; one supervised desktop session):
   MD-3 scroll-axis live test · MD-5 raise mechanisms per app class ·
   MD-8 Super/Alt-Tab hold semantics + stuck-modifier check · MD-27
   restore-token acceptance (RD and ScreenCast separately) · AT-SPI
   coverage census (calculator/Brave/Firefox/gedit/Settings) ·
   Pillow/pyatspi venv dependency decision. Kills or validates
   HI-02/03/04/06/12/14 before any of them is scheduled.
1. **Honesty bundle (S):** HI-20 (+error stop kind) · HI-16 (None-
   sentinel decoupling) · HI-17 CPU accounting ·
...[truncated 1109 chars]