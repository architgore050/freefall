"""VIDEO-FRAMES: --video-frames opt-in video delivery (default OFF).

Provider video_part construction with a fake ffmpeg runner, the brain's
traced fallback to image parts, flag plumbing (brain/voice/evalharness/
cli/model-log), and the compaction estimate for video parts.
"""
import base64
import inspect
import json
import shutil
from pathlib import Path

import pytest

from freefall import brain, evalharness, voice
from freefall.model_log import ModelLog
from freefall.prompt import VIDEO_FRAMES_RULES
from freefall.provider import PROMPT_IMAGE_TOKEN_ESTIMATE, VideoEncodeError, video_part


def scripted(replies):
    it = iter(replies)
    seen = []

    def chat(messages):
        seen.append(messages)
        return next(it)

    return seen, chat


def recorder():
    seen = []

    def execute(cmd):
        seen.append(cmd)
        return f"exec {cmd.line}"

    return seen, execute


def counting_capture(tmp_path: Path):
    calls = {"n": 0}

    def capture():
        calls["n"] += 1
        png = tmp_path / f"f{calls['n']:04d}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(evalharness._FAKE_PNG)
        return png

    return calls, capture


def fake_runner(argv):
    """Stand-in ffmpeg: the input pattern's frame files must exist; write
    canned mp4 bytes to the output path (last argv)."""
    in_pattern = argv[argv.index("-i") + 1]
    assert Path(in_pattern.replace("f%03d.png", "f000.png")).exists()
    Path(argv[-1]).write_bytes(b"MP4BYTES")
    return 0


def failing_runner(argv):
    return 1


def patch_video(monkeypatch, runner=fake_runner):
    real = video_part

    def _fake(pngs, **kw):
        return real(pngs, runner=runner, **kw)

    monkeypatch.setattr(brain, "video_part", _fake)


def parts_of(messages, ptype):
    return [
        p
        for m in messages
        if isinstance(m.get("content"), list)
        for p in m["content"]
        if isinstance(p, dict) and p.get("type") == ptype
    ]


# --- provider.video_part -------------------------------------------------------

def test_video_part_construction_fake_runner(tmp_path):
    pngs = []
    for i in range(3):
        p = tmp_path / f"s{i}.png"
        p.write_bytes(b"not-a-real-png-but-bytes")
        pngs.append(p)
    seen_argv = []

    def runner(argv):
        seen_argv.append(argv)
        return fake_runner(argv)

    part = video_part(pngs, runner=runner)
    assert part["type"] == "video_url"
    url = part["video_url"]["url"]
    assert url.startswith("data:video/mp4;base64,")
    assert base64.b64decode(url.split(",", 1)[1]) == b"MP4BYTES"
    assert part["video_url"]["fps"] == 2.0
    assert part["video_url"]["max_frames"] == 4  # Basalt minimum
    argv = seen_argv[0]
    assert argv[0] == "ffmpeg" and "libx264" in argv and "yuv420p" in argv


def test_video_part_max_frames_tracks_frame_count(tmp_path):
    pngs = []
    for i in range(6):
        p = tmp_path / f"s{i}.png"
        p.write_bytes(b"x")
        pngs.append(p)
    part = video_part(pngs, runner=fake_runner)
    assert part["video_url"]["max_frames"] == 6


def test_video_part_failures_raise(tmp_path):
    p = tmp_path / "s0.png"
    p.write_bytes(b"x")
    with pytest.raises(VideoEncodeError):
        video_part([p], runner=failing_runner)

    def missing_binary(argv):
        raise FileNotFoundError("ffmpeg")

    with pytest.raises(VideoEncodeError):
        video_part([p], runner=missing_binary)
    with pytest.raises(VideoEncodeError):
        video_part([p], runner=lambda argv: 0)  # rc 0 but no output file
    with pytest.raises(VideoEncodeError):
        video_part([], runner=fake_runner)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_video_part_real_ffmpeg(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    pngs = []
    for i in range(3):
        p = tmp_path / f"s{i}.png"
        Image.new("RGB", (63, 47), (i * 60, 100, 150)).save(p)  # odd dims: pad
        pngs.append(p)
    part = video_part(pngs)  # real ffmpeg runner
    raw = base64.b64decode(part["video_url"]["url"].split(",", 1)[1])
    assert raw[4:8] == b"ftyp"  # mp4 box


# --- brain delivery --------------------------------------------------------------

def test_brain_video_frames_text_mode_one_video_per_turn(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    patch_video(monkeypatch)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    seen_msgs, chat = scripted(['click 10 10\nclick 20 20', 'done "ok"'])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, video_frames=True)
    assert calls["n"] == 2  # still captured per action (breakers/fingerprints)
    hist = seen_msgs[1]
    videos = parts_of(hist, "video_url")
    assert len(videos) == 1  # the turn's frames as ONE clip
    assert videos[0]["video_url"]["max_frames"] == 4  # max(4, 2 frames)
    assert parts_of(hist, "image_url") == []
    assert "ONE short video clip" in hist[0]["content"]


def test_brain_video_frames_off_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)

    def boom(*a, **kw):
        raise AssertionError("video_part must not run when the flag is off")

    monkeypatch.setattr(brain, "video_part", boom)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    seen_msgs, chat = scripted(['click 10 10\nclick 20 20', 'done "ok"'])
    brain.run("task", chat, execute, max_turns=5, capture=capture, initial_frame=False)
    # Snapshot-per-turn default: one capture/image for the 2-action turn.
    assert calls["n"] == 1
    hist = seen_msgs[1]
    assert len(parts_of(hist, "image_url")) == 1  # one image after the turn
    assert parts_of(hist, "video_url") == []
    assert "ONE short video clip" not in hist[0]["content"]


