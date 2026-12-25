"""Capture the screen through xdg-desktop-portal's Screenshot API.

One full-screen PNG of the current workspace per call, no dialog
(``interactive: false``). The portal saves the file itself and answers with
its URI; it is moved to the caller's path.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from dbus_next import Variant

from .framediff import (  # noqa: F401 - re-exported for the capture path
    FRAME_CHANNEL_TOLERANCE,
    FRAME_DOWNSCALE,
    FRAME_UNCHANGED_THRESHOLD,
    FrameFingerprint,
    frame_change_fraction,
    frame_fingerprint,
)
from .portal import OBJECT, PORTAL, PortalConnection

SCREENSHOT = "org.freedesktop.portal.Screenshot"

# Non-interactive screenshot: nobody is being waited on, so this must not
# inherit the portal's 300 s consent timeout (audit F7) - a dead screenshot
# portal should fail in ~15 s, not hang the brain for five minutes.
SCREENSHOT_TIMEOUT_S = 15.0


class CaptureError(RuntimeError):
    """The screenshot was not taken."""


async def _screenshot(conn: PortalConnection, path: Path) -> Path:
    proxy = await conn.proxy(PORTAL, OBJECT)
    iface = proxy.get_interface(SCREENSHOT)
    results = await conn.request(
        iface, "screenshot", "", options={"interactive": Variant("b", False)}, timeout_s=SCREENSHOT_TIMEOUT_S
    )
    uri = results.get("uri")
    if uri is None:
        raise CaptureError("the screenshot portal answered without a uri")
    saved = Path(unquote(urlparse(str(uri.value if isinstance(uri, Variant) else uri)).path))
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(saved), path)
    return path


def capture(path: Path) -> Path:
    """Take one full-screen PNG of the current workspace; return its path."""
    path = Path(path)

    async def go() -> Path:
        conn = await PortalConnection.connect()
        try:
            return await _screenshot(conn, path)
        finally:
            conn.disconnect()

    return asyncio.run(go())


def screen_size(png: Path) -> tuple[int, int]:
    """Width and height from the PNG header (no decoding of pixels)."""
    data = Path(png).read_bytes()[:24]
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise CaptureError(f"{png} is not a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def display_size() -> tuple[int, int]:
    """Screen size in pixels, from xrandr on the XWayland display."""
    out = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=10)
    match = re.search(r"current (\d+) x (\d+)", out.stdout)
    if match is None:
        raise CaptureError(f"cannot read the screen size from xrandr: {out.stderr.strip()[:200]}")
    return int(match.group(1)), int(match.group(2))
