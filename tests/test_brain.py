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
    # HI-20: budget exhaustion carries a harness-fixed summary (user-visible).
    assert result.summary == "turn budget 3 exhausted without done"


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
        initial_frame=False,  # HI-16: explicit ablation - baseline from turn 1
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
        initial_frame=False,  # HI-16: this test counts per-action frames only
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
    brain.run("t", lambda m: next(replies), lambda cmd: "executed", max_turns=3,
              capture=capture, initial_frame=False)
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
    brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=2,
              capture=lambda: tmp_path / "f.png", initial_frame=False)
    assert slept == []


def test_done_and_errors_are_not_followed_by_a_capture(tmp_path: Path):
    pngs = []

    def capture():
        pngs.append(1)
        return tmp_path / "f.png"

    replies = iter(["click a b\ndone \"nothing\""])

    result = brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=2,
                       capture=capture, initial_frame=False)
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


def _trace_entries(tmp_path: Path) -> list[dict]:
    import json

    return [json.loads(line) for line in (tmp_path / "t.jsonl").read_text().splitlines()]


def test_header_and_terminal_trace_entries(tmp_path: Path):
    seen, execute = recorder()
    result = brain.run("compute 2+2", scripted(['done "ok"']), execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    assert result.done
    entries = _trace_entries(tmp_path)
    header, terminal = entries[0], entries[-1]
    assert header["kind"] == "header" and header["task"] == "compute 2+2"
    assert len(header["task_sha256"]) == 64 and len(header["prompt_sha256"]) == 64
    assert header["max_turns"] == 5 and header["mode"] == "dry-run"
    assert terminal["kind"] == "terminal" and terminal["stopped"] == "done"
    assert terminal["turns"] == 1 and terminal["error"] is None


def test_error_stop_kind_in_terminal_entry(tmp_path: Path):
    import pytest

    def boom(messages):
        raise RuntimeError("provider down")

    with pytest.raises(RuntimeError):
        brain.run("x", boom, lambda cmd: "ok", max_turns=3, trace_path=tmp_path / "t.jsonl")
    terminal = _trace_entries(tmp_path)[-1]
    assert terminal["kind"] == "terminal" and terminal["stopped"] == "error"
    assert terminal["error"] == "RuntimeError: provider down"


def test_initial_frame_defaults_on_with_capture_and_false_is_legal_ablation(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append(messages)
        return 'done "seen"'

    png = tmp_path / "init.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    # None sentinel + capture => default-on.
    brain.run("describe", chat, lambda cmd: "ok", max_turns=2, capture=lambda: png)
    assert seen[0][1]["content"][2]["type"] == "image_url"
    # Explicit False with capture: legal ablation, no initial image.
    seen.clear()
    brain.run("describe", chat, lambda cmd: "ok", max_turns=2, capture=lambda: png, initial_frame=False)
    assert seen[0][1]["content"] == "Task: describe"


def test_per_action_frames_false_decouples_from_initial(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    captures = []

    def capture():
        png = tmp_path / f"f{len(captures)}.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        captures.append(png)
        return png

    seen, execute = recorder()
    replies = iter(["click 1 2", 'done "ok"'])
    result = brain.run(
        "t", lambda m: next(replies), execute, max_turns=3,
        capture=capture, initial_frame=True, per_action_frames=False,
    )
    assert result.done
    assert len(captures) == 1  # initial only; the click got no follow-up frame
    assert [c.verb for c in seen] == ["click", "done"]


def test_blind_first_click_guard_is_live_only(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    png = tmp_path / "f.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    def run_case(live: bool):
        executed = []
        replies = iter(["click 10 20", 'done "ok"'])
        result = brain.run(
            "t", lambda m: next(replies),
            lambda cmd: executed.append(cmd.verb) or "ran",
            max_turns=3, capture=lambda: png, initial_frame=False, live=live,
        )
        return result, executed

    # Live: first click refused (frame sent back), then done executes.
    result, executed = run_case(live=True)
    assert result.done and executed == ["done"]
    assert "blind first click refused" in result.turns[0].observations[0]
    # DryRun: exempt - the click executes (eval tasks keep their semantics).
    result, executed = run_case(live=False)
    assert result.done and executed == ["click", "done"]
