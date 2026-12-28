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
import json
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


def image_part(png: Path, *, scale: float = 1.0) -> dict:
    """One OpenAI ``image_url`` content part for a local PNG, as a data URL.

    ``scale`` (0, 1] downsizes the image sent to the model (FlashCUA trick
    #2 from the video-impl report: half width+height roughly halved
    per-click latency on big targets). ``1.0`` sends the file bytes
    unchanged - the historical behavior. Coordinates are unaffected: the
    model reasons on the 0-1000 grid, executors map via the real display
    size. Undecodable images fall back to the original bytes."""
    if not 0 < scale <= 1:
        raise ValueError(f"screenshot scale must be in (0, 1], got {scale}")
    raw = Path(png).read_bytes()
    if scale < 1.0:
        try:
            import io

            from PIL import Image

            with Image.open(io.BytesIO(raw)) as im:
                w, h = im.size
                small = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
                buf = io.BytesIO()
                small.save(buf, format="PNG")
            raw = buf.getvalue()
        except Exception:
            pass  # fake/undecodable frame in tests: send original bytes
    data = base64.b64encode(raw).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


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


def _thinking_kwargs(mode: str) -> dict:
    if mode not in THINKING_MODES:
        raise ValueError(f"unknown thinking mode {mode!r} (want one of {THINKING_MODES})")
    if mode == "off":
        return {"enable_thinking": False}
    return {"enable_thinking": True, "reasoning_effort": "xhigh" if mode == "on" else mode}


def _ms(ns_delta: int) -> float:
    """One monotonic_ns delta as milliseconds, rounded to 3dp (design §3)."""
    return round(ns_delta / 1e6, 3)


def _numeric(value) -> float | None:
    """``value`` as a float when it is a real number, else None (never bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _timings_record(
    raw: dict,
    *,
    send_ns: int,
    recv_ns: int,
    client_prep_ms: float,
    harness_http_ms: float,
    retry_wait_ms: float,
    attempts: int,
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
    """
    if retries < 0:
        raise ValueError(f"retries must be >= 0, got {retries}")
    entry_ns = time.monotonic_ns()
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
        # request-level only: the served template reads enable_thinking
        "chat_template_kwargs": _thinking_kwargs(thinking),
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
            if model_log is not None:
                model_log.write(turn, payload, {"error": str(exc)})
            if exc.retryable and attempt < retries:
                wait_start_ns = time.monotonic_ns()
                time.sleep(retry_delay_s)
                retry_wait_ns += time.monotonic_ns() - wait_start_ns
                continue
            raise
    if model_log is not None:
        model_log.write(turn, payload, _response(raw))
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
        }
    return message.get("content") or ""
