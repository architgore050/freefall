import base64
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
