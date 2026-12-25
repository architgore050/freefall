import argparse
from pathlib import Path

from freefall import cli
from freefall.commands import Command


def make_session(tmp_path: Path, monkeypatch, speak, *, no_speak=False):
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    args = argparse.Namespace(
        base_url=None,
        trace=str(tmp_path / "trace.jsonl"),
        model="m",
        max_tokens=8,
        timeout=1.0,
        thinking="off",
        live=False,
        no_speak=no_speak,
    )
    return cli._Session(args, speak=speak)


def test_run_mode_speaks_only_ok_say_and_done(tmp_path: Path, monkeypatch):
    spoken = []
    session = make_session(tmp_path, monkeypatch, spoken.append)
    session.execute(Command(verb="say", line='say "working"', args={"text": "working"}))
    session.execute(Command(verb="click", line="click 1 2", args={"x": 1, "y": 2}))
    session.execute(Command(verb="say", line="say", error="say needs an argument"))
    obs = session.execute(Command(verb="done", line='done "all set"', args={"text": "all set"}))
    assert spoken == ["working", "all set"]
    assert "all set" in obs


def test_no_speak_suppresses_speech(tmp_path: Path, monkeypatch):
    spoken = []
    session = make_session(tmp_path, monkeypatch, spoken.append, no_speak=True)
    session.execute(Command(verb="say", line='say "hi"', args={"text": "hi"}))
    session.execute(Command(verb="done", line='done "bye"', args={"text": "bye"}))
    assert spoken == []


def test_no_speaker_is_silent_by_default(tmp_path: Path, monkeypatch):
    # The voice path constructs _Session without a speaker (voice_loop speaks).
    session = make_session(tmp_path, monkeypatch, speak=None)
    obs = session.execute(Command(verb="say", line='say "hi"', args={"text": "hi"}))
    assert "hi" in obs


def test_tts_failure_warns_and_does_not_propagate(tmp_path: Path, monkeypatch, capsys):
    def raising_speaker(text: str) -> None:
        raise RuntimeError("no audio device")

    session = make_session(tmp_path, monkeypatch, raising_speaker)
    obs = session.execute(Command(verb="done", line='done "finished"', args={"text": "finished"}))
    assert "finished" in obs
    assert "TTS failed" in capsys.readouterr().err


def test_run_parser_no_speak_flag(monkeypatch):
    captured = {}

    def fake_run(args):
        captured["no_speak"] = args.no_speak
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)
    # main() binds fn=_run at parser-build time, so patch through the module attr
    # it looks up when setting defaults: re-run with the patched function bound.
    assert cli.main(["run", "--text", "x"]) == 0
    assert captured["no_speak"] is False
    assert cli.main(["run", "--text", "x", "--no-speak"]) == 0
    assert captured["no_speak"] is True
