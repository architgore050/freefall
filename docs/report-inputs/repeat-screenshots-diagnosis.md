# Repeat-screenshots diagnosis — run 20261226T161420 (LinkedIn, voice --live --tools)

READ-ONLY diagnosis. No fixes proposed/implemented; remedy is the user's call.

## Evidence & method

- Trace: `apps/freefall/runs/20261226T161420.jsonl` — 26 turns executed, terminal
  `error` at turn 27 (context overflow: 58003 > 57344 tokens), elapsed 154.3 s,
  `same_frame_streak: 0`. No `type`/`open`/`done` call in the whole run:
  LibreOffice was never opened, no notes were ever written.
- Model I/O: `logs/model-io/20261226T161420/requests.jsonl` — raw replies match the
  trace turn-for-turn (one tool call per turn, `holo4-27b`, thinking off).
  Turn 3's request re-sends turn 2's image (`img-20261226T161431-1.png`) because
  turn 2 was refused pre-executor and produced no frame.
- Frames: `runs/frames/20261226T161420/f0001.png` (initial) … `f0026.png`.
  Diffs computed with `apps/freefall/.venv` python + `freefall.framediff`
  (`frame_fingerprint`/`frame_change_fraction`, downscale 16, tolerance 16/255,
  unchanged threshold 0.005). "cons" = frame vs previous frame; "lag2" = frame vs
  frame two back. A render-lag signature would be cons ≤ 0.005 followed by a large
  change on the next frame (lag2 large at i+1 with no effective intervening action).

Headline frame statistic: **0 of 25 consecutive pairs are unchanged.** Minimum cons
diff is 0.0709 (14× the 0.005 threshold); median ≈ 0.15. Every post-action capture
differs visibly from the previous one. There are no identical consecutive screenshots
in this run at all — the repeats are *cycle-level*: later frames pixel-identical
(0.0000) to frames 5–17 turns earlier.

## Counts by class

Suspicious-repeat accounting (turn level; episodes noted):

| Class | Count | Turns |
|---|---|---|
| MODEL-REPEAT (harmful) | 5 events | T2 (identical alt+tab, refused); T14–16 detour episode (T16 click tile 499,719 repeats T4, frame identical to f0013); T17, T22, T26 click Content 213,426 repeats T9, frames f0017/f0022/f0026 all pixel-identical to f0009 |
| MODEL-REPEAT (identical but effective/benign) | 3 | T6, T7, T8 scroll down 5 — identical to previous turn, but each frame changed 0.071–0.087 (actual feed paging) |
| WAIT-MISUSE | 0 of 6 waits | All 6 waits (T10, T12, T18, T20, T23, T25) followed a skeleton/spinner loading frame and produced a 0.102–0.229 change — none followed settled content |
| RENDER-LAG | 0 of 25 | No cons ≤ 0.005 pair; lag-2 signature occurs 0 times. Separate observation: LinkedIn loading states (skeleton/spinner) persist past the 500 ms settle in 6/6 navigation clicks, so captures honestly show loading screens — app load latency, not a frame lagging its action |
| HARNESS-REDUNDANT | 0 | 26 frames = 1 initial + 25 post-action; every capture follows a tool call. Refused T2 correctly produced no frame |

Wait repeats inside cycles (T18 = T10 frame-identical, T20 ≈ T12, T23 = T10,
T25 ≈ T12) are classified justified-repeat, not WAIT-MISUSE: each wait's preceding
frame was an unfinished loading screen. They are symptoms of the model's
reload-loop traversal (re-navigating to the Content list instead of continuing
from the analytics page), not independent wait misuse.

## Per-turn table

Frame numbering: f0001 = initial; turn N → f000(N+1) for N=1, and f000N for N≥3
(turn 2 refused → no frame). "Identical?" = call identical to previous turn.

