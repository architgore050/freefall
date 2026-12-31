import importlib.util
import signal
import sys
import types
import wave
from pathlib import Path

import pytest

from freefall import voice


class FakeRecorder:
    """Records start/stop into a shared event log; never opens a real mic."""

    def __init__(self, log: list, write: bool = True):
        self.log = log
        self.recording = False
        self.write = write

    def start(self, wav: Path) -> None:
        assert not self.recording, "mic opened twice"
        self.recording = True
        if self.write:
            wav.parent.mkdir(parents=True, exist_ok=True)
            wav.write_bytes(b"RIFF....WAVE")
        self.log.append(("record_start", wav))

    def stop(self) -> None:
        assert self.recording, "mic stopped while closed"
        self.recording = False
        self.log.append(("record_stop", None))


def loop(tmp_path, *, inputs, log=None, transcribe=None, chat=None, execute=None, speak=None, recorder=None):
    """Run voice_loop with fakes; every component logs into one list."""
    log = log if log is not None else []
    it = iter(inputs)

    def ask(prompt: str) -> str:
        log.append(("enter", prompt))
        value = next(it)
        if isinstance(value, BaseException):
            raise value
        return value

    def _transcribe(wav: Path) -> str:
        log.append(("stt", wav))
        return transcribe(wav) if transcribe else "do the thing"

    def _chat(messages: list[dict]) -> str:
        log.append(("brain", messages))
        return chat(messages) if chat else 'done "finished"'

    def _execute(cmd) -> str:
        log.append(("exec", cmd.verb))
        return execute(cmd) if execute else f"ran {cmd.line}"

    def _speak(text: str) -> None:
        log.append(("tts", text))

    rc = voice.voice_loop(
        ask=ask,
        recorder=recorder or FakeRecorder(log),
        transcribe=_transcribe,
        speak=speak or _speak,
        chat=_chat,
        execute=_execute,
        wav_dir=tmp_path,
        trace_path=tmp_path / "trace.jsonl",
        print_fn=lambda line: None,
    )
    return rc, log


def test_transcript_becomes_the_brain_task(tmp_path: Path):
    rc, log = loop(tmp_path, inputs=["", "", "q"], transcribe=lambda wav: "open the calculator")
    assert rc == 0
    brain_calls = [e for e in log if e[0] == "brain"]
    assert len(brain_calls) == 1
    messages = brain_calls[0][1]
    assert messages[0]["role"] == "system"
    assert messages[1]["content"] == "Task: open the calculator"


def test_speaks_only_say_and_done_never_actions(tmp_path: Path):
    replies = iter(['say "working"\nclick 10 20\nsay "clicked"', 'done "all set"'])
    rc, log = loop(tmp_path, inputs=["", "", "q"], chat=lambda m: next(replies))
    spoken = [e[1] for e in log if e[0] == "tts"]
    assert spoken == ["working", "clicked", "all set"]
    executed = [e[1] for e in log if e[0] == "exec"]
    assert executed == ["say", "click", "say", "done"]
    assert rc == 0


def test_mic_is_open_only_between_the_two_enters(tmp_path: Path):
    rc, log = loop(tmp_path, inputs=["", "", "q"])
    kinds = [e[0] for e in log]
    start, stop = kinds.index("record_start"), kinds.index("record_stop")
    # the second Enter is the only thing while the mic is open
    assert kinds[start : stop + 1] == ["record_start", "enter", "record_stop"]
    assert kinds.index("stt") > stop
    assert kinds.index("brain") > stop
    assert kinds.count("record_start") == 1
    assert rc == 0


def test_no_recording_when_the_user_quits_immediately(tmp_path: Path):
    rc, log = loop(tmp_path, inputs=["q"])
    assert rc == 0
    assert not [e for e in log if e[0].startswith("record")]


def test_empty_transcript_skips_the_brain(tmp_path: Path):
    rc, log = loop(tmp_path, inputs=["", "", "q"], transcribe=lambda wav: "")
    assert rc == 0
    assert not [e for e in log if e[0] in ("brain", "tts")]


def test_quick_double_enter_with_no_audio_is_skipped(tmp_path: Path):
    log: list = []
    rc, _ = loop(
        tmp_path,
        inputs=["", "", "q"],
        log=log,
        recorder=FakeRecorder(log, write=False),
    )
    assert rc == 0
    assert not [e for e in log if e[0] in ("stt", "brain")]


def test_recorded_wav_is_deleted_after_transcription(tmp_path: Path):
    kept = []

    def transcribe(wav: Path) -> str:
        kept.append(wav.exists())
        return "hello"

    loop(tmp_path, inputs=["", "", "q"], transcribe=transcribe)
    assert kept == [True]
    assert list(tmp_path.glob("*.wav")) == []


def test_ctrl_c_while_recording_stops_the_mic(tmp_path: Path):
    rc, log = loop(tmp_path, inputs=["", KeyboardInterrupt()])
    assert rc == 0
    kinds = [e[0] for e in log]
    assert kinds[-1] == "record_stop"
    assert "stt" not in kinds


def test_ctrl_c_during_the_brain_closes_the_turn(tmp_path: Path):
    def chat(messages):
        raise KeyboardInterrupt

    rc, log = loop(tmp_path, inputs=["", "", "q"], chat=chat)
    assert rc == 0
    kinds = [e[0] for e in log]
    assert "record_stop" in kinds


