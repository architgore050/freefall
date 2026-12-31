"""Model I/O log: the exact request and response of every model call.

One directory per run (``<root>/<run-id>/``, run-id = run start
``YYYYmmddTHHMMSS``) holding ``requests.jsonl`` and the image assets it
references. Image content parts are never inlined in the log: they become
``{"type": "image_path", "path": ...}`` and the PNG bytes are saved at that
path. Root defaults to ``~/projects/ai-stack/logs/model-io``; ``FREEFALL_MODEL_LOG_DIR``
relocates it.

The full request and the full response are kept - nothing is summarized and no
field is dropped.
"""

from __future__ import annotations

import base64
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOT = Path.home() / "projects" / "ai-stack" / "logs" / "model-io"


def _now() -> datetime:
    """The current local time."""
    return datetime.now(timezone.utc).astimezone()


class ModelLog:
    """One run's ``requests.jsonl`` plus the image assets it references.

    HI-20: the run directory is created lazily (first write or explicit
    ``session_start``), never at construction - an untouched run leaves no
    empty directory behind to puzzle over.
    """

    def __init__(self, root: Path | None = None, run_id: str | None = None):
        if root is None:
            root = Path(os.environ.get("FREEFALL_MODEL_LOG_DIR", DEFAULT_ROOT))
        self.run_id = run_id or time.strftime("%Y%m%dT%H%M%S")
        self.dir = Path(root) / self.run_id
        self.path = self.dir / "requests.jsonl"
        self.session_path = self.dir / "session.jsonl"
        self._assets: dict[str, str] = {}
        self._counts: dict[str, int] = {}
        self._captures: dict[str, datetime] = {}
        self._session_started = False

    def _ensure_dir(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)

    def session_start(self, **info) -> None:
        """Write the one-line session-start record (HI-20), once per instance.

        Goes to ``session.jsonl`` so ``requests.jsonl`` keeps its exact
        per-call shape. Callers pass traceability fields (task hash, mode,
        model, budgets, thinking); values are stored verbatim.
        """
        if self._session_started:
            return
        self._session_started = True
        self._ensure_dir()
        entry = {
            "kind": "session_start",
            "ts": _now().isoformat(timespec="seconds"),
            "run_id": self.run_id,
            **info,
        }
        with self.session_path.open("a") as fh:
            os.chmod(self.session_path, 0o600)
            fh.write(json.dumps(entry) + "\n")

    def note_capture(self, png: Path, at: datetime | None = None) -> None:
        """Record when an image was received from the capture call.

        The asset filename and the request ``ts`` of an entry carrying this
        image then use that capture time instead of the log-write time.
        """
        payload = base64.b64encode(Path(png).read_bytes()).decode("ascii")
        self._captures[payload] = at or _now()

    def _capture_time(self, url: str) -> datetime:
        """The image's capture time, or now when it was not noted."""
        payload = url.split(",", 1)[1] if "," in url else url
        return self._captures.get(payload) or _now()

    def _asset(self, url: str, *, kind: str = "img", suffix: str = "png") -> str:
        """Save one media data URL once; return its file path."""
        if url in self._assets:
            return self._assets[url]
        self._ensure_dir()
        stamp = self._capture_time(url).strftime("%Y%m%dT%H%M%S")
        n = self._counts.get(stamp, 0) + 1
        self._counts[stamp] = n
        path = self.dir / f"{kind}-{stamp}-{n}.{suffix}"
        payload = url.split(",", 1)[1] if "," in url else url
        path.write_bytes(base64.b64decode(payload))
        os.chmod(path, 0o600)
        self._assets[url] = str(path)
        return str(path)

    def _message(self, message: dict, captured: list[datetime]) -> dict:
        content = message.get("content")
        if not isinstance(content, list):
            return message
        parts = []
        for part in content:
            if part.get("type") == "image_url":
                url = part["image_url"]["url"]
                captured.append(self._capture_time(url))
                parts.append({"type": "image_path", "path": self._asset(url)})
            elif part.get("type") == "video_url" and isinstance(part.get("video_url"), dict):
                # --video-frames: never inline the mp4 either; save it once
                # as vid-<stamp>-<n>.mp4 and keep the sampling options.
                url = part["video_url"]["url"]
                captured.append(self._capture_time(url))
                logged = {"type": "video_path", "path": self._asset(url, kind="vid", suffix="mp4")}
                for opt in ("fps", "max_frames"):
                    if opt in part["video_url"]:
                        logged[opt] = part["video_url"][opt]
                parts.append(logged)
            else:
                parts.append(part)
        return {**message, "content": parts}

    def write(self, turn: int, request: dict, response: dict, note: str | None = None) -> None:
        """Append one model call: the request as sent, the response as received.

        ``note`` (optional) is stored verbatim on the entry - used for
        per-call harness annotations such as a provider fit-cap binding,
        so the capped ``max_tokens`` in the request is never unexplained.
        """
        captured: list[datetime] = []
        messages = [self._message(m, captured) for m in request.get("messages", [])]
        entry = {
            "turn": turn,
            # the newest image in the request anchors the entry in time
            "ts": (max(captured) if captured else _now()).isoformat(timespec="seconds"),
            "request": {**request, "messages": messages},
            "response": response,
            **({"note": note} if note else {}),
        }
        self._ensure_dir()
        with self.path.open("a") as fh:
            os.chmod(self.path, 0o600)
            fh.write(json.dumps(entry) + "\n")
