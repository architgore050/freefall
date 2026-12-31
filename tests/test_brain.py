from pathlib import Path

from PIL import Image

from freefall import brain
from freefall.commands import Command
from freefall.dryrun import DryRun


def write_png(path: Path, color=(32, 32, 32), size=(256, 256), pokes=()) -> Path:
    im = Image.new("RGB", size, color)
    for x, y in pokes:
        im.putpixel((x, y), (255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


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


def test_done_stops_the_loop_as_unverified(tmp_path: Path):
    replies = ['open calculator\ntype "2+2"\npress return', 'done "calculator shows 4"']
    seen, execute = recorder()
    result = brain.run("compute 2+2", scripted(replies), execute, max_turns=10, trace_path=tmp_path / "t.jsonl")
    # HI-09: a bare done claim (no caller predicate) is unverified, never success.
    assert not result.done and result.done_claimed and not result.verified
    assert result.summary == "calculator shows 4"
    assert result.stopped == "done_unverified"
    assert '"kind": "done_unverified"' in (tmp_path / "t.jsonl").read_text()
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


def test_stuck_rescue_continues_past_the_breaker(tmp_path: Path):
    # IMPROVE-A: with stuck_rescue, the 3rd identical turn resets the streak
    # with an ERROR observation instead of stopping; a different action then
    # clears the pending error and the run can finish.
    seen, execute = recorder()
    replies = ["press return"] * 3 + ["press up", 'done "recovered"']
    result = brain.run(
        "loop", scripted(replies), execute, max_turns=10,
        trace_path=tmp_path / "t.jsonl", stuck_rescue=True,
    )
    assert result.stopped == "done_unverified"
    assert len(result.turns) == 5
    text = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "stuck_rescue"' in text
    assert '"stuck_rescues": 1' in text
    assert "stuck rescue 1/2" in text


def test_stuck_rescue_spends_out_then_breaker_stops(tmp_path: Path):
    seen, execute = recorder()
    result = brain.run(
        "loop", scripted(["press return"] * 12), execute, max_turns=20,
        trace_path=tmp_path / "t.jsonl", stuck_rescue=True,
    )
    assert result.stopped == "no_progress"
    # 3 identical turns per episode: rescue resets after turns 3 and 6, the
    # third episode stops at turn 9 (STUCK_RESCUE_MAX = 2).
    assert len(result.turns) == 9
    text = (tmp_path / "t.jsonl").read_text()
    assert text.count('"kind": "stuck_rescue"') == 2
    assert '"stuck_rescues": 2' in text


def test_no_progress_stops_after_3_unchanged_frames(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    taken = []

    def capture():
        # Same picture every turn but never byte-identical PNGs (one
        # stray pixel moves): exact-hash comparison would never fire.
        png = tmp_path / f"f{len(taken)}.png"
        write_png(png, pokes=[(len(taken) * 16, 0)])
        taken.append(png.read_bytes())
        return png

    replies = iter(["click 1 1", "click 2 2", "click 3 3", "click 4 4", "click 5 5"])
    result = brain.run(
        "loop", lambda m: next(replies), lambda cmd: "executed",
        max_turns=10, capture=capture, trace_path=tmp_path / "t.jsonl",
        initial_frame=False,  # HI-16: explicit ablation - baseline from turn 1
    )
    assert len(taken) == 4 and len(set(taken)) == 4  # all files differed in bytes
    assert not result.done and result.stopped == "no_progress"
    assert "unchanged screen" in result.summary
    assert "change=" in result.summary
    # Turn 1 sets the baseline frame; turns 2-4 are the 3 unchanged ones.
    assert len(result.turns) == 4
    assert '"kind": "warning"' in (tmp_path / "t.jsonl").read_text()


def test_changed_frame_resets_the_unchanged_streak(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = [
        write_png(tmp_path / "a1.png", color=(0, 0, 0)),
        write_png(tmp_path / "a2.png", color=(0, 0, 0), pokes=[(0, 0)]),
        write_png(tmp_path / "b.png", color=(255, 255, 255)),
        write_png(tmp_path / "a3.png", color=(0, 0, 0)),
        write_png(tmp_path / "a4.png", color=(0, 0, 0), pokes=[(16, 0)]),
    ]
    it = iter(frames)
    replies = iter([f"click {i} {i}" for i in range(1, 6)])
    result = brain.run(
        "loop", lambda m: next(replies), lambda cmd: "executed",
        max_turns=5, capture=lambda: next(it), trace_path=tmp_path / "t.jsonl",
        initial_frame=False,  # HI-16 integration: default-on would consume frame 1
    )
    assert result.stopped == "budget"  # never 3 unchanged in a row


def test_effective_scroll_resets_no_progress_streaks(tmp_path: Path, monkeypatch):
    # 2026-12-26: repeated identical scrolls that visibly move the screen
    # ARE progress (long-page traversal) — the breaker must not stop them.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = [
        write_png(tmp_path / f"s{i}.png", color=(0, 0, 0) if i % 2 == 0 else (255, 255, 255))
        for i in range(8)
    ]
    it = iter(frames)
    result = brain.run(
        "read the page", lambda m: "scroll down 3", lambda cmd: "executed",
        max_turns=6, capture=lambda: next(it), trace_path=tmp_path / "t.jsonl",
        initial_frame=False,
    )
    assert result.stopped == "budget"  # 6 scrolls ran; no no_progress stop
    assert len(result.turns) == 6


def test_warn_on_second_identical_command_turn(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append(messages)
        return ["press return", "press return", 'done "ok"'][len(seen) - 1]

    _, execute = recorder()
    result = brain.run("x", chat, execute, max_turns=5, trace_path=tmp_path / "t.jsonl", done_check=lambda s, t: True)  # HI-09 integration
    assert result.done and len(result.turns) == 3
    third_turn_messages = str(seen[2])
    assert "Warning: you just sent the same command(s) twice" in third_turn_messages
    assert '"kind": "warning"' in (tmp_path / "t.jsonl").read_text()


def test_say_skips_settle_and_capture(tmp_path: Path, monkeypatch):
    slept = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: slept.append(s))
    captures = []

    def capture():
        captures.append(1)
        return write_png(tmp_path / "f.png")

    seen, execute = recorder()
    replies = iter(['say "hello"', 'done "ok"'])
    result = brain.run(
        "x", lambda m: next(replies), execute,
        max_turns=3, capture=capture, trace_path=tmp_path / "t.jsonl",
        initial_frame=False, done_check=lambda s, t: True,  # HI-16/HI-09 integration
    )
    assert result.done
    assert [c.verb for c in seen] == ["say", "done"]
    assert captures == [] and slept == []
    assert '"kind": "frame"' not in (tmp_path / "t.jsonl").read_text()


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
    assert result.done_claimed and result.stopped == "done_unverified"
    assert "ERROR: no command lines" in messages_seen[1][-1]


def test_prose_is_treated_as_answer_when_answer_allowed(tmp_path: Path):
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "I would open the calculator."

    result = brain.run("x", chat, DryRun(tmp_path / "t.jsonl").run, max_turns=5, answer_allowed=True)
    assert result.done and result.stopped == "answer"
    assert result.summary == "I would open the calculator."
    assert len(messages_seen) == 1  # no further turns after an answer


def test_prose_on_action_task_spends_budget_then_stops_visibly(tmp_path: Path):
    seen, execute = recorder()
    replies = ["I would open the calculator."] * 5
    result = brain.run("open it", scripted(replies), execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    # HI-15/MD-34: budget 2 retries, the 3rd prose turn stops prose_budget.
    assert not result.done and result.stopped == "prose_budget"
    assert "prose budget exhausted" in result.summary
    assert len(result.turns) == 3
    assert seen == []  # prose is never synthesised into a say on action tasks
    assert '"reason": "prose_budget"' in (tmp_path / "t.jsonl").read_text()


def test_prose_then_command_recovers_within_budget():
    seen, execute = recorder()
    replies = ["let me think", "press return", 'done "pressed it"']
    result = brain.run("x", scripted(replies), execute, max_turns=5)
    assert result.stopped == "done_unverified" and result.done_claimed
    assert [c.verb for c in seen] == ["press", "done"]


def test_rejected_known_verb_is_never_spoken_as_answer():
    # Restricted toolset: the parser rejects click; brain must error, not say it.
    from freefall.commands import TOOLSETS

    seen, execute = recorder()
    replies = ["click 500 500", "click 500 500", "press return", 'done "clicked"']
    result = brain.run(
        "click it", scripted(replies), execute, max_turns=5,
        allowed_verbs=TOOLSETS["restricted"],
    )
    assert result.stopped == "done_unverified"
    assert "say" not in [c.verb for c in seen]
    assert seen[0].verb == "click" and not seen[0].ok  # rejected, recorded as error


def test_repeated_rejected_known_verb_stops_prose_budget():
    from freefall.commands import TOOLSETS

    seen, execute = recorder()
    result = brain.run(
        "click it", scripted(["click 500 500"] * 5), execute, max_turns=5,
        allowed_verbs=TOOLSETS["restricted"],
    )
    assert result.stopped == "prose_budget" and len(result.turns) == 3
    assert "say" not in [c.verb for c in seen]


def test_prose_starting_with_a_verb_word_is_rejected_not_an_answer():
    seen, execute = recorder()
    messages_seen = []

    def chat(messages):
        messages_seen.append(str(messages))
        return next(replies)

    replies = iter(["Click the blue button please.", 'done "all done"', 'done "all done"'])
    result = brain.run("click it", chat, execute, max_turns=5)
    assert "say" not in [c.verb for c in seen]
    assert "rejected command" in messages_seen[1]
    assert result.stopped == "done_unverified" and result.done_claimed


def _error_on_open():
    seen = []

    def execute(cmd: Command) -> str:
        seen.append(cmd)
        if cmd.verb == "open":
            return f"{cmd.line!r} -> ERROR: cannot open (not executed)"
        return f"ran {cmd.line}"

    return seen, execute


def test_done_after_unacknowledged_error_refused_once_then_accepted_unverified():
    seen, execute = _error_on_open()
    messages_seen = []

    def chat(messages):
        messages_seen.append(str(messages))
        return next(replies)

    replies = iter(
        ["open calculator", 'done "calculator shows 4"', 'done "calculator shows 4"']
    )
    result = brain.run("compute 2+2", chat, execute, max_turns=5)
    # Refused done was never executed/spoken; the re-sent done is accepted
    # unverified (not a no_progress stop - refused done is exempt).
    assert [c.verb for c in seen].count("done") == 1
    assert "done refused as unverified" in messages_seen[2]
    assert result.stopped == "done_unverified" and result.done_claimed and not result.done


def test_done_acknowledging_the_error_is_accepted_without_refusal():
    seen, execute = _error_on_open()
    replies = iter(["open calculator", 'done "open failed: calculator could not be opened"'])
    result = brain.run("compute 2+2", scripted(replies), execute, max_turns=5)
    assert [c.verb for c in seen].count("done") == 1
    assert result.stopped == "done_unverified" and result.summary.startswith("open failed")


def test_done_after_error_recovered_by_successful_retry_is_not_refused():
    seen, execute = _error_on_open()
    calls = {"n": 0}

    def flaky(cmd: Command) -> str:
        seen.append(cmd)
        calls["n"] += 1
        if cmd.verb == "open" and calls["n"] == 1:
            return "'open calculator' -> ERROR: cannot open (not executed)"
        return f"ran {cmd.line}"

    replies = iter(["open calculator", "open calculator", 'done "calculator is open"'])
    result = brain.run("compute 2+2", scripted(replies), flaky, max_turns=5)
    assert [c.verb for c in seen].count("done") == 1
    assert result.stopped == "done_unverified"


def test_done_check_predicate_verifies_the_claim():
    seen, execute = recorder()
    replies = ["press return", 'done "calculator shows 4"']
    result = brain.run(
        "compute 2+2", scripted(replies), execute, max_turns=5,
        done_check=lambda summary, turns: summary == "calculator shows 4",
    )
    assert result.done and result.verified and result.stopped == "done"


def test_done_check_predicate_failure_stays_unverified():
    _, execute = recorder()
    replies = ["press return", 'done "calculator shows 4"']
    result = brain.run(
        "compute 2+2", scripted(replies), execute, max_turns=5,
        done_check=lambda summary, turns: False,
    )
    assert not result.done and result.done_claimed and result.stopped == "done_unverified"


def test_observation_appended_to_history():
    messages_seen = []

    def chat(messages):
        messages_seen.append([m["content"] for m in messages])
        return "press return" if len(messages_seen) == 1 else 'done "ok"'

    _, execute = recorder()
    brain.run("x", chat, execute, max_turns=5)
    assert "Result:" in messages_seen[1][-1]
    assert "press return recorded" in messages_seen[1][-1]


def test_wait_turns_reset_the_identical_command_streak(tmp_path: Path, monkeypatch):
    # Updated for waitfix: the HI-01 wait reset now requires the frame after
    # the wait to actually change. This fixture changes the frame on every
    # capture (black <-> white, skeleton -> content), so repeated waits
    # still reset the identical-command streak; unchanged-frame waits are
    # covered by the tests below.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = iter(
        [write_png(tmp_path / f"w{i}.png", color=(0, 0, 0) if i % 2 == 0 else (255, 255, 255)) for i in range(8)]
    )
    seen, execute = recorder()
    replies = ["press return", "press return", "wait 5", "wait 5", "wait 5", "wait 5", 'done "loaded"']
    # done_check=True: integration with HI-09 trust semantics (default is unverified).
    result = brain.run(
        "load then finish", scripted(replies), execute, max_turns=10,
        capture=lambda: next(frames), trace_path=tmp_path / "t.jsonl",
        done_check=lambda s, t: True,
    )
    assert result.done and result.stopped == "done"
    assert [c.verb for c in seen] == ["press", "press", "wait", "wait", "wait", "wait", "done"]


def test_waits_on_unchanged_frame_do_not_reset_unchanged_streak(tmp_path: Path, monkeypatch):
    # Updated for waitfix (was test_wait_turns_reset_the_unchanged_frame_streak):
    # the old unconditional HI-01 reset meant wait-looping on a static
    # screen never tripped the breaker (live run 20261231T192952). The wait
    # on the same frame now counts like the clicks before it, and the
    # unchanged-frame streak it completes stops the run honestly.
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
        done_check=lambda s, t: True,  # HI-09 integration: default done is unverified
    )
    assert not result.done and result.stopped == "no_progress"
    assert "unchanged screen" in result.summary
    assert len(result.turns) == 3  # click, click, wait: the third unchanged turn stops it


def test_repeated_waits_on_unchanged_frames_stop_no_progress(tmp_path: Path, monkeypatch):
    # waitfix: repeated waits + framediff-identical frames (bytes differ,
    # pixels don't) must stop within limit+1 waits via no_progress.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    taken = []

    def capture():
        png = tmp_path / f"f{len(taken)}.png"
        write_png(png, pokes=[(len(taken) * 16, 0)])
        taken.append(png)
        return png

    result = brain.run(
        "loop", lambda m: "wait 5", lambda cmd: "executed",
        max_turns=10, capture=capture, trace_path=tmp_path / "t.jsonl",
        initial_frame=False,  # baseline from turn 1, as in the unchanged-frame test above
    )
    assert not result.done and result.stopped == "no_progress"
    assert "no progress" in result.summary
    assert len(result.turns) <= 4  # no_progress_limit (3) + 1 waits at most
    assert [t.commands[0].verb for t in result.turns] == ["wait"] * len(result.turns)


def test_wait_on_changed_frame_resets_unchanged_streak(tmp_path: Path, monkeypatch):
    # waitfix/HI-01 preserved: skeleton -> content after a wait resets the
    # unchanged-frame streak the two preceding clicks built up.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = iter([
        write_png(tmp_path / "skel0.png", color=(0, 0, 0)),
        write_png(tmp_path / "skel1.png", color=(0, 0, 0), pokes=[(0, 0)]),
        write_png(tmp_path / "skel2.png", color=(0, 0, 0), pokes=[(16, 0)]),
        write_png(tmp_path / "content.png", color=(255, 255, 255)),
        write_png(tmp_path / "content1.png", color=(255, 255, 255), pokes=[(0, 0)]),
        write_png(tmp_path / "content2.png", color=(255, 255, 255), pokes=[(16, 0)]),
    ])
    replies = iter(["click 1 1", "click 2 2", "wait 5", "click 3 3", "click 4 4", 'done "loaded"'])
    result = brain.run(
        "loop", lambda m: next(replies), lambda cmd: "executed",
        max_turns=10, capture=lambda: next(frames), trace_path=tmp_path / "t.jsonl",
        done_check=lambda s, t: True,
    )
    assert result.done and result.stopped == "done"  # not no_progress


