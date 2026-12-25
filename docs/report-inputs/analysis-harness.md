# Analyst memo — HARNESS-level failure modes (Freefall brain, not raw model)

Role: ANALYST-HARNESS, fresh-context, read-only analysis (CPU-only log mining; no GPU use).
Date: 2026-12-25.

## Corpus and method (a required disclosure)

`docs/report-inputs/log-mining.md` was **not present** when this analysis started, so I mined
the logs myself, CPU-only, exactly as instructed. (It appeared from the eval-runner/log-mining
workstream while this memo was being drafted; its counts agree with the independent recount
below — 10 identical consecutive repeats, 3 near repeats, 5 non-consecutive repeated click
lines, 4 prose turns, 4 parse errors, 3 budget-exhausted runs, verb totals click 33 / open 13
/ done 4 / type 2 / press 1 / say 1 — which I take as cross-validation of both.)

- `~/projects/ai-stack/apps/freefall/runs/*.jsonl` (brain traces, excl. evalharness): **10 runs, 57 model turns**,
  2026-12-23 19:16 → 2026-12-24 00:23. 2 dry-run, 8 live.
- `~/projects/ai-stack/logs/model-io/*/requests.jsonl` (AGENTS §2b ground truth): 8 run dirs, **5 with
  requests = 21 model calls**, 3 empty dirs. All replies were re-parsed with the real
  `freefall.commands.parse` and cross-checked against the trace observations; frames were
  hash-compared and spot-read.
- Mock ablation rows: `runs/evalharness-mock-20261224.jsonl/.md` (6 tasks × 4 ablations).
- Code as read: `brain.py, prompt.py, commands.py, live.py, observe.py, desktop.py,
  provider.py, model_log.py` (+ `cli.py`, `evalharness.py` where the wiring matters).
- `SETUP_LOG.md` harness-incident entries. Caution: the W12 entries (2026-12-22 → 23 ~10:15)
  describe the **predecessor** harness (`brain/loop.py` + Rust drive client + aistackd capture).
  The bare-bones rebuild (`src/freefall/brain.py`, 171 lines) landed 2026-12-23 19:16
  (commit `e29a3c0`) and did **not** port most predecessor guards. Predecessor incidents are
  labelled **[PREDECESSOR]** below: they are evidence the failure *class* is real and was once
  fixed there, not counts in the new-brain corpus.

Counts at a glance (new-brain corpus unless labelled otherwise):

| Signal | Count |
|---|---|
| Runs / turns | 10 runs / 57 turns |
| Consecutive identical command repeats | 10 (in 4 runs) |
| Near-identical click repeats (≤2 px/axis, not identical) | 3 (in 2 runs) |
| Non-consecutive repeated click lines | 5 occurrences (in 4 runs) |
| Distinct click lines repeated ≥3× in one run | 3 lines (`click 493 680`×3, `click 473 650`×5, `click 472 648`×4) |
| Runs ending at the 10-turn budget without `done` | 3 of 5 live calculator runs |
| Prose turns (no recognized command) | 4/57 turns, in 4 runs |
| Parse-error lines (re-parsed with current parser) | 4 — all prose first-words (`the`×2, `i`×2); 0 malformed known verbs |
| `done` turns | 4 (2 verified true post-hoc from frames, 1 dry-run honest, 1 screen-description) |
| First-turn requests with **no image** (model-io subset) | 4 of 5 runs; 8 of 10 runs have no initial frame in the trace |
| `open` first-attempt failures (calculator runs) | 5/5 turn 1; all recovered turn 2 with `open gnome-calculator` |
| Clicks out of the 0–1000 range | 0/33 |
| Byte-identical consecutive frames | 0 in this corpus |
| Model calls with reasoning | 0/21 (`reasoning: null` — thinking is hard-off, see §On provider) |

Live turn wall-clock (trace timestamps): **3.3–8.4 s per turn** including one portal
screenshot per executed command and full-history resend. That floor is itself a harness
property (§3, §13).

---

## Failure modes

### 1. Repeat-action loops — no loop guard (deliberate), budget is the only brake

**What.** The model re-sends the identical command on consecutive turns, sometimes 3–5 times,
and burns the whole turn budget doing it.

**Evidence.** 10 consecutive identical repeats in 57 turns (`20261223T222317` T3→4 `click 473 650`,
T6→7→8 `click 493 680`, T9→10; `20261223T222721` T3→4, T5→6, T8→9→10 `click 473 650`;
`20261223T223048` T6→7; `20261223T223435` T4→5 `click 526 649`). All three pre-settle calculator
runs exhausted the budget this way. **[PREDECESSOR]** the same signature: `press ctrl+alt+t` ×3
(`s_ea9688e…`), a 9-turn `press ctrl+a / type "2+2" / press return` loop with the result `4`
already on screen (`s_2ea32c…` Final 2), and a repeat the predecessor's exact-repeat guard missed
because it was the *start* of the previous turn's batch (`s_c41ad70…` T6, SETUP_LOG 2026-12-23T02:05).
Two distinct sub-causes both appear in the new corpus: (a) the frame raced the repaint so the
model believed its click did nothing (§3); (b) the model re-chose the same button despite a fresh,
changed frame — SETUP_LOG DIAG-1 pixel-diffed `20261223T223435`: display changed after 5 of 6
clicks, yet `+` was clicked twice and `=` twice (gnome-calculator collapses `2++`→`2+`, so a
repeat is sometimes harmless, which also means the harness cannot tell "repeat" from "no-op"
without reading the screen).

