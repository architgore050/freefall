"""BATCHPY: --batch-capture deferred frames + python escape hatch."""
from pathlib import Path

from freefall import brain, evalharness
from freefall.commands import (
    TOOL_SCHEMAS,
    Command,
    command_from_tool_call,
    parse,
)
from freefall.computer import OSWorldExecutor
from freefall.dryrun import DryRun
from freefall.live import Live
from freefall.prompt import BATCH_RULES, build_system
from freefall.pyexec import ComputerAPI, execute_python


def scripted(replies):
    it = iter(replies)
    seen = []

    def chat(messages):
        seen.append(messages)
        return next(it)

    return seen, chat


def recorder():
    seen = []

    def execute(cmd):
        seen.append(cmd)
        return f"exec {cmd.line}"

    return seen, execute


def counting_capture(tmp_path: Path):
    calls = {"n": 0}

    def capture():
        calls["n"] += 1
        png = tmp_path / f"f{calls['n']:04d}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(evalharness._FAKE_PNG)
        return png

    return calls, capture


# --- Feature 1: batched sequences -------------------------------------------

def test_batch_capture_multi_call_turn_captures_once_text(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    seen, execute = recorder()
    _msgs, chat = scripted(['click 10 10\ntype "hi"\npress return', 'done "ok"'])
    result = brain.run("task", chat, execute, max_turns=5, capture=capture,
                       initial_frame=False, batch_capture=True)
    assert result.done_claimed
    assert calls["n"] == 1  # one frame after the turn, not 3 (deprecated alias)
    assert [c.verb for c in seen] == ["click", "type", "press", "done"]


def test_per_action_frames_opt_in_captures_per_action_text(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    _msgs, chat = scripted(['click 10 10\ntype "hi"\npress return', 'done "ok"'])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, per_action_frames=True)
    assert calls["n"] == 3


def test_per_turn_default_captures_once_per_multi_call_turn(tmp_path, monkeypatch):
    # Snapshot-per-turn: no batch/per-action flags -> one capture after
    # the turn's last ok action (the old --batch-capture behaviour).
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    _msgs, chat = scripted(['click 10 10\ntype "hi"\npress return', 'done "ok"'])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False)
    assert calls["n"] == 1


def test_batch_capture_single_call_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    _msgs, chat = scripted(["click 10 10", "click 20 20", 'done "ok"'])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, batch_capture=True)
    assert calls["n"] == 2  # one per single-call turn, as before


