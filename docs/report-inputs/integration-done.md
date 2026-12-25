# Integration done — HI implementation lanes W1–W7 into `main`

Date: 2026-12-26 ~04:55 IST. Integrator lane. Server/GPU untouched (not started, not restarted).

## Gate

Polled `git branch --list 'hi-*'` + per-branch logs + worktree cleanliness.
All six requested branches appeared based on checkpoint `5b21dec`
(`checkpoint 2026-12-26 pre-harness-improvement batch`); tips were stable
and worktrees clean. `checkpoint-done.md` exists at
`docs/report-inputs/checkpoint-done.md` (left untracked, per its own design:
it cannot contain its own commit hash). An extra branch `hi-w7-tts`
(`8a91a4d`, TTS say/done) also existed; it was initially left unmerged
(not in the first merge list) and was then merged on direction so the
benchmark reflects the full batch including TTS wiring — **hi-w7-tts merged**
(see Update at the end).

## Merge order and test counts

Sequential `--no-ff` merges into `main` (apps/freefall), full suite after
each: `umask 022; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q`
(main `.venv`).

| # | Branch (tip) | Merge commit | Tests after |
|---|---|---|---|
| 1 | `hi-w1-appnames` `51422f3` | `5424f7a` | 105 passed |
| 2 | `hi-w2-wait` `8855670` | `0dabe2c` | 114 passed |
| 3 | `hi-w3-trust` `20e2ec8` | `8cb43c4` + fix `04fa2d5` | 124 passed |
| 4 | `hi-w4-honesty` `a91552f` | `d3b4e91` | 135 passed |
| 5 | `hi-w5-parser` `73810c9` | `ed9952a` | 147 passed |
| 6 | `hi-w6-breaker` `d5664da` | `fc09093` | 153 passed |
| 7 | `hi-w7-tts` `8a91a4d` | `70addc1` | **158 passed** |

Final merge HEAD: `fc09093` (this doc is committed on top of it).
All branch tips verified ancestors of HEAD. Worktrees
`freefall-w1`…`freefall-w7` removed after successful merges; branches kept.

## Conflicts and decisions

Rule applied throughout: keep every lane's feature; prefer the more
specific/newer logic at the exact overlap point; no new features.

### W3 into W2 — `brain.py` (1 file)
- Docstring: kept both paragraphs (W2 wait-reset + W3 trust rules).
- No-progress block: W3's refused-done reset (`prev_cmd_key=None`,
  `same_cmd_streak=0`) placed before, and the guard became
  `if no_progress_limit and not refused_done:` wrapping W2's wait-reset
  body. W2's body already contains the single `cmd_key` streak block, so
  no double-counting.
- `prompt.py` auto-merged (W2 `wait` grammar + W3 trust rule lines).
- Integration breakage: W2 wait-streak tests asserted bare `done` ⇒
  `done=True`; under HI-09 a bare done is `done_unverified`. Fixed those
  two tests only by passing `done_check=lambda s,t: True` (commit
  `04fa2d5`); streak assertions unchanged. W3 semantics kept as default.

### W4 into W1–W3 — `brain.py` (4 hunks), `tests/test_brain.py` (2 hunks)
- `BrainResult`: kept W3 `verified`/`done_claimed` fields; `stopped`
  enumeration extended with W4's `"error"` (HI-20 terminal trace kind).
- Docstring: kept wait + trust paragraphs, added W4 traceability paragraph.
- Validation: kept W3 `prose_budget` check *and* W4 HI-16 None-sentinel
  resolution (`want_initial`/`want_per_action`).
- Command loop: W3's pre-execute done-refusal/verified block composed
  sequentially **before** W4's MD-37 blind-first-click guard (disjoint
  verbs: `done` vs `click`); the common execute / pending-error /
  `want_per_action` path below is shared. Refused done still breaks with
  `refused_done=True` and is exempt from the streak guard.
- Tests: W3 refusal flow + W4 `initial_frame=False` combined in the two
  colliding tests; three W4 bare-done tests given `done_check=True`
  (same HI-09 integration rule as W2), assertions preserved.

### W5 into W1–W4 — `dryrun.py`, `evalharness.py`, `live.py`, 3 test files
- `dryrun.py` / `evalharness.py` / `live.py` press+error returns: kept
  W5 `suffix_for(...)` (`[posted]`/`[error: kind]`) **and** W2 `wait`
  branches (DryRun recorded-not-slept, Live sleep, OSWorld WAIT action).
- `live.py __init__`: kept W1 `desktop_dirs` *and* W5
  `_geometry_warned` + `_geometry()` (which `_pixel` now uses).
