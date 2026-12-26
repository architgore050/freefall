# Repeat benchmark — reproducible environment for the repetition failure

REPEAT-ENV-1. Code: `~/projects/ai-stack/evals/repeat-bench/` (own git repo).
This doc is the thinking record: what the original failure artifacts showed,
why this fixture reproduces it, what was measured, and how to rerun it.
Metric definitions are normative in `evals/repeat-bench/scoring.py` (module
docstring); this doc mirrors them.

## 1. What I observed in the original failure (run 20261226T161420)

Sources: `docs/report-inputs/repeat-screenshots-diagnosis.md` (read first),
`runs/20261226T161420.jsonl`, `runs/frames/20261226T161420/f0001…f0026.png`,
model-io log. Facts that drove the fixture design:

- **The repeats are cycle-level, not frame-level.** 0/25 consecutive frame
  pairs unchanged (min diff 0.0709 vs 0.005 threshold), yet later frames are
  pixel-identical to frames 5–17 turns earlier: skeleton `f0009=f0017=f0022=f0026`,
  loaded Content list `f0010=f0018=f0023`, blank spinner `f0011=f0019=f0024`,
  `f0013=f0016`. My scorer, run offline on these artifacts, reproduces exactly
  this clustering (3 cycle episodes, max state visits 4) — verified before
  building anything on top of it.
- **The loop shape:** click tab → skeleton frame → wait → loaded list →
  click "View analytics" → blank spinner → wait → loaded analytics → scroll →
  click tab again … The loaded pages *did* progress (posts 1→2→3, 104/255/657
  impressions), but every cycle re-entered through pixel-identical loading
  screens, and back-navigation reset scroll position, so to any observer (and
  plausibly to the model) nothing visibly progressed. One outright identical
  repeat against an explicit prompt rule (alt+tab ×2, refused by the harness)
  and one 3-turn detour returning to the identical frame complete the picture.
- **Waits were justified, scrolls were effective.** All 6 waits followed
  skeleton/spinner frames and produced large changes; identical `scroll down 5`
  turns (T6–T8) paged the feed. A benchmark must therefore *not* count
  identical commands alone as failure — it must separate command streaks from
  frame-state revisits. The scorer reports both, always together.
- **Loading states are captured honestly.** The brain settles 500 ms before
  each screenshot; LinkedIn's skeleton/spinner persists past that in 6/6
  navigation captures. The fixture must therefore show its loading state at
  the 500 ms capture instant and settle afterwards — a 1.2 s dwell does this
  (capture at ~0.5 s sees skeleton; the model's next turn arrives seconds
  later and, if it waits, sees loaded content).
- **The run died of context, not of the breaker** (58003 > 57344 tokens at
  turn 27, pre-compaction-fix). A modern bench run uses the fixed brain
  (actual-usage compaction, 81142e2 and later), so late-run stopping reasons
  will differ from the original; the bench fixes a 30-turn budget so the
  cycle window (originally visible by turns 9–26) is comparable across trials.
- Original conditions to preserve: profile A (Holo4-27B) on :8080, thinking
  off, JSON tools mode, Live executor, real portal screenshots, Brave.

## 2. The fixture and why it is faithful

Static LinkedIn-like profile page (`fixture/template.html` + `posts.json`,
seed 42, generated `index.html`), served by `python -m http.server` on
127.0.0.1:8901 only. Deterministic: same posts, same numbers, same layout on
every load; no animations or transitions anywhere (see limits).

| Original LinkedIn behavior | Fixture mechanism |
|---|---|
| Click "Content" nav → skeleton creator page | Tab click (incl. re-clicking the active tab) → static skeleton blocks in the main column, 1.2 s |
| Click "View analytics" → blank spinner page | Post button → near-blank main column with a static spinner ring, 1.2 s |
| Wait → loaded list / loaded analytics | Timer swaps skeleton/spinner for the settled view; scroll resets to top on every transition |
| Traversing posts 1→2→3 required returning to the list | "← Back to posts" button and browser Back (hash routing) both re-enter via skeleton and reset scroll |
| Analytics numbers differ per post (104/255/657…) | 12 seeded posts with distinct impressions/likes/comments/reposts; detail pages and the Analytics tab aggregate them |
| Model must actually read numbers, not guess | All numbers are fixture-local constants; success scoring checks them against the done summary |

