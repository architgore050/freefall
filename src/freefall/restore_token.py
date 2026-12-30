"""Portal restore-token persistence (audit F7 deferred item, HI-12/MD-26/27).

A restore token is the portal's sanctioned "remember this approval" handle:
the user grants consent once in the GNOME dialog, the portal returns a
single-use ``restore_token`` at ``Start``, and presenting it (with
``persist_mode=2``) on the next session lets the backend restore the grant
without asking again. It never bypasses consent - if the token is missing,
expired or revoked the portal simply prompts normally.

Tokens are credential-equivalent standing consent, so they live in one JSON
file under ``~/projects/ai-stack/state/`` (mode 0600, directory 0700;
``FREEFALL_RESTORE_TOKEN_PATH`` overrides the location), written
atomically, and are never logged.

Keys are per portal and must stay separate: a RemoteDesktop token is
single-use, so presenting the same value to the Screenshot portal (or vice
versa) would burn it. The combined RemoteDesktop+ScreenCast session in
``desktop.py`` persists exclusively through RemoteDesktop (upstream
"Session persistence" note); ScreenCast ``SelectSources`` gets no token.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ENV_VAR = "FREEFALL_RESTORE_TOKEN_PATH"

KEY_REMOTE_DESKTOP = "remotedesktop"
KEY_SCREENSHOT = "screenshot"


def default_path() -> Path:
    override = os.environ.get(ENV_VAR)
    if override:
        return Path(override).expanduser()
    return Path.home() / "projects" / "ai-stack" / "state" / "portal-restore-token.json"


class RestoreTokenStore:
    """JSON file of portal restore tokens, one string per portal key."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else default_path()

    def _read(self) -> dict:
        """Stored mapping; a missing/corrupt/non-object file reads as empty."""
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def load(self, key: str) -> str | None:
        """The stored token for ``key``, or None (absent, corrupt, mistyped)."""
        value = self._read().get(key)
        return value if isinstance(value, str) and value else None

    def save(self, key: str, token: str) -> None:
        """Store ``token`` under ``key`` (rotation: newest token wins)."""
        if not token:
            return
        data = self._read()
        data[key] = token
        self._write(data)

    def clear(self, key: str | None = None) -> None:
        """Forget one key (or the whole file when ``key`` is None)."""
        if key is None:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            return
        data = self._read()
        data.pop(key, None)
        self._write(data)

    def _write(self, data: dict) -> None:
        parent = self.path.parent
        parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(parent, 0o700)
        except OSError:
            pass  # permissions are best-effort on exotic filesystems
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", dir=parent)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(data, fh)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
