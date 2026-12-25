from freefall.commands import TOOLSETS, VERBS, WAIT_DEFAULT_S, WAIT_MAX_S, parse


def test_click():
    (cmd,) = parse("click 100 200")
    assert cmd.ok and cmd.verb == "click" and cmd.args == {"x": 100, "y": 200}


def test_click_bad_coords():
    (cmd,) = parse("click a b")
    assert cmd.error and "integers" in cmd.error


def test_click_missing_arg():
    (cmd,) = parse("click 100")
    assert cmd.error and "click X Y" in cmd.error


def test_type_quoted():
    (cmd,) = parse('type "hello world"')
    assert cmd.ok and cmd.args == {"text": "hello world"}


def test_type_unquoted():
    (cmd,) = parse("type 2+2")
    assert cmd.ok and cmd.args == {"text": "2+2"}


def test_press():
    (cmd,) = parse("press ctrl+a")
    assert cmd.ok and cmd.args == {"text": "ctrl+a"}


def test_open():
    (cmd,) = parse("open calculator")
    assert cmd.ok and cmd.args == {"text": "calculator"}


def test_wait_default_and_explicit():
    (cmd,) = parse("wait")
    assert cmd.ok and cmd.verb == "wait" and cmd.args == {"seconds": WAIT_DEFAULT_S}
    (cmd,) = parse("wait 10")
    assert cmd.ok and cmd.args == {"seconds": 10}
    (cmd,) = parse("wait 2.5")
    assert cmd.ok and cmd.args == {"seconds": 2.5}
    (cmd,) = parse(f"wait {WAIT_MAX_S}")
    assert cmd.ok and cmd.args == {"seconds": WAIT_MAX_S}


def test_wait_out_of_bounds_is_an_error_not_a_clamp():
    for line in ("wait 0", "wait -1", "wait abc", "wait 1 2", "wait nan", "wait inf"):
        (cmd,) = parse(line)
        assert cmd.error and cmd.verb == "wait", line
    (cmd,) = parse(f"wait {WAIT_MAX_S + 1}")
    assert cmd.error and str(WAIT_MAX_S) in cmd.error


def test_wait_is_in_both_toolsets():
    assert "wait" in VERBS
    assert "wait" in TOOLSETS["full"] and "wait" in TOOLSETS["restricted"]
    assert parse("wait 3", TOOLSETS["restricted"])[0].ok


def test_say():
    (cmd,) = parse('say "working on it"')
    assert cmd.ok and cmd.args == {"text": "working on it"}


def test_done_stops_parsing():
    cmds = parse('press return\ndone "result is 4"\ntype never')
    assert [c.verb for c in cmds] == ["press", "done"]


def test_unknown_verb():
    (cmd,) = parse("frobnicate now")
    assert cmd.error and "unknown command" in cmd.error


def test_empty_and_prose_lines_skipped():
    assert parse("") == []
    assert parse("\n\n") == []


def test_fenced_block_unwrapped():
    cmds = parse('```\nopen calculator\ntype "2+2"\n```')
    assert [c.verb for c in cmds] == ["open", "type"]


# HI-17 CPU slice: live-grammar accounting mirrors the shipped parser.
from freefall.grounding import live_grammar_hit, parse_live_click, rescore_records


def test_live_click_plain_fenced_and_mixed():
    assert parse_live_click("click 100 200") == (100, 200)
    assert parse_live_click("```\nclick 100 200\n```") == (100, 200)
    assert parse_live_click("I will click now\nclick 100 200") == (100, 200)


def test_live_click_first_of_multi_and_range():
    assert parse_live_click("click 1 2\nclick 3 4") == (1, 2)
    assert parse_live_click("click 1001 2") is None
    assert parse_live_click("click -1 2") is None
    assert parse_live_click("click 2000 5\nclick 10 10") == (10, 10)


def test_live_click_rejects_bench_json_and_garbage():
    assert parse_live_click('{"action": "click", "x": 100, "y": 200}') is None
    assert parse_live_click("click a b") is None
    assert parse_live_click("") is None


def test_live_grammar_hit_and_rescore():
    assert live_grammar_hit("click 500 500", (400, 400, 600, 600))
    assert not live_grammar_hit("click 500 500", (0, 0, 100, 100))
    records = [
        {"raw": "click 500 500", "bbox": [400, 400, 600, 600], "status": "hit"},
        {"raw": '{"x": 500, "y": 500}', "bbox": [400, 400, 600, 600], "status": "hit"},
        {"raw": "click 500 500", "bbox": [400, 400, 600, 600], "status": "request_error"},
    ]
    out = rescore_records(records)
    assert out == {"n": 3, "live_parseable": 1, "live_hits": 1, "accuracy_live_grammar": 1 / 3}
