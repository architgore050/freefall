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
import time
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

# LATENCY-TOOL sub-tier (design §2/§8 note): one record per ``_screenshot``
# call appended here: {"portal_ms", "move_ms", "total_ms", ...} where
# portal_ms is the Screenshot Request round-trip alone and total_ms is
# proxy+request+move inside ``_screenshot``. ``capture_totals_ms`` holds the
# full public ``capture()`` wall per call (connect + screenshot + disconnect
# + event-loop setup). The canonical capture_ms in the latency design is
# the brain-boundary number; these are its diagnostic split, never summed
# with it. Records are appended also on failure (with "error").
capture_records: list[dict] = []
capture_totals_ms: list[float] = []
last_capture_ms: float | None = None


def _elapsed_ms(start_ns: int) -> float:
    return round((time.monotonic_ns() - start_ns) / 1e6, 3)


class CaptureError(RuntimeError):
    """The screenshot was not taken."""


async def _screenshot(conn: PortalConnection, path: Path) -> Path:
    t0 = time.monotonic_ns()
    record: dict = {"portal_ms": None, "move_ms": None}
    try:
        proxy = await conn.proxy(PORTAL, OBJECT)
        iface = proxy.get_interface(SCREENSHOT)
        t_portal = time.monotonic_ns()
        results = await conn.request(
            iface, "screenshot", "", options={"interactive": Variant("b", False)}, timeout_s=SCREENSHOT_TIMEOUT_S
        )
        record["portal_ms"] = _elapsed_ms(t_portal)
        uri = results.get("uri")
        if uri is None:
            raise CaptureError("the screenshot portal answered without a uri")
        saved = Path(unquote(urlparse(str(uri.value if isinstance(uri, Variant) else uri)).path))
        t_move = time.monotonic_ns()
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(saved), path)
        record["move_ms"] = _elapsed_ms(t_move)
        return path
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        record["total_ms"] = _elapsed_ms(t0)
        capture_records.append(record)


def capture(path: Path, on_timing=None) -> Path:
    """Take one full-screen PNG of the current workspace; return its path."""
    global last_capture_ms
    path = Path(path)
    t0 = time.monotonic_ns()

    async def go() -> Path:
        conn = await PortalConnection.connect()
        try:
            return await _screenshot(conn, path)
        finally:
            conn.disconnect()

    try:
        return asyncio.run(go())
    finally:
        last_capture_ms = _elapsed_ms(t0)
        capture_totals_ms.append(last_capture_ms)
        if on_timing is not None:
            record = {
                "total_ms": last_capture_ms,
                "portal_ms": capture_records[-1]["portal_ms"] if capture_records else None,
                "move_ms": capture_records[-1]["move_ms"] if capture_records else None,
                "screenshot_total_ms": capture_records[-1]["total_ms"] if capture_records else None,
            }
            try:
                on_timing(record)
            except Exception:
                pass  # a timing sink must never break capture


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
