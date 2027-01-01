"""Programs' icons for the rules and profiles that are for them (gui/appicons.py)."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtGui import QColor, QIcon, QPixmap  # noqa: E402

from g502hub import winplat  # noqa: E402
from g502hub.gui import appicons  # noqa: E402
from g502hub.rules import Rule  # noqa: E402
from test_windows import live_state, qapp, settle, windows  # noqa: E402,F401,F811
from test_window_dpi import window  # noqa: E402,F401
from test_pc_pages import cards, games, pc_state  # noqa: E402,F401
from test_pc_rules import engine, tick  # noqa: E402,F401


def red_icon(*_):
    pixmap = QPixmap(48, 48)
    pixmap.fill(QColor("#e03030"))
    return QIcon(pixmap)


@pytest.fixture
def exe(monkeypatch, qapp):  # noqa: F811
    """Windows' icon for any program file: a red square; the paths it was asked for."""
    asked = []
    monkeypatch.setattr(appicons, "exe_icon", lambda path: (asked.append(path), red_icon())[1])
    return asked


def test_programs_are_named_as_rules_name_them():
    assert appicons.key("EldenRing.exe") == "eldenring"
    assert appicons.key(r"C:\Games\ELDEN RING\Game\eldenring.exe") == "eldenring"
    assert appicons.key("") == "" and appicons.key(None) == ""


def test_an_icon_is_kept_and_shows_after_the_program_closes(exe):
    shown = []
    appicons.notifier().changed.connect(shown.append)
    icon = appicons.remember("EldenRing", r"C:\Games\eldenring.exe")
    assert icon is not None and not icon.isNull() and exe == [r"C:\Games\eldenring.exe"]
    assert (appicons.folder() / "eldenring.png").is_file() and shown == ["eldenring"]
    appicons.forget_all()  # a restart: only the PNG is left
    again = appicons.icon_of("eldenring", look=False)
    assert again is not None and again.pixmap(16, 16).toImage().pixelColor(8, 8) == QColor("#e03030")
    assert appicons.remember("eldenring", r"C:\elsewhere.exe") is again and len(exe) == 1  # kept: not taken again


def test_a_running_program_gives_its_icon_and_a_missing_one_is_looked_for_now_and_then(exe, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(appicons.time, "monotonic", lambda: clock[0])
    looked = []
    running = {10: r"C:\Program Files\Steam\steam.exe"}
    monkeypatch.setattr(winplat, "processes", lambda: (looked.append(1), dict(running))[1])
    assert appicons.icon_of("steam") is not None and exe == [r"C:\Program Files\Steam\steam.exe"]
    assert appicons.icon_of("cs2") is None and appicons.icon_of("cs2") is None
    assert len(looked) == 1  # one list of programs served both lookups
    clock[0] += 10
    assert appicons.icon_of("cs2") is None and len(looked) == 1  # not again for a while
    running[11] = r"D:\SteamLibrary\steamapps\common\cs2\game\bin\win64\cs2.exe"
    clock[0] += appicons.RETRY_S
    assert appicons.icon_of("cs2") is not None and len(looked) == 2
    assert appicons.icon_of("cs2", look=False) is not None


def test_no_icon_when_the_programs_cant_be_listed(monkeypatch, qapp):  # noqa: F811
    monkeypatch.setattr(winplat, "processes", MagicMock(side_effect=OSError("denied")))
    assert appicons.icon_of("eldenring") is None  # the page still opens


def test_the_program_in_front_is_kept_when_it_comes_to_the_front(exe, monkeypatch):
    monkeypatch.setattr(winplat, "process_path", lambda pid: {4242: r"C:\Games\cod.exe"}.get(pid, ""))
    appicons.seen("cod", 4242)
    assert exe == [r"C:\Games\cod.exe"] and appicons.icon_of("cod", look=False) is not None
    appicons.seen("cod", 4242)
    assert len(exe) == 1
    appicons.seen("notepad", 1)  # its path can't be read: nothing
    assert appicons.icon_of("notepad", look=False) is None


def test_which_program_a_rule_is_for():
    assert appicons.rule_program(Rule("Elden Ring", "app", "EldenRing")) == "eldenring"
    assert appicons.rule_program(Rule("Old", "app", "exe:cs2")) == "cs2"
    assert appicons.rule_program(Rule("YouTube", "media", "youtube")) == ""
    assert appicons.rule_program(Rule("Docs", "title", "Google Docs")) == ""
    assert appicons.rule_program(Rule("Windows", "default", "default")) == ""
    assert appicons.rule_program(None) == ""


def test_a_profile_takes_the_icon_of_a_rule_that_loads_it(exe):
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    music = Rule("Music", "media", "spotify")
    souls = Rule("Elden Ring", "app", "eldenring")
    assert appicons.profile_icon([music, souls]) is appicons.icon_of("eldenring")
    assert appicons.profile_icon([music]) is None and appicons.profile_icon([]) is None


def test_the_tile_shows_a_glyph_until_the_icon_is_found(exe, monkeypatch):
    monkeypatch.setattr(winplat, "processes", lambda: {})
    tile = appicons.AppTile(Rule("Elden Ring", "app", "eldenring"))
    assert tile.icon is None and not tile.grab().isNull()  # its kind's glyph
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")  # it came to the front
    assert tile.icon is not None and not tile.grab().isNull()
    assert appicons.AppTile(Rule("YouTube", "media", "youtube")).glyph == "list-video"
    assert appicons.AppTile(Rule("Windows", "default", "default")).glyph == "monitor"


def test_rule_cards_show_their_programs_icon(games, exe):  # noqa: F811
    page = games
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    page.engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    page.refresh()
    tiles = {c.rule.name: c.tile for c in cards(page)}
    assert tiles["Elden Ring"].icon is not None
    assert tiles["Windows"].icon is None and tiles["Windows"].glyph == "monitor"


def test_picking_a_program_file_keeps_its_icon(games, exe, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QFileDialog
    page = games
    page.new_rule("New rule", "app", "")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (r"C:\Games\cod.exe", "")))
    page._recent_picked(page.recent.findData(page.BROWSE))
    assert page.value.text() == "cod" and exe == [r"C:\Games\cod.exe"]
    assert appicons.icon_of("cod", look=False) is not None


