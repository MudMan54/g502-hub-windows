"""Settings › Onboard memory: asking before G1/G2 change, the erase dialog, and the G1/G2 badges."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from g502hub import settings  # noqa: E402
from g502hub.gui.pages.assignments import AssignmentsPage  # noqa: E402
from g502hub.keylabels import KeyLabels  # noqa: E402
from g502hub.onboard import Disabled, Key, MouseButton, Unassigned  # noqa: E402

YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def prefs(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")


class Calls(list):
    answer = YES


@pytest.fixture
def page(app, prefs):
    profile = SimpleNamespace(buttons=[MouseButton(1 << i) for i in range(5)] + [Disabled()] * 6,
                              gshift=[Unassigned()] * 11)
    state = MagicMock(active_slot=1, key_slot=1, onboard=True, positions=tuple(range(11)), factory=[])
    state.profile.return_value = profile
    state.edit.side_effect = lambda change: change(profile)
    engine = MagicMock(macros=[], toggle_on=lambda *a: None, macro_on=lambda *a: None)
    p = AssignmentsPage(state, MagicMock(), KeyLabels(), engine)
    p.refresh()
    p.toggle.setChecked(False)
    return p, profile


def test_changing_the_secondary_button_asks_first(page, monkeypatch):
    p, profile = page
    calls = Calls()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: calls.append(a[1:3]) or calls.answer))
    p.on_view_click(1)
    calls.answer = NO
    p._assign(Key(0, 0x2C))  # Space
    assert calls and calls[-1][0] == "Change the secondary button?"
    assert "G2" in calls[-1][1] and "Right click" in calls[-1][1]
    assert profile.buttons[1] == MouseButton(0x0002)  # kept
    calls.answer = YES
    p._assign(Key(0, 0x2C))
    assert profile.buttons[1] == Key(0, 0x2C)


def test_changing_the_primary_button_asks_once(page, monkeypatch):
    p, profile = page
    calls = Calls()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: calls.append(a[1:3]) or calls.answer))
    profile.buttons[3] = MouseButton(0x0001)  # another button is a left click too
    p.on_view_click(0)
    p._assign(Key(0, 0x2C))
    assert [t for t, _ in calls] == ["Change the primary button?"]
    profile.buttons[0], profile.buttons[3] = MouseButton(0x0001), MouseButton(0x0008)
    calls.clear()
    p._assign(Key(0, 0x2C))  # the only left click: upstream's stronger warning, and only that one
    assert [t for t, _ in calls] == ["Remove left click?"]


def test_no_question_when_nothing_changes_or_for_other_buttons(page, monkeypatch):
    p, profile = page
    calls = Calls()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: calls.append(a[1:3]) or calls.answer))
    p.on_view_click(1)
    p._assign(MouseButton(0x0002))  # G2 stays a right click
    p.on_view_click(5)
    p._assign(Key(0, 0x2C))  # G6
    assert calls == [] and profile.buttons[5] == Key(0, 0x2C)


def test_the_question_can_be_turned_off(page, monkeypatch):
    p, profile = page
    calls = Calls()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: calls.append(a[1:3]) or calls.answer))
    settings.update(confirm_main_buttons=False)
    p.on_view_click(1)
    p._assign(Key(0, 0x2C))
    assert calls == [] and profile.buttons[1] == Key(0, 0x2C)


def test_the_g_shift_layer_asks_too(page, monkeypatch):
    p, profile = page
    calls = Calls()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: calls.append(a[1:3]) or calls.answer))
    p.layer = 1
    p.on_view_click(1)
    p._assign(Key(0, 0x2C))
    assert calls and calls[-1][0] == "Change the secondary button?"
    assert profile.gshift[1] == Key(0, 0x2C)


def test_the_erase_dialog_picks_slots_and_keeps_one(app):
    from g502hub.gui.pages.settings import EraseDialog
    state = SimpleNamespace(profiles=[SimpleNamespace(label="Work"), SimpleNamespace(label="junk"),
                                      SimpleNamespace(label="")], empty={2})
    d = EraseDialog(state)
    assert [b.text() for b in d.boxes] == ["1 · Work", "Profile 2", "Profile 3"]  # an erased slot has no name
    assert not d.erase.isEnabled() and not hasattr(d, "everything")
    d.boxes[1].setChecked(True)
    assert d.slots() == [2] and d.erase.isEnabled()
    d.boxes[0].setChecked(True)
    d.boxes[2].setChecked(True)
    assert d.slots() == [1, 2, 3] and not d.erase.isEnabled()  # one has to stay
    assert not d.keep_one.isHidden()
    d.boxes[2].setChecked(False)
    assert d.erase.isEnabled() and d.keep_one.isHidden()


def test_the_erase_dialog_asks_before_erasing(app, monkeypatch):
    from g502hub.gui.pages.settings import EraseDialog
    asked = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: asked.append(a[2]) or NO))
    d = EraseDialog(SimpleNamespace(profiles=[SimpleNamespace(label="A"), SimpleNamespace(label="B")], empty=set()))
    d.boxes[0].setChecked(True)
    d._confirm()
    assert "selected profile slots" in asked[-1] and d.result() == 0  # not accepted
    d.boxes[1].setChecked(True)
    d._confirm()
    assert len(asked) == 1  # both slots: nothing to confirm, Erase is off


def test_g1_and_g2_badges_sit_half_a_badge_outward():
    from g502hub.gui import photo
    for spots, (g1, g2) in ((photo._x_elements(), (218, 522)), (photo._hero_elements(), (210, 504))):
        badges = {el.key: el.badge_at for el in spots}
        assert (badges[0].x(), badges[1].x()) == (g1, g2)
        assert g2 - g1 == (500 - 240 if g1 == 218 else 482 - 232) + 2 * photo.PhotoSkin.badge_radius
