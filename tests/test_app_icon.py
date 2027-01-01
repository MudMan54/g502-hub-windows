"""The app's icon: a mouse (the rodent) running on a black tile, on the taskbar and in the tray,
and the EXE's .ico made from a still frame of the same drawing (gui/appmark.py, tools/make_icon.py)."""

import importlib.util
import struct
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

from g502hub import settings  # noqa: E402
from g502hub.gui import appmark, system  # noqa: E402
from test_windows import live_state, qapp, settle, windows  # noqa: E402,F401
from test_window_dpi import window  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
ICO = ROOT / "packaging" / "windows" / "g502hub.ico"


def entries(data):
    """(size, png bytes) of each image in an .ico."""
    _, kind, count = struct.unpack_from("<HHH", data, 0)
    assert kind == 1
    out = []
    for i in range(count):
        w, h, _, _, _, bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert w == h and bits == 32
        out.append((w or 256, data[offset:offset + length]))
    return out


def make_icon_tool():
    spec = importlib.util.spec_from_file_location("make_icon", ROOT / "tools" / "make_icon.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def test_the_icon_has_every_size_windows_asks_for(qapp):  # noqa: F811
    assert {s.width() for s in system.app_icon().availableSizes()} == set(appmark.ICON_SIZES)


def test_the_mark_is_a_grey_mouse_with_pink_ears_on_a_black_tile(qapp):  # noqa: F811
    image = appmark.mark_image(256)
    assert image.pixelColor(1, 1).alpha() == 0  # the tile's round corner
    for x, y in ((128, 6), (128, 250), (6, 128), (250, 128)):
        edge = image.pixelColor(x, y)
        assert edge.alpha() == 255 and edge.valueF() < 0.12  # black
    colors = [image.pixelColor(x, y) for x in range(0, 256, 2) for y in range(0, 256, 2)]

    def near(hex_color, tol=18):
        want = QColor(hex_color)
        return any(abs(c.red() - want.red()) < tol and abs(c.green() - want.green()) < tol
                   and abs(c.blue() - want.blue()) < tol for c in colors)
    assert near(appmark.PINK)  # ears, paws, tail
    assert any(c.hsvSaturationF() < 0.25 and 0.35 < c.valueF() < 0.8 for c in colors)  # grey-brown fur
    small = appmark.mark_image(16)
    assert any(small.pixelColor(x, 9).hsvSaturationF() < 0.3 for x in range(16))  # still a mouse at 16 px


def test_the_light_icon_is_a_white_tile_with_an_edge_and_an_outlined_mouse(qapp):  # noqa: F811
    image = appmark.mark_image(256, style="light")
    top = image.pixelColor(128, 8)
    assert top.alpha() == 255 and top.valueF() > 0.97 and top.hsvSaturationF() < 0.05  # white
    edge = image.pixelColor(0, 128)
    assert edge.alpha() > 100 and 0.6 < edge.valueF() < 0.85  # the grey edge, to show on a light taskbar
    dark = appmark.mark_image(256, style="dark")
    assert image.bits().tobytes() != dark.bits().tobytes()
    assert appmark.mark_image(64, style="nonsense").bits().tobytes() == appmark.mark_image(64).bits().tobytes()


def test_the_icons_look_comes_from_settings(qapp):  # noqa: F811
    assert appmark.style_setting() == "dark"  # the default
    settings.update(icon_style="light")
    assert appmark.style_setting() == "light"
    tile = system.app_icon().pixmap(32, 32).toImage().pixelColor(16, 2)
    assert tile.valueF() > 0.95  # white: the still icon takes the setting
    settings.update(icon_style="purple")
    assert appmark.style_setting() == "dark"


def test_the_frames_make_it_run(qapp):  # noqa: F811
    frames = [appmark.mark_image(64, i / appmark.FRAMES) for i in range(appmark.FRAMES)]
    assert len({f.bits().tobytes() for f in frames}) == appmark.FRAMES  # every frame different
    assert appmark.mark_image(64, 1.0).bits().tobytes() == frames[0].bits().tobytes()  # and round again


class Tray:
    def __init__(self):
        self.icons = []

    def setIcon(self, icon):  # noqa: N802 - Qt's name
        self.icons.append(icon.cacheKey())


def test_the_animator_runs_the_mouse_on_the_taskbar_and_in_the_tray(qapp):  # noqa: F811
    host = QWidget()
    host.show()
    tray = Tray()
    runner = appmark.IconAnimator(host, tray)
    assert not runner.running
    runner.set_running(True)
    assert runner.running and runner._timer.interval() == appmark.FRAME_MS and len(runner.frames) == appmark.FRAMES
    first = host.windowIcon().cacheKey()
    runner._next()
    runner._next()
    assert host.windowIcon().cacheKey() != first and len(set(tray.icons)) == 2
    host.hide()  # closed to the tray: only the tray icon moves
    shown = host.windowIcon().cacheKey()
    runner._next()
    assert host.windowIcon().cacheKey() == shown and len(tray.icons) == 3
    runner.set_running(False)
    assert not runner.running and tray.icons[-1] == runner.still.cacheKey()  # standing still again
    runner.set_running(False)
    assert len(tray.icons) == 4


def test_switching_looks_shows_at_once_running_or_still(qapp):  # noqa: F811
    host = QWidget()
    host.show()
    tray = Tray()
    runner = appmark.IconAnimator(host, tray, "dark")
    runner.set_running(True)
    dark_frames = [f.cacheKey() for f in runner.frames]
    runner.set_style("light")
    assert runner.style == "light" and runner.running and len(runner.frames) == appmark.FRAMES
    assert not {f.cacheKey() for f in runner.frames} & set(dark_frames)  # drawn again
    assert tray.icons[-1] == runner.frames[runner.frame].cacheKey()  # shown straight away
    runner.set_running(False)
    runner.set_style("dark")
    assert tray.icons[-1] == runner.still.cacheKey() and not runner.frames  # still: drawn when it runs again
    runner.set_style("bogus")
    assert runner.style == "dark"


def test_the_window_runs_it_unless_settings_say_not(window, monkeypatch):  # noqa: F811
    from unittest.mock import MagicMock
    from g502hub.gui.pages.settings import SettingsPage
    monkeypatch.setattr(system, "autostart_enabled", lambda: False)  # the registry, on Windows
    w = window
    assert w.icon_animator.running  # on by default
    page = SettingsPage(MagicMock(), MagicMock(), MagicMock())
    w._wire(page, 0)
    assert page.animate_icon.isChecked()
    page.animate_icon.setChecked(False)
    assert not w.icon_animator.running and settings.load()["animate_icon"] is False
    page.animate_icon.setChecked(True)
    assert w.icon_animator.running
    assert page.icon_style.currentData() == "dark" and page.icon_style.count() == 2
    assert not page.icon_style.itemIcon(1).isNull()  # each look previewed in the list
    page.icon_style.setCurrentIndex(page.icon_style.findData("light"))
    assert w.icon_animator.style == "light" and settings.load()["icon_style"] == "light"


def test_the_exes_icon_is_a_still_frame_of_the_same_drawing(qapp, tmp_path):  # noqa: F811
    tool = make_icon_tool()
    kept = entries(ICO.read_bytes())
    assert [s for s, _ in kept] == list(appmark.ICON_SIZES)
    assert all(png.startswith(b"\x89PNG\r\n\x1a\n") for _, png in kept)
    fresh = tmp_path / "g502hub.ico"
    tool.main(fresh)
    assert [s for s, _ in entries(fresh.read_bytes())] == list(appmark.ICON_SIZES)


def test_an_ico_holds_each_image_where_its_entry_says():
    data = make_icon_tool().ico_bytes([(16, b"sixteen"), (256, b"two-fifty-six")])
    assert entries(data) == [(16, b"sixteen"), (256, b"two-fifty-six")]
