import base64
import http.client
import io
import json
import urllib.error
from pathlib import Path

import pytest

from freefall import cli, provider
from freefall.provider import ProviderError, image_part


def test_image_part_is_an_openai_image_data_url(tmp_path: Path):
    png = tmp_path / "f.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    part = image_part(png)
    assert part["type"] == "image_url"
    url = part["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    assert base64.b64decode(url.split(",", 1)[1]) == png.read_bytes()


def _raw(text: str) -> dict:
    return {"choices": [{"message": {"content": text}}]}


def test_retryable_timeout_is_retried_once_then_succeeds(monkeypatch):
    calls = []

    def fake_post(url, body, timeout_s):
        calls.append(url)
        if len(calls) == 1:
            raise ProviderError("timed out", retryable=True)
        return _raw("ok")

    sleeps = []
    monkeypatch.setattr(provider, "_post", fake_post)
    monkeypatch.setattr(provider.time, "sleep", lambda s: sleeps.append(s))
    logged = []

    class FakeLog:
        def write(self, turn, payload, response):
            logged.append(response)

    text = provider.chat(
        "http://x/v1", "m", [{"role": "user", "content": "hi"}],
        max_tokens=10, timeout_s=5, model_log=FakeLog(),
    )
    assert text == "ok"
    assert len(calls) == 2
    assert sleeps == [2.0]
    assert logged[0] == {"error": "timed out"}  # failed attempt is logged too


def test_on_usage_receives_server_usage_without_changing_return(monkeypatch):
    usage = {"prompt_tokens": 58003, "completion_tokens": 3}
    monkeypatch.setattr(
        provider, "_post",
        lambda url, body, timeout_s: {"choices": [{"message": {"content": "ok"}}], "usage": usage},
    )
    seen = []
    text = provider.chat(
        "http://x/v1", "m", [{"role": "user", "content": "hi"}],
        max_tokens=10, timeout_s=5, on_usage=seen.append,
    )
    assert text == "ok"  # existing str-return callers unchanged
    assert seen == [usage]
    # Tools mode surfaces usage on the dict too.
    tools_seen = []
    out = provider.chat(
        "http://x/v1", "m", [], max_tokens=10, timeout_s=5,
        tools=[{"type": "function", "function": {"name": "f"}}], on_usage=tools_seen.append,
    )
    assert out["usage"] == usage and tools_seen == [usage]


def _timed_raw() -> dict:
    return {
        "choices": [{"message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 61, "completion_tokens": 8},
        "timings": {
            "cache_n": 53,
            "prompt_n": 8,
            "prompt_ms": 1.0,
            "predicted_n": 8,
            "predicted_ms": 0.5,
            "draft_n": 11,
            "draft_n_accepted": 5,
        },
    }


def test_on_timings_captures_server_timings_and_monotonic_stamps(monkeypatch):
    monkeypatch.setattr(provider, "_post", lambda url, body, timeout_s: _timed_raw())
    # entry -> send (0.1 ms prep) -> recv (2.0 ms HTTP, json.load included)
    stamps = iter([0, 100_000, 2_100_000])
    monkeypatch.setattr(provider.time, "monotonic_ns", lambda: next(stamps))
    seen = []
    text = provider.chat(
        "http://x/v1", "m", [{"role": "user", "content": "hi"}],
        max_tokens=10, timeout_s=5, on_timings=seen.append,
    )
    assert text == "ok"  # existing str-return callers unchanged
    (record,) = seen
    assert record["timings"]["prompt_ms"] == 1.0
    assert record["server_prompt_ms"] == 1.0
    assert record["server_predicted_ms"] == 0.5
    assert record["server_residual_ms"] == 0.5  # 2.0 - 1.0 - 0.5
    assert record["prompt_n"] == 8 and record["cache_n"] == 53
    assert record["predicted_n"] == 8
    assert record["draft_n"] == 11 and record["draft_n_accepted"] == 5
    assert record["prompt_tokens"] == 61 and record["completion_tokens"] == 8
    assert record["send_ns"] == 100_000 and record["recv_ns"] == 2_100_000
    assert record["client_prep_ms"] == 0.1
    assert record["harness_http_ms"] == 2.0
    assert record["retry_wait_ms"] == 0 and record["attempts"] == 1


def test_on_timings_retry_attempts_folded_and_wait_excluded_from_http(monkeypatch):
    calls = []

    def fake_post(url, body, timeout_s):
        calls.append(url)
        if len(calls) == 1:
            raise ProviderError("timed out", retryable=True)
        return _timed_raw()

    monkeypatch.setattr(provider, "_post", fake_post)
    sleeps = []
    monkeypatch.setattr(provider.time, "sleep", lambda s: sleeps.append(s))
    seen = []
    text = provider.chat(
        "http://x/v1", "m", [], max_tokens=10, timeout_s=5, on_timings=seen.append,
    )
    assert text == "ok"
    assert sleeps == [2.0]
    (record,) = seen
    assert record["attempts"] == 2
    assert record["retry_wait_ms"] >= 0  # mocked sleep: measured, not the nominal 2000
    assert record["retry_wait_ms"] < 2000
    assert record["send_ns"] <= record["recv_ns"]
    assert record["harness_http_ms"] >= 0


def test_on_timings_missing_server_timings_stays_none(monkeypatch):
    monkeypatch.setattr(provider, "_post", lambda url, body, timeout_s: _raw("ok"))
    seen = []
    provider.chat(
        "http://x/v1", "m", [], max_tokens=10, timeout_s=5, on_timings=seen.append,
    )
    (record,) = seen
    assert record["timings"] is None
    assert record["server_prompt_ms"] is None
    assert record["server_predicted_ms"] is None
    assert record["server_residual_ms"] is None
    assert record["cache_n"] is None and record["prompt_n"] is None
    assert record["send_ns"] <= record["recv_ns"]


def test_tools_mode_returns_timings_alongside_usage(monkeypatch):
    monkeypatch.setattr(provider, "_post", lambda url, body, timeout_s: _timed_raw())
    out = provider.chat(
        "http://x/v1", "m", [], max_tokens=10, timeout_s=5,
        tools=[{"type": "function", "function": {"name": "f"}}],
    )
    assert out["timings"]["cache_n"] == 53
    assert out["usage"]["prompt_tokens"] == 61


def test_provider_latency_sink_appends_jsonl_and_never_raises(tmp_path, monkeypatch):
    import json

    path = tmp_path / "lat" / "run.latency.jsonl"
    sink = cli._provider_latency_sink(path)
    sink({"send_ns": 1, "recv_ns": 2}, turn=3)
    (line,) = path.read_text().splitlines()
    entry = json.loads(line)
    assert entry["v"] == 1 and entry["kind"] == "provider_call"
    assert entry["turn"] == 3 and entry["send_ns"] == 1 and entry["recv_ns"] == 2
    assert entry["ts"].endswith("+05:30") or "+" in entry["ts"]
    # An unwritable path (parent is a file) is swallowed, not raised.
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    bad_sink = cli._provider_latency_sink(blocker / "run.latency.jsonl")
    bad_sink({"send_ns": 1}, turn=1)  # must not raise


def test_non_retryable_error_is_not_retried(monkeypatch):
    calls = []

    def fake_post(url, body, timeout_s):
        calls.append(url)
        raise ProviderError("HTTP 500")

    monkeypatch.setattr(provider, "_post", fake_post)
    with pytest.raises(ProviderError):
        provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5)
    assert len(calls) == 1


def test_retryable_error_raises_after_the_one_retry(monkeypatch):
    calls = []

    def fake_post(url, body, timeout_s):
        calls.append(url)
        raise ProviderError("cannot reach", retryable=True)

    monkeypatch.setattr(provider, "_post", fake_post)
    monkeypatch.setattr(provider.time, "sleep", lambda s: None)
    with pytest.raises(ProviderError):
        provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5)
    assert len(calls) == 2  # initial attempt + exactly one retry


def test_connection_failures_are_classified_retryable(monkeypatch):
    def raising_urlopen(req, timeout=None):
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(provider.urllib.request, "urlopen", raising_urlopen)
    with pytest.raises(ProviderError) as excinfo:
        provider._post("http://x/chat", b"{}", 5)
    assert excinfo.value.retryable


@pytest.mark.parametrize(
    "exc",
    [
        http.client.RemoteDisconnected("Remote end closed connection without response"),
        ConnectionResetError(104, "Connection reset by peer"),
        BrokenPipeError(32, "Broken pipe"),
        http.client.BadStatusLine("bogus status line"),
    ],
)
def test_dead_connection_failures_are_retryable_provider_errors(monkeypatch, exc):
    # waitfix (run 20261231T192952): RemoteDisconnected from a dead server
    # connection escaped _post raw past cli's ProviderError handler.
    def raising_urlopen(req, timeout=None):
        raise exc

    monkeypatch.setattr(provider.urllib.request, "urlopen", raising_urlopen)
    with pytest.raises(ProviderError) as excinfo:
        provider._post("http://x/chat", b"{}", 5)
    assert excinfo.value.retryable
    assert type(exc).__name__ in str(excinfo.value)


def test_remote_disconnected_is_retried_by_chat(monkeypatch):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    calls = []

    def flaky_urlopen(req, timeout=None):
        calls.append(req)
        if len(calls) == 1 and not isinstance(req, str):  # /props probe is a str
            raise http.client.RemoteDisconnected("Remote end closed connection without response")
        return Resp(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())

    monkeypatch.setattr(provider.urllib.request, "urlopen", flaky_urlopen)
    monkeypatch.setattr(provider.time, "sleep", lambda s: None)
    text = provider.chat(
        "http://x/v1", "m", [{"role": "user", "content": "hi"}],
        max_tokens=10, timeout_s=5,
    )
    assert text == "ok"
    assert len(calls) == 2  # initial attempt + exactly one retry


def test_http_error_stays_non_retryable(monkeypatch):
    def raising_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, "err", {}, io.BytesIO(b"boom"))

    monkeypatch.setattr(provider.urllib.request, "urlopen", raising_urlopen)
    with pytest.raises(ProviderError) as excinfo:
        provider._post("http://x/chat", b"{}", 5)
    assert not excinfo.value.retryable
    assert "HTTP 500" in str(excinfo.value)


