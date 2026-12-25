"""Live-grammar grounding accounting (HI-17, CPU slice).

Bench strict scoring accepts only whole-reply JSON ``{"x":…, "y":…}``; the
live Freefall parser accepts only ``click X Y`` lines. Neither accepts the
other's output, so no bench percentage is an executable click rate. This
module adds the third, explicitly named accounting on stored replies: a
reply is *live-parseable* iff the shipped live parser (``commands.parse``)
accepts it as a valid ``click`` - i.e. exactly what ``brain.run`` would
execute. Strict stays the headline everywhere (MD-39); live-grammar is
provenance, never merged into it.

Definition, fixed before coding (Audit A): ``commands.parse`` handles
fences and multi-line replies the way the brain does. Of the ok ``click``
commands in a reply, the FIRST is the executed point (brain executes every
ok command in order; the first click is the model's first action). Coords
must be in the 0-1000 grid (MD-28 hard-error policy, HI-13); out-of-range
is not live-parseable even though today's parser alone would accept it.
Bench JSON replies are never live-parseable here.

GPU/live-prompt ScreenSpot variant: out of scope (killed unless F revived).
"""

from __future__ import annotations

from .commands import parse


def parse_live_click(text: str) -> tuple[int, int] | None:
    """The first live-executable ``click X Y`` point in ``text``, or None."""
    if not text:
        return None
    for cmd in parse(text):
        if cmd.ok and cmd.verb == "click":
            x, y = cmd.args["x"], cmd.args["y"]
            if 0 <= x <= 1000 and 0 <= y <= 1000:
                return (x, y)
            # Out-of-range click: HI-13 makes it a hard error, so the brain
            # would skip it - keep looking for the first valid click.
    return None


def live_grammar_hit(
    text: str,
    bbox: tuple[int, int, int, int],
    image_size: tuple[int, int] | None = None,
) -> bool:
    """True iff the live-click point lands in ``bbox``.

    ``bbox`` is in native pixels when ``image_size`` is given (bench records
    carry pixel bboxes + image_size), else in 0-1000 grid coordinates.
    """
    point = parse_live_click(text)
    if point is None:
        return False
    if image_size:
        w, h = image_size
        point = (round(point[0] / 1000.0 * w), round(point[1] / 1000.0 * h))
    x1, y1, x2, y2 = bbox
    return x1 <= point[0] <= x2 and y1 <= point[1] <= y2


def rescore_records(records: list[dict]) -> dict:
    """HI-17 CPU re-score of stored bench records (``raw``/``bbox``/
    ``image_size``/``status`` dicts, as written by engines/bench).

    Request-error records count in ``n`` but can never be live-parseable.
    Returns counts plus ``accuracy_live_grammar``; strict/lenient columns
    already on the records stay the headline/provenance (MD-39).
    """
    parseable = 0
    hits = 0
    for r in records:
        if r.get("status") == "request_error":
            continue
        raw = r.get("raw") or ""
        if parse_live_click(raw) is None:
            continue
        parseable += 1
        size = tuple(r["image_size"]) if r.get("image_size") else None
        if live_grammar_hit(raw, tuple(r["bbox"]), size):
            hits += 1
    n = len(records)
    return {
        "n": n,
        "live_parseable": parseable,
        "live_hits": hits,
        "accuracy_live_grammar": hits / n if n else 0.0,
    }
