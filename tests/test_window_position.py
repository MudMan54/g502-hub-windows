"""The window opens where it was left: size, monitor, maximized; back onto a screen if that's gone."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QRect, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from g502hub import settings  # noqa: E402
from g502hub.gui import app as app_mod  # noqa: E402


class Window(QWidget):
    """The window's own position code on a plain widget (the whole window needs a mouse)."""

    _restore_position = app_mod.MainWindow._restore_position
    _onto_a_screen = app_mod.MainWindow._onto_a_screen
    _remember_position = app_mod.MainWindow._remember_position
    _settle_after_show = app_mod.MainWindow._settle_after_show
    _keep_placed = app_mod.MainWindow._keep_placed
    _settled = app_mod.MainWindow._settled

    def __init__(self):
        super().__init__()
        self._position_timer = QTimer(self, singleShot=True, interval=app_mod.POSITION_SAVE_MS,
                                      timeout=self._remember_position)
        self._saved_position = self._placed_on = None
        self._settling = False
        self.screens_set = []

    def setScreen(self, screen):
        self.screens_set.append(screen)
        super().setScreen(screen)


@pytest.fixture
def screen():
    QApplication.instance() or QApplication([])
    settings.remove(app_mod.POSITION_KEY)
    yield QGuiApplication.primaryScreen().availableGeometry()
    settings.remove(app_mod.POSITION_KEY)


def test_it_comes_back_where_it_was_left(screen):
    w = Window()
    w.setGeometry(QRect(screen.x() + 40, screen.y() + 60, 500, 400))
    w.show()
    w._remember_position()
    saved = settings.load()[app_mod.POSITION_KEY]
    assert isinstance(saved, str) and saved
    w.close()
    again = Window()
    again._restore_position()
    assert again.geometry().size().toTuple() == (500, 400)
    assert abs(again.geometry().x() - w.geometry().x()) <= 1 and abs(again.geometry().y() - w.geometry().y()) <= 1


def test_maximized_comes_back_maximized(screen):
    w = Window()
    w.resize(500, 400)
    w.show()
    w.showMaximized()
    QApplication.processEvents()
    w._remember_position()
    w.close()
    again = Window()
    again._restore_position()
    assert again.isMaximized() or again.windowState() & again.windowState().WindowMaximized


def test_a_window_on_a_monitor_thats_gone_comes_back_to_the_main_one(screen):
    w = Window()
    w.setGeometry(QRect(screen.right() + 3000, screen.y() + 100, 500, 400))  # the second monitor, unplugged
    w._onto_a_screen()
    assert screen.contains(w.geometry().center()) and w.geometry().size().toTuple() == (500, 400)
    big = Window()
    big.setGeometry(QRect(-5000, -5000, screen.width() + 900, screen.height() + 900))
    big._onto_a_screen()  # no larger than the screen
    assert screen.contains(big.geometry())


def test_one_still_on_a_screen_stays_put(screen):
    w = Window()
    w.setGeometry(QRect(screen.x() + 10, screen.y() + 20, 300, 200))
    w._onto_a_screen()
    assert w.geometry().topLeft().toTuple() == (screen.x() + 10, screen.y() + 20)


def test_nothing_saved_or_minimized_or_hidden_saves_nothing(screen):
    w = Window()
    w._restore_position()  # first start: the window's own size
    w._remember_position()  # not shown yet
    assert app_mod.POSITION_KEY not in settings.load()
    settings.update(**{app_mod.POSITION_KEY: "not base64 at all!"})
    Window()._restore_position()  # a damaged value: just the default


def test_it_is_put_on_its_monitor_before_the_place_is_restored(screen):
    w = Window()
    w.setGeometry(QRect(screen.x() + 40, screen.y() + 60, 500, 400))
    w.show()
    w._remember_position()
    w.close()
    again = Window()
    again._restore_position()  # not created yet: it belongs to the main monitor until told
    target = QGuiApplication.screenAt(again.geometry().center())
    assert again.screens_set == [target] and again._placed_on is target and again._saved_position is not None


def test_moved_off_its_monitor_as_it_opens_it_goes_back_and_that_isnt_saved(screen, monkeypatch):
    w = Window()
    w.setGeometry(QRect(screen.x() + 40, screen.y() + 60, 500, 400))
    w.show()
    w._remember_position()
    w.close()
    again = Window()
    again._restore_position()
    again.show()
    again._settle_after_show()
    assert again._settling
    again.move(screen.x() + 300, screen.y() + 300)  # what Windows did: off to another place...
    elsewhere = object()
    monkeypatch.setattr(again, "screen", lambda: elsewhere)  # ...on another monitor
    again._remember_position()  # while it settles: not saved
    again._keep_placed()
    assert again.screens_set[-1] is again._placed_on
    assert abs(again.geometry().x() - (screen.x() + 40)) <= 1 and abs(again.geometry().y() - (screen.y() + 60)) <= 1
    saved = settings.load()[app_mod.POSITION_KEY]
    import time
    end = time.time() + (app_mod.POSITION_SETTLE_MS[-1] + 200) / 1000
    while time.time() < end:
        QApplication.processEvents()
    assert not again._settling and again._saved_position is None  # settled: what you do now is kept
    monkeypatch.undo()
    again.move(screen.x() + 5, screen.y() + 5)
    again._remember_position()
    assert settings.load()[app_mod.POSITION_KEY] != saved


def test_the_window_saves_a_moment_after_moving_and_on_closing_and_quitting():
    import inspect
    src = inspect.getsource(app_mod.MainWindow)
    for hook in ("def moveEvent", "def changeEvent"):
        assert hook in src
    assert "self._restore_position()" in inspect.getsource(app_mod.MainWindow.__init__)
    assert "self._remember_position()" in inspect.getsource(app_mod.MainWindow.closeEvent)
    assert "self._remember_position()" in inspect.getsource(app_mod.MainWindow.quit)
    assert "self._position_timer.start()" in inspect.getsource(app_mod.MainWindow.resizeEvent)
    assert "self._settle_after_show()" in inspect.getsource(app_mod.MainWindow.showEvent)