**Root cause (ours).** `brain.run` has no repeat detection of any kind — no identical-command
counter, no unchanged-frame detector, no warn-and-skip. The loop runs `max_turns` and stops
(`brain.py:104,88,171`). This absence is deliberate in the rebuild: FIX-SETTLE records
"no retries, quiescence or guards added" (SETUP_LOG 2026-12-23T23:09), and the predecessor
guards (batch-repeat counting, changed-frame streaks) were not ported.

**Fix.** Near-term: a cheap identical-line counter in `brain.run` — on the 2nd identical
consecutive command, inject one text observation ("you just sent this and the screen shows X;
choose a different action or finish honestly"); on the 3rd, force `say`/`done`-honest or stop.
This is ~20 lines, no new dependency. Deeper: frame-hash-aware repeat detection (same command +
unchanged frame pixels = definitely stuck; same command + changed frame = possibly legit),
which needs the capture path to expose a hash (model_log already hashes assets internally).
**Effort/risk:** S near-term (low risk; false-positive risk only for legitimately idempotent
repeats like pressing `=` — mitigated by warn-first, never silently skip).

### 2. Missing initial frame — fixed in the CLI path, still the library default, and still unproven

**What.** Turn 1 was sent with no screenshot at all: the model had to act (or describe) blind.

**Evidence.** 8/10 traced runs have no initial frame (7 of the 8 live runs blind on turn 1).
In the model-io subset it is exact:
`20261223T223435`, `20261223T230249`, `20261223T234041`, `20261224T000726` turn-1 requests carry
0 images; only `20261224T002316` carries one. The blind runs produced confident screen
descriptions of a screen never shown (`20261224T000726` "I see a desktop with a purple
background and a dock…"), and — the sharpest evidence in the corpus — that reply is
**byte-identical** (335 chars) to the reply in `20261224T002316`, where the same task was sent
*with* the frame. Whatever produced that text did not need the image; the harness has no way
to distinguish grounded description from plausibly-invented description. Blind turn 1 on the
calculator task is harmless (turn 1 is `open …` either way), but blind turn 1 on any
click-first task is guessing.

**Root cause (ours).** Initially the live wiring captured only *after* commands. Fixed for the
main paths by `abb1527` (2026-12-24 00:22): `cli.py:112-113` and `:150-151` now pass
`initial_frame=args.live or args.observe`. Residual gaps: `brain.run`'s own default is still
`initial_frame=False` (`brain.py:55`), `voice.voice_loop` defaults False (`voice.py:201`), and
the evalharness baseline is blind by design (see mock section for the confound this creates).

**Fix.** Near-term: make `initial_frame=True` the default whenever `capture` is passed (fail
loudly if capture is set but initial frame is not). Deeper: a "no image yet" guard — if the
first reply is a click with no prior frame in history, the harness could refuse-and-capture
instead of executing a blind click. **Effort/risk:** S (low risk; costs one ~seconds-long
portal capture per run).

### 3. Stale/racing frames and the fixed settle — single frame per command, 0.5 s guess

**What.** The post-action screenshot is taken a fixed 0.5 s after the command, whether or not
the desktop has finished repainting. Too early → the model sees the pre-action screen and
repeats (§1) or concludes nothing happened.

**Evidence.** Pre-settle, DIAG-1 found `20261223T223435`'s f0008 was taken right after the
second `=` and still showed the pre-`=` state. Post-settle (`7a39240`, `SETTLE_S=0.5`,
`brain.py:28,146`), the rerun `20261223T230249` is clean: 7 turns, no button pressed twice,
frames show `2`, `2+`, `2+2`, `= 4` in order. But n=1 post-fix run; 0.5 s covers a calculator
repaint, not a browser launch (the `234041` Firefox frame f0001 is a still-loading new tab) or
a page load. **[PREDECESSOR]** worse variants: frames "fresh by clock" but byte-identical to the
pre-action frame (`s_2ea32c…` f0025≡f0023, no calculator shown a turn after `open`), caused by
the capture backend re-stamping duplicate buffers — fixed there with content digests/frame_ids.
In the new corpus all frames are hash-distinct (0 dup), but that only proves the *file* changed,
not that it post-dates the repaint.

**Root cause (ours).** `brain.py:145-147`: fixed `time.sleep(0.5)` then one capture, per
executed command. No quiescence check (two captures compared), no wait-for-change, no
per-verb settle (an `open` gets `open_wait_s=1.5` in `live.py:17,61` plus the 0.5 s; a `type`
gets only 0.5 s). Cost side: each capture is a full Screenshot-portal PNG (~6 s per 2560×1600
PNG at first measurement, SETUP_LOG 2026-12-23T22:37; observed live turn gaps 3.3–8.4 s), and
`say` — which changes nothing on screen — also triggers a capture + frame message
(`brain.py:145` fires for any `cmd.ok` except `done`, which returns earlier at `:139-143`).

**Fix.** Near-term: skip capture for `say`; make settle per-verb (open ≫ type/click). Deeper:
stable-frame settle — capture, wait briefly, capture again, send when two consecutive frames
match (with a hard cap), i.e. port the predecessor's `FrameRing.wait_stable` idea. Trade-off
to approve explicitly: +1 capture latency per action vs fewer stale-frame repeats.
**Effort/risk:** S near-term; M deeper (latency risk on slow screens; cap it).

### 4. Prose replies — first an error loop, now a silent "answer" (conflation is the bug)

**What.** When the model replies in prose instead of command lines, the harness must decide:
error-and-retry, or treat-as-answer. Both historical behaviours fail on one task class.

**Evidence.** 4/57 turns are prose (`20261223T221847` T1, `20261223T234041` T1,
`20261224T000726` T1, `20261224T002316` T1). *Before* `ea0a489` (2026-12-23 23:59) prose was
fed back as `unknown command 'the'` and the loop continued: `221847` recovered (T2 `say`+`done`,
an honest screen description), but `234041` — task "So what do you see on the screen?" — drifted:
T2 `open firefox`, T3 `type "https://www.google.com"` into the new tab's address bar (frame
f0002 shows the URL typed, never submitted), then the trace simply ends. *After* `ea0a489`
prose terminates the run as a successful answer (`brain.py:114-124`, user decision 2026-12-23):
right for "What do you see?", wrong for an action task where the model narrates instead of
acting, and wrong when the parser rejects the model's only intended command — the mock
restricted-tools run speaks the literal text `click 500 500` aloud and reports success (§mock).
Note the asymmetry that remains: a *whitespace-only* reply takes the other path and burns
turns on `ERROR: no command lines…` (`brain.py:126-132`).

**Root cause (ours).** One rule for three different situations — genuine answer-only reply,
model-narrating-instead-of-acting, parser/toolset rejection. The discriminator the harness
needs (task expects action vs answer) is not represented anywhere in `brain.run`; the eval
scorer knows it (`answer-only` expects `say`), the runtime does not. Also `cli.py:127-131`
maps both `stopped="answer"` and `stopped="done"` to exit 0.

**Fix.** Near-term: only auto-answer when *no* line parses as a *known verb* (i.e. distinguish
"unknown prose" from "known verb rejected by toolset/malformed" — the latter should go back as
an error with the verb named, not be spoken). The parser already produces both as errored
`Command`s (`commands.py:54-57`); `brain.py:114` currently lumps them. Deeper: let the caller
declare answer-allowed (voice/Q&A) vs action-required (drive tasks), defaulting action-required
to error-retry with a bounded prose budget (e.g. 2 retries, then honest stop). **Effort/risk:**
S–M (behaviour change; needs the user's microdecision on retry count per AGENTS §0).

### 5. `done` is never independently verified in the live path

**What.** `done SUMMARY` ends the run and is reported to the user as success, on the model's
word alone. Nothing checks the screen, the app state, or even that prior commands succeeded.

**Evidence.** New corpus: 0 verified-false dones — but only because a human checked frames
afterwards (`223435` f0008 really shows `2+2 = 4`; `230249` f0006 likewise; `191552` is an
honest dry-run done). The harness itself would have accepted any of them being false. The
mock eval proves the runtime/scorer gap mechanically: `shortcut-claim` (scripted bare `done`,
no work) returns `done=True, stopped="done"` in **all four ablations** — it only *scores* as
fail because the offline scorer separately compares verb sequences (`evalharness.py:179-189`).
**[PREDECESSOR]** three documented false accepts in the old drive harness: `2+2return` on the
calculator display accepted as done (`s_2ea32c…` Final 1, decider p=0.50 = threshold);
rerun10 accepted `2 + 2 = 4` while post-click frames were byte-identical and the display empty;
a dry-run Brave/LinkedIn run spoke "logged in with credentials" with nothing executed
(`s_c41ad70…`). The predecessor later added a `donecheck` (claim-vs-frontmost/a11y evidence,
refuse-once-then-`unverified`) — explicitly *not* ported to the new brain, and dry-run /
answer-only / no-a11y sessions kept old behaviour even there.

**Root cause (ours).** `brain.py:139-143`: `done` → return immediately. `prompt.py:44-45` is an
honour-system sentence ("done is only for a task you completed…"). There is no success
predicate, no evidence channel (no a11y/frontmost in the new brain, §15), and no distinction in
the result between "model claims done" and "verified done" — `BrainResult.done` is one bool
(`brain.py:40-44`).

**Fix.** Near-term (cheap, high value): downgrade semantics — report `done` as
`done_unverified` unless a caller-supplied predicate passes; at minimum, refuse a `done` whose
own preceding commands include an executor ERROR (e.g. `cannot open`) unless the summary
acknowledges the failure. Deeper: per-task predicates (process exists, window title, OCR of a
display region, a11y value) — the old `donecheck` design, scoped to evidence that actually
exists in the new brain (frame pixels only, so: region OCR/diff or a second model call —
the latter is a user decision, it doubles inference cost). **Effort/risk:** S near-term;
L deeper (risk: false refusals of true dones → frustrating loops; the predecessor's stricter
threshold failed 25 legitimate scripted sessions and was reverted — calibrate on logged runs).

### 6. Parse errors — rare in the wild, but the handling wastes turns and hides intent

**What.** Malformed lines become errored commands that are "executed" (error-returned), recorded,
and fed back as English text; the rest of the turn's commands still run.

**Evidence.** Re-parsing all 57 replies with the current parser: exactly 4 error lines, all of
them prose first-lines (`unknown command 'the'` ×2, `'i'` ×2); **0** malformed known-verb lines
(no bad click arity, no missing `type` argument) in live use. So in-corpus parse failure is
really §4 in disguise. **[PREDECESSOR]** unknown-verb intake is broader there: `cmd+space` and
`wait 2000` lines (verbs that do not exist in either grammar). New-brain specifics worth
knowing: fenced blocks are unwrapped but prose *inside* fences still parses line-by-line into
errored commands (`commands.py:79-88`); parsing stops at the first `done` line, silently
dropping anything after it (`commands.py:87-88`) — a model that appends a correction after
`done` loses it without a trace in the observation stream; a turn mixing one bad line with good
ones executes the good ones and reports the bad one only as text in the Result block.

**Root cause (ours).** Grammar is a strict line parser with no recovery heuristics
(`commands.py:48-70`): case-insensitive verb match only; `click` requires exactly 3 tokens and
integer coords (`:58-66`); `_rest` strips one pair of surrounding quotes (`:40-45`). Errors are
strings, and `brain.py:135-149` executes the whole parsed list unconditionally (the executor
no-ops errored commands, `live.py:28-29`), with frames only for `cmd.ok` (`brain.py:145`).

**Fix.** Near-term: include a machine-readable error kind in the observation (verb + reason
code) so repeats of the *same* parse error can be counted and escalated (§1's counter covers
this for free). Optional recovery heuristics (accept float coords by rounding; accept
`click(500,500)`-style) — each is a user-approved grammar decision, not a silent patch.
Deeper: constrained decoding / grammar-forced output at the provider level (not available
through this llama.cpp chat path without server changes). **Effort/risk:** S near-term;
heuristics M (risk: guessing wrong intent on malformed input is worse than an honest error).

### 7. Type-vs-press confusion — absent in the new corpus, documented in the predecessor, still unguarded

**What.** Model uses `type "return"` (types the literal letters) instead of `press return`, or
`press` with a text string. The parser accepts both silently; the damage appears on screen.

**Evidence.** New corpus: **0 instances in 57 turns** — the single `press return` (`191552` T3,
dry-run) is correct, and both `type` uses carry real text (`type "2+2"`, `type
"https://www.google.com"`). **[PREDECESSOR]** one clean documented case: raw reply
`type "return"` → calculator display read `2+2return` → `done` accepted (false success, §5);
fixed there by prompt wording ("press keys with `press KEY`, never type a key's name",
`eafa58b`). The new prompt defines the two verbs (`prompt.py:12-13`) but never states that
rule, and neither parser nor executor remaps or rejects `type` of a bare key name.
`press <unknown-key>` goes the other way: `desktop.keysym` raises `PortalError` (`desktop.py:79`),
which `Live` returns as an error string — recoverable, but only as text (§12).

**Root cause (ours).** `commands.py:67-70` gives `type`/`press` identical argument handling;
`live.py:35-40` dispatches blindly. The distinction lives only in the model's head and two
prompt lines.

**Fix.** Near-term: add the predecessor's one prompt sentence to both SYSTEM variants
(`prompt.py:26-48`) — cheapest known-good fix; plus a parser warning-observation when `type`
argument is exactly a known key name (`return|enter|tab|escape|space|backspace|ctrl+…`):
execute it (it may be intended literally in a search box) but flag it in the Result text.
Deeper: remap-with-notice (execute as `press`, tell the model). **Effort/risk:** S (low risk;
the flag-not-remap variant cannot corrupt a literal-text case).

### 8. Coordinate mapping 0–1000 → 2560×1600 — correct now on this machine; two residual traps

**What.** The model emits a per-axis 0–1000 grid; the harness must map it onto the real
2560×1600 screen (×2.56, ×1.6). Wrong size-source = clicks land systematically elsewhere while
every observation still says "clicked".

**Evidence.** Current path verified correct in-corpus: `20261223T222721` onward observations
read `clicked 1211 1040 (grid 473 650)` = round(473/1000×2560), round(650/1000×1600), and the
frames confirm the calculator buttons hit. **[PREDECESSOR]** the catastrophic version: the
daemon reported the *downscaled* 1280×800 frame as the monitor size, so every click landed at
half coordinates in the VS Code pane behind the calculator (two independent forensic reviews,
SETUP_LOG 2026-12-22T23:27/23:40); fixed there by separating source geometry from frame size,
with a marker test (900,300 grid → 1801,601 px). Also in-corpus: the earliest live run
`20261223T222317` observations read `clicked 473 650` with **no pixel pair at all** (unique in
the corpus); its final frame f0010 shows no calculator window while the model keeps clicking
the same grid point — consistent with unmapped (grid-as-pixels) clicks in that pre-`9d5c519`
build. I flag this as *consistent-with*, not proven: the observation string is the evidence,
the frame is corroboration. ScreenSpot (§2 of EVAL-RESULTS) independently confirms the model
emits the 0–1000 convention (96.4% read as normalized vs 8.5% read as pixels, profile A).

Residual traps in the current code, none exercised by this single-monitor corpus:
(a) **No range validation** — `commands.py:62-66` accepts any integers; `click 1000 1000` maps
to (2560,1600), the edge pixel/outside a 0-indexed 2560×1600 space; negatives and 99999 sail
through to the portal, which rejects with `Invalid position` as a text error. (b) **Size
source split** — `Live` is constructed with `observe.display_size()` (xrandr on the XWayland
display, `observe.py:64-70`, `cli.py:72`), *not* the ScreenCast stream's own size that
`Desktop` records (`desktop.py:234`) nor the screenshot PNG's size (`observe.screen_size`,
`observe.py:56-61`, used only for a print). On this machine all three agree (2560×1600,
verified from PNG headers); under fractional scaling, a second monitor, or a downscaled
portal frame they can silently disagree — exactly the predecessor's P0, in a new form.
(c) `Desktop._motion` subtracts the stream origin (`desktop.py:185-186`), but `Live._pixel`
(`live.py:22-25`) knows nothing of origin; a non-(0,0) stream shifts every click.

**Fix.** Near-term: validate/clamp in the parser (accept 0–1000, error otherwise with the
range named) and clamp the mapped pixel to `[0,w-1]×[0,h-1]`; construct `Live` from the
*desktop stream* size + origin and assert it against the screenshot PNG size, failing loudly
on mismatch instead of clicking wrong. **Effort/risk:** S–M (low risk; the assert is the
valuable part — it converts silent mis-clicks into a visible startup error).

### 9. Focus errors — `type`/`press` go to whatever happens to be focused; nothing checks

**What.** Keyboard input is posted to the focused window with no verification that it is the
window the task opened. If focus is elsewhere, text lands in the wrong app — silently.

**Evidence.** New corpus: no observed misdirected typing, but the one live `type` (`234041`
T3, URL into Firefox) succeeded only because a fresh Firefox tab focuses its address bar by
default (frame f0001 shows it highlighted) — luck, not a check. The calculator runs never type
at all (33 clicks, 0 types) — the model clicks buttons, which sidesteps focus but is §1/§15
territory. **[PREDECESSOR]** the real version: "calculation typed into VS Code", blind key
swipes, `open` unable to raise native-Wayland windows so the model relaunched forever
(review A, SETUP_LOG 2026-12-22T23:27); fixed there with active-window reporting, raise-once-
then-refuse, and a brain-side keyboard gate — none of which exists in the new brain.
`prompt.py:47` warns "they click, type and press keys in whatever window is focused" — a
warning, not a guard.

**Root cause (ours).** `live.py:35-40` → `desktop.type_text/key` (`desktop.py:178-200`) posts
keysyms with no window query anywhere in the new stack (no `_NET_ACTIVE_WINDOW` read, no
frontmost report in observations). `Live._open` returns `"opened {app}"` after a fixed sleep
(`live.py:52-68`) regardless of whether a window appeared or took focus.

**Fix.** Near-term: after `open`, verify by frame-diff/process that a plausible window exists
before reporting success; include the focused-app name in observations where the platform
offers it cheaply (XWayland `_NET_ACTIVE_WINDOW` worked for X clients in the predecessor;
honest `unknown` otherwise). Deeper: refuse `type`/`press` when the frontmost app is known
and ≠ the app this run opened (predecessor `_focus_check` pattern). **Effort/risk:** M
(risk: on native Wayland the check may often read `unknown` — must degrade to warn, not refuse,
or it blocks legitimate typing).

### 10. Turn-budget exhaustion — the default budget ends runs mid-task, silently

**What.** Runs stop because turns ran out, not because the task finished or failed honestly;
the stop reason is printed to a terminal, not recorded in the run log.

**Evidence.** 3 of 5 live calculator runs end at turn 10 with no `done` (`222317`, `222721`,
`223048` — all repeat loops, §1). `234041` ends at turn 3 with an unsubmitted URL and no
terminal record at all (trace just stops; budget-exhausted at max_turns=3, user kill, and
crash are indistinguishable from the artifacts). The budget itself is a CLI default
(`--max-turns 10`, `cli.py:235`; `voice.py:203`), halved vs the predecessor's hard-won
25-turn/300 s default (raised after a 6-turn LinkedIn run was cut mid-task,
SETUP_LOG 2026-12-23T02:05). The trace format has no closing entry (no `stopped` reason, no
summary), so post-hoc mining must infer termination from the last reply — `BrainResult.stopped`
exists in memory (`brain.py:44,171`) but is never written to the trace.

**Root cause (ours).** Budget is a plain turn count with no progress awareness (a turn that
changes the screen counts the same as a repeat), and no durable run summary.

**Fix.** Near-term: write a terminal trace entry (`done|answer|budget|error` + summary +
turns) — one `record()` call in the `finally` (`brain.py:168-170`); raise/confirm the default
budget with the user (AGENTS §0: timeouts/budgets are user microdecisions — propose, don't
just change). Deeper: budget in wall-clock + turns (predecessor did both), and "no-progress"
turns (frame hash unchanged + same command) costing double. **Effort/risk:** S (terminal
record), M (budget policy — user decision).

### 11. App-name guessing at `open` — first attempt always wrong, recovery costs a turn every run

**What.** `open Calculator` fails (no such PATH entry / desktop id); the model must guess again
next turn. Works, but it is a guaranteed wasted turn + portal capture (~5 s) on every cold task.

**Evidence.** 5/5 calculator runs: T1 `open Calculator|calculator` →
`cannot open '…': not on PATH and no desktop entry (gtk-launch: no such application …)`;
5/5 recover at T2 with `open gnome-calculator`. The error-as-text channel works here — the
model self-corrects from the gtk-launch message. Secondary: `222317` T5 re-`open`s
gnome-calculator although T2 already opened it (no already-running check → duplicate launch
attempts; harmless here, wasteful elsewhere). **[PREDECESSOR]** the old client had desktop-entry
resolution, running-instance reuse, and focus-raising for `open`; the new `_open` is
`shutil.which` + `gtk-launch` with the raw string (`live.py:53-68`) — case-sensitive, no
search, no reuse, no focus check (§9), and it sleeps a fixed 1.5 s then claims success.

**Root cause (ours).** `open` takes a free-text app name with no directory to resolve it
against. The prompt lists no installed apps (`prompt.py:37` — "open an application by name").

**Fix.** Near-term: resolve case-insensitively against `~/.local/share/applications` +
`/usr/share/applications` desktop entries (id, Name, Exec basename) before `which`/`gtk-launch`;
report the *resolved* name in the observation ("opened GNOME Calculator (gnome-calculator)")
so the model learns the handle it just used. Optionally list a few candidate apps in the
observation on failure instead of the raw gtk-launch stderr. **Effort/risk:** S (low risk;
pure resolution, same execution paths).

### 12. Errors and effects are surfaced to the model as text only — no structured signal, no readback

**What.** Every executor outcome — success, portal failure, app-not-found — is an English
string. The model must parse prose to know what happened, and "clicked/typed/pressed"
observations assert success without any verification that the effect occurred.

**Evidence.** `Live.run` returns `f"clicked {x} {y} (grid …)"` / `f"typed {…!r}"` /
`f"pressed {…}"` unconditionally after posting (`live.py:34-40`); `PortalError` becomes
`"… -> ERROR: {exc}"` text (`live.py:49-50`); `_open` failure is a 200-char stderr tail
(`live.py:67-68`). `brain.run` appends these as `Result:\n…` text messages
(`brain.py:153-158`). The model copes when the text is informative (`cannot open …` → correct
retry, §11) and flails when it isn't: a click posted into a dead spot, a window that never
rose, a key chord the portal dropped — all read identically to success until the next frame,
which (cursor hidden, §15/§14) doesn't show the pointer either. There is also no error
counting: the identical parse/portal error can recur until budget (§1, §6) because nothing
escalates on repetition.

**Root cause (ours).** `Executor.run(cmd) -> str` is the whole contract (`brain.py:18-21`);
`Live` has no readback channel (portal posts are fire-and-forget `await`s, `desktop.py:184-200`).

**Fix.** Near-term: structured observation suffixes (`[ok]` / `[error: portal]` / `[error:
not-found]`) — one-line change in `live.py`, keeps the text model-readable, enables counting.
Deeper: an `Observation` dataclass (status, detail, frame path) returned alongside the text —
touches DryRun/Live/evalharness recording (all three would need it, which the parity test
will catch). **Effort/risk:** S near-term; M deeper (contract change, moderate churn).

### 13. Context growth with no compaction — every frame is re-sent every turn

**What.** The full history — including every previous screenshot — is re-sent to the model on
every call, for the whole run. Turns get slower and more expensive as the run progresses, and
nothing bounds the growth except the turn budget.

**Evidence.** `brain.py:151-167` appends assistant reply + one user message *per executed
command*, each carrying a fresh full PNG (`provider.py:28-31` inlines base64 into the request;
`provider.py:79-88` sends messages as-is). Model-log counts: `20261223T223435` turn 9 carries
**8 images** in history; turn 7 of `230249` carries 6. EVAL-RESULTS §3 prices the consequence
at the server level: in the 30-step protocol, TTFT jumps from ~3 s (below 24K ctx) to ~41 s in
the 24–32K bucket because compaction re-prefills nearly the whole prompt — and the new brain
has no compaction at all, so a long multi-command run walks straight into the provider's
context limit and dies as a provider error, not a budget stop. Per-reply `max_tokens` default
is 32768 (`cli.py:236`) with a 120 s timeout (`cli.py:237`): a thinking-off model rarely
approaches it, but one long prose reply is unbounded below the cap.

**Root cause (ours).** No eviction/windowing anywhere in `brain.run`; images are never pruned
or downscaled (capture is native 2560×1600 PNG, ~650 KB each in the logged runs).

**Fix.** Near-term: cap retained images (keep the latest frame + optionally the initial one;
replace older image parts with a text placeholder "[earlier frame omitted]"). Deeper:
server-aligned compaction (evict-to-50% measured in the engine tuning as far cheaper than
one-turn eviction, EVAL-RESULTS §3) and/or downscale captures before sending (the predecessor
sent 1280×800 JPEGs; the new brain sends native PNGs — token cost per image is the model's
vision encoder's, but bytes/latency on the portal+HTTP path are ours). **Effort/risk:** S–M
(risk: dropping frames removes evidence the model may re-read; placeholder text mitigates;
needs a corpus check that calculator-style tasks still pass).

### 14. Consent per session, no restore token, screen picker every run

**What.** Every live run opens a fresh RemoteDesktop portal session, which means the GNOME
"Allow Remote Interaction" dialog (and screen picker) **per run**, with a human required at
the desk. Nothing is reusable across runs.

**Evidence.** `desktop.py:204-235`: CreateSession → SelectDevices → SelectSources → Start,
printing `CONSENT_LINE`/`PICKER_LINE` (`:33-34,231-232`) every time; `cli.py:122-123` closes
the session in `finally` after each run. There is no restore-token handling anywhere in the
new brain (grep: no `restore` in `src/freefall/desktop.py`/`portal.py` usage for RemoteDesktop;
the Screenshot path in `observe.py:32` correctly uses `interactive: false` and needs no
dialog, but writes via ~/Pictures first). SETUP_LOG USABILITY-1 records both dialogs per live
session as a known gap, and the predecessor hit the same wall harder: three 300 s consent
waits missed because the dialog is Wayland-native, and a deferred rerun because "client restore
token is not implemented" (2026-12-22T18:55, 2026-12-22T19:56). Friction is the failure mode:
tasks can't be retried unattended, and a missed dialog looks exactly like a hang.

**Root cause (ours).** Session-per-run design with no token persistence (the portal supports
restore tokens; aistackd's ScreenCast side already persists one at
`state/portal-restore-token` — the new brain's RemoteDesktop side does not).

**Fix.** Near-term: persist/reuse the RemoteDesktop restore token (mode 0600, same pattern as
`model_log.py`'s 0600/0700) and surface "waiting for consent" state in the trace so a hang is
diagnosable. Deeper: a standing session for voice mode (predecessor `--listen` pattern) so
consent is once per sitting, not per task. **Effort/risk:** M (portal-token semantics need
careful testing; risk is a stale token silently selecting the wrong source — validate the
returned stream geometry, cf. §8's assert).

### 15. No a11y, no set-of-marks, no crop — full-screen native PNG is the only sense organ

**What.** The model sees one full-desktop 2560×1600 PNG (cursor hidden), with no accessibility
tree, no element marks/ids, no zoom/crop. Grounding a small target means finding a few pixels
in a full-screen image through the vision encoder's downscaling.

**Evidence.** `observe.py:42-53` captures one PNG; `brain.py:158-166` sends it whole;
`desktop.py:24,228` selects `CURSOR_HIDDEN`, so frames never show the pointer — the model
cannot verify where it clicked except via side effects (§12). SETUP_LOG USABILITY-1's own gap
list: "grounding on the full desktop is loose (clicks land in the right window but not
precisely on the intended button); no cursor is drawn in portal screenshots." Contrast
EVAL-RESULTS §2: single-turn ScreenSpot on *cropped items at native size* scores 96.4% — the
in-loop task (small calculator window inside a busy 2560×1600 desktop) is strictly harder
than the gate item, and the harness gives the model no tool to enlarge its view.
**[PREDECESSOR]** the old drive harness had a numbered a11y table with stale-target re-reads,
and P0 added SoM-marked frames + stable settle; the rebuild dropped all of it (bare-bones
scope, `e29a3c0`). This is a regression-by-reset, not a never-had.

**Root cause (ours).** Observation = PNG only; action vocabulary = raw grid coordinates only
(`prompt.py:11`); no region/crop verb, no element-id verb.

**Fix.** Near-term: a `crop` observation option (executor-side: when the model clicks, the
*next* frame could be sent twice — full frame + a crop around the click point — so the model
can verify its own landing spot; costs one extra image per turn when enabled). Deeper:
re-port SoM/a11y for the drive path (the predecessor code exists in git history; a11y on
Wayland needs the AT-SPI path the old client used — that is real work, not a copy-paste).
**Effort/risk:** M crop-verify; L a11y/SoM re-port (risk: a11y tables for native Wayland
apps are sparse — the predecessor's drive turns logged `elements: 0` on full-screen scopes).

### 16. Observability gaps in the harness's own logs

**What.** The artifacts the harness writes are not quite sufficient to reconstruct a run —
which is why this memo had to be mined by hand.

**Evidence.** (a) Brain traces record replies/observations/frames but **not the task text, not
the system prompt, and not a terminal entry** — for the five pre-model-log runs
(`222317`/`222721`/`223048`/`191552`/`221847`) the task is only inferable from the replies.
(b) `ModelLog` creates the run directory at construction (`model_log.py:39-41`), so an empty
dir does not mean a run happened: 3 of 8 model-io dirs are empty. (c) Anything before
`9d5c519` has traces but no model-io at all — the §2b ground truth has a hole exactly over the
most failure-dense runs. (d) No run summary (turns used, stop reason, repeats, frame hashes)
is emitted by the new brain; the predecessor's P0 durable run-log + `run_summary` were not
ported. (e) `234041`'s trace ends mid-task with no error entry — crash, kill, and budget are
indistinguishable (§10).

**Root cause (ours).** `record()` writes only three entry kinds (`brain.py:83-107`: reply,
observation, frame) at the moment they happen; nothing writes run-level metadata.

**Fix.** Near-term: emit a header entry (task, prompt hash, live/dry, max_turns, model) and a
terminal entry (stopped reason, summary, error counts) — both one-liners in `brain.run`, and
both make every future mining pass trivial. Create the ModelLog dir lazily on first write.
**Effort/risk:** S (additive only; risk ~zero).

### On provider configuration (boundary case: harness choice, model consequence)

`provider.chat` hardcodes `enable_thinking: false` (`provider.py:86`), temperature 0.2
(`provider.py:74`, callers don't override), and the evalharness `--live` path uses the same
closure (`cli.py:179-189`) — so *no* harness-level run in the corpus ever exercised thinking,
and the ablation set (prompt/tools/frame) cannot price it. All 21 logged calls have
`reasoning: null`. SETUP_LOG DIAG-1's note "reasoning off made this run succeed; one run is
not proof it fixes the loop" is the right level of confidence, and §4 of EVAL-RESULTS shows
thinking mode swings raw scores by 10+ points on some benchmarks — the harness simply never
measured its own thinking setting. Near-term: expose thinking as an evalharness ablation
(one `chat_template_kwargs` switch in the `--live` closure) before drawing any
prompt-effect conclusions from live runs. **Effort/risk:** S (measurement only).

---

## Mock ablations — what they did and did not measure

Rows: `runs/evalharness-mock-20261224.jsonl` (also `harness-eval.md`, EVAL-RESULTS §6).
Scripted provider (`evalharness.py:111-139`): replies are replayed per task regardless of
messages received; if a script runs out, the fallback is `done "no more scripted replies"`
— a detail that matters below. Executor is DryRun in all rows. Prompt identity is proven per
row by `prompt_sha256` (full = `644135ad888b…`, minimal = `1531c3d55a05…`); image plumbing by
`image_sent`.

| Ablation | Change | Verb pass | Exact pass | Mean turns | What the mock actually proves |
|---|---|---|---|---|---|
| baseline | full prompt, full tools, no frame | 5/6 | 5/6 | 1.7 | Plumbing: full prompt string sent, parser accepts all six verbs, scorer works |
| minimal-prompt | `SYSTEM_MINIMAL` (3 lines, `prompt.py:51-54`) | 5/6 | 5/6 | 1.7 | The minimal string really is sent (hash differs). Nothing about prompt *effects* — the script ignores it |
| restricted-tools | `click` removed (`commands.py:24`) | 4/6 | 4/6 | 1.5 | **The one real mechanical finding:** `click-target` fails because the rejected `click 500 500` falls into the prose-as-answer path — runtime `done=True, stopped="answer"`, summary literally `click 500 500`, verbs scored `['say']`. I.e. under a restricted toolset the live runtime would *speak the command as text and report success* |
| initial-frame | + 1×1 transparent PNG (`evalharness.py:31-36,252-260`) | 5/6 | 5/6 | 1.7 | An image part really is attached (`image_sent=True` only here). Content is a 1×1 placeholder — zero visual information by construction |

Cross-cutting mock facts:
- `shortcut-claim` fails verb-match in all 4 ablations (scorer cannot be rigged — good), but
  the *runtime* result is `done=True` in all 4. The distance between "brain says done" and
  "eval says pass" is exactly §5, and the mock quantifies it: 4/24 rows are runtime-done but
  eval-fail by design, plus 1/24 (`restricted/click-target`) is runtime-done via the *answer*
  path and eval-fail.
- `answer-only` passes everywhere via the synthesized-`say` path (`brain.py:118`): scripted
  reply `"4"` → executed `say 4`. This validates §4's conflation from the positive side.
- Mean turns are script-determined (scripts are 1–2 turns), so the 1.5 vs 1.7 difference is
  just the restricted run terminating one turn early on the synthesized answer.

**What mock cannot tell us (explicitly):**
1. Any effect of prompt length/rules or frame *content* on a real model — the scripted
   provider ignores both by construction (`evalharness.py:107-110` says so itself).
2. Repeat loops / budget behaviour — scripts are finite and the fallback fabricates a `done`
   (`evalharness.py:139`), so a runaway model would be scored as finishing.
3. Stale frames, focus, grounding precision, consent, capture latency — DryRun executor, no
   desktop, no portal (mock) — none of §§3,8,9,14,15 are exercised.
4. Thinking-mode effects — not an ablation axis (§On provider).
5. **A confound waiting in the live run:** in `--live` mode the capture factory returns
   `None` unless the ablation is `initial-frame` (`cli.py:191-193`), and `brain.run` uses that
   one `capture` callable for *both* the initial frame and every post-action frame
   (`brain.py:90-102` vs `:145-166`). So live "initial-frame" really means "frames all along",
   and every other live ablation means "zero frames ever, DryRun text feedback only". Any
   live delta attributed to the initial frame will partly be a post-action-frames effect.
   If the live run shows a big initial-frame win, this confound is the first suspect —
   the clean design would decouple `initial_frame` from per-action capture.

---

## Live ablation effects

**BLOCKED — `docs/report-inputs/live-eval-runs.md` (EVAL-RUNNER workstream) had not appeared
when this memo was finalized (polled 2026-12-25 01:20–01:40 IST; a llama-server still held
~12.9 GiB at last check).** The live harness numbers have been GPU-blocked since
2026-12-24 ~18:35 (`harness-eval.md` §Live: HALLU-3 owned the GPU; no live run had been made)
— over 7 h by finalization, past this memo's ~6 h wait condition, so per instructions the
section is finalized as BLOCKED rather than held open. When the eval-runner file lands, this
section still needs: ablation deltas on real tasks, verbatim failure instances, and whether
the §mock confound (initial-frame = frames-every-turn) shows up in the numbers. The mock/log
analysis above is the final word until then; nothing in the live-dependent conclusions should
be quoted from this memo beyond the caveats below.

Known live-run caveats to apply when the numbers land (from the code, independent of results):
DryRun executor even under `--live` (`evalharness.py:13-14`) — the model is told in the dry-run
prompt (`prompt.py:22-23`) that nothing executes, so live-eval behaviour is *not* live-desktop
behaviour; all non-`initial-frame` ablations are completely blind (§mock confound 5);
thinking is hard-off for every ablation (`provider.py:86`); `max_turns` default for the eval
CLI is the shared `--max-turns` (10, `cli.py:235`) unless overridden.

## Structural gaps — status summary

| Gap | Status in new brain | Nearest fix (§) |
|---|---|---|
| No independent success verification on `done` | **Open** (§5) | unverified semantics + cheap refusal rules; predicates later |
| No loop guard (deliberate) | **Open** (§1) | identical-command counter, warn-then-stop |
| Consent per session, no restore token | **Open** (§14) | persist token; standing session for voice |
| Cursor absent from frames | **Open** (§15) | crop-verify frames; cursor rendering is portal-limited |
| Loose grounding, no a11y/SoM/crop | **Open / regressed vs predecessor** (§15) | crop-verify near-term; a11y/SoM re-port deeper |
| Single-frame-per-action + fixed 0.5 s settle | **Partial** — settle added `7a39240`, still fixed (§3) | per-verb settle; stable-frame settle |
| Errors surfaced as text only | **Open** (§12) | structured status suffix now; Observation type deeper |
| Missing initial frame | **Fixed** for CLI live/voice (`abb1527`); library default still blind (§2) | default-on when capture present |
| Coordinate mapping | **Fixed** for single native monitor; no clamp + size-source split remain (§8) | validate range; assert stream/PNG/display sizes agree |
| Focus never checked before typing | **Open** (§9) | frontmost reporting; refuse-on-known-mismatch |
| No compaction / history pruning | **Open** (§13) | retain latest frame(s) only |
| Prose handling | **Changed, not fixed** — error-loop → silent-answer (`ea0a489`, §4) | split unknown-prose vs rejected-verb; bounded retry |
| Type-vs-press | **Unguarded** (§7) | prompt sentence + flag-on-keyname-type |
| Run-log completeness | **Open** (§16) | header + terminal trace entries |

The through-line: the rebuild kept the loop, parser, prompt, and logging skeleton from the
predecessor harness and re-derived its hard lessons one at a time (initial frame, settle,
prose-as-answer, 0–1000 mapping), but the predecessor's *guards* — repeat detection, focus
verification, done-evidence, stable settle, durable run summaries, SoM/a11y — were left
behind. Every one of those guards exists in git history with test coverage and a written
post-mortem; porting them selectively, cheapest first (§§1, 5, 16, 7, 11, 8), is higher-value
than inventing new mechanisms.
