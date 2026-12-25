# Harness-improvement compilation — decision inventory (HARNESS-COMPILE)

Date: 2026-12-26. Workstream: HARNESS-COMPILE. **Design only — no code changed, no GPU used,
profile A on :8080 left served and verified only by a health GET.**
This doc compiles *every* candidate harness improvement found in the named sources into one
deduplicated inventory for the user to approve, reject, or defer one by one later. Per
`AGENTS.md` §0 nothing here is implemented, and every timeout, budget, threshold, and default
named below is a **user microdecision** (flagged `MD-n`, collected in §8) — this doc only names them.

How to read an entry: **ID · title** — Problem (evidence, with run ids/counts) · Source patterns
(who proposed / demonstrated it) · Proposed shape (sketch, no code) · Expected benefit · Risks ·
Effort (S/M/L) · USER MICRODECISIONS NEEDED. An entry with no MD flag needs no numeric/policy
decision, only the usual per-line approval.

## 0. Status notes — things already landed (not re-proposed)

The AUDIT-1 fix-lane landed exceptions that several older sources still list as open. They are
recorded here so the inventory does not re-sell them; their *completion gaps* appear as entries.

- Thinking flag `--thinking off|on|low|medium|xhigh` explicit + recorded per row (AUDIT-1 F2,
  `fix-lane-done.md`, commit `888dde3`). Completion gap → HI-25.
- Per-call timeout 600 s + 1 retry on timeout/connection errors (F3, `026f053`). Completion gap → HI-25.
- Product budget 100 turns **or** 600 s wall-clock; no-progress breaker after 3 consecutive
  identical command turns or 3 unchanged-frame turns (F4, `563b25f`). Completion gaps → HI-10, HI-20.
- Piper fallback after Edge TTS failure/empty (F8, `1db859a`); screenshot portal timeout 15 s (F7-partial, `5ffbfb4`).
- Progress in the two newest live runs confirms the breaker works as designed (see HI-10).

## 1. Evidence base (nothing from memory)

1. **Harness evals:** `report-inputs/{log-mining.md, live-eval-runs.md, analysis-harness.md}`,
   `runs/evalharness-live-A.jsonl` (24 live rows, profile A, DryRun), mock rows in `docs/harness-eval.md`
   (baseline/minimal/initial-frame 5/6, restricted 4/6, `shortcut-claim` fails 4/4 by design).
2. **Failure reports:** `docs/harness-failure-report{,-v2}.md` (§3.4 grounding, §5 roadmap-v2) and
   `docs/model-failure-report{,-v2}.md` (§4.1/§2 grounding) — corrected strict numbers used throughout.
3. **Audit history:** `report-inputs/{audit-practical-intuition.md (F1–F13), fix-lane-done.md,
   audit-gate-verdict.md, loop-R2-audit.md, loop-R2-fixes.md, loop-R3-audit.md, loop-R3-fixes.md,
   loop-R4-audit.md}` — deferred candidates H1–H9 carried verbatim into entries below (mapping in §6).
4. **Research:** `research/cua-harness-design.md` (full; P0 list: SoM, stable settle, active-window
   check, task-success metric, durable logs), `research/rsi-harness-research.md` §4 (evolution layer,
   harness-relevant parts only), `research/README.md`.
5. **Benchmark harnesses (code read in `src/bench-research/` + fresher `evals/osworld/`):**
   OSWorld `computer_13` action set is byte-identical in both clones (`desktop_env/actions.py`, 203 lines:
   `MOVE_TO, CLICK(button,num_clicks), MOUSE_DOWN/UP, RIGHT_CLICK, DOUBLE_CLICK, DRAG_TO, SCROLL(dx,dy),
   TYPING, PRESS, KEY_DOWN/UP, HOTKEY, WAIT, FAIL, DONE`); `step(pause=2)` sleeps after *every* action and
   `WAIT` sleeps `pause` (`desktop_env.py:616-661` evals clone; `:530-575` bench-research clone — the
   evals clone is the fresher tree, 757 vs 671 lines, but action set + pause identical).
   SoM: OSWorld `mm_agents/agent.py:122-127` `tag_screenshot(...)` + `observation_type="som"`;
   Agent-S S3 separate grounding model + OCR word-boxes (`gui_agents/s3/agents/grounding.py:229-343`),
   `scroll(element_description, clicks, shift)` and `wait(time)` ACI primitives (`:606-654`), worker
   reflection + 8-image trajectory cap (`worker.py:30,93-123`); UI-TARS prompt action space
   (`codes/ui_tars/prompt.py:11-25`: click/double/right/drag/hotkey≤3 keys/type/`scroll(point,direction)`/
   `wait()` “sleep 5 s and take a screenshot”/finished) and parser scroll ±5 at point
   (`action_parser.py:441-466`); WindowsAgentArena screenshot+UIA tree, `step(pause=0.5)`
   (`desktop_env.py:293-325`), Navi/OmniParser SoM mode in README (`--som-origin mixed-omni`);
   WorkArena/BrowserGym a11y+screenshot with independent per-task `validate(page)` / `cheat()` oracle
   (`tasks/base.py:85`, via cua-harness-design table).
6. **User's two live runs (primary evidence, traces + `logs/model-io/<run-id>/requests.jsonl` re-read):**
   - `20261225T235800` (7 turns): task = open Brave→LinkedIn, connect 30 people, analytics report.
     T2 `open brave` → `cannot open 'brave': not on PATH and no desktop entry`; T3 `open brave-browser` →
     opened. T5 typed `linkedin.com`, T6 `press enter`, **T7 `done … The LinkedIn page is loading`**
     — premature done while loading (no wait tool, no loading check; done accepted unchecked).
     No scroll was attempted because the run ended at T7; scrolling LinkedIn posts is task-implied, not observed.
   - `20261226T013832` (5 turns): task explicitly = *“A background Brave browser window is already opened.
     Bring that to the foreground and use it. It has LinkedIn open.”* T1 `open brave` → cannot-open (2nd time);
     T2 `open brave-browser` → `opened` (**a second Brave launched instead of foregrounding the existing
     window**); T3–T5 `press ctrl+tab` ×3 → `stopped=no_progress` at T5 (breaker working as designed).
     Profile A served this run; F-clicking is irrelevant here — the grounding-aid question is carried
     separately in §4 for profile F.
7. **Current verb set (verified in code):** `click X Y, type, press KEY, open APP, say, done`
   (`prompt.py` SYSTEM_LIVE, `commands.py:12`). No `wait`, no `scroll`, no `focus`, no `drag`/right-click.

Headline corrected numbers used below (harness-failure-report-v2 §3.4, model-failure-report-v2 §4.1):
ScreenSpot-v2 strict thinking-on **D 87.3 > A 86.9 > F 68.0 > B 45.4 > E 16.7** (n=306, parse errors
29/34/57/163/250); lenient targeting A 98.0 > D 96.4 > B 92.8 > E 92.5 > **F 79.7 (worst)**.
Live harness-eval (n=6/ablation): baseline verb 2/6 exact 1/6; minimal-prompt 0/6; restricted-tools
**runtime done 6/6 vs verb 1/6** (5 `stopped=answer`); initial-frame 1/6 (confounded, HI-16).
Log-mining corpus (10 runs, 57 turns): identical repeats 10 in 4 runs, near repeats 3, non-consecutive
repeated click lines 5, `cannot open` 5/5 live calculator runs at T1, prose turns 4/57, parse errors 4
(all prose), blind first turn 7/8 live runs, `done` runtime-unverified 4/4, 3 runs ended at turn cap.

---

## 2. Decision inventory

### HI-01 — `wait` / idle tool (let the page/app finish, then look again)
- **Problem:** No verb exists to say “wait, then re-observe”. Run `20261225T235800` T7 declared
  `done … page is loading` — the model had no legal move between “pressed enter” and “done”.
  Same class: browser/app launches (analysis-harness §3: Firefox frame still loading at 0.5 s settle).
- **Source patterns:** OSWorld explicit `WAIT` action + universal `pause=2` after every step;
  UI-TARS `wait()` = sleep 5 s + fresh screenshot; Agent-S ACI `wait(time)`. Analysis-harness §3 fix direction.
- **Proposed shape:** New verb `wait [SECONDS]` (and/or `wait` with no arg = harness default).
  Executor sleeps, captures one fresh frame, observ­ation reports elapsed + whether frame changed.
  `wait` does not count as a progress-making command for HI-10 (or counts capped — see MD-2).
  Prompt line + parser entry + DryRun/live/OSWorld-executor handling (OSWorld already maps WAIT).
- **Expected benefit:** Removes the forced premature-`done` / premature-repeat choice after navigation
  and launches; directly enables LinkedIn-type tasks to check load state before concluding.
- **Risks:** Model can stall-burn turns waiting; unbounded sleeps waste wall-clock. Mitigate with cap (MD-1).
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-1** default wait seconds and hard max per call (UI-TARS uses 5 s;
  propose: default `wait` = ? s, max = ? s). **MD-2** does `wait` count toward the no-progress streak,
  and max consecutive waits per run = ?

