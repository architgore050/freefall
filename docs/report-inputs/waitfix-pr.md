# Wait-loop + dead-connection fix (branch `fix-wait-loop-retry`)

Live run `20261231T192952` crashed with a raw traceback after repeated
`wait` calls. Two root causes, both confirmed in code:

1. **Wait exemption never tripped the breaker** — `brain.py` reset both
   no-progress streaks for any turn containing an ok `wait` (HI-01),
   unconditionally. Wait-looping on a static screen therefore never
   stopped (`src/freefall/brain.py`, the `any(... == "wait")` reset).
2. **Dead-connection error escaped unwrapped** — `provider._post` mapped
   only `HTTPError` / `URLError` / `TimeoutError`. A
   `http.client.RemoteDisconnected` raised while reading a dead server's
   reply propagated raw past `cli._run`'s `ProviderError` handler
   (`src/freefall/provider.py:_post`, `src/freefall/cli.py:_run`).

## Fixes

- `provider.py:_post`: map connection-class failures —
  `http.client.HTTPException` (incl. `RemoteDisconnected`),
  `ConnectionResetError`, `BrokenPipeError` — to
  `ProviderError(retryable=True)`, joining the existing `URLError` /
  timeout semantics. The existing one retry + backoff in `chat` now
  applies, and `cli._run` exits 1 with `freefall: provider error: ...`
  instead of a traceback. `HTTPError` stays non-retryable.
- `brain.py`: a wait turn resets the streaks only if the frame after the
  wait actually changed vs before it (the existing framediff
  `_change_now > FRAME_UNCHANGED_THRESHOLD` computation, same test the
  scroll-progress exemption uses). Waits on an unchanged/unobserved frame
  count toward the identical-command and unchanged-frame streaks like any
  command, so wait-looping stops via `no_progress` with an honest summary.
  HI-01 is preserved for waits that do change the screen (page load:
  skeleton -> content). Scroll exemption unchanged.

## Tests

- `tests/test_provider.py`: parametrized `_post` mapping for
  `RemoteDisconnected` / `ConnectionResetError` / `BrokenPipeError` /
  `BadStatusLine` -> retryable `ProviderError`; chat retries once after a
  `RemoteDisconnected` then succeeds; `HTTPError` stays non-retryable;
  `cli.main(["run", ...])` against a dead connection exits 1 with a
  provider-error line and no traceback.
- `tests/test_brain.py`: the two old wait-reset tests were updated with
  justification comments (their unconditional-reset premise was the bug):
  the identical-streak test now changes the frame every capture so waits
  still reset; the unchanged-frame test now asserts the wait completes
  the streak and stops `no_progress`. New: repeated waits on unchanged
  (framediff-identical) frames stop within limit+1 waits; wait on a
  changed frame resets (skeleton -> content); mixed wait/scroll turns on
  changing frames progress to budget, on unchanged frames stop.
- Full suite in the worktree: **325 passed**
  (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider`).

Branch only — not merged; orchestrator merges after user review.
