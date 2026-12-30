# IMPROVE-A — profile A improvement pass from mined evidence (2026-12-30)

Scope: profile A (Holo4-27B IQ3_S) through the Freefall harness, VM-first
(no host desktop trials). Method per the repeat-experiments workflow:
screen on the smallest relevant subset first (repeat-bench worst families
F5/F1 + harness eval + the OSWorld-through-harness failure tasks that
motivated candidate A), confirmation only for a screening winner. Adopt =
flip a default only on measured improvement with no success regression;
otherwise keep the flag off and say so. Prior instruction/nudge classes
that still fail are declared model-bound below, not re-nudged.

GPU note (concurrency, recorded honestly): at lane start :8080 served
profile A as briefed; during implementation a concurrent lane switched
:8080 to profile F (Basalt) and held `logs/.latency-measure.lock` for its
batch. The harness-eval and OSWorld screens below ran after that lane
released and A was restored (CTX=57344, draft-mtp,
`--spec-draft-n-max 8 --cache-ram 2048`; one A crash-restart under
cross-lane VRAM contention is in §4). The repeat-bench screen (§4.3)
then lost the GPU to a sibling Agent-Venus/Basalt lane and was not run.
Code changes landed in main-tree commit `3aacd8a` (swept by a concurrent
lane's `git add -A` commit on 2026-12-30; the stuck-rescue/real-wait
hunks are identifiable by the IMPROVE-A comments); vm_driver
passthrough committed separately in evals/repeat-bench (`14830b7`).
At lane end a sibling lane's Basalt batch was active on :8080, so A was
not left running by this lane — restore A with
`MODEL=…/Holo4-27B-MTP-Repacked.i1-IQ3_S.gguf MMPROJ=…mmproj-f16.gguf
CTX=57344 SPEC=draft-mtp EXTRA_ARGS="--spec-draft-n-max 8 --cache-ram
2048" engines/scripts/serve-llamacpp.sh` once the GPU frees.

## 1. Evidence mined — "could have done better" moments

Sources: `runs/20261226T*.jsonl` + `logs/model-io/20261226T*/` (user
sessions), the repeat-experiments ladder (E1–E5, R1–R5, §12 confirmation),
harness/model failure reports v2, and the 2026-12-30 OSWorld-through-
harness batch (`docs/report-inputs/osworld-harness-a.md`, profile A
9/12 through our harness vs 0/12 native).