| Turn | Tool call | Identical to prev? | Frame | cons diff | lag2 diff | Class / note |
|---|---|---|---|---|---|---|
| 1 | press alt+tab | — | f0002 | 0.3933 | — | window switch; frame already changed hard |
| 2 | press alt+tab | YES | (none) | — | — | MODEL-REPEAT strict: refused by harness guard, no capture; T3 request reuses T2 image |
| 3 | press super | no | f0003 | 0.7939 | 0.7965 | Activities overview |
| 4 | click 499,719 | no | f0004 | 0.8639 | 0.9763 | tile → LinkedIn post-analytics (urn …7533513) |
| 5 | scroll down 5 | no | f0005 | 0.0871 | 0.8623 | paging analytics page |
| 6 | scroll down 5 | YES | f0006 | 0.0735 | 0.0883 | identical, effective (frame changed) |
| 7 | scroll down 5 | YES | f0007 | 0.0709 | 0.0845 | identical, effective |
| 8 | scroll down 5 | YES | f0008 | 0.0795 | 0.0783 | identical, effective; reaches Top demographics |
| 9 | click 213,426 | no | f0009 | 0.1098 | 0.1351 | "Content" nav → **skeleton loading** creator/grow/content |
| 10 | wait 3 | no | f0010 | 0.1023 | 0.0848 | justified: skeleton → loaded Content list (4 posts w/ impressions) |
| 11 | click 579,426 | no | f0011 | 0.2239 | 0.1520 | "View analytics" post 1 (Dec 14) → **blank spinner** page |
| 12 | wait 3 | no | f0012 | 0.2242 | 0.0898 | justified: spinner → loaded analytics, 104 impressions |
| 13 | scroll down 5 | no | f0013 | 0.0966 | 0.2429 | Discovery/Profile activity/Engagement |
| 14 | press alt+tab | no | f0014 | 0.9763 | 0.9763 | detour begins (away from analytics page) |
| 15 | press super | no | f0015 | 0.7961 | 0.8628 | Activities overview again (≈ f0003, 0.0392) |
| 16 | click 499,719 | =T4 | f0016 | 0.8628 | 0.9763 | MODEL-REPEAT episode end: f0016 **identical to f0013 (0.0000)** — 3 turns, zero progress |
| 17 | click 213,426 | =T9 | f0017 | 0.1393 | 0.8454 | MODEL-REPEAT cycle: f0017 **identical to f0009 skeleton (0.0000)** |
| 18 | wait 3 | =T10 | f0018 | 0.1023 | 0.0767 | justified repeat: f0018 identical to f0010 loaded list |
| 19 | click 579,595 | ≈T11 (y differs) | f0019 | 0.2239 | 0.1520 | "View analytics" post 2 (Dec 1) → blank spinner, f0019=f0011 (0.0000) |
| 20 | wait 3 | =T12 | f0020 | 0.2247 | 0.0904 | justified: loaded post-2 analytics, 255 impressions (≠ post 1) |
| 21 | scroll down 5 | no | f0021 | 0.0878 | 0.2444 | paging post-2 analytics |
| 22 | click 213,426 | =T9/T17 | f0022 | 0.1333 | 0.1391 | MODEL-REPEAT cycle: f0022 **identical to f0009 (0.0000)** |
| 23 | wait 3 | =T10 | f0023 | 0.1021 | 0.0786 | justified repeat: f0023 identical to f0010 |
| 24 | click 579,775 | ≈T11 (y differs) | f0024 | 0.2238 | 0.1520 | "View analytics" post 3 (Nov 1) → blank spinner, f0024=f0011 (0.0000) |
| 25 | wait 3 | =T12 | f0025 | 0.2286 | 0.0964 | justified: loaded post-3 analytics, 657 impressions |
| 26 | click 213,426 | =T9/T17/T22 | f0026 | 0.1511 | 0.1520 | MODEL-REPEAT: f0026 **identical to f0009 (0.0000)** — cycle 4 beginning |
| 27 | — (request failed) | — | — | — | — | context overflow 58003 > 57344; run ends |

