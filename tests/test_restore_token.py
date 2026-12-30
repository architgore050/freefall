"""Restore-token persistence (F7/HI-12) against a fake portal connection.

Covers: token persisted (0600/0700, separate keys), presented on the next
session, rotated to the token returned at Start, corrupt file ignored and
cleared, and a token restoring a non-monitor stream discarded + retried
once fresh. Token values must never appear in printed output.
"""

import asyncio
import stat
from pathlib import Path

import pytest
from dbus_next import Variant

from freefall import desktop, observe
from freefall.restore_token import KEY_REMOTE_DESKTOP, KEY_SCREENSHOT, RestoreTokenStore


@pytest.fixture()
def store(tmp_path: Path) -> RestoreTokenStore:
    return RestoreTokenStore(tmp_path / "state" / "portal-restore-token.json")


def test_store_roundtrip_0600_in_0700_dir(store: RestoreTokenStore):
    store.save(KEY_REMOTE_DESKTOP, "rd-token")
    store.save(KEY_SCREENSHOT, "shot-token")
    assert store.load(KEY_REMOTE_DESKTOP) == "rd-token"
    assert store.load(KEY_SCREENSHOT) == "shot-token"  # keys stay separate
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.path.parent.stat().st_mode) == 0o700


def test_store_corrupt_file_is_ignored_then_repaired(store: RestoreTokenStore):
    store.path.parent.mkdir(parents=True)
    store.path.write_text("{not json")
    assert store.load(KEY_REMOTE_DESKTOP) is None
    store.path.write_text('["a", "list"]')
    assert store.load(KEY_REMOTE_DESKTOP) is None
    store.path.write_text('{"remotedesktop": 42}')
    assert store.load(KEY_REMOTE_DESKTOP) is None  # mistyped value ignored
    store.save(KEY_REMOTE_DESKTOP, "fresh")
    assert store.load(KEY_REMOTE_DESKTOP) == "fresh"
    store.clear(KEY_REMOTE_DESKTOP)
    assert store.load(KEY_REMOTE_DESKTOP) is None


def test_store_clear_all_removes_file(store: RestoreTokenStore):
    store.save(KEY_REMOTE_DESKTOP, "rd-token")
    store.clear()
    assert store.load(KEY_REMOTE_DESKTOP) is None
    assert not store.path.exists()


# -- fake RemoteDesktop portal ----------------------------------------------


class _FakeSessionIface:
    async def call_close(self):
        return None


class _FakeProxy:
    def get_interface(self, name):
        return _FakeSessionIface() if name.endswith(".Session") else object()


class FakeDesktopConn:
    """Scripted Start results; records every select_devices option set."""

    def __init__(self, start_results):
        self._starts = list(start_results)
        self.select_devices_options = []
        self.closed = 0

    async def proxy(self, name, path):
        return _FakeProxy()

    def disconnect(self):
        pass

    def next_token(self):
        return "tok"

    async def request(self, iface, method, *args, options=None, timeout_s=300.0):
        if method == "create_session":
            return {"session_handle": Variant("o", "/org/freedesktop/portal/desktop/requests/x/y")}
        if method == "select_devices":
            self.select_devices_options.append(options)
            return {}
        if method == "select_sources":
            return {}
        if method == "start":
            assert timeout_s == 600.0  # consent wait budget (F7 live rule)
            return self._starts.pop(0)
        raise AssertionError(method)


def _start_result(new_token=None, source_type=1):
    results = {
        "streams": Variant(
            "a(ua{sv})",
            [[7, {
                "position": Variant("(ii)", [0, 0]),
                "size": Variant("(ii)", [2560, 1600]),
                "source_type": Variant("u", source_type),
            }]],
        )
    }
    if new_token:
        results["restore_token"] = Variant("s", new_token)
    return results


def _open_desktop(monkeypatch, conn, store):
    async def fake_connect():
        return conn

    monkeypatch.setattr(desktop.PortalConnection, "connect", fake_connect)
    desk = desktop.Desktop(token_store=store)
    try:
        desk.open()
    finally:
        desk.close()
    return desk


