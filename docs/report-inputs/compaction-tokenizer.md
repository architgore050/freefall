# Tokenizer-exact compaction budgeting (branch `compaction-tokenizer`)

## Bug (runs 20261231T192952, 20270101T113141)

Both runs died identically on BASALT G (Agent-Venus): turn 1 prompt
6,047, turn 2 prompt 14,184 — then turn 3 request rejected:
`prompt (30580 tokens) + max tokens (32768) exceeds context (57344)`.

Three compounding defects, all in the merged compaction-fix (6342a7d):

1. **Stale trigger input.** The brain triggered on the PREVIOUS
   request's actual usage (`last_prompt`). After turn 2, messages had
   grown by 4 more frames (7 total): real cost 30,580, but
   `last_prompt 14184 + planned 32768 + margin 8137 = 55,089 < 57,344`
   — just under the headroom trigger. The growth since the last
   reading was invisible.
2. **Image estimate drift.** Provider estimated 2,400 tokens/frame;
   Basalt G at host resolution 2560×1600 actually charges ~4,032.
   Turn-3 estimate was 18,273 vs actual 30,580, so the fit-cap
   computed `allowed = 57344 − 18273 − 1024 = 38,047 > 32,768` and
   did not bind. (Brain's own ruler was worse: 1,200/frame.)
3. **Silent ctx discovery failure.** On the then-running Basalt
   binary `/props` carried no `n_ctx`; the fetch fell back to the
   57,344 flag value with no trace of where the budget came from.

## Tokenize endpoint findings (per engine)

Source-verified AND live-probed against serving G (2027-01-01,
Basalt @131072, ctx-raise lane complete):

| Engine | Endpoint | Shape | Live result |
|---|---|---|---|
| Basalt (`engines/src/basalt/serve`) | `POST /tokenize` (root) | `{content, parse_special}` → `{tokens:[ids]}` | **200**, works |
| Basalt | `POST /v1/tokenize` | — | 404 (probe order matters) |
| Basalt | `POST /api/extra/tokencount` | `{prompt}` → `{results:[{value}]}` | 200 (fallback shape parsed) |
| Basalt | `POST /apply-template` | `{messages}` → `{prompt}` | exists in source; not used (see below) |
| Basalt | `GET /health` | `{max_context, ...}` | **131072** — the reliable ctx source |
| Basalt | `GET /props` | `default_generation_settings.n_ctx` | present on current build (131072); absent on the binary the crash runs used |
| llama.cpp (`tools/server`) | `POST /tokenize` (root) | `{content, add_special, parse_special}` → `{tokens:[ids]}` | source-verified; same shape as Basalt |
| llama.cpp | `POST /apply-template` | `{messages}` → `{prompt}` | exists; not used |

Design choice (per directive): exact count = server `/tokenize` over
the concatenated TEXT parts + `TEMPLATE_OVERHEAD_TOKENS_PER_MESSAGE`
(16/msg; chat-template wrappers raw tokenize cannot see) + shared-config
image charges. `/apply-template` would render the true wrapped prompt,
but sending full media payloads a second time per turn to render
placeholders is heavier and engine-variant; the overhead allowance
calibrated live (below) lands within ~35 tokens, conservative side.

## Shared config (single source of truth)

`~/projects/ai-stack/config/inference-tokens.yaml` (config repo):
per-profile `image_tokens_per_frame` + optional per-size (`WxH`) map.
Measured 2027-01-01 from usage deltas over `logs/model-io/*/requests.jsonl`
(10,021 assistant calls; per-added-image delta, text removed at chars/4):

| Profile | Engine/model | Charge | Evidence |
|---|---|---|---|
| A | llama.cpp holo4-27b | **2105** (any size) | n=6636 deltas, median 2105, p10–p90 2090–2124 |
| B/D | llama.cpp (unmeasured) | 2105 (A-family default) | until measured |
| F | Basalt Qwen4-35B-A3B | **2096**; 1920×1080: 2042 | n=1341 median 2096; 1080p probe 2042 (video-frames.md) |
| G | Basalt Agent-Venus | **1920×1080: 2088; 2560×1600: 4032**; profile default 4032 | bimodal: n=54 @2088, n=42 @4032 — the crash frames were 2560×1600 |

The 2400→4032 gap at host resolution is the drift that killed both
runs. `default: 2400` remains for unknown engines. Serve scripts cite
the file as THE source (`config/serve-F.sh`, `serve-G.sh`, `serve-E.sh`
comments): neither engine accepts an image-tokens knob (both tokenize
natively), so the launch side's obligation is keeping these measured
values current. Freefall resolves: explicit override >
`FREEFALL_IMAGE_TOKENS` env > config file (env
`FREEFALL_INFERENCE_TOKENS_CONFIG` relocates; default
`~/projects/ai-stack/config/inference-tokens.yaml`) > builtin mirror.
Image size is sniffed from the PNG data-URL header (IHDR), so the
2560 vs 1080p G split applies per part. Loader hand-parses the fixed
tiny YAML subset (no new deps) and never fails a session open:
missing/broken file → builtin mirror, `source` field says which.

## Implementation

- `provider.PromptTokenCounter`: probes `{root}/tokenize` then
  `{root}/v1/tokenize` via `_post` (mockable), caches the working
  endpoint per session; 404/501 probes advance, all-fail poisons the
  cache for the session; connection-class errors return None without
  poisoning (server may still be loading). Lenient reply parsing
  (`tokens` list, `results[].value`, count fields). Video parts
  charged per frame pair × image charge.
- `provider.chat(..., prompt_token_counter=...)`: exact count binds
  the fit-cap; timings/model-io note carry `exact_prompt_tokens` +
  `prompt_token_source` (`tokenize` | `estimate_fallback`).
  `cap_max_tokens_to_fit` gained the same fields (back-compatible).
- `brain.run(..., token_counter=..., model=..., image_token_config=...,
  image_tokens_per_frame=...)`: trigger input = exact pre-send count
  when the counter returns one, else last actual usage, else the
  config-charged estimate — always traced (`prompt_token_source`,
  `exact_prompt_tokens`, `token_count_error`). Tiers unchanged
  (summarize-then-drop → strip/drop-middle); after tiers the
  compacted history is RE-COUNTED exactly for the fit verdict and
  traced as `prompt_tokens_after_exact`. The estimate ruler
  (`_estimate_tokens`) now charges via the shared config instead of
  the legacy flat 1200.
- `provider.fetch_context_info`: `/props` → `/health` (Basalt
  `max_context`) fallback, returns `(ctx, source)`; cli traces
  `server:/props` | `server:/health` | `fallback:57344` in
  `context_source`. `fetch_n_ctx` kept as wrapper.
- Wiring: `_Session` (run+voice) and the evalharness live path build
  one counter per session; passed to `provider.chat`, the summarizer,
  and `brain.run` (via `voice_loop` / `evalharness.run_task|run_all`
  passthroughs). No counter (library callers/tests) → previous
  behavior, estimate traced.

## Tests

`tests/test_tokenizer_compaction.py` (11 new): config load +
profile/size charges + env override + builtin mirror; counter exact
count, endpoint caching, 404 poisoning, connection-error retry,
reply-shape parsing; `/health` Basalt ctx parse; fit-cap binds on
exact 30,580 → sends 25,740 (the request that 400'd at 32,768);
estimate_fallback tracing; brain crash shape (stale 14,184 misses,
exact ~26K at 6 frames fires headroom before the send, no send ever
exceeds budget, compacted send re-counted ≤ ctx); estimate-fallback
brain path with G/2560×1600 charges. One existing assertion updated
with justification (`test_video_frames`: pair charge is now the
config default 2400, pair arithmetic pinned via explicit override).

Full suite: **334 passed** (worktree venv, py3.13).

## Live verification

DONE (calibration probes, 2027-01-01, G Basalt @131072 serving):
`PromptTokenCounter` against the live server — endpoint cached at
`/tokenize` — counted a 2-message text prompt at 41 vs server usage
36, and the same prompt + a real 2560×1600 frame at 4,073 vs usage
4,038 (image delta actual 4,002 vs charged 4,032). Counter is within
~35 tokens and on the conservative side in both cases.

DEFERRED (40-turn scroll loop): `gpu.lock` is held by
`freefall-orchestrator-a5a8` for user long-task testing (eta
2027-01-01T15:06+05:30) and the orchestrator has not signaled
test-batch re-acquisition; a 40-turn loop would contend with the
user's session. Also note ctx is now 131072, so the loop must pass
`--context-tokens 57344` to exercise the trigger at the old window.
Exact rerun for the orchestrator:

```
freefall run --live --computer host --context-tokens 57344 \
  --max-turns 45 --text "scroll the page slowly many times and report what you see"
# assert: no HTTP 400 in trace/model-io; compact records carry
# prompt_token_source=tokenize with exact_prompt_tokens; every sent
# prompt_tokens + sent max_tokens <= 57344 (latency sidecar).
```

## Files

- freefall (this branch/PR): `src/freefall/provider.py`,
  `src/freefall/brain.py`, `src/freefall/cli.py`,
  `src/freefall/voice.py`, `src/freefall/evalharness.py`,
  `tests/test_tokenizer_compaction.py`, `tests/test_video_frames.py`,
  this doc.
- config repo (separate commit): `config/inference-tokens.yaml`
  (new), `config/serve-F.sh` + `config/serve-E.sh` citations
  (`serve-G.sh` already cites it, added by the ctx-raise lane).
