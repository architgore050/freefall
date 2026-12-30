from freefall.commands import TOOLSETS, VERBS, WAIT_DEFAULT_S, WAIT_MAX_S, looks_like_keyname, parse
from freefall.prompt import SYSTEM


def test_click():
    (cmd,) = parse("click 100 200")
    assert cmd.ok and cmd.verb == "click" and cmd.args == {"x": 100, "y": 200}


def test_click_bracket_alias():
    # RSI-G1: ``click [x, y]`` / ``click(x, y)`` spellings canonicalize to the
    # plain click; bounds validation still applies.
    for line in ("click [100, 200]", "click(100, 200)", "click [100,200]"):
        (cmd,) = parse(line)
        assert cmd.ok and cmd.args == {"x": 100, "y": 200}, line
    (cmd,) = parse("click [1001, 200]")
    assert cmd.error and cmd.error_kind == "out-of-range"
    (cmd,) = parse("click [100, 200]", ("scroll",))
    assert cmd.error and cmd.error_kind == "not-in-toolset"


def test_click_native_dialect_coordinate():
    # RSI-G1: Venus/Qwen native <tool_call> click block canonicalizes.
    reply = ("<tool_call>\n<function=click>\n<parameter=coordinate>\n"
             "[18, 18]\n</parameter>\n</function>\n</tool_call>")
    (cmd,) = parse(reply)
    assert cmd.ok and cmd.verb == "click" and cmd.args == {"x": 18, "y": 18}


def test_click_native_dialect_computer_use_and_xy_params():
    reply = ("<function=computer_use>\n<parameter=action>\nleft_click\n</parameter>\n"
             "<parameter=coordinate>\n[238, 470]\n</parameter>\n</function>")
    (cmd,) = parse(reply)
    assert cmd.ok and cmd.args == {"x": 238, "y": 470}
    reply2 = ("<tool_call>\n<function=click>\n<parameter=x>\n805,\n</parameter>\n"
              "<parameter=y>\n312\n</parameter>\n</function>\n</tool_call>")
    (cmd,) = parse(reply2)
    assert cmd.ok and cmd.args == {"x": 805, "y": 312}


def test_click_native_dialect_json_in_toolcall():
    (cmd,) = parse('<tool_call>\n{"action": "click", "x": 253, "y": 296}\n</tool_call>')
    assert cmd.ok and cmd.args == {"x": 253, "y": 296}


def test_native_dialect_unrecognized_left_as_error():
    # Other native functions are NOT guessed into commands (click-only scope).
    cmds = parse("<tool_call>\n<function=scroll>\n<parameter=direction>\ndown\n</parameter>\n</function>\n</tool_call>")
    assert all(not c.ok for c in cmds)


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


def test_scroll_default_ticks():
    (cmd,) = parse("scroll down")
    assert cmd.ok and cmd.args == {"direction": "down", "ticks": 3}


def test_scroll_explicit_ticks():
    (cmd,) = parse("scroll up 10")
    assert cmd.ok and cmd.args == {"direction": "up", "ticks": 10}
    (cmd,) = parse("scroll left")
    assert cmd.ok and cmd.args == {"direction": "left", "ticks": 3}


def test_scroll_bad_direction_and_bounds():
    (cmd,) = parse("scroll sideways 3")
    assert cmd.error and "scroll down|up|left|right" in cmd.error
    (cmd,) = parse("scroll down 99")
    assert cmd.error and "out-of-range" in (cmd.error_kind or "")
    (cmd,) = parse("scroll down lots")
    assert cmd.error and "must be an integer" in cmd.error
    (cmd,) = parse("scroll down 0")
    assert cmd.error
    (cmd,) = parse("scroll")
    assert cmd.error


def test_tool_schemas_cover_every_verb():
    from freefall.commands import TOOL_SCHEMAS, VERBS

    assert [s["function"]["name"] for s in TOOL_SCHEMAS] == list(VERBS)


