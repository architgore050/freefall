"""Thresholded frame diff for no-progress detection (HI-10/HI-11 slice).

Separate from observe.py so the brain does not gain observe's dbus
dependency for a pure pixel computation.
"""

from __future__ import annotations

from pathlib import Path

try:  # Pillow is declared in pyproject; missing it degrades to byte compare.
    from PIL import Image
except ImportError:  # pragma: no cover - exercised only without Pillow
    Image = None  # type: ignore[assignment]

# Downscale ~1/16 linearly (BOX average), a cell is "changed" if any RGB
# channel differs by >16/255, and a frame pair is "unchanged" if the
# changed fraction is <= FRAME_UNCHANGED_THRESHOLD.
# Assumed MD-24 (epsilon is the real decision per Audit A; not user-asked):
# 0.005 splits the measured corpus with margin on both sides - run
# 20261226T013832 static pairs f0005/6 differ by 18 full-res px and score
# 0.0000 here, the settle-in pair f0003->f0004 scores 0.0009, and real
# post-action changes score >= 0.126. Exact PNG-byte hashing is dead code
# on the Screenshot portal (0 byte-identical consecutive pairs in corpus).
FRAME_DOWNSCALE = 16
FRAME_CHANNEL_TOLERANCE = 16
FRAME_UNCHANGED_THRESHOLD = 0.005

# (width, height, downscaled RGB bytes) of one captured frame.
FrameFingerprint = tuple[int, int, bytes]


def frame_fingerprint(png: Path) -> FrameFingerprint | None:
    """Downscaled RGB fingerprint of a PNG, or None if undecodable.

    None (no Pillow, or bytes that are not a decodable image - test fakes)
    tells the caller to fall back to byte comparison instead of crashing.
    """
    if Image is None:
        return None
    try:
        with Image.open(png) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            small = rgb.resize(
                (max(1, w // FRAME_DOWNSCALE), max(1, h // FRAME_DOWNSCALE)),
                Image.BOX,
            )
            return small.size[0], small.size[1], small.tobytes()
    except Exception:
        return None


def content_gradient(png: Path) -> float | None:
    """Mean absolute neighbour difference of the grayscale frame resized to
    320x200 - a cheap loaded-vs-loading signal (REPEAT-EXP-2 Round 2):
    skeleton/spinner frames are large flat areas (low gradient), settled
    content pages are text/image-dense (higher). Measured 2026-12-26:
    original desktop run skeleton 2.09 / spinner 1.19 / loaded >= 2.94;
    VM guest frames skeleton 4.39 / spinner 4.08 / loaded >= 4.62 (Chrome
    UI inflates the VM scale). None if undecodable."""
    if Image is None:
        return None
    try:
        with Image.open(png) as im:
            small = im.convert("L").resize((320, 200))
            w, h = small.size
            px = small.tobytes()
    except Exception:
        return None
    total = 0
    n = 0
    for y in range(h):
        row = y * w
        for x in range(w - 1):
            total += abs(px[row + x] - px[row + x + 1])
            n += 1
    for y in range(h - 1):
        row = y * w
        for x in range(w):
            total += abs(px[row + x] - px[row + w + x])
            n += 1
    return total / n if n else None


def frame_change_fraction(
    a: FrameFingerprint | None, b: FrameFingerprint | None
) -> float | None:
    """Fraction of downscaled cells changed between two fingerprints.

    A cell counts as changed when any channel differs by more than
    FRAME_CHANNEL_TOLERANCE. None when either side is missing or the
    downscaled sizes disagree (not comparable).
    """
    if a is None or b is None or a[0] != b[0] or a[1] != b[1]:
        return None
    wa, ha, pa = a
    _wb, _hb, pb = b
    cells = wa * ha
    if cells == 0 or len(pa) != len(pb):
        return None
    changed = 0
    for i in range(0, len(pa), 3):
        if (
            abs(pa[i] - pb[i]) > FRAME_CHANNEL_TOLERANCE
            or abs(pa[i + 1] - pb[i + 1]) > FRAME_CHANNEL_TOLERANCE
            or abs(pa[i + 2] - pb[i + 2]) > FRAME_CHANNEL_TOLERANCE
        ):
            changed += 1
    return changed / cells
