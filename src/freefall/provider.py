"""OpenAI-compatible chat completions: one non-streaming POST per turn.

Messages are sent as given. Text-only messages keep ``content`` as a string;
a message can also carry content parts, including images, in the OpenAI
format::

    {"role": "user", "content": [
        {"type": "text", "text": "This is the screen."},
        image_part(Path("frame.png")),
    ]}

Pass a ``model_log`` (see :mod:`freefall.model_log`) to record every call.
"""

from __future__ import annotations

import base64
import http.client
import inspect
import json
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


class ProviderError(RuntimeError):
    """The endpoint failed; the message says what, never the key.

    ``retryable`` is set only for timeout / connection failures: re-sending
    the same chat turn is safe because no command executes before a reply
    parses, so one retry costs seconds and loses no progress.
    """

    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


_GRID_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def draw_grid_overlay(raw: bytes, step: int = 100) -> bytes:
    """PNG bytes with a 0-1000 coordinate grid drawn on top (IMPROVE-F).

    Lines every ``step`` grid units on both axes, numeric labels along the
    top (x) and left (y) edges. Lines are semi-transparent so UI underneath
    stays visible; labels sit on opaque backing. Raises on undecodable
    input - callers decide the fallback (``image_part`` sends originals).
    """
    if not step or step <= 0 or 1000 % step:
        raise ValueError(f"grid step must divide 1000 and be > 0, got {step}")
    import io

    from PIL import Image, ImageDraw, ImageFont

    with Image.open(io.BytesIO(raw)) as im:
        base = im.convert("RGB")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    lw = max(2, w // 1000)
    font_size = max(12, min(48, w // 72))
    font = None
    for candidate in _GRID_FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(candidate, font_size)
            break
        except Exception:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=font_size)
        except TypeError:  # older Pillow: bitmap default font
            font = ImageFont.load_default()
    line_rgba = (255, 48, 64, 170)
    for v in range(0, 1001, step):
        x = round(v / 1000.0 * (w - 1))
        y = round(v / 1000.0 * (h - 1))
        draw.line([(x, 0), (x, h - 1)], fill=line_rgba, width=lw)
        draw.line([(0, y), (w - 1, y)], fill=line_rgba, width=lw)
    pad = max(2, font_size // 6)
    for v in range(0, 1001, step):
        label = str(v)
        x = round(v / 1000.0 * (w - 1))
        y = round(v / 1000.0 * (h - 1))
        # x label along the top edge (clamped inside), y label along the left.
        lx = min(max(x + pad, 0), max(0, w - 4 * font_size))
        draw.rectangle([lx, 0, lx + 4 * font_size, font_size + 2 * pad], fill=(0, 0, 0, 210))
        draw.text((lx + pad, pad), label, fill=(255, 255, 0, 255), font=font)
        ly = min(max(y + pad, 0), max(0, h - font_size - 2 * pad))
        draw.rectangle([0, ly, 4 * font_size, ly + font_size + 2 * pad], fill=(0, 0, 0, 210))
        draw.text((pad, ly + pad), label, fill=(255, 255, 0, 255), font=font)
    out = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


class VideoEncodeError(RuntimeError):
    """ffmpeg could not compose the frame sequence into an mp4.

    Callers (brain ``--video-frames``) fall back to per-frame image parts
    and trace the fallback; a video-mode failure must never lose the
    post-action frame(s)."""


# Basalt/Qwen4-VL native sampling (engines/src/basalt-fork docs/running.md
# §Video): 2 fps default, max_frames 4-768, each PAIR of sampled frames is
# read as one picture - so a video costs ~one image per frame pair
# (measured 2026-12-31, docs/report-inputs/video-frames.md).
VIDEO_FPS = 2.0
VIDEO_MIN_MAX_FRAMES = 4


def _model_frame_bytes(raw: bytes, *, scale: float, grid_step: int | None) -> bytes:
    """Model-bound preprocessing shared by image and video parts: optional
    downsize, then optional grid overlay. Undecodable input (test fakes)
    falls back to the original bytes, as ``image_part`` always has."""
    if scale < 1.0 or grid_step is not None:
        try:
            import io

            from PIL import Image

            if scale < 1.0:
                with Image.open(io.BytesIO(raw)) as im:
                    w, h = im.size
                    small = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
                    buf = io.BytesIO()
                    small.save(buf, format="PNG")
                raw = buf.getvalue()
            if grid_step is not None:
                raw = draw_grid_overlay(raw, grid_step)
        except Exception:
            pass  # fake/undecodable frame in tests: send original bytes
    return raw


def _default_ffmpeg_runner(argv: list[str]) -> int:
    return subprocess.run(argv, capture_output=True, timeout=60).returncode


def video_part(
    pngs: list[Path],
    *,
    scale: float = 1.0,
    grid_step: int | None = None,
    fps: float = VIDEO_FPS,
    runner=None,
) -> dict:
    """One OpenAI ``video_url`` content part composing the turn's frames.

    Frames (already captured, in action order) are model-preprocessed the
    same way as ``image_part`` (scale/grid), written to a temp dir and
    encoded with ffmpeg (libx264/yuv420p, ``pad`` to even dimensions) at
    ``fps``. The part carries ``fps`` and ``max_frames`` (Basalt's minimum
    is 4; a 1-2 frame clip still costs one frame-pair, measured). Raises
    :class:`VideoEncodeError` on any ffmpeg failure - the caller falls
    back to image parts. ``runner(argv) -> returncode`` is injectable for
    tests (a fake writes the output file instead of encoding)."""
    if not pngs:
        raise VideoEncodeError("video_part needs at least one frame")
    if not 0 < scale <= 1:
        raise ValueError(f"screenshot scale must be in (0, 1], got {scale}")
    if grid_step is not None and (grid_step <= 0 or 1000 % grid_step):
        raise ValueError(f"grid step must divide 1000 and be > 0, got {grid_step}")
    if fps <= 0:
        raise ValueError(f"video fps must be > 0, got {fps}")
    run = runner or _default_ffmpeg_runner
    with tempfile.TemporaryDirectory(prefix="freefall-video-") as td:
        tmp = Path(td)
        for i, png in enumerate(pngs):
            raw = _model_frame_bytes(Path(png).read_bytes(), scale=scale, grid_step=grid_step)
            (tmp / f"f{i:03d}.png").write_bytes(raw)
        out = tmp / "clip.mp4"
        argv = [
            "ffmpeg", "-y",
            "-framerate", str(fps),
            "-i", str(tmp / "f%03d.png"),
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(out),
        ]
        try:
            rc = run(argv)
        except Exception as exc:
            raise VideoEncodeError(f"ffmpeg runner failed: {type(exc).__name__}: {exc}") from exc
        if rc != 0:
            raise VideoEncodeError(f"ffmpeg exited {rc} composing {len(pngs)} frame(s)")
        if not out.exists() or out.stat().st_size == 0:
            raise VideoEncodeError("ffmpeg produced no output")
        data = base64.b64encode(out.read_bytes()).decode("ascii")
    return {
        "type": "video_url",
        "video_url": {
            "url": f"data:video/mp4;base64,{data}",
            "fps": fps,
            "max_frames": max(VIDEO_MIN_MAX_FRAMES, len(pngs)),
        },
    }


def image_part(png: Path, *, scale: float = 1.0, grid_step: int | None = None) -> dict:
    """One OpenAI ``image_url`` content part for a local PNG, as a data URL.

    ``scale`` (0, 1] downsizes the image sent to the model (FlashCUA trick
    #2 from the video-impl report: half width+height roughly halved
    per-click latency on big targets). ``1.0`` sends the file bytes
    unchanged - the historical behavior. Coordinates are unaffected: the
    model reasons on the 0-1000 grid, executors map via the real display
    size. Undecodable images fall back to the original bytes.

    ``grid_step`` (IMPROVE-F, default None = off) draws a labeled 0-1000
    coordinate grid every ``grid_step`` units onto the sent image only;
    the captured frame is untouched. Falls back to the ungridded bytes on
    any draw failure, same as the scale path."""
    if not 0 < scale <= 1:
        raise ValueError(f"screenshot scale must be in (0, 1], got {scale}")
    if grid_step is not None and (grid_step <= 0 or 1000 % grid_step):
        raise ValueError(f"grid step must divide 1000 and be > 0, got {grid_step}")
    raw = _model_frame_bytes(Path(png).read_bytes(), scale=scale, grid_step=grid_step)
    data = base64.b64encode(raw).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


# --- context headroom (compaction-fix, run 20261226T161420) -----------------
# A request is rejected when prompt_tokens + max_tokens > n_ctx, so the
# brain compacts on headroom AND the provider fit-caps the sent
# max_tokens as a per-request safety net.
#
# Tokenizer-exact budgeting (runs 20261231T192952 / 20270101T113141):
# usage-based triggers read the PREVIOUS request's prompt, but the
# messages for the NEXT request have already grown (a chained multi-
# command turn appends one frame per action). The brain therefore asks
# for the exact pre-send count: ``PromptTokenCounter`` tokenizes the
# concatenated text parts on the SERVER's own tokenizer (POST /tokenize,
# llama.cpp and Basalt both serve it - engines/src/basalt/serve
# handler_raw._tokenize mirrors llama.cpp's post_tokenize) and charges
# images from the shared config below. The config-charged estimate is
# only the fallback when /tokenize is unavailable, traced as
# "estimate_fallback".
FIT_MIN_MAX_TOKENS = 256
FIT_MARGIN_TOKENS = 1024
PROMPT_IMAGE_TOKEN_ESTIMATE = 2400
_IMAGE_PART_TYPES = ("image_url", "image_path", "image")
# Chat-template overhead per message (role tags, separators) that raw
# /tokenize(text) cannot see. Corpus regression over model-io usage puts
# the per-message term at ~4-21 tokens depending on engine/template;
# 16 is the budgeting allowance until a live calibration replaces it.
TEMPLATE_OVERHEAD_TOKENS_PER_MESSAGE = 16

# --- shared image-token config (~/projects/ai-stack/config/inference-tokens.yaml)
# THE documented source both sides cite: serve scripts carry the same values
# (no engine accepts an image-tokens knob - Basalt/llama.cpp tokenize images
# at native resolution, so the launch side's job is keeping these measured
# values current). Hand-parsed (no YAML dependency): the file uses a fixed
# tiny subset - `default: <int>`, then `profiles:` with per-profile
# `image_tokens_per_frame: <int>` and an optional indented `sizes:` map of
# `WxH: <int>`. Builtin defaults below mirror the shared file so a missing
# file still budgets sanely (traced via the estimate path, never silently:
# the loader's `source` field says where the values came from).
import os as _os

INFERENCE_TOKENS_CONFIG_ENV = "FREEFALL_INFERENCE_TOKENS_CONFIG"
IMAGE_TOKENS_ENV = "FREEFALL_IMAGE_TOKENS"
_DEFAULT_CONFIG_PATH = Path.home() / "projects" / "ai-stack" / "config" / "inference-tokens.yaml"
_BUILTIN_IMAGE_TOKENS: dict = {
    "default": PROMPT_IMAGE_TOKEN_ESTIMATE,
    "profiles": {
        "A": {"image_tokens_per_frame": 2105},
        "B": {"image_tokens_per_frame": 2105},
        "D": {"image_tokens_per_frame": 2105},
        "F": {"image_tokens_per_frame": 2096, "sizes": {"1920x1080": 2042}},
        "G": {"image_tokens_per_frame": 4032, "sizes": {"1920x1080": 2088, "2560x1600": 4032}},
    },
}
# model-id substrings -> profile letter (the cli knows model ids, not
# profile letters; profiles.yaml maps A=holo4-27b llama.cpp, F=Qwen4 Basalt,
# G=Agent-Venus Basalt).
_MODEL_PROFILE_HINTS = (
    ("agent-venus", "G"),
    ("agentvenus", "G"),
    ("qwen4-35b", "F"),
    ("holo4-27b", "A"),
)
_config_cache: dict = {}


def _parse_image_tokens_yaml(text: str) -> dict:
    """Parse the fixed tiny YAML subset of inference-tokens.yaml.

    Indentation levels: 0 = top keys, 2 = profile names / profile keys,
    6 = size entries. Anything unrecognized is skipped, never fatal:
    a broken config must degrade to the builtin defaults, not break a
    session (the prompt budget then still uses traced estimates)."""
    out: dict = {"default": PROMPT_IMAGE_TOKEN_ESTIMATE, "profiles": {}}
    section = None
    profile = None
    in_sizes = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        key, _, val = stripped.partition(":")
        key, val = key.strip(), val.strip()
        try:
            num = int(val)
        except ValueError:
            num = None
        if indent == 0:
            section, profile, in_sizes = key, None, False
            if key == "default" and num is not None:
                out["default"] = num
            continue
        if section != "profiles":
            continue
        if indent == 2 and not in_sizes or (indent == 2 and val == ""):
            if val == "" and num is None:
                profile = key
                out["profiles"].setdefault(profile, {})
                in_sizes = False
                continue
        if profile is None:
            continue
        if indent <= 2:
            in_sizes = False
        if indent == 4 and key == "sizes":
            in_sizes = True
            out["profiles"][profile].setdefault("sizes", {})
            continue
        if in_sizes and indent >= 6 and num is not None:
            out["profiles"][profile]["sizes"][key] = num
        elif indent == 4 and key == "image_tokens_per_frame" and num is not None:
            out["profiles"][profile]["image_tokens_per_frame"] = num
    return out


def load_image_tokens_config(path: str | Path | None = None) -> dict:
    """The shared image-token config: ``{"default": int, "profiles": {...},
    "source": str}``. Resolution: explicit ``path`` > env
    FREEFALL_INFERENCE_TOKENS_CONFIG > ~/projects/ai-stack/config/
    inference-tokens.yaml > builtin mirror of that file. Cached per
    (path, mtime); a parse/read failure falls back to the builtin mirror
    with source "builtin" so the degradation stays visible to callers
    that trace it."""
    resolved = (
        str(path)
        if path
        else _os.environ.get(INFERENCE_TOKENS_CONFIG_ENV) or str(_DEFAULT_CONFIG_PATH)
    )
    try:
        mtime = Path(resolved).stat().st_mtime
    except OSError:
        mtime = None
    cache_key = (resolved, mtime)
    if cache_key in _config_cache:
        return _config_cache[cache_key]
    cfg: dict | None = None
    source = "builtin"
    if mtime is not None:
        try:
            cfg = _parse_image_tokens_yaml(Path(resolved).read_text())
            source = resolved
        except Exception:
            cfg = None
    if cfg is None:
        import copy as _copy

        cfg = _copy.deepcopy(_BUILTIN_IMAGE_TOKENS)
    cfg = {"default": cfg.get("default", PROMPT_IMAGE_TOKEN_ESTIMATE),
           "profiles": cfg.get("profiles", {}), "source": source}
    _config_cache[cache_key] = cfg
    return cfg


def image_tokens_env_override() -> int | None:
    val = _os.environ.get(IMAGE_TOKENS_ENV, "").strip()
    try:
        n = int(val)
    except ValueError:
        return None
    return n if n > 0 else None


def _profile_for_model(model: str, cfg: dict) -> str | None:
    m = (model or "").lower()
    if m in cfg.get("profiles", {}):
        return m.upper()
    for needle, profile in _MODEL_PROFILE_HINTS:
        if needle in m and profile in cfg.get("profiles", {}):
            return profile
    return None


def image_part_size(part: dict) -> str | None:
    """``"WxH"`` of an image part's PNG, sniffed from the data URL header
    (base64-decodes only the first bytes: PNG IHDR width/height are big-
    endian uint32 at offset 16/20). None for non-PNG/unknown shapes -
    callers then use the profile default charge."""
    url = ""
    if isinstance(part, dict):
        holder = part.get("image_url")
        if isinstance(holder, dict):
            url = holder.get("url", "") or ""
        if not url:
            url = part.get("url", "") or part.get("image_url", "") or ""
    if not isinstance(url, str) or "," not in url:
        return None
    head = url.split(",", 1)[1][:96]
    try:
        raw = base64.b64decode(head + "=" * (-len(head) % 4))
    except Exception:
        return None
    if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        w = int.from_bytes(raw[16:20], "big")
        h = int.from_bytes(raw[20:24], "big")
        if w > 0 and h > 0:
            return f"{w}x{h}"
    return None


def image_token_charge(
    part: dict,
    *,
    model: str = "",
    config: dict | None = None,
    override: int | None = None,
) -> int:
    """Tokens charged for ONE image part: explicit override > env
    FREEFALL_IMAGE_TOKENS > shared config (profile+size, else profile
    default) > config ``default`` (2400 legacy conservative)."""
    if override is not None:
        return int(override)
    env = image_tokens_env_override()
    if env is not None:
        return env
    cfg = config if config is not None else load_image_tokens_config()
    profile = _profile_for_model(model, cfg)
    if profile is not None:
        entry = cfg["profiles"][profile]
        size = image_part_size(part)
        if size is not None:
            sized = (entry.get("sizes") or {}).get(size)
            if sized is not None:
                return int(sized)
        default = entry.get("image_tokens_per_frame")
        if default is not None:
            return int(default)
    return int(cfg.get("default", PROMPT_IMAGE_TOKEN_ESTIMATE))


def estimate_prompt_tokens(
    messages: list[dict],
    *,
    model: str = "",
    config: dict | None = None,
    image_tokens_per_frame: int | None = None,
) -> int:
    """Config-charged prompt estimate (the estimate_fallback path): text
    chars/4 plus the shared-config charge per image part (profile+size
    aware via :func:`image_token_charge`)."""
    total = 0
    for m in messages or []:
        content = m.get("content", "")
        if isinstance(content, str):
            total += len(content) // 4
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") in _IMAGE_PART_TYPES:
                    total += image_token_charge(
                        part, model=model, config=config, override=image_tokens_per_frame
                    )
                elif part.get("type") == "text":
                    total += len(part.get("text", "")) // 4
    return total


def cap_max_tokens_to_fit(
    max_tokens: int,
    messages: list[dict],
    context_tokens: int | None,
    *,
    margin_tokens: int = FIT_MARGIN_TOKENS,
    exact_prompt_tokens: int | None = None,
    model: str = "",
    config: dict | None = None,
    image_tokens_per_frame: int | None = None,
) -> tuple[int, dict]:
    """Cap ``max_tokens`` so prompt + sent + margin <= context.

    The prompt size is the EXACT pre-send count when tokenized
    (``exact_prompt_tokens`` from :class:`PromptTokenCounter`: server
    /tokenize over text + shared-config image charges), else the
    config-charged estimate. Returns ``(sent_max_tokens, info)`` where
    info records the request, both sizes, which one bound the cap
    (``prompt_token_source``: "tokenize" | "estimate_fallback") and
    whether it bound. Unknown context (``None``/``0``) disables
    capping: ``sent == requested``.
    """
    est = estimate_prompt_tokens(
        messages, model=model, config=config, image_tokens_per_frame=image_tokens_per_frame
    )
    prompt = exact_prompt_tokens if exact_prompt_tokens is not None else est
    info = {
        "requested_max_tokens": max_tokens,
        "sent_max_tokens": max_tokens,
        "est_prompt_tokens": est,
        "exact_prompt_tokens": exact_prompt_tokens,
        "prompt_token_source": "tokenize" if exact_prompt_tokens is not None else "estimate_fallback",
        "context_tokens": context_tokens or None,
        "fit_margin_tokens": margin_tokens,
        "fit_capped": False,
    }
    if not context_tokens:
        return max_tokens, info
    allowed = max(FIT_MIN_MAX_TOKENS, context_tokens - prompt - margin_tokens)
    sent = min(max_tokens, allowed)
    info["sent_max_tokens"] = sent
    info["fit_capped"] = sent < max_tokens
    return sent, info


def _tokenize_count_from(reply) -> int | None:
    """Token count out of a /tokenize-family reply, or None: llama.cpp and
    Basalt serve POST /tokenize ``{content} -> {"tokens": [ids]}``; Basalt's
    Kobold route answers ``{"results": [{"value": n}]}``; be lenient about
    count-shaped replies."""
    if not isinstance(reply, dict):
        return None
    tokens = reply.get("tokens")
    if isinstance(tokens, list):
        return len(tokens)
    results = reply.get("results")
    if isinstance(results, list) and results and isinstance(results[0], dict):
        val = results[0].get("value")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
    for key in ("count", "n_tokens", "prompt_tokens", "input_tokens"):
        val = reply.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
            return int(val)
    return None


def messages_text(messages: list[dict]) -> str:
    """All text parts concatenated (the exact-count text input)."""
    chunks: list[str] = []
    for m in messages or []:
        content = m.get("content", "")
        if isinstance(content, str):
            chunks.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    chunks.append(part.get("text", "") or "")
    return "\n".join(chunks)


def media_counts(messages: list[dict]) -> tuple[int, int]:
    """(image parts, video parts) in a message list."""
    images = videos = 0
    for m in messages or []:
        content = m.get("content", "")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") in _IMAGE_PART_TYPES:
                images += 1
            elif part.get("type") in ("video_url", "input_video", "video"):
                videos += 1
    return images, videos


def video_frames_of(part: dict) -> int:
    """Frames encoded in one video part (Basalt minimum clip = 4)."""
    holders = [part] + [
        part[k] for k in ("video_url", "input_video") if isinstance(part.get(k), dict)
    ]
    for holder in holders:
        val = holder.get("max_frames")
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    return 4


class PromptTokenCounter:
    """Exact pre-send prompt count via the SERVER's tokenizer.

    ``count(messages)`` = len(server_tokenize(concatenated text parts))
    + template overhead per message + shared-config image charges
    (video parts charged per frame PAIR, one image charge each - the
    measured Basalt video shape). Returns None when /tokenize is
    unavailable (callers fall back to the config-charged estimate,
    traced "estimate_fallback" - never a silent zero).

    Endpoint probing (cached per instance - one counter per session):
    ``{root}/tokenize`` first (llama.cpp + Basalt both serve it there),
    then ``{root}/v1/tokenize``. A 404/unparseable probe poisons the
    cache (endpoint unavailable this session); a connection-class
    failure does not (the server may still be loading - the next turn
    retries). All HTTP goes through module ``_post`` so tests can fake
    the endpoint.
    """

    def __init__(
        self,
        base_url: str,
        *,
        model: str = "",
        timeout_s: float = 15.0,
        config: dict | None = None,
        image_tokens_per_frame: int | None = None,
        overhead_per_message: int = TEMPLATE_OVERHEAD_TOKENS_PER_MESSAGE,
    ):
        root = (base_url or "").rstrip("/")
        if root.endswith("/v1"):
            root = root[: -len("/v1")]
        self._candidates = [f"{root}/tokenize", f"{root}/v1/tokenize"]
        self.model = model
        self.timeout_s = timeout_s
        self.config = config
        self.image_tokens_per_frame = image_tokens_per_frame
        self.overhead_per_message = overhead_per_message
        self._endpoint: str | None = None
        self._unavailable = False
        self.last_error: str | None = None

    def _tokenize_text(self, text: str) -> int | None:
        if self._unavailable:
            return None
        body = json.dumps(
            {"content": text, "add_special": False, "parse_special": True}
        ).encode()
        urls = [self._endpoint] if self._endpoint else list(self._candidates)
        for url in urls:
            try:
                reply = _post(url, body, self.timeout_s)
            except ProviderError as exc:
                self.last_error = str(exc)
                if "HTTP 404" in str(exc) or "HTTP 501" in str(exc):
                    continue  # probe the next candidate shape
                return None  # connection-class: retry next turn, don't poison
            n = _tokenize_count_from(reply)
            if n is None:
                self.last_error = f"unparseable /tokenize reply from {url}: {str(reply)[:200]}"
                continue
            self._endpoint = url
            return n
        self._unavailable = True
        return None

    def count(self, messages: list[dict]) -> int | None:
        text_n = self._tokenize_text(messages_text(messages))
        if text_n is None:
            return None
        total = text_n + self.overhead_per_message * len(messages or [])
        for m in messages or []:
            content = m.get("content", "")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") in _IMAGE_PART_TYPES:
                    total += image_token_charge(
                        part, model=self.model, config=self.config,
                        override=self.image_tokens_per_frame,
                    )
                elif part.get("type") in ("video_url", "input_video", "video"):
                    pairs = max(1, -(-video_frames_of(part) // 2))
                    total += pairs * image_token_charge(
                        {"type": "image_url"}, model=self.model, config=self.config,
                        override=self.image_tokens_per_frame,
                    )
        return total


def _ctx_from_payload(data) -> int | None:
    if not isinstance(data, dict):
        return None
    settings = data.get("default_generation_settings")
    values = [
        settings.get("n_ctx") if isinstance(settings, dict) else None,
        data.get("n_ctx"),
        data.get("max_context"),
        data.get("context_tokens"),
    ]
    for value in values:
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            return int(value)
    return None


def fetch_context_info(base_url: str, timeout_s: float = 3.0) -> tuple[int | None, str | None]:
    """``(context_tokens, source)`` from the server, or ``(None, None)``.

    Order: ``/props`` (llama.cpp ``default_generation_settings.n_ctx``),
    then ``/health`` - Basalt's running binary answers /props WITHOUT an
    n_ctx field (the silent failure behind runs 20261231T192952 /
    20270101T113141) but /health carries ``max_context``. ``base_url``
    is the OpenAI base (``.../v1``); both routes live at the server
    root, with ``<base>/...`` as fallback. Any failure returns
    ``(None, None)`` so callers fall back to their flag - context
    discovery must never break a session; the source string ("server:
    /props" | "server:/health") lets callers trace WHERE the budget
    came from instead of a silent fallback."""
    root = (base_url or "").rstrip("/")
    if root.endswith("/v1"):
        root = root[: -len("/v1")]
    probes = [
        (f"{root}/props", "server:/props"),
        (f"{root}/health", "server:/health"),
        (f"{root}/v1/props", "server:/props"),
        (f"{root}/v1/health", "server:/health"),
    ]
    seen: set[str] = set()
    for url, source in probes:
        if url in seen:
            continue
        seen.add(url)
        try:
            with urllib.request.urlopen(url, timeout=timeout_s) as resp:
                data = json.load(resp)
        except Exception:
            continue
        ctx = _ctx_from_payload(data)
        if ctx is not None:
            return ctx, source
    return None, None


def fetch_n_ctx(base_url: str, timeout_s: float = 3.0) -> int | None:
    """Server context size (see :func:`fetch_context_info`), or None."""
    return fetch_context_info(base_url, timeout_s)[0]


def _post(url: str, body: bytes, timeout_s: float) -> dict:
    """The HTTP layer: one POST, the decoded JSON reply."""
    req = urllib.request.Request(
        url,
        data=body,
        headers={"content-type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ProviderError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (http.client.HTTPException, ConnectionResetError, BrokenPipeError) as exc:
        # Connection-class failures (incl. RemoteDisconnected, raised raw
        # while reading a dead server's reply - never wrapped in URLError):
        # retryable like URLError/timeouts, so chat's one retry applies and
        # cli's ProviderError handler exits gracefully instead of traceback.
        raise ProviderError(
            f"connection to {url} dropped ({type(exc).__name__}): {exc}", retryable=True
        ) from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"cannot reach {url}: {exc.reason}", retryable=True) from exc
    except TimeoutError as exc:
        raise ProviderError(f"{url} timed out after {timeout_s:.0f}s", retryable=True) from exc


# Thinking modes (audit F2): one explicit vocabulary shared by the live CLI,
# the eval harness and the bench hallucination runner. "on" is the bench
# runner's label for enable_thinking=true + reasoning_effort=xhigh, so "on"
# and "xhigh" send the identical wire format; the mode actually sent is
# recorded per evalharness run. Default "off" is the measured live policy
# (thinking burned the whole 40-token action budget in the bench protocol).
THINKING_MODES = ("off", "on", "low", "medium", "xhigh")


# Basalt's Qwen4 dialect knows efforts [xhigh, high, low, none] and maps
# medium -> high server-side (engines/src/basalt/serve/models/qwen4.py
# effort_level). The harness must not claim "medium" on the wire for that
# server: when the model id is Basalt's F id, medium is sent as high so the
# model-io log records the effort actually served. llama.cpp servers (A/B/D)
# keep medium untouched.
_BASALT_F_MODEL_IDS = ("qwen4-35b-a3b",)


def _thinking_kwargs(mode: str, model: str = "") -> dict:
    if mode not in THINKING_MODES:
        raise ValueError(f"unknown thinking mode {mode!r} (want one of {THINKING_MODES})")
    if mode == "off":
        return {"enable_thinking": False}
    effort = "xhigh" if mode == "on" else mode
    if effort == "medium" and any(m in model.lower() for m in _BASALT_F_MODEL_IDS):
        effort = "high"
    return {"enable_thinking": True, "reasoning_effort": effort}


def _ms(ns_delta: int) -> float:
    """One monotonic_ns delta as milliseconds, rounded to 3dp (design §3)."""
    return round(ns_delta / 1e6, 3)


def _numeric(value) -> float | None:
    """``value`` as a float when it is a real number, else None (never bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _write_model_log(model_log, turn: int, payload: dict, response: dict, note: str | None = None) -> None:
    """``model_log.write`` with an optional per-call note (fit-cap).

    Logs that predate the note kwarg (test fakes) get the plain 3-arg
    call; the capped ``max_tokens`` is in the payload either way.
    """
    if model_log is None:
        return
    if note:
        try:
            params = inspect.signature(model_log.write).parameters
            accepts = "note" in params or any(
                p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
        except (TypeError, ValueError):
            accepts = False
        if accepts:
            model_log.write(turn, payload, response, note=note)
            return
    model_log.write(turn, payload, response)


def _timings_record(
    raw: dict,
    *,
    send_ns: int,
    recv_ns: int,
    client_prep_ms: float,
    harness_http_ms: float,
    retry_wait_ms: float,
    attempts: int,
    fit_cap: dict | None = None,
) -> dict:
    """The per-call latency inputs (latency-logging design §§1-5, provider segment).

    ``timings``/``usage`` are copied verbatim from the server reply;
    ``send_ns`` is the first attempt's monotonic send stamp and ``recv_ns``
    the successful attempt's receive stamp - the pair brain uses for
    ``idle_gap_ms(n) = (send_ns_n - recv_ns_{n-1}) / 1e6``. Server durations
    are subtracted only from the harness *duration* ``harness_http_ms``
    (residual), never from harness timestamps. Absent server fields stay
    ``None`` (never 0), per the design's null-means-did-not-happen rule.
    """
    timings = raw.get("timings") if isinstance(raw.get("timings"), dict) else None
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else None
    prompt_ms = _numeric(timings.get("prompt_ms")) if timings else None
    predicted_ms = _numeric(timings.get("predicted_ms")) if timings else None
    residual = (
        round(harness_http_ms - prompt_ms - predicted_ms, 3)
        if prompt_ms is not None and predicted_ms is not None
        else None
    )
    return {
        "timings": timings,
        "usage": usage,
        "send_ns": send_ns,
        "recv_ns": recv_ns,
        "client_prep_ms": client_prep_ms,
        "harness_http_ms": harness_http_ms,
        "retry_wait_ms": retry_wait_ms,
        "attempts": attempts,
        "server_prompt_ms": prompt_ms,
        "server_predicted_ms": predicted_ms,
        "server_residual_ms": residual,
        "prompt_n": timings.get("prompt_n") if timings else None,
        "cache_n": timings.get("cache_n") if timings else None,
        "predicted_n": timings.get("predicted_n") if timings else None,
        "draft_n": timings.get("draft_n") if timings else None,
        "draft_n_accepted": timings.get("draft_n_accepted") if timings else None,
        "prompt_tokens": usage.get("prompt_tokens") if usage else None,
        "completion_tokens": usage.get("completion_tokens") if usage else None,
        # Fit-cap accounting (compaction-fix): requested vs sent max_tokens.
        "requested_max_tokens": (fit_cap or {}).get("requested_max_tokens"),
        "sent_max_tokens": (fit_cap or {}).get("sent_max_tokens"),
        "est_prompt_tokens": (fit_cap or {}).get("est_prompt_tokens"),
        "exact_prompt_tokens": (fit_cap or {}).get("exact_prompt_tokens"),
        "prompt_token_source": (fit_cap or {}).get("prompt_token_source"),
        "context_tokens": (fit_cap or {}).get("context_tokens"),
        "fit_margin_tokens": (fit_cap or {}).get("fit_margin_tokens"),
        "fit_capped": bool((fit_cap or {}).get("fit_capped")),
    }


def _response(raw: dict) -> dict:
    """The raw reply, field for field: content, reasoning, tool calls, finish, usage."""
    choice = (raw.get("choices") or [{}])[0] or {}
    message = choice.get("message") or {}
    return {
        "content": message.get("content"),
        "reasoning": message.get("reasoning_content", message.get("reasoning")),
        "tool_calls": message.get("tool_calls"),
        "finish_reason": choice.get("finish_reason"),
        "usage": raw.get("usage"),
    }


def chat(
    base_url: str,
    model: str,
    messages: list[dict],
    *,
    max_tokens: int,
    timeout_s: float,
    temperature: float = 0.2,
    model_log=None,
    turn: int = 0,
    retries: int = 1,
    retry_delay_s: float = 2.0,
    thinking: str = "off",
    tools: list[dict] | None = None,
    on_usage=None,
    on_timings=None,
    top_p: float | None = None,
    top_k: int | None = None,
    context_tokens: int | None = None,
    fit_margin_tokens: int = FIT_MARGIN_TOKENS,
    prompt_token_counter=None,
    image_tokens_per_frame: int | None = None,
) -> str | dict:
    """Send the conversation and return the assistant text.

    With ``tools`` (OpenAI function schemas), returns
    ``{"content": str, "tool_calls": [...]}`` instead of plain text;
    the model-io log records the full payload and response either way.

    Timeout/connection failures are retried ``retries`` times (default 1)
    after ``retry_delay_s``; every attempt is logged. Other failures (HTTP
    errors, unexpected shapes) raise immediately. ``thinking`` (default
    "off", see THINKING_MODES) is sent explicitly on every call and appears
    verbatim in the model-io log.

    ``on_usage``, when given, is called once per successful call with the
    server-reported ``usage`` dict (``prompt_tokens`` etc.) - the caller's
    channel to actual context consumption, without changing the str/dict
    return shapes existing callers rely on. In tools mode the returned
    dict also carries ``usage``.

    ``on_timings``, when given, is called once per successful call with one
    latency record (see ``_timings_record``): the server's ``timings``
    object verbatim (``prompt_ms``/``predicted_ms``/``prompt_n``/``cache_n``
    /draft counts), ``usage``, harness-side monotonic stamps for this call
    (``send_ns`` first attempt, ``recv_ns`` successful attempt), plus
    ``client_prep_ms``, ``harness_http_ms`` (summed over attempts),
    ``retry_wait_ms``, ``attempts`` and the derived
    ``server_residual_ms``. The model-io log payload is unchanged (the
    sidecar, not ``requests.jsonl``, carries timings in v1). In tools mode
    the returned dict also carries ``timings``.

    ``context_tokens`` (the server n_ctx, when known) fit-caps the sent
    ``max_tokens`` to ``max(256, ctx - prompt - fit_margin)`` so one
    request can never 400 on headroom alone; when the cap binds it is
    recorded in the model-io note, this call's timings record and (via
    ``on_timings``) the brain trace - never silently. ``None``/``0``
    disables capping (unknown context).

    ``prompt_token_counter`` (a ``PromptTokenCounter`` or any callable
    ``messages -> int | None``) supplies the EXACT pre-send prompt count
    (server /tokenize over text + shared-config image charges); without
    it - or when it returns None - the cap binds on the config-charged
    estimate, traced as ``prompt_token_source="estimate_fallback"``.
    ``image_tokens_per_frame`` overrides the shared-config image charge
    in that estimate. Counter exceptions degrade to the estimate,
    never break the call.
    """
    if retries < 0:
        raise ValueError(f"retries must be >= 0, got {retries}")
    entry_ns = time.monotonic_ns()
    exact_prompt_tokens = None
    if prompt_token_counter is not None:
        try:
            _count = getattr(prompt_token_counter, "count", prompt_token_counter)
            exact_prompt_tokens = _count(messages)
        except Exception:
            exact_prompt_tokens = None
        if not isinstance(exact_prompt_tokens, (int, float)) or isinstance(
            exact_prompt_tokens, bool
        ):
            exact_prompt_tokens = None
        elif exact_prompt_tokens is not None:
            exact_prompt_tokens = int(exact_prompt_tokens)
    sent_max_tokens, fit_info = cap_max_tokens_to_fit(
        max_tokens, messages, context_tokens, margin_tokens=fit_margin_tokens,
        exact_prompt_tokens=exact_prompt_tokens, model=model,
        image_tokens_per_frame=image_tokens_per_frame,
    )
    fit_note = None
    if fit_info["fit_capped"]:
        fit_note = (
            f"fit_cap: max_tokens {fit_info['requested_max_tokens']}->{sent_max_tokens} "
            f"(prompt_tokens {fit_info['exact_prompt_tokens'] if fit_info['prompt_token_source'] == 'tokenize' else fit_info['est_prompt_tokens']} "
            f"[{fit_info['prompt_token_source']}], "
            f"context_tokens {fit_info['context_tokens']}, "
            f"margin {fit_info['fit_margin_tokens']})"
        )
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": sent_max_tokens,
        "temperature": temperature,
        "stream": False,
        # request-level only: the served template reads enable_thinking
        "chat_template_kwargs": _thinking_kwargs(thinking, model),
    }
    # Sampling ablation (REPEAT-EXP-2): sent only when set, so the default
    # wire format is unchanged; the model-io log records them verbatim.
    if top_p is not None:
        payload["top_p"] = top_p
    if top_k is not None:
        payload["top_k"] = top_k
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    body = json.dumps(payload).encode()
    raw = None
    first_send_ns: int | None = None
    last_recv_ns: int | None = None
    http_ns = 0
    retry_wait_ns = 0
    attempts = 0
    for attempt in range(retries + 1):
        attempts = attempt + 1
        send_ns = time.monotonic_ns()
        if first_send_ns is None:
            first_send_ns = send_ns
        try:
            raw = _post(f"{base_url.rstrip('/')}/chat/completions", body, timeout_s)
            last_recv_ns = time.monotonic_ns()
            http_ns += last_recv_ns - send_ns
            break
        except ProviderError as exc:
            http_ns += time.monotonic_ns() - send_ns
            _write_model_log(model_log, turn, payload, {"error": str(exc)}, note=fit_note)
            if exc.retryable and attempt < retries:
                wait_start_ns = time.monotonic_ns()
                time.sleep(retry_delay_s)
                retry_wait_ns += time.monotonic_ns() - wait_start_ns
                continue
            raise
    _write_model_log(model_log, turn, payload, _response(raw), note=fit_note)
    timings = raw.get("timings") if isinstance(raw.get("timings"), dict) else None
    if on_timings is not None:
        on_timings(
            _timings_record(
                raw,
                send_ns=first_send_ns,
                recv_ns=last_recv_ns,
                client_prep_ms=_ms(first_send_ns - entry_ns),
                harness_http_ms=_ms(http_ns),
                retry_wait_ms=_ms(retry_wait_ns),
                attempts=attempts,
                fit_cap=fit_info,
            )
        )
    if on_usage is not None:
        on_usage(raw.get("usage"))
    try:
        message = raw["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"unexpected response shape: {str(raw)[:300]}") from exc
    if tools:
        return {
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls") or [],
            "usage": raw.get("usage"),
            "timings": timings,
            "fit_cap": fit_info,
        }
    return message.get("content") or ""
