"""Bare-bones push-to-talk voice: Enter records, Enter stops, STT, brain, TTS.

One turn is one recording from the first Enter to the second. The microphone
is open only between them (the pw-record child); nothing listens in between -
no VAD, no wake word. STT is local Parakeet via sherpa-onnx; TTS is the
keyless Edge neural endpoint played through pw-play, with local Piper as a
fallback loaded only when Edge fails - and it speaks only the brain's
``say``/``done`` texts, never actions.
"""

from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Callable

import numpy as np

from . import brain
from .commands import Command

SPEECH_MODELS = Path.home() / "projects" / "ai-stack" / "speech" / "models"
STT_MODEL_DIR = SPEECH_MODELS / "parakeet-tdt-0.6b-v2-int8"

# Edge TTS timeouts, from the measured bench (evals/speech, 2026-12-24):
# first-audio median 0.84 s, 13/15 <= 1.01 s, worst 8.0 s (cold connect).
# The old stack's <=2.5 s bound fired falsely on exactly that outlier, so:
PIPER_MODEL = SPEECH_MODELS / "piper" / "en_US-lessac-medium.onnx"

EDGE_VOICE = "en-US-AriaNeural"
EDGE_CONNECT_TIMEOUT_S = 10  # bounds a dead network; friendlier than the old 2.5 s (edge-tts wants int seconds)
EDGE_RECEIVE_TIMEOUT_S = 20  # stall guard between streamed chunks (normally ms)

SAMPLE_RATE = 16000


def read_wav(path: Path) -> np.ndarray:
    """Mono float32 at 16 kHz from a 16-bit PCM WAV (downmix / linear resample)."""
    with wave.open(str(path), "rb") as wf:
        if wf.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit PCM WAV is supported")
        channels, rate = wf.getnchannels(), wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != SAMPLE_RATE:
        n = int(round(len(audio) * SAMPLE_RATE / rate))
        audio = np.interp(
            np.linspace(0, len(audio) - 1, n, dtype=np.float64),
            np.arange(len(audio), dtype=np.float64),
            audio,
        ).astype(np.float32)
    return audio


class Recorder:
    """pw-record between two Enters: the mic is open only while a turn records."""

    def __init__(self, rate: int = SAMPLE_RATE):
        self.rate = rate
        self.proc: subprocess.Popen | None = None
        self.wav: Path | None = None

    @property
    def recording(self) -> bool:
        return self.proc is not None

    def start(self, wav: Path) -> None:
        if self.proc is not None:
            raise RuntimeError("already recording")
        wav.parent.mkdir(parents=True, exist_ok=True)
        self.wav = wav
        self.proc = subprocess.Popen(
            [
                "pw-record",
                "--rate",
                str(self.rate),
                "--channels",
                "1",
                "--format",
                "s16",
                str(wav),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self) -> Path | None:
        """Stop cleanly and return the WAV (SIGINT makes pw-record finalize it)."""
        proc, wav = self.proc, self.wav
        if proc is None:
            return None
        self.proc = self.wav = None
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        return wav


class STT:
    """Parakeet TDT 0.6B v2 int8 via sherpa-onnx (local, CPU)."""

    def __init__(self, model_dir: Path = STT_MODEL_DIR, threads: int = 4):
        self.model_dir = Path(model_dir)
        self.threads = threads
        self._recognizer = None

    def _load(self):
        if self._recognizer is None:
            import sherpa_onnx

            d = self.model_dir
            self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=str(d / "encoder.int8.onnx"),
                decoder=str(d / "decoder.int8.onnx"),
                joiner=str(d / "joiner.int8.onnx"),
                tokens=str(d / "tokens.txt"),
                num_threads=self.threads,
                sample_rate=SAMPLE_RATE,
                feature_dim=80,
                decoding_method="greedy_search",
                model_type="nemo_transducer",
                provider="cpu",
            )
        return self._recognizer

    def transcribe(self, wav: Path) -> str:
        audio = read_wav(wav)
        if audio.size == 0:
            return ""
        recognizer = self._load()
        stream = recognizer.create_stream()
        stream.accept_waveform(SAMPLE_RATE, audio)
        recognizer.decode_stream(stream)
        return stream.result.text.strip()