def test_cli_remote_disconnected_exits_gracefully_without_traceback(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))

    def raising_urlopen(req, timeout=None):
        raise http.client.RemoteDisconnected("Remote end closed connection without response")

    monkeypatch.setattr(provider.urllib.request, "urlopen", raising_urlopen)
    monkeypatch.setattr(provider.time, "sleep", lambda s: None)
    assert cli.main(["run", "--text", "hi"]) == 1
    captured = capsys.readouterr()
    assert "provider error" in captured.err
    assert "RemoteDisconnected" in captured.err
    assert "Traceback" not in captured.out + captured.err


def test_thinking_mode_is_sent_explicitly(monkeypatch):
    bodies = []

    def fake_post(url, body, timeout_s):
        bodies.append(body)
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)
    import json

    kwargs_of = lambda mode: json.loads(
        provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5, thinking=mode) and bodies[-1]
    )["chat_template_kwargs"]

    assert kwargs_of("off") == {"enable_thinking": False}
    assert kwargs_of("on") == {"enable_thinking": True, "reasoning_effort": "xhigh"}
    assert kwargs_of("medium") == {"enable_thinking": True, "reasoning_effort": "medium"}
    with pytest.raises(ValueError):
        provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5, thinking="max")
    assert len(bodies) == 3  # the invalid mode never reached the wire


