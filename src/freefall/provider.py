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
# brain compacts on headroom (last_prompt + planned_max_tokens + margin)
# AND the provider fit-caps the sent max_tokens as a per-request safety
# net: a single call can never 400 on headroom alone. The prompt estimate
# here is deliberately rough (chars/4 + 2400/image - measured ~2150/image
# on Basalt Agent-Venus frames, so slightly conservative): good enough
# for capping, never for the compaction trigger (that uses actual usage).
FIT_MIN_MAX_TOKENS = 256
FIT_MARGIN_TOKENS = 1024
PROMPT_IMAGE_TOKEN_ESTIMATE = 2400
_IMAGE_PART_TYPES = ("image_url", "image_path", "image")


def estimate_prompt_tokens(messages: list[dict]) -> int:
    """Rough prompt-size estimate for fit-capping only: text chars/4 plus
    ``PROMPT_IMAGE_TOKEN_ESTIMATE`` per image part."""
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
                    total += PROMPT_IMAGE_TOKEN_ESTIMATE
                elif part.get("type") == "text":
                    total += len(part.get("text", "")) // 4
    return total


def cap_max_tokens_to_fit(
    max_tokens: int,
    messages: list[dict],
    context_tokens: int | None,
    *,
    margin_tokens: int = FIT_MARGIN_TOKENS,
) -> tuple[int, dict]:
    """Cap ``max_tokens`` so est_prompt + sent + margin <= context.

    Returns ``(sent_max_tokens, info)`` where info records the request,
    the estimate, the cap and whether it bound. Unknown context
    (``None``/``0``) disables capping: ``sent == requested``.
    """
    est = estimate_prompt_tokens(messages)
    info = {
        "requested_max_tokens": max_tokens,
        "sent_max_tokens": max_tokens,
        "est_prompt_tokens": est,
        "context_tokens": context_tokens or None,
        "fit_margin_tokens": margin_tokens,
        "fit_capped": False,
    }
    if not context_tokens:
        return max_tokens, info
    allowed = max(FIT_MIN_MAX_TOKENS, context_tokens - est - margin_tokens)
    sent = min(max_tokens, allowed)
    info["sent_max_tokens"] = sent
    info["fit_capped"] = sent < max_tokens
    return sent, info


def fetch_n_ctx(base_url: str, timeout_s: float = 3.0) -> int | None:
    """Server context size from ``/props`` (llama.cpp/Basalt), or None.

    ``base_url`` is the OpenAI base (``.../v1``); ``/props`` lives at the
    server root, with ``<base>/props`` as fallback. Any failure (server
    down, odd shape) returns None so callers fall back to their flag -
    context discovery must never break a session.
    """
    root = (base_url or "").rstrip("/")
    if root.endswith("/v1"):
        root = root[: -len("/v1")]
    candidates = []
    for url in (f"{root}/props", f"{root}/v1/props"):
        if url not in candidates:
            candidates.append(url)
    for url in candidates:
        try:
            with urllib.request.urlopen(url, timeout=timeout_s) as resp:
                data = json.load(resp)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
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
    ``max_tokens`` to ``max(256, ctx - est_prompt - fit_margin)`` so one
    request can never 400 on headroom alone; when the cap binds it is
    recorded in the model-io note, this call's timings record and (via
    ``on_timings``) the brain trace - never silently. ``None``/``0``
    disables capping (unknown context).
    """
    if retries < 0:
        raise ValueError(f"retries must be >= 0, got {retries}")
    entry_ns = time.monotonic_ns()
    sent_max_tokens, fit_info = cap_max_tokens_to_fit(
        max_tokens, messages, context_tokens, margin_tokens=fit_margin_tokens
    )
    fit_note = None
    if fit_info["fit_capped"]:
        fit_note = (
            f"fit_cap: max_tokens {fit_info['requested_max_tokens']}->{sent_max_tokens} "
            f"(est_prompt_tokens {fit_info['est_prompt_tokens']}, "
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
