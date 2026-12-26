from dbus_next import Variant

from freefall.desktop import SHIFT, _handle, char_events, key_events, keysym


def test_keysym_names_and_single_chars():
    assert keysym("return") == 0xFF0D
    assert keysym("ctrl") == 0xFFE3
    assert keysym("a") == ord("a")


def test_key_chord_presses_modifier_then_key_then_releases():
    assert key_events("ctrl+a") == [
        (0xFFE3, 1),
        (ord("a"), 1),
        (ord("a"), 0),
        (0xFFE3, 0),
    ]


def test_key_single():
    assert key_events("return") == [(0xFF0D, 1), (0xFF0D, 0)]


def test_hold_alt_multi_tab_chord_holds_modifier_across_taps():
    # alt+tab+tab: Alt held down across two Tab taps (window switcher walk
    # to the third window) — events: alt down, tab taps pressed/released,
    # alt released LAST.
    alt, tab = 0xFFE9, 0xFF09
    assert key_events("alt+tab+tab") == [
        (alt, 1), (tab, 1), (tab, 1), (tab, 0), (tab, 0), (alt, 0),
    ]


def test_super_tap_is_press_and_release():
    assert key_events("super") == [(0xFFEB, 1), (0xFFEB, 0)]


def test_char_events_plain():
    assert char_events("2") == [(ord("2"), 1), (ord("2"), 0)]


def test_char_events_shifts_for_plus():
    assert char_events("+") == [(SHIFT, 1), (ord("="), 1), (ord("="), 0), (SHIFT, 0)]


def test_char_events_uppercase():
    assert char_events("A") == [(SHIFT, 1), (ord("a"), 1), (ord("a"), 0), (SHIFT, 0)]


def test_handle_accepts_string_and_object_path_variants():
    assert _handle({"session_handle": Variant("s", "/org/x")}, "session_handle") == "/org/x"
    assert _handle({"session_handle": Variant("o", "/org/x")}, "session_handle") == "/org/x"


def test_first_stream_reads_node_position_and_size():
    from freefall.desktop import _first_stream

    results = {
        "streams": Variant(
            "a(ua{sv})",
            [
                [
                    99,
                    {
                        "position": Variant("(ii)", [0, 0]),
                        "size": Variant("(ii)", [2560, 1600]),
                        "source_type": Variant("u", 1),
                    },
                ]
            ],
        )
    }
    assert _first_stream(results) == (99, (0, 0), (2560, 1600))
