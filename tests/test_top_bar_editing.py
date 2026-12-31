"""While a profile is edited the top bar trades the DPI and battery for what's waiting, a yellow
Discard and a dark red Save; Esc puts everything back."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import onboard, pcprofiles  # noqa: E402
from g502hub.gui import theme  # noqa: E402
from test_window_dpi import window  # noqa: E402,F401
from test_windows import qapp, settle, windows  # noqa: E402,F401


def spin(w):
    for _ in range(5):
        QApplication.processEvents()
    settle(w.state)


def top(w):
    """What the right of the top bar shows."""
    spin(w)
    return {name for name, widget in (("dpi", w.live_dpi), ("battery", w.battery), ("discard", w.discard_btn),
                                      ("save", w.write_btn)) if not widget.isHidden()}


def faded(w):
    """The message after the profile name gone, as its timer does (3 s for an app change, 5 s for Saved)."""
    if w._status_timer.isActive():
        w._status_timer.stop()
        w._clear_status()
    return top(w)


def edit_a_button(s):
    """What the Buttons page does: G4 types A."""
    s.edit(lambda p: p.buttons.__setitem__(3, onboard.Key(0, 0x04)))


def test_a_button_edit_trades_the_dpi_and_battery_for_discard_and_save(window):  # noqa: F811
    w, s = window, window.state
    s.battery = (82, False)
    w._show_battery()
    assert top(w) == {"dpi", "battery"}
    edit_a_button(s)
    assert top(w) == {"discard", "save"}
    assert w.status_label.text()  # room for what's waiting
    assert w.write_btn.text() == "Save" and w.write_btn.objectName() == "Save"
    assert w.discard_btn.objectName() == "Discard"
    assert w.discard_btn.minimumWidth() == w.write_btn.minimumWidth() > 0  # the same size
    w._save_changes()
    assert top(w) == set() and w.status_label.text() and not s.has_pending  # "Saved…" has the room
    assert faded(w) == {"dpi", "battery"}  # then they're back
    saved = pcprofiles.read(s.pc_current, s.device_id).profile
    assert saved.buttons[3] == onboard.Key(0, 0x04)


def test_the_colours(qapp):  # noqa: F811
    css = theme.STYLESHEET
    assert f"QPushButton#Save {{ background: {theme.SAVE_RED}; border: none; color: #ffffff; }}" in css
    assert f"QPushButton#Discard {{ background: {theme.DISCARD_YELLOW}; border: none; color: #000000; }}" in css


def test_esc_puts_back_everything_changed(window):  # noqa: F811
    w, s = window, window.state
    before = s.profile().buttons[3]
    edit_a_button(s)
    s.edit(lambda p: p.dpi.__setitem__(0, 1234))
    QTest.keyClick(w, Qt.Key.Key_Escape)
    spin(w)
    assert not s.has_pending and s.profile().buttons[3] == before and s.profile().dpi[0] != 1234
    assert w.discard_btn.isHidden() and w.status_label.text() == "Changes discarded"
    assert "dpi" not in top(w) and "dpi" in faded(w)


def test_esc_with_nothing_edited_does_nothing(window):  # noqa: F811
    w, s = window, window.state
    profile = s.profile()
    QTest.keyClick(w, Qt.Key.Key_Escape)
    spin(w)
    assert s.profile() is profile and w.status_label.text() != "Changes discarded"


def test_a_sensitivity_draft_uses_the_top_bar_too(window):  # noqa: F811
    from g502hub.gui.pages.sensitivity import SensitivityPage
    w, s = window, window.state
    w.open_page(SensitivityPage)
    page = w.page_of(SensitivityPage)
    page._set_dpi(0, 1100)  # still on the page
    assert page.has_draft() and not s.has_pending
    assert top(w) == {"discard", "save"} and w.status_label.text() == "Unsaved"
    w._save_changes()  # into the profile, then saved
    assert not page.has_draft() and not s.has_pending
    assert pcprofiles.read(s.pc_current, s.device_id).profile.dpi[0] == 1100
    assert "dpi" in faded(w)


def test_a_sensitivity_draft_left_on_its_page_still_counts(window):  # noqa: F811
    from g502hub.gui.pages.assignments import AssignmentsPage
    from g502hub.gui.pages.sensitivity import SensitivityPage
    w = window
    w.open_page(SensitivityPage)
    page = w.page_of(SensitivityPage)
    page._set_dpi(0, 1100)
    w.open_page(AssignmentsPage)
    assert top(w) == {"discard", "save"}
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert not page.has_draft() and "dpi" in faded(w)


def test_the_first_esc_leaves_a_box_being_typed_in(window):  # noqa: F811
    from g502hub.gui.pages.sensitivity import SensitivityPage
    w = window
    w.show()
    w.activateWindow()
    w.open_page(SensitivityPage)
    page = w.page_of(SensitivityPage)
    page._set_dpi(0, 1100)
    box = page.rows[0].spin
    box.setFocus()
    spin(w)
    if QApplication.focusWidget() is not box:
        pytest.skip("this platform gives no keyboard focus to a window that isn't on a screen")
    QTest.keyClick(box, Qt.Key.Key_Escape)
    assert page.has_draft() and QApplication.focusWidget() is not box  # out of the box, draft kept
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert not page.has_draft()


# ------------------------------------------------------------ rules, macros and scripts edit up top too

def test_a_rule_in_its_editor_edits_up_top(window):  # noqa: F811
    from g502hub.gui.pages.games import GamesPage
    from g502hub.rules import Rule
    w, s = window, window.state
    w.open_page(GamesPage)
    page = w.page_of(GamesPage)
    page.engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile=s.pc_current, profiles=[s.pc_current]))
    page.edit(page.engine.game_rules()[0])
    assert top(w) == {"discard", "save"} and w.status_label.text() == "Editing"  # nothing changed yet
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    assert w.status_label.text() == "Unsaved"
    w._save_changes()  # Save up top: the rule is saved and the editor closes
    assert page.engine.game_rules()[0].name == "Elden Ring NG+" and page.editing is None
    assert "dpi" in top(w) and w.status_label.text() != "Unsaved"


def test_esc_discards_the_rule_in_the_editor(window):  # noqa: F811
    from g502hub.gui.pages.games import GamesPage
    from g502hub.rules import Rule
    w, s = window, window.state
    w.open_page(GamesPage)
    page = w.page_of(GamesPage)
    page.engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile=s.pc_current, profiles=[s.pc_current]))
    page.edit(page.engine.game_rules()[0])
    page.name.setText("Changed")
    page.name.textEdited.emit("Changed")
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert page.editing is None and page.engine.game_rules()[0].name == "Elden Ring" and "dpi" in faded(w)


def test_a_macro_in_its_editor_edits_up_top(window):  # noqa: F811
    from g502hub.gui.pages.macros import MacrosPage
    from g502hub.macros import Macro
    w = window
    w.open_page(MacrosPage)
    page = w.page_of(MacrosPage)
    page.edit(Macro("Reload", []), new=True)
    assert top(w) == {"discard", "save"}
    w.revert_changes()  # Discard up top (or Esc): the editor closes, nothing kept
    assert page.editing is None and "dpi" in faded(w) and page.engine.macros == []


def test_leaving_an_untouched_editor_ends_the_editing(window):  # noqa: F811
    """A rule or macro opened and left unchanged closes with its page: the DPI and battery are back."""
    from g502hub.gui.pages.games import GamesPage
    from g502hub.gui.pages.macros import MacrosPage
    from g502hub.gui.pages.sensitivity import SensitivityPage
    from g502hub.macros import Macro
    from g502hub.rules import Rule
    w, s = window, window.state
    w.open_page(GamesPage)
    games = w.page_of(GamesPage)
    games.engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile=s.pc_current, profiles=[s.pc_current]))
    games.edit(games.engine.game_rules()[0])
    assert top(w) == {"discard", "save"} and w.status_label.text() == "Editing"
    w.open_page(MacrosPage)
    assert games.editing is None and "dpi" in top(w) and w.status_label.text() != "Editing"
    macros = w.page_of(MacrosPage)
    macros.edit(Macro("Reload", []), new=True)
    assert top(w) == {"discard", "save"}
    w.open_page(SensitivityPage)
    assert macros.editing is None and "dpi" in top(w)


def test_leaving_a_changed_macro_keeps_it_for_save_or_discard_up_top(window):  # noqa: F811
    from g502hub.gui.pages.macros import MacrosPage
    from g502hub.gui.pages.sensitivity import SensitivityPage
    from g502hub.macros import Macro
    w = window
    w.open_page(MacrosPage)
    page = w.page_of(MacrosPage)
    page.edit(Macro("Reload", []), new=True)
    page.name.setText("Reload fast")
    w.open_page(SensitivityPage)
    assert page.editing is not None and top(w) == {"discard", "save"} and w.status_label.text() == "Unsaved"
    w.revert_changes()
    assert page.editing is None and "dpi" in faded(w)


def test_a_script_not_applied_edits_up_top(window):  # noqa: F811
    from g502hub.gui.pages.scripts import ScriptsPage
    w = window
    w.open_page(ScriptsPage)
    page = w.page_of(ScriptsPage)
    page.editor.setPlainText("-- a change")
    page._update_status()
    assert page.has_draft() and top(w) == {"discard", "save"} and w.status_label.text() == "Unsaved"
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert not page.has_draft() and page.editor.toPlainText() != "-- a change" and "dpi" in faded(w)


def test_discard_and_save_slide_in_from_the_right(window):  # noqa: F811
    from g502hub.gui import app as app_mod
    w, s = window, window.state
    w.show()
    edit_a_button(s)
    spin(w)
    assert w._slide.endValue() == w.edit_buttons.sizeHint().width() > 0 and w._slide.startValue() == 0
    QTest.qWait(app_mod.SLIDE_MS + 120)
    assert w.edit_buttons.maximumWidth() == app_mod.QWIDGETSIZE_MAX and not w.edit_buttons.isHidden()
    w.revert_changes()
    assert w.edit_buttons.isHidden()


def test_a_message_from_an_app_change_shows_for_three_seconds_with_room(window):  # noqa: F811
    from g502hub.gui import app as app_mod
    w, s = window, window.state
    s.battery = (82, False)
    w._show_battery()
    assert top(w) == {"dpi", "battery"}
    s.status.emit("brief", "Rule “Elden Ring” is on")
    assert w.status_label.text() == "Rule “Elden Ring” is on" and w._status_timer.interval() == 3000
    assert app_mod.STATUS_CLEAR_MS["brief"] == 3000
    assert top(w) == set()  # the DPI and battery make room for it
    w._fill_profile_box()  # the profile switching under it doesn't bring them back early
    w._show_battery()
    assert top(w) == set()
    assert faded(w) == {"dpi", "battery"}  # three seconds on: back


def test_any_news_after_the_profile_name_gets_the_room(window):  # noqa: F811
    w, s = window, window.state
    s.battery = (82, False)
    w._show_battery()
    for kind in ("ok", "info", "error"):
        s.status.emit(kind, "Something to say")
        assert top(w) == set(), kind
    s.status.emit("ok", "Saved")
    assert faded(w) == {"dpi", "battery"}


def test_the_help_button_is_in_the_rail_below_games_and_apps(window):  # noqa: F811
    from g502hub.gui.app import RAIL
    from g502hub.gui.pages.games import GamesPage
    w = window
    w.show()
    spin(w)
    games = w.rail_group.button(RAIL.index(GamesPage))
    assert w.help_btn.parentWidget() is w.rail
    assert w.help_btn.geometry().top() > games.geometry().bottom()
    nxt = [b.geometry().top() for b in w.rail.findChildren(type(games)) if b.geometry().top() > games.geometry().bottom()]
    assert all(w.help_btn.geometry().bottom() <= top for top in nxt)  # right below it, before the next
