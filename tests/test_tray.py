"""The tray icon: started with --tray before there's a tray (#32), and its menu and pop-up saying
which profile and rule are on."""

from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from g502hub.gui import app as app_mod


@pytest.fixture(autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class Window(QObject):
    def __init__(self):
        super().__init__()
        self.visible, self.trays, self.shown = False, 0, 0

    def isVisible(self):
        return self.visible

    def _add_tray(self):
        self.trays += 1

    def _show_window(self):
        self.shown += 1
        self.visible = True


def tray_after(monkeypatch, checks):
    """A tray that shows up on the `checks`-th look (never, if None)."""
    looks = []

    def available():
        looks.append(1)
        return checks is not None and len(looks) >= checks
    monkeypatch.setattr(app_mod, "QSystemTrayIcon", SimpleNamespace(isSystemTrayAvailable=available))


def tick(timer, n):
    for _ in range(n):
        if timer.isActive():
            timer.timeout.emit()


def test_the_icon_is_added_when_the_tray_turns_up(monkeypatch):
    tray_after(monkeypatch, 3)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    tick(timer, 20)
    assert (window.trays, window.shown) == (1, 0) and not timer.isActive()


def test_the_window_opens_when_no_tray_turns_up(monkeypatch):
    tray_after(monkeypatch, None)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    tick(timer, 9)
    assert window.shown == 0 and timer.isActive()  # still waiting
    tick(timer, 20)
    assert (window.trays, window.shown) == (0, 1) and not timer.isActive()


def test_a_window_opened_meanwhile_is_left_alone(monkeypatch):
    tray_after(monkeypatch, None)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    window._show_window()  # started again from the app menu: the window came up
    tick(timer, 20)
    assert window.shown == 1 and not timer.isActive()


def test_a_late_tray_gets_the_menu_in_the_right_state():
    calls = []
    window = SimpleNamespace(_make_tray=lambda: "tray", _update_tray_status=lambda: calls.append("status"),
                             icon_animator=SimpleNamespace(tray=None))
    app_mod.MainWindow._add_tray(window)
    assert window.tray == "tray" and calls == ["status"]
    assert window.icon_animator.tray == "tray"  # the running mouse goes in the new tray too


# ------------------------------------------------------------ the profile and rule on now

from g502hub.rules import DEFAULT, Rule  # noqa: E402

WINDOWS = Rule("Windows", "default", DEFAULT, pc=True, profile="Windows Default", id="windows")


def status(connected=True, onboard=False, active=None, editing=None, rule_profile="Windows Default", label=""):
    state = SimpleNamespace(connected=connected, onboard=onboard, pc_current="Windows Default", active_slot=2,
                            profile=lambda: SimpleNamespace(label=label))
    rules = SimpleNamespace(editing=editing, rule_profile=rule_profile, active=active, windows_rule=lambda: WINDOWS)
    me = SimpleNamespace(state=state, rules=rules, tr=lambda text: text)
    return app_mod.MainWindow._tray_status(me)


def test_the_tray_says_which_profile_and_rule_are_on():
    cod = Rule("Call of Duty", "app", "cod", pc=True, profile="COD", profiles=["COD"])
    assert status(active=cod, rule_profile="COD") == ("COD", "Call of Duty")
    assert status() == ("Windows Default", "Windows")  # nothing else matches: the Windows rule
    assert status(editing="Souls") == ("Souls, editing", "Windows")
    assert status(onboard=True, label="FPS") == ("Profile 2: FPS", "None")  # ON-BOARD memory, no rule on
    assert status(onboard=True, active=Rule("YouTube", "media", "youtube", slot=3)) == ("Profile 2", "YouTube")
    assert status(connected=False) == (None, None)


class Tray:
    def __init__(self):
        self.tip = ""

    def setToolTip(self, tip):
        self.tip = tip


class Row:
    def __init__(self):
        self.text, self.visible = "", True

    def setText(self, text):
        self.text = text

    def setVisible(self, on):
        self.visible = on


def tray_window(profile, rule, minimized=False):
    titles = []
    return SimpleNamespace(tray=Tray(), tray_profile=Row(), tray_rule=Row(), tr=lambda text: text,
                           _tray_status=lambda: (profile, rule), isMinimized=lambda: minimized,
                           setWindowTitle=titles.append, titles=titles, _watch_profile=lambda p: None)


def test_the_menu_rows_and_the_pop_up_show_them():
    w = tray_window("COD", "Call of Duty")
    app_mod.MainWindow._update_tray_status(w)
    assert (w.tray_profile.text, w.tray_rule.text, w.tray_rule.visible) == ("Profile: COD", "Rule: Call of Duty", True)
    assert w.tray.tip == "G502 Hub\nProfile: COD\nRule: Call of Duty" and w.titles == ["G502 Hub"]
    w = tray_window(None, None)
    app_mod.MainWindow._update_tray_status(w)
    assert (w.tray_profile.text, w.tray_rule.visible, w.tray.tip) == ("No mouse connected", False,
                                                                      "G502 Hub\nNo mouse connected")
    w = tray_window("A very long profile name that goes on and on and on", "x" * 90)
    app_mod.MainWindow._update_tray_status(w)
    assert len(w.tray.tip) <= 127 and "…" in w.tray_profile.text


def test_minimized_to_the_taskbar_its_pop_up_says_them_too():
    w = tray_window("COD", "Call of Duty", minimized=True)
    app_mod.MainWindow._update_tray_status(w)
    assert w.titles == ["G502 Hub · Profile: COD · Rule: Call of Duty"]


def test_the_tray_menu_has_no_live_lighting(monkeypatch):
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda self: None)

    class Owner(QWidget):
        def tr(self, text):
            return text

        def _show_window(self):
            pass

        def quit(self):
            pass

    owner = Owner()
    tray = app_mod.MainWindow._make_tray(owner)
    texts = [a.text() for a in tray.contextMenu().actions()]
    assert not any("Live lighting" in t for t in texts)
    assert texts[:2] == ["", ""] and "Open G502 Hub" in texts and texts[-1] == "Quit"  # the two rows come first
    assert owner.tray_profile is tray.contextMenu().actions()[0]