class FakeProc:
    def __init__(self, cmd):
        self.cmd = cmd
        self.signals = []
        self.waited = []

    def send_signal(self, sig):
        self.signals.append(sig)

    def wait(self, timeout=None):
        self.waited.append(timeout)
        return 1


def test_recorder_runs_pw_record_between_start_and_stop(tmp_path: Path, monkeypatch):
    procs = []

    def fake_popen(cmd, **kwargs):
        proc = FakeProc(cmd)
        procs.append(proc)
        return proc

    monkeypatch.setattr(voice.subprocess, "Popen", fake_popen)
    rec = voice.Recorder()
    wav = tmp_path / "turn.wav"
    rec.start(wav)
    assert rec.recording
    assert procs[0].cmd == [
        "pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", str(wav),
    ]
    rec.stop()
    assert not rec.recording
    assert procs[0].signals == [signal.SIGINT]
    assert procs[0].waited == [5]


def test_recorder_stop_without_start_is_a_noop():
    assert voice.Recorder().stop() is None


class FakeFallback:
    def __init__(self, result=True):
        self.calls = []
        self.result = result

    def speak(self, text):
        self.calls.append(text)
        return self.result


def _tts_with_edge(monkeypatch, *, mp3=b"mp3-bytes", error=None):
    fake = FakeFallback()
    tts = voice.TTS(fallback=fake)
    played = []

    async def synth(text):
        if error:
            raise error
        return mp3

    tts._synthesize = synth
    monkeypatch.setattr(voice.subprocess, "run", lambda cmd, **kw: played.append(cmd))
    return tts, fake, played


def test_edge_failure_falls_back_to_piper(monkeypatch):
    tts, fake, played = _tts_with_edge(monkeypatch, error=RuntimeError("offline"))
    tts.speak("hello there")
    assert fake.calls == ["hello there"]
    assert played == []  # Edge audio never reached the player


def test_edge_empty_audio_falls_back_to_piper(monkeypatch):
    tts, fake, played = _tts_with_edge(monkeypatch, mp3=b"")
    tts.speak("hello there")
    assert fake.calls == ["hello there"]


def test_edge_success_never_touches_the_fallback(monkeypatch):
    tts, fake, played = _tts_with_edge(monkeypatch)
    tts.speak("hello there")
    assert fake.calls == []
    assert len(played) == 1 and played[0][0] == "pw-play"


def test_default_fallback_is_constructed_lazily_only_on_edge_failure(monkeypatch):
    loaded = []
    monkeypatch.setattr(voice.PiperFallback, "_load", lambda self: loaded.append(1))
    spoken_by = []

    def fake_speak(self, text):
        spoken_by.append(self)
        return True

    monkeypatch.setattr(voice.PiperFallback, "speak", fake_speak)
    tts = voice.TTS()
    assert tts._fallback is None  # nothing constructed/loaded up front

    async def boom(text):
        raise RuntimeError("timeout")

    tts._synthesize = boom
    tts.speak("hello")
    assert len(spoken_by) == 1 and isinstance(spoken_by[0], voice.PiperFallback)
    assert loaded == []  # speak was stubbed; the real model load stays lazy


def test_piper_fallback_loads_lazily_and_plays_a_wav(tmp_path: Path, monkeypatch):
    loads = []

    class FakeVoiceModel:
        def synthesize_wav(self, text, wf):
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            assert text == "hello piper"
            wf.writeframes(b"\x00\x00" * 8)

    fake_piper = types.ModuleType("piper")

    class FakePiperVoice:
        @staticmethod
        def load(model):
            loads.append(model)
            return FakeVoiceModel()

    fake_piper.PiperVoice = FakePiperVoice
    monkeypatch.setitem(sys.modules, "piper", fake_piper)
    played = []
    monkeypatch.setattr(voice.subprocess, "run", lambda cmd, **kw: played.append(cmd))

    fb = voice.PiperFallback(model=tmp_path / "model.onnx")
    assert loads == []  # constructing the fallback does not load the model
    assert fb.speak("hello piper") is True
    assert loads == [str(tmp_path / "model.onnx")]
    assert len(played) == 1 and played[0][1].endswith(".wav")


FIXTURE = Path.home() / "projects" / "ai-stack" / "speech" / "artifacts" / "edge_test_16k.wav"
PARAKEET_WAV = voice.STT_MODEL_DIR / "test_wavs" / "0.wav"


@pytest.mark.skipif(
    not (voice.STT_MODEL_DIR / "encoder.int8.onnx").exists()
    or importlib.util.find_spec("sherpa_onnx") is None,
    reason="Parakeet model or sherpa-onnx ([voice] extra) not installed",
)
def test_parakeet_transcribes_a_real_wav(tmp_path: Path):
    wav = PARAKEET_WAV if PARAKEET_WAV.exists() else FIXTURE
    if not wav.exists():
        pytest.skip("no test wav available")
    stt = voice.STT()
    assert stt.transcribe(wav)
    empty = tmp_path / "empty.wav"
    with wave.open(str(empty), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
    assert stt.transcribe(empty) == ""
