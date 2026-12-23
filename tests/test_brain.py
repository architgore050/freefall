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
    result = brain.run("loop", scripted(["press return"] * 3), execute, max_turns=3, trace_path=tmp_path / "t.jsonl")
    assert not result.done and result.stopped == "budget"
    assert len(result.turns) == 3


def test_no_commands_feeds_error_back():
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "" if len(messages_seen) == 1 else 'done "nothing"'

    _, execute = recorder()
    result = brain.run("x", chat, execute, max_turns=5)
    assert result.done
    assert "ERROR: no command lines" in messages_seen[1][-1]


def test_prose_is_fed_back_as_an_error(tmp_path: Path):
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "I would open the calculator." if len(messages_seen) == 1 else 'done "nothing"'

    brain.run("x", chat, DryRun(tmp_path / "t.jsonl").run, max_turns=5)
    assert "unknown command" in messages_seen[1][-1]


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
