# VIDEO-IMPL — FlashCUA speed tricks from the Short (2026-12-28)

Branch `video-impl` (worktree `~/projects/ai-stack/apps/freefall-video`), commit on top of `c73572f`.

## What the video shows (evidence)

Source: https://youtube.com/shorts/YDp0FwuJUd8 — "Qwen 4 Agent Beats ChatGPT
Skydive on Speed, and the Trick Is Free (FlashCUA)", AI Signal Lab, 51 s.
Extracted with yt-dlp (`--dump-json`, auto-subs `en`, thumbnail, ≤720p file);
transcript + frames saved in `video-frames/` (transcript.txt, f05/f20/f40).
Description + narration agree on two transferable tricks from FlashCUA
(open-source, CMU, https://github.com/Pranjal2041/flashcua):

1. **Short command instead of a JSON tool call.** A normal `computer_use`
   tool call for one click is ~43 tokens; FlashCUA writes `click!X,Y` (~10
   tokens). On the author's RTX 4070 Super 12 GB (llama.cpp b13548,
   UD-IQ2_XXS, 16K ctx, thinking off), 30 targets: 1.02 s/click (tool call)
   → 0.67 s/click (short). FlashCUA's own README corroborates the grammar:
   «A click is just `click!511,413`» in its RIL language.
2. **Smaller screenshot.** At half width+height (frame shows 640×384), big
   targets went 1.79 s → 0.96 s/click in the full tool. Caveat stated in the
   video: keep full size for pages with small buttons. End-to-end sanity in
   the video: a flight form filled in 36.8 s, 11/11 fields correct, at full
   screenshot size.

Headline numbers (219 ms FlashCUA+Qwen4 vs 504 ms ChatGPT Skydive on an
Nvidia B300, per the FlashCUA authors) are *not* claimed for Freefall.

## What Freefall already had (so only the delta was built)

- Text grammar by default: `click X Y` plain lines (`src/freefall/prompt.py`
  SYSTEM/SYSTEM_LIVE, parser in `src/freefall/commands.py`). JSON tool
  calling is the opt-in `--tools` mode — i.e. trick #1's "long form" is
  already *not* our default; the remaining delta is the token-tight
  `click!X,Y` spelling itself.
- No screenshot downsizing: `provider.image_part` sent the captured PNG
  bytes unchanged. (Downscaling existed only inside `framediff.py` for
  change detection, never for model input.)

## Implemented (both default-off, following the existing ablation pattern)

- `commands.py`: parser accepts `click!X,Y` (comma canonical; space and
  upper-case tolerated), canonicalizes to the plain `click X Y` Command with
  the same 0–1000 range/toolset checks and named error kinds. Executors
  unchanged.
- `prompt.py`: `SHORT_COMMAND_RULES`; `brain.run(short_commands=True)`
  appends it (like `--traversal-prompt` / `--numbers-first-prompt`).
  `short_commands` + `tools_mode` is a `ValueError` (JSON mode contradicts
  the text form).
- `provider.py`: `image_part(png, scale=…)` — `scale<1` resizes with Pillow
  LANCZOS and re-encodes in memory; `1.0` is byte-identical to before;
  undecodable test fakes fall back to original bytes.
- `brain.py`: `screenshot_scale` threaded to all 3 `image_part` sites;
  captured frames/fingerprints and the 0–1000 click grid are untouched
  (executors map via real display size — `live.py`/`computer.py`), so a
  scaled screenshot cannot shift coordinates. Both knobs recorded in the
  trace header.
- `cli.py` / `voice.py`: `--short-commands`, `--screenshot-scale` (argparse
  range-checked (0,1]) on `run` and `voice`; recorded in `session_start`.

## Assumed decisions (for morning review — §0 microdecisions not yet user-approved)

1. Both features **default off** (`--screenshot-scale 1.0`): the video itself
   warns half-size hurts small buttons, and default-flipping is another
   lane's job in the main tree. Suggested trial value from the video: `0.5`.
2. Short form scoped to **click only** — the video's two transferable tricks;
   FlashCUA's streaming `type!…>key!…` RIL is a bigger architecture change,
   deliberately not built.
3. LANCZOS resize (Pillow already a dependency; no new deps).
4. `IMAGE_TOKEN_ESTIMATE` (1200) unchanged — conservative; server-reported
   usage still drives compaction.

## How to use

```bash
freefall run --text "…" --live --short-commands --screenshot-scale 0.5
freefall voice --live --short-commands --screenshot-scale 0.5
```

## Verification

- New `tests/test_video_impl.py` (15 tests): parser alias/errors/toolset,
  prompt opt-in, image dims + byte-identity at 1.0, scaled frame reaching
  the model through `brain.run`, CLI wiring + scale validation.
- Full suite in worktree venv (evidence): **222 passed** (`umask 022`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`).
- Live probe on profile A :8080 (synthetic screenshot, recorded executor, no
  desktop action, server untouched): full+text → `click 470,447` in 1.31 s;
  half+short → `click 468,440` in 1.14 s (true centre 469,444). n=1 each —
  direction only, **not** a claimed speedup; the author's 4070S numbers stay
  his.

## Follow-ups (not built)

- evalharness ablations for both knobs (`Ablation` has no brain-kwargs
  passthrough today) and a proper 30-target A/B before any default flip.
