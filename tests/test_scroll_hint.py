"""When a page doesn't fit, its scrollbar flashes toward the rest of it."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QVBoxLayout, QWidget  # noqa: E402

from g502hub.gui.chrome import ScrollHint  # noqa: E402
from test_window_dpi import window  # noqa: E402,F401
from test_windows import qapp, windows  # noqa: E402,F401


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def area_with(height, shown=300):
    area = QScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    inner.setMinimumHeight(height)
    QVBoxLayout(inner).addWidget(QLabel("page"))
    area.setWidget(inner)
    area.resize(300, shown)
    hint = ScrollHint(area)
    area.show()
    QApplication.processEvents()
    hint.page_shown()
    hint.check()
    return area, hint


def test_a_page_that_fits_gets_no_hint(app):
    area, hint = area_with(200)
    assert hint.hidden_direction() is None and hint.direction is None and hint.isHidden()


def test_more_below_flashes_down_in_turn(app):
    area, hint = area_with(1200)
    assert hint.direction == "down" and not hint.isHidden()
    hint._clock.restart()
    tops = []
    for ms in (100, 350, 600):  # the lit pills move down the bar, one after another
        while hint._clock.elapsed() < ms:
            QApplication.processEvents()
        lit = hint.pills()
        assert lit
        tops.append(max(lit, key=lambda pill: pill[1])[0])  # the brightest
    assert tops == sorted(tops) and tops[0] < tops[-1]
    assert all(top >= hint._handle()[1] for top in tops)  # below the handle: where the rest is
    area.hide()


def test_at_the_bottom_it_points_up(app):
    area, hint = area_with(1200)
    area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
    hint._seen = False
    hint._hinted = None
    hint.check()
    assert hint.direction == "up"
    lit = []
    while not lit:
        QApplication.processEvents()
        lit = hint.pills()
    assert all(top < hint._handle()[0] for top, _ in lit)  # above the handle
    area.hide()


def test_scrolling_stops_it_until_the_page_is_shown_again(app):
    area, hint = area_with(1200)
    area.verticalScrollBar().setValue(100)
    assert hint.direction is None
    hint.check()
    assert hint.direction is None  # the reader knows
    area.hide()
    area.show()
    QApplication.processEvents()
    hint.page_shown()  # the window says the page opened again
    hint.check()
    assert hint.direction == "down"  # opened again: hinted again
    area.hide()


def test_it_hints_once_and_ends(app):
    area, hint = area_with(1200)
    hint.check()
    assert hint.direction == "down"
    hint._clock.restart()
    total = hint.SWEEPS * (hint.SWEEP_MS + hint.GAP_MS)
    while hint._clock.elapsed() < total + 100:
        QApplication.processEvents()
    assert hint.direction is None and hint.isHidden()
    hint.check()
    assert hint.direction is None  # not again for the same page view
    area.hide()


def test_every_page_scroll_area_gets_one(window):  # noqa: F811
    from g502hub.gui.pages.games import GamesPage
    from g502hub.gui.pages.sensitivity import SensitivityPage
    for kind in (SensitivityPage, GamesPage):
        window.open_page(kind)
        page = window.page_of(kind)
        areas = [a for part in (page.panel, page.center) if part is not None
                 for a in part.findChildren(QScrollArea) + ([part] if isinstance(part, QScrollArea) else [])]
        assert areas and all(isinstance(getattr(a, "scroll_hint", None), ScrollHint) for a in areas)


def settle(hint):
    hint._settle.stop()
    hint._at_end()  # what the settle timer does once scrolling stops


def test_stopping_at_the_bottom_points_up_and_at_the_top_down(app):
    area, hint = area_with(1200)
    bar = area.verticalScrollBar()
    bar.setValue(bar.maximum())  # scrolled to the bottom
    assert hint.direction is None and hint._settle.isActive()
    settle(hint)
    assert hint.direction == "up"
    lit = []
    while not lit:
        QApplication.processEvents()
        lit = hint.pills()
    assert all(top < hint._handle()[0] for top, _ in lit)  # above the handle: where the rest is
    bar.setValue(bar.maximum() // 2)  # the middle: nothing to say
    settle(hint)
    assert hint.direction is None
    bar.setValue(0)  # back at the top
    settle(hint)
    assert hint.direction == "down"
    area.hide()


def test_resting_at_an_end_hints_once(app):
    area, hint = area_with(1200)
    bar = area.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle(hint)
    assert hint.direction == "up"
    hint.stop()
    bar.setValue(bar.maximum())  # still there (a wheel turn past the end)
    settle(hint)
    assert hint.direction is None
    area.hide()


def test_the_first_hint_at_the_top_isnt_repeated_by_the_settle(app):
    area, hint = area_with(1200)
    assert hint.direction == "down" and hint._end == "top"
    hint.stop()
    settle(hint)  # e.g. a page refresh put it back at the top
    assert hint.direction is None
    area.hide()
