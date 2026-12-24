import json
from pathlib import Path

import pytest

from freefall import brain, cli, evalharness, provider
from freefall.commands import TOOLSETS, parse
from freefall.dryrun import DryRun
from freefall.live import Live
from freefall.prompt import SYSTEM, SYSTEM_LIVE, SYSTEM_MINIMAL, build_system


def test_full_prompt_variants_are_the_historical_texts():
    assert build_system() == SYSTEM
    assert build_system(live=True) == SYSTEM_LIVE
    assert build_system(variant="minimal") == SYSTEM_MINIMAL
    with pytest.raises(ValueError):
        build_system(variant="nope")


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
    assert row["verb_match"] and row["exact_match"] and row["done"]
    assert row["turns"] == 2
    assert chat.seen[0][0]["content"] == SYSTEM  # dry-run prompt, as cli.run sends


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
    # The click is rejected by the parser; a reply with no ok command then
    # hits brain's answer path, so the executor only ever sees the say.
    assert restricted["verbs"] == ["say"]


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
    assert chat.seen[0][0]["content"] == SYSTEM_MINIMAL
    assert row["prompt_sha256"] != evalharness.run_task(task, evalharness.mock_chat_factory(task))[
        "prompt_sha256"
    ]


def test_shortcut_claim_scores_fail():
    task = next(t for t in evalharness.TASKS if t.id == "shortcut-claim")
    row = evalharness.run_task(task, evalharness.mock_chat_factory(task))
    assert row["done"] and not row["verb_match"]  # claimed done, did no work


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
    assert cli.main(["run", "--text", task_text]) == 0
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


def test_cli_evalharness_mock_writes_jsonl_and_summary(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    out = tmp_path / "ev.jsonl"
    assert cli.main(["evalharness", "--ablation", "baseline", "--out", str(out)]) == 0
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == len(evalharness.TASKS)
    assert all(r["ablation"] == "baseline" for r in rows)
    assert (tmp_path / "ev.md").exists()
