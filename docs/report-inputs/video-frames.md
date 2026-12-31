# Video-frames delivery mode (branch `video-frames`)

Optional `--video-frames`: each turn's post-action frames are sent to the
model as ONE `video_url` clip instead of one image per action. Default
OFF — the historical single-image-after-each-action (with the usual
settle) is unchanged. Branch only; orchestrator merges after user review.

## STEP 1 probe — format/token results (Basalt Agent-Venus :8080)

Clip A (6 PIL frames, red square moving **right→left**, non-guessable;
text-only guessed left→right wrongly). Question: direction + start/end.
Thinking off, temperature 0. prompt_tokens from server usage.

| Encoding | prompt_tokens | Correct? | Notes |
|---|---|---|---|
| text-only control | 67 | NO (guessed L→R) | proves the question discriminates |
| `video_url` dict data-URI, 640x360, 6f @2fps | 753 | YES | 686 visual tokens |
| `video_url` + `fps:2,max_frames:6` | 753 | YES | same (probe 1, L→R clip also 755) |
| `video_url` string data-URI | 755 | YES | identical tokens (probe 1) |
| `input_video {"url": data-URI}` | 755 | YES | identical tokens (probe 1) |
| 6× `image_url`, 640x360 | 1399 | YES | 1332 visual = 222/image |
| 1× `image_url` (last frame), 640x360 | 289 | NO (temporal Q) | 222 visual |
| `video_url`, 1920x1080, 6f @2fps | 6213 | YES | 6146 visual ≈ 1024/frame |
| 6× `image_url`, 1920x1080 | 12319 | YES | 12252 visual ≈ 2042/image |
| 1× `image_url`, 1920x1080 | 2109 | garbled | 2042 visual |
| `video_url`, 1080p, 1 raw frame (max_frames=4) | 2117 | — | ≈ one image (2050 visual) |
| `video_url`, 1080p, 2 raw frames (max_frames=4) | 2117 | — | one pair = one picture |
| `video_url`, 1080p, 1 frame repeated ×4 | 4165 | — | repetition costs a 2nd pair; do NOT pad-repeat |

Basalt native format (verified `engines/src/basalt-fork/docs/running.md`
§Video + `serve/frontend.py`): OpenAI `{"type":"video_url","video_url":
{"url": "..."}}` (string form and `input_video` also accepted, same
tokens). Sampling: 2 fps default, 4–768 frames, `fps`/`max_frames` on the
part, all frames scaled to fit `video-max-tokens` (12,288 for Qwen4),
**each pair of sampled frames read as one picture**.

### Winning encoding / cost model
`video_url` dict data-URI with `fps=2.0`, `max_frames=max(4, n_frames)`.
Cost ≈ **one image per frame pair** at any resolution (640x360: 228/pair
vs 222/image; 1080p: ~2048/pair vs 2042/image) → a 6-frame turn costs
~3 images instead of 6 (**~50% saving**); a 1–2 frame turn costs ~1 image
(no worse than today). Losers: repeated-frame padding (2× cost, no
benefit); string/`input_video` forms (identical tokens, less standard).

Probe 1 note: an L→R clip answered correctly even text-only (prior
guess), so probe 2's R→L clip is the discriminative one. Probe 1's
6×image call hit a 503 when the orchestrator stopped the server during
the pause; probe 2 re-ran all baselines successfully.

## STEP 2 implementation

- `provider.video_part(pngs, scale, grid_step, fps=2.0, runner=None)`:
  model-preprocess each captured frame exactly like `image_part`
  (shared `_model_frame_bytes`: PIL scale/grid, undecodable→original),
  write temp `f%03d.png`, ffmpeg libx264/yuv420p with `pad` to even
  dimensions → mp4 data-URI part `{fps, max_frames=max(4,n)}`. Any
  failure raises `VideoEncodeError`. `runner(argv)->rc` injectable.
- `brain.run(..., video_frames=False)`: capture/fingerprint/breaker
  behavior unchanged (frames still captured per action and diffed);
  only model-bound encoding changes. `_append_history` (text + tool
  modes) sends the turn's results text-only, then ONE user message with
  the video part. Initial frame stays a single image. ffmpeg failure →
  historical per-action image parts, traced `video_frames_fallback`.
  System prompt gains `VIDEO_FRAMES_RULES` (last frame = current screen).
  Compatible with `--batch-capture` (one deferred frame → 1-frame clip).
- Plumbing: `--video-frames` on `run`/`voice` (shared `_session_flags`)
  and `evalharness`; `voice.voice_loop(video_frames=...)`;
  `evalharness` Ablation field + `run_task`/`run_all` params, row fields
  `video_frames`/`video_sent`, prompt-sha accounts for the rules.
- Compaction: `_estimate_tokens` charges a video part
  `ceil(max_frames/2) × IMAGE_TOKEN_ESTIMATE` (one image-estimate per
  frame pair, the measured tok/s factor at 2 fps ≈ 1 image/s); default
  (no max_frames) assumes the 4-frame minimum. Tier-1 pruning and the
  task-message strip treat video parts as media like images.
- `model_log`: video parts are never inlined — saved once as
  `vid-<stamp>-<n>.mp4`, logged as `{"type":"video_path", path, fps,
  max_frames}` (same dedup-by-URL as images).

## STEP 3 tests + live probe

- `tests/test_video_frames.py` (15 tests): fake-runner part construction
  (argv, min/max_frames, data-URI), failure modes (rc≠0, missing binary,
  no output, empty), real-ffmpeg guarded test, brain text/tool-mode
  delivery (1 video/turn, 0 images, still 2 captures), default-off
  unchanged (video_part never called), fallback traced, compaction
  estimate + pruning, evalharness row, voice signature, CLI `--help`,
  model-log asset. Full suite: **308 passed**.
- Live probe (one scroll task through the real brain): the literal
  `freefall run --video-frames` paths were blocked by the environment,
  twice each — host dry-run `--observe` portal capture timed out
  (15 s, trace stops at the header, no request sent), and
  `--computer vm` (OSWorld venv + worktree PYTHONPATH + throwaway
  `/tmp` dbus-next target, since that venv lacks dbus-next for the CLI
  import chain — pre-existing) never got a guest screenshot
  (Docker guest unreachable at localhost:5000 within 300 s, both with
  default networking and `OSWORLD_DOCKER_NETWORK=user`).
  Fallback end-to-end run, everything downstream of capture real:
  `brain.run(video_frames=True)` + freefall's `DryRun` executor +
  synthetic 1920x1080 capture frames (scroll-shifted page) +
  `provider.chat` to Basalt :8080 with real ffmpeg encoding and a real
  `ModelLog`. Result: model scrolled, then `done` ("I scrolled down
  once and viewed the resulting screen", `done_unverified` as expected
  with no `done_check` wired). Model-io: turn-3 request contains the
  `video_path` part (asset `vid-*.mp4` saved, options kept),
  `prompt_tokens=5617` (3475 cached + ~2142 new ≈ one 1080p frame-pair
  + result text — exactly the probe-1 cost model). The desktop-capture
  legs (portal/VM guest) remain to be re-run once either capture path
  answers; they are upstream of, and unchanged by, this feature.

Assumed MDs: none. Microdecisions taken from the brief + probe:
default OFF; initial frame stays an image; 2 fps; no frame-padding
repeats; last-frame-is-current-screen prompt rule. No interaction with
crop/resize ablations beyond reusing their per-frame preprocessing.