# ------------------------------------------------------------ a pop-up when the profile switches

class Timer:
    def __init__(self):
        self.starts = 0

    def start(self):
        self.starts += 1


def test_a_switch_is_announced_but_not_the_first_profile_or_a_reconnect():
    w = SimpleNamespace(_seen_profile=None, _popup_timer=Timer())
    watch = app_mod.MainWindow._watch_profile
    watch(w, "Windows Default")  # just started: not a switch
    assert w._popup_timer.starts == 0
    watch(w, "Windows Default")  # the same one (another rule, same profile): nothing
    assert w._popup_timer.starts == 0
    watch(w, "COD")
    assert w._popup_timer.starts == 1 and w._seen_profile == "COD"
    watch(w, "Souls")  # quick switches restart the wait: one pop-up, for the last
    assert w._popup_timer.starts == 2
    watch(w, None)  # unplugged
    watch(w, "Souls")  # plugged in again: not a switch
    assert w._popup_timer.starts == 2


class PopupTray:
    def geometry(self):
        from PySide6.QtCore import QRect
        return QRect(700, 770, 24, 24)  # the icon, by the clock


def popup_window(active=False, visible=True, minimized=False, status=("COD", "Call of Duty"), onboard=False,
                 picture=None):
    return SimpleNamespace(tray=PopupTray(), tr=lambda text: text, _tray_status=lambda: status,
                           state=SimpleNamespace(onboard=onboard), isVisible=lambda: visible,
                           isActiveWindow=lambda: active, isMinimized=lambda: minimized,
                           _profile_picture=lambda: picture)