def test_sampling_params_sent_only_when_set(monkeypatch):
    import json

    bodies = []

    def fake_post(url, body, timeout_s):
        bodies.append(json.loads(body))
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)
    provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5, temperature=0.0)
    assert bodies[-1]["temperature"] == 0.0
    assert "top_p" not in bodies[-1] and "top_k" not in bodies[-1]
    provider.chat("http://x/v1", "m", [], max_tokens=10, timeout_s=5, temperature=0.7, top_p=0.9, top_k=40)
    assert bodies[-1]["temperature"] == 0.7 and bodies[-1]["top_p"] == 0.9 and bodies[-1]["top_k"] == 40


def test_fit_cap_caps_max_tokens_and_notes_it(monkeypatch):
    import json

    bodies = []
    notes = []

    def fake_post(url, body, timeout_s):
        bodies.append(json.loads(body))
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)

    class FakeLog:
        def write(self, turn, payload, response, note=None):
            notes.append(note)

    # est: 200_000 chars / 4 = 50_000 + one image 2400 = 52_400;
    # allowed = 57_344 - 52_400 - 1_024 = 3_920 (fits the 161420 shape:
    # a 32,768 reply cap can never be sent against a near-full window).
    messages = [
        {"role": "user", "content": "x" * 200_000},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]},
    ]
    timings = []
    provider.chat(
        "http://x/v1", "m", messages, max_tokens=32768, timeout_s=5,
        model_log=FakeLog(), context_tokens=57344, on_timings=timings.append,
    )
    assert bodies[-1]["max_tokens"] == 3920
    assert timings[-1]["fit_capped"] is True
    assert timings[-1]["requested_max_tokens"] == 32768
    assert timings[-1]["sent_max_tokens"] == 3920
    assert timings[-1]["est_prompt_tokens"] == 52400
    assert notes[-1] and "fit_cap" in notes[-1] and "32768->3920" in notes[-1].replace(" ", "")


