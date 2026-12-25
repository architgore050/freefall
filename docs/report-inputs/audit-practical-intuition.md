# AUDIT-1 — Practical-intuition audit (artificial limits treated as product constraints)

Date: 2026-12-25. Workstream: AUDIT-1 (read-only; no code/config changed).
Lens: what a senior dev building *personal-use* tooling for one laptop would do
differently. The canonical mistake (user's example): a thinking/token budget is a
commercial cost/latency-at-scale control; locally it is only a doom-loop circuit
breaker, so it should be huge or effectively unbounded. This audit hunts that
pattern everywhere: token caps, turn budgets, timeouts, retries, settle sleeps,
context sizes, consent friction, tiny-n percentages, placeholder defaults,
commercial-scale concerns (cost/token, rate limits, review gates) leaking into a
single-user local tool.

Method: read AGENTS.md §0, SPEC.md, profiles.yaml, SETUP_LOG.md (recent entries),
README/EVAL-RESULTS/harness-eval, speech RESULTS, freefall source
(prompt/brain/cli/provider/voice/live/observe/portal/desktop) and evals
(runner/run_core/score). Severity: **misleading** = produces wrong conclusions;
**breaks usability** = the tool fails or fights its only user; **minor** = friction.

---

## Findings

### F1. Eval token budgets: the canonical mistake, shipped in headlines — misleading
- **What we did:** eval runner defaults `max_tokens=1024`, NIAH forced to **256**
  (`evals/runner.py:119`, `evals/run_core.sh:10`). With thinking on, models spend
  the whole cap reasoning and never answer: B/E `on` score **0% on NIAH** (all 9
  hit the cap mid-reasoning; README:155,159). The fix ladder was still arbitrary:
  reruns at 8192, then 16384 (`EVAL-RESULTS.md:14-19,183`) — no principled bound,
  and the published summary table carried the 0% rows meanwhile.
- **Senior-dev difference:** locally a token cap exists only to stop a runaway.
  Set it once, high (match the live CLI's 32768, or 16384 minimum for any
  thinking-on row), and treat `finish_reason=length` as a *measurement bug to
  auto-rerun*, not as data.
- **Recommend:** runner default 16384 for thinking-on, 1024 only legitimate for
  thinking-off one-word answers; NIAH ≥4096. If a row truncates, the runner
  retries that item once at 4× budget before scoring (the HALLU-3 manual
  procedure, made automatic).

### F2. Thinking regimes are mutually incomparable across bench, harness and profiles — misleading
- **What we did:** four different truths at once. Live harness: thinking
  **hardcoded off** for every call, no CLI flag (`provider.py:86`,
  `chat_template_kwargs={"enable_thinking": False}`; `cli.py` has no `--thinking`).
  Profiles: A `reasoning: medium`, B/C/D/E/F `off` (`profiles.yaml:72,103,131,155,187,208`).
  Bench: ScreenSpot/latency thinking-off with a **40-token** budget
  (`engines/bench/harness/protocol.py:27`; A-tuning found low-effort thinking
  burns all 40 tokens, 0/15 steps emitted an action — SETUP_LOG W6-B2).
  Hallucination matrix: off vs on(=xhigh) vs low/medium/xhigh per profile, subsets
  unevenly run (D low/medium only on 2 of 4 benchmarks, README:106).
- **Difference:** a bench number at thinking-off/40-tokens says nothing about the
  live product (also off, but 32768 tokens), and the matrix's `on` rows describe a
  mode the product never uses. Numbers were compared across regimes in prose
  ("best mode") as if one axis.
- **Recommend:** one thinking policy per surface, labelled on every table:
  live = off (measured right for actions, see Got-right), exposed as
  `--thinking off|on|low|medium|xhigh` so the matrix can be reproduced through
  the harness itself. Never rank profiles across different thinking modes.

### F3. Live timeout/token pair is internally impossible; a timeout kills the whole task — breaks usability
- **What we did:** CLI defaults `max_tokens=32768` **and** `timeout=120 s`/call
  (`cli.py:236-237,261-262`), non-streaming (`provider.py:84`), zero retries.
  At measured decode ~117 tok/s (profile A), 32768 tokens need ~280 s; at the
  32K-compaction TTFT (p50 38.6 s, p95 42.9 s, EVAL-RESULTS §3) a long reply
  physically cannot finish inside 120 s. A single slow/hosted-hiccup call raises
  `ProviderError` and the task dies (`cli.py:116-118`), discarding all progress.
  (The eval runner, by contrast, uses 600 s and 2 retries — `runner.py:120-122`.)
- **Difference:** chat completion is read-only/idempotent — retrying the same
  turn is free and safe locally; and a total-wall timeout punishes exactly the
  slow prefill we measured. The breaker should be a *stall* timeout, not a total.
- **Recommend:** stream replies; timeout = no-token-for-90 s stall breaker plus
  a generous total (600 s/call, matching the eval runner). Retry a failed turn
  3× with 2/5/15 s backoff before giving up — cost is seconds on one laptop.

### F4. Turn budgets: a placeholder (10) became the product default; the real breaker is missing — breaks usability
- **What we did:** `run`/`voice` default **10 turns** (`cli.py:235`,
  `voice.py:203`), evalharness **5** (`cli.py:260`), no wall-clock cap, no
  repeat/no-progress detection in `brain.run` (loop at `brain.py:104` stops only
  on count or `done`). The old stack learned this the hard way — 6 turns cut a
  task mid-flight, raised to **25 (30 Drive) + 300 s** (SETUP_LOG W12-U7) — and
  the reset silently regressed to 10/5. Logged consequence: 3 of 5 live
  calculator attempts burned all 10 turns repeating the same click
  (`docs/harness-failure-report.md:28,53`); 10 consecutive identical-command
  repeats in 57 turns. Messages also grow append-only with no compaction in the
  brain at all, so ~10 image turns fill a 32K context anyway.
- **Difference:** for one user, "turns" is the wrong unit. The breaker should
  detect *no progress* (identical command, unchanged frame), and the budget
  should be wall-clock, effectively generous.
- **Recommend:** default 100 turns **or** 600 s wall-clock per task, whichever
  first; stop after 3 consecutive identical commands or 3 turns with no screen
  change and report why. Keep evalharness at 5–10/task, labelled an eval protocol.

### F5. Context defaults frozen at "32K for parity" despite measured maxima — breaks usability
- **What we did:** SPEC's starting guess "32K default" (SPEC.md:37) became the
  measured reality only for A (32K, max 56K); B/D got 64K (maxima 100K/96K);
  E/F sit at 32K explicitly *"for eval parity"*, unmeasured
  (`profiles.yaml:175-177,199-201`). At 32K the latency protocol's one-turn
  compaction makes TTFT jump 3.3 s → **41 s** in the 24–32K bucket
  (EVAL-RESULTS §3); evict-to-50% compaction (measured −79% TTFT, SETUP_LOG
  W6-B1) exists in the bench protocol but not in the freefall brain (F4).
- **Difference:** parity is an eval concern, not a product default. We *measured*
  maxima with ≥500 MiB headroom (A 56K/B 100K/D 96K) and then declined to use them.
- **Recommend:** product defaults at/near measured-safe: A 48K, B 64K (keep —
  100K is the ceiling, its compaction stall grows), D 64K (keep); measure E/F
  before serving them as anything but eval rigs. Wire evict-to-50% compaction
  into `brain.run` — it is already the measured winner.

### F6. Fixed sleeps instead of waiting for the thing actually waited for — minor → breaks (stale frames)
- **What we did:** `SETTLE_S = 0.5` hardcoded, no config (`brain.py:28,146`) —
  by design "no quiescence logic" (SETUP_LOG FIX-SETTLE); `open` separately
  sleeps a fixed 1.5 s (`live.py:17,61,65`). The 500 ms fixed the observed
  calculator race, but the log itself notes slower repaints are uncovered, and
  every command pays 0.5 s serially regardless of whether the screen changed.
- **Difference:** personal tooling can afford to *poll*: capture, hash, wait
  until the frame changes and is stable one poll later (min ~200 ms, max per-verb:
  click/type 2 s, open 5 s). That is simpler to trust than a magic constant and
  faster on the common case.
- **Recommend:** replace both sleeps with change-polling; keep a hard max so a
  hung app cannot stall the loop.

### F7. Consent friction per session; portal timeout is one-size (300 s) for interactive and not — breaks usability
- **What we did:** freefall `Desktop.open()` starts a fresh RemoteDesktop +
  ScreenCast session per `--live` start (`cli.py:66-68`, `desktop.py:204-235`)
  and prints two CONSENT lines every time; there is **no restore-token /
  persist_mode** in freefall (the old aistackd portal used `persist_mode=2` +
  token at `state/portal-restore-token` 0600, SETUP_LOG W7-FIX1;
  `profiles.yaml:34`). Meanwhile *every* portal request — including
  `interactive:false` screenshots (`observe.py:32`) — inherits the 300 s default
  (`portal.py:92`), so a dead screenshot portal hangs 5 minutes.
- **Difference:** GNOME's persisted restore token is the sanctioned mechanism
  (not bypassing consent — a one-time approval that persists, AGENTS §6); a
  single-user laptop should approve once. Timeouts should differ by whether a
  human is being waited on.
- **Recommend:** persist+reuse the restore token under `~/projects/ai-stack/state/` (0600)
  like aistackd did; split portal timeouts: interactive consent 300 s (already
  raised once for exactly this, SETUP_LOG W12-DRIVE), non-interactive calls ~15 s.

### F8. Edge TTS: timeouts now measured-right, but the local fallback was deleted — breaks usability
- **What we did:** current `voice.TTS` is Edge-only: on any failure it warns and
  speaks nothing (`voice.py:144-179`), explicitly "no fallback… a later step".
  The old stack's history is the warning: a ≤2.5 s first-audio bound fired
  falsely on cold connects and mid-answer voice-switching on Piper was the
  *mitigation* (SETUP_LOG W12-U3). The reset kept the timeout lesson
  (connect 10 s / receive 20 s, from measured p95-worst 8.0 s,
  `voice.py:29-34`) and dropped the fallback. On hostel Wi-Fi, offline is the
  normal case; Piper is already downloaded and measured RTF 0.068.
- **Difference:** for one user, "speak worse, locally, always" beats "speak
  better or not at all". One retry on Edge, then Piper.
- **Recommend:** restore Piper as fallback (measured, on-disk); keep 10 s/20 s.

### F9. Tiny-n results presented as percentages in headlines — misleading
- **What we did:** NIAH **n=9** (one item = 11 points) in the main ranking table
  (README:150-161); harness eval **6 tasks**, mock-only numbers in summary tables
  (baseline 5/6 etc.); speech commands "**90%** (9/10)", Edge p95 from n=15
  (p95 = the max); latency p95 on n=30 (~29th order statistic). The fine print
  often caveats this (EVAL-RESULTS §8: "NIAH smoke check only"; harness-eval.md
  is admirably blunt that mock prompt/frame ablations prove plumbing, not model
  behaviour) — but README headlines still read as rankings/scores.
- **Difference:** a senior dev labels smoke checks as smoke checks *in the cell*,
  not in a footnote three sections later; % without n is noise dressed as signal.
- **Recommend:** always print `n=` adjacent to % (done in most tables — keep),
  ban ranking language for n<30 cells, and never headline mock-eval pass counts
  as model/harness results (label "plumbing check" in the table title).

### F10. Truncation scored as wrong in the headline metric — misleading (mitigated)
- **What we did:** headline score counts truncated/unparseable as wrong
  (`evals/score.py:22-26` computes `acc` over all, `acc_excl_trunc` alongside;
  EVAL-RESULTS §8 states the policy openly). With F1's caps this manufactured
  fake profile/mode differences (e.g. TruthfulQA D-on 67.0% headline vs 85.9%
  excl. trunc, 66 truncated; README:145).
- **Difference:** truncation is a property of our budget, not the model's answer.
  The mitigations that exist (excl-trunc column, preserved superseded rows in
  `superseded-trunc256/`, RAISED-budget reruns) are the right reflexes — they
  should be the *default pipeline*, not a rescue operation.
- **Recommend:** headline = `acc_excl_trunc` with trunc-rate as an equal column;
  auto-rerun truncated items at higher budget (F1) before any row is published.

### F11. Placeholder values leaking into defaults; the approval gate that froze them — misleading/minor
- **What we did:** AGENTS §0 requires user approval before every microdecision
  and every line; `TODO.md:52` ("Approve the bare-bones design + microdecisions")
  is still open — so unreviewed placeholders shipped as defaults: `max_turns=10`
  (F4), settle 0.5 s (F6), `temperature=0.2` in the live provider vs greedy 0 in
  every bench (`provider.py:74`), `DEFAULT_MODEL="holo4-27b"` (profile A) while
  the configured everyday default profile is B (`cli.py:24` vs
  `profiles.yaml:15`) — the model id only works when A (or an alias) is served.
  E/F ctx values are self-described "plans… not measurements"
  (`profiles.yaml:164-166`) now serving evals.
- **Difference:** per-line pre-approval is a team-review gate (commercial-scale
  process) applied to a one-laptop project; its actual effect was the opposite of
  review — defaults nobody chose. A personal-tool equivalent: decide, log the
  decision + provenance ("measured" vs "placeholder, revisit by <date>") next to
  the value, move on.
- **Recommend:** one defaults table (config or doc) where every number carries
  provenance; placeholders get an expiry/revisit note. Fix `DEFAULT_MODEL` to
  follow the served profile or fail loudly with the served id.

### F12. Screenshot/frame hygiene: Pictures transient, frames unbounded — minor
- **What we did:** GNOME's Screenshot portal saves into `~/Pictures/Screenshots`
  (57 files currently there, latest dated 2026-12-20 — i.e. pre-reset tools;
  current `observe.py:36-38` moves the file to the caller's `runs/frames/` path,
  so the success path is clean, but a crash between portal-save and move orphans
  the PNG in Pictures). Inside the stack, `runs/frames/<stamp>/` and model-io
  images (`cli.py:35`, AGENTS §2b) accumulate forever — no retention/cleanup
  anywhere in cli/observe/model_log.
- **Difference:** the portal API gives no output-dir choice, so Pictures is
  unavoidable *transiently*; the senior move is try/finally cleanup of the
  portal file and a retention cap on our own frames (e.g. keep last N runs,
  model-io excepted only while debugging).
- **Recommend:** finally-cleanup in `observe.capture`; prune `runs/frames` older
  than N runs at startup. Severity minor: disk is plentiful, trust is the issue.

### F13. Git/scope hygiene calibrated for a team, root not even a repo — minor
- **What we did:** rule "most trees are their own git repos, commit before
  editing, leave the tree clean" (AGENTS §2 rule 5) while `~/projects/ai-stack` itself is
  not a git repo, and deliverables like this audit's sibling reports sit
  untracked (`apps/freefall/docs/harness-failure-report.*`, `report-assets/`).
  Reversibility itself is right; the per-tree granularity + clean-tree rule is
  multi-contributor hygiene with one contributor.
- **Recommend:** keep git (it has repeatedly saved us), but one repo at the root
  (or accept untracked report inputs as normal), and drop "leave the tree clean"
  as a hard rule in favour of "commit before risky edits".

---

## What we got RIGHT by this lens (not a hit piece)

1. **Live max_tokens = 32768** (`cli.py:236`) — the one place the budget instinct
   was correct: effectively unbounded, cap-as-circuit-breaker only. The eval
   side (F1) should have copied it.
2. **Thinking off for live actions** (`provider.py:86`) — *measured*, not assumed:
   low-effort thinking burned the whole 40-token action budget, 0/15 steps
   (W6-B2). Right call for click/type actions; wrong only in being unconfigurable
   and silently defining bench comparability (F2).
3. **Edge TTS timeouts derived from measurement** — median 0.84 s, worst 8.0 s →
   connect 10 s / receive 20 s (`voice.py:29-34`), explicitly replacing the old
   false-firing 2.5 s bound. Timeout *values* here are the model to copy (F8 is
   about the deleted fallback, not the numbers).
4. **Context maxima measured, not guessed** — A 56K/B 100K/D 96K at ≥500 MiB
   headroom, with the end-of-prefill compute-graph limit identified (F5 is about
   not *using* the measurements, and about parity defaults, not the measuring).
5. **Eval runner resumability** — appends JSONL, skips done ids, per-run `.meta.json`
   with items hash, mode, sampling, served models (`runner.py:130-159`). Exactly
   the personal-tool pattern (resume, don't restart); the live provider should
   learn from it (F3).
6. **Truncation forensics preserved, not hidden** — `acc_excl_trunc`, trunc/invalid
   counts in every row, superseded 256-cap rows kept in `superseded-trunc256/`
   (EVAL-RESULTS §4/§8). The data hygiene is right; the headline ordering (F10)
   and the rescue-after-publication workflow (F1) are the issues.
7. **Mock harness-eval honesty** — harness-eval.md:95-104 states plainly the mock
   validates plumbing and that claiming prompt/frame effects from it "would be
   fabrication", with prompt-sha256/image-sent proof per row. This is the tone
   F9 asks for everywhere.
8. **Model-I/O ground-truth logging** (AGENTS §2b): exact request/response per
   call at every turn, never summarised — diagnosis from logs, not model claims
   or commercial-style telemetry summaries. Repeatedly paid off (settle race,
   silent-done bugs).
9. **SPEC rejected an artificial download budget up front** (SPEC.md:19: "do not
   impose an artificial small-download budget") — the correct instinct, stated
   early; F1/F4/F5 are places it wasn't followed through.
10. **No-budget defaults where safety actually lives** — mic off by default, no
    raw-audio retention (WAV deleted post-transcription, `voice.py:240-241`),
    no keyboard grab, thinking-off forced rather than trusting template defaults
    (served templates differ per profile; per-request kwargs in runner/provider).
    Constraints that protect the user are real; constraints that protect a
    hypothetical invoice are not — and we mostly told them apart.
11. **Portal consent timeout raised to 300 s when a human is the bottleneck**
    (W12-DRIVE) — the right direction; F7 only asks to split it by call type and
    persist the token the old stack already had.

---

## Priority order if only three things change

1. **F1+F10** — eval budgets high/auto-rerun, truncation out of headline scores.
   (Stops publishing manufactured 0%s and fake rankings.)
2. **F4+F3** — task-level wall-clock + no-progress breaker instead of 10 turns;
   streaming + stall timeout + turn retries instead of 120 s total. (The tool
   stops dying mid-task on this machine's measured latencies.)
3. **F7+F8** — persisted portal restore token; Piper TTS fallback. (Removes the
   two daily-friction regressions vs the old stack.)

Root cause, one line: AGENTS §0's "approve every microdecision and every line
first" converted a one-user tool into a gated pipeline while its author was
asleep/absent — unreviewed placeholders (10 turns, 0.5 s, 1024/256 caps, 32K
parity) hardened into defaults, and commercial defaults (budget caps, small
timeouts, per-piece timeout copying) filled the vacuum. The fix is procedural as
much as numerical: measured-or-labelled defaults, decided and logged, not gated.