class PiperFallback:
    """Local Piper TTS (en_US-lessac-medium, already on disk): WAV -> pw-play.

    The model loads lazily on the first ``speak`` - this object is only ever
    constructed/used when the primary Edge path has already failed, so a
    healthy Edge session never pays for it. ``speak`` returns True when audio
    was handed to the player; any failure warns and returns False.
    """

    def __init__(self, model: Path = PIPER_MODEL, player: tuple[str, ...] = ("pw-play",)):
        self.model = Path(model)
        self.player = player
        self._voice = None

    def _load(self):
        if self._voice is None:
            from piper import PiperVoice

            self._voice = PiperVoice.load(str(self.model))
        return self._voice

    def synthesize_to(self, text: str, wav_path: Path) -> None:
        with wave.open(str(wav_path), "wb") as wf:
            self._load().synthesize_wav(text, wf)

    def speak(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
            path = Path(fh.name)
        try:
            self.synthesize_to(text, path)
            subprocess.run([*self.player, str(path)], check=False)
            return True
        except Exception as exc:  # missing model/package/player: stay silent
            print(f"freefall voice: Piper fallback failed ({type(exc).__name__}: {exc}); answer shown as text", file=sys.stderr)
            return False
        finally:
            path.unlink(missing_ok=True)


class TTS:
    """Edge neural TTS (keyless) -> MP3 -> pw-play on the local speakers.

    Edge is the primary (and, when it works, only) path. On any failure
    (offline, timeout, endpoint error, empty audio) local Piper speaks
    instead - loaded lazily at that point, never before (audit F8: on
    hostel Wi-Fi "speak worse, locally" beats "not at all"). If Piper also
    fails it warns on stderr and speaks nothing; the text answer is already
    on screen. ``fallback`` may inject a test double: a callable
    ``text -> bool`` or an object with ``speak(text) -> bool``.
    """

    def __init__(self, voice_name: str = EDGE_VOICE, player: tuple[str, ...] = ("pw-play",), fallback=None):
        self.voice_name = voice_name
        self.player = player
        self._fallback = fallback

    async def _synthesize(self, text: str) -> bytes:
        import edge_tts

        comm = edge_tts.Communicate(
            text,
            self.voice_name,
            connect_timeout=EDGE_CONNECT_TIMEOUT_S,
            receive_timeout=EDGE_RECEIVE_TIMEOUT_S,
        )
        buf = bytearray()
        async for item in comm.stream():
            if item.get("type") == "audio" and item.get("data"):
                buf.extend(item["data"])
        return bytes(buf)

    def _speak_fallback(self, text: str) -> bool:
        fallback = self._fallback
        if fallback is None:
            fallback = self._fallback = PiperFallback(player=self.player)
        try:
            if callable(fallback) and not hasattr(fallback, "speak"):
                return bool(fallback(text))
            return bool(fallback.speak(text))
        except Exception as exc:
            print(f"freefall voice: Piper fallback failed ({type(exc).__name__}: {exc}); answer shown as text", file=sys.stderr)
            return False

    def speak(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        mp3 = b""
        failure = None
        try:
            mp3 = asyncio.run(self._synthesize(text))
        except Exception as exc:  # offline / timeout / endpoint error
            failure = f"{type(exc).__name__}: {exc}"
        if not mp3:
            if failure:
                print(f"freefall voice: Edge TTS failed ({failure}); trying local Piper", file=sys.stderr)
            else:
                print("freefall voice: Edge TTS returned no audio; trying local Piper", file=sys.stderr)
            if not self._speak_fallback(text):
                print("freefall voice: answer shown as text", file=sys.stderr)
            return
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as fh:
            path = Path(fh.name)
            fh.write(mp3)
        try:
            subprocess.run([*self.player, str(path)], check=False)
        finally:
            path.unlink(missing_ok=True)


def voice_loop(
    *,
    ask: Callable[[str], str],
    recorder: Recorder,
    transcribe: Callable[[Path], str],
    speak: Callable[[str], None],
    chat: Callable[[list[dict]], str],
    execute: Callable[[Command], str],
    capture: Callable[[], Path] | None = None,
    # HI-16: None sentinel - brain.run defaults to on when capture present.
    initial_frame: bool | None = None,
    per_action_frames: bool | None = None,
    live: bool = False,
    answer_allowed: bool = True,
    max_turns: int = 100,
    trace_path: Path | None = None,
    max_wall_time_s: float | None = 600.0,
    compact_threshold_tokens: int = 40_000,
    context_tokens: int = 57_344,
    planned_max_tokens: int = 0,
    token_counter=None,
    model: str = "",
    summarize=None,
    tools_mode: bool = False,
    batch_capture: bool = False,
    video_frames: bool = False,
    short_commands: bool = False,
    screenshot_scale: float = 1.0,
    stuck_rescue: bool = False,
    grid_step: int | None = None,
    wav_dir: Path | None = None,
    print_fn: Callable[[str], None] = print,
) -> int:
    """Push-to-talk loop: one recording per turn, then the brain, then TTS.

    Returns 0 when the user quits with q, EOF or Ctrl-C. The recorded WAV is
    deleted right after transcription - no raw audio is kept.

    ``answer_allowed`` defaults True (assumed MD-35): voice declares itself
    answer-allowed so a spoken Q&A keeps the prose-is-the-answer path;
    rejected known verbs are still errors in the brain, never speech.
    """
    wav_dir = wav_dir or Path(tempfile.gettempdir()) / "freefall-voice"
    n = 0
    while True:
        try:
            line = ask("Press Enter to talk (q to quit): ")
        except (EOFError, KeyboardInterrupt):
            print_fn("")
            return 0
        if line.strip().lower() == "q":
            return 0

        n += 1
        wav = wav_dir / f"turn-{n:04d}.wav"
        recorder.start(wav)
        try:
            ask("Recording - press Enter to stop: ")
        except (EOFError, KeyboardInterrupt):
            print_fn("")
            return 0
        finally:
            recorder.stop()

        if not wav.exists() or wav.stat().st_size == 0:
            print_fn("you: (nothing transcribed)")
            continue
        try:
            text = transcribe(wav)
        finally:
            wav.unlink(missing_ok=True)
        print_fn(f"you: {text}" if text else "you: (nothing transcribed)")
        if not text:
            continue

        def speak_execute(cmd: Command) -> str:
            obs = execute(cmd)
            if cmd.ok and cmd.verb in ("say", "done"):
                speak(cmd.args["text"])
            return obs

        try:
            result = brain.run(
                text,
                chat,
                speak_execute,
                max_turns=max_turns,
                trace_path=trace_path,
                max_wall_time_s=max_wall_time_s,
                compact_threshold_tokens=compact_threshold_tokens,
                context_tokens=context_tokens,
                planned_max_tokens=planned_max_tokens,
                token_counter=token_counter,
                model=model,
                summarize=summarize,
                tools_mode=tools_mode,
                batch_capture=batch_capture,
                video_frames=video_frames,
                short_commands=short_commands,
                screenshot_scale=screenshot_scale,
                stuck_rescue=stuck_rescue,
                grid_step=grid_step,
                capture=capture,
                initial_frame=initial_frame,
                per_action_frames=per_action_frames,
                live=live,
                answer_allowed=answer_allowed,
            )
        except KeyboardInterrupt:
            print_fn("")
            return 0

        for turn in result.turns:
            print_fn(f"--- turn {turn.n}: {len(turn.commands)} command(s)")
        if result.done:
            print_fn(f"done: {result.summary}")
        else:
            print_fn(f"stopped: {result.stopped}" + (f" ({result.summary})" if result.summary else ""))
