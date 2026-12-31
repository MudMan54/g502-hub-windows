"""The whole window on the simulated mouse: the DPI in the top bar and on the Sensitivity page
stay the same as rules switch profiles and the DPI buttons are pressed."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import backup, pcprofiles, settings, winplat  # noqa: E402
from g502hub.gui import rules_engine, updates  # noqa: E402
from test_windows import qapp, settle, windows  # noqa: E402,F401


_WINDOWS = []  # every window made, kept to the end of the run


@pytest.fixture
def window(windows, qapp, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(updates.Updates, "check_if_due", lambda self: None)
    monkeypatch.setattr(rules_engine.RulesEngine, "start", lambda self: None)  # no app watching here
    for fn in ("process_ids", "windowed_programs"):
        monkeypatch.setattr(winplat, fn, lambda *a, **k: [])
    monkeypatch.setattr(winplat, "key_text", lambda *a, **k: "")  # names from the US layout here
    from g502hub.gui import photo
    monkeypatch.setattr(photo.PhotoFetcher, "start", lambda self, *a, **k: None)  # no download here
    settings.update(onboard_memory=False)
    from g502hub.gui.app import MainWindow
    w = MainWindow()
    settle(w.state)
    w._status_timer.stop()
    w._clear_status()  # as after the first start's "Saved…" fades
    yield w
    QApplication.instance().removeEventFilter(w._activity)  # it watches the whole app, as quitting does
    w.rules.stop()
    w.live.stop()
    w.state.shutdown()  # the mouse's thread ends with the test
    for timer in w.findChildren(QTimer):  # nothing of it runs during later tests
        timer.stop()
    w.hide()
    # Not deleted: deleting the app's window mid-run leaves a timer of it behind that fires later on a
    # deleted object (the real app keeps its one window to the end). Kept, inert, until the run ends.
    _WINDOWS.append(w)


def test_top_bar_and_sensitivity_follow_each_profile_s_dpi_level(window, windows):  # noqa: F811
    from g502hub.gui.pages.sensitivity import SensitivityPage
    w, s, mouse = window, window.state, windows.receiver.mouse
    pc = pcprofiles.read("Windows Default", s.device_id)
    pc.name = "Game"
    pc.profile.dpi[0], pc.profile.default_dpi_index = 777, 0
    pcprofiles.write(pc, s.device_id)
    s.pc_refresh()
    w.open_page(SensitivityPage)
    page = w.page_of(SensitivityPage)

    def shown():
        for _ in range(5):
            QApplication.processEvents()
        settle(s)
        assert (w.live_dpi.dpi, w.live_dpi.level) == (page.now.dpi, page.now.level)  # both say the same
        assert page.track.active == s.dpi_index == mouse.dpi_index
        return page.now.dpi
    levels = pcprofiles.read("Windows Default", s.device_id).profile.dpi
    mouse.dpi_index = 3
    s._poll()
    assert shown() == levels[3]
    s.request_pc("Game")
    assert shown() == 777  # its default level the first time
    mouse.dpi_index = 2
    s._poll()
    assert shown() == levels[2]
    s.request_pc("Windows Default")
    assert shown() == levels[3]  # as the desktop was left
    s.request_pc("Game")
    assert shown() == levels[2]  # as the game was left


def test_minimized_the_lights_on_the_picture_stop(window):  # noqa: F811
    """A minimized window still counts as visible to Qt; its animations stop anyway, and go on again
    when it's back."""
    from g502hub.onboard import LedEffect
    w = window
    w.show()
    QApplication.processEvents()
    w.view.set_leds({0: LedEffect(0x0A, (255, 0, 0), 3000)})  # breathing: animated
    assert w.view._timer.isActive()
    w.showMinimized()
    QApplication.processEvents()
    if not w.isMinimized():
        pytest.skip("this platform doesn't minimize windows")
    assert not w.view._timer.isActive()
    w.showNormal()
    QApplication.processEvents()
    assert w.view._timer.isActive()
