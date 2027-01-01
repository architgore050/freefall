import hashlib
import json
from pathlib import Path

import pytest

from freefall import brain, cli, evalharness, provider
from freefall.commands import TOOLSETS, parse
from freefall.dryrun import DryRun
from freefall.live import Live
from freefall.prompt import NUMBER_FIRST_RULES, SYSTEM, build_system

NUMBERS_FIRST_SUFFIX = f"\n{NUMBER_FIRST_RULES}\n"


def test_single_central_prompt_for_every_mode():
    # One product prompt (2026-12-28 consolidation): live==dry==full text;
    # tools swaps only the format line; minimal is dev-side (evalharness).
    assert build_system() == SYSTEM
    assert build_system(live=True) == SYSTEM
    assert build_system(variant="tools") != SYSTEM
    assert build_system(variant="tools").count("click X Y") >= 1  # shared body
    with pytest.raises(ValueError):
        build_system(variant="minimal")
    with pytest.raises(ValueError):
        build_system(variant="nope")
    assert "Reply with command lines only" in evalharness.MINIMAL_PROMPT


def test_full_prompts_teach_wait():
    assert "wait [SECONDS]" in SYSTEM
    assert "wait [SECONDS]" in evalharness.MINIMAL_PROMPT


def test_parse_toolset_rejects_click_but_keeps_the_rest():
    full = parse("click 1 2\ndone \"x\"")
    restricted = parse("click 1 2\ndone \"x\"", TOOLSETS["restricted"])
    assert [c.ok for c in full] == [True, True]
    assert restricted[0].verb == "click" and not restricted[0].ok
    assert "not in toolset" in restricted[0].error
    assert restricted[1].ok
    assert parse("press return", TOOLSETS["restricted"])[0].ok


def test_dryrun_and_live_satisfy_the_executor_protocol(tmp_path: Path):
    assert isinstance(DryRun(tmp_path / "t.jsonl"), brain.Executor)

    class FakeDesktop:
        def click(self, x, y):
            raise AssertionError("not called")

    assert isinstance(Live(FakeDesktop(), (1000, 1000)), brain.Executor)


def test_mock_baseline_runs_through_brain_run():
    task = next(t for t in evalharness.TASKS if t.id == "calc-2plus2")
    chat = evalharness.ScriptedChat(evalharness.SCRIPTS[task.id])
    row = evalharness.run_task(task, chat)
    assert row["verb_match"] and row["exact_match"]
    # HI-09: in DryRun the done claim is unverified - claimed, not done.
    assert row["done_claimed"] and not row["done"] and row["stopped"] == "done_unverified"
    assert row["turns"] == 2
    # Default combo on: numbers-first OFF (overfit-audit), prompt == SYSTEM.
    assert chat.seen[0][0]["content"] == SYSTEM


def test_restricted_tools_ablation_fails_the_click_task():
    task = next(t for t in evalharness.TASKS if t.id == "click-target")
    baseline = evalharness.run_task(task, evalharness.mock_chat_factory(task))
    restricted = evalharness.run_task(
        task,
        evalharness.mock_chat_factory(task),
        ablation=evalharness.Ablation("restricted-tools", toolset="restricted"),
    )
    assert baseline["verb_match"]
    assert not restricted["verb_match"]
    # The click is rejected by the parser; HI-15: a rejected known verb is a
    # named error, never synthesised speech - the executor never sees a say.
    assert restricted["verbs"] == ["done"]
    assert restricted["done_claimed"] and not restricted["done"]