- `live.py _open`: **decision** — W1 resolution (desktop-entry/alias/PATH,
  near-match suggestions, never launch unresolved names) supersedes W5's
  raw `gtk-launch <app>` fallback, which would have defeated W1's
  fuzzy-never-launch rule. W5's suffix vocabulary was kept by appending
  ` [posted]` to W1's two success strings and ` [error: not-found]` to
  the final no-match string; W1 exact-string test assertions updated
  accordingly. Near-match and entry-launch-failure strings unchanged
  (still `cannot open …`, which the brain's error detector keys on).
- `commands.py` (W2/W5) and `prompt.py` (W2/W3/W5) auto-merged; verified
  `WAIT_MAX_S`, `error_kind`, `suffix_for`, keyname warning, and the
  press-not-type prompt sentence all present.
- Tests: appended blocks from both sides concatenated; imports combined
  (`TOOLSETS, VERBS, WAIT_DEFAULT_S, WAIT_MAX_S, looks_like_keyname`).

### W6 into W1–W5 — `brain.py` (5 hunks)
- Imports: kept `VERBS` (W3) + W6 `framediff` imports.
- Docstring: Breakers paragraph now states the framediff threshold
  semantics; wait/trust/traceability paragraphs kept.
- Frame baselines: W6 framediff replaces exact-hash comparison
  (`frame_hash` → the identical `frame_digest`; `prev_frame_hash`
  dropped). Baselines (`prev_frame_fp`, `prev_frame_digest`) are now set
  at every captured-frame site: initial frame, W4 blind-click guard, and
  the W2 wait-reset branch (fresh frame becomes the baseline, streaks reset).
- Per-action capture condition composed as
  `want_per_action and cmd.ok and cmd.verb != "say"` — W4 HI-16 decoupling
  (explicit `per_action_frames=False` still wins) + W6 say exemption.
- No-progress block composed as: W3 refused-done exemption → guard →
  W2 wait branch (reset both streaks) / else branch = single `cmd_key`
  count + W6 framediff frame-streak (with change-fraction in the stop
  reason) + W6 HI-10 second-turn warning + say-only exemption.
- Tests: W6 bare-done tests given `done_check=True`; the frame-iterator
  and say tests given `initial_frame=False` (HI-16 default-on would
  otherwise consume/shift their capture sequence).
- Env integration: W6 adds `Pillow>=10` to `pyproject.toml`; the main
  `.venv` lacked it (collection error in `test_brain.py`). Installed
  `pillow==13.0.0` into the main venv via `uv pip` from local cache —
  declared dependency only, no code change.

## Result

- Final suite (main venv, after W7): **158 passed**, 0 failed
  (153 at the W6 stage, +5 W7 `test_cli_speak` tests).
- HEAD (last merge): `70addc1` on `main`; this file committed on top.
- Merged: `hi-w1-appnames`, `hi-w2-wait`, `hi-w3-trust`, `hi-w4-honesty`,
  `hi-w5-parser`, `hi-w6-breaker`, `hi-w7-tts`. Missing: none.
- Untracked in main tree, left as-is (other lanes' files):
  `docs/report-inputs/checkpoint-done.md`,
  `docs/report-inputs/probe-batch-evidence/`, `docs/report-inputs/probe-batch-results.md`.
- Not deployed/restarted (server off, per instructions); no GPU touched.

## Update 2026-12-26 — hi-w7-tts merged

On direction from the parent session (benchmark must reflect the FULL
merged batch including TTS wiring), `hi-w7-tts` (`8a91a4d`: speak
say/done in `freefall run` via TTS, `--no-speak`) was merged into
`main` as merge commit `70addc1`, after the W1–W6 record above
(first recorded in doc commit `3465d8e`).

Conflicts (2 files, both trivial compositions keeping all features):
- `cli.py`: kept both run flags — W3 `--answer-allowed` and W7
  `--no-speak`. W7's `_Session(speak=...)` injection (run mode speaks
  ok say/done only; voice path stays silent here to avoid double-speech;
  TTS failure warns and never breaks the turn) auto-merged with the
  W3/W4 cli changes.
- `dryrun.py`: say line keeps W7's wording (no `(not spoken)` — run
  mode now speaks it via the TTS wrapper) + W5's `suffix_for(cmd)`.

Tests: **158 passed** in the main venv after the W7 merge
(153 + 5 new `tests/test_cli_speak.py` tests). Worktree
`freefall-w7` removed; branch `hi-w7-tts` kept and verified ancestor
of HEAD `70addc1`. Server/GPU still untouched — bench lane may now
start its runs against the full W1–W7 batch.