def test_fit_cap_noop_without_context_and_floors_at_256(monkeypatch):
    import json

    bodies = []

    def fake_post(url, body, timeout_s):
        bodies.append(json.loads(body))
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)
    provider.chat("http://x/v1", "m", [{"role": "user", "content": "hi"}], max_tokens=32768, timeout_s=5)
    assert bodies[-1]["max_tokens"] == 32768  # unknown ctx: never cap blind
    sent, info = provider.cap_max_tokens_to_fit(32768, [{"role": "user", "content": "x" * 400_000}], 57344)
    assert sent == 256 and info["fit_capped"] is True  # max(256, ...) floor


def test_fetch_n_ctx_from_props(monkeypatch):
    import io

    seen_urls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(url, timeout=None):
        seen_urls.append(url)
        return Resp(b'{"default_generation_settings": {"n_ctx": 57344}}')

    monkeypatch.setattr(provider.urllib.request, "urlopen", fake_urlopen)
    assert provider.fetch_n_ctx("http://127.0.0.1:8080/v1") == 57344
    assert seen_urls[0] == "http://127.0.0.1:8080/props"  # /v1 stripped, root props

    def dead_urlopen(url, timeout=None):
        raise OSError("down")

    monkeypatch.setattr(provider.urllib.request, "urlopen", dead_urlopen)
    assert provider.fetch_n_ctx("http://127.0.0.1:9/v1") is None  # fallback flag path


def test_cli_default_timeout_is_600s(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    seen = {}

    def fake_chat(base_url, model, messages, **kwargs):
        seen.update(kwargs)
        return 'done "ok"'

    monkeypatch.setattr(provider, "chat", fake_chat)
    # Bare done claim is unverified (MD-20): exit 1; this test pins the timeout.
    assert cli.main(["run", "--text", "hi"]) == 1
    assert seen["timeout_s"] == 600.0