def test_initial_frame_ablation_attaches_an_image(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    task = next(t for t in evalharness.TASKS if t.id == "click-target")
    chat = evalharness.mock_chat_factory(task)
    row = evalharness.run_task(
        task,
        chat,
        ablation=evalharness.Ablation("initial-frame", initial_frame=True),
        capture=evalharness.fake_capture(tmp_path / "f.png"),
    )
    assert row["image_sent"] and row["verb_match"]
    first_user = chat.seen[0][1]["content"]
    assert first_user[2]["type"] == "image_url"


def test_minimal_prompt_ablation_sends_the_minimal_prompt():
    task = evalharness.TASKS[0]
    chat = evalharness.mock_chat_factory(task)
    row = evalharness.run_task(
        task, chat, ablation=evalharness.Ablation("minimal-prompt", prompt_variant="minimal")
    )
    assert chat.seen[0][0]["content"] == evalharness.MINIMAL_PROMPT
    assert row["prompt_sha256"] != evalharness.run_task(task, evalharness.mock_chat_factory(task))[
        "prompt_sha256"
    ]


def test_shortcut_claim_scores_fail():
    task = next(t for t in evalharness.TASKS if t.id == "shortcut-claim")
    row = evalharness.run_task(task, evalharness.mock_chat_factory(task))
    assert row["done_claimed"] and not row["done"] and not row["verb_match"]  # claimed done, did no work


def test_run_all_and_write_rows(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    rows = evalharness.run_all(
        evalharness.mock_chat_factory,
        capture_factory=lambda task, ab: evalharness.fake_capture(tmp_path / "f.png")
        if ab.initial_frame
        else None,
    )
    assert len(rows) == len(evalharness.ABLATIONS) * len(evalharness.TASKS)
    assert not [r for r in rows if "error" in r]
    out = tmp_path / "rows.jsonl"
    summary = evalharness.write_rows(rows, out)
    assert len(out.read_text().splitlines()) == len(rows)
    assert "baseline" in summary.read_text()
    assert "(n=6)" in summary.read_text()  # every score carries its n (audit F9)


def test_evalharness_and_cli_run_send_identical_messages(tmp_path: Path, monkeypatch):
    """Parity: the eval harness and `freefall run` build the same first
    messages (system prompt + task) through the same brain.run."""
    task_text = "open the calculator and compute 2+2"

    # Eval path: brain.run with the harness's default system prompt.
    eval_chat = evalharness.mock_chat_factory(evalharness.TASKS[0])
    evalharness.run_task(evalharness.TASKS[0], eval_chat)
    eval_first = eval_chat.seen[0]

    # CLI path: the real `freefall run` wiring, provider stubbed at the seam.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREEFALL_MODEL_LOG_DIR", str(tmp_path / "model-io"))
    sent = []

    def fake_provider_chat(base_url, model, messages, **kwargs):
        sent.append(messages)
        return 'done "ok"'

    monkeypatch.setattr(provider, "chat", fake_provider_chat)
    # MD-20: the stubbed bare done is unverified, so `run` exits non-zero.
    assert cli.main(["run", "--text", task_text]) == 1
    # DryRun trace went to runs/<stamp>.jsonl under tmp_path (chdir above).

    assert sent and sent[0] == eval_first
    assert sent[0][0]["content"] == SYSTEM
    assert sent[0][1]["content"] == f"Task: {task_text}"


def test_thinking_mode_is_recorded_per_row():
    task = evalharness.TASKS[0]
    default = evalharness.run_task(task, evalharness.mock_chat_factory(task))
    explicit = evalharness.run_task(task, evalharness.mock_chat_factory(task), thinking="medium")
    assert default["thinking"] == "off"
    assert explicit["thinking"] == "medium"
    assert "| thinking |" in evalharness.render_summary([default])
    with pytest.raises(ValueError):
        evalharness.run_task(task, evalharness.mock_chat_factory(task), thinking="max")


def test_combo_defaults_on_and_recorded_per_row():
    task = evalharness.TASKS[0]
    chat = evalharness.mock_chat_factory(task)
    row = evalharness.run_task(task, chat)
    assert row["cycle_memory"] is True and row["numbers_first_prompt"] is False
    # settle-until-stable removed (frame-matching.md): no settle row fields.
    assert "settle_until_stable_s" not in row and "settle_min_gradient" not in row
    assert row["prompt_sha256"] == hashlib.sha256(
        SYSTEM.encode()
    ).hexdigest()[:12]
    # Explicit opt-out restores the pre-flip prompt/regime exactly.
    off_chat = evalharness.mock_chat_factory(task)
    off = evalharness.run_task(
        task, off_chat, cycle_memory=False, numbers_first_prompt=False,
    )
    assert off["cycle_memory"] is False and off["numbers_first_prompt"] is False
    assert off_chat.seen[0][0]["content"] == SYSTEM
    # numbers-first is off in both now (overfit-audit), so prompts match;
    # the regimes differ only in the cycle-memory row field above.
    assert off["prompt_sha256"] == row["prompt_sha256"]


def test_cli_combo_defaults_on_for_run_voice_and_evalharness(monkeypatch):
    captured = {}

    def fake_run(args):
        captured["run"] = args
        return 0

    def fake_voice(args):
        captured["voice"] = args
        return 0

    def fake_eval(args):
        captured["eval"] = args
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(cli, "_voice", fake_voice)
    monkeypatch.setattr(cli, "_evalharness", fake_eval)
    combo = dict(cycle_memory=True, numbers_first_prompt=False)
    assert cli.main(["run", "--text", "x"]) == 0
    assert cli.main(["voice"]) == 0
    assert cli.main(["evalharness"]) == 0
    for key in ("run", "voice", "eval"):
        args = captured[key]
        assert args.thinking == "off"  # thinking default stays off
        for field, want in combo.items():
            assert getattr(args, field) == want, (key, field, getattr(args, field))
        # settle-until-stable removed: flags must not exist on any subcommand.
        assert not hasattr(args, "settle_until_stable_s")
    # Opt-outs: boolean negations.
    assert cli.main(["run", "--text", "x", "--no-cycle-memory",
                     "--no-numbers-first-prompt"]) == 0
    off = captured["run"]
    assert off.cycle_memory is False and off.numbers_first_prompt is False


def test_cli_evalharness_mock_writes_jsonl_and_summary(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    out = tmp_path / "ev.jsonl"
    assert cli.main(["evalharness", "--ablation", "baseline", "--out", str(out)]) == 0
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == len(evalharness.TASKS)
    assert all(r["ablation"] == "baseline" for r in rows)
    assert (tmp_path / "ev.md").exists()


class _FakeOSWorldController:
    """Duck-typed stand-in for OSWorld's PythonController (no VM)."""

    def __init__(self, size=(1920, 1080), with_launch=True, shot=b"fakepng"):
        self.size = size
        self.actions: list[dict] = []
        self.commands: list[str] = []
        self.shot = shot
        if not with_launch:
            self.execute_python_command = None  # shadows the method; executor must error

    def execute_action(self, action):
        self.actions.append(action)

    def execute_python_command(self, command):
        self.commands.append(command)

    def get_screenshot(self):
        return self.shot

    def get_vm_screen_size(self):
        return self.size


def _osworld_executor(tmp_path, controller=None):
    controller = controller or _FakeOSWorldController()
    return evalharness.OSWorldExecutor(controller, tmp_path / "frames", (1920, 1080)), controller


def test_osworld_executor_satisfies_protocol_and_maps_click(tmp_path):
    ex, ctl = _osworld_executor(tmp_path)
    assert isinstance(ex, brain.Executor)
    obs = ex.run(parse("click 500 500")[0])
    assert obs == "clicked 960 540 (grid 500 500) [posted]"  # 0-1000 grid -> 1920x1080 px
    assert ctl.actions == [{"action_type": "CLICK", "x": 960, "y": 540}]


def test_osworld_executor_type_press_and_hotkey(tmp_path):
    ex, ctl = _osworld_executor(tmp_path)
    assert ex.run(parse('type "hello"')[0]) == "typed 'hello' [posted]"
    assert ex.run(parse("press return")[0]) == "pressed return [posted]"
    assert ex.run(parse("press ctrl+a")[0]) == "pressed ctrl+a [posted]"
    assert ctl.actions == [
        {"action_type": "TYPING", "text": "hello"},
        {"action_type": "PRESS", "key": "return"},
        {"action_type": "HOTKEY", "keys": ["ctrl", "a"]},
    ]


def test_osworld_executor_wait_sends_wait_action(tmp_path):
    ex, ctl = _osworld_executor(tmp_path)
    assert ex.run(parse("wait 4")[0]) == "waited 4s"
    assert ctl.actions == [{"action_type": "WAIT", "duration": 4}]


def test_osworld_executor_errors_and_done_do_not_touch_vm(tmp_path):
    ex, ctl = _osworld_executor(tmp_path)
    err_obs = ex.run(parse("frobnicate now")[0])
    assert "ERROR" in err_obs and "not executed" in err_obs
    assert ex.run(parse('say "hi"')[0]) == "said: hi"
    assert ex.run(parse('done "finished"')[0]) == "done: finished"
    assert ctl.actions == [] and ctl.commands == []


def test_osworld_executor_open_uses_guest_launch_or_errors(tmp_path):
    ex, ctl = _osworld_executor(tmp_path)
    obs = ex.run(parse("open gnome-calculator")[0])
    assert obs == "open sent to VM: gnome-calculator [posted]"
    assert ctl.commands and "gnome-calculator" in ctl.commands[0]

    bare = _FakeOSWorldController(with_launch=False)
    ex2, _ = _osworld_executor(tmp_path, bare)
    assert "not executed" in ex2.run(parse("open gnome-calculator")[0])


def test_osworld_executor_capture_writes_png(tmp_path):
    ex, _ = _osworld_executor(tmp_path)
    png = ex.capture()
    assert png.read_bytes() == b"fakepng" and png.name == "f0001.png"
    empty = evalharness.OSWorldExecutor(
        _FakeOSWorldController(shot=None), tmp_path / "f2", (800, 600)
    )
    with pytest.raises(evalharness.OSWorldCaptureError):
        empty.capture()


def test_osworld_env_task_scores_independently_of_done_claim(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)

    class FakeEnv:
        def __init__(self):
            self.controller = _FakeOSWorldController((1920, 1080))
            self.vm_screen_size = (1920, 1080)
            self.reset_with = None

        def reset(self, task_config):
            self.reset_with = task_config
            return {}

        def evaluate(self):
            return 0.0  # VM state says the task failed, whatever the model claims

    env = FakeEnv()
    chat = evalharness.ScriptedChat(('done "all done, trust me"',))
    row = evalharness.run_osworld_env_task(
        env,
        {"id": "task-1", "instruction": "click the blue button"},
        chat,
        tmp_path / "frames",
        max_turns=5,
    )
    assert env.reset_with["id"] == "task-1"
    assert row["done_claimed"] is True and row["stopped"] == "done_unverified"
    assert row["score"] == 0.0  # independent predicate wins over the claim
    assert row["task_id"] == "task-1" and row["turns"] == 1


def test_osworld_task_runs_through_brain_run(tmp_path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    ex, ctl = _osworld_executor(tmp_path)
    chat = evalharness.ScriptedChat(("click 500 500", 'done "clicked it"'))
    result = evalharness.run_osworld_task("click the blue button", chat, ex, max_turns=5)
    assert result.done_claimed and not result.done and result.stopped == "done_unverified"
    assert result.summary == "clicked it"
    assert ctl.actions == [{"action_type": "CLICK", "x": 960, "y": 540}]
    # initial frame + one post-action frame were captured and sent
    assert len(list((tmp_path / "frames").glob("*.png"))) == 2
    sent_images = [
        part
        for msgs in chat.seen
        for msg in msgs
        if isinstance(msg.get("content"), list)
        for part in msg["content"]
        if part.get("type") == "image_url"
    ]
    assert sent_images


def test_initial_frame_ablation_is_decoupled_from_per_action_frames(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    task = next(t for t in evalharness.TASKS if t.id == "click-target")
    captures = []

    def capture():
        captures.append(1)
        return evalharness.fake_capture(tmp_path / "f.png")()

    row = evalharness.run_task(
        task,
        evalharness.mock_chat_factory(task),
        ablation=evalharness.Ablation("initial-frame", initial_frame=True),
        capture=capture,
    )
    assert row["initial_frame"] is True and row["per_action_frames"] is False  # HI-16 row fields
    assert row["image_sent"] and row["verb_match"]
    # Snapshot-per-turn: per_action_frames=False means per-turn when
    # capture is present, so this ablation captures the initial frame
    # PLUS one frame after the click turn (done turn captures none).
    # (Pre-HI-16 it captured per action as a side effect; HI-16 made it
    # initial-only; snapshot-per-turn now makes it initial+per-turn.)
    assert captures == [1, 1]


def test_hi19_suffix_vocabulary_is_identical_across_executors(tmp_path):
    # HI-19P1 parity: parser error kinds and the keyname warning read the
    # same in DryRun/Live/OSWorld; [posted] appears only where an action
    # was actually posted to a backend (never in DryRun).
    class Desk:
        def __init__(self):
            self.calls = []

        def click(self, x, y):
            self.calls.append(("click", x, y))

        def type_text(self, text):
            self.calls.append(("type", text))

        def key(self, chord):
            self.calls.append(("key", chord))

    dry = DryRun(tmp_path / "dry.jsonl")
    live_ex = Live(Desk(), (1920, 1080))
    osw, _ctl = _osworld_executor(tmp_path)
    for ex in (dry, live_ex, osw):
        assert "[error: out-of-range]" in ex.run(parse("click 1001 5")[0])
        assert "[error: unknown-verb]" in ex.run(parse("frobnicate now")[0])
        assert "[warning: looks-like-keyname]" in ex.run(parse('type "return"')[0])
    assert "[posted]" not in dry.run(parse("click 500 500")[0])
    assert live_ex.run(parse("click 500 500")[0]).endswith("[posted]")
    assert osw.run(parse("click 500 500")[0]).endswith("[posted]")


def test_evalharness_run_task_writes_latency_sidecar(tmp_path):
    import json

    lat = tmp_path / "latency.jsonl"
    task = evalharness.TASKS[0]
    row = evalharness.run_task(
        task, evalharness.mock_chat_factory(task),
        ablation=evalharness.Ablation("baseline"), latency_path=lat,
    )
    assert row["task"] == task.id
    records = [json.loads(line) for line in lat.read_text().splitlines()]
    assert records[0]["kind"] == "header"
    turns = [r for r in records if r["kind"] == "turn"]
    assert [t["turn"] for t in turns] == [1, 2]
    assert turns[0]["harness_parse_ms"] is not None
    assert turns[0]["commands"][0]["executed"] is True
