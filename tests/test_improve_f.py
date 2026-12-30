"""IMPROVE-F: grid-overlay image prep + Basalt effort alias (both default-off
for the grid; the alias only rewrites medium->high for Basalt's F model id).
"""

import base64
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from freefall import brain, cli, provider
from freefall.prompt import grid_rules
from freefall.provider import draw_grid_overlay, image_part


def _png_bytes(part: dict) -> bytes:
    return base64.b64decode(part["image_url"]["url"].split(",", 1)[1])


def _make_png(path: Path, size=(400, 200)) -> bytes:
    Image.new("RGB", size, (32, 32, 200)).save(path)
    return path.read_bytes()


# --- grid drawing ------------------------------------------------------------

def test_draw_grid_overlay_preserves_size_and_changes_pixels(tmp_path: Path):
    raw = _make_png(tmp_path / "f.png")
    out = draw_grid_overlay(raw, 100)
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (400, 200)
    assert out != raw


def test_draw_grid_overlay_step_200_differs_from_100(tmp_path: Path):
    raw = _make_png(tmp_path / "f.png")
    assert draw_grid_overlay(raw, 200) != draw_grid_overlay(raw, 100)


@pytest.mark.parametrize("bad", [0, -100, 30, 333])
def test_draw_grid_overlay_rejects_bad_steps(bad):
    with pytest.raises(ValueError, match="grid step"):
        draw_grid_overlay(b"", bad)


# --- image_part integration --------------------------------------------------

def test_image_part_no_grid_is_byte_identical(tmp_path: Path):
    raw = _make_png(tmp_path / "f.png")
    assert _png_bytes(image_part(tmp_path / "f.png")) == raw
    assert _png_bytes(image_part(tmp_path / "f.png", grid_step=None)) == raw


def test_image_part_grid_changes_bytes_but_not_size(tmp_path: Path):
    _make_png(tmp_path / "f.png")
    part = image_part(tmp_path / "f.png", grid_step=100)
    with Image.open(io.BytesIO(_png_bytes(part))) as im:
        assert im.size == (400, 200)


def test_image_part_grid_with_scale(tmp_path: Path):
    _make_png(tmp_path / "f.png")
    part = image_part(tmp_path / "f.png", scale=0.5, grid_step=200)
    with Image.open(io.BytesIO(_png_bytes(part))) as im:
        assert im.size == (200, 100)


def test_image_part_invalid_grid_step_raises_before_read(tmp_path: Path):
    with pytest.raises(ValueError, match="grid step"):
        image_part(tmp_path / "missing.png", grid_step=30)


def test_image_part_undecodable_with_grid_falls_back(tmp_path: Path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    assert _png_bytes(image_part(bad, grid_step=100)) == b"not a png"


# --- brain wiring ------------------------------------------------------------

def test_brain_grid_step_validation():
    for bad in (0, -100, 30):
        with pytest.raises(ValueError, match="grid_step"):
            brain.run("t", lambda m: "", lambda c: "", max_turns=1, grid_step=bad)


def test_brain_grid_rules_opt_in_only(tmp_path: Path):
    systems = []

    def chat(messages):
        systems.append(messages[0]["content"])
        return 'done "ok"'

    brain.run("t", chat, lambda c: "", max_turns=1, trace_path=tmp_path / "a.jsonl")
    assert "Coordinate grid" not in systems[-1]

    brain.run("t", chat, lambda c: "", max_turns=1, trace_path=tmp_path / "b.jsonl",
              grid_step=100)
    assert "Coordinate grid" in systems[-1]
    assert "100-unit" in systems[-1]
    header = json.loads((tmp_path / "b.jsonl").read_text().splitlines()[0])
    assert header["grid_step"] == 100


def test_grid_rules_text_has_step_and_axes():
    text = grid_rules(200)
    assert "200-unit" in text and "top edge" in text and "left edge" in text


# --- cli default resolution (IMPROVE-F adoption) -----------------------------

def test_cli_grid_step_default_resolution():
    from argparse import Namespace

    def ns(**kw):
        base = {"grid_overlay": None, "thinking": "off", "model": "holo4-27b"}
        base.update(kw)
        return Namespace(**base)

    # Unset: on only for Basalt F with thinking on (the measured cell).
    assert cli._grid_step(ns(model="Qwen4-35B-A3B", thinking="on")) == 100
    assert cli._grid_step(ns(model="Qwen4-35B-A3B", thinking="low")) == 100
    assert cli._grid_step(ns(model="Qwen4-35B-A3B", thinking="off")) is None
    assert cli._grid_step(ns(model="holo4-27b", thinking="on")) is None
    assert cli._grid_step(ns()) is None
    # Explicit flags always win.
    assert cli._grid_step(ns(grid_overlay=True)) == 100
    assert cli._grid_step(ns(grid_overlay=False, model="Qwen4-35B-A3B", thinking="on")) is None


# --- Basalt effort alias -----------------------------------------------------

def _raw(text="ok"):
    return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": {}}


def test_medium_aliases_to_high_only_for_basalt_f(monkeypatch):
    bodies = []

    def fake_post(url, body, timeout_s):
        bodies.append(body)
        return _raw()

    monkeypatch.setattr(provider, "_post", fake_post)

    def kwargs_of(mode, model):
        bodies.clear()
        provider.chat("http://x/v1", model, [], max_tokens=10, timeout_s=5, thinking=mode)
        return json.loads(bodies[-1])["chat_template_kwargs"]

    # Basalt F id: medium -> high (the effort Basalt actually serves).
    assert kwargs_of("medium", "Qwen4-35B-A3B") == {
        "enable_thinking": True, "reasoning_effort": "high"}
    # llama.cpp model ids keep medium.
    assert kwargs_of("medium", "holo4-27b") == {
        "enable_thinking": True, "reasoning_effort": "medium"}
    # Other modes untouched on Basalt.
    assert kwargs_of("low", "Qwen4-35B-A3B")["reasoning_effort"] == "low"
    assert kwargs_of("on", "Qwen4-35B-A3B")["reasoning_effort"] == "xhigh"
    assert kwargs_of("off", "Qwen4-35B-A3B") == {"enable_thinking": False}
