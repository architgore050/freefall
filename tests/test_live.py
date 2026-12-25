from freefall import live
from freefall.commands import Command, parse


class FakeDesktop:
    def __init__(self):
        self.calls = []

    def click(self, x, y):
        self.calls.append(("click", x, y))

    def type_text(self, text):
        self.calls.append(("type", text))

    def key(self, chord):
        self.calls.append(("key", chord))


def test_click_converts_the_grid_to_true_screen_pixels():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(Command(verb="click", line="click 500 500", args={"x": 500, "y": 500}))
    assert desk.calls == [("click", 1280, 800)]
    assert "1280 800" in obs


def test_never_assumes_1280x800():
    desk = FakeDesktop()
    live.Live(desk, (2560, 1600)).run(Command(verb="click", line="click 1000 1000", args={"x": 1000, "y": 1000}))
    # HI-13(a): grid 1000 is in range but clamps to the edge pixel, not w/h.
    assert desk.calls == [("click", 2559, 1599)]


def test_type_and_press_pass_through():
    desk = FakeDesktop()
    executor = live.Live(desk, (2560, 1600))
    executor.run(Command(verb="type", line='type "2+2"', args={"text": "2+2"}))
    executor.run(Command(verb="press", line="press return", args={"text": "return"}))
    assert desk.calls == [("type", "2+2"), ("key", "return")]


def test_errored_command_is_not_executed():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(Command(verb="click", line="click a b", error="bad"))
    assert desk.calls == []
    assert "not executed" in obs


def test_out_of_range_click_is_not_executed_and_carries_its_error_kind():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(parse("click 1001 5")[0])
    assert desk.calls == []
    assert "[error: out-of-range]" in obs


def test_successful_click_is_posted_not_ok():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(parse("click 500 500")[0])
    assert obs.endswith("[posted]") and "[ok]" not in obs


def test_type_of_a_key_name_still_types_and_is_flagged():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(parse('type "return"')[0])
    assert desk.calls == [("type", "return")]  # execute-with-flag (MD-29)
    assert "[warning: looks-like-keyname]" in obs and "[posted]" in obs


def test_click_mapping_canonicalises_on_the_stream_size_and_origin():
    class StreamDesk(FakeDesktop):
        size = (2000, 1000)
        origin = (100, 50)

    desk = StreamDesk()
    # Constructor size is the (divergent) display size; the stream wins.
    live.Live(desk, (999, 999)).run(parse("click 500 1000")[0])
    # stream-relative (1000, 999 clamped) + origin (100, 50)
    assert desk.calls == [("click", 1100, 1049)]