def test_mixed_wait_scroll_on_changing_frames_progress(tmp_path: Path, monkeypatch):
    # waitfix: wait/scroll mixes that visibly change the screen still run
    # to budget - neither verb feeds the streaks while frames keep moving.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = iter(
        [write_png(tmp_path / f"m{i}.png", color=(0, 0, 0) if i % 2 == 0 else (255, 255, 255)) for i in range(8)]
    )
    replies = iter(["scroll down 3", "wait 5"] * 3)
    result = brain.run(
        "read the page", lambda m: next(replies), lambda cmd: "executed",
        max_turns=6, capture=lambda: next(frames), trace_path=tmp_path / "t.jsonl",
        initial_frame=False,
    )
    assert result.stopped == "budget" and len(result.turns) == 6


def test_mixed_wait_scroll_on_unchanged_frames_stop_no_progress(tmp_path: Path, monkeypatch):
    # waitfix: alternating wait/scroll on a static screen resets neither
    # streak - the unchanged-frame streak builds across both verbs and stops.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    taken = []

    def capture():
        png = tmp_path / f"f{len(taken)}.png"
        write_png(png, pokes=[(len(taken) * 16, 0)])
        taken.append(png)
        return png

    replies = iter(["scroll down 3", "wait 5"] * 5)
    result = brain.run(
        "read the page", lambda m: next(replies), lambda cmd: "executed",
        max_turns=10, capture=capture, trace_path=tmp_path / "t.jsonl",
        initial_frame=False,
    )
    assert not result.done and result.stopped == "no_progress"
    assert "unchanged screen" in result.summary
    assert len(result.turns) == 4  # baseline + 3 unchanged turns across scroll/wait/scroll/wait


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


