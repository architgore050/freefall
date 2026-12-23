"""Model I/O log: the exact request and response of every model call.

One directory per run (``<root>/<run-id>/``, run-id = run start
``YYYYmmddTHHMMSS``) holding ``requests.jsonl`` and the image assets it
references. Image content parts are never inlined in the log: they become
``{"type": "image_path", "path": ...}`` and the PNG bytes are saved at that
path. Root defaults to ``~/ai-stack/logs/model-io``; ``FREEFALL_MODEL_LOG_DIR``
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

DEFAULT_ROOT = Path.home() / "ai-stack" / "logs" / "model-io"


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

    def _asset(self, url: str) -> str:
        """Save one image data URL once; return its file path."""
        if url in self._assets:
            return self._assets[url]
        stamp = time.strftime("%Y%m%dT%H%M%S")
        n = self._counts.get(stamp, 0) + 1
        self._counts[stamp] = n
        path = self.dir / f"img-{stamp}-{n}.png"
        payload = url.split(",", 1)[1] if "," in url else url
        path.write_bytes(base64.b64decode(payload))
        os.chmod(path, 0o600)
        self._assets[url] = str(path)
        return str(path)

    def _message(self, message: dict) -> dict:
        content = message.get("content")
        if not isinstance(content, list):
            return message
        parts = []
        for part in content:
            if part.get("type") == "image_url":
                parts.append({"type": "image_path", "path": self._asset(part["image_url"]["url"])})
            else:
                parts.append(part)
        return {**message, "content": parts}

    def write(self, turn: int, request: dict, response: dict) -> None:
        """Append one model call: the request as sent, the response as received."""
        entry = {
            "turn": turn,
            "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "request": {
                **request,
                "messages": [self._message(m) for m in request.get("messages", [])],
            },
            "response": response,
        }
        with self.path.open("a") as fh:
            os.chmod(self.path, 0o600)
            fh.write(json.dumps(entry) + "\n")
