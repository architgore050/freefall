"""Tokenizer-exact compaction budgeting (runs 20261231T192952 /
20270101T113141: prompt 30,580 + max_tokens 32,768 > ctx 57,344).

Covers: shared image-token config load + profile/size charges, the
server /tokenize counter (fake _post: llama.cpp/Basalt shape, endpoint
caching, 404 poisoning, connection-error retry), /health ctx fallback
(Basalt shape), provider fit-cap on the exact count, and the brain
crash shape - stale last-usage 14,184 looks safe while the grown
messages already cost ~30K, so only the exact pre-send count fires.
"""
import base64
import copy
import io
import json
from pathlib import Path

from PIL import Image

from freefall import brain, provider
from freefall.commands import Command
from freefall.provider import ProviderError


def _png_part(size=(2560, 1600)) -> dict:
    buf = io.BytesIO()
    Image.new("RGB", size, (10, 20, 30)).save(buf, format="PNG")
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


def _write_png(path: Path, size=(2560, 1600), color=(40, 40, 40)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def _recorder():
    seen = []

    def execute(cmd: Command) -> str:
        seen.append(cmd)
        return f"[dry-run] {cmd.line} recorded"

    return seen, execute


def _image_count(messages) -> int:
    return sum(
        1 for m in messages if isinstance(m.get("content"), list)
        for p in m["content"]
        if isinstance(p, dict) and p.get("type") == "image_url"
    )


def _raw(text: str) -> dict:
    return {"choices": [{"message": {"content": text}}]}


# --- shared config -----------------------------------------------------------

_SAMPLE_YAML = """
# comment
default: 2400

profiles:
  A:
    image_tokens_per_frame: 2105
  G:
    image_tokens_per_frame: 4032
    sizes:
      1920x1080: 2088
      2560x1600: 4032
"""


def test_config_load_and_profile_size_charges(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FREEFALL_IMAGE_TOKENS", raising=False)
    path = tmp_path / "inference-tokens.yaml"
    path.write_text(_SAMPLE_YAML)
    cfg = provider.load_image_tokens_config(path)
    assert cfg["source"] == str(path)
    assert cfg["default"] == 2400
    # G (Agent-Venus Basalt) is bimodal by resolution - measured deltas.
    assert provider.image_token_charge(_png_part((2560, 1600)), model="Agent-Venus-35BA3B", config=cfg) == 4032
    assert provider.image_token_charge(_png_part((1920, 1080)), model="Agent-Venus-35BA3B", config=cfg) == 2088
    # A (llama.cpp holo4) is size-invariant ~2105.
    assert provider.image_token_charge(_png_part((2560, 1600)), model="holo4-27b", config=cfg) == 2105
    # unknown model/size -> config default; override param wins over all.
    assert provider.image_token_charge(_png_part(), model="mystery", config=cfg) == 2400
    fake = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}
    assert provider.image_token_charge(fake, model="Agent-Venus-35BA3B", config=cfg) == 4032  # profile default
    assert provider.image_token_charge(fake, model="mystery", config=cfg, override=999) == 999


def test_config_env_override_wins(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FREEFALL_IMAGE_TOKENS", "1234")
    assert provider.image_token_charge(_png_part(), model="Agent-Venus-35BA3B") == 1234
    monkeypatch.delenv("FREEFALL_IMAGE_TOKENS")


def test_config_builtin_mirror_when_file_missing(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FREEFALL_IMAGE_TOKENS", raising=False)
    cfg = provider.load_image_tokens_config(tmp_path / "nope.yaml")
    assert cfg["source"] == "builtin"
    assert provider.image_token_charge(_png_part((2560, 1600)), model="Agent-Venus-35BA3B", config=cfg) == 4032
    assert provider.image_token_charge(_png_part(), model="unknown", config=cfg) == 2400


# --- PromptTokenCounter -------------------------------------------------------

def test_counter_exact_count_and_endpoint_cache(monkeypatch):
    monkeypatch.delenv("FREEFALL_IMAGE_TOKENS", raising=False)
    calls = []

    def fake_post(url, body, timeout_s):
        calls.append(url)
        content = json.loads(body)["content"]
        return {"tokens": [0] * (len(content) // 2)}  # llama.cpp/Basalt shape

    monkeypatch.setattr(provider, "_post", fake_post)
    counter = provider.PromptTokenCounter("http://127.0.0.1:8080/v1", model="holo4-27b")
    msgs = [
        {"role": "system", "content": "abcd"},
        {"role": "user", "content": [
            {"type": "text", "text": "efgh"},
            _png_part((2560, 1600)),
        ]},
    ]
    # text "abcd\nefgh" = 9 chars -> 4 tokens; overhead 16 x 2 msgs; A charge 2105.
    assert counter.count(msgs) == 4 + 32 + 2105
    assert calls == ["http://127.0.0.1:8080/tokenize"]
    counter.count(msgs)
    assert calls == ["http://127.0.0.1:8080/tokenize"] * 2  # cached endpoint, no re-probe


def test_counter_404_poisons_and_connection_error_retries(monkeypatch):
    # All-404: unavailable, cached (no per-turn re-probing).
    calls = []

    def dead(url, body, timeout_s):
        calls.append(url)
        raise ProviderError(f"HTTP 404 from {url}: not found")

    monkeypatch.setattr(provider, "_post", dead)
    counter = provider.PromptTokenCounter("http://x/v1")
    assert counter.count([{"role": "user", "content": "hi"}]) is None
    n = len(calls)
    assert counter.count([{"role": "user", "content": "hi"}]) is None
    assert len(calls) == n

    # Connection-class failure: None this turn, retry next turn.
    attempts = {"n": 0}

    def flaky(url, body, timeout_s):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise ProviderError(f"cannot reach {url}: refused", retryable=True)
        return {"tokens": [1, 2, 3]}

    monkeypatch.setattr(provider, "_post", flaky)
    counter2 = provider.PromptTokenCounter("http://x/v1")
    assert counter2.count([{"role": "user", "content": "hi"}]) is None
    assert counter2.count([{"role": "user", "content": "hi"}]) == 3 + 16


def test_tokenize_count_from_shapes():
    assert provider._tokenize_count_from({"tokens": [1, 2, 3]}) == 3
    assert provider._tokenize_count_from({"results": [{"value": 42}]}) == 42  # Basalt tokencount
    assert provider._tokenize_count_from({"prompt_tokens": 7}) == 7
    assert provider._tokenize_count_from({"nope": 1}) is None


# --- /health ctx fallback (Basalt shape) -------------------------------------

def test_fetch_context_info_health_fallback(monkeypatch):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(url, timeout=None):
        if url.endswith("/props"):
            return Resp(b'{"model_alias": "Agent-Venus-35BA3B"}')  # no n_ctx: the silent failure
        if url.endswith("/health"):
            return Resp(b'{"status": "ok", "max_context": 57344, "model": "Agent-Venus-35BA3B"}')
        raise OSError("down")

    monkeypatch.setattr(provider.urllib.request, "urlopen", fake_urlopen)
    ctx, source = provider.fetch_context_info("http://127.0.0.1:8080/v1")
    assert (ctx, source) == (57344, "server:/health")
    assert provider.fetch_n_ctx("http://127.0.0.1:8080/v1") == 57344


# --- provider fit-cap on the exact count --------------------------------------

def test_fit_cap_uses_exact_count_crash_shape(monkeypatch):
    bodies = []
    notes = []

    def fake_post(url, body, timeout_s):
        bodies.append(json.loads(body))
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)

    class FakeLog:
        def write(self, turn, payload, response, note=None):
            notes.append(note)

    timings = []
    provider.chat(
        "http://x/v1", "Agent-Venus-35BA3B",
        [{"role": "user", "content": "hi"}],
        max_tokens=32768, timeout_s=5, model_log=FakeLog(),
        context_tokens=57344, on_timings=timings.append,
        prompt_token_counter=lambda messages: 30580,
    )
    # 57344 - 30580 - 1024 = 25740: the request that 400'd at 32768 now fits.
    assert bodies[-1]["max_tokens"] == 25740
    assert timings[-1]["fit_capped"] is True
    assert timings[-1]["exact_prompt_tokens"] == 30580
    assert timings[-1]["prompt_token_source"] == "tokenize"
    assert notes[-1] and "tokenize" in notes[-1]


def test_fit_cap_estimate_fallback_when_counter_unavailable(monkeypatch):
    bodies = []

    def fake_post(url, body, timeout_s):
        bodies.append(json.loads(body))
        return _raw("ok")

    monkeypatch.setattr(provider, "_post", fake_post)
    timings = []
    provider.chat(
        "http://x/v1", "m", [{"role": "user", "content": "x" * 4000}],
        max_tokens=32768, timeout_s=5, context_tokens=57344,
        on_timings=timings.append, prompt_token_counter=lambda messages: None,
    )
    assert timings[-1]["prompt_token_source"] == "estimate_fallback"
    assert timings[-1]["exact_prompt_tokens"] is None
    assert bodies[-1]["max_tokens"] == 32768  # estimate 1000 fits uncapped


# --- brain: crash shape ---------------------------------------------------------

def test_brain_exact_count_fires_headroom_on_crash_shape(tmp_path: Path):
    # Turn 1 usage 6047, turn 2 usage 14184 (the real run's readings).
    # Stale last-usage + planned + margin = 14184+32768+8137 < 57344: the
    # old trigger would send turn 3 and die. The messages at turn 3 carry
    # 6 frames at the G/2560x1600 charge (4032): exact ~26K -> fires
    # (the real run carried 7 frames / 30,580; 6 keeps the kept tail
    # fittable after compaction in this fixture).
    frames = [_write_png(tmp_path / f"f{i}.png", size=(256, 256), color=(i * 37 % 256, 60, 60))
              for i in range(16)]
    frames_iter = iter(frames)
    counter_calls: list[tuple[int, int]] = []

    def counter(messages):
        n = _image_count(messages)
        text = provider.messages_text(messages)
        value = 4032 * n + len(text) // 4
        counter_calls.append((n, value))
        return value

    prompts = [6047, 14184, 9000, 9000]
    replies = [
        "open brave\nwait 1",
        'press return\npress tab\npress space',
        'done "finished"',
    ]
    seen: list[list[dict]] = []
    sent_exact: list[int] = []
    calls = {"n": 0}

    def chat(messages, on_usage=None):
        seen.append(copy.deepcopy(messages))
        sent_exact.append(counter(messages))
        n = calls["n"]
        calls["n"] += 1
        if on_usage is not None:
            on_usage({"prompt_tokens": prompts[min(n, len(prompts) - 1)], "completion_tokens": 10})
        return replies[min(n, len(replies) - 1)]

    segments = []

    def summarize(segment):
        segments.append(copy.deepcopy(segment))
        return "SUMMARY FACT: earlier progress."

    _, execute = _recorder()
    result = brain.run(
        "long task", chat, execute, max_turns=10,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        per_action_frames=True,  # crash shape: dense per-action frames (pre-snapshot default)
        compact_threshold_tokens=40_000, compact_keep_turns=1,
        context_tokens=57_344, planned_max_tokens=32_768,
        token_counter=counter, model="Agent-Venus-35BA3B",
        summarize=summarize,
    )
    assert result.summary == "finished"
    assert segments, "exact-count headroom compaction never fired"
    # No send ever carried exact + planned over the window.
    assert all(v + 32_768 <= 57_344 for v in sent_exact), sent_exact
    trace = (tmp_path / "t.jsonl").read_text()
    compacts = [ln for ln in json.loads("[" + trace.replace("\n", ",")[:-1] + "]")
                if isinstance(ln, dict) and ln.get("kind") == "compact"]
    assert compacts
    first = compacts[0]
    assert first["prompt_token_source"] == "tokenize"
    assert first["trigger"] == "headroom"
    exact7 = next(v for n_img, v in counter_calls if n_img == 6)
    assert first["exact_prompt_tokens"] == exact7
    assert first["prompt_tokens_before"] == exact7
    assert first["prompt_tokens_after_exact"] is not None
    assert first["prompt_tokens_after_exact"] + 32_768 <= 57_344


def test_brain_estimate_fallback_traced_when_counter_unavailable(tmp_path: Path):
    frames = [_write_png(tmp_path / f"f{i}.png") for i in range(10)]  # 2560x1600
    frames_iter = iter(frames)
    cfg = {"default": 2400, "profiles": {"G": {"image_tokens_per_frame": 4032,
                                               "sizes": {"2560x1600": 4032}}}}
    replies = ["open brave\nwait 1",
               "press return\npress tab\npress space\npress up",
               'done "finished"']
    calls = {"n": 0}

    def chat(messages):  # no usage reported at all
        n = calls["n"]
        calls["n"] += 1
        return replies[min(n, len(replies) - 1)]

    _, execute = _recorder()
    result = brain.run(
        "long task", chat, execute, max_turns=10,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        per_action_frames=True,  # crash shape: dense per-action frames
        compact_threshold_tokens=20_000, compact_keep_turns=1,
        context_tokens=57_344, planned_max_tokens=0,
        token_counter=lambda messages: None, model="Agent-Venus-35BA3B",
        image_token_config=cfg,
    )
    assert result.summary == "finished"
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"prompt_token_source": "estimate_fallback"' in trace
    assert '"exact_prompt_tokens": null' in trace