### HI-02 — `scroll` tool (wheel at a point, direction + amount)
- **Problem:** No scroll verb at all. Any feed/list/document task (LinkedIn posts/analytics in both
  user runs' tasks) is unreachable except by slow `press Page_Down`/arrow keys the prompt never teaches.
  Not observed attempted in the two runs (both died earlier: run 1 premature-done, run 2 breaker) —
  this entry is task-class evidence + benchmark-pattern evidence, labelled as such.
- **Source patterns:** OSWorld `SCROLL(dx,dy)`; UI-TARS `scroll(point, direction=down|up|right|left)`
  (±5 pyautogui clicks at point); Agent-S `scroll(element_description, clicks, shift)` move→hover→v/hscroll.
- **Proposed shape:** New verb, two candidate grammars for user choice: (a) UI-TARS-like
  `scroll X Y down|up|left|right [AMOUNT]` (point+direction, harness-fixed step size), or
  (b) OSWorld-like `scroll [X Y] DX DY`. Executor: portal wheel events if the RemoteDesktop portal
  exposes them — **feasibility probe first** (see MD-3): if the portal cannot scroll, fallback shape is
  prompt-taught `press Page_Down`/`press ctrl+End` idioms (HI-04), and this entry becomes prompt-only.
- **Expected benefit:** Feed/document tasks become possible; scroll-then-observe replaces blind key mashing.
- **Risks:** Scroll amount semantics differ per app (lines vs pixels); overshoot loses place. Pointer must
  hover the right pane first (focus, HI-03/HI-14) or scrolls the wrong widget.
- **Effort:** S if portal wheel works; M if a probe + fallback idioms are needed.
- **USER MICRODECISIONS NEEDED:** **MD-3** approve a portal-capability probe before grammar choice.
  **MD-4** grammar (a) vs (b); step amount (fixed clicks vs model-supplied amount, max per call);
  does `scroll` take an optional point or always use last-click/focused pane?

### HI-03 — Window management: foreground the existing window, don't relaunch (`focus`/open-reuse)
- **Problem:** Run `20261226T013832` was explicitly “bring the already-open background Brave to the
  foreground” — the harness launched a **second** Brave (`open brave-browser` → `opened`, no already-running
  check) and then tab-cycled in the wrong window until the breaker stopped it. Analysis-harness §11:
  re-`open` of an already-open app repeats the launch (20261223T222317 T5); §9: `open` cannot raise
  native-Wayland windows/PREDECESSOR relaunched forever.
- **Source patterns:** Predecessor harness had running-instance reuse + focus-raising + `_NET_ACTIVE_WINDOW`
  (`workspace.rs`, cua-harness-design “Ours” list) — a regression-by-reset like SoM (§15). Benchmarks assume
  a fresh VM snapshot per task (OSWorld `init_state`), so they never face “already-open window on the user's
  desktop” — this is our-platform-specific, sourced from our own predecessor + live evidence, not benchmarks.
- **Proposed shape:** Two parts. (1) `open APP` first resolves (HI-05), then checks for a running instance /
  existing window for that app; if present, foreground it and report `focused <APP> (already running)`
  instead of launching. (2) Optional explicit verb `focus APP|TITLE-SUBSTRING` (wmctrl-style) for runs whose
  task names a background window, mirroring `open`'s observation style. Mechanism on GNOME/Wayland to be
  probed (XWayland `_NET_ACTIVE_WINDOW` worked for X clients in the predecessor; native-Wayland raise may
  only work via activation tokens / the portal — honest `unknown` fallback required, never fake success).
- **Expected benefit:** “Use the already-open X” tasks work; duplicate-instance waste eliminated; run-2 class fixed at the root.
- **Risks:** Wayland focus-stealing restrictions may make raise unreliable; focusing the *wrong* matching
  window (two Brave windows) is worse than launching fresh. Must report which window was focused.
- **Effort:** M (probe-dependent; S if X11 path suffices for the user's apps).
- **USER MICRODECISIONS NEEDED:** **MD-5** approve probe of raise mechanisms available on this GNOME session.
  **MD-6** grammar: reuse-inside-`open` only, or also explicit `focus` verb? Match rule when several windows
  match (title substring? most-recent? refuse-and-ask?). **MD-7** on probe-failure: degrade to launch-new
  (current behaviour) with a visible `could not foreground` observation, or refuse `type` until focused (HI-14)?

### HI-04 — Keyboard-shortcut emphasis & semantics (Super overview, Alt-Tab, ctrl+tab discipline)
- **Problem:** The prompt teaches only `press KEY … e.g. press return, press ctrl+a` — no window-switching
  idiom at all. Run `20261226T013832` T3–T5 used `press ctrl+tab` ×3 as a substitute for window switching
  (tab-cycling inside the wrong Brave) until the breaker fired. `ctrl+tab` semantics (next-tab, wraps,
  needs a browser focused) vs window semantics (Alt-Tab = windows, Super = GNOME overview/activities)
  are nowhere stated. Whether `press super` even reaches the portal (keysym name for Meta/Super) is unverified.
- **Source patterns:** OSWorld `PRESS`/`HOTKEY(keys[])` + `KEY_DOWN/UP` (generic chords, no GNOME semantics);
  UI-TARS `hotkey(key='ctrl c')` ≤3 keys space-separated. **No benchmark harness teaches Super/overview** —
  that part is GNOME-specific and sourced from analysis-harness §9 + the live run, labelled as ours-only.
- **Proposed shape:** Prompt-only first (cheapest): add a short “window/tab keys” rule block to both prompts —
  `alt+tab` switches windows, `super` opens Activities/overview (only if probe MD-8 passes), `ctrl+tab`/
  `ctrl+shift+tab` cycle *tabs inside the focused browser only*, `ctrl+l` focuses address bar, etc.
  No new verb. If the Super keysym does not post via the portal, the prompt must not claim it.
- **Expected benefit:** Model reaches for the right switching idiom first time; fewer ctrl+tab death spirals.
- **Risks:** Prompt bloat (every rule line costs tokens every turn at 32K); wrong idiom claims (unposted
  Super) teach the model a dead move. Keep to the few chords the probe proves.
- **Effort:** S (probe + prompt lines).
- **USER MICRODECISIONS NEEDED:** **MD-8** approve keysym probe (`super`/`meta`, `alt+tab` hold-vs-tap
  semantics through the portal). **MD-9** which chords may be taught in the prompt (propose the short list
  above; user prunes). **MD-10** is a prompt-only change acceptable for this entry, or is a dedicated
  `switch`-style verb wanted instead (overlaps HI-03 grammar decision MD-6)?

### HI-05 — App-name resolution & aliases for `open` (near-match suggestions, resolved-name readback)
- **Problem:** Every cold `open` in evidence failed first try: log-mining `cannot open` **5/5** live
  calculator runs (`open Calculator` → T2 `open gnome-calculator` recovers 5/5); user runs **2/2**
  (`open brave` → `open brave-browser`). Each failure costs a full turn + capture (~3.3–8.4 s) and the
  model must guess the exact binary/desktop-id unaided. TODO HARNESS-REPORT-1 line carries this verbatim.
- **Source patterns:** Analysis-harness §11 fix (case-insensitive desktop-entry resolution); predecessor
  had desktop-entry resolution (not ported). OSWorld-through-harness `open` maps to guest `subprocess.Popen`
  with errored observation (live-eval-runs) — same error-as-text shape, no resolution.
- **Proposed shape:** Before `which`/`gtk-launch`, resolve the free-text name case-insensitively against
  `~/.local/share/applications` + `/usr/share/applications` (desktop id, `Name=`, `Exec=` basename) plus a
  small user-approved alias table (`brave→brave-browser`, `calculator→gnome-calculator`, …).
  On success report the resolved handle (`opened GNOME Calculator (gnome-calculator)`) so the model learns it.
  On failure, observation lists up to N near-matches instead of raw gtk-launch stderr.
  **Prompt side (optional):** a one-line “installed apps include …” hint — only if MD-12 approved (token cost).
- **Expected benefit:** Eliminates the guaranteed wasted first turn on cold tasks (7/7 observed);
  resolved-name readback stops re-guessing in later turns of the same run.
- **Risks:** Wrong near-match auto-resolution launching a different app than asked (mitigate: exact/alias
  matches auto-resolve; fuzzy matches are *suggestions in the error*, never silent launches).
  Alias table becomes a maintained list — keep tiny.
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-11** alias table contents (propose brave/calculator/firefox/settings
  spellings; user edits) and auto-resolve policy (exact+alias only vs fuzzy-best). **MD-12** near-match count
  N in failure text, and whether to spend prompt tokens listing installed apps every turn (propose: no).

### HI-06 — SoM / a11y grounding aids: numbered marks + element table + element-id actions
- **Problem:** The model sees one full-screen PNG, cursor hidden, no element ids (analysis-harness §15).
  It must map “the blue button” to raw 0–1000 pixels unaided — the exact gap profile F exposes (§4) and
  loose in-loop clicks show even for A (`clicks land in the right window but not precisely on the button`,
  USABILITY-1). Predecessor had a numbered a11y table + `stale_target` re-reads; the reset dropped all of it.
- **Source patterns:** OSWorld SoM (`tag_screenshot`, `observation_type="som"`, a11y linearized table with
  tags/bounds, token-capped); VisualWebArena `image_som`; WAA screenshot+UIA tree + OmniParser SoM origin;
  Agent-S S1 a11y-tree ACI (top-app-only) + OCR elements; cua-harness-design P0-1 (SoM rendering, effort M).
  WorkArena/BrowserGym element-id actions from the a11y tree (id-first, coordinates fallback).
- **Proposed shape:** Capture path optionally produces (a) an element table (id, role/name, bounds in
  0–1000 grid, on-screen only, capped rows) from AT-SPI where available, and (b) the same ids drawn as
  numbered marks on the frame sent to the model (ids identical between table and marks).
  New/changed verbs: `click #N` / `type #N "…"` element-id forms with coordinates as fallback;
  executor re-reads the element and fails `stale_target` if it moved/vanished (predecessor semantics).
  When no a11y exists (native Wayland apps often report sparse trees — predecessor logged `elements: 0`
  on full-screen scopes), frame ships unmarked and the model falls back to coordinates, told so explicitly.
- **Expected benefit:** Clicking becomes selection instead of pixel guessing where a11y exists;
  the F-grounding question (§4) becomes testable without touching the model.
- **Risks:** Marks can occlude small targets; table tokens inflate every turn (32K pressure, HI-18);
  sparse/wrong Wayland a11y could mislead more than pixels. Must be measurable OFF vs ON (HI-17/§4).
- **Effort:** L on Wayland (AT-SPI path is real work, not a port); M if restricted to apps that already
  expose trees. Cua doc estimated M (2–3 d) for the predecessor's X11/AT-SPI context — treat as optimistic here.
- **USER MICRODECISIONS NEEDED:** **MD-13** element-table row cap + token budget per turn (OSWorld caps
  a11y at 10k tokens — propose far lower; user sets). **MD-14** `click #N` grammar alongside `click X Y`,
  or id-only when a table exists? **MD-15** marks on/off default (propose: OFF until §4 measurement justifies).

### HI-07 — Crop-zoom / second-look verification frame (look closely at where you clicked)
- **Problem:** One full-screen 2560×1600 PNG per command; a small button target is a few pixels after
  the vision encoder downscales (analysis-harness §15). The model cannot verify its landing spot
  (cursor hidden) except via side effects. ScreenSpot items (cropped, native size) score far above
  in-loop precision — the in-loop task is strictly harder and the harness gives no zoom tool.
- **Source patterns:** Analysis-harness §15 near-term fix (full frame + crop around the click point next turn);
  Agent-S worker trajectory windows ground on fresh screenshots per step; SeeClick/ScreenSpot native-size
  crops are the reason bench grounding exceeds in-loop grounding (model-failure-report §2.1).
- **Proposed shape:** Observation upgrade, no new verb: after an executor *click*, the next model turn
  receives the full frame **plus** a crop (e.g. centred on the click, fixed fraction of frame, upscaled)
  labelled with its grid extent (“crop: grid x 400–600, y 300–500”). Optionally a model-requested
  `look X Y` verb returning a crop without clicking — separate grammar decision (MD-17).
  Crop is evidence for HI-09 done-checks and HI-10 repeat detection (did the target change?).
- **Expected benefit:** Self-verification of clicks; re-click decisions based on the actual target area;
  plausibly the single biggest F-clicking aid that needs no a11y (§4 ranking).
- **Risks:** +1 image per click turn (tokens/latency at 32K — interacts with HI-18);
  crop centring on a wrong click wastes the turn looking at the wrong place (mitigate: crop is *in addition* to full frame).
- **Effort:** M.
- **USER MICRODECISIONS NEEDED:** **MD-16** crop size (fraction of frame), upscale factor, grid-extent
  labelling, and whether crop rides every click turn or only the first click per target. **MD-17** add a
  model-requested `look` verb, or crop-verify automatic-only (propose automatic-only first)?

### HI-08 — Coordinate snapping & candidate re-ranking (snap a near-miss onto the real element)
- **Problem:** Even a correctly identified target is emitted as approximate pixels; near-miss clicks land
  on neighbours (log-mining near-repeats ≤2 px; analysis §1 sub-cause (b): same button re-chosen despite a
  changed frame). For profile F this is the whole ballgame (§4): best perception, worst point placement.
- **Source patterns:** Agent-S architecture separates *referring expression* (worker) from *coordinate
  generation* (dedicated grounding model) + OCR word-box alignment for text (`grounding.py:248-343`) —
  the benchmark-proven split. WAA Navi+OmniParser detects elements then asks the LLM to choose among
  detected boxes (candidate selection over detection, not free coordinates). OSWorld SoM ids are the
  degenerate case (snap = the marked element's centre).
- **Proposed shape:** Executor-side post-processing of `click X Y`: if an element table exists (HI-06),
  snap the point to the nearest element centre within a radius, and report the snap
  (`clicked 1211 1040 (grid 473 650, snapped to #12 “2”)`); outside radius, click raw and say no snap.
  Stronger variant for measurement (§4): harness returns top-k nearby element candidates and lets the
  *model* pick by id next turn — costs a turn, so it is an eval-mode variant, not the default shape.
- **Expected benefit:** Converts ≤radius pixel error into exact element hits wherever a11y/OCR boxes exist;
  gives F a selection task (its strength) instead of a regression task (its weakness).
- **Risks:** Wrong snap is confident wrongness (mitigate: report snap visibly; radius cap MD-18;
  never snap across element kinds). Useless where no boxes exist (canvas apps) — must degrade to raw.
- **Effort:** M (with HI-06 boxes; S for OCR-box-only text targets).
- **USER MICRODECISIONS NEEDED:** **MD-18** snap radius (grid units) + minimum confidence/overlap rule;
  snap on/off default; may the harness snap silently in eval mode, or must every snap be visible in the
  observation (propose: always visible).

### HI-09 — Done-verification: `done_unverified` semantics + cheap refusal rules + per-task predicates
- **Problem:** `done` is accepted on the model's word alone (`brain.py` returns immediately; no predicate,
  no evidence channel). Evidence: corpus 4/4 runtime-unverified dones; mock `shortcut-claim` runtime-done
  4/4 ablations while scoring fail; live restricted-tools runtime-done **6/6 vs verb 1/6**; user run
  `20261225T235800` T7 premature done while the page was still loading. TODO HARNESS-REPORT-1:
  “independent done-verification predicates (runtime accepts any done unchecked, 4/4 in logs)”.
- **Source patterns:** Every benchmark harness scores independently of the agent's claim — OSWorld per-task
  getters/metrics, WorkArena `validate(page)`, AndroidWorld `is_successful(env)`, CUA P0-4 task-success
  metric. Predecessor `donecheck` (claim vs frontmost/a11y evidence, refuse-once-then-`unverified`) existed
  and was explicitly not ported (analysis §5).
- **Proposed shape (ladder, cheapest first):** (1) Result semantics: `done` becomes `done_unverified`
  in trace/summary unless a caller predicate passes; `BrainResult` distinguishes claimed vs verified.
  (2) Cheap refusal rules: refuse (once, with feedback asking for evidence or `wait` HI-01) a `done`
  whose own preceding commands include an executor ERROR (e.g. `cannot open`) unless the summary
  acknowledges the failure; refuse `done` immediately after `press enter`/navigation without an
  intervening settled frame showing the target state (loading guard). (3) Per-task predicates where
  evidence exists: process/window exists, terminal frame region OCR/diff, a11y value — caller-supplied.
  A second *model* verification call is explicitly NOT proposed by default (doubles inference; MD-21).
- **Expected benefit:** Wrong answers stop being believed — the single P0 in both v2 roadmaps;
  run-1 T7 becomes “wait and look” instead of a false completion report.
- **Risks:** False refusals of true dones → frustrating loops (predecessor's strict threshold failed 25
  legitimate scripted sessions and was reverted — calibrate on logged runs, refuse-once-then-accept-unverified).
- **Effort:** S for (1)+(2); L for (3) predicate library.
- **USER MICRODECISIONS NEEDED:** **MD-19** refusal rules list (propose the two cheap rules above; user
  edits) and refuse-count before accepting as unverified (propose 1). **MD-20** exit/reporting semantics:
  does an unverified done exit 0, and how is it worded to the user? **MD-21** is a second-model
  verification call ever allowed (propose: no, not without a separate explicit decision)?

### HI-10 — Repeat handling beyond the breaker (warn on 2nd, count near/non-consecutive, mixed turns)
- **Problem:** The F4 breaker (3 identical turns / 3 unchanged frames) exists and fired correctly in
  both live eval night-mode rows (2/24) and user run `20261226T013832` T5 — **working as designed**.
  What it cannot do: warn *before* the 3rd repeat, count near-repeats (≤2 px: 3 in corpus) or
  non-consecutive repeats (5 click-line occurrences; `click 473 650` ×5 in one run), or handle mixed
  turns (breaker keys on the whole turn's ok-command tuple — H8 edge case, mixed-turn unit case pending).
  10 identical consecutive repeats in 57 turns pre-breaker; 3/5 calculator runs burned the full budget.
- **Source patterns:** Analysis §1 fix (warn-and-feed-back on 2nd identical, stop on 3rd; frame-hash-aware
  variant: same command + unchanged frame = stuck, same command + changed frame = possibly legit);
  predecessor guards (batch-repeat counting, changed-frame streaks) as the reference implementation.
  Agent-S worker reflection is the benchmark analogue of “notice and change strategy”, at model cost.
- **Proposed shape:** Keep the 3-stop breaker untouched. Add: (a) on the 2nd consecutive identical
  command, inject ONE observation (“you just sent this; the screen [changed/did not change]; choose a
  different action, `wait` (HI-01), scroll (HI-02), or finish honestly”); (b) count near-repeats
  (same verb, coords within MD-22 px) and non-consecutive repeats of the same line ≥MD-23 times,
  feeding them into the same warn path; (c) unit cases for mixed-turn tuples + frame-streak across
  frame-less turns (H8 verbatim). Frame-hash-aware tightening (command+frame joint key) only if (a)–(c)
  measure insufficient.
- **Expected benefit:** Recovers turns 3..N of a loop instead of merely amputating at 3; run-2's
  ctrl+tab spiral gets a strategy-change prompt at T4 (after 2nd repeat) while the task is still alive.
- **Risks:** Legitimate idempotent repeats (`=` twice, Page_Down scrolls) false-warned — warn is text
  only, never a silent skip (analysis §1 risk note). Warn text itself costs tokens.
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-22** near-repeat tolerance (grid px per axis; propose ≤2 as mined)
  and non-consecutive threshold (propose ≥3 occurrences/run). **MD-23** warn wording ownership (harness
  fixed text vs model-worded) and whether the 2nd-repeat warn is shown in DryRun eval rows too
  (it changes eval scores — label it).

### HI-11 — Frame freshness & stable settle (poll for change+stability, per-verb waits, skip `say` captures)
- **Problem:** Fixed `SETTLE_S=0.5` + fixed 1.5 s open sleep regardless of repaint (analysis §3, AUDIT-1 F6,
  H4). Pre-settle evidence: frame f0008 still showed pre-`=` state after the second `=`; post-settle n=1
  clean run. 0.5 s covers a calculator, not a browser launch. Every command including screen-neutral
  `say` pays a capture. Stale frames are a proven repeat-loop cause (log-mining era split: 10 identical
  + 3 near pre-fix, 0/0 in the single post-fix run).
- **Source patterns:** OSWorld fixed `pause=2` (the honest benchmark version of the same guess — worse
  latency, no stability check); WAA `pause=0.5`; cua-harness-design P0-2 `wait_stable(after_t,
  stable_frames=2, timeout_s=4)`; AUDIT-1 F6 poll proposal (min ~200 ms, max click/type ~2 s, open ~5 s).
  Predecessor `FrameRing.wait_stable` + content digests (byte-identical re-stamped buffers fooled the clock).
- **Proposed shape:** Replace fixed sleep with bounded polling: capture → brief wait → capture again →
  send when two consecutive frame hashes match (stable), or when a hard cap hits (“still changing” said
  in the observation). Per-verb caps (open ≫ click/type). Skip capture entirely for `say`/`done`.
  Hash is over pixels/content, not file bytes alone (predecessor duplicate-buffer lesson); clock-age of
  frame reported in the trace (freshness is then auditable, not assumed).
- **Expected benefit:** Fewer stale-frame repeats and fewer false “nothing happened” conclusions;
  common-case latency *drops* (fast apps settle in ~2 polls vs fixed 0.5 s + capture).
- **Risks:** +1 capture per action in the worst case (portal PNG ~seconds at 2560×1600 — the cost
  analysis §3 flags); animated screens (video, cursors, clocks) never go stable → always pay the cap.
  Cap discipline is the whole design (MD-24).
- **Effort:** S near-term (per-verb + skip-say); M for full stable-poll.
- **USER MICRODECISIONS NEEDED:** **MD-24** poll interval, stable-frames count (propose 2), and per-verb
  hard caps in seconds (propose audit values: click/type ~2 s, open ~5 s, `wait`-verb interactions per MD-1).
  **MD-25** “still changing at cap” behaviour: send latest frame with warning (propose) vs keep waiting.

### HI-12 — Consent restore token (persist portal approval; standing session option)
- **Problem:** Every live run opens fresh RemoteDesktop+ScreenCast sessions → GNOME dialogs per run,
  a human at the desk required (analysis §14; structurally 100% of `--live` starts). Unattended drive
  runs are impossible; a missed dialog looks exactly like a hang. Screenshot timeout 15 s landed (F7-partial);
  the token remainder is H5, deferred with an in-code blocker note since the fix-lane.
- **Source patterns:** AUDIT-1 F7 (persist+reuse under `state/` 0600 like aistackd's ScreenCast token,
  `persist_mode=2`); AGENTS §6 (token is the sanctioned mechanism, never bypass consent — one-time approval
  that persists; invalid/non-monitor token invalidated and retried once).
- **Proposed shape:** Persist the RemoteDesktop (and reuse ScreenCast) restore token at mode 0600;
  on start, present token; validate returned stream geometry against expectations (HI-21 assert);
  on invalid token, discard + one interactive retry. Trace records `consent: restored|fresh|waiting`
  so a consent hang is diagnosable from artifacts. Needs **one supervised live dialog cycle** with the
  user present — fake-only construction proves our dict, not GNOME acceptance (fix-lane blocker note verbatim).
  Standing-session-for-voice variant is a later, separate decision inside this entry.
- **Expected benefit:** Second and later runs in a sitting need no dialog; unattended retry/recovery possible.
- **Risks:** Stale token silently selecting the wrong source (mitigate: geometry assert + discard-once);
  token file is a credential-equivalent — 0600, never logged, never committed.
- **Effort:** M (mostly the supervised validation cycle, not the code).
- **USER MICRODECISIONS NEEDED:** **MD-26** token storage path/permissions (propose mirror aistackd:
  `state/portal-restore-token*` 0600) and whether RemoteDesktop and ScreenCast tokens are one file or two.
  **MD-27** schedule the supervised consent cycle (user must be present — this entry cannot proceed unattended).

### HI-13 — Parser hardening (range check, error kinds, prose-vs-rejected-verb, keyname-`type` guard)
- **Problem:** Latent traps, none exercised in-corpus except through prose: parser accepts **any integer**
  click coordinates (no 0–1000 check; 0 out-of-range in 33 corpus clicks only because the model behaved);
  `click` needs exactly 3 int tokens; parsing silently drops everything after the first `done`;
  fenced prose still parses line-by-line into errors; errored commands execute (as no-ops) alongside good
  ones in a mixed turn. Predecessor had `type "return"` → display `2+2return` → false done (one clean case;
  0 in new corpus, still unguarded — HI-22 carries the type/press half).
- **Source patterns:** Analysis §6 near-term (machine-readable error kind in observation) + §8 clamp;
  TODO HARNESS-REPORT-1 parser line verbatim (“click 0–1000 range check, reject key-name `type` args” —
  note: analysis §7 recommends *flag-not-reject* for keyname-type; the TODO line says reject. The conflict
  is real and is handed to the user as MD-29); bench strict parser gained its [0,1000] check in the loop
  (R2-m8/707c804) — the live path did not (H7).
- **Proposed shape:** (a) Range-validate click coords 0–1000, error names the range; clamp mapped pixel
  to `[0,w-1]×[0,h-1]` (HI-21 owns the mapping assert). (b) Machine-readable error kind per errored
  command (`[error: unknown-verb|bad-args|out-of-range|not-in-toolset]`) so HI-10 counting can escalate
  repeated identical parse errors instead of burning turns silently. (c) Distinguish “known verb,
  malformed/rejected” from “unknown prose” at the brain level — consumed by HI-15, produced here.
  (d) Record (in trace) lines dropped after `done` instead of silently discarding. Float-coord rounding /
  `click(500,500)` recovery heuristics are explicitly *optional* (analysis §6: guessing intent can be worse
  than an honest error) and only if MD-30 approves.
- **Expected benefit:** Out-of-range clicks become cheap, named errors; repeat parse errors become countable;
  the restricted-tools “speak the rejected command” failure becomes structurally impossible to confuse (with HI-15).
- **Risks:** Stricter grammar rejects replies the model currently gets away with (eval scores may drop
  before they rise — that drop is the measurement becoming honest, cf HI-17).
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-28** out-of-range policy: hard error (propose) vs clamp-to-edge.
  **MD-29** keyname-`type`: reject (TODO wording) vs execute-with-flag (analysis §7 wording) — pick one.
  **MD-30** recovery heuristics approved? (propose: none in v1). **MD-31** dropped-after-`done` lines:
  record-only (propose) or feed back as an error turn?

### HI-14 — Focus verification before typing/pressing (frontmost-app check, refuse on known mismatch)
- **Problem:** `type`/`press` post to whatever window happens to be focused; nothing checks (analysis §9).
  Corpus luck: the one live `type` (URL into Firefox, `20261223T234041` T3) worked because a fresh tab
  focuses its address bar. Predecessor real version: calculation typed into VS Code; blind key swipes.
  Run `20261226T013832` typed nothing, but its `ctrl+tab`s went to the *new* Brave precisely because
  focus was never verified against the task's “background Brave” premise.
- **Source patterns:** Cua P0-3 active-window check before every mutating action (refocus once, else refuse);
  predecessor `_focus_check` + drive-typing-requires-frontmost; analysis §9 (XWayland `_NET_ACTIVE_WINDOW`
  cheap read, honest `unknown` otherwise — degrade to warn, never refuse, on unknown).
- **Proposed shape:** Executor/brain query frontmost app/window title before `type`/`press` (and before
  `click` when HI-03 focus intent is known): if known and ≠ the run's target app (from `open`/HI-03),
  refocus once; if still mismatched, refuse with a named observation (`[error: wrong-focus]`, HI-19 shape);
  if unknown (native Wayland limits), proceed and say `focus: unknown` in the observation.
  Focused-app name also printed in every observation where cheap (model can self-correct).
- **Expected benefit:** Text stops landing in the wrong app silently — the predecessor's scariest failure class.
- **Risks:** On native Wayland the check may read `unknown` often (must warn-not-refuse or legitimate typing
  blocks); title-matching brittleness (browser tab titles change per page).
- **Effort:** M.
- **USER MICRODECISIONS NEEDED:** **MD-32** mismatch policy: refuse (propose, known-mismatch only) vs
  warn-and-type; refocus attempts = ? (propose 1). **MD-33** how the “target app” is known per run
  (last successful `open`? task text? caller-supplied?) — propose: last resolved `open` (HI-05), else unknown.

### HI-15 — Prose-as-answer split (task-aware answering; rejected verbs are errors, never speech)
- **Problem:** One rule covers three situations and fails two of them (analysis §4). Pre-`ea0a489` prose
  error-looped (`unknown command 'the'`, 2 corpus cases); post-fix prose silently terminates as a
  successful “answer” — right for Q&A, wrong for action tasks, and worst when the parser *rejected the
  model's only intended command*: mock restricted-tools spoke literal `click 500 500` and reported
  success; live restricted-tools runtime-done 6/6 (5 `stopped=answer`) vs verb 1/6. CLI maps both
  `answer` and `done` to exit 0. This is H2.
- **Source patterns:** Analysis §4 fix (known-verb-rejected ⇒ named error back to model; unknown prose ⇒
  answer only when caller declares answer-allowed, else bounded retry then honest stop); harness-v2 §5 P0-1.
- **Proposed shape:** Brain splits parse outcomes: (i) any *known-verb* line present but errored/rejected
  → error observation naming the verb, never synthesised `say`; (ii) pure unknown prose → answer path
  only if the run is declared answer-allowed (voice/Q&A caller flag), otherwise error-retry up to a
  bounded prose budget, then honest stop (`stopped="prose_budget"`, summary says so).
  Runtime `done` flag never set by the answer path for action tasks (HI-09 semantics consume this).
- **Expected benefit:** Restricted-tool ablations stop manufacturing fake successes; action tasks stop
  ending because the model narrated; Q&A tasks keep working.
- **Risks:** Behaviour change in the loop's most-touched path; a misdeclared answer-allowed flag silences
  real actions. Prose-budget exhaustion must be a visible stop, not a silent exit-0 (HI-20).
- **Effort:** S–M.
- **USER MICRODECISIONS NEEDED:** **MD-34** prose retry budget for action tasks (analysis proposes 2;
  user sets) and stop wording/exit code. **MD-35** who declares answer-allowed (CLI flag per run?
  voice-loop default?) and its default on the `run` CLI (propose: action-required default).

### HI-16 — Initial-frame decoupling + default-on (kill the frames-every-turn confound)
- **Problem:** The eval's `initial-frame` ablation is actually “frames every turn” (one shared `capture`
  callable drives initial + post-action frames; `image_sent` 6/6 only there, false elsewhere) — any
  live initial-frame delta is confounded (H1, analysis mock-confound-5, live-eval-runs). Separately,
  `brain.run`'s library default is still `initial_frame=False` (CLI paths fixed by `abb1527`); blind
  first turns produced confident invented descriptions in 7/8 live runs (corpus §2, incl. the
  byte-identical 335-char reply with and without an image).
- **Source patterns:** H1 verbatim; analysis §2 (default-on when capture present; optionally refuse a
  first-turn click with no prior frame).
- **Proposed shape:** Decouple in `brain.run`/evalharness: `initial_frame` (one frame with the task) and
  `per_action_frames` (frame per command) become independent switches; evalharness ablations use them
  separately and rows record both. Library default: `initial_frame=True` whenever `capture` is passed
  (fail loudly if capture set but initial frame declined). Optional blind-click guard as MD-37.
- **Expected benefit:** The next frame ablation measures what its label says (prerequisite for pricing
  HI-06/HI-07 aids); no caller can accidentally run blind again.
- **Risks:** Changing defaults changes historical eval comparability — old rows must stay labelled with
  the confound (they do, in live-eval-runs; do not rewrite them).
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-36** library default-on confirmed? (propose yes whenever capture present).
  **MD-37** blind-first-click guard: refuse-and-capture (propose) vs execute-with-warning?

### HI-17 — Live-grammar grounding accounting (bench JSON ≠ live `click X Y` — measure the live grammar)
- **Problem:** Bench strict requires whole-reply JSON `{"x":…,"y":…}`; the live parser executes only
  `click X Y` lines; neither parser accepts the other's output (H9, harness-v2 §3.4). So **no bench %
  is an executable click rate** in either direction — strict understates live-acceptance, lenient
  overstates strict-consumption. Every F-clicking aid (§4) is unmeasurable until this exists.
- **Source patterns:** H9 verbatim fix (“add `click X Y` to bench lenient as a named third accounting
  (‘live-grammar parse’), or run a ScreenSpot variant with the live prompt/grammar”); R3 audit.
- **Proposed shape:** Add a third, explicitly named accounting to the bench quality runner:
  a reply counts as live-parseable iff the *shipped live parser* accepts it as a valid `click`
  (0–1000 after HI-13). Headlines keep strict (consumability) + lenient (target choice) + live-grammar
  (executable-through-Freefall) as three labelled columns, never merged. Stronger variant (separate
  decision): a ScreenSpot pass driven through the real Freefall prompt (SYSTEM_LIVE + task message),
  scoring the executed DryRun click — that variant measures prompt+grammar+model jointly.
- **Expected benefit:** Grounding claims become quotable without a parser caveat paragraph;
  §4 F-aids get a before/after ruler that matches the product path.
- **Risks:** Three numbers invite cherry-picking — mitigate by fixed presentation order everywhere
  (strict headline, others provenance), same discipline as the I1 ruling.
- **Effort:** S (third accounting on existing raws where replies are stored); M (live-prompt variant, GPU-gated).
- **USER MICRODECISIONS NEEDED:** **MD-38** third-accounting now (on stored raws, CPU) vs live-prompt
  variant (GPU) vs both, and in what order? **MD-39** presentation rule locked: strict stays headline
  even where live-grammar scores higher?

### HI-18 — Context & image management in the loop (retention cap, compaction alignment, downscale gate)
- **Problem:** Full history incl. every screenshot re-sent every turn (8 images in history by turn 9;
  analysis §13, H6). At 32K the run walks into the provider limit as an *error*, not a budget stop.
  Bench evict-to-50% (measured −79% TTFT vs evict-one) exists only in the bench protocol. Context
  defaults frozen at 32K “for parity” despite measured maxima A 56K/B 100K/D 96K (AUDIT-1 F5 remainder).
- **Source patterns:** Analysis §13 (keep latest ± initial frame, placeholder text for evicted frames;
  evict-to-50%; downscale captures — predecessor sent 1280×800 JPEG, new brain sends native PNG);
  Agent-S 8-image trajectory window pruning (`worker.py:93-123`) as the benchmark analogue;
  harness-v2 §5 P2-12 (downscaling gated on strict ScreenSpot — 960×540 was equal-accuracy in bench).
- **Proposed shape:** (1) Image-retention cap in `brain.run`: at most K frames in history, older image
  parts replaced by text placeholders (“[earlier frame omitted — frame N]”). (2) Evict-to-50% compaction
  aligned with bench policy when history crosses a context fraction. (3) Optional frame downscale
  before send, gated on a strict-ScreenSpot A/B (small-icon risk is exactly the margin measured).
  Kept-frame policy interacts with HI-07 crops (latest+initial+crop?) — one policy table, owned here.
- **Expected benefit:** Long tasks (the LinkedIn/analytics class) stop dying at the context wall;
  per-turn latency stops growing linearly with turn count.
- **Risks:** Dropping frames removes re-readable evidence (mitigate: placeholders + latest±initial kept);
  compaction stalls (20–50 s at large ctx) move into the lived loop — must be visible stops, not errors.
- **Effort:** S–M retention cap; M–L compaction.
- **USER MICRODECISIONS NEEDED:** **MD-40** retained-image count K + which frames are exempt
  (propose latest + initial). **MD-41** compaction trigger (context fraction/tokens) and evict fraction
  (propose bench's 50%). **MD-42** downscale: allowed at all, and to what size — only after its ScreenSpot gate?

### HI-19 — Structured observations & readback (status suffixes now, Observation type later)
- **Problem:** Every executor outcome is an English string; `clicked …` is asserted unconditionally
  after posting, so a dropped portal post reads as success until the next frame (which, cursor hidden,
  doesn't show the pointer either) (analysis §12). No error counting exists, so identical errors recur
  until budget. `cannot open …` text happens to self-correct well (HI-05) — the channel works when
  informative and flails when it isn't.
- **Source patterns:** Analysis §12 (suffixes `[ok]`/`[error: portal|not-found|…]` near-term;
  `Observation` dataclass deeper); cua “parse errors turned into feedback”, frame-hash readback;
  HI-13 error kinds are the parse-side half of this entry.
- **Proposed shape:** Phase 1: every observation gains a machine-readable suffix
  (`[ok]`, `[error: not-found]`, `[error: portal]`, `[error: wrong-focus]` (HI-14), `[stale_target]`
  (HI-06)) — text stays model-readable, counters (HI-10) can key on the suffix.
  Phase 2 (separate approval): `Observation` dataclass (status, detail, frame path) returned by all
  executors (DryRun/Live/OSWorld) — touches three executors + recording; parity test catches drift.
- **Expected benefit:** Errors become countable and escalatable; success claims gain a readback habit
  the model can trust; HI-09/HI-10/HI-14 all consume this.
- **Risks:** Suffix verbosity on every turn (tokens); Phase-2 contract churn across executors.
- **Effort:** S phase 1; M phase 2.
- **USER MICRODECISIONS NEEDED:** **MD-43** suffix vocabulary (propose the five above; user prunes) and
  whether Phase 2 is wanted at all, or suffixes suffice permanently (propose: suffixes only, revisit on evidence).

### HI-20 — Observability completion (header + terminal trace entries, lazy ModelLog dir, budget-end summary)
- **Problem:** Traces lack task text, system prompt, and any terminal entry — run `20261223T234041`
  ends mid-task with crash/kill/budget indistinguishable (analysis §16). `ModelLog` creates its dir at
  construction, leaving 3 empty model-io dirs undiagnosable (log-mining). TODO HARNESS-REPORT-1 carries
  “budget-end summary on exhaustion; session-start line in model-io dirs” verbatim.
- **Source patterns:** Analysis §16 fix (header: task, prompt hash, live/dry, budgets, model, thinking;
  terminal: stopped reason, summary, error counts — both one-liners in `brain.run`); cua P0-5 durable
  structured logs + `run_summary`; predecessor durable run-log (not ported).
- **Proposed shape:** Emit a header trace entry at run start and a terminal entry in `finally`
  (stopped=`done|answer|budget|wall_time|no_progress|prose_budget`, summary, turns, error counts,
  repeat counts); on budget/wall exhaustion the terminal entry doubles as the honest budget-end summary
  surfaced to the user (not just the trace). Create the ModelLog directory lazily on first write;
  write a one-line session-start record (task hash, mode, budgets) as the first model-io artefact so
  an empty dir can never again mean “unknown”.
- **Expected benefit:** Every future mining pass (and audit) becomes trivial; exhaustion stops looking
  like success or silence. The R2–R4 loop audits repeatedly paid for exactly this missing provenance.
- **Risks:** ~zero (additive only). Header must not leak secrets into committed traces — task text is
  user text; note traces already carry full replies (existing posture, unchanged).
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-44** header/terminal field list (propose analysis §16 list) and
  user-visible exhaustion wording owner (harness-fixed sentence vs model-summarised — propose harness-fixed).

### HI-21 — Coordinate integrity: geometry assert (stream size + origin vs PNG vs display)
- **Problem:** Mapping verified correct on this single native monitor (`clicked 1211 1040 (grid 473 650)`,
  ×2.56/×1.6; 0 out-of-range clicks), but three size sources can silently disagree — xrandr display size
  (what `Live` uses), ScreenCast stream size+origin (what `Desktop` records), screenshot PNG size —
  and `Live._pixel` knows nothing of stream origin (analysis §8, H7). Predecessor's catastrophic version:
  downscaled frame size reported as monitor → every click at half coordinates. Earliest corpus run is
  consistent-with grid-as-pixels clicks (unproven, flagged as such).
- **Source patterns:** Analysis §8 fix (construct from stream size+origin, assert vs PNG, fail loudly);
  predecessor marker-test discipline (900,300 grid → 1801,601 px).
- **Proposed shape:** At session start, assert display == stream == PNG sizes (and origin accounted);
  on mismatch, fail loudly before any click (startup error, not wrong clicks). Observation keeps the
  existing mapped-pixel readout (`clicked px py (grid x y)`) — it is what made the corpus verifiable.
- **Expected benefit:** Converts the silent-mis-click class into a visible startup failure; protects
  HI-06/HI-07/HI-08 aids from being calibrated on a broken map.
- **Risks:** Assert too strict under fractional scaling/multi-monitor could block legitimate sessions —
  mismatch must be *reported with the three sizes*, and the override is a user decision (MD-45), not silent.
- **Effort:** S–M.
- **USER MICRODECISIONS NEEDED:** **MD-45** mismatch policy: hard-fail (propose) vs proceed-with-warning
  naming the divergent source; multi-monitor/scaled-display support in scope for v1 or single-monitor only?

### HI-22 — Type-vs-press guard (prompt sentence + keyname-`type` handling)
- **Problem:** `type "return"` types the letters; parser accepts silently. 0 instances in the new corpus
  (3 type/press commands, all correct) but one clean predecessor case (`2+2return` → false done) and no
  guard in the new prompt beyond verb definitions (analysis §7). The interaction with HI-09 (refuse done
  after suspicious input) is the point — alone it is a small entry.
- **Source patterns:** Predecessor fix `eafa58b` (prompt sentence: “press keys with `press KEY`, never type
  a key's name”); analysis §7 (flag-not-remap variant cannot corrupt a literal-text case).
- **Proposed shape:** Add the predecessor's sentence to both SYSTEM variants. Parser/executor: when
  `type` argument is exactly a known key name (`return|enter|tab|escape|space|backspace|ctrl+…`),
  behave per MD-29 (shared decision with HI-13: reject vs execute-with-flag). Remap-with-notice
  (execute as `press`) is the deepest variant and also gated by MD-29.
- **Expected benefit:** Closes a known false-success pathway for ~2 lines of prompt.
- **Risks:** Legitimate literal typing of the word “return” in a search box (flag variant is safe; reject/remap are not).
- **Effort:** S.
- **USER MICRODECISIONS NEEDED:** **MD-29** (shared with HI-13 — counted once in §8): reject vs flag vs remap.
  No additional decision beyond MD-29 for this entry.

### HI-23 — Extended pointer verbs (right-click, double-click, drag, move/hover, mouse-down/up)
- **Problem:** Current `click` is left-single only. Context menus, double-click-to-open, drag/selection,
  and hover-dependent UI are unreachable. **No failures in our corpus cite this** (0 instances) — entry
  exists purely on benchmark-pattern completeness; labelled pattern-only, lowest evidence tier.
- **Source patterns:** OSWorld `RIGHT_CLICK, DOUBLE_CLICK, DRAG_TO, MOVE_TO, MOUSE_DOWN/UP, CLICK(button,
  num_clicks)`; UI-TARS `left_double, right_single, drag, hover`; Agent-S ACI click variants.
- **Proposed shape:** Grammar extensions in benchmark order of likely need: `click X Y right|double`
  (suffix on existing verb, cheapest) → `drag X1 Y1 X2 Y2` → `move X Y` (hover, enables tooltip/menu
  reveal before a click). `MOUSE_DOWN/UP` split (held-button drags) only if a task class demands it.
  Each verb needs the same portal-capability probe discipline as HI-02 (MD-3 pattern).
- **Expected benefit:** Whole interaction classes unlock; suffix form keeps the prompt table short.
- **Risks:** Grammar growth before evidence (AGENTS §0 bare-bones: add only when something breaks —
  this entry should stay parked until a real task breaks on it).
- **Effort:** S per verb (suffix forms) to M (drag with settle between down/move/up).
- **USER MICRODECISIONS NEEDED:** **MD-46** which verbs, if any, enter v1 (propose: **none** until a
  task demonstrates need; right/double suffixes are the pre-approved shape *if* promoted).

### HI-24 — Independent task-success suite (per-task predicates + frozen suite v1; OSWorld-through-harness)
- **Problem:** No task-success metric for real CUA work exists: ScreenSpot measures grounding only,
  harness-eval is 6 scripted DryRun tasks (n=6, collided with HI-16/HI-17 confounds), OSWorld episodes
  n=0 (RAM-blocked; adapter exists, `OSWorldExecutor`). Cua gap #1, ranked first. Without predicates,
  HI-09's deeper ladder and any RSI evolution (§HI-26) have nothing to promote against.
- **Source patterns:** Cua P0-4 (task spec: instruction + setup/teardown + success check — AX text/file/
  URL-title/exit code — + runner reporting success/steps/wall per task); OSWorld per-task evaluators;
  WorkArena `validate()` + `cheat()` oracle separation; RSI Phase 0 (freeze suite v1, dev/held-out split,
  hashed items+scorers, tag harness H0 — prerequisite for any evolution).
- **Proposed shape:** Task-spec format + predicates library (frame-region check, file exists/content,
  window title, process running, URL) + an eval runner over a small scripted set on the *live* desktop
  (consent-gated) reporting success/steps/wall/tokens per task, labelled separate from raw-model OSWorld.
  OSWorld subset (smoke1→subset5) joins once RAM ≥ ~10 GiB available and the docker guest image is pulled
  (exact unblock in live-eval-runs §OSWorld) — through both stock agent and `OSWorldExecutor`, labelled apart.
- **Expected benefit:** “Did the harness improve?” becomes answerable; HI-09 predicates get a home; RSI unblocks.
- **Risks:** Predicate brittleness (title/text drift) → false fail/pass; live-desktop suite needs consent
  discipline per run (HI-12 interacts). Suite freeze discipline: never edit a frozen version silently.
- **Effort:** L (task spec + runner + first task set).
- **USER MICRODECISIONS NEEDED:** **MD-47** first task set contents/size (propose: the 6 harness-eval tasks
  made executable + calculator + a Brave/LinkedIn-shaped navigation task) and dev/held-out split rule.
  **MD-48** OSWorld subset timing gate (RAM threshold + image pull approval) — unblock when, not if, the
  user chooses.

### HI-25 — Completion of landed exceptions: thinking-through-harness ablation + streaming/stall timeout
- **Problem:** The thinking flag exists but the live axis (off/on/low/medium/xhigh *through* `brain.run`)
  was never run — live rows are all `off` (24/24 verified in model-io), while bench pricing shows
  thinking-on decode 45.3 vs 117.3 tok/s and growth TTFT ~3× (harness-v2 §3.5). Timeout is 600 s total
  + 1 retry; AUDIT-1 F3's completion form (streaming + no-token stall breaker + 3× backoff) was not adopted.
  F2's hazard remains: any path omitting the kwarg falls to template defaults (xhigh/high).
- **Source patterns:** AUDIT-1 F2/F3 recommendations verbatim; harness-v2 §5 P1-10; fix-lane-done (F2/F3 landed forms).
- **Proposed shape:** Measurement only first: evalharness `--live` thinking sweep (one ablation axis,
  recorded per row, GPU-gated, delta-labelled) before any live prompt-effect claim. Streaming/stall
  timeout: separate later decision (provider change, bigger blast radius) — designed here, not bundled
  with the measurement.
- **Expected benefit:** Prices the thinking dial where it will actually be used; prevents template-default
  surprises with evidence instead of folklore.
- **Risks:** Sweep costs GPU hours (delta-test: reuse bench numbers where the cell is unaffected);
  streaming changes the provider contract (all attempts model-logged discipline must survive).
- **Effort:** S measurement; M streaming.
- **USER MICRODECISIONS NEEDED:** **MD-49** sweep scope (which modes × which tasks) and GPU window.
  **MD-50** stall-breaker numbers if streaming is pursued (audit form: no-token ~90 s + 600 s total,
  3× retry 2/5/15 s — all user-settable, none adopted by default).

### HI-26 — RSI evolution layer over a frozen core (SIM ledger first; prompt-only evolution later)
- **Problem:** Not a failure — a parked direction (TODO Upcoming step 5). Manual harness changes today
  leave no predicted-vs-observed record, so “the harness improved” is unprovable across sessions, and
  prompt tweaks risk silent drift/bloat.
- **Source patterns:** `research/rsi-harness-research.md` §4 + `research/README.md`: RRSI (worktree
  candidates → critic screen → frozen-suite eval with noise floor → promote only if gain > noise and
  pays token cost); SIM ledger (component, hypothesis, predicted vs observed — cheapest highest-value
  first step); EnvHarness principle (verifier never evolves); DeepSeek `dsh` editability affordances.
  Phasing: freeze suite (HI-24) → SIM ledger → prompt-only dry-run evolution → skills/memory → bounded
  code (human-merged only). SpannerCG assessed not-relevant — explicitly not proposed.
- **Proposed shape:** Phase 0 = HI-24 suite v1 + harness H0 tag. Phase 1 = SIM ledger template applied
  to every manual prompt/config change from this inventory onward (each HI entry above, when implemented,
  gets a ledger record: hypothesis, predicted effect, observed). Phase 2+ only after Phases 0–1 prove out.
  Evolved values are *candidates with evidence*, never silent defaults (AGENTS §0 preserved structurally).
- **Expected benefit:** Improvements compound instead of being re-litigated; every other entry in this
  inventory gains a before/after record by construction.
- **Risks:** Benchmark overfitting, evaluator tampering, prompt bloat — countermeasures are the frozen
  suite + held-out split + critic + cost rule + human promotion, all in the research design; laptop-scale
  rounds are slow (GPU-exclusive), so rounds must stay small.
- **Effort:** S for Phase 1 (ledger only); L phases 2–4.
- **USER MICRODECISIONS NEEDED:** **MD-51** adopt the phasing + ledger format now (Phase 1 only,
  propose) or defer entirely until HI-24 lands? **MD-52** evolved-artifact scope per profile
  (shared vs per-profile) — decide before any Phase-2 round, not now.

---

## 3. Cross-cutting candidate — what was *not* made an entry (and why)

- **Determinism controls for eval** (temperature/seed/repeats, cua P1-8): real gap (live provider
  temp 0.2 vs bench greedy 0 — documented under F2) but it is a *measurement-protocol* knob, already
  surfaced by HI-17/HI-25 labelling discipline. If the user wants it as an entry, it is S and slots
  beside HI-25. Not counted in the inventory size.
- **OCR fallback elements** (cua P1-7, Agent-S text grounding): folded into HI-06/HI-08 as the
  no-a11y box source rather than a standalone entry.
- **Multi-frame observation / trajectory viewer** (cua P2-10/11): parked with HI-23 — no task evidence.
- **Screenshot/frame retention hygiene** (AUDIT-1 F12, Pictures orphans, unbounded `runs/frames`):
  real but minor and disk-plentiful; HI-20's provenance work partially covers diagnosis.
  One-line candidate if wanted: try/finally portal-file cleanup + keep-last-N prune (MD: retention N).

---

## 4. Profile F clicking — harness aids without changing the model (TODO Upcoming step 3)

**The inversion, corrected numbers (thinking-on, n=306 ScreenSpot-v2):** F (Qwen4-35B-A3B NVFP4 on
Basalt) has the best perception stack in the hallucination matrix (POPE 94.3 / MMVP 84.0 raw on,
with the I5 model+quant+engine confound and I11 TruthfulQA-A-rate caveats attached) and the **worst
clicking**: strict 68.0% (208/306, **57 parse errors**) vs D 87.3 / A 86.9; lenient targeting 79.7%,
**worst of five** (A 98.0). F-on targeting improved over its old-stack off number (69.6→79.7 lenient)
but trails ~19 points strict. Interpretation licensed by the data: F can *see and judge* reliably;
it cannot reliably *emit an exact point* (and 57/306 of its replies aren't even strict-parseable —
format, addressed by HI-17's accounting, not by aids). Decomposition matters: of F's strict gap to A
(58 items), parse failures are the larger share; targeting misses (lenient-wrong ≈ 62 items) are the rest.
Harness aids can only attack the targeting share (and, via HI-06 id-selection, convert format too).

**Which aids plausibly close the gap, ranked for F specifically:**

1. **HI-06 SoM marks + element-id selection (`click #N`).** Converts point-regression into
   *selection among numbered candidates* — exactly the perception-shaped task F is best at.
   OSWorld/WAA/VisualWebArena all demonstrate models performing better clicking marks than free pixels.
   If F's errors are “right element, approximate point”, id-selection should recover most of the
   lenient gap; if errors are “wrong element entirely”, it will not — that distinction is the measurement.
2. **HI-08 snap-to-element / candidate re-ranking.** Cheaper cousin of (1): F emits an approximate point;
   harness snaps within radius to the nearest detected element and reports it. Preserves the live
   `click X Y` grammar (no bench-format change) and directly monetises “close but off by a few pixels”.
   Agent-S's worker→grounder split is the same bet at architecture level.
3. **HI-07 crop-zoom second look.** F re-examines an enlarged crop around its own click and can correct
   next turn. Helps when the full-screen downscale is the binding constraint (small icons — F's lenient
   icon/text split should be checked in the §4 measurement). Costs a turn per correction.
4. **OCR text-box grounding (sub-part of HI-06/HI-08).** For text targets, snap to OCR word boxes
   (Agent-S `get_ocr_elements` alignment flow). Narrow but proven; F's text-target record makes this
   the cheapest first probe of the snap hypothesis.

**Measurement plan (no model change, delta-tested per TODO eval-speed principle):**

- **Ruler first (HI-17):** add the live-grammar accounting + re-score F's *stored* ScreenSpot raws
  (CPU, no GPU) to separate format-loss from targeting-loss per item. Then, GPU-gated, one F-on
  ScreenSpot pass **with SoM marks** (HI-06 eval-mode) scoring strict/lenient/live-grammar:
  success criterion pre-registered as “lenient targeting rises toward A/D (≥90%?) **or** id-selection
  accuracy ≥ lenient-point accuracy by a margin outside the McNemar noise band” — the exact bar is MD-53.
- **Snap radius sweep ( HI-08 eval-mode):** offline re-score of stored F points against element/OCR
  boxes per item image (CPU): how many lenient-misses fall within radius R of the correct element?
  This prices snap before any live code exists; a null result kills HI-08 cheaply for F.
- **Live check:** the scripted harness tasks (6, HI-16-fixed ablations) + HI-24's first live set,
  F vs A on identical tasks, aids OFF vs ON per aid (one variable at a time, n labelled, no % headlines
  at n=6 — report counts). A clicking improvement claim requires both ScreenSpot-targeting delta
  *and* no live-set regression.
- **Confound discipline:** F = model+NVFP4+Basalt (I5) — every F-aid result is “the F stack as served”,
  never “Qwen4”. Aids measured on F must also spot-check on A (an aid that only helps the weakest
  clicker and hurts the best is still informative, but must not ship globally on F-only evidence).

**USER MICRODECISIONS NEEDED (F-specific):** **MD-53** the pre-registered success bar for “aids help F”
(points + noise rule). **MD-54** measurement order approval: stored-raw re-score (CPU) → snap sweep (CPU)
→ SoM ScreenSpot pass (GPU) → live set (GPU+consent), each gated separately?

---

## 5. Prioritization DRAFT — ranked by leverage/effort (for auditors to attack)

> **DRAFT.** This ranking is the compiler's judgement call, explicitly offered for attack.
> Leverage = failures prevented per evidence; effort = S/M/L above. Dependencies noted.

1. **HI-05 app-name resolution** (S) — highest certainty in the inventory: 7/7 observed cold `open`s
   wasted turn 1; fix is pure resolution, no portal risk. Do first, alone, measure turn-1 success.
2. **HI-09 done semantics (ladder steps 1–2) + HI-15 prose split** (S–M pair) — stops false success
   being believed (run-1 T7; live 6/6-vs-1/6; mock 4/4). The v2 reports' joint P0. Needs MD-19/MD-34.
3. **HI-01 `wait`** (S) — trivial verb, unlocks the “page still loading” recovery that HI-09's refusal
   will demand; without it, refusal just dead-ends. Pair shipping with #2.
4. **HI-03 foreground-existing-window** (M, probe MD-5 first) — the only entry that fixes a task the
   user *explicitly set* and the system structurally cannot do (run 2). Ranked above scroll because
   evidence is observed failure, not task-implied.
5. **HI-11 stable settle** (S–M) — attacks the original repeat-loop cause; predecessor design exists.
6. **HI-10 warn-on-2nd-repeat completion** (S) — completes the breaker that already works; cheap,
   recovers live runs mid-loop (run 2 would get its strategy prompt at T4).
7. **HI-20 observability header/terminal** (S) — ~zero risk, pays for itself in every later audit;
   ranked here only because it prevents no user-visible failure directly.
8. **HI-16 decoupling + HI-17 live-grammar accounting** (S + S–M) — measurement honesty prerequisites:
   without them, every aid claim in §4 and every frame claim is contestable. Ship before HI-06/07/08.
9. **HI-02 scroll** (S–M, probe MD-3) — unlocks a task class, but no observed attempt yet (both user
   runs died earlier); probe result decides whether it is a verb or prompt idioms (HI-04).
10. **HI-06/07/08 F-aids as one measured workstream** (M–L, §4 plan) — TODO step 3's core question;
    sequenced after #8 so the ruler exists. HI-08 snap-sweep (CPU, on stored raws) can start immediately.
11. **HI-14 focus verification** (M) + **HI-04 shortcut semantics** (S, probe-gated) — safety pair;
    HI-14's value rises once HI-03 makes “target window” well-defined.
12. **HI-13 parser + HI-21 geometry assert + HI-22 type/press** (S–M bundle) — correctness hygiene;
    bundle because they share MD-28/29/45 decisions and one test pass.
13. **HI-18 context/image management** (S–M→M–L) — necessary for long tasks, but nothing live has yet
    died at the context wall (runs die earlier); grows in rank as HI-01/02/03 make longer tasks possible.
14. **HI-12 restore token** (M + one supervised session) — daily friction × every run, but gated on
    user presence (MD-27); schedule opportunistically, not by rank.
15. **HI-24 suite + predicates** (L) — the structural prerequisite for HI-09-step-3 and HI-26;
    start its task-spec design early (cheap), run it late.
16. **HI-25 thinking sweep** (S measurement) — valuable pricing, zero user-visible change; GPU-time is
    the real cost, schedule in a gap.
17. **HI-19 structured observations phase 1** (S) — enabler for HI-10/HI-14 counting; phase 2 parked.
18. **HI-23 extended pointer verbs** (parked) — no evidence; AGENTS §0 says wait until something breaks.
19. **HI-26 RSI phases 2–4** (parked behind HI-24; Phase-1 ledger can start with #1's commit).

**Explicitly attacked assumptions auditors should test:** (a) #2 before #5 — is false-done really more
leverage than stale frames, given stale frames *cause* repeats that cause false dones?
(b) #4 above #9 — is run-2 representative or a one-off task phrasing? (c) #10 after #8 delays the
user's named step-3 question behind measurement hygiene — is that sequencing worth it?
(d) HI-07 crop ranked inside #10 but might beat SoM for F if Wayland a11y is as sparse as the
predecessor saw — the CPU snap-sweep (§4) is designed to answer this before the ranking hardens.

---

## 6. Source-to-entry mapping (audit trail)

| Source candidate | Disposition |
|---|---|
| H1 initial-frame = frames-every-turn | HI-16 |
| H2 prose-as-answer conflation | HI-15 (+HI-09 semantics) |
| H3 done unverified | HI-09 |
| H4 fixed settle / F6 | HI-11 |
| H5 consent, no restore token / F7 remainder | HI-12 |
| H6 no compaction / image pruning (+F5 32K defaults) | HI-18 |
| H7 unclamped coords, size-source split | HI-13(a) + HI-21 |
| H8 breaker mixed-turn edges | HI-10(c) |
| H9 bench grammar ≠ live grammar | HI-17 |
| AUDIT-1 F3 completion (streaming/stall), F2 completion (thinking-through-harness) | HI-25 |
| AUDIT-1 F4 completion (warn-on-2nd etc.) | HI-10 |
| analysis-harness §1 repeats | HI-10 |
| §2 blind first turn | HI-16 |
| §3 stale frames | HI-11 (+HI-01) |
| §4 prose | HI-15 |
| §5 false done | HI-09 |
| §6 parse errors | HI-13 |
| §7 type-vs-press | HI-22 |
| §8 coordinate traps | HI-21 (+HI-13a) |
| §9 focus | HI-14 (+HI-03) |
| §10 budget exhaustion silent | HI-20 (terminal entry + summary) |
| §11 app-name guessing | HI-05 |
| §12 errors-as-text | HI-19 |
| §13 context growth | HI-18 |
| §14 consent | HI-12 |
| §15 no a11y/SoM/crop | HI-06, HI-07 |
| §16 observability | HI-20 |
| TODO HARNESS-REPORT-1 line (all clauses) | HI-10, HI-09, HI-05, HI-13, HI-15, HI-20, HI-07(crop-verify in log-mining era terms) |
| cua P0-1 SoM | HI-06 |
| cua P0-2 stable settle | HI-11 |
| cua P0-3 active-window check | HI-14 |
| cua P0-4 task-success metric | HI-24 (+HI-09) |
| cua P0-5 durable logs | HI-20 |
| cua P1-6 budgets | landed (F4); completion HI-10 |
| cua P1-7 OCR fallback / ids-first | folded into HI-06/HI-08 (§3) |
| cua P1-8 determinism | §3 note (not an entry) |
| cua P1-9 stale-target retry | HI-06 (`stale_target` shape) |
| OSWorld WAIT / SCROLL / HOTKEY / RIGHT/DOUBLE/DRAG set | HI-01, HI-02, HI-04, HI-23 |
| UI-TARS wait()/scroll()/hotkey | HI-01, HI-02, HI-04 |
| Agent-S grounding split, OCR, reflection, trajectory cap | HI-08, HI-06, HI-18, HI-10 (analogue) |
| WAA UIA tree + SoM origin, pause=0.5 | HI-06, HI-11 (contrast) |
| WorkArena validate()/cheat() | HI-24, HI-09 |
| RSI §4 evolution layer / SIM | HI-26 |
| User run 20261225T235800 T7 premature done | HI-09 (+HI-01, HI-11) |
| User run 20261226T013832 foreground failure | HI-03 (+HI-05, HI-04, HI-14) |
| User run ctrl+tab ×3 → breaker | HI-10 (working-as-designed + warn completion), HI-04 |

## 7. What this inventory deliberately is not

No code, no prompt text finalised, no thresholds chosen. Every number in an MD flag is a *proposal
for the user to set*, per AGENTS §0 — several sources propose their own values (flagged inline);
where sources conflict (MD-29 reject-vs-flag), both wordings are shown and the user picks.
Effort guesses are compiler estimates from the cited designs, not commitments.

## 8. Microdecision register (counted)

54 numbered decisions MD-1…MD-54 (MD-29 shared by HI-13/HI-22, counted once). By entry:
HI-01: MD-1,2 · HI-02: MD-3,4 · HI-03: MD-5,6,7 · HI-04: MD-8,9,10 · HI-05: MD-11,12 ·
HI-06: MD-13,14,15 · HI-07: MD-16,17 · HI-08: MD-18 · HI-09: MD-19,20,21 · HI-10: MD-22,23 ·
HI-11: MD-24,25 · HI-12: MD-26,27 · HI-13: MD-28,29,30,31 · HI-14: MD-32,33 · HI-15: MD-34,35 ·
HI-16: MD-36,37 · HI-17: MD-38,39 · HI-18: MD-40,41,42 · HI-19: MD-43 · HI-20: MD-44 ·
HI-21: MD-45 · HI-22: (MD-29 shared) · HI-23: MD-46 · HI-24: MD-47,48 · HI-25: MD-49,50 ·
HI-26: MD-51,52 · §4 F-specific: MD-53,54.
Probes requiring the user's desktop/presence/approval to even *measure*: MD-3, MD-5, MD-8, MD-27.
