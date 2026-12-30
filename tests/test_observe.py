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

    from freefall.restore_token import RestoreTokenStore

    result = asyncio.run(
        observe._screenshot(FakeConn(), target, token_store=RestoreTokenStore(tmp_path / "state" / "tok.json"))
    )
    assert result == target
    assert len(calls) == 1
    method, args, options, timeout_s = calls[0]
    assert timeout_s == 15.0  # non-interactive: not the 300s consent timeout (F7)
    assert (method, args) == ("screenshot", ("",))
    assert options["interactive"].value is False
    assert "handle_token" not in options  # added by PortalConnection.request
    assert target.read_bytes() == PNG
    assert not saved.exists()


def _png(path: Path, color, size=(256, 256), pokes=()) -> Path:
    from PIL import Image

    im = Image.new("RGB", size, color)
    for x, y in pokes:
        im.putpixel((x, y), (255, 255, 255))
    im.save(path)
    return path


def test_frame_fingerprint_downscales_16x(tmp_path: Path):
    png = _png(tmp_path / "a.png", (10, 20, 30), size=(320, 160))
    fp = observe.frame_fingerprint(png)
    assert fp is not None
    assert fp[0] == 20 and fp[1] == 10 and len(fp[2]) == 20 * 10 * 3


def test_frame_diff_ignores_encoder_noise_but_not_real_change(tmp_path: Path):
    a = _png(tmp_path / "a.png", (10, 20, 30))
    noisy = _png(tmp_path / "b.png", (10, 20, 30), pokes=[(0, 0), (100, 100), (255, 255)])
    assert a.read_bytes() != noisy.read_bytes()  # exact hash would call these changed
    fa, fb = observe.frame_fingerprint(a), observe.frame_fingerprint(noisy)
    frac = observe.frame_change_fraction(fa, fb)
    assert frac is not None and frac <= observe.FRAME_UNCHANGED_THRESHOLD

    white = _png(tmp_path / "c.png", (245, 255, 255))
    frac = observe.frame_change_fraction(fa, observe.frame_fingerprint(white))
    assert frac is not None and frac == 1.0


def test_frame_diff_undecodable_or_size_mismatch_is_not_comparable(tmp_path: Path):
    fake = tmp_path / "fake.png"
    fake.write_bytes(b"\x89PNG not an image")
    assert observe.frame_fingerprint(fake) is None
    small = observe.frame_fingerprint(_png(tmp_path / "s.png", (0, 0, 0), size=(128, 128)))
    big = observe.frame_fingerprint(_png(tmp_path / "b.png", (0, 0, 0)))
    assert observe.frame_change_fraction(small, big) is None
    assert observe.frame_change_fraction(None, big) is None


def test_screen_size_reads_the_png_header(tmp_path: Path):
    png = tmp_path / "s.png"
    header = b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + (2560).to_bytes(4, "big") + (1600).to_bytes(4, "big")
    png.write_bytes(header)
    assert observe.screen_size(png) == (2560, 1600)
