# compaction-fix — headroom-aware compaction, provider fit-cap, settle-poll hygiene

Branch `compaction-fix` (worktree `apps/freefall-compact`, off main f242694).
Fixes the run 20261226T161420 death: Basalt HTTP 400, prompt 30,357 +
max_tokens 32,768 > ctx 57,344, task died with no compaction fired.

## Root causes
1. **Trigger ignored the planned reply size.** `brain.run` compacted only
   when `last_prompt + margin > ctx` (margin floored at 4,000) or
   `last_prompt >= 40,000`. Prompt 30,357 satisfied neither, yet
   30,357 + 32,768 already exceeds a 57,344 window — the request was
   invalid long before the prompt alone hit 40K.
2. **No per-request safety net.** `provider.chat` sent the caller's
   `max_tokens` (32,768) unconditionally; nothing capped it against the
   remaining context.
3. **Settle polls persisted.** Every settle poll went through
   `cli._Session.capture()`, which wrote `runs/frames/<stamp>/fNNNN.png`
   and called `model_log.note_capture()` per poll (f0002…f0037 spam)
   although only the final settled frame was ever sent.

## Fixes
- **Headroom trigger (`brain.py`)**: new `planned_max_tokens` param.
  Compaction now fires BEFORE sending when
  `last_prompt + planned_max_tokens + margin >= context_tokens`
  (traced as `trigger: "headroom"` with planned/context/margin fields);
  post-compaction fit predictions include it too. Summarize-then-drop
  tiers and the one-shot overflow-retry are unchanged.
  `planned_max_tokens=0` (library callers) keeps the historical trigger.
- **Context resolution (`provider.fetch_n_ctx` + cli)**: `--context-tokens`
  unset (new default) resolves ONCE per session from server `/props`
  `n_ctx` (`/v1` stripped; any failure → 57,344 fallback); an
  explicit flag wins, `0` disables. Session-start/model-io records carry
  `context_tokens` + `context_source`. CLI run/voice and evalharness-live
  pass `planned_max_tokens=args.max_tokens` and the resolved context to
  brain and to the provider (task + summarizer calls).
- **Provider fit-cap (`provider.py`)**: when ctx is known, sent
  `max_tokens = min(requested, max(256, ctx − est_prompt − 1024))`,
  est = chars/4 + 2400/image (~2150 measured, deliberately conservative).
  When the cap binds it is never silent: model-io `note` on the entry
  (`fit_cap: max_tokens 32768->3920 (...)`), timings record fields
  (`requested/sent/est/fit_capped`), and a brain trace `fit_cap` entry.
  Unknown ctx (`None`/`0`) never caps blind.
- **Settle-poll hygiene (`brain.py` + cli/evalharness/computer)**: a
  path-aware capture (`capture(path=...)`, Computer/OSWorld/session)
  receives TEMP paths for polls; brain deletes each poll after its
  fingerprint, then takes ONE persistent final capture (`path=None` →
  `runs/frames/...` + `model_log.note_capture`). If the persistent final
  capture fails twice, the latest temp poll stands in and is deleted
  after history encodes it. Legacy no-arg captures keep the old shape;
  eval/brain behaviour otherwise unchanged.

## Tests (new)
- `test_headroom_trigger_compacts_before_send_on_planned_max_tokens`:
  server reports 30,357 (turn 7, framed) with planned 32,768 vs ctx
  57,344 → summarize-compaction traced (`trigger: headroom`) BEFORE the
  next send; compacted history carries the summary marker + kept tail.
- `test_fit_cap_caps_max_tokens_and_notes_it` (est 52,400 → sent 3,920,
  model-io note + timings), `test_fit_cap_noop_without_context_and_floors_at_256`,
  `test_fetch_n_ctx_from_props`, `test_fit_cap_binding_is_traced` (brain).
- `test_settle_polls_use_temp_paths_and_only_final_frame_persists`:
  ≥5 temp polls all deleted, exactly 1 persistent final frame, poll
  paths absent from trace.
- Full suite: **299 passed** (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, umask 022).

## Live verify (Agent-Venus Basalt :8080, run 20261231T182949-compactverify)
Scripted scroll loop, fake capture cycling real frames
`runs/frames/20261226T161420/*.png` (polls copy the current frame to temp
paths, final advance per turn), 40 turns, planned 32,768, ctx from /props:
- Completed all 40 turns (`stopped=budget`), **no 400 / no call errors**.
- **9 headroom compactions**, 4× `summarize_then_drop+drop_middle`
  (rest `drop_images` when the segment was below keep_turns).
- **Peak prompt_tokens 21,793; peak sent max_tokens 32,768; peak sum
  54,561 ≤ 57,344** on every call (asserted from the model-io log,
  incl. summarizer calls).
- 120 poll temp files created, **0 still exist**; 41 persistent frames.
- Artifacts: `logs/model-io/20261231T182949-compactverify/requests.jsonl`,
  trace `/tmp/opencode/compact-live/trace.jsonl` (verify script
  `/tmp/opencode/verify_compact_live.py`, not committed).
