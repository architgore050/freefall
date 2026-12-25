from pathlib import Path

from freefall import brain
from freefall.commands import Command
from freefall.dryrun import DryRun


def scripted(replies):
    it = iter(replies)

    def chat(messages):
        reply = next(it)
        assert messages[0]["role"] == "system"
        return reply

    return chat


def recorder():
    seen = []

    def execute(cmd: Command) -> str:
        seen.append(cmd)
        return f"[dry-run] {cmd.line} recorded"

    return seen, execute


def test_done_stops_the_loop(tmp_path: Path):
    replies = ['open calculator\ntype "2+2"\npress return', 'done "calculator shows 4"']
    seen, execute = recorder()
    result = brain.run("compute 2+2", scripted(replies), execute, max_turns=10, trace_path=tmp_path / "t.jsonl")
    assert result.done and result.summary == "calculator shows 4"
    assert result.stopped == "done"
    assert [c.verb for c in seen] == ["open", "type", "press", "done"]
    assert len(result.turns) == 2
    assert (tmp_path / "t.jsonl").read_text().count("\n") >= 4


def test_budget_exhausted(tmp_path: Path):
    seen, execute = recorder()
    # Varying commands so the no-progress breaker (below) does not fire first.
    result = brain.run("loop", scripted(["press return", "press up", "press down"]), execute, max_turns=3, trace_path=tmp_path / "t.jsonl")
    assert not result.done and result.stopped == "budget"
    assert len(result.turns) == 3


def test_no_progress_stops_after_3_identical_command_turns(tmp_path: Path):
    seen, execute = recorder()
    result = brain.run("loop", scripted(["press return"] * 10), execute, max_turns=10, trace_path=tmp_path / "t.jsonl")
    assert not result.done and result.stopped == "no_progress"
    assert "identical" in result.summary
    assert len(result.turns) == 3
    assert '"reason": "no_progress"' in (tmp_path / "t.jsonl").read_text()


def test_no_progress_stops_after_3_unchanged_frames(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)

    def capture():
        png = tmp_path / "same.png"
        png.write_bytes(b"\x89PNG same frame")
        return png

    replies = iter(["click 1 1", "click 2 2", "click 3 3", "click 4 4", "click 5 5"])
    result = brain.run(
        "loop", lambda m: next(replies), lambda cmd: "executed",
        max_turns=10, capture=capture, trace_path=tmp_path / "t.jsonl",
    )
    assert not result.done and result.stopped == "no_progress"
    assert "unchanged screen" in result.summary
    # Turn 1 sets the baseline frame; turns 2-4 are the 3 unchanged ones.
    assert len(result.turns) == 4


def test_wall_clock_cap_stops_before_the_next_turn(tmp_path: Path):
    import time as _time

    def chat(messages):
        _time.sleep(0.02)
        return "press return"

    result = brain.run(
        "loop", chat, lambda cmd: "executed", max_turns=10,
        max_wall_time_s=0.01, trace_path=tmp_path / "t.jsonl",
    )
    assert not result.done and result.stopped == "wall_time"
    assert len(result.turns) == 1
    assert '"reason": "wall_time"' in (tmp_path / "t.jsonl").read_text()


def test_no_commands_feeds_error_back():
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "" if len(messages_seen) == 1 else 'done "nothing"'

    _, execute = recorder()
    result = brain.run("x", chat, execute, max_turns=5)
    assert result.done
    assert "ERROR: no command lines" in messages_seen[1][-1]


def test_prose_is_treated_as_answer(tmp_path: Path):
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "I would open the calculator."

    result = brain.run("x", chat, DryRun(tmp_path / "t.jsonl").run, max_turns=5)
    assert result.done and result.stopped == "answer"
    assert result.summary == "I would open the calculator."
    assert len(messages_seen) == 1  # no further turns after an answer


def test_observation_appended_to_history():
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "press return" if len(messages_seen) == 1 else 'done "ok"'

    _, execute = recorder()
    brain.run("x", chat, execute, max_turns=5)
    assert "Result:" in messages_seen[1][-1]
    assert "press return recorded" in messages_seen[1][-1]


def test_wait_turns_reset_the_identical_command_streak(tmp_path: Path):
    # Repeated literal `wait` lines would trip no_progress without the reset.
    seen, execute = recorder()
    replies = ["press return", "press return", "wait 5", "wait 5", "wait 5", "wait 5", 'done "loaded"']
    result = brain.run("load then finish", scripted(replies), execute, max_turns=10, trace_path=tmp_path / "t.jsonl")
    assert result.done and result.stopped == "done"
    assert [c.verb for c in seen] == ["press", "press", "wait", "wait", "wait", "wait", "done"]