def test_the_pop_up_says_the_profile_and_the_rule_that_switched_it(monkeypatch):
    from g502hub import settings
    from g502hub.gui import system
    shown = []
    monkeypatch.setattr(system, "show_tray_card",
                        lambda title, text, anchor, icon=None: shown.append((title, text, anchor)))
    settings.update(profile_popup=True, osd=True)

    def announce(**kw):
        shown.clear()
        app_mod.MainWindow._announce_profile(popup_window(**kw))
        return shown

    assert [(t, x) for t, x, _ in announce()] == [("Profile: COD", "Rule: Call of Duty")]
    assert shown[0][2] == PopupTray().geometry()  # by the tray icon
    assert len(announce(visible=False)) == 1  # in the tray
    assert len(announce(active=True, minimized=True)) == 1
    assert announce(active=True) == []  # in front: the top bar shows it already
    assert announce(status=(None, None)) == []
    assert announce(onboard=True) == []  # a slot change: the on-screen popup shows it
    settings.update(osd=False)
    assert len(announce(onboard=True)) == 1  # ...unless that popup is off
    settings.update(profile_popup=False)  # turned off in Settings
    assert announce() == []
    settings.update(profile_popup=True, osd=True)


def test_it_comes_quickly_and_quick_switches_give_one():
    assert app_mod.PROFILE_POPUP_DELAY_MS <= 300


def test_the_card_shows_at_once_by_the_tray_icon_and_never_takes_focus():
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QGuiApplication
    from g502hub.gui import system
    room = QGuiApplication.primaryScreen().availableGeometry()
    icon = QRect(room.right() - 120, room.bottom() - 2, 24, 24)  # in the taskbar, below the room
    card = system.show_tray_card("Profile: COD", "Rule: Call of Duty", icon)
    assert card.isVisible() and card.timer.isActive() and card.timer.interval() == system.TRAY_CARD_MS
    g = card.geometry()
    assert room.contains(g) and g.bottom() == room.bottom() - card.MARGIN  # above the taskbar
    assert abs(g.center().x() - icon.center().x()) <= 1 or g.right() == room.right() - card.MARGIN
    flags = card.windowFlags()
    assert flags & Qt.WindowType.WindowTransparentForInput and flags & Qt.WindowType.WindowDoesNotAcceptFocus
    assert card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    card.grab()  # paints
    again = system.show_tray_card("Profile: Souls", "Rule: Elden Ring", None)  # the icon's place unknown
    assert again is card and card.title == "Profile: Souls"  # the same card, replaced at once
    g = card.geometry()
    assert g.right() == room.right() - card.MARGIN and g.bottom() == room.bottom() - card.MARGIN  # by the clock
    card.hide()


def test_settings_turns_the_pop_up_on_and_off():
    import inspect
    from g502hub.gui.pages import settings as settings_page
    src = inspect.getsource(settings_page)
    assert "Pop-up from the tray icon when the profile switches" in src and 'get("profile_popup", True)' in src


# ------------------------------------------------------------ the DPI pop-up and profile switches

def osd_after(monkeypatch, steps):
    """What the on-screen DPI pop-up said as the state went through `steps`
    (slot, DPI level, profile in use or None for ON-BOARD memory)."""
    from g502hub import settings
    shown = []
    monkeypatch.setattr(app_mod.system, "show_osd", shown.append)
    monkeypatch.setattr(settings, "load", lambda: {"osd": True})
    profile = SimpleNamespace(dpi=[400, 800, 1600, 3200, 6400], label="Desk")
    me = SimpleNamespace(tr=lambda text: text)
    for slot, level, pc in steps:
        me.state = SimpleNamespace(active_slot=slot, dpi_index=level, onboard=pc is None, pc_current=pc,
                                   profile=lambda: profile)
        app_mod.MainWindow._show_osd(me)
    return shown


def test_dpi_buttons_still_show_the_dpi(monkeypatch):
    assert osd_after(monkeypatch, [(1, 1, "Windows Default"), (1, 3, "Windows Default")]) == ["3200 DPI"]


def test_a_profile_switch_in_windows_mode_leaves_it_to_the_tray_pop_up(monkeypatch):
    """The new profile's own DPI level comes with the switch: no DPI pop-up as well as the tray one."""
    assert osd_after(monkeypatch, [(1, 3, "Windows Default"), (1, 0, "Game"), (1, 2, "Game")]) == ["1600 DPI"]


def test_on_board_memory_still_shows_slot_changes(monkeypatch):
    assert osd_after(monkeypatch, [(1, 1, None), (2, 1, None)]) == ["Desk  ·  slot 2"]