def test_tool_call_click_and_bounds():
    from freefall.commands import command_from_tool_call

    cmd = command_from_tool_call("click", {"x": 500, "y": 250})
    assert cmd.ok and cmd.args == {"x": 500, "y": 250} and cmd.line == "click 500 250"
    cmd = command_from_tool_call("click", {"x": 1500, "y": 0})
    assert cmd.error and cmd.error_kind == "out-of-range"
    cmd = command_from_tool_call("click", {"x": "a", "y": 0})
    assert cmd.error and cmd.error_kind == "bad-args"


def test_tool_call_scroll_wait_type():
    from freefall.commands import command_from_tool_call

    cmd = command_from_tool_call("scroll", {"direction": "down", "ticks": 3})
    assert cmd.ok and cmd.args == {"direction": "down", "ticks": 3}
    cmd = command_from_tool_call("scroll", {"direction": "down"})
    assert cmd.ok and cmd.args["ticks"] == 3
    cmd = command_from_tool_call("wait", {"seconds": 99})
    assert cmd.error and cmd.error_kind == "out-of-range"
    cmd = command_from_tool_call("type", {"text": "return"})
    assert cmd.ok and cmd.warning == "looks-like-keyname"
    cmd = command_from_tool_call("press", {"key": "ctrl+a"})
    assert cmd.ok and cmd.args == {"text": "ctrl+a"}


def test_tool_call_unknown_and_toolset():
    from freefall.commands import command_from_tool_call

    cmd = command_from_tool_call("frobnicate", {"x": 1})
    assert cmd.error and cmd.error_kind == "unknown-verb"
    cmd = command_from_tool_call("click", {"x": 1, "y": 2}, allowed=("open", "done"))
    assert cmd.error and cmd.error_kind == "not-in-toolset"
    cmd = command_from_tool_call("click", None)
    assert cmd.error and cmd.error_kind == "bad-args"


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


# HI-13/HI-22/HI-19P1 hardening (W5)


def test_click_grid_edges_are_in_range():
    for line in ("click 0 0", "click 1000 1000", "click 0 1000"):
        (cmd,) = parse(line)
        assert cmd.ok and cmd.error_kind is None, line


def test_click_out_of_range_is_a_named_hard_error():
    for line in ("click 1001 5", "click -1 5", "click 5 1001", "click 99999 99999"):
        (cmd,) = parse(line)
        assert not cmd.ok and cmd.error_kind == "out-of-range", line
        assert "0-1000" in cmd.error


def test_error_kinds_are_machine_readable():
    assert parse("frobnicate now")[0].error_kind == "unknown-verb"
    assert parse("click a b")[0].error_kind == "bad-args"
    assert parse("click 100")[0].error_kind == "bad-args"
    assert parse("type")[0].error_kind == "bad-args"
    assert parse("click 1 2", TOOLSETS["restricted"])[0].error_kind == "not-in-toolset"
    assert parse("click 100 200")[0].error_kind is None


def test_type_of_a_key_name_executes_with_flag_never_rejected():
    (cmd,) = parse('type "return"')
    assert cmd.ok and cmd.args == {"text": "return"}  # still types literally
    assert cmd.warning == "looks-like-keyname"
    assert parse('type "Return"')[0].warning == "looks-like-keyname"
    assert parse('type "ctrl+a"')[0].warning == "looks-like-keyname"
    assert parse("press return")[0].warning is None


def test_type_of_literal_text_is_not_flagged():
    assert parse('type "return to sender"')[0].warning is None
    assert parse('type "2+2"')[0].warning is None
    assert parse('type "hello"')[0].warning is None
    assert looks_like_keyname("tab") and not looks_like_keyname("table")
    assert looks_like_keyname("alt+tab") and not looks_like_keyname("a+b")


def test_errored_done_does_not_stop_parsing():
    cmds = parse("done\npress return")
    assert [c.verb for c in cmds] == ["done", "press"]
    assert not cmds[0].ok and cmds[0].error_kind == "bad-args"
    assert cmds[1].ok


def test_prompt_teaches_press_not_type_a_key_name():
    sentence = "never type a key's name"
    assert sentence in SYSTEM
