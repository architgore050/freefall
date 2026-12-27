"""VIDEO-IMPL (FlashCUA tricks): click!X,Y short form + screenshot scaling.

Both features are default-off ablations (brain.short_commands /
brain.screenshot_scale); these tests pin the parser alias, the opt-in
prompt, the image downsizing, and that the defaults are unchanged.
"""

import base64
import copy
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from freefall import brain, cli, provider
from freefall.commands import TOOLSETS, Command, parse
from freefall.prompt import SHORT_COMMAND_RULES, build_system
from freefall.provider import image_part


def _png_bytes(part: dict) -> bytes:
    return base64.b64decode(part["image_url"]["url"].split(",", 1)[1])


def _make_png(path: Path, size=(256, 128)) -> Path:
    Image.new("RGB", size, (32, 32, 200)).save(path)
    return path


def _recorder():
    seen = []

    def execute(cmd: Command) -> str:
        seen.append(cmd)
        return f"[dry-run] {cmd.line} recorded"

    return seen, execute


# --- parser: click!X,Y alias -------------------------------------------------

def test_short_click_parses_to_canonical_click():
    (cmd,) = parse("click!412,287")
    assert cmd.ok and cmd.verb == "click" and cmd.args == {"x": 412, "y": 287}
    assert cmd.line == "click 412 287"  # executors see only the plain form


def test_short_click_edges_and_space_variant():
    (cmd,) = parse("click!0,1000")
    assert cmd.ok and cmd.args == {"x": 0, "y": 1000}
    (cmd,) = parse("click!100 200")
    assert cmd.ok and cmd.args == {"x": 100, "y": 200}
    (cmd,) = parse("CLICK!5,6")
    assert cmd.ok and cmd.args == {"x": 5, "y": 6}


def test_short_click_errors_are_named():
    (cmd,) = parse("click!1001,5")
    assert cmd.error_kind == "out-of-range"
    (cmd,) = parse("click!a,b")
    assert cmd.error_kind == "bad-args" and "integers" in cmd.error
    (cmd,) = parse("click!412")
    assert cmd.error_kind == "bad-args"
    (cmd,) = parse("click!")
    assert cmd.error_kind == "bad-args"


def test_short_click_respects_toolset():
    (cmd,) = parse("click!1,2", allowed=TOOLSETS["restricted"])
    assert cmd.error_kind == "not-in-toolset" and not cmd.ok


def test_plain_click_unchanged():
    (cmd,) = parse("click 100 200")
    assert cmd.ok and cmd.args == {"x": 100, "y": 200} and cmd.line == "click 100 200"


# --- prompt: opt-in only -----------------------------------------------------

def test_short_rules_not_in_default_prompt():
    assert "click!X,Y" in SHORT_COMMAND_RULES
    assert "click!X,Y" not in build_system()
    assert "click!X,Y" not in build_system(live=True)


def test_brain_short_commands_appends_rules_and_runs(tmp_path: Path):
    seen_systems = []

    def chat(messages):
        seen_systems.append(messages[0]["content"])
        return 'click!100,200\ndone "clicked"'

    seen, execute = _recorder()
    result = brain.run(
        "click the thing", chat, execute, max_turns=1,
        trace_path=tmp_path / "t.jsonl", short_commands=True,
    )
    assert "click!X,Y" in seen_systems[0]
    assert [c.verb for c in seen] == ["click", "done"]  # both execute in the one turn
    assert seen[0].args == {"x": 100, "y": 200}
    header = json.loads((tmp_path / "t.jsonl").read_text().splitlines()[0])
    assert header["short_commands"] is True and header["screenshot_scale"] == 1.0
    assert result is not None


def test_brain_short_commands_rejects_tools_mode():
    def chat(messages):  # pragma: no cover - must never be called
        raise AssertionError("chat called")

    with pytest.raises(ValueError, match="short_commands"):
        brain.run("t", chat, lambda c: "", max_turns=1, tools_mode=True, short_commands=True)


def test_brain_screenshot_scale_validation():
    for bad in (0, -0.5, 1.5):
        with pytest.raises(ValueError, match="screenshot_scale"):
            brain.run("t", lambda m: "", lambda c: "", max_turns=1, screenshot_scale=bad)


# --- provider: image_part scaling --------------------------------------------

def test_image_part_half_scale_halves_dimensions(tmp_path: Path):
    png = _make_png(tmp_path / "f.png", size=(256, 128))
    part = image_part(png, scale=0.5)
    with Image.open(io.BytesIO(_png_bytes(part))) as im:
        assert im.size == (128, 64)
    assert _png_bytes(part) != png.read_bytes()


def test_image_part_full_scale_is_byte_identical(tmp_path: Path):
    png = _make_png(tmp_path / "f.png")
    assert _png_bytes(image_part(png)) == png.read_bytes()
    assert _png_bytes(image_part(png, scale=1.0)) == png.read_bytes()


def test_image_part_invalid_scale_and_undecodable_fallback(tmp_path: Path):
    png = tmp_path / "f.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    with pytest.raises(ValueError, match="scale"):
        image_part(png, scale=0)
    # Undecodable fake frame: original bytes are sent, never a crash.
    assert _png_bytes(image_part(png, scale=0.5)) == png.read_bytes()


# --- brain: scaled frame actually reaches the model ---------------------------

def test_brain_sends_scaled_initial_frame(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    png = _make_png(tmp_path / "cap.png", size=(256, 256))
    seen_messages = []

    def chat(messages):
        seen_messages.append(copy.deepcopy(messages))
        return 'done "looked"'

    brain.run(
        "look", chat, lambda c: "ok", max_turns=1,
        trace_path=tmp_path / "t.jsonl", capture=lambda: png, screenshot_scale=0.5,
    )
    parts = [p for p in seen_messages[0][1]["content"] if p.get("type") == "image_url"]
    assert len(parts) == 1
    with Image.open(io.BytesIO(_png_bytes(parts[0]))) as im:
        assert im.size == (128, 128)


# --- CLI wiring ----------------------------------------------------------------

def test_cli_short_commands_and_scale_reach_provider(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    seen = {}

    def fake_chat(base_url, model, messages, **kwargs):
        seen["system"] = messages[0]["content"]
        seen.update(kwargs)
        return 'click!100,200\ndone "ok"'

    monkeypatch.setattr(provider, "chat", fake_chat)
    # Bare done claim is unverified (MD-20): exit 1; this pins the wiring.
    assert cli.main(["run", "--text", "hi", "--short-commands", "--screenshot-scale", "0.5"]) == 1
    assert "click!X,Y" in seen["system"]


def test_cli_rejects_out_of_range_scale(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["run", "--text", "hi", "--screenshot-scale", "2"])
    assert excinfo.value.code == 2
