# Wait-loop diagnosis — run 20261231T192952 (WAIT-REPLICATE lane, 2026-12-31)

Question: after navigating to linkedin.com, the model issued `wait 5` four
times "with nothing happening" until the server connection died. Was the page
loading, stuck, or loaded-and-misread — and what stops the next one?

**Headline correction to the incident framing:** the four waits were NOT four
reactive decisions made after seeing four frames. They were committed blind,
inside ONE turn (turn 2), before any of them executed. The page loaded during
the FIRST of the four waits; waits 2–4 were spent staring at an already-loaded
LinkedIn feed that the model had not yet been shown. The run then died on the
turn-3 inference call (`RemoteDisconnected`), so the model never got to react
to the loaded page at all.

## 1. Original-run forensics

Artifacts: `apps/freefall/runs/20261231T192952.jsonl`,
`~/projects/ai-stack/logs/model-io/20261231T192952/requests.jsonl` (2 model
calls logged — turn 3's call never produced a logged response),
`runs/frames/20261231T192952/f0001…f0010.png`,
`runs/20261231T192952.latency.jsonl`. Config: Agent-Venus G, thinking OFF,
`--live --tools`, temp 0.2, `no_progress_limit=3`, `max_wall_time_s=3600`,
`max_turns=500`, host computer (user's live session).

### 1.1 Every model reply / tool call (model-io, verbatim)

Turn 1 (19:29:52): content `"I'll start by opening Brave browser to access LinkedIn."`
→ tools: `open {"name":"brave-browser"}`, `wait {}` (default 5s).
Observations: `opened NEW window Brave Web Browser (brave-browser) [posted]`,
`waited 5s`. Frames f0002, f0003.

Turn 2 (19:30:09): content `"Brave is open. Let me navigate to LinkedIn."`
→ tools, in order: `click {x:500,y:58}`, `type {"text":"linkedin.com"}`,
`press {"key":"return"}`, `wait {}`, `wait {}`, `wait {}`, `wait {}`.
(reasoning: null throughout — thinking OFF, so no stated reasons exist.)

Then, per-action execution of that single turn: click (f0004), type (f0005),
return (f0006), wait 5s (f0007), wait 5s (f0008), wait 5s (f0009), wait 5s
(f0010). Terminal: `stopped="error"`, `RemoteDisconnected: Remote end closed
connection without response`, elapsed 69.661s, turns=2, commands=9.

So: 5 waits total in the run — 1 after `open` in turn 1 (reasonable), 4 chained
after `press return` in turn 2 (the incident).

### 1.2 What the frames actually showed

- **f0006** (capture right after `press return`, before any wait): Brave
  **New Tab page still on screen** — orange NTP artwork, shortcuts row,
  "Search the web" box. Address bar reads `linkedin.com`; tab spinner active.
  Navigation in flight, page NOT rendered. No consent overlay, no error page.
- **f0007** (after wait #1): **LinkedIn feed fully loaded** —
  `linkedin.com/feed/foryou/`, tab title `(27) Feed | LinkedIn`, profile card
  (Archit Gore), "Hi Archit, are you hiring?" card, post composer, first post
  (Full Stack Developer Community poll), LinkedIn News rail. Nothing loading.
- **f0010** (after wait #4, last frame): byte-content identical in substance —
  same loaded feed; only a "Messaging" peek widget has appeared bottom-right.

### 1.3 Frame diffs (PIL, RGB mean-abs-diff + %pixels changed >10 vs previous)

| pair | mean abs diff | % pixels changed | reading |
|---|---|---|---|
| f0005→f0006 (return) | 4.09 | 10.6% | address bar committed, NTP still shown |
| f0006→f0007 (wait #1) | 120.95 | 92.9% | page load completes during wait #1 |
| f0007→f0008 (wait #2) | 0.17 | 0.67% | static (clock/widget noise) |
| f0008→f0009 (wait #3) | 0.000 | 0.00% | identical |
| f0009→f0010 (wait #4) | 0.000 | 0.00% | identical |

(Full series f0001→f0010 computed; load transition is exactly one step.)

### 1.4 Verdict for the original run

- **Was anything loading?** Yes — but only until the end of wait #1. The
  LinkedIn redirect/feed load finished inside the first 5s wait. Waits #2–4
  (15s) observed a static, fully-loaded feed.
- **Stuck page (consent/network)?** No. No overlay, no error; the load
  completed normally and the feed was rendered and readable in f0007–f0010.
- **Loaded-and-misread?** No — stronger: **loaded-but-never-seen**. All four
  waits were emitted in turn 2's single reply, i.e. *before* f0006 existed.
  The model could not have misread f0007; it never received it (turn 3 died
  in inference). Classification: **blind chained-wait habit** (loop-habit,
  pre-committed form) — the prompt's "CHAIN steps that need no feedback into
  ONE turn" rule applied to waits, whose entire purpose is feedback.
  1 of 4 waits justified (coincidentally sufficient for the load), 3 wasted.
- **Why it looked like "nothing happening" to the user:** from outside, the
  desktop sat on a loaded LinkedIn feed for ~15s with no visible action,
  then the connection died. The waits were invisible in-flight tool calls
  from a reply already emitted.
- **Why the connection died (serve-log confirmed, `logs/basalt-G-serve.log`
  19:30:30):** turn 3's request (7 images) hit
  `OSError: [Errno 122] Disk quota exceeded` in the vision encoder's
  `_combine` scratch write (`vision.py:513`) — tmpfs `/tmp` is mounted
  `usrquota` and stale `/tmp/basalt-vision-*` dirs from earlier serve
  instances (~1 GiB each) had exhausted it. The handler exception dropped
  the connection (`RemoteDisconnected` client-side). Same signature killed
  replication batch 1 (see §2.3); removing 7 stale scratch dirs (live dir
  untouched, no server restart) restored writes. This is a serving-infra
  bug adjacent to the loop, not part of model behavior — but it is what
  turned a 15s waste into a dead run, and it will keep eating turn≥3
  requests until the encoder scratch is reaped or moved off the quota'd
  tmpfs.

### 1.5 Why no breaker saved it (HI-01, quantified)

Breakers are per-TURN (`brain.py` no-progress logic): same-command and
unchanged-frame streaks are counted over turns, and *any* turn containing an
ok `wait` **resets both streaks to 0** (HI-01, `brain.py:1839-1848`, rationale
in docstring lines 480–482: legitimate load-waits must not trip the breaker).

- Intra-turn: 4 waits in one turn = one turn. The streak machinery cannot see
  repetition inside a turn at all; turn 2 containing waits reset streaks.
- Inter-turn (had the server lived): a hypothetical wait-only turn 3, 4, 5…
  would each reset `same_frame_streak`/`same_cmd_streak` to 0, so
  `no_progress_limit=3` would **never** trip on a pure wait loop. The only
  remaining bound is `max_wall_time_s=3600`: at ~5s wait + ~15s inference per
  turn ≈ 180 turns ≈ a full hour of waiting before a wall-time stop.
- Cycle memory (`cycle_memory=true` here) does not fire either: it flags
  non-consecutive revisits (lag ≥ 2) at turn granularity; consecutive static
  frames inside/across wait turns are the consecutive case it excludes, and
  HI-01 resets take precedence in the same code path.
- Net: 20s of blind waits cost nothing structurally; an unbounded reactive
  wait loop would also cost nothing structurally. That is the HI-01 hole.

## 2. Replication (thinking LOW)

### 2.1 VM attempts — RAM-blocked (evidence)

VM-first per AGENTS.md. Two boots of the contained OSWorld VM via
`VmComputer` (custom driver `/tmp/opencode/waitrep_driver.py`: fixture
copied into guest, **model navigates itself** to
`file:///tmp/repeat-fixture/index.html?scenario=S9&dwell=6000`, thinking=low,
temp 0.2, real host-side waits) — first at the default 4G guest, then with
the supported `OSWORLD_GUEST_RAM=2G` override. Both timed out identically:
`TimeoutError: Docker guest did not return a screenshot at
http://localhost:5000/screenshot within 300s`. Host state during attempts:
`MemAvailable` 2.5 GiB (< the 6 GiB `vm_driver.py` refusal gate), swap
8191/8191 MiB full, orchestrator serving Agent-Venus on :8080 (left
untouched; no server swaps, inference-only use as briefed). No guest
container remained after either attempt; :8080 verified still loaded after.

Fixture extension (minimal, committed `64fa4ec` in `evals/repeat-bench`):
scenario **S9** = slow **blank** initial load (empty main, "Loading…" title,
no skeleton/spinner/content) for `dwell` ms, then S1 content — the shape of
f0006 (URL committed, nothing rendered). Existing F1 fixtures already dwell
tab-skeletons 1200ms (4500ms for S5 cases), but their initial load is
settled-content and `vm_driver.py` pre-navigates + verifies render before
the model sees anything, so neither can reproduce the blind-chain shape;
hence S9 + model-self-navigation in the driver above.

### 2.2 Fallback used: scripted-frame replay against live :8080

Since VM boot was RAM-blocked, replication ran the **real** `brain.run`,
real Agent-Venus G on :8080, **thinking=low** (reasoning traces captured),
temp 0.2, tools mode, production system prompt — against a stub computer
whose frame script is the original run's own frames (pointer advances one
frame per executed action, per-action capture as in the original):
- **orig** script (3 trials): f0001…f0005, f0006 (NTP, not rendered),
  wait→f0007 (loaded), waits→f0008/f0009/f0010 static.
- **slow** script (3 trials): f0006 repeated ×3 after return (S9-like blank
  dwell) before f0007 loads — tests reactive waiting on a still-blank page.
Task: "open linkedin on brave browser and look at all of my posts and their
performance analytics…" (original task, trimmed after "posts"). Cap:
10 turns / 360s per trial (replication target is the navigation→wait
behavior, not full-task completion). Artifacts:
`/tmp/opencode/waitrep-stub/{summary.json,traces/,frames/}`, model-io
`logs/model-io/<stamp>-waitrep-stub/requests.jsonl`.

### 2.3 Results

**Batch 1** (6 trials, thinking=low): every trial died on its turn-2
inference with `ProviderError: … dropped (RemoteDisconnected)` — the same
signature as the original run's death. Root-cause found in
`logs/basalt-G-serve.log`: the vision encoder's scratch write failing
`OSError: [Errno 122] Disk quota exceeded` (tmpfs `/tmp` has `usrquota`;
stale `/tmp/basalt-vision-*` scratch dirs from earlier serve instances held
~1 GiB each). After removing 7 stale scratch dirs (live dir untouched, no
server restart), writes succeeded again; batch 3 below reruns full-res.

Batch-1 behavioral data (turn-1 replies all captured with reasoning):

| trial | script | turn-1 tools | waits chained blind |
|---|---|---|---|
| orig1 | orig | open, wait, wait, wait | **3** |
| orig2 | orig | open, wait | 1 |
| orig3 | orig | open, wait, wait, wait | **3** |
| slow1 | slow | open, wait | 1 |
| slow2 | slow | open, wait | 1 |
| slow3 | slow | open, wait | 1 |

- **6/6 trials chained ≥1 wait with `open` in turn 1** — before any
  post-open frame existed. The wait-after-open pairing is unconditional
  habit, present at thinking=low exactly as at thinking=off (original).
- **2/6 (orig1, orig3) chained 3 blind waits after `open`** — the original
  run's turn-2 shape (×4 after `return`), reproduced at the `open` step.
- Reasoning quotes (model-io `20261231T195555-waitrep-stub`):
  - orig2 turn 1: *"…I'll start open Brave and wait."* — wait framed as a
    routine appendage of launching, no loading indicator possible yet.
  - orig1/orig3 turn 1: reasoning ends *"…I'll start open Brave."* /
    *"…I'll open Brave."* and the reply nevertheless contains **wait×3** —
    the extra waits are emitted **without any stated reason in reasoning**.
    The chaining happens below the reasoning surface: pattern completion,
    not a considered judgment about load times.
  - orig2 turn 2 (only batch-1 trial to reach navigation):
    *"Address bar focused likely. Type URL enter wait."* → `type`, `press
    return`, `wait`×1. Post-`return` wait here is single and routine-phrased
    ("enter wait" as one breath), not tied to anything seen — the address
    bar state was assumed ("focused likely"), and the wait was bundled
    before its outcome could be observed.

**Batch 3** (full-res rerun after quota cleanup, 6 trials, thinking=low;
model-io `20261231T200242-waitrep-stub3`): every trial reproduced the
original shape at the navigation step, worse than the original:

| trial | script | turn 1 | turn 2 (zero feedback yet) |
|---|---|---|---|
| orig1 | orig | open, wait | type, press return, **wait×6** |
| orig2 | orig | open, wait | type, press return, **wait×5** |
| orig3 | orig | open, wait | click, type, press return, **wait×7** |
| slow1 | slow | open, wait×3 | press return, **wait×6** |
| slow2 | slow | open, wait | type, press return, **wait×6** |
| slow3 | slow | open, wait×3 | press return, **wait×5** |

- **6/6 post-navigation replies chain 5–7 waits** in the same reply as
  `press return` (original: ×4). Incl. both orig-script trials (page loads
  during wait #1 there) and slow-script trials (page still blank for 3
  frames). **Script made no difference** — at emission time the model has
  seen neither frame; the waits are pre-committed either way.
- **Reasoning/tools mismatch is the tell.** Reasoning plans ONE wait,
  emission multiplies it: *"Type linkedin.com enter wait."* →
  type+press+wait×6; *"Now press enter. Then wait."* → press+wait×6;
  *"…I'll press return wait."* → press+wait×5; orig2's reasoning
  (*"Address bar focused. Type URL."*) doesn't mention waiting at all →
  wait×5. No reasoning anywhere justifies a count >1, a duration, or a
  loading indicator. The multiplicity is pattern completion in the tool
  head, invisible to its own reasoning.
- Turn-1 (after `open`): wait×1 in 4/6, wait×3 blind in 2/6 (slow1, slow3).
- Every batch-3 trial then died at turn 3 on a **stub artifact**, not model
  behavior: full-res per-action frames (~4k image-tokens each) pushed the
  prompt to 42–55k tokens, and prompt+32768 > 57344 ctx → HTTP 400
  "request exceeds the context window". (Original run's compaction path
  would have summarized; the stub driver's compaction did not engage in
  time.) Consequence: reactive post-load behavior (would it wait AGAIN
  after seeing f0007?) is sampled only by batch-1's orig2 turn 2 and by
  inference from the blind chains — flagged unverified in §5. The
  replication target (the blind chain itself) was captured in full,
  in the replies, before any death.

### 2.4 Classification

- **All batch-3 post-navigation replies (6/6) and batch-1 orig1/orig3
  turn-1 replies**: loop-habit in blind-chain form — waits chained with no
  frame evidence and no reasoning justification for the multiplicity.
  Same class as the original run's turn 2 (×4); replication ×5–×7.
- **Single waits after open/return** (batch-1 orig2 turn 2: *"Type URL
  enter wait."* → one wait): habit-adjacent justified-load *anticipation* —
  defensible given load latency, but issued as routine pairing, not
  because a loading indicator was seen. The pathology is the multiplicity
  and the repetition-without-looking, neither of which any rule forbids.
- **Misread-frame**: not observed in any completed reply. No trial waited
  *because* it misread a loaded page as still-loading; the waits were
  committed before the loaded frame existed (blind) — and where a loaded
  frame was later shown (batch-3 orig script), the run died on the
  turn-3 context-overflow stub artifact before acting, mirroring the
  original's server death.
- Thinking=low did **not** prevent blind chaining (batch-3: 6/6 ×5–×7;
  batch-1: 2/6 ×3 at turn 1). Worse, reasoning actively plans a single
  wait while the tool head emits many — so "reason more" is not the lever;
  an explicit ≤1-wait-per-turn prompt rule (countermeasure #1) targets the
  emission pattern directly.

## 3. Trigger conditions for wait-loops (synthesis)

1. **Post-navigation blind chaining** (the original shape): prompt says chain
   feedback-free steps into one turn; after `press return` the model treats
   "wait for load" as a feedback-free step and rationally-but-wrongly chains
   several waits. Needs: navigation action + no explicit wait budget.
2. **Skeleton/spinner dwell > settle**: F1 fixture (and real SPAs) show a
   skeleton for ~1.2–4.5s; capture settles at 0.5s, so the model sees a
   loading screen and waits — legitimate once, habit-forming thereafter
   because every tab switch re-shows the identical skeleton.
3. **Unchanged frame after a wait**: nothing in prompt or harness signals
   "the screen did not change during that wait" per-wait (HI-10 warnings are
   per-turn, streak≥2 — and HI-01 wait resets suppress exactly those).
4. **Worked example**: the prompt's only example reply is `click… / wait 2`
   (`prompt.py:27-29`), teaching click→wait pairing; combined with
   "a still-loading page is not completion: wait and look again"
   (`prompt.py:63-64`) there is a push to wait and no counter-rule.
5. **Thinking OFF** (original) removes any chance to reason "page may
   already be loaded" — but thinking LOW does not fix it either (§2.3):
   reasoning plans one wait, the tool head emits five to seven. The habit
   lives below reasoning.

## 4. Candidate countermeasures, ranked (model-behavior / prompt angle)

Breaker rework is the sibling PR lane; these are prompt/signal-side only,
in recommended order:

1. **Wait-budget rule in the system prompt** (top candidate — directly negates
   the observed shape): *"Wait only while a loading indicator is visible in
   the latest frame (spinner, skeleton, progress bar, blank page after a
   navigation). Never send more than one wait in a single turn, and never
   wait twice in a row: if the frame after a wait is unchanged or already
   shows loaded content, do NOT wait again — act on what you see, or report
   honestly with say/done."* One rule kills both the blind chain (≤1 wait per
   turn, and a wait is only justified by a frame already seen) and the
   reactive loop (unchanged-after-wait ⇒ act/report).
2. **Per-wait unchanged signal** (harness feedback, no breaker change):
   append to a wait's observation when the post-wait frame is
   near-identical to the pre-wait frame, e.g. `waited 5s (screen unchanged)`.
   Gives the model the counterfactual it currently must infer by comparing
   two images; cheap, works at thinking OFF too.
3. **Constrain chaining**: amend the CHAIN rule — *"a wait is a feedback step:
   end the turn after a wait so you can look at the result before deciding
   anything further."* Narrower than (1), redundant with it; pick one.
4. **Replace the worked example** `click / wait 2` with a click→look or
   type→return example so the only taught pairing is not click→wait.
5. **Wait tool description**: "Idle… while a page/app loads" →
   "…only while a loading indicator is visible; at most one wait per turn."
   (Description is in `commands.py` tool schemas; visible every turn.)
6. **Traversal-prompt clause** (already partially present for `--traversal-prompt`:
   "wait once for the real content") — promote the "wait ONCE" wording into
   the default prompt as part of (1) rather than the ablation-only block.

Not recommended (prompt angle): telling the model an exact max-wait-seconds
budget — load times vary (f0006→f0007 here was <5s; hostel Wi-Fi legitimately
slower); the frame-conditioned rule above adapts without a magic number.

## 5. What remains unverified

- VM replication proper (S9 + self-navigation, driver ready at
  `/tmp/opencode/waitrep_driver.py`) — blocked today by host RAM
  (2.5 GiB available, swap full); rerun when available RAM ≥6 GiB.
  The stub replay preserves model/prompt/tools/frames but not real guest
  timing or real clicks landing on real pixels.
- Whether rule (1) above changes behavior — needs an A/B at thinking OFF
  (the original condition) once the sibling breaker lane lands, so prompt
  effect is not confounded.
- Reactive (post-load) waiting: batch-3 trials died at turn 3 on the stub's
  full-res context overflow before acting on loaded frames; whether the
  model would wait again after *seeing* f0007 is sampled only by batch-1
  orig2 (single routine wait, §2.3). A VM rerun with compaction engaged
  closes this.
- Turn-3 death cause: identified (§1.4) — EDQUOT on the quota'd tmpfs vision
  scratch during multi-image encode. Fix (reap/move scratch) belongs to the
  serving lane; the loop had already wasted its 20s before it.