def test_unknown_command_attempt_is_not_spoken_as_answer(tmp_path: Path):
    # ``frobnicate down 3`` is command-shaped with an unknown verb: it must
    # get error feedback listing the verbs, never end the task as an answer
    # (the 2026-12-26 ``scroll down 3`` incident, answer_allowed=True voice).
    messages_seen = []

    def chat(messages):
        messages_seen.append([dict(m) for m in messages])
        return "frobnicate down 3" if len(messages_seen) == 1 else 'done "recovered"'

    result = brain.run(
        "scroll the page", chat, DryRun(tmp_path / "t.jsonl").run,
        max_turns=5, answer_allowed=True,
    )
    assert result.stopped != "answer"
    assert "Available verbs" in messages_seen[1][-1]["content"]
    assert "frobnicate" in messages_seen[1][-1]["content"] or "ERROR" in messages_seen[1][-1]["content"]


def test_second_consecutive_alt_tab_refused_with_overview_hint(tmp_path: Path):
    # 2026-12-26 incident: alt+tab pressed 3x toggled the MRU pair forever.
    # First alt+tab executes; the immediate repeat is refused (not executed)
    # with the super-overview procedure in its observation.
    seen_msgs = []

    def chat(messages):
        seen_msgs.append([dict(m) for m in messages])
        return ["press alt+tab", "press alt+tab", "press super", 'done "found it"'][len(seen_msgs) - 1]

    rec, execute = recorder()
    result = brain.run(
        "find brave", chat, execute, max_turns=6,
        trace_path=tmp_path / "t.jsonl", done_check=lambda s, t: True,
    )
    assert result.done
    verbs_executed = [c.verb for c in rec]
    assert verbs_executed.count("press") == 2  # first alt+tab + super; repeat refused pre-executor
    assert rec[1].args.get("text") == "super"  # second EXECUTED press is super, refusal never reached executor
    hist = seen_msgs[2]
    joined = "\n".join(str(m.get("content", "")) for m in hist)
    assert "Activities overview" in joined