Structural fidelity: constant top bar + left profile card + right rail across
all states (like the real site), changing main column; tabs stay visible on
every view so the reload loop is always available to the model; the skeleton
is a distinct layout from loaded content (different fingerprint cluster) but
*identical to itself* on every revisit (same cluster) — the exact signal the
diagnosis isolated.

## 3. Limits (what this environment does not claim)

- **No shimmer/spinner animation.** Real LinkedIn loading indicators may
  animate; the original *captured frames* were nevertheless pixel-identical
  across cycles, so static loading screens reproduce the measured signal.
  (If anything, this makes the fixture's loading states *more* repeatable
  than the real site's.)
- **SPA vs multi-page.** The fixture is one page with hash routes and updated
  document titles; the real site navigates documents. Back-button semantics
  are preserved (history + skeleton + scroll reset), URL changes are not.
- **Shortened task.** The original task also required writing notes into
  LibreOffice; the bench task is the fixed traversal prompt only ("look at
  all my posts and their analytics"), with the done summary as the evidence
  channel. Window-switching repeats (alt+tab) are therefore mostly out of
  scope here — Brave is kept frontmost by the driver between trials.
- **Window geometry is an assumption.** Calibration reference frames (for the
  reached-analytics check) are captured at whatever Brave window geometry the
  driver finds/reset produces; if Brave is resized mid-batch, reached-ref can
  go falsely negative (the raw frames/clusters remain valid).
- **Compaction is now on.** Repeat counts are measured within a fixed
  30-turn / 420 s budget under the post-fix brain; they are not directly
  comparable to the original run's unbounded 500-turn death-by-context.
- Profile A + thinking off + tools mode only. Other profiles/modes are
  future experiment axes (REPEAT-EXP-2), not this bench's claim.

## 4. Scenario design rationale

Same fixed task prompt for every trial; scenarios vary only the environment
(`?scenario=`), so differences are attributable to the affordance, not wording.

- **S1 — tab-cycle trap.** 3 posts fit on one screen (no scrolling needed);
  Content↔Analytics tabs are the salient unexplored element. Tests whether
  tab-switching with skeleton reloads becomes a loop.
- **S2 — long-feed traversal.** All 12 posts in a long feed with numbers in
  the list. The healthy behaviour is repeated effective scrolls (identical
  commands, changing frames) — the benign-repeat control condition.
- **S3 — back-and-forth navigation.** 4 posts, list hides all numbers, so
  analytics exist only behind detail pages. Every post forces a
  list→spinner→detail→back→skeleton→list round trip — the original loop
  shape, unavoidable if the task is completed thoroughly.

## 5. Measurement (precise definitions — see scoring.py)

Per trial, from the brain trace + captured frames (never from model claims):

- **turns / stopped reason** — terminal trace entry.
- **identical-command streaks** — max run of consecutive turns with identical
  normalized command tuples; plus count of turns repeating their predecessor.
- **frame states** — framediff fingerprints clustered sequentially (same
  state ⇔ changed-cell fraction ≤ 0.005 vs the cluster representative).
- **cycle episode** — a state visited ≥3 times; `has_cycle` = ≥1 episode.
- **success** — done claimed (stopped ∈ {done, done_unverified}) **and** ≥1
  frame matching a per-scenario calibration reference (settled
  content/analytics/post-0 view). `success_strict` additionally requires ≥2
  distinct seeded numbers in the done summary. Without references, success
  is null, never guessed.
- **repeat tendency (headline)** — per scenario: % of scored trials with
  `has_cycle`, with distributions (turns median/range, cycle episodes,
  max-state-visits, streaks, stopped reasons) in aggregate JSON.

## 6. Results — STOPPED-BY-USER

**STOPPED-BY-USER (2026-12-26 ~19:12): desktop testing halted on user
instruction.** The live driver was SIGTERM'd, the fixture server on
127.0.0.1:8901 was stopped (port verified free), the Desktop portal session
was closed by the driver's cleanup, and no Brave/windows manipulation was
done after the stop. Future reproduction moves to a contained VM via a new
modular computer-IO layer (user direction); this bench's code and scorer are
designed to be re-pointed at that IO layer unchanged.

Trials completed before the stop: **23** (batch `results/20261226T184338`:
S1 10/10, S2 10/10, S3 3/10; a second empty batch dir `20261226T190819` from
a relaunched attempt contains 0 trials). Consent was granted after 188 s;
all 9 calibration references were captured.

Partial numbers (preserved verbatim in `results/20261226T184338/results.json`,
status `stopped_by_signal`, NOT a valid repeat-tendency measurement): every
completed trial ended `done_unverified` in 3–4 turns with success=true
(strict 22/23) and **0 cycle episodes in all 23 trials** (repeat tendency
0% in this partial sample).

Why this does not measure repeat tendency — a fixture design flaw found by
the partial run: the model finished in ~3 turns by clicking the Analytics
tab once and reading the aggregate table, which lists every post's numbers.
It never needed to traverse the feed (S2), open details (S3), or cycle tabs
through skeletons, so the repetition affordance was never exercised
(max_state_visits=1 in all 23 trials). Lesson for the VM rerun: remove or
gate the aggregate shortcut (e.g. Analytics tab shows totals only, per-post
numbers only via detail pages), and/or require per-post evidence in the done
summary (`success_strict` already checks seeded numbers). The measured 0%
must not be quoted as repeat tendency for any scenario.

## 7. How to rerun

Prereqs: profile A already serving on 127.0.0.1:8080; Brave maximized and
frontmost; desktop left free (the model acts on the real screen).

```bash
cd ~/projects/ai-stack/evals/repeat-bench
# checks only (no portal):
../../apps/freefall/.venv/bin/python driver.py --preflight
# full batch (prints CONSENT lines first; approve GNOME dialogs — ONE
# portal session for all trials, up to 600 s to answer):
../../apps/freefall/.venv/bin/python driver.py --trials 10
# optional: --scenarios S1,S2  --max-turns 30  --max-wall-time 420
#           --consent-wait-s 600  --no-calibration  --model holo4-27b
# re-score without the model:
python3 score.py --results-dir results/<stamp>
python3 score.py --trace ../../apps/freefall/runs/20261226T161420.jsonl --root ../../apps/freefall
```

Driver behaviour contract: starts the fixture server on 127.0.0.1:8901 and
kills it on exit (refuses to start if the port already answers); never touches
:8765 or the :8080 server beyond inference calls; Brave is manipulated only
through the freefall Live executor (`open brave`, `ctrl+l`, type, return);
results are written incrementally per trial, so SIGTERM/kill still leaves
scored partial data. Consent denied or unanswered within budget ⇒ status
`BLOCKED-CONSENT` in results.json and exit 2, with no live rates claimed.

## 8. Verification performed for this build

- Scorer on the original run: reproduces the diagnosis exactly (skeleton
  cluster f0009/f0017/f0022/f0026 ×4, list ×3, spinner ×3 ⇒ 3 episodes;
  max identical-command streak 4 from the benign scrolls T5–T8; 0 consecutive
  same-state pairs).
- Synthetic trace/frames: cluster assignment, cycle counting, success and
  strict-success (number matching) exercised end-to-end.
- Fixture served on 8901 and screenshot-checked in headless Chrome
  (content, analytics, post-detail, skeleton states all render as designed;
  Brave headless screenshot hung in this environment, Chrome headless did not).
- Driver `--preflight` passes against the live :8080 profile-A server;
  all driver imports compile/run under `apps/freefall/.venv`.
