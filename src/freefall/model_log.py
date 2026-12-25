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
    """One run's ``requests.jsonl`` plus the image assets it references."""

    def __init__(self, root: Path | None = None, run_id: str | None = None):
        if root is None:
            root = Path(os.environ.get("FREEFALL_MODEL_LOG_DIR", DEFAULT_ROOT))
        self.run_id = run_id or time.strftime("%Y%m%dT%H%M%S")
        self.dir = Path(root) / self.run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)
        self.path = self.dir / "requests.jsonl"
        self._assets: dict[str, str] = {}
        self._counts: dict[str, int] = {}
        self._captures: dict[str, datetime] = {}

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

    def _asset(self, url: str) -> str:
        """Save one image data URL once; return its file path."""
        if url in self._assets:
            return self._assets[url]
        stamp = self._capture_time(url).strftime("%Y%m%dT%H%M%S")
        n = self._counts.get(stamp, 0) + 1
        self._counts[stamp] = n
        path = self.dir / f"img-{stamp}-{n}.png"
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
            else:
                parts.append(part)
        return {**message, "content": parts}

    def write(self, turn: int, request: dict, response: dict) -> None:
        """Append one model call: the request as sent, the response as received."""
        captured: list[datetime] = []
        messages = [self._message(m, captured) for m in request.get("messages", [])]
        entry = {
            "turn": turn,
            # the newest image in the request anchors the entry in time
            "ts": (max(captured) if captured else _now()).isoformat(timespec="seconds"),
            "request": {**request, "messages": messages},
            "response": response,
        }
        with self.path.open("a") as fh:
            os.chmod(self.path, 0o600)
            fh.write(json.dumps(entry) + "\n")