def test_batch_capture_tool_mode_one_frame_on_final_result(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    _seen, execute = recorder()
    seen_msgs, chat = scripted([
        {"content": "", "tool_calls": [
            {"id": "a", "function": {"name": "click", "arguments": '{"x": 1, "y": 2}'}},
            {"id": "b", "function": {"name": "type", "arguments": '{"text": "hi"}'}},
        ]},
        {"content": "", "tool_calls": [
            {"id": "c", "function": {"name": "done", "arguments": '{"summary": "ok"}'}},
        ]},
    ])
    brain.run("task", chat, execute, max_turns=5, capture=capture,
              initial_frame=False, tools_mode=True, batch_capture=True)
    assert calls["n"] == 1
    # Second request's history: tool a bare, tool b + frame user-message.
    hist = seen_msgs[1]
    tool_msgs = [m for m in hist if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["a", "b"]
    frame_msgs = [m for m in hist if m.get("role") == "user"
                  and isinstance(m.get("content"), list)
                  and any(p.get("type") == "image_url" for p in m["content"])]
    assert len(frame_msgs) == 1
    assert hist.index(frame_msgs[0]) > hist.index(tool_msgs[1])


def test_batch_capture_done_mid_batch_stops_and_skips_trailing(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    seen, execute = recorder()
    _msgs, chat = scripted([
        {"content": "", "tool_calls": [
            {"id": "a", "function": {"name": "click", "arguments": '{"x": 1, "y": 2}'}},
            {"id": "b", "function": {"name": "done", "arguments": '{"summary": "ok"}'}},
            {"id": "c", "function": {"name": "click", "arguments": '{"x": 9, "y": 9}'}},
        ]},
    ])
    result = brain.run("task", chat, execute, max_turns=5, capture=capture,
                       initial_frame=False, tools_mode=True, batch_capture=True)
    assert result.done_claimed and result.summary == "ok"
    assert [c.verb for c in seen] == ["click", "done"]  # trailing call never executed
    assert calls["n"] == 0  # MD-B1: no post-done frame is ever sent


def test_batch_rules_only_in_prompt_when_flag_on():
    assert "one frame after each turn" in BATCH_RULES
    seen_msgs, chat = scripted(['done "ok"'])
    _s, execute = recorder()
    brain.run("t", chat, execute, max_turns=1, batch_capture=False)
    assert "one frame after each turn" not in seen_msgs[0][0]["content"]
    seen_msgs, chat = scripted(['done "ok"'])
    brain.run("t", chat, execute, max_turns=1, batch_capture=True)
    assert "one frame after each turn" in seen_msgs[0][0]["content"]


def test_per_turn_rules_in_prompt_by_default_with_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls, capture = counting_capture(tmp_path)
    _s, execute = recorder()
    # Default (per-turn) with capture: the model is told it sees one
    # frame after each turn.
    seen_msgs, chat = scripted(['click 1 2', 'done "ok"'])
    brain.run("t", chat, execute, max_turns=2, capture=capture, initial_frame=False)
    assert "one frame after each turn" in seen_msgs[0][0]["content"]
    # Per-action opt-in: no per-turn rules (a frame follows each action).
    seen_msgs, chat = scripted(['click 1 2', 'done "ok"'])
    brain.run("t", chat, execute, max_turns=2, capture=capture,
              initial_frame=False, per_action_frames=True)
    assert "one frame after each turn" not in seen_msgs[0][0]["content"]


def test_evalharness_batch_capture_row_and_capture_count(tmp_path):
    calls, capture = counting_capture(tmp_path)
    # Deprecated alias: batch_capture gates capture and records the row;
    # per_action_frames=False now means per-turn (one frame/turn).
    ab = evalharness.Ablation("batch-frames", batch_capture=True)
    task = next(t for t in evalharness.TASKS if t.id == "calc-2plus2")
    row = evalharness.run_task(task, evalharness.mock_chat_factory(task),
                               ablation=ab, capture=capture)
    assert row["batch_capture"] is True
    assert row["per_turn_frames"] is True and row["per_action_frames"] is False
    # Turn 1 sends 3 commands in one reply -> 1 per-turn frame; done -> 0.
    assert calls["n"] == 1


# --- Feature 2: python escape hatch ------------------------------------------

def test_python_text_parse_and_tool_schema():
    (cmd,) = parse('python computer.click(1, 2); computer.wait(1)')
    assert cmd.ok and cmd.verb == "python"
    assert cmd.args["code"] == "computer.click(1, 2); computer.wait(1)"
    (bad,) = parse("python")
    assert not bad.ok and bad.error_kind == "bad-args"
    schemas = {s["function"]["name"]: s["function"] for s in TOOL_SCHEMAS}
    assert schemas["python"]["parameters"]["required"] == ["code"]
    cmd2 = command_from_tool_call("python", {"code": "computer.move(1, 2)\ncomputer.click(3, 4)"})
    assert cmd2.ok and cmd2.args["code"].count("\n") == 1
    cmd3 = command_from_tool_call("python", {"code": "  "})
    assert not cmd3.ok and cmd3.error_kind == "bad-args"
    for text in (build_system(), build_system(live=True),
                 build_system(variant="tools"), build_system(variant="tools", live=True)):
        assert "computer.move(x,y)" in text and "python" in text


class FakeComputer:
    def __init__(self):
        self.commands = []

    def run(self, cmd):
        self.commands.append(cmd)
        return f"did {cmd.verb}"

    def screen_size(self):
        return (1920, 1080)


def test_python_api_sequence_against_fake_computer():
    fake = FakeComputer()
    api = ComputerAPI.from_computer(fake)
    obs = execute_python(
        'w, h = computer.screen_size(); print(w, h); '
        'computer.move(100, 200); computer.click(300, 400); computer.scroll("down", 5)',
        api,
    )
    assert "1920 1080" in obs and "python executed (3 computer call(s))" in obs
    assert [(c.verb, c.args) for c in fake.commands] == [
        ("move", {"x": 100, "y": 200}),
        ("click", {"x": 300, "y": 400}),
        ("scroll", {"direction": "down", "ticks": 5}),
    ]


def test_python_exception_observation():
    api = ComputerAPI.from_computer(FakeComputer())
    obs = execute_python("raise ValueError('boom')", api)
    assert "ERROR:" in obs and "ValueError" in obs and "boom" in obs
    assert "[error: python]" in obs


def test_python_timeout_observation():
    api = ComputerAPI.from_computer(FakeComputer())
    obs = execute_python("while True:\n    pass", api, timeout_s=0.2)
    assert "ERROR:" in obs and "timeout" in obs


def test_python_stdout_truncated_and_imports_restricted():
    api = ComputerAPI.from_computer(FakeComputer())
    obs = execute_python("print('x' * 3000)", api)
    assert "truncated" in obs and len(obs) < 2600
    obs = execute_python("import math; print(math.floor(1.9))", api)
    assert "\n1" in obs
    obs = execute_python("import os", api)
    assert "ERROR:" in obs and "not allowed" in obs
    obs = execute_python("open('/etc/passwd')", api)
    assert "ERROR:" in obs  # open() is not among the restricted builtins


class FakeDesktop:
    size = (1000, 1000)

    def __init__(self):
        self.calls = []

    def move(self, x, y):
        self.calls.append(("move", x, y))

    def click(self, x, y):
        self.calls.append(("click", x, y))

    def scroll(self, axis, delta):
        self.calls.append(("scroll", axis, delta))

    def type_text(self, text):
        self.calls.append(("type_text", text))

    def key(self, chord):
        self.calls.append(("key", chord))


def test_python_live_executor_records_desktop_calls():
    desk = FakeDesktop()
    live = Live(desk, (1000, 1000))
    cmd = Command(verb="python", line="python ...",
                  args={"code": 'computer.move(500, 500); computer.click(500, 500); '
                                'computer.scroll("down", 2); computer.type("hi"); '
                                'computer.press("return")'})
    obs = live.run(cmd)
    assert "python executed (5 computer call(s))" in obs
    assert desk.calls[0] == ("move", 500, 500)
    assert desk.calls[1] == ("click", 500, 500)
    assert desk.calls[2][0] == "scroll" and desk.calls[3] == ("type_text", "hi")
    assert desk.calls[4] == ("key", "return")


class FakeController:
    def __init__(self):
        self.actions = []
        self.launched = []

    def execute_action(self, action):
        self.actions.append(action)

    def get_vm_screen_size(self):
        return (1920, 1080)

    def execute_python_command(self, code):
        self.launched.append(code)

    def get_screenshot(self):
        return evalharness._FAKE_PNG


def test_python_osworld_executor_actions(tmp_path):
    ctrl = FakeController()
    ex = OSWorldExecutor(ctrl, tmp_path, (1920, 1080))
    cmd = Command(verb="python", line="python ...",
                  args={"code": 'computer.move(500, 500); computer.click(500, 500); computer.scroll("down", 3)'})
    obs = ex.run(cmd)
    assert "python executed (3 computer call(s))" in obs
    assert ctrl.actions[0] == {"action_type": "MOVE_TO", "x": 960, "y": 540}
    assert ctrl.actions[1] == {"action_type": "CLICK", "x": 960, "y": 540}
    assert ctrl.launched and "pyautogui.scroll(-3)" in ctrl.launched[0]


def test_python_dryrun_records_never_executes(tmp_path):
    trace = tmp_path / "trace.jsonl"
    dry = DryRun(trace)
    obs = dry.run(Command(verb="python", line="python raise SystemExit(1)",
                          args={"code": "raise SystemExit(1)"}))
    assert "NOT executed" in obs and "ERROR" not in obs
    recorded = trace.read_text()
    assert '"verb": "python"' in recorded
