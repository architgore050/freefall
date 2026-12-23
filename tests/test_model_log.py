import base64
import json
from pathlib import Path

from freefall import provider
from freefall.model_log import ModelLog

PNG = b"\x89PNG\r\n\x1a\nfake-image"


def image_url(data: bytes = PNG) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode()


def fake_post(calls, payload):
    def post(url, body, timeout_s):
        calls.append((url, json.loads(body)))
        return payload

    return post


def read_lines(root: Path, run_id: str) -> list[dict]:
    text = (root / run_id / "requests.jsonl").read_text()
    return [json.loads(line) for line in text.splitlines()]


def test_chat_logs_the_full_request_and_response(tmp_path: Path, monkeypatch):
    calls = []
    payload = {
        "choices": [
            {
                "message": {"role": "assistant", "content": "click 1 2", "reasoning_content": "thinking"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 2},
    }
    monkeypatch.setattr(provider, "_post", fake_post(calls, payload))
    messages = [
        {"role": "system", "content": "sys"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "look"},
                {"type": "image_url", "image_url": {"url": image_url()}},
            ],
        },
    ]
    log = ModelLog(root=tmp_path, run_id="20261223T120000")
    reply = provider.chat("http://x/v1", "m", messages, max_tokens=5, timeout_s=1, model_log=log, turn=1)
    assert reply == "click 1 2"

    (entry,) = read_lines(tmp_path, "20261223T120000")
    assert entry["turn"] == 1 and entry["ts"]
    assert entry["request"]["model"] == "m"
    assert entry["request"]["max_tokens"] == 5
    assert entry["request"]["stream"] is False
    part = entry["request"]["messages"][1]["content"][1]
    assert part["type"] == "image_path"
    assert part["path"].startswith(str(tmp_path / "20261223T120000") + "/img-")
    assert part["path"].endswith(".png")
    assert Path(part["path"]).read_bytes() == PNG
    assert entry["response"] == {
        "content": "click 1 2",
        "reasoning": "thinking",
        "tool_calls": None,
        "finish_reason": "stop",
        "usage": {"prompt_tokens": 10, "completion_tokens": 2},
    }
    # what went over the wire still had the inline data URL
    sent = calls[0][1]["messages"][1]["content"][1]
    assert sent["type"] == "image_url" and sent["image_url"]["url"] == image_url()
    assert calls[0][0] == "http://x/v1/chat/completions"


def test_one_line_per_call_and_images_are_saved_once(tmp_path: Path, monkeypatch):
    calls = []
    payload = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {}}
    monkeypatch.setattr(provider, "_post", fake_post(calls, payload))
    log = ModelLog(root=tmp_path, run_id="r")
    messages = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": image_url()}}]}]
    provider.chat("http://x/v1", "m", messages, max_tokens=1, timeout_s=1, model_log=log, turn=1)
    provider.chat("http://x/v1", "m", messages, max_tokens=1, timeout_s=1, model_log=log, turn=2)
    entries = read_lines(tmp_path, "r")
    assert [e["turn"] for e in entries] == [1, 2]
    paths = {e["request"]["messages"][0]["content"][0]["path"] for e in entries}
    assert len(paths) == 1  # the same image is one asset
    assert len(list((tmp_path / "r").glob("img-*.png"))) == 1


def test_two_images_in_one_second_count_up(tmp_path: Path, monkeypatch):
    calls = []
    monkeypatch.setattr(provider, "_post", fake_post(calls, {"choices": [{"message": {"content": "ok"}}]}))
    monkeypatch.setattr("freefall.model_log.time.strftime", lambda fmt: "20261223T120000")
    log = ModelLog(root=tmp_path, run_id="r")
    first = log._asset(image_url(b"one"))
    second = log._asset(image_url(b"two"))
    assert Path(first).name == "img-20261223T120000-1.png"
    assert Path(second).name == "img-20261223T120000-2.png"
    assert Path(first).read_bytes() == b"one"
    assert Path(second).read_bytes() == b"two"


def test_permissions_are_private(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(provider, "_post", fake_post([], {"choices": [{"message": {"content": "ok"}}]}))
    log = ModelLog(root=tmp_path, run_id="r")
    provider.chat("http://x/v1", "m", [{"role": "user", "content": "hi"}], max_tokens=1, timeout_s=1, model_log=log, turn=1)
    assert (tmp_path / "r").stat().st_mode & 0o777 == 0o700
    assert (tmp_path / "r" / "requests.jsonl").stat().st_mode & 0o777 == 0o600


def test_failed_call_is_logged_with_the_error(tmp_path: Path, monkeypatch):
    def boom(url, body, timeout_s):
        raise provider.ProviderError("HTTP 500 from x")

    monkeypatch.setattr(provider, "_post", boom)
    log = ModelLog(root=tmp_path, run_id="r")
    try:
        provider.chat("http://x/v1", "m", [{"role": "user", "content": "hi"}], max_tokens=1, timeout_s=1, model_log=log, turn=1)
    except provider.ProviderError:
        pass
    (entry,) = read_lines(tmp_path, "r")
    assert entry["response"] == {"error": "HTTP 500 from x"}
