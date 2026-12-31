# Frame matching: settle-until-stable — generalized-fix vs remove

**Verdict: REMOVE settle-until-stable entirely (implemented on branch
`frame-match`, worktree `apps/freefall-framematch`).** No pixel-only rule
tested passes the generalization gate — works across all scenario classes
with one parameter set and no per-scenario tuning. The shipped combo
parameters (poll 0.9 s, quiet 1.6 s, gradient floor 4.5, bound 8 s) cannot
work outside the VM fixture they were calibrated on: the floor rejects
every settled host page in the corpus. Fixed 500 ms settle + the model's
`wait` verb is the design.

Date: 2026-12-31. Lane: FRAME-MATCH (branch `frame-match`).

## 1. What was there

`brain.run` with `settle_until_stable_s>0` polled captures every
`settle_poll_s` (default 0.9 s) until two+ consecutive polls were
"unchanged" (downscaled changed-fraction ≤ 0.005, `framediff.py`) for
`settle_quiet_s` (1.6 s) **and** `content_gradient` ≥ 4.5, bounded in
*sleep-accounted* time by 8 s. Measured cost (latency-baseline.md, VM):
**settle p50 29.9 s/turn, 75% of turn wall**, 18 captures/turn — the bound
counts sleeps only, so captures+fingerprints ride on top (~15 s/command
worst case). It was already default-off (fixed 500 ms settle) at lane
start; this lane decides keep-fix vs remove.

## 2. Corpus

### 2a. Real saved runs (`runs/frames/*`, measured this lane)

Per-frame `content_gradient` and per-consecutive-pair changed-fraction
(/16 downscale, tol 16/255), bounding-box and largest-cluster of the
change. Labels below were read off the actual images.

| Run / frame | Label | Gradient | Note |
|---|---|---|---|
| `vm-smoke-20261226` f0001–2 (VM desktop, settled) | SEND | **1.81** | pair frac 0.0007, 6 cells, 1 cluster |
| `20261226T161420` f0009/f0026 (LinkedIn skeleton) | WAIT | **2.09** | static grey bars; identical across visits |
| `20261226T161420` f0011/f0019/f0024 (LinkedIn spinner) | WAIT | 1.19 | blank page + rotating arc |
| `20261226T161420` f0005/f0010/f0012 (LinkedIn content) | SEND | 2.82 / 3.12 / 2.94 | fully loaded analytics/content |
| `20261223T230249` f0003 (Files+Calculator, settled) | SEND | ~3.1 | pairs frac ≈ 0.0000–0.0013 |
| `20261226T013832` f0003→f0006 (settled) | SEND | 3.63 | pairs frac 0.0009 / 0.0000 / 0.0000 |
| `20261223T222721` (terminal, cursor activity) | SEND | ~6.6 | pairs frac 0.0008–0.0047 (blink-scale, sub-threshold) |
| `20261225T235938` f0010–f0013 (content, small changes) | SEND | ~5.6 | pairs frac ~0.002, 27–34 cells, one tiny cluster |

**The decisive real-frame fact:** a settled VM desktop (gradient 1.81,
SEND) is *flatter* than a loading skeleton (2.09, WAIT) — the gradient
ordering is **inverted** between these two real frames. No monotone floor
separates them: floor ≤1.81 accepts the skeleton prematurely; floor
>1.81 also rejects the settled desktop (polls to the bound every action).
The shipped floor 4.5 rejects *all* settled host LinkedIn content
(2.71–3.43 in run 161420) and the VM desktop. The framediff docstring's
own numbers say the same across environments: host loaded ≥2.94 vs VM
skeleton 4.39 / loaded ≥4.62 — a 4.5 floor calibrated on VM frames (5%
margin over the VM skeleton) is meaningless on host. Gradient is an
absolute pixel statistic of chrome/theme/resolution/app, not of
loadedness.

Spatial signals don't rescue it: skeleton→content and navigation pairs
are global (bbox ≈1.0, frac ≥0.87) in both directions; settled-state
pairs are tiny (frac ≤0.005, single cluster) whether the state is
content, skeleton, or desktop. Blink/clock-scale pairs are already
sub-threshold at /16 (≤0.0047 in the terminal run) — masking them adds
nothing, which the simulator confirms (§3).

### 2b. Poll-rate sequences (simulator, this lane)

Saved runs are turn-spaced, not poll-spaced (settle polls were temp
files, deleted). Ten 12-poll sequences (0.9 s step, bound = 9 polls ≈
the shipped 8 s) were built from real frames + drawn dynamics, covering
every class in the brief:

- **A** settled VM desktop static → SEND fast
- **B** static skeleton forever → WAIT (premature settle = fail)
- **C** skeleton ×4 → content → SEND at transition
- **D** spinner ×4 → content → SEND at transition
- **E** content + blinking caret → SEND fast (ambient)
- **F** content + clock-seconds patch → SEND fast (ambient)
- **G** video-like moving block, large change every poll → SEND fast
- **H** skeleton + progress bar filling ×10 → content → WAIT till done
- **I** content + ambient rotating spinner → SEND fast
- **J** settled desktop + ambient spinner → SEND fast

## 3. Rules tested (one parameter set each, all classes)

