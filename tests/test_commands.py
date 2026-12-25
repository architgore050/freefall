from freefall.commands import TOOLSETS, looks_like_keyname, parse
from freefall.prompt import SYSTEM, SYSTEM_LIVE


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
    assert sentence in SYSTEM and sentence in SYSTEM_LIVE
