from freefall.commands import parse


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
