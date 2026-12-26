import subprocess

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

    def scroll(self, axis, delta):
        self.calls.append(("scroll", axis, delta))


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


def test_scroll_down_posts_positive_vertical_axis():
    desk = FakeDesktop()
    obs = live.Live(desk, (2560, 1600)).run(
        Command(verb="scroll", line="scroll down 3", args={"direction": "down", "ticks": 3})
    )
    # 8 portal units/tick (calibrated ~=100px/tick on this screen).
    assert desk.calls == [("scroll", 0, 24.0)]
    assert "scrolled down 3" in obs and "[posted]" in obs


def test_scroll_up_and_right_signs():
    desk = FakeDesktop()
    ex = live.Live(desk, (2560, 1600))
    ex.run(Command(verb="scroll", line="scroll up 2", args={"direction": "up", "ticks": 2}))
    ex.run(Command(verb="scroll", line="scroll right 1", args={"direction": "right", "ticks": 1}))
    assert desk.calls == [("scroll", 0, -16.0), ("scroll", 1, 8.0)]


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


# --- HI-05 app-name resolution for `open` ---


def _entry(apps_dir, filename, name, exec_line, extra=""):
    apps_dir.mkdir(parents=True, exist_ok=True)
    (apps_dir / filename).write_text(
        f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_line}\nTerminal=false\n{extra}"
    )


def _opener(tmp_path, monkeypatch, gtk_rc=0):
    """Live executor over a fake applications dir; launches are recorded."""
    calls = {"run": [], "popen": []}

    def fake_run(argv, **kw):
        calls["run"].append(list(argv))
        return subprocess.CompletedProcess(argv, gtk_rc, stdout="", stderr="boom" if gtk_rc else "")

    def fake_popen(argv, **kw):
        calls["popen"].append(list(argv))
        return object()

    monkeypatch.setattr(live.subprocess, "run", fake_run)
    monkeypatch.setattr(live.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(live.shutil, "which", lambda name, **kw: None)
    apps = tmp_path / "applications"
    apps.mkdir()
    executor = live.Live(FakeDesktop(), (2560, 1600), open_wait_s=0, desktop_dirs=(apps,))
    return executor, apps, calls


def _open(executor, text):
    return executor.run(Command(verb="open", line=f"open {text}", args={"text": text}))


def test_open_exact_desktop_id_case_insensitive_reports_resolved_id(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    obs = _open(executor, "BRAVE-BROWSER.desktop")
    assert calls["run"] == [["gtk-launch", "brave-browser"]]
    assert calls["popen"] == []
    assert obs == "opened NEW window Brave Web Browser (brave-browser) [posted]"


def test_open_by_display_name_resolves_desktop_entry(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "org.gnome.Calculator.desktop", "Calculator", "gnome-calculator")
    obs = _open(executor, "Calculator")
    assert calls["run"] == [["gtk-launch", "org.gnome.Calculator"]]
    assert obs == "opened NEW window Calculator (org.gnome.Calculator) [posted]"


def test_open_by_exec_basename_resolves_desktop_entry(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "org.gnome.Calculator.desktop", "Calculator", "gnome-calculator")
    obs = _open(executor, "gnome-calculator")
    assert calls["run"] == [["gtk-launch", "org.gnome.Calculator"]]


def test_open_known_alias_resolves(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    _entry(apps, "org.gnome.Calculator.desktop", "Calculator", "gnome-calculator")
    assert _open(executor, "brave") == "opened NEW window Brave Web Browser (brave-browser) [posted]"
    assert _open(executor, "calculator") == "opened NEW window Calculator (org.gnome.Calculator) [posted]"
    assert calls["run"] == [["gtk-launch", "brave-browser"], ["gtk-launch", "org.gnome.Calculator"]]
    assert calls["popen"] == []


def test_open_path_binary_fallback(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    monkeypatch.setattr(live.shutil, "which", lambda name, **kw: "/usr/bin/mytool" if name == "mytool" else None)
    obs = _open(executor, "mytool")
    assert calls["popen"] == [["/usr/bin/mytool"]]
    assert calls["run"] == []
    assert obs == "opened NEW window mytool (/usr/bin/mytool) [posted]"


def test_open_path_binary_lowercase_retry(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    monkeypatch.setattr(live.shutil, "which", lambda name, **kw: "/usr/bin/mytool" if name == "mytool" else None)
    _open(executor, "MyTool")
    assert calls["popen"] == [["/usr/bin/mytool"]]


def test_open_fuzzy_match_is_suggested_not_launched(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    obs = _open(executor, "bravee")
    assert calls["run"] == [] and calls["popen"] == []
    assert obs.startswith("cannot open 'bravee'")
    assert "near matches: brave-browser (Brave Web Browser)" in obs
    assert "open brave-browser" in obs


def test_open_unknown_app_errors_without_launch_or_suggestions(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    obs = _open(executor, "zzzqqq")
    assert calls["run"] == [] and calls["popen"] == []
    assert obs == "cannot open 'zzzqqq': not on PATH and no matching desktop entry [error: not-found]"


def test_open_gtk_launch_failure_reports_resolved_id(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch, gtk_rc=1)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    obs = _open(executor, "brave-browser")
    assert obs.startswith("cannot open 'brave-browser'")
    assert "'brave-browser' failed to launch (boom)" in obs


def test_nodisplay_entries_are_neither_resolved_nor_suggested(tmp_path, monkeypatch):
    executor, apps, calls = _opener(tmp_path, monkeypatch)
    _entry(apps, "brave-browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U")
    _entry(apps, "com.brave.Browser.desktop", "Brave Web Browser", "/usr/bin/brave-browser-stable %U", "NoDisplay=true\n")
    assert [e.id for e in live.load_desktop_entries((apps,))] == ["brave-browser"]
    obs = _open(executor, "Brave Web Browser")
    assert calls["run"] == [["gtk-launch", "brave-browser"]]


def test_fuzzy_match_never_auto_resolves():
    entries = [live.DesktopEntry(id="brave-browser", name="Brave Web Browser", exec_name="brave-browser-stable")]
    assert live.resolve_desktop_entry("bravee", entries) is None
    assert [e.id for e in live.near_matches("bravee", entries)] == ["brave-browser"]


def test_alias_without_installed_entry_does_not_resolve():
    assert live.resolve_desktop_entry("brave", []) is None


def test_near_matches_are_capped_at_five():
    entries = [live.DesktopEntry(id=f"app{i}", name=f"App {i}", exec_name=None) for i in range(8)]
    assert len(live.near_matches("app", entries)) == live.NEAR_MATCH_LIMIT == 5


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
