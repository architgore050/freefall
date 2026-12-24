# FIX-LANE — AUDIT-1 sequential fixes: done record

Date: 2026-12-25 (work done 00:2x–03:26 IST). Workstream FIX-LANE, per
`docs/report-inputs/audit-practical-intuition.md`. Commits in `apps/freefall`
(own commits only; concurrent OSWorld/report commits by other sessions landed
on top during this window and are not mine).

## Per-finding status

| Finding | Status | Commit / evidence |
|---|---|---|
| F1 eval token budgets | **Verified-only** (HALLU-3 reruns; no code — evals/ is outside freefall + GPU gate) | Read-only check of `evals/results/*.meta.json` + JSONL after HALLU-3 `ALL_DONE_D16` (03:20): mmvp-D-on@16384 trunc 0/300, correct 249/300; truthfulqa-A-low@16384 trunc 0/300, correct 228/300; truthfulqa-D-on@16384 trunc 9/300 (was 12@8192), correct 223/300. Numbers/caveats left to HALLU-3; README hallucination section untouched. |
| F2 thinking comparability | **Fixed** | `888dde3`: `provider.THINKING_MODES` + `_thinking_kwargs` (off=`enable_thinking:false`; on≡xhigh=`enable_thinking:true`+`reasoning_effort:xhigh`, matching bench runner labels); `--thinking` on run/voice/evalharness (default off, measured live policy); recorded per evalharness row + summary column + model-io log; harness-eval.md table documents where freefall defaults still differ from bench (thinking, max_tokens 32768 vs 40, temp 0.2 vs greedy). |
| F3 timeout coherence | **Fixed** | `026f053`: default per-call timeout 120s→600s (`cli.DEFAULT_TIMEOUT_S`, both run/voice and evalharness flags) with derivation in code: TTFT p95 42.9s + 32768 tok @ ~117 tok/s ≈ 323s worst case; one retry in `provider.chat` on timeout/connection errors only (`ProviderError.retryable`), every attempt model-logged, safe because no action executes before a reply parses. |
| F4 turn budget | **Fixed** | `563b25f`: product default 100 turns (was placeholder 10) **or** 600s wall-clock per task (`--max-wall-time`, 0 disables), configurable on CLI + `voice_loop`; `brain.run` no-progress breaker stops after 3 consecutive identical command turns or 3 turns with unchanged frame (`stopped="no_progress"` / `"wall_time"`, reason recorded in trace). evalharness stays 5/task, now labelled eval protocol in `--help`. |
| F5 context defaults | **Not in FIX-LANE scope** | No change (expected-items list did not include F5; profiles.yaml is another tree). |
| F6 settle sleeps | **Not in FIX-LANE scope** | No change (not in expected-items list). |
| F7 consent friction | **Partly fixed; restore-token deferred** | `5ffbfb4`: non-interactive Screenshot portal timeout 300s→15s (`observe.SCREENSHOT_TIMEOUT_S`; portal default 300s documented as consent-only). Restore-token persistence **deferred** — blocker note in `desktop.py` at the consent prints: a persisted ScreenCast token could skip the picker but not the RemoteDesktop "Allow Remote Interaction" consent, and token semantics (returned in Start results; invalid/non-monitor token discard+retry-once) can only be validated in a live dialog cycle with the user present to approve; fake-only construction would prove our dict, not GNOME acceptance, and a wrong key breaks `--live`. Needs one supervised live session. |
| F8 TTS resilience | **Fixed** | `1db859a`: Edge stays the sole primary path; on Edge failure/timeout/empty audio, local Piper (`en_US-lessac-medium`) speaks, loaded lazily only at that point (`PiperFallback`, model load inside first `speak`). Fake-tested (failure→fallback, empty→fallback, success→fallback untouched/unconstructed, lazy default construction). Real Piper synth verified without playback: `synthesize_to` produced a 58,412-byte WAV on CPU. No live audio played (sink state unknown/asleep). |
| F9 tiny-n reporting | **Fixed** (in outputs/docs touched) | `552a4dd`: `evalharness.render_summary` now prints `(n=<group size>)` beside every pass count; harness-eval.md mock table gains an `n` column + "plumbing check, not model scores" heading and no-percentage rule; README harness line labelled plumbing check with (n=6). README hallucination section/numbers untouched (gate). |
| F10 truncation in headline | **Verified-only** (like F1) | `evals/score.py` already computes `acc_excl_trunc` alongside `acc` with trunc counts (read-only verified, lines 22–26); HALLU-3's 16384 reruns reduced trunc to 0/0/9 on the three re-checked rows (see F1). No freefall code; publishing order owned by HALLU-3. |
| F11–F13 | **Not in FIX-LANE scope** | No change (not in expected-items list). Noted: temperature 0.2-vs-greedy difference is now documented under F2 rather than changed. |

## Tests

Command (per AGENTS.md): `umask 022 && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider` in `apps/freefall`.

- Baseline at start: 70 passed.
- At my last commit (`5ffbfb4`): **85 passed** (15 new/updated tests:
  provider retry/timeout/thinking x6, brain breakers x3 + budget test
  updated, evalharness thinking/n x1 + summary assertion, voice TTS
  fallback x5, observe timeout assertion x1).
- Current HEAD (after concurrent OSWorld-session commits landed on top):
  **92 passed** — the extra 7 are that session's tests, not FIX-LANE's.
- Tests green after every item.

## Live smoke (after HALLU-3 done)

Gate sequence respected: no GPU/server/evals touch until
`evals/logs/hallu3-D16.txt` showed `ALL_DONE_D16` (03:20:41, rc=0 both
reruns), then polled. Profile note: the server was restored by the HALLU-3
side to **B** (default profile; llama-server pid started 03:21 serving
`B-holo4-35b-a3b` GGUF), not A — no A-restore mechanism was exercised by me
(old `bin/aistackctl` does not exist in the reset tree). One minimal dry-run
smoke against the served model (no `--live`, no `--observe`, no portal):

```
freefall run --text "Reply with just the answer: what is 2+2?" \
  --model "/home/archit-gore/models/skydive/B-holo4-35b-a3b/Holo4-35B-A3B.i1-IQ3_XXS.gguf" --thinking off
→ rc=0, done: 4 (1 turn, dry-run)
→ banner: max_turns=100 max_wall_time=600.0 max_tokens=32768 thinking=off mode=dry-run
→ model-io 20261225T032522/requests.jsonl request chat_template_kwargs={"enable_thinking": false}
```

## Deferred / follow-ups for the user

1. **F7 restore-token**: implement + verify in one supervised live `--live`
   session (approve once, confirm second start skips the picker; discard
   token if a non-monitor source comes back). Code spot marked in
   `desktop.py`.
2. **F5/F6/F11–F13**: untouched per FIX-LANE scope; audit recommendations
   stand as written.
3. Existing long-running brain processes (if any `freefall serve`/voice
   session is running elsewhere) still run pre-fix code until restarted —
   no deploy/restart was done from this workstream (user asleep, GPU gate).
