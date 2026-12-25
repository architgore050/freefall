from freefall import live
from freefall.commands import Command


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
    assert desk.calls == [("click", 2560, 1600)]


def test_type_and_press_pass_through():
    desk = FakeDesktop()
    executor = live.Live(desk, (2560, 1600))
    executor.run(Command(verb="type", line='type "2+2"', args={"text": "2+2"}))
    executor.run(Command(verb="press", line="press return", args={"text": "return"}))
    assert desk.calls == [("type", "2+2"), ("key", "return")]


def test_wait_sleeps_the_requested_seconds_and_touches_nothing(monkeypatch):
    slept = []
    monkeypatch.setattr(live.time, "sleep", lambda s: slept.append(s))
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(
        Command(verb="wait", line="wait 7", args={"seconds": 7})
    )
    assert slept == [7]  # fake sleep: the test itself never waits
    assert desk.calls == []
    assert obs == "waited 7s"


def test_errored_command_is_not_executed():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(Command(verb="click", line="click a b", error="bad"))
    assert desk.calls == []
    assert "not executed" in obs