def test_the_program_lists_show_icons_when_known(games, exe):  # noqa: F811
    page = games
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    page.new_rule("New rule", "app", "")
    index = page.recent.findData("eldenring")
    assert index >= 0 and not page.recent.itemIcon(index).isNull()
    from PySide6.QtWidgets import QMenu
    menu = QMenu()
    page._fill_add_menu_windows(menu)
    with_icons = [a.text() for a in menu.actions() if not a.icon().isNull()]
    assert any("eldenring" in t for t in with_icons)


def test_the_profile_in_the_top_bar_shows_the_rules_program(window, exe):  # noqa: F811
    w = window
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    souls = Rule("Elden Ring", "app", "eldenring", pc=True, profile=w.state.pc_current, profiles=[w.state.pc_current])
    w.rules.active = souls
    w._check_profile_picture()
    assert w.profile_box.picture is not None and not w.profile_box.grab().isNull()
    w.rules.active = None
    w._check_profile_picture()
    assert w.profile_box.picture is None  # no rule: the colored dot


def test_the_profile_menu_shows_each_profiles_program(window, exe, monkeypatch):  # noqa: F811
    from g502hub.gui import chrome
    w = window
    appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    w.rules.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile=w.state.pc_current,
                     profiles=[w.state.pc_current]))
    rows = []
    real = chrome.Menu.row
    monkeypatch.setattr(chrome.Menu, "row", lambda self, title, callback=None, on_right=None, **kw:
                        (rows.append((title, kw.get("picture"))), real(self, title, callback, on_right, **kw))[1])
    monkeypatch.setattr(w, "_popup", lambda *a, **k: None)
    w._profile_menu()
    pictures = dict(rows)
    assert pictures[w.state.pc_current] is not None
    row = chrome._Row("Souls", sub="Elden Ring (default)", color="#ff8800", picture=appicons.icon_of("eldenring"))
    assert not row.grab().isNull()


def test_the_tray_card_shows_the_rules_program(exe):
    from g502hub.gui import system
    icon = appicons.remember("eldenring", r"C:\Games\eldenring.exe")
    card = system.show_tray_card("Profile: Souls", "Rule: Elden Ring", None, icon=icon)
    assert card.icon is icon and not card.grab().isNull()
    card = system.show_tray_card("Profile: Windows Default", "Rule: Windows", None)
    assert card.icon is None
    card.hide()


def test_the_rules_engine_keeps_the_icon_of_the_app_in_front(engine, monkeypatch):  # noqa: F811
    from g502hub import context
    seen = []
    monkeypatch.setattr(appicons, "seen", lambda name, pid: seen.append((name, pid)))
    souls = context.Context(app="eldenring", title="ELDEN RING", pid=4242, game=None, media=())
    tick(engine, souls)
    tick(engine, souls)  # still in front: once
    assert seen == [("eldenring", 4242)]
    monkeypatch.setattr(appicons, "seen", MagicMock(side_effect=RuntimeError("no icon")))
    tick(engine, context.Context(app="cod", title="COD", pid=7, game=None, media=()))
    assert engine.context.app == "cod"  # an icon that can't be had never stops the rules