def test_desktop_persists_then_reuses_and_rotates_token(monkeypatch, store, capsys):
    # Session 1: nothing stored -> persist_mode requested, no token sent;
    # the returned token is persisted (and never printed).
    conn1 = FakeDesktopConn([_start_result(new_token="tok-1")])
    _open_desktop(monkeypatch, conn1, store)
    (opts,) = conn1.select_devices_options
    assert opts["persist_mode"].value == 2
    assert "restore_token" not in opts
    assert store.load(KEY_REMOTE_DESKTOP) == "tok-1"

    # Session 2 (new Desktop/process shape): stored token presented, the
    # fresh token from Start replaces it (single-use rotation).
    conn2 = FakeDesktopConn([_start_result(new_token="tok-2")])
    _open_desktop(monkeypatch, conn2, store)
    (opts2,) = conn2.select_devices_options
    assert opts2["restore_token"].value == "tok-1"
    assert store.load(KEY_REMOTE_DESKTOP) == "tok-2"

    out = capsys.readouterr().out
    assert "tok-1" not in out and "tok-2" not in out


def test_desktop_non_monitor_restored_stream_discards_token_and_retries_fresh(monkeypatch, store):
    store.save(KEY_REMOTE_DESKTOP, "stale")
    # Token restores a window stream (source_type 2): discard, retry once
    # with no token (normal prompt path); the fresh Start rotates in tok-3.
    conn = FakeDesktopConn([
        _start_result(new_token="should-not-stick", source_type=2),
        _start_result(new_token="tok-3"),
    ])
    _open_desktop(monkeypatch, conn, store)
    assert len(conn.select_devices_options) == 2
    assert conn.select_devices_options[0]["restore_token"].value == "stale"
    assert "restore_token" not in conn.select_devices_options[1]
    assert store.load(KEY_REMOTE_DESKTOP) == "tok-3"


def test_desktop_presented_token_without_replacement_is_cleared(monkeypatch, store):
    store.save(KEY_REMOTE_DESKTOP, "consumed")
    conn = FakeDesktopConn([_start_result(new_token=None)])
    _open_desktop(monkeypatch, conn, store)
    assert store.load(KEY_REMOTE_DESKTOP) is None


# -- fake Screenshot portal ---------------------------------------------------


PNG = b"\x89PNG\r\n\x1a\nfake"


def _shot_conn(saved: Path, returned_token=None):
    class FakeConn:
        async def proxy(self, name, path):
            class FakeProxy:
                def get_interface(self, name):
                    return object()

            return FakeProxy()

        async def request(self, iface, method, *args, options=None, timeout_s=300.0):
            self.seen_options = options
            results = {"uri": Variant("s", saved.as_uri())}
            if returned_token:
                results["restore_token"] = Variant("s", returned_token)
            return results

    return FakeConn()


def test_screenshot_presents_and_rotates_token_when_returned(tmp_path: Path, store: RestoreTokenStore):
    store.save(KEY_SCREENSHOT, "shot-1")
    saved = tmp_path / "Screenshot.png"
    saved.write_bytes(PNG)
    target = tmp_path / "frame.png"
    conn = _shot_conn(saved, returned_token="shot-2")
    asyncio.run(observe._screenshot(conn, target, token_store=store))
    assert conn.seen_options["restore_token"].value == "shot-1"
    assert conn.seen_options["interactive"].value is False
    assert store.load(KEY_SCREENSHOT) == "shot-2"
    assert target.read_bytes() == PNG


def test_screenshot_without_returned_token_leaves_stored_as_is(tmp_path: Path, store: RestoreTokenStore):
    # Current GNOME Screenshot returns no restore_token: stored value stays.
    store.save(KEY_SCREENSHOT, "shot-1")
    saved = tmp_path / "Screenshot.png"
    saved.write_bytes(PNG)
    conn = _shot_conn(saved, returned_token=None)
    asyncio.run(observe._screenshot(conn, tmp_path / "frame.png", token_store=store))
    assert store.load(KEY_SCREENSHOT) == "shot-1"


def test_screenshot_without_stored_token_sends_none(tmp_path: Path, store: RestoreTokenStore):
    saved = tmp_path / "Screenshot.png"
    saved.write_bytes(PNG)
    conn = _shot_conn(saved)
    asyncio.run(observe._screenshot(conn, tmp_path / "frame.png", token_store=store))
    assert "restore_token" not in conn.seen_options
