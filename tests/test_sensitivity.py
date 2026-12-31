"""The Sensitivity page: its labels, rows and their ⋯ menus."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QWidgetAction  # noqa: E402

from g502hub.gui.pages.sensitivity import DpiNow, LevelRow, dpi_label  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_the_track_labels_shorten_big_numbers():
    assert [dpi_label(d) for d in (100, 1600, 6400, 12800, 25600, 44000)] == \
        ["100", "1600", "6400", "12.8k", "25.6k", "44k"]


def test_a_row_tags_its_default_and_dpi_shift_level(app):
    row = LevelRow()
    row.show_level(2, 1, 1600, [(100, 25600, 50)], True, False, True, True)
    assert not row.default_tag.isHidden() and row.shift_tag.isHidden()
    assert row.property("active") == "true" and row.spin.value() == 1600
    row.show_level(1, 0, 400, [(100, 25600, 50)], False, True, False, True)
    assert row.default_tag.isHidden() and not row.shift_tag.isHidden() and row.property("active") == "false"


def menu_rows(row):
    row._menu()
    rows = [a.defaultWidget() for a in row._open_menu.actions() if isinstance(a, QWidgetAction)]
    row._open_menu.close()
    return rows


def test_the_more_menu_sets_default_dpi_shift_or_removes(app):
    row = LevelRow()
    row.show_level(3, 2, 3200, [(100, 25600, 50)], False, False, False, True)
    got = []
    row.make_default.connect(lambda s: got.append(("default", s)))
    row.make_shift.connect(lambda s: got.append(("shift", s)))
    row.remove.connect(lambda s: got.append(("remove", s)))
    for r in menu_rows(row):
        r.clicked.emit()
    assert got == [("default", 2), ("shift", 2), ("remove", 2)]


def test_the_last_level_cant_be_removed(app):
    row = LevelRow()
    row.show_level(1, 0, 800, [(100, 25600, 50)], True, True, True, False)
    remove = menu_rows(row)[-1]
    assert not remove.isEnabled()


def test_the_big_number_says_which_level_it_is(app):
    now = DpiNow()
    now.show_dpi(1600, 3, 4, True)
    assert (now.dpi, now.level, now.total, now.default) == (1600, 3, 4, True)
    assert not now.grab().isNull()


def draft_page():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from g502hub.gui.pages.sensitivity import SensitivityPage
    from g502hub.onboard import Unassigned

    class Profile(SimpleNamespace):
        def dpi_levels(self):
            return [(i, d) for i, d in enumerate(self.dpi) if d not in (0, 0xFFFF)]
    profile = Profile(dpi=[800, 1600, 3200, 0, 0], default_dpi_index=1, shift_dpi_index=0,
                      report_interval_ms=1, buttons=[Unassigned()] * 11)
    state = MagicMock(dpi_ranges=[(100, 25600, 50)], dpi_range=(100, 25600, 50), dpi_index=1, active_slot=1)
    state.profile.return_value = profile
    state.edit.side_effect = lambda fn, **kw: fn(profile)
    page = SensitivityPage(state, MagicMock(), MagicMock())
    page.refresh()
    return page, profile, state


def test_dpi_changes_wait_for_save(app):
    page, profile, state = draft_page()
    pending = []
    page.on_pending = pending.append
    page._set_dpi(1, 2000)
    page._set_dpi(1, 2400)  # trying values: the mouse isn't touched
    page.rate.changed.emit(2)
    state.edit.assert_not_called()
    state.preview_dpi.assert_not_called()
    assert profile.dpi[1] == 1600 and page.has_draft() and pending[-1] is True  # Discard and Save up top
    assert page.rows[1].spin.value() == 2400  # the page shows the draft
    page.apply_draft()  # Save in the top bar
    state.edit.assert_called_once()  # one write with everything
    state.flush.assert_called_once()
    assert profile.dpi[1] == 2400 and profile.report_interval_ms == 2
    assert not page.has_draft() and pending[-1] is False


def test_discard_goes_back_to_whats_on_the_mouse(app):
    page, profile, state = draft_page()
    page._remove(0)
    assert [d for _, d in page._profile().dpi_levels()] == [1600, 3200]
    page.discard_draft()  # Discard or Esc
    state.edit.assert_not_called()
    assert page.rows[0].spin.value() == 800 and not page.has_draft()


def test_a_profile_switch_drops_the_draft(app):
    page, profile, state = draft_page()
    page._set_dpi(0, 1000)
    state.active_slot = 2
    page._slot_changed()
    assert not page.pending and not page.has_draft()
    state.status.emit.assert_called()
    state.edit.assert_not_called()


def test_dragging_a_level_no_longer_changes_the_mouse(app):
    page, profile, state = draft_page()
    page.track.dragging.emit(1, 5000)
    state.preview_dpi.assert_not_called()


def test_one_level_with_both_tags_fits_its_row(app):
    row = LevelRow()
    row.shift_tag.setText("СМЕЩЕНИЕ DPI")
    row.default_tag.setText("ПО УМОЛЧАНИЮ")
    row.show_level(1, 0, 25600, [(100, 25600, 50)], True, True, True, True)
    assert row.shift_tag.short and row.shift_tag.toolTip() and row.minimumSizeHint().width() <= 376
    row.show_level(1, 0, 25600, [(100, 25600, 50)], False, True, True, True)
    assert not row.shift_tag.short  # alone, it says its name


# ------------------------------------------------------------ double-click speed

def test_windows_double_click_time_is_read_and_set(monkeypatch):
    from g502hub import winplat
    calls = []

    class User32:
        def GetDoubleClickTime(self):
            return 430

        def SystemParametersInfoW(self, action, value, param, flags):
            calls.append((action, value, param, flags))
            return 1
    monkeypatch.setattr(winplat, "_double_click_live", True)
    monkeypatch.setattr(winplat, "user32", User32(), raising=False)
    assert winplat.double_click_ms() == 430
    assert winplat.set_double_click_ms(300) is True
    assert calls == [(0x0020, 300, None, 0x01 | 0x02)]  # SPI_SETDOUBLECLICKTIME, kept and announced
    winplat.set_double_click_ms(5000)
    winplat.set_double_click_ms(10)
    assert [c[1] for c in calls[1:]] == [900, 200]  # within Windows' own slider


def test_the_default_is_windows_own_and_on_the_scale():
    from g502hub import winplat
    steps = winplat.DOUBLE_CLICK_STEPS
    assert winplat.DOUBLE_CLICK_DEFAULT_MS == 500 and 500 in steps
    assert list(steps) == sorted(steps, reverse=True)  # slow on the left, fast on the right


def press(w, x, y, dbl=False):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    kind = QEvent.Type.MouseButtonDblClick if dbl else QEvent.Type.MouseButtonPress
    for t in (kind, QEvent.Type.MouseButtonRelease):
        e = QMouseEvent(t, QPointF(x, y), QPointF(x, y), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton if t != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(w, e)


def test_clicking_a_step_chooses_that_speed(app):
    from g502hub.gui.pages.sensitivity import DoubleClickSpeed
    w = DoubleClickSpeed()
    got = []
    w.committed.connect(got.append)
    assert w.ms == 500
    press(w, w._x(0), 79)  # the slow end
    press(w, w._x(len(w.steps) - 1), 79)  # the fast end
    press(w, w._x(len(w.steps) - 1), 79)  # the same again: nothing new
    assert got == [900, 200] and w.ms == 200


def test_arrow_keys_step_and_mirror_in_right_to_left(app):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
    from g502hub.gui.pages.sensitivity import DoubleClickSpeed
    w = DoubleClickSpeed()
    got = []
    w.committed.connect(got.append)

    def key(k):
        QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))
    key(Qt.Key.Key_Right)
    key(Qt.Key.Key_Left)
    key(Qt.Key.Key_Left)
    assert got == [400, 500, 600]
    w.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    key(Qt.Key.Key_Left)  # toward the fast end, which is on the left here
    assert got[-1] == 500
    press(w, w.width() - w._x(0), 79)  # the slow end is on the right
    assert got[-1] == 900


def measuring_widget(monkeypatch):
    from g502hub.gui.pages import sensitivity
    w = sensitivity.DoubleClickSpeed()
    clock = [100.0]
    monkeypatch.setattr(sensitivity, "monotonic", lambda: clock[0])
    got, measured = [], []
    w.committed.connect(got.append)
    w.measured.connect(lambda *a: measured.append(a))

    def click_after(seconds, dbl=False):
        clock[0] += seconds
        press(w, 20, 40, dbl)
    return w, click_after, got, measured


def double_clicks(click_after, *gaps, pause=1.5):
    for gap in gaps:
        click_after(pause)
        click_after(gap / 1000, dbl=True)


def test_clicking_the_number_measures_three_double_clicks_and_sets_the_speed(app, monkeypatch):
    w, click_after, got, measured = measuring_widget(monkeypatch)
    assert not w.measuring
    click_after(0)  # the number
    assert w.measuring and w.gaps == []
    assert not w.grab().isNull()  # "Measuring", three empty dots
    double_clicks(click_after, 180, 200)
    assert w.measuring and w.gaps == [180, 200] and not got
    assert not w.grab().isNull()
    double_clicks(click_after, 220)
    # the slowest (220 ms) with room (x1.3 = 286 ms): the quickest step that takes it is 300 ms
    assert not w.measuring and got == [300] and w.ms == 300 and measured == [(300, 180, 220)]
    assert w.flashing and w._flash.isActive()  # the speed set, in green for a moment


def test_a_slow_double_clicker_gets_a_slower_speed(app, monkeypatch):
    w, click_after, got, measured = measuring_widget(monkeypatch)
    w.set_ms(200)
    click_after(0)
    double_clicks(click_after, 450, 500, 520)  # 520 x 1.3 = 676
    assert got == [700] and measured == [(700, 450, 520)]


def test_the_speed_it_comes_to_stays_within_windows_steps():
    from g502hub.gui.pages.sensitivity import suited_speed
    assert suited_speed(60) == 200  # Windows' fastest
    assert suited_speed(150) == 200 and suited_speed(160) == 300
    assert suited_speed(380) == 500  # 494 ms needed
    assert suited_speed(990) == 900  # Windows' slowest


def test_double_clicking_the_number_to_start_isnt_measured(app, monkeypatch):
    w, click_after, got, measured = measuring_widget(monkeypatch)
    click_after(0)
    click_after(0.15, dbl=True)  # the old habit: double-clicking the number
    assert w.measuring and w.gaps == [] and w._open is None
    double_clicks(click_after, 210, 230, 250)
    assert measured == [(400, 210, 250)]  # 250 x 1.3 = 325


def test_a_click_too_slow_to_pair_starts_the_double_click_again(app, monkeypatch):
    w, click_after, got, measured = measuring_widget(monkeypatch)
    click_after(0)
    click_after(1.5)
    click_after(1.2)  # over a second after the last: the first click of a double-click, again
    click_after(0.2, dbl=True)
    click_after(0.01)  # a bounce: one click read twice
    assert w.gaps == [200] and w._open is None


def test_esc_or_leaving_stops_measuring_and_sets_nothing(app, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    w, click_after, got, measured = measuring_widget(monkeypatch)
    w.set_ms(500)
    click_after(0)
    double_clicks(click_after, 200)
    esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(w, esc)
    assert esc.isAccepted()  # the window's own Esc (discarding edits) doesn't get it
    assert not w.measuring and w.ms == 500 and not got and not measured
    QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    assert w.measuring  # Space starts it from the keyboard
    w.show()
    w.hide()
    assert not w.measuring
    w.start_measuring()
    assert w._idle.isActive() and w._idle.interval() == 10000
    w._idle.timeout.emit()  # ten seconds without a click
    assert not w.measuring and not got


def test_measuring_paints_right_to_left_too(app, monkeypatch):
    from PySide6.QtCore import Qt
    w, click_after, got, measured = measuring_widget(monkeypatch)
    w.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    click_after(0)
    double_clicks(click_after, 190)
    assert not w.grab().isNull()


def test_the_page_sets_the_measured_speed_and_says_so(app, monkeypatch):
    from g502hub import winplat
    from PySide6.QtGui import QGuiApplication
    page, profile, state = draft_page()
    monkeypatch.setattr(winplat, "_double_click_here", 500)
    page.reset()
    dc = page.double_click
    clock = [100.0]
    from g502hub.gui.pages import sensitivity
    monkeypatch.setattr(sensitivity, "monotonic", lambda: clock[0])
    dc.start_measuring()
    for gap in (170, 190, 240):
        clock[0] += 1.5
        dc._measure_press(False)
        clock[0] += gap / 1000
        dc._measure_press(True)
    assert winplat.double_click_ms() == 400 and dc.ms == 400  # 240 x 1.3 = 312
    QGuiApplication.styleHints().setMouseDoubleClickInterval(-1)  # back to the platform's, for other tests
    state.status.emit.assert_called_with("ok", "Double-click speed: 400 ms, to suit your double-clicks (170–240 ms)")
    assert not page.has_draft()  # a Windows setting: no Save
    state.edit.assert_not_called()


def test_the_page_shows_windows_speed_and_sets_it_at_once(app, monkeypatch):
    from g502hub import winplat
    from PySide6.QtGui import QGuiApplication
    page, profile, state = draft_page()
    monkeypatch.setattr(winplat, "_double_click_here", 700)
    page.reset()
    assert page.double_click.ms == 700  # read from Windows when the page opens
    pending = []
    page.on_pending = pending.append
    page.double_click.committed.emit(300)
    assert winplat.double_click_ms() == 300 and page.double_click.ms == 300
    assert QGuiApplication.styleHints().mouseDoubleClickInterval() == 300
    QGuiApplication.styleHints().setMouseDoubleClickInterval(-1)  # back to the platform's, for other tests
    assert not page.has_draft() and not pending  # a Windows setting: no Save, not in the profile
    state.edit.assert_not_called()


def test_it_sits_to_the_right_of_the_dpi(app):
    page, profile, state = draft_page()
    page.panel.resize(440, 900)
    page.panel.show()
    app.processEvents()
    now, dc = page.now, page.double_click
    assert dc.parentWidget() is now.parentWidget()
    assert dc.geometry().left() >= now.geometry().right() and dc.geometry().top() == now.geometry().top()
    page.panel.hide()