def test_brain_video_frames_fallback_to_images_traced(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    patch_video(monkeypatch, runner=failing_runner)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    seen_msgs, chat = scripted(['click 10 10\nclick 20 20', 'done "ok"'])
    trace = tmp_path / "trace.jsonl"
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, video_frames=True, trace_path=trace)
    hist = seen_msgs[1]
    assert parts_of(hist, "video_url") == []
    assert len(parts_of(hist, "image_url")) == 2  # fallback: per-action images
    kinds = [json.loads(line).get("kind") for line in trace.read_text().splitlines()]
    assert "video_frames_fallback" in kinds


def test_brain_video_frames_tool_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    patch_video(monkeypatch)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    seen_msgs, chat = scripted([
        {"content": "", "tool_calls": [
            {"id": "a", "function": {"name": "click", "arguments": '{"x": 1, "y": 2}'}},
            {"id": "b", "function": {"name": "scroll", "arguments": '{"direction": "down", "ticks": 1}'}},
        ]},
        {"content": "", "tool_calls": [
            {"id": "c", "function": {"name": "done", "arguments": '{"summary": "ok"}'}},
        ]},
    ])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, tools_mode=True, video_frames=True)
    assert calls["n"] == 2
    hist = seen_msgs[1]
    assert [m["tool_call_id"] for m in hist if m.get("role") == "tool"] == ["a", "b"]
    assert len(parts_of(hist, "video_url")) == 1
    assert parts_of(hist, "image_url") == []


def test_video_rules_only_when_flag_on():
    assert "ONE short video clip" in VIDEO_FRAMES_RULES
    seen_msgs, chat = scripted(['done "ok"'])
    _s, execute = recorder()
    brain.run("t", chat, execute, max_turns=1, video_frames=False)
    assert "ONE short video clip" not in seen_msgs[0][0]["content"]


# --- compaction estimate / pruning ----------------------------------------------

def test_estimate_tokens_video_part_per_frame_pair():
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": "abcd"},
        {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,x", "fps": 2.0, "max_frames": 6}},
    ]}]
    # 1 text token (4 chars // 4) + 3 frame-pairs x charge. The per-pair
    # charge now comes from the shared image-token config (unknown model
    # -> config default 2400; the legacy 1200 constant undercounted ~2x,
    # runs 20261231T192952/20270101T113141), so pin the pair arithmetic
    # with an explicit override and separately expect the default.
    assert brain._estimate_tokens(msgs, image_tokens_per_frame=1200) == 1 + 3 * 1200
    assert brain._estimate_tokens(msgs) == 1 + 3 * PROMPT_IMAGE_TOKEN_ESTIMATE
    msgs[0]["content"][1] = {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,x"}}
    assert brain._estimate_tokens(msgs, image_tokens_per_frame=1200) == 1 + 2 * 1200  # min clip 4


def test_strip_old_images_strips_video_parts():
    msgs = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": [
            {"type": "text", "text": "t"},
            {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,x", "max_frames": 4}},
        ]},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "r1"},
        {"role": "assistant", "content": "a2"},
        {"role": "user", "content": [
            {"type": "text", "text": "t2"},
            {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,y", "max_frames": 4}},
        ]},
    ]
    out, dropped = brain._strip_old_images(msgs, keep_turns=1)
    assert dropped == 1  # only the unprotected (old) video part
    assert parts_of(out, "video_url") and len(parts_of(out, "video_url")) == 1


# --- plumbing: evalharness / voice / cli / model-log ------------------------------

def test_evalharness_video_frames_row(tmp_path, monkeypatch):
    patch_video(monkeypatch)
    calls, capture = counting_capture(tmp_path)
    ab = evalharness.Ablation("video-frames", per_action_frames=True, video_frames=True)
    task = next(t for t in evalharness.TASKS if t.id == "calc-2plus2")
    row = evalharness.run_task(task, evalharness.mock_chat_factory(task),
                                ablation=ab, capture=capture)
    assert row["video_frames"] is True
    assert row["video_sent"] is True


def test_voice_loop_accepts_video_frames():
    assert "video_frames" in inspect.signature(voice.voice_loop).parameters


def test_cli_help_advertises_video_frames(capsys):
    from freefall.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["run", "--help"])
    assert exc.value.code == 0
    assert "--video-frames" in capsys.readouterr().out


def test_model_log_saves_video_asset(tmp_path):
    log = ModelLog(root=tmp_path, run_id="vidtest")
    log.write(1, {"messages": [{"role": "user", "content": [
        {"type": "text", "text": "hi"},
        {"type": "video_url", "video_url": {
            "url": "data:video/mp4;base64," + base64.b64encode(b"MP4DATA").decode(),
            "fps": 2.0, "max_frames": 6}},
    ]}]}, {"content": "ok"})
    text = log.path.read_text()
    assert '"type": "video_path"' in text
    assert '"max_frames": 6' in text
    assert "data:video/mp4;base64" not in text  # never inlined
    assets = list(log.dir.glob("vid-*.mp4"))
    assert len(assets) == 1 and assets[0].read_bytes() == b"MP4DATA"