def test_wait_turns_reset_the_unchanged_frame_streak(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)

    def capture():
        png = tmp_path / "same.png"
        png.write_bytes(b"\x89PNG same frame")
        return png

    replies = iter(
        ["click 1 1", "click 2 2", "wait 5", "wait 5", "wait 5", "click 3 3", "click 4 4", 'done "ok"']
    )
    result = brain.run(
        "loop", lambda m: next(replies), lambda cmd: "executed",
        max_turns=10, capture=capture, trace_path=tmp_path / "t.jsonl",
    )
    assert result.done and result.stopped == "done"  # not no_progress


def test_dryrun_wait_records_without_sleeping(tmp_path: Path):
    import time as _time

    executor = DryRun(tmp_path / "trace.jsonl")
    t0 = _time.monotonic()
    obs = executor.run(Command(verb="wait", line="wait 30", args={"seconds": 30}))
    assert _time.monotonic() - t0 < 2  # a real sleep would take 30 s
    assert "not slept" in obs
    entry = (tmp_path / "trace.jsonl").read_text()
    assert '"verb": "wait"' in entry and '"seconds": 30' in entry and '"executed": false' in entry


def test_dryrun_executor_records_and_never_executes(tmp_path: Path):
    executor = DryRun(tmp_path / "trace.jsonl")
    obs = executor.run(Command(verb="click", line="click 1 2", args={"x": 1, "y": 2}))
    assert "NOT executed" in obs
    line = (tmp_path / "trace.jsonl").read_text()
    assert '"executed": false' in line
    assert '"verb": "click"' in line


def test_live_capture_attaches_a_frame_after_each_executed_command(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append(messages)
        return "click 10 20\nclick 30 40" if len(seen) == 1 else 'done "ok"'

    pngs = []

    def capture():
        png = tmp_path / f"f{len(pngs)}.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        pngs.append(png)
        return png

    result = brain.run(
        "t",
        chat,
        lambda cmd: f"executed {cmd.line}",
        max_turns=5,
        trace_path=tmp_path / "t.jsonl",
        capture=capture,
    )
    assert result.done
    assert len(pngs) == 2
    image_messages = [
        m for m in seen[1] if m["role"] == "user" and isinstance(m["content"], list)
    ]
    assert len(image_messages) == 2
    first = image_messages[0]["content"]
    assert [part["type"] for part in first] == ["text", "text", "image_url"]
    assert first[0]["text"] == "Result:\nexecuted click 10 20"
    assert first[1]["text"] == "This is what the screen looks like after the tool was executed."
    assert first[2]["image_url"]["url"].startswith("data:image/png;base64,")
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "frame"' in trace


def test_settle_wait_before_each_post_action_frame(tmp_path: Path, monkeypatch):
    events = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: events.append(("sleep", s)))

    def capture():
        events.append(("capture", None))
        png = tmp_path / "f.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        return png

    replies = iter(["click 1 2\npress return", 'done "ok"'])
    brain.run("t", lambda m: next(replies), lambda cmd: "executed", max_turns=3, capture=capture)
    assert events == [("sleep", 0.5), ("capture", None)] * 2


def test_no_settle_without_capture(monkeypatch):
    slept = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: slept.append(s))
    replies = iter(["press return", 'done "ok"'])
    brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=3)
    assert slept == []


def test_no_settle_for_failed_or_done_commands(tmp_path: Path, monkeypatch):
    slept = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: slept.append(s))
    replies = iter(['click a b\ndone "nothing"'])
    brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=2, capture=lambda: tmp_path / "f.png")
    assert slept == []


def test_done_and_errors_are_not_followed_by_a_capture(tmp_path: Path):
    pngs = []

    def capture():
        pngs.append(1)
        return tmp_path / "f.png"

    replies = iter(["click a b\ndone \"nothing\""])

    result = brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=2, capture=capture)
    assert result.done
    assert pngs == []  # click a b has a parse error; done ends the run


def test_observe_sends_one_initial_frame_with_the_task(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append(messages)
        return 'done "seen"'

    png = tmp_path / "init.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    brain.run("describe the screen", chat, lambda cmd: "ok", max_turns=2, capture=lambda: png, initial_frame=True)
    content = seen[0][1]["content"]
    assert content[0]["text"] == "Task: describe the screen"
    assert content[1]["text"] == "This is what the screen looks like right now."
    assert content[2]["type"] == "image_url"