Recoveries that already became defaults (not re-litigated here):
alt+tab 2nd-press refusal (run 20261226T161420 T2→T4: refused, model went
`super`→tile click and found LinkedIn); scroll-progress breaker exemption
(run 20261226T121220 was killed by identical `scroll down 1`×3 mid-sweep);
desktop-entry `open` resolution (`open brave`→`brave-browser`,
20261226T013832/112816); compaction redesign after the 161420 context
death; prose/rejected-verb split; `done_unverified` semantics; the
cycle-memory + settle-until-stable combo (flipped default-on 2026-12-28,
commit `c968e8b`, on efficiency/strict-success grounds at §12.4 criteria
revised by the user lane; numbers-first was later reverted to opt-in by
the 2026-12-30 overfit-audit — recorded, not this lane's decision).

New minable moments (this lane):

1. **Identical-command breaker kills recoverable tasks; the 2nd-repeat
   warning is ignored.** OSWorld-through-harness 2026-12-30: all 3
   failures stopped `no_progress` on 3 identical commands — writer
   `click 337 364`×3 (never opened Format>Paragraph), calc
   `press ctrl+z`×3 after a stray `ctrl+shift+u` left "u" in cell A20,
   multi `click 982 128`×3 (Chrome apps-grid icon toggling a menu). The
   existing streak-2 warning ("choose a different action") was already
   in the observation each time; thinking-off A re-derived the same
   action. Two further successes stopped `no_progress` *after* the
   effective action (vs_code wrap-column set, multi `kill 2178` sent then
   repeated `pgrep`) — the breaker firing on a finished task. Contrast
   run 161420: the alt+tab **ERROR refusal** (not a warning appended to a
   success line) changed strategy on the very next turn. → candidate A.
2. **VM `wait` is a silent no-op that reports success.** `VmComputer`
   dispatched WAIT to the OSWorld python controller, which early-returns
   on WAIT (`desktop_env/controllers/python.py:505`); the observation
   still read `waited Ns`. Host `Live.wait` sleeps for real. On slow-load
   pages (repeat-bench F4 dwell 4.5 s) the model waits, gets a frame
   captured ~0.5 s later (still skeleton), and waits again — feeding the
   loading-state cycle episodes. Settle-until-stable masks this only
   where enabled (cli defaults / combo arm), not in the vm_driver
   baseline arm or the OSWorld-harness protocol. → candidate B.
3. **Task-constraint violation, window switching (20261226T112816,
   voice):** task said "bring that [background Brave window] to the
   foreground, not create a new Brave tab"; the model opened a new
   Brave, new tab, typed linkedin.com, then spoke a rejected command as
   the final answer. Window-finding prompt rules + the alt+tab guard +
   the rejected-verb split have all landed since; no recurrence in the
   2026-12-30 OSWorld batch (single-window tasks). Declared
   **model-bound residual** (see §4) — instruction already applied.
4. **False inability (20261226T113724):** after `open firefox` succeeded
   and a 3 s wait, the model asked the user to open the page manually
   and finished honest-unverified. "Never ask the user" is in the
   prompt; held in later runs. Single instance → model-bound residual.
5. **Malformed first attempt, clean recovery via text feedback
   (20261226T114648):** `click 2` → parse error → model typed the
   expression digit-by-digit and finished. The error-as-text channel
   works for parser errors; no change needed (and the strict parser
   bounds stay).
6. **Repeat cycles at the structural floor (repeat §12):** confirmation
   (n≈44/arm, valid) — v2 tendency baseline 70.0% vs combo 68.2% /
   combo-nothinking 67.4% (p=1.0/0.82), while v1 episodes halved
   (2.67→1.27), turns 23→13.5, strict success 77%→91–93%. Residual v2
   cases C06/C08/C14/C24/C28 cycle 3/3 under every arm: tab oscillation,
   feed wrap, slow-load waits. Ladder exhausted (memory feedback,
   traversal/numbers-first prompts, thinking low/medium, settle,
   cycle-block) — remainder is environment affordance (no in-place
   next-item control), i.e. **model/environment-bound**, not a prompt
   problem. Breaker stops in that confirmation were rare: no_progress
   4/130 valid trials (recomputed from stored results), so candidate A
   is not expected to move repeat tendency; its target class is the
   OSWorld identical-command stop.
7. **Harness-eval live baseline 2/6 (Dec 25, DryRun):** failures are
   blind-guess clicks (`click 200 200`, `click 250 250`×3 breaker),
   missing `press ctrl+s`, and the blind protocol itself (no frames
   outside the initial-frame ablation). Re-screened under candidate A
   below; the DryRun/no-frame protocol caps what any flag can prove
   here — treated as secondary evidence only.

## 2. Candidate A — stuck rescue (brain flag, default off)

`brain.run(stuck_rescue=True)` (`--stuck-rescue` on run/voice/evalharness;
`evalharness.run_task/run_all(stuck_rescue=...)`; vm_driver
`--stuck-rescue`/`--combo-stuck-rescue`). Where the no-progress breaker
would stop the run, up to `STUCK_RESCUE_MAX=2` rescues per run instead
reset both streaks and append an ERROR observation naming the repeated
command and the breaker reason, telling the model to do the next step of
its plan with a different action (or finish honestly if the outcome is
already on screen; do not resend the repeated command). Sets
`pending_error` like other refusals; traced as `stuck_rescue` entries;
terminal entry counts `stuck_rescues`; header records the flag. After
rescues spend, the breaker stops the run exactly as before. Wait/scroll
exemptions unchanged. Generalized (any task/verb), not bench-specific.

Unit tests (tests/test_brain.py): rescue continues past the breaker and
finishes (`done_unverified`, 5 turns, 1 rescue traced); rescue spend-out
stops `no_progress` at turn 9 with exactly 2 rescues. Default-off path
unchanged (existing breaker tests).

## 3. Candidate B — VM real wait (VmComputer flag, default off)

`OSWorldExecutor(real_wait=True)` / `VmComputer(real_wait=True)`: the
`wait` verb sleeps host-side for the requested seconds instead of
dispatching the guest's no-op WAIT; the `waited Ns` observation becomes
true, matching host `Live.wait`. vm_driver arms:
`--real-wait`/`--combo-real-wait` (per-trial `executor.real_wait` set).

Unit tests (tests/test_computer.py): default dispatches
`{"action_type": "WAIT", ...}` with no elapsed sleep; `real_wait=True`
sleeps ≥ requested and dispatches nothing.

## 4. Screening results

All screens profile A on :8080 (verified `/v1/models` Holo4-27B ctx
57344 at each screen start), batches under
`logs/.latency-measure.lock`. Raw: harness-eval JSONL in
`/tmp/opencode/improve-a-eval-{off,on}.jsonl` (model-io
`20261230T130814/130828-evalharness`); OSWorld screen
`/tmp/opencode/improve-a-osworld/20261230T131806/summary.json` +
log `/tmp/opencode/improve-a-osworld2.log` (the first attempt died when
the A server crashed CUDA-OOM under cross-lane VRAM contention; the
completed attempt is the second).

### 4.1 Harness eval live (DryRun, baseline ablation only, thinking off)

Fresh same-session A/B (current defaults incl. numbers-first now off):

| arm | verb pass | exact | mean turns |
|---|---|---|---|
| stuck_rescue off | 1/6 | 0/6 | 4.0 |
| stuck_rescue on | 1/6 | 0/6 | 4.0 |

No delta (n=6, DryRun-blind protocol). Rescue mechanics verified live
once: shortcut-claim off-arm stopped `no_progress` at turn 4; on-arm
rescued, clicked a different cell, and ran to budget — trajectory
changed, verb pass did not. Recorded baseline for reference: Dec-25
live baseline was 2/6 verb (different prompt vintage; not comparable).

### 4.2 OSWorld-through-harness failure set (primary screen for A)

Protocol mirrors the 2026-12-30 harness-A batch exactly (tools, temp
0.2, thinking off, 30 turns, cycle/numbers/traversal off, reset 60 s +
pre-eval 20 s, `env.evaluate()` score); only factor = `stuck_rescue`.
Tasks: the 3 identical-command failures + 2 controls, n=2/arm,
interleaved (order rotates by trial). Invalid trials excluded:
multi t02 both arms (guest reset ReadTimeout), vs_code t02 rescue
(provider 503 mid-trial).

| task | baseline | rescue |
|---|---|---|
| calc 42e0a640 (ctrl+z×3) | 0/2 (turns 3, 5; both no_progress) | **1/2** (turns 20, 19; rescues 2, 2; win = done_unverified + score 1.0) |
| writer 0810415c (click×3) | 0/2 (turns 5, 5; no_progress) | **1/2** (turns 10, 12; rescues 2, 2; win likewise) |
| multi a74b607e (icon toggle×3) | 0/1 valid (turns 13, done_unverified, score 0) | 0/1 (turns 17, rescues 2, no_progress) |
| **failure set** | **0/5** | **2/5** |
| vs_code 276cc624 (control) | 2/2 | 2/2 valid (1 invalid excluded) |
| os e0df059f (control) | 1/2 (one false-done at turn 2) | 2/2 (rescues fired 0 — sampling variance, not attributed) |

Fisher exact 0/5 vs 2/5 p≈0.44 (n.s. at this n — screening scale by
design). Mechanism evidence is direct, though: every valid rescue-arm
failure-set trial used both rescues; both conversions show
rescue→different-action→done traces, and non-converted rescue trials
still progressed past the turn-3/5 breaker death (turns 10–20 vs 3–5).
Cost on stuck tasks: brain wall per trial rises (calc failed rescue
113 s vs baseline 13 s; converted trials ~109 s) — the rescue trades
wall-clock for the completions. No control regression observed.

### 4.3 Repeat-bench VM screen (real_wait + rescue on worst families)

BLOCKED at write time (see §7): after the OSWorld screen, the GPU was
taken by a sibling lane (Agent-Venus on Basalt) holding the lock; my
queued vm_driver batch was killed rather than run against the wrong
served model. Repeat-bench expectations from stored data: breaker
stops were 4/130 valid confirmation trials, so rescue should rarely
fire there; real_wait targets F4 slow loads (C22/C24). Neither is
claimed measured. The one directly measured real_wait-adjacent fact:
host Live.wait sleeps, VM wait dispatched a no-op (code + unit tests).

### 4.4 Candidate B (real_wait) measurement status

Unit-tested only (§3). No VM delta measured (blocked §4.3). Default
therefore NOT flipped by measurement; see §5 for the truthfulness
argument and the decision taken.

## 5. Default decisions

**No defaults flipped by this lane.** Per the adopt rule (flip only on
measured improvement + no success regression, confirmation for winners):

- **stuck_rescue: stays default-off.** Screening win on the OSWorld
  failure set (0/5 → 2/5, §4.2, mechanism-traced, no control
  regression, harness-eval neutral) but n=5/arm (Fisher p≈0.44),
  real wall cost when rescues don't convert, and the repeat-bench
  screen (§4.3) was blocked before measurement. Next step is the
  confirmation the workflow reserves for winners: full OSWorld
  subset12 × n≥3 interleaved rescue on/off (plus the vm_driver
  repeat screen with the flags already wired). If confirmation holds
  ≥ the screening delta with no control regression, flipping
  `--stuck-rescue` default-on in cli.py is a one-line change
  (BooleanOptionalAction default, mirroring the combo flip pattern).
- **real_wait: stays default-off** (unmeasured on VM; §4.3/4.4). The
  designed F4 screen is one vm_driver command with
  `--combo-real-wait` (arms already wired); run it before any flip.
  Until then the VM `wait` observation remains the known-untruthful
  default — recorded as the open item, not silently endorsed.
- Everything else (combo defaults, numbers-first opt-in, thinking off)
  unchanged by this lane.

## 6. Residual model-bound failures (declared, not re-nudged)

- Repeat v2 tendency floor on C06/C08/C14/C24/C28 (§12.3–12.4):
  structural list-hub revisits / oscillation under every arm tested.
  Needs environment affordances (scroll restoration, in-place next-item,
  bfcache), i.e. changing the fixture/product, with interleaved
  re-baselining — outside harness prompt/flag reach.
- Background-window constraint adherence (112816 shape): prompt rules +
  alt+tab guard + super-overview procedure all applied; the one observed
  violation pre-dates two of those fixes and did not recur in the
  2026-12-30 VM batch. If it recurs under current defaults it is a
  capability limit of following negation constraints, not a missing
  instruction.
- False-inability give-up (113724 shape): single instance, prompt rule
  present ("never ask the user"); not seen since.
- Calc `ctrl+shift+u` stray-input strategy error (OSWorld 42e0a640):
  the keystroke itself is a model strategy slip; candidate A can only
  improve the recovery after it, not prevent it.
- Harness-eval DryRun blind tasks: protocol-bound (no frames, DryRun
  executor); not a product-path failure class.

## 7. Verification

- Full suite: `umask 022 && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
  .venv/bin/python -m pytest -p no:cacheprovider -q` — 273 passed
  at lane end on 2026-12-30 (incl. the 4 new tests: 2 stuck-rescue in
  test_brain.py, 2 real_wait in test_computer.py). One transient failure seen mid-lane
  (`test_evalharness_and_cli_run_send_identical_messages`, concurrent
  overfit lane's numbers-first flip boundary) was green by the
  full-suite run — not caused by this lane's hunks (verified: the
  failing assertion was numbers-first default, untouched here).
- Screens: §4. Artifacts in `/tmp/opencode/` (harness-eval JSONL,
  OSWorld summary) — copy into the tree if the orchestrator wants
  them kept; model-io dirs retained under `logs/model-io/20261230T13*`.