Non-consecutive identical pairs (diff 0.0000) found: f0009=f0017=f0022=f0026;
f0010=f0018=f0023; f0011=f0019=f0024; f0013=f0016. (All-pairs scan; next-smallest
non-identical pair is f0002/f0014 at 0.0138.)

## Concrete examples

1. **Strict model repeat, T1→T2.** T1 `press {"key":"alt+tab"}` → f0002 changed
   0.3933 vs initial (window already switched). T2 issued the identical call again
   despite the system prompt's first rule ("NEVER press alt+tab twice in a row").
   The harness refused it (no frame); model-io turn 3 re-sent the same image
   `img-20261226T161431-1.png`. Plain model fault; harness behaved as designed.
2. **Reload-loop cycle repeat, T9/T17/T22/T26.** `click {"x":213,"y":426}` (left-nav
   "Content") at T9, T17, T22, T26 produced f0009/f0017/f0022/f0026 — all four
   pixel-identical skeleton screens (0.0000 pairwise). Each cycle then re-waits
   (f0010=f0018=f0023) and re-clicks "View analytics" (blank spinner
   f0011=f0019=f0024, 0.0000). The loaded pages do differ per cycle — post 1:
   104 impressions (f0012), post 2: 255 (f0020), post 3: 657 (f0025) — so the model
   was traversing posts 1→2→3 via full page reloads, adjusting y 426→595→775.
   To a human watching the desktop this reads as the same skeleton/blank/list
   screens recurring with nothing visibly progressing, and no notes/LibreOffice
   ever appeared in 26 turns.
3. **Justified wait, T11→T12.** T11 `click {"x":579,"y":426}` → f0011 blank spinner
   (cons 0.2239). T12 `wait {"seconds":3}` → f0012 fully loaded Post analytics
   (cons 0.2242). The previous frame plainly showed an unfinished page; the wait
   produced the content. Same pattern at T9→T10 (skeleton → loaded list, 0.1023).
4. **Wasted detour, T14–T16.** After scrolling post-1 analytics (f0013), the model
   pressed alt+tab, super, then clicked the same Activities tile as T4 — landing
   on f0016, pixel-identical to f0013 (0.0000 vs f0013). Three turns, zero state
   change in task terms.

## Verdict

**The model's fault, dominantly — case (a).** The perceived "multiple screenshots
with nothing changing" are real at the cycle level: the model traversed LinkedIn
posts by a reload loop (Content → wait → View analytics → wait → scroll →
Content …), re-capturing pixel-identical skeleton, blank-spinner, and list screens
each cycle (13 identical non-consecutive pairs), plus one outright identical repeat
against an explicit prompt rule (T2 alt+tab, refused) and one pure-waste detour
(T14–16 returning to the identical frame). Waits (b) are not misuse in this run:
0/6 followed settled content; every wait followed a skeleton/spinner frame and
yielded a large change — though the waits only became "repeats" because the model
kept re-entering already-loaded pages. Render lag (c) has no supporting evidence
in the damaging sense: 0/25 consecutive pairs unchanged (min 0.0709, threshold
0.005), lag-2 signature 0/24, and the harness's own `same_frame_streak` ended at 0.
The 500 ms settle does explain why captures often show LinkedIn's skeleton/spinner
states (present in 6/6 navigation captures; content arrives within the following
wait+inference gap in 6/6) — that is application load latency captured honestly,
and a longer settle might have hidden some loading frames, but it would not remove
the identical-cycle repeats, which are caused by the model's own re-navigation.
Harness redundancy (d): none — every capture follows an action; the one refused
action correctly skipped capture.

Evidence that would change this verdict: any cons ≤ 0.005 unchanged pair followed
by a delayed change (render-lag signature — absent here); waits issued after loaded
frames with no resulting change (absent); captures with no intervening action
(absent); or a run where the model varied its calls yet frames stayed identical.
None of those patterns occur in run 20261226T161420; the model-io log confirms the
repeats originate in the model's own tool calls, not in capture timing.
