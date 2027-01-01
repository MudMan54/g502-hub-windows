"""The pages with ON-BOARD memory off: asking before unsaved changes go, the profiles saved on the
PC, their scripts, and rules that load them."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from g502hub import pcprofiles, rules, settings  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402
from g502hub.gui import labels, unsaved  # noqa: E402
from g502hub.gui.pages.games import RuleCard  # noqa: E402
from g502hub.rules import Rule  # noqa: E402

from test_windows import live_state, qapp, settle, windows  # noqa: E402,F401,F811

DEVICE = "046d:c095"


class Pending:
    def __init__(self, name="Work"):
        self.onboard, self.pc_current, self.has_pending = False, name, True
        self.pc_names = ["Work", "Play"]
        self.calls = []

    def write_now(self):
        self.calls.append("save")

    def discard_changes(self, reload=True):
        self.calls.append(("discard", reload))

    def pc_load(self, name):
        self.calls.append(("load", name))


@pytest.mark.parametrize("answer, calls, ok", [
    (QMessageBox.StandardButton.Save, ["save", ("load", "Play")], True),
    (QMessageBox.StandardButton.Discard, [("discard", False), ("load", "Play")], True),
    (QMessageBox.StandardButton.Cancel, [], False),
])
def test_another_profile_asks_about_unsaved_changes_first(qapp, monkeypatch, answer, calls, ok):
    asked = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: asked.append(a[2]) or answer))
    s = Pending()
    unsaved.switch_to(None, s, "Play")
    assert s.calls == calls and "“Work”" in asked[0]
    s = Pending()
    assert unsaved.resolve(None, s, "turning ON-BOARD memory on") is ok
    if answer == QMessageBox.StandardButton.Discard:
        assert s.calls == [("discard", True)]  # nothing loads next: the mouse is read again


def test_nothing_to_ask_without_changes(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: pytest.fail("asked")))
    s = Pending()
    s.has_pending = False
    unsaved.switch_to(None, s, "Play")
    assert s.calls == [("load", "Play")]


def test_a_profile_without_a_name_asks_for_one(qapp, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Aim: training", True)))
    saved = []
    s = SimpleNamespace(onboard=False, pc_current=None, pc_names=[], pc_save=lambda name: saved.append(name) or True)
    assert unsaved.save(None, s) and saved == ["Aim training"]


@pytest.fixture
def pc_state(live_state):
    live_state.set_onboard(False)
    settle(live_state)
    return live_state


def test_right_click_actions_on_a_saved_profile(pc_state, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog, QInputDialog
    from g502hub.gui import pcactions
    s = pc_state
    s.pc_save_copy("Work")
    settings.update(rules=[Rule("Elden Ring", "app", "eldenring", pc=True, profile="Work",
                                profiles=["Work"]).to_dict()])
    assert pcactions.used_by("Work") == ["Elden Ring"]
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Office", True)))
    assert pcactions.rename(None, s, "Work") == "Office" and "Office" in s.pc_names
    assert pcactions.duplicate(None, s, "Office") == "Office copy"
    out = tmp_path / "Office.g502profile"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(out), "")))
    assert pcactions.export(None, s, "Office") == str(out) and out.exists()
    settings.update(rules=[Rule("Elden Ring", "app", "eldenring", pc=True, profile="Office",
                                profiles=["Office"]).to_dict()])
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(a[2]) or
                                                             QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: asked.append(a[2])))
    assert pcactions.delete(None, s, "Office copy") and "Office copy" not in s.pc_names
    assert pcactions.delete(None, s, "Office") and "taken out of these rules: Elden Ring" in asked[-1]
    assert not pcactions.delete(None, s, "Windows Default")  # it stays, and says why
    assert "can't be deleted" in asked[-1]


def test_the_scripts_page_shows_only_saved_profiles_in_windows_mode(pc_state):
    from g502hub.gui.pages.scripts import ScriptsPage
    s = pc_state
    engine = MagicMock(running=False, error=None)
    engine.get.return_value = SimpleNamespace(enabled=False, source="")
    engine.log_tail.return_value = []
    page = ScriptsPage(s, MagicMock(), MagicMock(), engine)
    assert [c.slot for c in page.cards] == ["Windows Default"]
    s.set_onboard(True)
    page.refresh()
    assert [c.slot for c in page.cards] == list(range(1, len(s.profiles) + 1))


def test_scripts_are_kept_with_each_profile(pc_state):
    from g502hub.effects.sink import Sink
    from g502hub.gui.lua_engine import LuaEngine
    from g502hub.gui.macro_engine import MacroEngine
    from g502hub.gui.pages.scripts import ScriptsPage
    from g502hub.keylabels import KeyLabels

    class Quiet(Sink):
        def _emit(self, *events):
            pass

    s = pc_state
    s.pc_save_copy("Profile 2")
    macros = MacroEngine(s, KeyLabels())
    lua = LuaEngine(s, macros, sink=Quiet(), enable_kbdmon=False)
    try:
        page = ScriptsPage(s, MagicMock(), MagicMock(), lua)
        assert [c.slot for c in page.cards] == s.pc_names and page._slot == "Windows Default"
        page.open_slot("Profile 2")
        page._put("-- for profile 2")
        page._apply_and_reload()
        assert pcprofiles.read("Profile 2", DEVICE).script.source == "-- for profile 2"
        assert lua.get(0).source == ""  # the one in use is another
        page.open_slot("Windows Default")
        page._put("-- in use")
        page._apply_and_reload()
        assert lua.get(0).source == "-- in use"
        assert pcprofiles.read("Windows Default", DEVICE).script.source == "-- in use"
        assert "lua_scripts" not in settings.load() or "0" not in settings.load()["lua_scripts"]
        s.pc_load("Profile 2")
        settle(s)
        assert lua.get(0).source == "-- for profile 2"  # loading a profile brings its script
    finally:
        lua.shutdown()
        macros.shutdown()


@pytest.fixture
def games(pc_state, monkeypatch):
    from g502hub import winplat
    from g502hub.gui.pages.games import GamesPage
    long_title = "A very long window title of a game that would make the panel far too wide " * 3
    monkeypatch.setattr(winplat, "windowed_programs", lambda: [("eldenring", "ELDEN RING"),
                                                               ("averylonggamename", long_title)])
    from g502hub.gui.rules_engine import RulesEngine
    engine = RulesEngine(pc_state, SimpleNamespace(override=None, set_override=lambda spec: None))
    engine.seen_apps = [long_title]
    pc_state.pc_save_copy("Souls")
    settle(pc_state)
    return GamesPage(pc_state, MagicMock(), MagicMock(), engine)


def pick_app(page, name):
    """Picked in the program list (running now, or seen recently) under "This app is in front"."""
    page.trigger.set_value("app")
    page.trigger.changed.emit("app")
    found = page.recent.findData(name)
    if found >= 0:
        page.recent.setCurrentIndex(found)
        page._recent_picked(found)
    else:
        page.value.setText(name)
        page.value.textEdited.emit(name)


def add_profile(page, name):
    page.add_profile.setCurrentIndex(page.add_profile.findData(name))
    page._profile_added(page.add_profile.currentIndex())


def cards(page):
    return [page.rule_list.itemAt(i).widget() for i in range(page.rule_list.count())
            if isinstance(page.rule_list.itemAt(i).widget(), RuleCard)]


def test_rules_have_their_own_profiles_and_a_default(games):
    page, engine = games, games.engine
    page.state.pc_save_copy("Boss")
    page.refresh()
    assert [labels.rule_name(c.rule) for c in cards(page)] == ["Windows"]  # always there, last
    page.new_rule("Elden Ring", "app", "")
    assert page.pages.currentIndex() == 1 and not page.windows_buttons.isHidden() and page.onboard_buttons.isHidden()
    assert not page.name.isReadOnly() and not page.profiles_box.isHidden()
    assert page.recent.currentText() == "Pick a program…" and "Add a profile" in page.profiles_hint.text()
    assert page.trigger.value() == "app"
    assert "A game is running" not in [page.trigger.itemText(i) for i in range(page.trigger.count())]
    pick_app(page, "eldenring")
    assert page.value.text() == "eldenring" and page.recent.currentIndex() == 0
    assert engine.game_rules() == [] and page.rule_unsaved()  # nothing saved before Done
    assert page.editor_title.text() == "New rule •"
    page._commit()  # (what Done saves)
    assert [r.profiles for r in engine.game_rules()] == [[]]  # kept with no profile yet...
    assert engine.mode_rules() == []  # ...but not used until it has one
    add_profile(page, "Souls")
    add_profile(page, "Boss")
    assert engine.game_rules()[0].profiles == []  # not until Done
    page._commit()
    rule = engine.game_rules()[0]
    assert (rule.name, rule.value, rule.profiles, rule.profile) == ("Elden Ring", "eldenring",
                                                                   ["Souls", "Boss"], "Souls")
    assert page.rule_buttons["copy"].isEnabled() and page.rule_buttons["save"].isEnabled()
    page._default_picked("Boss")  # ● on another profile makes it the default
    page._done()
    assert engine.game_rules()[0].profile == "Boss"
    assert [labels.rule_name(c.rule) for c in cards(page)] == ["Elden Ring", "Windows"]
    assert engine.windows_profiles() == ["Windows Default"]  # Souls and Boss are Elden Ring's now
    page.state.pc_save_copy("Work")  # a new profile in no rule: Windows has it
    assert engine.windows_profiles() == ["Windows Default", "Work"]


def test_copy_and_delete_a_rule(games):
    page, engine = games, games.engine
    rule = Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"])
    engine.add(rule)
    undo = []
    page.toast = lambda text, action: undo.append((text, action))
    page.edit(engine.game_rules()[0])
    page.rule_buttons["copy"].click()
    assert [r.name for r in engine.game_rules()] == ["Elden Ring"]  # the copy is saved with Done
    assert page.editing.name == "Elden Ring copy" and page.editing_new and page.rule_unsaved()
    page._done()
    assert [r.name for r in engine.game_rules()] == ["Elden Ring", "Elden Ring copy"]
    assert engine.game_rules()[1].profiles == ["Souls"]
    page.edit(engine.game_rules()[1])
    page.rule_buttons["delete"].click()
    assert [r.name for r in engine.game_rules()] == ["Elden Ring"] and page.pages.currentIndex() == 0
    undo[0][1]()
    assert [r.name for r in engine.game_rules()] == ["Elden Ring", "Elden Ring copy"]
    assert "Souls" in page.state.pc_names  # profiles stay saved


def test_the_windows_rule_picks_the_default_from_the_profiles_no_rule_has(games):
    page, engine = games, games.engine
    page.state.pc_save_copy("Office")
    page.edit(engine.windows_rule())
    assert page.name.isReadOnly() and page.name.text() == "Windows" and page.rule_fields.isHidden()
    assert page.add_profile.isHidden() and not page.rule_buttons["delete"].isEnabled()
    page._default_picked("Office")
    page._done()
    assert engine.windows_rule().profile == "Office"


def test_a_new_profile_from_the_settings_in_use(games, monkeypatch):
    from g502hub.gui import unsaved
    page, engine = games, games.engine
    monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion: suggestion)
    page.new_rule("Delta Force", "app", "deltaforce")
    add_profile(page, page.NEW_PROFILE)
    page._done()
    assert "Delta Force" in page.state.pc_names
    assert engine.game_rules()[0].profiles == ["Delta Force"]


def test_save_and_load_a_rule_file_with_its_profiles(games, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    out = tmp_path / "Elden Ring.g502rule"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(out), "")))
    page.save_rule_file(engine.game_rules()[0])
    assert out.exists()
    # on another PC: the rule comes in, with its profile; here the name is taken by another profile
    engine.remove(engine.game_rules()[0].id)
    other = pcprofiles.path_of("Souls")
    other.write_text(other.read_text(encoding="utf-8").replace('"pc": {', '"pc": {"note": "changed", ', 1),
                     encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(out), "")))
    page._load_rule_file()
    assert engine.game_rules() == [] and page.editing_new  # opened to look at: Done adds it
    assert "Souls (2)" in page.state.pc_names  # its profile came in already
    page._done()
    rule = engine.game_rules()[0]
    assert rule.name == "Elden Ring" and rule.profiles == ["Souls (2)"] and rule.profile == "Souls (2)"
    out.write_text("not a rule", encoding="utf-8")
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warned.append(a[2])))
    page._load_rule_file()
    assert warned and "Couldn't load" in warned[0]


def test_a_rule_waits_for_something_to_look_for(games):
    page = games
    page.new_rule("Video", "title", "")
    add_profile(page, "Souls")
    page._commit()
    assert "look for" in page.value_hint.text()
    assert [r.value for r in page.engine.game_rules()] == [""] and page.engine.mode_rules() == []  # kept, not used
    page.value.setText("YouTube")
    page.value.textEdited.emit("YouTube")
    page._done()
    assert page.engine.game_rules()[0].value == "YouTube"


def test_the_editor_is_never_wider_than_its_panel(games):
    page = games
    for trigger in ("app", "media"):
        page.edit(Rule("Long", trigger, "averylonggamename"), new=True)
        page._show_value_inputs()
        editor = page.editor_page
        assert editor.minimumSizeHint().width() < 400, trigger


def test_on_board_rules_keep_their_list_and_buttons(games):
    page = games
    page.new_rule("Elden Ring", "app", "eldenring")
    page.state.set_onboard(True)
    settle(page.state)
    assert page.pages.currentIndex() == 0  # ON-BOARD memory: the list of its rules
    page.edit(Rule("Elden Ring", "app", "eldenring", slot=2), new=True)
    assert not page.onboard_buttons.isHidden() and not page.slot_box.isHidden() and not page.rule_fields.isHidden()
    assert page.windows_buttons.isHidden() and not page.name.isReadOnly() and page.profiles_box.isHidden()
    assert page.profile_note.isHidden() and not page.engine.mode_rules()


# ------------------------------------------------------------ the rail's Save and Load, the Profile drop-down

def window_for(state, rule_list=()):
    from g502hub.gui.app import MainWindow
    from g502hub.gui.rules_engine import RulesEngine
    engine = RulesEngine(state, SimpleNamespace(override=None, set_override=lambda spec: None))
    for rule in rule_list:
        engine.add(rule)
    w = SimpleNamespace(state=state, tr=lambda text: text, rules=engine, profile_box=None,
                        _popup=lambda *a: None, _profile_color=lambda p: None, _pc_profile_actions=lambda *a: None)
    for name in ("save_profile_as", "load_profile_file", "_pc_profile_menu"):
        setattr(w, name, getattr(MainWindow, name).__get__(w))
    return w


def test_the_rails_save_saves_the_settings_under_the_name_asked(pc_state, monkeypatch):
    s = pc_state
    asked = []
    monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion: asked.append(suggestion) or "Aim")
    window_for(s).save_profile_as()
    settle(s)
    assert asked == ["Windows Default"]  # the profile in use is offered
    assert "Aim" in s.pc_names and s.pc_current == "Aim" and not s.has_pending


def test_the_rails_load_loads_a_saved_profile_or_a_file_from_elsewhere(pc_state, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    s = pc_state
    s.pc_save_copy("Souls")
    picked = {"path": str(pcprofiles.path_of("Souls"))}
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (picked["path"], "")))
    w = window_for(s)
    w.load_profile_file()
    settle(s)
    assert s.pc_current == "Souls"
    outside = tmp_path / "Raid night.g502profile"
    outside.write_text(pcprofiles.path_of("Souls").read_text(encoding="utf-8"), encoding="utf-8")
    picked["path"] = str(outside)
    w.load_profile_file()
    settle(s)
    assert s.pc_current == "Raid night" and pcprofiles.path_of("Raid night").is_file()
    s.set_onboard(True)
    picked["path"] = str(pcprofiles.path_of("Souls"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: pytest.fail("asked")))
    w.load_profile_file()  # nothing to load into with ON-BOARD memory


def test_the_profile_drop_down_says_which_rules_load_each_profile(pc_state):
    s = pc_state
    s.pc_save_copy("Souls")
    s.pc_save_copy("Boss")
    menu = MagicMock()
    rule_list = [Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls", "Boss"])]
    w = window_for(s, rule_list)
    w._pc_profile_menu(menu)
    rows = {c.args[0]: c.kwargs["sub"] for c in menu.row.call_args_list}
    assert rows["Windows Default"] == "In use · Windows (default)"
    assert rows["Souls"] == "Elden Ring (default)" and rows["Boss"] == "Elden Ring"
    w.rules.rule_profile = "Windows Default"
    s.pc_load("Boss")  # picked to edit
    settle(s)
    menu = MagicMock()
    w._pc_profile_menu(menu)
    rows = {c.args[0]: c.kwargs["sub"] for c in menu.row.call_args_list}
    assert rows["Boss"] == "Editing · Elden Ring" and rows["Windows Default"] == "Active rule · Windows (default)"


def test_the_rails_save_and_load_fit_long_names_and_mirror_in_arabic(qapp):
    from PySide6.QtCore import Qt
    from g502hub.gui.chrome import RailAction
    action = RailAction("Speichern", "file-down")
    action.resize(88, 40)
    action.grab()  # paints, a long name made to fit
    action.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    action.grab()
    action.set_compact(True)
    assert action.height() == 34


# ------------------------------------------------------------ editing a profile that isn't the active rule's

def test_the_profile_window_names_the_active_rules_profile_with_an_editing_chip(pc_state):
    from PySide6.QtWidgets import QPushButton
    from g502hub.gui.app import MainWindow
    from g502hub.gui.chrome import ProfilePill
    s = pc_state
    s.pc_save_copy("COD")
    w = window_for(s)
    w.profile_box, w.editing_chip, w.live_dpi = ProfilePill(), QPushButton(), MagicMock()
    w._profile_color = lambda p: "#ffffff"
    w.editing_profile = lambda: False
    w._making_room = lambda: False  # no note after the profile name
    w._profile_picture = lambda: None
    fill = MainWindow._fill_profile_box.__get__(w)
    w.rules.rule_profile = "Windows Default"
    fill()
    assert w.profile_box.text() == "WINDOWS DEFAULT" and w.editing_chip.isHidden()
    s.pc_load("COD")  # picked to edit
    settle(s)
    fill()
    assert w.profile_box.text() == "WINDOWS DEFAULT"  # still the active rule's
    assert not w.editing_chip.isHidden() and w.editing_chip.text().startswith("EDITING COD")
    w.rules.rule_profile = "COD"  # its game came to the front: nothing being edited apart
    fill()
    assert w.profile_box.text() == "COD" and w.editing_chip.isHidden()


@pytest.mark.parametrize("answer, saved, discarded, finished", [
    ("Save", True, False, True), ("Discard", False, True, True), ("Cancel", False, False, False)])
def test_done_editing_with_unsaved_changes_asks_first(monkeypatch, answer, saved, discarded, finished):
    from g502hub.gui.app import MainWindow
    calls = []
    w = SimpleNamespace(tr=lambda t: t, state=SimpleNamespace(has_pending=True, write_now=lambda: calls.append("save"),
                                                             discard_changes=lambda reload: calls.append("discard")),
                        rules=SimpleNamespace(editing="COD", finish_editing=lambda: calls.append("finish")))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: getattr(QMessageBox.StandardButton, answer))
    monkeypatch.setattr(QMessageBox, "__init__", lambda self, *a: None)
    monkeypatch.setattr(QMessageBox, "setDefaultButton", lambda self, b: None)
    MainWindow.done_editing(w)
    assert ("save" in calls, "discard" in calls, "finish" in calls) == (saved, discarded, finished)


def test_the_done_editing_question_offers_save_and_discard_only_for_unsaved_changes(qapp):
    from g502hub.gui.doneediting import DoneEditingCard
    card = DoneEditingCard()
    answers = []
    card.answered.connect(answers.append)
    card.ask("COD", "Windows Default", unsaved=False)
    assert "Are you done editing “COD”?" == card.title.text() and "Windows Default" in card.text.text()
    assert not card.buttons["done"].isHidden() and card.buttons["save"].isHidden()
    card.buttons["done"].click()
    assert answers == ["done"] and card.isHidden()
    card.ask("COD", "Souls", unsaved=True)
    assert card.buttons["done"].isHidden() and not card.buttons["save"].isHidden() and "unsaved" in card.text.text()
    card.buttons["keep"].click()
    assert answers == ["done", "keep"]


def test_the_editor_sets_the_wait_with_a_default_for_the_kind(games):
    page, engine = games, games.engine
    page.new_rule("Excel", "app", "excel")
    page.value.setText("excel")
    assert page.wait_box.currentData() is None and page.wait_box.currentText() == "Default for this kind (0.5 s)"
    assert [page.wait_box.itemData(i) for i in range(1, page.wait_box.count())] == list(rules.WAIT_CHOICES_S)
    page.trigger.set_value("media")
    page.trigger.changed.emit("media")
    assert page.wait_box.currentText() == "Default for this kind (3 s)"
    page.trigger.set_value("app")
    page.trigger.changed.emit("app")
    page.wait_box.setCurrentIndex(page.wait_box.findData(2.0))
    add_profile(page, "Souls")
    page._done()
    rule = engine.game_rules()[0]
    assert rule.wait_s == 2.0
    card = cards(page)[0]
    assert "lets go after 2 s" in card.findChildren(QLabel)[1].text()
    page.edit(rule)
    assert page.wait_box.currentData() == 2.0


# ------------------------------------------------------------ New profile

def test_new_profile_has_the_factory_settings_and_is_loaded_to_edit(pc_state, monkeypatch):
    from g502hub import onboard
    from g502hub.gui import pcactions
    s = pc_state
    assert s.factory  # read from the mouse's ROM
    monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion: suggestion)
    assert pcactions.new_profile(None, s) == "New profile"
    settle(s)
    assert s.pc_current == "New profile" and "New profile" in s.pc_names
    saved = pcprofiles.read("New profile", s.device_id, s._sector_size())
    assert saved.profile.encode() == onboard.Profile.decode(onboard.seal(s.factory[0].raw)).encode()
    assert not saved.script.to_dict().get("source")  # no Lua script
    monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion: suggestion)
    assert pcactions.new_profile(None, s) == "New profile (2)"  # the next free name


def test_new_profile_wont_replace_windows_default_or_the_one_in_use(pc_state, monkeypatch):
    from g502hub.gui import pcactions
    s = pc_state
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warned.append(a[2])))
    for name in ("Windows Default", "windows default"):
        monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion, n=name: n)
        assert pcactions.new_profile(None, s) is None
    assert len(warned) == 2 and s.pc_current == "Windows Default"
    s.set_onboard(True)
    assert pcactions.new_profile(None, s) is None  # ON-BOARD memory: the Profiles page has the slots


def test_new_profile_asks_about_unsaved_changes_first(pc_state, monkeypatch):
    from g502hub.gui import pcactions
    s = pc_state
    monkeypatch.setattr(unsaved, "ask_name", lambda parent, state, title, suggestion: "Fresh")
    monkeypatch.setattr(unsaved, "resolve", lambda parent, state, loading=False: False)  # Cancel
    assert pcactions.new_profile(None, s) is None and "Fresh" not in s.pc_names


def test_new_profile_sits_after_the_sensitivity_title_in_windows_mode(pc_state):
    from g502hub.gui.pages.sensitivity import SensitivityPage
    page = SensitivityPage(pc_state, MagicMock(), MagicMock())
    button = page.new_profile_btn
    assert not button.isHidden() and button.isEnabled() and button.text() == "New profile"
    head = button.parentWidget().layout()
    rows = [head.itemAt(i).layout() for i in range(head.count()) if head.itemAt(i).layout()]
    row = next(r for r in rows if r.indexOf(button) >= 0)
    assert row.itemAt(0).widget().text() == "Sensitivity" and row.indexOf(button) == 1  # right after it
    pc_state.set_onboard(True)
    assert button.isHidden()


def test_right_click_on_the_profile_window_offers_new_profile(pc_state, qapp):
    from PySide6.QtCore import QPoint
    from g502hub.gui.app import MainWindow
    from g502hub.gui.chrome import ProfilePill
    pill = ProfilePill()
    where = []
    pill.rightClicked.connect(where.append)
    from PySide6.QtGui import QContextMenuEvent
    pill.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(105, 205)))
    assert where == [QPoint(105, 205)]
    from PySide6.QtWidgets import QWidget
    holder = QWidget()  # the window, as far as the menu needs one
    holder.state, holder.tr = pc_state, (lambda t: t)
    MainWindow._profile_box_actions(holder, QPoint(0, 0))
    assert holder._actions_menu.isVisible()
    holder._actions_menu.close()



# ------------------------------------------------------------ Done keeps a new rule

def test_done_keeps_a_new_rule_even_before_it_has_a_program_and_a_profile(games):
    page, engine = games, games.engine
    page.new_rule("New rule", "app", "")
    page.name.setText("COD")  # named, nothing else yet
    page.name.textEdited.emit("COD")
    page._done()
    rule = engine.game_rules()[0]
    assert (rule.name, rule.value, rule.profiles) == ("COD", "", [])
    assert engine.mode_rules() == []  # not used yet
    card = next(c for c in cards(page) if c.rule.id == rule.id)
    texts = [w.text() for w in card.findChildren(QLabel)]
    assert "Not watching for anything yet" in texts
    assert "Not used yet: pick what it watches for, and add a profile." in texts
    page.edit(rule)  # finished later: a game, then a profile
    pick_app(page, "cs2")
    page._done()
    assert engine.game_rules()[0].value == "cs2" and engine.mode_rules() == []
    page.edit(engine.game_rules()[0])
    add_profile(page, "Souls")
    page._done()
    assert [r.name for r in engine.mode_rules()] == ["COD"] and len(engine.game_rules()) == 1


def test_done_keeps_a_new_rule_with_a_program_and_no_profile(games):
    page, engine = games, games.engine
    page.new_rule("New rule", "app", "")
    pick_app(page, "cs2")
    page._done()  # straight away
    assert [(r.value, r.profiles) for r in engine.game_rules()] == [("cs2", [])]
    card = next(c for c in cards(page) if c.rule.id == engine.game_rules()[0].id)
    assert "Not used yet: add a profile." in [w.text() for w in card.findChildren(QLabel)]


def test_new_then_done_with_nothing_set_adds_nothing(games):
    page, engine = games, games.engine
    page.new_rule("New rule", "app", "")
    page._done()
    assert engine.game_rules() == []
    page.new_rule("Chrome", "app", "chrome")  # "While Chrome is in front": it watches for that already
    page._done()
    assert [(r.name, r.value) for r in engine.game_rules()] == [("Chrome", "chrome")]


def test_delete_on_a_new_rule_doesnt_keep_it(games):
    page, engine = games, games.engine
    page.new_rule("New rule", "app", "")
    page.name.setText("Gone")
    page.name.textEdited.emit("Gone")
    page._delete()
    assert engine.game_rules() == []



# ------------------------------------------------------------ only Done saves a rule

def test_leaving_a_rule_without_done_asks_and_keeps_it_as_it_was(games, monkeypatch):
    from g502hub.gui.pages import games as games_mod
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    asked = []
    answer = ["keep"]
    monkeypatch.setattr(games_mod, "ask_unsaved_rule", lambda parent, name: (asked.append(name), answer[0])[1])
    page.edit(engine.game_rules()[0])
    page._escape()  # nothing changed: no question
    assert asked == [] and page.editing is None
    page.edit(engine.game_rules()[0])
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    assert page.editor_title.text() == "Edit rule •" and engine.game_rules()[0].name == "Elden Ring"
    page._escape()  # Esc: the changes are thrown away, nothing asked
    assert asked == [] and page.editing is None and engine.game_rules()[0].name == "Elden Ring"
    page.edit(engine.game_rules()[0])
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    assert not page.can_leave() and engine.game_rules()[0].name == "Elden Ring"  # another page: it asks (Keep)
    assert asked == ["Elden Ring NG+"] and page.editing is not None and page.pages.currentIndex() == 1
    answer[0] = "discard"
    assert page.can_leave() and page.editing is None and engine.game_rules()[0].name == "Elden Ring"
    page.edit(engine.game_rules()[0])
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    answer[0] = "save"
    page.rule_buttons["new"].click()  # New asks too; Save keeps it, then the new rule opens
    assert engine.game_rules()[0].name == "Elden Ring NG+" and page.editing_new
    page._escape()  # a blank new rule: nothing to lose
    assert len(asked) == 3 and page.editing is None  # Keep, Discard and Save: each time it asked


def test_a_change_put_back_isnt_unsaved(games):
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    page.edit(engine.game_rules()[0])
    page.name.setText("Other")
    page.name.textEdited.emit("Other")
    assert page.rule_unsaved()
    page.name.setText("Elden Ring")
    page.name.textEdited.emit("Elden Ring")
    assert not page.rule_unsaved() and page.editor_title.text() == "Edit rule"


def test_the_window_asks_the_rule_editor_before_another_page_or_on_board_memory():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from g502hub.gui.app import MainWindow
    from g502hub.gui.pages import Page
    staying = SimpleNamespace(can_leave=lambda: False, has_unsaved=lambda: True)
    buttons = [MagicMock(), MagicMock()]
    w = SimpleNamespace(side=SimpleNamespace(currentIndex=lambda: 0), pages=[staying, None],
                        rail_group=SimpleNamespace(button=lambda i: buttons[i]), page=staying,
                        page_at=MagicMock())
    MainWindow.show_page(w, 1)
    buttons[0].setChecked.assert_called_once_with(True) and w.page_at.assert_not_called()
    w.page_at.assert_not_called()
    assert MainWindow._pages_can_leave(w) is False
    state = SimpleNamespace(onboard=False)
    w2 = SimpleNamespace(state=state, _pages_can_leave=lambda: False, _onboard_changed=MagicMock())
    MainWindow.toggle_onboard(w2, True)
    w2._onboard_changed.assert_called_once_with(False)  # the switch goes back
    assert Page.can_leave(SimpleNamespace()) is True and Page.has_unsaved(SimpleNamespace()) is False



# ------------------------------------------------------------ games are apps in front

def test_this_app_is_in_front_picks_a_program_running_seen_or_from_its_file(games, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    page = games
    page.engine.seen_apps = ["obs64", "g502hub"]
    page.new_rule("New rule", "app", "")
    items = [page.recent.itemText(i) for i in range(page.recent.count())]
    assert items[0] == "Pick a program…" and "obs64" in items and "g502hub" not in items
    assert "Running now: eldenring.exe · ELDEN RING" in items and items[-1] == "Browse for a program file…"
    page.recent.setCurrentIndex(page.recent.findData("eldenring"))
    page._recent_picked(page.recent.currentIndex())
    assert page.value.text() == "eldenring" and page.rule_unsaved()
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (r"C:\Games\Call of Duty\cod.exe", "")))
    page._recent_picked(page.recent.findData(page.BROWSE))
    assert page.value.text() == "cod" and page.recent.currentIndex() == 0
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    page._recent_picked(page.recent.findData(page.BROWSE))  # cancelled: as it was
    assert page.value.text() == "cod"
    assert "Pick or type the program first." not in page.value_hint.text()



def test_new_rule_lists_every_program_running_not_just_ones_seen_in_front(games, monkeypatch):
    from PySide6.QtWidgets import QMenu
    from g502hub import winplat
    page = games
    page.engine.seen_apps = ["chrome", "g502hub"]
    monkeypatch.setattr(winplat, "windowed_programs", lambda: [
        ("chrome", "YouTube - Google Chrome"), ("discord", "Discord"), ("eldenring", "ELDEN RING"),
        ("G502Hub", "G502 Hub")])
    menu = QMenu()
    page._fill_add_menu_windows(menu)
    texts = [a.text() for a in menu.actions()]
    assert "Used recently" in texts and "Running now" in texts
    assert texts.index("While chrome is in front") < texts.index("Running now")  # recent first
    assert "While discord is in front  ·  Discord" in texts and "While eldenring is in front  ·  ELDEN RING" in texts
    assert sum("chrome" in t for t in texts) == 1  # not twice
    assert not any("g502hub" in t.lower() and "While" in t for t in texts)  # not G502 Hub itself
    menu.actions()[texts.index("While eldenring is in front  ·  ELDEN RING")].trigger()
    assert page.editing_new and (page.editing.name, page.editing.value) == ("eldenring", "eldenring")


# ------------------------------------------------------------ where Load and Save open

def test_rule_files_load_and_save_in_the_rules_folder(games, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from g502hub import rulestore
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (asked.append(a[2]), ("", ""))[1]))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (asked.append(a[2]), ("", ""))[1]))
    page.save_rule_file(engine.game_rules()[0])
    page._load_rule_file()
    assert asked == [str(rulestore.folder() / "Elden Ring.g502rule"), str(rulestore.folder())]  # Documents\\g502\\rules


def test_profiles_export_and_load_in_the_profiles_folder(pc_state, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from g502hub.gui import pcactions
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (asked.append(a[2]), ("", ""))[1]))
    pcactions.export(None, pc_state, "Windows Default")
    assert asked == [str(pcprofiles.folder() / "Windows Default.g502profile")]  # Documents\\g502


def test_scripts_load_and_save_in_the_scripts_folder(pc_state, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from g502hub import winplat
    from g502hub.gui.pages.scripts import ScriptsPage
    engine = MagicMock(running=False, error=None)
    engine.get.return_value = SimpleNamespace(enabled=False, source="")
    engine.log_tail.return_value = []
    page = ScriptsPage(pc_state, MagicMock(), MagicMock(), engine)
    page.editor.setPlainText("print('hi')")
    asked = []
    out = winplat.scripts_dir() / "mine.lua"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (asked.append(a[2]), (str(out), ""))[1]))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (asked.append(a[2]), ("", ""))[1]))
    page._save_script_file()
    page._import_script()
    assert asked == [str(winplat.scripts_dir() / "Windows Default.lua"), str(winplat.scripts_dir())]
    assert out.read_text(encoding="utf-8") == "print('hi')"  # Save to .lua… wrote it



def test_the_rule_editors_discard_throws_the_changes_away(games):
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    page.edit(engine.game_rules()[0])
    assert page.has_draft() and not page.draft_unsaved()  # editing, nothing changed yet
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    assert page.draft_unsaved()
    assert page.discard_rule_btn.objectName() == "Discard" and page.discard_rule_btn.text() == "Discard"
    page.discard_rule_btn.click()
    assert page.editing is None and not page.has_draft() and engine.game_rules()[0].name == "Elden Ring"
    page.new_rule("New rule", "app", "")
    page.name.setText("Never kept")
    page.name.textEdited.emit("Never kept")
    page.discard_rule_btn.click()  # a new rule: not added
    assert [r.name for r in engine.game_rules()] == ["Elden Ring"]


def test_the_top_bars_save_and_discard_work_on_the_rule_in_the_editor(games):
    page, engine = games, games.engine
    engine.add(Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls"]))
    told = []
    page.on_draft = lambda: told.append(page.has_draft())
    page.edit(engine.game_rules()[0])
    page.name.setText("Elden Ring NG+")
    page.name.textEdited.emit("Elden Ring NG+")
    page.apply_draft()  # Save up top: as Done
    assert engine.game_rules()[0].name == "Elden Ring NG+" and page.editing is None
    assert told[0] is True and told[-1] is False  # editing began, then ended
    page.edit(engine.game_rules()[0])
    page.name.setText("Other")
    page.name.textEdited.emit("Other")
    page.discard_draft()  # Discard or Esc up top
    assert engine.game_rules()[0].name == "Elden Ring NG+" and page.editing is None


def test_opening_the_rule_editor_hints_at_more_below(games):
    from g502hub.gui.chrome import ScrollHint
    page = games
    page.panel.scroll_hint = hint = ScrollHint(page.panel)
    shown = []
    hint.page_shown = lambda: shown.append(True)
    page.new_rule("New rule", "app", "")
    page._close_editor()
    assert len(shown) == 2  # the editor came up, then the list again: each hints anew