def test_compaction_bounds_history_and_is_traced(tmp_path: Path):
    sizes = []

    def chat(messages):
        sizes.append(len(messages))
        if len(sizes) <= 8:
            return "press return" if len(sizes) % 2 else "press tab"
        return 'done "finished"'

    _, execute = recorder()
    result = brain.run(
        "long task", chat, execute, max_turns=20,
        trace_path=tmp_path / "t.jsonl",
        compact_threshold_tokens=60, compact_keep_turns=2,
    )
    assert result.done or result.summary
    # History is bounded by compaction (system+task+marker+2 kept turns = 7)
    # instead of growing to 2 + 2*9 messages uncompacted.
    assert sizes[-1] <= 7 and max(sizes) <= 7
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "compact"' in trace
    # No summarize callable supplied: v1 drop fallback, honestly traced.
    compact_lines = [ln for ln in trace.splitlines() if '"kind": "compact"' in ln]
    assert any('"note": "summary_failed_fallback_drop"' in ln for ln in compact_lines)


def test_compaction_disabled_at_zero(tmp_path: Path):
    sizes = []

    def chat(messages):
        sizes.append(len(messages))
        if len(sizes) <= 4:
            return "press return" if len(sizes) % 2 else "press tab"
        return 'done "finished"'

    _, execute = recorder()
    brain.run(
        "long task", chat, execute, max_turns=10,
        trace_path=tmp_path / "t.jsonl", compact_threshold_tokens=0,
    )
    assert sizes == sorted(sizes)  # never shrinks with compaction off
    assert '"kind": "compact"' not in (tmp_path / "t.jsonl").read_text()


def _usage_chat(calls: list[dict], replies: list[str]):
    """Fake server whose TRUE prompt cost is 2400/image + 100/message -
    the ~2x-undercounted shape that killed run 20261226T161420, where the
    chars/4 + 1200/image estimate never reached the old 40000 trigger."""
    def chat(messages, on_usage=None):
        images = sum(
            1 for m in messages if isinstance(m.get("content"), list)
            for p in m["content"] if isinstance(p, dict) and p.get("type") == "image_url"
        )
        prompt = 1000 + 2400 * images + 100 * len(messages)
        calls.append({"prompt": prompt, "images": images, "n_messages": len(messages)})
        if on_usage is not None:
            on_usage({"prompt_tokens": prompt, "completion_tokens": 10})
        return replies[min(len(calls) - 1, len(replies) - 1)]
    return chat


def _image_count(messages) -> int:
    return sum(
        1 for m in messages if isinstance(m.get("content"), list)
        for p in m["content"] if isinstance(p, dict) and p.get("type") == "image_url"
    )


