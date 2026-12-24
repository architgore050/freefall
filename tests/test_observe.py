import asyncio
from pathlib import Path

from dbus_next import Variant

from freefall import observe

PNG = b"\x89PNG\r\n\x1a\nfake"


def test_screenshot_is_non_interactive_and_the_file_is_moved(tmp_path: Path):
    saved = tmp_path / "Screenshot.png"
    saved.write_bytes(PNG)
    target = tmp_path / "frames" / "f1.png"
    calls = []

    class FakeIface:
        pass

    class FakeProxy:
        def get_interface(self, name):
            assert name == "org.freedesktop.portal.Screenshot"
            return FakeIface()

    class FakeConn:
        async def proxy(self, name, path):
            assert (name, path) == ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
            return FakeProxy()

        async def request(self, iface, method, *args, options=None, timeout_s=300.0):
            calls.append((method, args, options, timeout_s))
            return {"uri": Variant("s", saved.as_uri())}

    result = asyncio.run(observe._screenshot(FakeConn(), target))
    assert result == target
    assert len(calls) == 1
    method, args, options, timeout_s = calls[0]
    assert timeout_s == 15.0  # non-interactive: not the 300s consent timeout (F7)
    assert (method, args) == ("screenshot", ("",))
    assert options["interactive"].value is False
    assert "handle_token" not in options  # added by PortalConnection.request
    assert target.read_bytes() == PNG
    assert not saved.exists()


def test_screen_size_reads_the_png_header(tmp_path: Path):
    png = tmp_path / "s.png"
    header = b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + (2560).to_bytes(4, "big") + (1600).to_bytes(4, "big")
    png.write_bytes(header)
    assert observe.screen_size(png) == (2560, 1600)