| Rule | A | B | C | D | E | F | G | H | I | J | Pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R0 shipped (quiet + grad≥4.5) | ✗TO | ~TO | ✗TO | ✗TO | ✓ | ✓ | ✗TO | ~TO | ✓ | ✗TO | 3/10 |
| R0 no floor | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| R0 floor 1.8 | ✓ | ✗pre | ✗pre | ✓ | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 6/10 |
| Ambient mask (cells changed ≥2 of last 3 pairs) | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| Activity decay (frac ≤ max(0.005, 0.1·running max)) | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| Periodicity (lag-2 identical change-mask → ignore) | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| Cluster gate (changed bbox ≤1% → quiet) | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| Cumulative-vs-first (pair-quiet + cum ≤0.02) | ✓ | ✗pre | ✗pre | ✗pre | ✓ | ✓ | ✗TO | ✗pre | ✓ | ✓ | 5/10 |
| Combo: masked-quiet + (grad≥2.5 ∨ large transition seen) | ✗TO | ~TO | ✓ | ✓ | ✓ | ✓ | ✗TO | ~TO | ✓ | ✗TO | 5/10 |
| Combo: masked-quiet + large transition seen only | ✗TO | ~TO | ✓ | ✓ | ✗TO | ✗TO | ✗TO | ~TO | ✗TO | ✗TO | 2/10 |

(TO = never settles within bound ⇒ burns the full 8 s + ~9 captures every
turn; on B/H that is the "correct wait" only by accident of the bound.
pre = settles prematurely on a loading frame.)

Every candidate fails ≥3 classes. The failures are structural, not
parametric:

- **Video (G) defeats every quiet/mask/decay/periodicity/cluster rule**
  (sustained large aperiodic change ⇒ timeout ⇒ 8 s+ per action, every
  action, on a screen that was usable from poll 1). The only "fix" is a
  timeout-is-success rule, which is indistinguishable from the B/H
  timeouts.
- **Static skeleton (B/C-early) defeats every floor-free rule**: it is
  pixel-identical in kind to a settled static page (A). The discriminator
  that remains — absolute gradient — is inverted on real frames (§2a).
- **Slow progress (H) defeats every per-pair rule**: each poll's increment
  is sub-threshold (bar grows ~0.001 frac/poll here) while the cumulative
  change is the whole point; cumulative rules then need a second absolute
  threshold (0.02) that is again scenario-scale-dependent, and still fail
  B/G.
- **Ambient spinner (I/J) vs loading spinner (D)** share the same local
  dynamics; only surrounding content differs, i.e. only the gradient —
  which fails J (desktop, 1.86) for the same reason as A.

## 4. Why no pixel-only rule can pass (identifiability)

The settle label ("send now" vs "keep waiting") is a function of (a) the
screen's *future* evolution and (b) task semantics — neither is in the
pixels. Minimal counterexample pairs from the real corpus:

1. **A vs B:** both static, pair frac ≈0.0007/0.0000, gradients 1.81
   (SEND) vs 2.09 (WAIT). Any function of (frac history, gradient,
   spatial stats) that is monotone in gradient fails one; a
   non-monotone "gradient ≈2 is skeleton" band is per-scenario tuning
   with no reason to transfer.
2. **G vs a still-loading animated hero:** sustained large change in
   both; SEND in one, WAIT in the other.
3. **H vs an ambient progress ticker on a settled dashboard:** same
   sub-threshold monotonic increments; opposite labels.

A learned visual classifier could tell skeleton from blank page — but
that *is* the vision model reading the frame. The model already does
this better than any statistic: it sees the skeleton, issues `wait`
(5 s default, max 30 s, resets breakers per HI-01), and re-looks. The
pixel-stat gate is a strictly weaker copy of that judgment, bought at
~30 s/turn on VM.

Honest accounting of the other side: repeat-experiments R2/R3 did show
fewer turns and no skeleton frames in history on the VM LinkedIn
fixture. But (i) the gradient floor was calibrated on those very VM
frames (skeleton 4.39 vs loaded 4.62), (ii) confirmation tendency was
null (p=1.0), (iii) repeat-exp H5 already recorded that longer settle
alone did not change cycle rate, and (iv) the cost was measured (+26%
trial wall, host cost unmeasured — and on host the floor provably never
passes). That is fitted-to-bench, not generalized.

## 5. Removal (branch `frame-match`)

- `brain.py`: settle-until-stable poll deleted; fixed `SETTLE_S` (0.5 s,
  `--settle-s` override kept) + single capture. Poll temp-path hygiene
  machinery (`_poll_*`, `capture_accepts_path`, path-aware
  `_timed_capture`) removed; latency/trace headers no longer carry
  settle-until-stable fields (`settle_s`/`settle_ms` kept).
- `framediff.py`: `content_gradient` deleted (only consumer was the gate).
- `cli.py`: `--settle-until-stable-s/-quiet-s/-min-gradient/-poll-s`
  removed from run/voice/evalharness; `--settle-s` kept.
- `evalharness.py`: the four parameters and row fields removed.
- Tests: 4 settle-poll tests deleted; fixed-settle single-capture test
  kept/renamed; new `test_fixed_settle_never_polls_changing_screen`
  (video-like screen ⇒ exactly 1 capture after `settle_s`);
  evalharness/cli tests assert the fields/flags are gone.
  **Full suite: 311 passed** (`PYTHONPATH=src`, worktree venv-less run
  via main checkout's interpreter).

No live VM trial of a replacement rule was run — there is no candidate
rule to trial. The removal itself changes only the settle path to the
already-default fixed behavior; the full test suite covers it.

Recommendation for merge: take the removal. Loading waypoints re-enter
history under fixed settle; cycle-memory feedback (unchanged) plus the
model's `wait` verb are the mechanisms that handle them, and they do so
with semantics the pixel gate never had.