def _text_of(messages) -> str:
    parts = []
    for m in messages:
        c = m.get("content", "")
        if isinstance(c, str):
            parts.append(c)
        elif isinstance(c, list):
            parts.extend(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
    return "\n".join(parts)


def test_compaction_on_actual_usage_summarizes_then_drops_before_removing_frames(tmp_path: Path):
    import copy

    frames = [
        write_png(tmp_path / f"f{i}.png", color=(i * 37 % 256, 60, 60), pokes=((10, 10),) if i % 2 else ((200, 200),))
        for i in range(30)
    ]
    frames_iter = iter(frames)
    calls: list[dict] = []
    seen_histories: list[list[dict]] = []
    segments: list[list[dict]] = []
    replies = ["press return" if i % 2 else "press tab" for i in range(20)] + ['done "finished"']
    base_chat = _usage_chat(calls, replies)

    def chat(messages, on_usage=None):
        seen_histories.append(copy.deepcopy(messages))
        return base_chat(messages, on_usage=on_usage)

    def summarize(segment):
        segments.append(copy.deepcopy(segment))
        return "FEED FACT: analytics panel showed 42 visits; scrolled past three posts."

    _, execute = recorder()
    result = brain.run(
        "long framed task", chat, execute, max_turns=30,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        # Threshold far above the budget: only last_prompt + margin vs the
        # hard context budget may trigger, exactly the overflow-prevention path.
        compact_threshold_tokens=100_000, compact_keep_turns=3, context_tokens=20_000,
        summarize=summarize,
    )
    assert result.summary == "finished"
    # No request ever exceeded the hard budget the server would enforce.
    assert calls and max(c["prompt"] for c in calls) <= 20_000
    # The summarizer saw the dropped segment WITH its frames, before any drop.
    assert segments and all(_image_count(s) > 0 for s in segments)
    # The first history carrying the marker: summary present, dropped frames
    # gone, kept tail's frames still there.
    marker_idx = next(
        i for i, h in enumerate(seen_histories)
        if "[context compacted: summary of" in _text_of(h)
    )
    assert "FEED FACT" in _text_of(seen_histories[marker_idx])
    assert _image_count(seen_histories[marker_idx]) < _image_count(seen_histories[marker_idx - 1])
    assert _image_count(seen_histories[marker_idx]) >= 3  # last K turns verbatim
    trace = (tmp_path / "t.jsonl").read_text()
    compacts = [ln for ln in trace.splitlines() if '"kind": "compact"' in ln]
    assert compacts, "actual-usage compaction never fired"
    summarized = [ln for ln in compacts if '"tier": "summarize_then_drop"' in ln]
    assert summarized, compacts
    first = summarized[0]
    assert '"prompt_tokens_before":' in first and '"prompt_tokens_before": null' not in first
    assert '"segment_images_summarized":' in first and '"segment_images_summarized": 0' not in first
    assert '"summarized_turns":' in first


def test_compaction_summary_failure_falls_back_to_v1_drop(tmp_path: Path):
    frames = [
        write_png(tmp_path / f"f{i}.png", color=(i * 37 % 256, 60, 60), pokes=((10, 10),) if i % 2 else ((200, 200),))
        for i in range(30)
    ]
    frames_iter = iter(frames)
    calls: list[dict] = []
    replies = ["press return" if i % 2 else "press tab" for i in range(20)] + ['done "finished"']

    def summarize(segment):
        raise RuntimeError("summarizer down")

    _, execute = recorder()
    result = brain.run(
        "long framed task", _usage_chat(calls, replies), execute, max_turns=30,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        compact_threshold_tokens=100_000, compact_keep_turns=3, context_tokens=20_000,
        summarize=summarize,
    )
    assert result.summary == "finished"
    assert calls and max(c["prompt"] for c in calls) <= 20_000
    trace = (tmp_path / "t.jsonl").read_text()
    compacts = [ln for ln in trace.splitlines() if '"kind": "compact"' in ln]
    fallback = [ln for ln in compacts if '"note": "summary_failed_fallback_drop"' in ln]
    assert fallback, compacts
    assert '"tier": "drop_images' in fallback[0] or '"tier": "drop_middle' in fallback[0]


def test_compaction_extreme_overflow_drops_middle_after_summary(tmp_path: Path):
    frames = [write_png(tmp_path / f"f{i}.png", color=(i * 37 % 256, 60, 60)) for i in range(30)]
    frames_iter = iter(frames)
    calls: list[dict] = []
    replies = ["press return" if i % 2 else "press tab" for i in range(20)] + ['done "finished"']

    def summarize(segment):
        return "word " * 50_000  # summary alone blows the budget

    _, execute = recorder()
    result = brain.run(
        "long framed task", _usage_chat(calls, replies), execute, max_turns=30,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        compact_threshold_tokens=100_000, compact_keep_turns=3, context_tokens=20_000,
        summarize=summarize,
    )
    assert result.stopped == "context"
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"tier": "summarize_then_drop+drop_middle"' in trace


def test_compaction_on_actual_usage_disabled_at_zero(tmp_path: Path):
    frames = [write_png(tmp_path / f"f{i}.png", color=(i * 53 % 256, 60, 60)) for i in range(12)]
    frames_iter = iter(frames)
    calls: list[dict] = []
    replies = ["press return" if i % 2 else "press tab" for i in range(9)] + ['done "finished"']
    _, execute = recorder()
    summarized_segments: list[list[dict]] = []

    def summarize(segment):
        summarized_segments.append(segment)
        return "must never be used"

    brain.run(
        "long framed task", _usage_chat(calls, replies), execute, max_turns=10,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        compact_threshold_tokens=0, context_tokens=20_000, summarize=summarize,
    )
    assert max(c["prompt"] for c in calls) > 20_000  # really would have overflowed
    assert summarized_segments == []  # disabled at 0: summarizer never called
    assert '"kind": "compact"' not in (tmp_path / "t.jsonl").read_text()


def test_context_stop_when_even_minimal_history_cannot_fit(tmp_path: Path):
    calls: list[dict] = []
    _, execute = recorder()
    result = brain.run(
        "task", _usage_chat(calls, ['done "never sent"']), execute, max_turns=5,
        trace_path=tmp_path / "t.jsonl",
        compact_threshold_tokens=100, context_tokens=100,
    )
    assert result.stopped == "context"
    assert calls == []  # stopped before sending a request the server would reject
    assert '"reason": "context"' in (tmp_path / "t.jsonl").read_text()


def test_headroom_trigger_compacts_before_send_on_planned_max_tokens(tmp_path: Path):
    # The 161420 shape: last_prompt 30,357 (< 40,000 threshold, prompt+margin
    # < ctx) + planned 32,768 already exceeds the 57,344 window - only the
    # headroom trigger can fire, and it must fire BEFORE that send.
    import copy

    # Framed turns first (real prompt growth, no early headroom fire),
    # then the server reports 30,357: 30357 + 32768 + margin >= 57344
    # while 30357 alone is under the 40,000 threshold and prompt+margin
    # alone fits - headroom is the ONLY trigger that can fire.
    prompts = [3_000, 6_000, 9_000, 12_000, 15_000, 18_000, 30_357, 9_000]
    keys = ["return", "tab", "space", "a", "b", "c", "d"]
    replies = [f"press {k}" for k in keys] + ['done "finished"']
    frames = [write_png(tmp_path / f"f{i}.png", color=(i * 37 % 256, 60, 60)) for i in range(12)]
    frames_iter = iter(frames)
    seen: list[list[dict]] = []
    calls = {"n": 0}

    def chat(messages, on_usage=None):
        seen.append(copy.deepcopy(messages))
        n = min(calls["n"], len(prompts) - 1)
        calls["n"] += 1
        if on_usage is not None:
            on_usage({"prompt_tokens": prompts[n], "completion_tokens": 10})
        return replies[min(n, len(replies) - 1)]

    segments = []

    def summarize(segment):
        segments.append(copy.deepcopy(segment))
        return "SUMMARY FACT: return opened the menu."

    _, execute = recorder()
    result = brain.run(
        "long framed task", chat, execute, max_turns=15,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(frames_iter),
        compact_threshold_tokens=40_000, compact_keep_turns=1,
        context_tokens=57_344, planned_max_tokens=32_768,
        summarize=summarize,
    )
    assert result.summary == "finished"
    assert segments, "headroom compaction never summarized before the overflowing send"
    # The send after 30,357 was already compacted: summary marker in,
    # turn-1 reply out, kept tail (turn 7) verbatim.
    after = _text_of(seen[7])
    assert "[context compacted: summary of" in after and "SUMMARY FACT" in after
    assistant_texts = [m["content"] for m in seen[7] if m.get("role") == "assistant"]
    assert assistant_texts == ["press d"]  # only the kept tail turn survives
    trace = (tmp_path / "t.jsonl").read_text()
    compacts = [ln for ln in trace.splitlines() if '"kind": "compact"' in ln]
    assert compacts and '"trigger": "headroom"' in compacts[0]
    assert '"planned_max_tokens": 32768' in compacts[0]
    assert '"prompt_tokens_before": 30357' in compacts[0]
    assert '"tier": "summarize_then_drop"' in compacts[0]


def test_fit_cap_binding_is_traced(tmp_path: Path):
    calls = {"n": 0}

    def chat(messages, on_usage=None, on_timings=None):
        calls["n"] += 1
        if on_usage is not None:
            on_usage({"prompt_tokens": 100, "completion_tokens": 5})
        if on_timings is not None and calls["n"] == 1:
            on_timings({
                "fit_capped": True, "requested_max_tokens": 32768, "sent_max_tokens": 3920,
                "est_prompt_tokens": 52400, "context_tokens": 57344, "fit_margin_tokens": 1024,
            })
        return "press return" if calls["n"] == 1 else 'done "ok"'

    _, execute = recorder()
    brain.run("task", chat, execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "fit_cap"' in trace
    assert '"requested_max_tokens": 32768' in trace and '"sent_max_tokens": 3920' in trace


def _tool_call(call_id, name, arguments):
    import json as _json

    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": _json.dumps(arguments)},
    }


def test_duplicate_wait_same_turn_skipped(tmp_path: Path):
    # Diagnosis 2026-12-31: tool head duplicated one planned wait ×5-7 in a
    # single reply. Same-seconds waits repeated within one turn execute once.
    seen, execute = recorder()
    chat = scripted(['wait 5\nwait 5\nwait 3', 'done "ok"'])
    result = brain.run("load page", chat, execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    waits = [c for c in seen if c.verb == "wait"]
    assert [c.args["seconds"] for c in waits] == [5, 3]
    assert any("duplicate wait" in o for o in result.turns[0].observations)


def test_tool_mode_flow_records_and_history_shape(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append([dict(m) for m in messages])
        n = len(seen)
        if n == 1:
            return {"content": "", "tool_calls": [_tool_call("c1", "open", {"name": "calculator"})]}
        if n == 2:
            return {"content": "", "tool_calls": [_tool_call("c2", "click", {"x": 500, "y": 500})]}
        return {"content": "", "tool_calls": [_tool_call("c3", "done", {"summary": "computed"})]}

    rec, execute = recorder()
    result = brain.run("compute", chat, execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    assert [c.verb for c in rec] == ["open", "click", "done"]
    assert result.done_claimed and result.stopped == "done_unverified"
    # Turn 3's request must carry assistant tool_calls + tool results w/ ids.
    turn3 = seen[2]
    tool_msgs = [m for m in turn3 if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["c1", "c2"]
    assert any(m.get("tool_calls") for m in turn3 if m.get("role") == "assistant")


def test_tool_mode_malformed_arguments_feedback(tmp_path: Path):
    seen = []

    def chat(messages):
        seen.append([dict(m) for m in messages])
        if len(seen) == 1:
            return {"content": "", "tool_calls": [
                {"id": "b1", "type": "function",
                 "function": {"name": "click", "arguments": "{bad json"}}]}
        return {"content": "", "tool_calls": [_tool_call("b2", "done", {"summary": "recovered"})]}

    rec, execute = recorder()
    result = brain.run(
        "compute", chat, DryRun(tmp_path / "t.jsonl").run, max_turns=5, answer_allowed=True
    )
    assert result.done_claimed
    tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
    assert tool_msgs and "ERROR" in tool_msgs[0]["content"]


def test_tool_mode_text_reply_answers_when_allowed():
    def chat(messages):
        return {"content": "The answer is four.", "tool_calls": []}

    _, execute = recorder()
    result = brain.run("what is 2+2?", chat, execute, max_turns=3, answer_allowed=True)
    assert result.stopped == "answer" and result.summary == "The answer is four."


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
    assert result.done_claimed and result.stopped == "done_unverified"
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
    # First done is refused (click errored, unacknowledged); the ack re-send ends it.
    # initial_frame=False: HI-16 default-on would otherwise capture up front.
    replies = iter(['click a b\ndone "nothing"', 'done "click failed"'])
    brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=3,
              capture=lambda: tmp_path / "f.png", initial_frame=False)
    assert slept == []


def test_done_and_errors_are_not_followed_by_a_capture(tmp_path: Path):
    pngs = []

    def capture():
        pngs.append(1)
        return tmp_path / "f.png"

    replies = iter(["click a b\ndone \"nothing\"", 'done "click failed"'])

    # initial_frame=False (HI-16): no up-front capture pollutes the count.
    result = brain.run("x", lambda m: next(replies), lambda cmd: "recorded", max_turns=3,
                       capture=capture, initial_frame=False)
    assert result.done_claimed and result.stopped == "done_unverified"  # HI-09 trust
    assert pngs == []  # click a b has a parse error; done never triggers a capture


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


def test_traversal_prompt_appends_rules_only_when_set(tmp_path: Path):
    systems = []

    def chat(messages):
        systems.append(messages[0]["content"])
        return 'done "ok"'

    _, execute = recorder()
    brain.run("sweep the list", chat, execute, max_turns=2, trace_path=tmp_path / "t.jsonl")
    assert "systematic sweep" not in systems[0]
    brain.run(
        "sweep the list", chat, execute, max_turns=2, trace_path=tmp_path / "t2.jsonl",
        traversal_prompt=True,
    )
    assert "systematic sweep" in systems[1] and "identical to one you already saw" in systems[1]
    assert '"traversal_prompt": true' in (tmp_path / "t2.jsonl").read_text()


def test_cycle_memory_flags_nonconsecutive_frame_revisit(tmp_path: Path, monkeypatch):
    # REPEAT-EXP-2: A -> B -> A. Turn 3 revisits turn 1 (lag 2): the
    # consecutive-command/unchanged-frame breakers cannot see this shape.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = [
        write_png(tmp_path / "a1.png", color=(0, 0, 0)),
        write_png(tmp_path / "b.png", color=(255, 255, 255)),
        write_png(tmp_path / "a2.png", color=(0, 0, 0)),
    ]
    it = iter(frames)
    seen_msgs = []

    def chat(messages):
        seen_msgs.append([dict(m) for m in messages])
        return [f"click {i} {i}" for i in (1, 2, 3)][len(seen_msgs) - 1] if len(seen_msgs) <= 3 else 'done "ok"'

    _, execute = recorder()
    result = brain.run(
        "loop", chat, execute, max_turns=5, trace_path=tmp_path / "t.jsonl",
        capture=lambda: next(it), initial_frame=False, cycle_memory=True,
        done_check=lambda s, t: True,
    )
    assert result.done
    joined = "\n".join(str(m.get("content", "")) for m in seen_msgs[3])
    assert "CYCLE MEMORY" in joined and "identical to the screen at turn(s) 1" in joined
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "cycle_revisit"' in trace and '"matches": [1]' in trace
    assert '"cycle_revisits": 1' in trace


def test_cycle_memory_off_by_default_and_consecutive_not_flagged(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    # Same frame twice in a row (lag 1): existing same-frame streak domain,
    # never a CYCLE MEMORY revisit; and with the flag off nothing is traced.
    frames = [
        write_png(tmp_path / "a1.png", color=(0, 0, 0)),
        write_png(tmp_path / "a2.png", color=(0, 0, 0)),
        write_png(tmp_path / "b.png", color=(255, 255, 255)),
    ]
    for label, kwargs in (("off", {}), ("on", {"cycle_memory": True})):
        it = iter(frames)
        replies = iter(["click 1 1", "click 2 2", "click 3 3", 'done "ok"'])
        _, execute = recorder()
        brain.run(
            "loop", lambda m: next(replies), execute, max_turns=5,
            trace_path=tmp_path / f"t-{label}.jsonl", capture=lambda: next(it),
            initial_frame=False, done_check=lambda s, t: True, **kwargs,
        )
        assert "CYCLE MEMORY" not in (tmp_path / f"t-{label}.jsonl").read_text()


def test_settle_s_overrides_default_settle(tmp_path: Path, monkeypatch):
    slept = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: slept.append(s))
    replies = iter(["click 1 2", 'done "ok"'])
    brain.run(
        "t", lambda m: next(replies), lambda cmd: "executed", max_turns=3,
        capture=lambda: write_png(tmp_path / "f.png"), initial_frame=False, settle_s=2.5,
    )
    assert slept == [2.5]


def _checker_png(path: Path) -> Path:
    im = Image.new("RGB", (256, 256))
    px = im.load()
    for y in range(256):
        for x in range(256):
            px[x, y] = (255, 255, 255) if (x // 16 + y // 16) % 2 else (0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def test_settle_until_stable_skips_flat_loading_then_sends_content(tmp_path: Path, monkeypatch):
    # Round-2 lever (a): solid (gradient ~0) polls look like a static skeleton:
    # stable alone must NOT stop the poll; the checkerboard (content) must.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    taken: list[Path] = []
    seq = [lambda p: write_png(p, color=(0, 0, 0))] * 6 + [lambda p: _checker_png(p)] * 6

    def capture():
        png = tmp_path / f"f{len(taken)}.png"
        seq[len(taken)](png)
        taken.append(png)
        return png

    seen_msgs = []

    def chat(messages):
        seen_msgs.append([dict(m) for m in messages])
        return "click 1 1" if len(seen_msgs) == 1 else 'done "ok"'

    _, execute = recorder()
    brain.run(
        "t", chat, execute, max_turns=3, capture=capture, initial_frame=False,
        settle_until_stable_s=10.0, settle_quiet_s=0.8, settle_min_gradient=4.5,
        trace_path=tmp_path / "t.jsonl",
    )
    # Polls: solid captures kept polling past quiet (gradient gate), stopped
    # only on the checkerboard; the SENT frame (trace) is the checkerboard.
    trace = (tmp_path / "t.jsonl").read_text()
    sent = [ln for ln in trace.splitlines() if '"kind": "frame"' in ln]
    assert sent and taken[-1].name.split(".")[0] in sent[-1]
    assert len(taken) >= 8  # >6 solids + at least 2 checker polls to prove stability


def test_settle_until_stable_times_out_on_never_stable_screen(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    taken = []

    def capture():
        png = tmp_path / f"f{len(taken)}.png"
        write_png(png, color=(0, 0, 0) if len(taken) % 2 else (255, 255, 255))
        taken.append(png)
        return png

    replies = iter(["click 1 1", 'done "ok"'])
    result = brain.run(
        "t", lambda m: next(replies), lambda cmd: "executed", max_turns=3,
        capture=capture, initial_frame=False,
        settle_until_stable_s=2.0, settle_quiet_s=0.8,
    )
    assert result.done_claimed  # bounded wait still sends the last frame
    assert len(taken) == 5  # 2.0s / 0.4s polls, then bound


def test_settle_until_stable_off_keeps_single_capture(tmp_path: Path, monkeypatch):
    slept = []
    monkeypatch.setattr(brain.time, "sleep", lambda s: slept.append(s))
    captures = []

    def capture():
        captures.append(1)
        return write_png(tmp_path / "f.png")

    replies = iter(["click 1 1", 'done "ok"'])
    brain.run("t", lambda m: next(replies), lambda cmd: "executed", max_turns=3,
              capture=capture, initial_frame=False)
    assert captures == [1] and slept == [0.5]  # historical behaviour untouched


def test_numbers_first_prompt_appends_rules_only_when_set(tmp_path: Path):
    systems = []

    def chat(messages):
        systems.append(messages[0]["content"])
        return 'done "ok"'

    _, execute = recorder()
    brain.run("sweep", chat, execute, max_turns=2, trace_path=tmp_path / "t.jsonl")
    assert "Numbers-first" not in systems[0]
    brain.run("sweep", chat, execute, max_turns=2, trace_path=tmp_path / "t2.jsonl",
              numbers_first_prompt=True)
    assert "Numbers-first rules" in systems[1] and "ALREADY visible" in systems[1]
    assert '"numbers_first_prompt": true' in (tmp_path / "t2.jsonl").read_text()


def test_settle_poll_retries_transient_capture_failures(tmp_path: Path, monkeypatch):
    # R2 screening: rapid settle polls stormed the VM screenshot endpoint
    # (OSWorldCaptureError). Within the bound, failures retry, not kill.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def capture():
        calls["n"] += 1
        if calls["n"] <= 2:
            raise RuntimeError("screenshot endpoint down")
        return write_png(tmp_path / f"f{calls['n']}.png")

    replies = iter(["click 1 1", 'done "ok"'])
    result = brain.run(
        "t", lambda m: next(replies), lambda cmd: "executed", max_turns=3,
        capture=capture, initial_frame=False,
        settle_until_stable_s=5.0, settle_quiet_s=0.8,
    )
    assert result.done_claimed and calls["n"] >= 4  # 2 failures + stable pair


def test_settle_polls_use_temp_paths_and_only_final_frame_persists(tmp_path: Path, monkeypatch):
    # Poll hygiene (161420 f0002...f0037 spam): path-aware captures get
    # TEMP paths for polls (deleted after), and exactly ONE persistent
    # capture (path=None) for the settled frame.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    poll_paths: list[Path] = []
    final_paths: list[Path] = []

    def capture(path=None):
        if path is not None:
            poll_paths.append(Path(path))
            if len(poll_paths) <= 3:
                return write_png(Path(path), color=(0, 0, 0))  # flat loading polls
            return _checker_png(Path(path))
        png = tmp_path / f"final-{len(final_paths)}.png"
        final_paths.append(png)
        return _checker_png(png)

    seen_msgs = []

    def chat(messages):
        seen_msgs.append([dict(m) for m in messages])
        return "click 1 1" if len(seen_msgs) == 1 else 'done "ok"'

    _, execute = recorder()
    brain.run(
        "t", chat, execute, max_turns=3, capture=capture, initial_frame=False,
        settle_until_stable_s=10.0, settle_quiet_s=0.8, settle_poll_s=0.4,
        settle_min_gradient=4.5, trace_path=tmp_path / "t.jsonl",
    )
    assert len(poll_paths) >= 5  # solids + checker pair to prove stability
    assert all(not p.exists() for p in poll_paths)  # every temp poll deleted
    assert len(final_paths) == 1 and final_paths[0].exists()  # only settled frame persists
    trace = (tmp_path / "t.jsonl").read_text()
    frame_lines = [ln for ln in trace.splitlines() if '"kind": "frame"' in ln]
    assert len(frame_lines) == 1 and final_paths[0].name in frame_lines[0]
    assert all(p.name not in trace for p in poll_paths)  # no poll path in trace


def test_cycle_block_refuses_action_after_threshold_revisits(tmp_path: Path, monkeypatch):
    # Round-4 lever (b): A B A B A - the 2nd revisit of A arms the block on
    # the click key that produced it; repeating that click is refused with a
    # visited-states list and never reaches the executor.
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = [
        write_png(tmp_path / "a1.png", color=(0, 0, 0)),
        write_png(tmp_path / "b1.png", color=(255, 255, 255)),
        write_png(tmp_path / "a2.png", color=(0, 0, 0)),
        write_png(tmp_path / "b2.png", color=(255, 255, 255)),
        write_png(tmp_path / "a3.png", color=(0, 0, 0)),
    ]
    it = iter(frames)
    seen_msgs = []

    def chat(messages):
        seen_msgs.append([dict(m) for m in messages])
        replies = ["click 100 100", "click 200 200", "click 100 100",
                   "click 200 200", "click 100 100", "click 100 100",
                   'done "click blocked by cycle-breaker error: finished honestly"']
        return replies[len(seen_msgs) - 1]

    rec, execute = recorder()
    result = brain.run(
        "loop", chat, execute, max_turns=10, trace_path=tmp_path / "t.jsonl",
        capture=lambda: next(it), initial_frame=False, cycle_memory=True,
        cycle_block_after=2, done_check=lambda s, t: True,
    )
    assert result.done
    assert [c.line for c in rec].count("click 100 100") == 3  # t5 armed it; t6 refused pre-executor
    joined = "\n".join(str(m.get("content", "")) for m in seen_msgs[6])
    assert "cycle-breaker" in joined and "Visited states" in joined
    trace = (tmp_path / "t.jsonl").read_text()
    assert '"kind": "cycle_block_armed"' in trace and '"kind": "cycle_block"' in trace
    assert '"cycle_blocks": 1' in trace


def _trace_entries(tmp_path: Path) -> list[dict]:
    import json

    return [json.loads(line) for line in (tmp_path / "t.jsonl").read_text().splitlines()]


def test_header_and_terminal_trace_entries(tmp_path: Path):
    seen, execute = recorder()
    result = brain.run("compute 2+2", scripted(['done "ok"']), execute, max_turns=5, trace_path=tmp_path / "t.jsonl", done_check=lambda s, t: True)  # HI-09 integration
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
        done_check=lambda s, t: True,  # HI-09 integration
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
            done_check=lambda s, t: True,  # HI-09 integration
        )
        return result, executed

    # Live: first click refused (frame sent back), then done executes.
    result, executed = run_case(live=True)
    assert result.done and executed == ["done"]
    assert "blind first click refused" in result.turns[0].observations[0]
    # DryRun: exempt - the click executes (eval tasks keep their semantics).
    result, executed = run_case(live=False)
    assert result.done and executed == ["click", "done"]


def _lat_records(path: Path):
    import json

    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_latency_sidecar_derived_with_brain_segments(tmp_path: Path):
    replies = ['open calculator\ntype "2+2"', 'done "ok"']
    seen, execute = recorder()
    result = brain.run("compute", scripted(replies), execute, max_turns=5, trace_path=tmp_path / "t.jsonl")
    assert result.done_claimed
    lat = tmp_path / "t.latency.jsonl"
    assert brain.latency_path_for(tmp_path / "t.jsonl") == lat
    records = _lat_records(lat)
    assert records[0]["kind"] == "header" and records[0]["v"] == 1
    turns = [r for r in records if r["kind"] == "turn"]
    assert [t["turn"] for t in turns] == [1, 2]
    t1 = turns[0]
    assert t1["harness_parse_ms"] is not None
    assert t1["harness_http_ms"] is not None  # brain fallback around chat
    assert t1["settle_ms"] is None and t1["capture_ms"] is None  # absent != 0
    assert t1["compact_ms"] is not None and t1["harness_queue_wait_ms"] is not None
    assert [c["verb"] for c in t1["commands"]] == ["open", "type"]
    assert all(c["executed"] and c["tool_exec_ms"] is not None for c in t1["commands"])
    assert t1["total_turn_wall_ms"] is not None and t1["unaccounted_ms"] is not None
    assert abs(t1["unaccounted_ms"]) < 50  # partition sanity (scripted chat)
    assert turns[1]["idle_gap_ms"] is not None
    assert turns[1]["commands"][0]["verb"] == "done"


def test_latency_turn0_and_settle_capture_segments(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    frames = [write_png(tmp_path / f"f{i}.png", color=(i * 10, 0, 0)) for i in range(3)]
    it = iter(frames)
    replies = iter(["click 10 10", 'done "ok"'])
    brain.run(
        "t", lambda m: next(replies), lambda cmd: "ok", max_turns=3,
        trace_path=tmp_path / "t.jsonl", capture=lambda: next(it),
        settle_until_stable_s=None, settle_s=0.01,
    )
    turns = [r for r in _lat_records(tmp_path / "t.latency.jsonl") if r["kind"] == "turn"]
    assert turns[0]["turn"] == 0 and turns[0]["capture_n"] == 1 and turns[0]["send_ns"] is None
    assert turns[1]["settle_ms"] is not None and turns[1]["capture_n"] == 1
    assert turns[1]["capture_ms"] is not None and turns[1]["history_ms"] is not None


def test_latency_provider_timings_copied_verbatim(tmp_path: Path):
    import time as _time

    def chat(messages, on_usage=None, on_timings=None):
        if on_timings is not None:
            now = _time.monotonic_ns()
            on_timings({
                "send_ns": now, "recv_ns": now + 5_000_000,
                "client_prep_ms": 0.25, "harness_http_ms": 4.5, "attempts": 1,
                "retry_wait_ms": 0, "server_prompt_ms": 2.0, "server_predicted_ms": 1.5,
                "prompt_n": 10, "cache_n": 3, "predicted_n": 4,
                "draft_n": 5, "draft_n_accepted": 4, "prompt_tokens": 13,
            })
        return 'done "ok"'

    brain.run("t", chat, lambda cmd: "ok", max_turns=2, trace_path=tmp_path / "t.jsonl")
    turn = [r for r in _lat_records(tmp_path / "t.latency.jsonl") if r["kind"] == "turn"][0]
    assert turn["server_prompt_ms"] == 2.0 and turn["server_predicted_ms"] == 1.5
    assert turn["server_residual_ms"] == 1.0  # 4.5 - 2.0 - 1.5
    assert turn["prompt_n"] == 10 and turn["cache_n"] == 3 and turn["prompt_tokens"] == 13
    assert turn["harness_http_ms"] == 4.5 and turn["client_prep_ms"] == 0.25


def test_latency_explicit_path_and_no_trace(tmp_path: Path):
    # Explicit path works with no trace; no path at all changes nothing.
    out = tmp_path / "custom.latency.jsonl"
    result = brain.run(
        "t", scripted(['done "ok"']), lambda cmd: "ok", max_turns=2, latency_path=out,
    )
    assert result.done_claimed
    assert [r["kind"] for r in _lat_records(out)] == ["header", "turn"]
