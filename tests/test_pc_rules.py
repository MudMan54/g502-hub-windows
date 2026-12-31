"""Rules: apps (games too) in front, and Windows Mode's rules with their own profiles (G HUB style)."""

from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import context, rules  # noqa: E402
from g502hub.gui import labels, rules_engine  # noqa: E402
from g502hub.gui.rules_engine import RulesEngine  # noqa: E402
from g502hub.rules import Rule  # noqa: E402


def ctx(app="", title="", game=None, media=()):
    return context.Context(app=app, title=title, pid=None, game=game, media=media)


def test_the_windows_default_applies_when_nothing_else_does():
    default = Rule("Windows default", "default", rules.DEFAULT, profile="Desktop")
    game = Rule("Elden Ring", "app", "eldenring", profile="Souls")
    assert rules.first_match([default, game], ctx()) is default  # checked last, wherever it is
    assert rules.first_match([default, game], ctx(app="eldenring")) is game
    default.enabled = False
    assert rules.first_match([default, game], ctx()) is None


def test_a_game_is_an_app_in_front_and_earlier_game_rules_come_over():
    rule = Rule("Elden Ring", "app", "eldenring")
    assert rule.matches(ctx(app="eldenring")) and rule.matches(ctx(app="EldenRing"))
    assert not rule.matches(ctx(app="steam"))  # in front, not just running
    assert "game" not in rules.TRIGGERS
    program = Rule.from_dict({"name": "Elden Ring", "trigger": "game", "value": "exe:eldenring", "pc": True,
                              "profiles": ["Souls"], "profile": "Souls"})
    assert (program.trigger, program.value, program.wait_s, program.profiles) == ("app", "eldenring", 1.0, ["Souls"])
    assert Rule.from_dict({"name": "E", "trigger": "game", "value": "exe:eldenring", "wait_s": 5}).wait_s == 5.0
    for steam in ("730", "any"):  # a Steam game, or any game: kept with its profiles, to pick again
        old = Rule.from_dict({"name": "CS2", "trigger": "game", "value": steam, "pc": True, "profiles": ["Work"]})
        assert (old.trigger, old.value, old.wait_s, old.profiles) == ("app", "", None, ["Work"])
        assert not old.matches(ctx(app="cs2"))


def test_rules_say_what_they_do():
    QApplication.instance() or QApplication([])
    assert labels.rule_trigger(Rule("d", "default", rules.DEFAULT)) == "When no other rule matches"
    assert labels.rule_trigger(Rule("e", "app", "eldenring")) == "While eldenring is in front"
    assert labels.rule_trigger(Rule("e", "app", "")) == "Not watching for anything yet"
    rule = Rule("e", "app", "eldenring", lighting="color", color="#ff0000", slot=2, profile="Souls")
    assert labels.rule_action(rule) == "Color #ff0000, profile slot 2"
    assert labels.rule_action(rule, onboard=False) == "Color #ff0000, profile Souls"
    pc = Rule("e", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls", "Boss"])
    again = Rule.from_dict(pc.to_dict())
    assert (again.pc, again.profile, again.profiles) == (True, "Souls", ["Souls", "Boss"])
    assert Rule.from_dict({**pc.to_dict(), "profiles": "junk"}).profiles == []


class PcState(QObject):
    status = Signal(str, str)
    pcRenamed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.onboard, self.connected = False, True
        self.pc_names = ["Windows Default", "Desktop", "Souls", "Work"]
        self.pc_current = "Work"
        self.pending = False
        self.said = []
        self.status.connect(lambda kind, text: self.said.append(text))

    @property
    def has_pending(self):
        return self.pending

    def request_pc(self, name):
        if name == self.pc_current:
            return True
        if self.pending:
            self.status.emit("info", f"“{name}” is waiting")
            return False
        self.pc_current = name
        return True


@pytest.fixture
def engine(monkeypatch):
    QApplication.instance() or QApplication([])
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(rules_engine.time, "monotonic", lambda: clock.now)
    saved = {}
    monkeypatch.setattr(rules_engine.settings, "load", lambda: dict(saved))
    monkeypatch.setattr(rules_engine.settings, "update", lambda **kw: saved.update(kw))
    monkeypatch.setattr(rules_engine.settings, "remove", lambda *keys: [saved.pop(k, None) for k in keys])
    live = SimpleNamespace(override=None)
    live.set_override = lambda spec: setattr(live, "override", spec)
    e = RulesEngine(PcState(), live)
    e.rules.insert(0, Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls", "Work"],
                           wait_s=1.0))
    e.watcher = SimpleNamespace(current=lambda: e._ctx)
    e.clock = clock
    e.saved = saved
    return e


def tick(e, context_now, seconds=0.3):
    e._ctx = context_now
    e.clock.now += seconds
    e._tick()


def test_a_rule_loads_its_profile_and_windows_default_is_there_when_none_matches(engine):
    s = engine.state
    tick(engine, ctx(app="notepad"))
    assert s.pc_current == "Windows Default"  # no rule for this app
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls" and engine.active.name == "Elden Ring"
    for _ in range(12):  # the game quit, and the grace ran out
        tick(engine, ctx())
    assert engine.active is None and s.pc_current == "Windows Default"


def test_a_rules_default_loads_and_its_first_other_profile_when_the_default_is_gone(engine):
    s = engine.state
    rule = engine.game_rules()[0]
    rule.profile = "Work"  # its other profile made the default
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Work"
    for _ in range(12):
        tick(engine, ctx())
    s.pc_names = ["Windows Default", "Desktop", "Souls"]  # Work deleted behind its back
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls"


def test_the_windows_rules_default_is_used_when_nothing_matches_and_in_g502_hub(engine):
    s = engine.state
    engine.windows_rule().profile = "Desktop"
    tick(engine, ctx(app="notepad"))
    assert s.pc_current == "Desktop"
    tick(engine, ctx(app="eldenring"))
    tick(engine, own())
    assert s.pc_current == "Desktop" and engine.active is None


def test_the_windows_rule_has_the_profiles_no_other_rule_has(engine):
    assert engine.windows_profiles() == ["Windows Default", "Desktop"]
    assert [r.name for r in engine.rules_with("Souls")] == ["Elden Ring"]
    assert [r.id for r in engine.rules_with("Desktop")] == [rules_engine.WINDOWS_ID]
    engine.add(Rule("BO6", "app", "bo6", pc=True, profile="Work", profiles=["Work"]))
    assert engine.rules[-1].id == rules_engine.WINDOWS_ID  # stays last
    assert [r.name for r in engine.rules_with("Work")] == ["Elden Ring", "BO6"]
    engine.remove(rules_engine.WINDOWS_ID)
    assert engine.windows_rule() is not None  # always there


def test_windows_mode_and_on_board_memory_each_use_their_own_rules(engine):
    s = engine.state
    video = context.Media("chrome", "", "lofi - YouTube", "", "", "", "Playing")
    engine.rules.insert(0, Rule("Video", "media", "youtube", lighting="color", color="#ff0000"))  # ON-BOARD memory's
    tick(engine, ctx(media=(video,)))
    assert engine.active is None and engine.live.override is None and s.pc_current == "Windows Default"
    s.onboard = True  # and ON-BOARD memory leaves Windows Mode's rules alone
    tick(engine, ctx(app="eldenring"))
    assert engine.active is None
    tick(engine, ctx(media=(video,)))
    assert engine.active.name == "Video"


def test_a_rule_waits_while_changes_are_unsaved(engine):
    s = engine.state
    s.pending = True
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Work" and engine.active.name == "Elden Ring"
    assert any("waiting" in text for text in s.said)
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Work"
    s.pending = False  # saved or discarded: the rule's profile loads
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls"
    s.pending = True  # Windows Default waits too when the game ends
    for _ in range(12):
        tick(engine, ctx())
    assert s.pc_current == "Souls"
    s.pending = False
    tick(engine, ctx())
    assert s.pc_current == "Windows Default"


def own(**kw):
    """G502 Hub's own window in front."""
    return context.Context(app="g502hub", title="G502 Hub", pid=rules_engine.os.getpid(), game=None, media=())


def watch_asks(engine):
    asked = []
    engine.askDone.connect(lambda editing, wanted: asked.append((editing, wanted)))
    engine.askClosed.connect(lambda: asked.append("closed"))
    return asked


def test_a_profile_picked_in_g502_hub_is_edited_and_leaving_asks_if_youre_done(engine):
    s = engine.state
    asked = watch_asks(engine)
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls" and engine.rule_profile == "Souls"
    tick(engine, own())  # the game still runs, but G502 Hub is in front
    assert s.pc_current == "Windows Default" and engine.rule_profile == "Windows Default" and engine.editing is None
    s.pc_current = "Work"  # picked in the Profile window
    tick(engine, own())
    assert engine.picked == "Work" and engine.editing == "Work" and engine.rule_profile == "Windows Default"
    tick(engine, ctx(app="eldenring"))  # clicked into the game: asked, and Work stays meanwhile
    assert asked == [("Work", "Souls")] and engine.holding == "asking"
    for _ in range(3):
        tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Work" and engine.rule_profile == "Souls" and engine.editing == "Work"
    engine.finish_editing()  # Done: the rules take over
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls" and engine.editing is None and engine.picked is None


def test_keep_editing_holds_the_profile_until_done(engine):
    s = engine.state
    asked = watch_asks(engine)
    tick(engine, own())
    s.pc_current = "Work"
    tick(engine, own())
    tick(engine, ctx(app="notepad"))
    assert asked == [("Work", "Windows Default")]
    engine.keep_editing()
    for context_now in (ctx(app="notepad"), ctx(app="eldenring"), ctx(app="notepad")):
        for _ in range(12):
            tick(engine, context_now)
    assert s.pc_current == "Work" and engine.editing == "Work" and engine.rule_profile == "Windows Default"
    tick(engine, own())  # back in G502 Hub and out again: still kept, nothing asked again
    tick(engine, ctx(app="notepad"))
    assert s.pc_current == "Work" and len([a for a in asked if a != "closed"]) == 1
    engine.finish_editing()
    tick(engine, ctx(app="notepad"))
    assert s.pc_current == "Windows Default" and engine.editing is None


def test_back_in_g502_hub_before_answering_keeps_editing(engine):
    s = engine.state
    asked = watch_asks(engine)
    tick(engine, own())
    s.pc_current = "Work"
    tick(engine, own())
    tick(engine, ctx(app="notepad"))
    assert engine.holding == "asking"
    tick(engine, own())
    assert asked[-1] == "closed" and engine.holding is None and s.pc_current == "Work"


def test_leaving_g502_hub_without_editing_switches_without_asking(engine):
    s = engine.state
    asked = watch_asks(engine)
    tick(engine, own())
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls" and not asked


def test_unsaved_changes_ask_too_and_the_switch_waits_for_the_save(engine):
    s = engine.state
    asked = watch_asks(engine)
    tick(engine, own())  # Windows Default, the Windows rule's, edited in G502 Hub
    s.pending = True
    tick(engine, ctx(app="eldenring"))
    assert asked == [("Windows Default", "Souls")] and s.pc_current == "Windows Default"
    engine.finish_editing()  # answered Save: the save is on its way
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Windows Default"  # waits for it
    s.pending = False
    tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Souls"


def test_no_rule_applies_in_g502_hub_not_even_its_lighting(engine):
    s = engine.state
    rule = engine.game_rules()[0]
    rule.lighting, rule.color = "color", "#ff0000"
    tick(engine, ctx(app="eldenring"))
    assert engine.live.override["color"] == "#ff0000"
    s.pc_current = "Work"
    tick(engine, own())
    tick(engine, own())
    assert engine.active is None and engine.live.override is None  # the profile edited shows its own lights


def test_g9_or_a_script_moving_on_is_left_alone_until_the_rules_ask_for_another(engine):
    s = engine.state
    tick(engine, ctx(app="eldenring"))
    s.pc_current = "Work"  # G9 while playing
    for _ in range(3):
        tick(engine, ctx(app="eldenring"))
    assert s.pc_current == "Work"
    for _ in range(12):  # the game quit: the rules ask for Windows Default
        tick(engine, ctx())
    assert s.pc_current == "Windows Default"


def test_renaming_or_deleting_a_profile_follows_through_to_the_rules(engine):
    rule = engine.game_rules()[0]
    engine.state.pcRenamed.emit("Souls", "Elden")
    assert (rule.profiles, rule.profile) == (["Elden", "Work"], "Elden")
    from g502hub import rulestore
    assert rulestore.load()[0]["profiles"] == ["Elden", "Work"]  # Documents\\G502 Hub\\rules
    assert "rules" not in engine.saved  # not in the settings any more
    engine.state.pcRenamed.emit("Elden", "")  # deleted: the next profile becomes the default
    assert (rule.profiles, rule.profile) == (["Work"], "Work")
    engine.windows_rule().profile = "Desktop"
    engine.state.pcRenamed.emit("Desktop", "")
    assert engine.windows_rule().profile == "Windows Default"


def test_rules_from_earlier_versions_come_over(monkeypatch):
    from g502hub import pcprofiles
    QApplication.instance() or QApplication([])
    for name in ("Souls", "Work"):
        pcprofiles.path_of(name).parent.mkdir(parents=True, exist_ok=True)
        pcprofiles.path_of(name).write_text("{}", encoding="utf-8")
    pcprofiles.write_rule("Work", {"trigger": "app", "value": "excel"})  # the version before: in the file
    saved = {"rules": [Rule("Elden Ring", "app", "eldenring", profile="Souls").to_dict(),
                       Rule("Windows default", "default", rules.DEFAULT, profile="Desktop").to_dict(),
                       Rule("Video", "media", "youtube", lighting="color").to_dict()]}
    monkeypatch.setattr(rules_engine.settings, "load", lambda: dict(saved))
    monkeypatch.setattr(rules_engine.settings, "update", lambda **kw: saved.update(kw))
    monkeypatch.setattr(rules_engine.settings, "remove", lambda *keys: [saved.pop(k, None) for k in keys])
    e = RulesEngine(PcState(), SimpleNamespace(override=None))
    assert [(r.name, r.pc, r.profiles) for r in e.rules] == [
        ("Elden Ring", True, ["Souls"]), ("Video", False, []), ("Work", True, ["Work"]), ("Windows", True, [])]
    assert e.game_rules()[1].value == "excel" and pcprofiles.read_rule("Work") is None  # out of the file
    assert e.windows_rule().profile == "Desktop"
    from g502hub import rulestore
    assert [r["name"] for r in rulestore.load()] == ["Elden Ring", "Video", "Work", "Windows"]  # moved to files
    assert sorted(f.name for f in rulestore.folder().iterdir()) == [
        "Elden Ring.g502rule", "Video.g502rule", "Windows.g502rule", "Work.g502rule"]
    assert "rules" not in saved  # taken out of the settings once they're in their files
    again = RulesEngine(PcState(), SimpleNamespace(override=None))  # the next start reads the files
    assert [r.to_dict() for r in again.rules] == [r.to_dict() for r in e.rules]


def test_an_app_rule_lets_go_in_half_a_second_and_media_keeps_its_three(engine):
    s = engine.state
    engine.rules.insert(0, Rule("Excel", "app", "excel", pc=True, profile="Work", profiles=["Work"]))
    tick(engine, ctx(app="excel"))
    assert s.pc_current == "Work"
    tick(engine, ctx(app="notepad"), 0.2)
    assert s.pc_current == "Work"  # a moment, in case it's back at once
    tick(engine, ctx(app="notepad"), 0.2)
    tick(engine, ctx(app="notepad"), 0.2)
    tick(engine, ctx(app="notepad"), 0.2)
    assert s.pc_current == "Windows Default"  # about half a second after Excel went
    assert rules_engine.grace_for(Rule("v", "media", "youtube")) == rules_engine.GRACE_S
    assert rules_engine.grace_for(Rule("t", "title", "YouTube")) == rules_engine.WINDOW_GRACE_S


def test_the_taskbar_alt_tab_and_the_start_menu_keep_the_window_before_them(monkeypatch, tmp_path):
    from g502hub import winplat
    from g502hub.context import ContextWatcher
    watcher = ContextWatcher(steam=tmp_path)
    seen = iter([("excel", "Book1 - Excel", 5, False), ("explorer", "", 6, True),
                 ("", "", None, True), ("notepad", "Untitled", 7, False)])
    monkeypatch.setattr(winplat, "foreground", lambda: next(seen))
    watcher._look_at_window()
    assert (watcher.current().app, watcher.current().passing) == ("excel", False)
    watcher._look_at_window()  # the taskbar
    assert (watcher.current().app, watcher.current().passing) == ("excel", True)
    watcher._look_at_window()  # nothing in front, between two windows
    assert watcher.current().app == "excel"
    watcher._look_at_window()
    assert (watcher.current().app, watcher.current().passing) == ("notepad", False)
    assert {"Shell_TrayWnd", "XamlExplorerHostIslandWindow", "MultitaskingViewFrame"} <= winplat.PASSING_CLASSES


def test_a_rule_can_set_its_own_wait_within_ten_seconds():
    rule = Rule("e", "app", "excel")
    assert rule.wait_s is None and rule.wait() == 0.5  # the default for an app
    assert Rule("m", "media", "youtube").wait() == 3.0
    for given, kept in ((2, 2.0), (0, 0.0), (99, 10.0), (-5, 0.0), (1.234, 1.2), ("junk", None), (None, None)):
        assert Rule.from_dict({**rule.to_dict(), "wait_s": given}).wait_s == kept
    assert Rule.from_dict({**rule.to_dict(), "wait_s": 2}).wait() == 2.0


def test_the_engine_waits_as_the_rule_says(engine):
    s = engine.state
    engine.rules.insert(0, Rule("Excel", "app", "excel", pc=True, profile="Work", profiles=["Work"], wait_s=2.0))
    tick(engine, ctx(app="excel"))
    for _ in range(9):  # 1.8 s
        tick(engine, ctx(app="notepad"), 0.2)
    assert s.pc_current == "Work"
    tick(engine, ctx(app="notepad"), 0.2)
    tick(engine, ctx(app="notepad"), 0.2)
    assert s.pc_current == "Windows Default"
    engine.game_rules()[0].wait_s = 0.0  # right away
    tick(engine, ctx(app="excel"))
    tick(engine, ctx(app="notepad"), 0.2)
    assert s.pc_current == "Windows Default"


# ------------------------------------------------------------ edit mode's timeout

def test_edit_mode_times_out_after_the_minutes_in_settings(engine):
    s = engine.state
    timed_out = []
    engine.editTimedOut.connect(timed_out.append)
    assert rules_engine.edit_timeout_min() == 5  # the default
    engine.saved["edit_timeout_min"] = 99
    assert rules_engine.edit_timeout_min() == 15  # 1 to 15
    engine.saved["edit_timeout_min"] = "x"
    assert rules_engine.edit_timeout_min() == 5
    engine.saved["edit_timeout_min"] = 2
    tick(engine, own())
    assert not engine._edit_clock.isActive()  # not editing: no clock
    s.pc_current = "Work"  # picked in the Profile window: edit mode
    tick(engine, own())
    assert engine.in_edit_mode() and engine._edit_clock.isActive()
    assert engine._edit_clock.interval() == 2 * 60_000
    reads = []
    real_load = rules_engine.settings.load
    rules_engine.settings.load = lambda: (reads.append(1), real_load())[1]
    try:
        for _ in range(50):
            engine.note_activity()  # clicks, keys, wheel turns in G502 Hub: it starts over...
        assert not reads and engine._edit_clock.interval() == 2 * 60_000  # ...without reading the settings
    finally:
        rules_engine.settings.load = real_load
    engine.saved["edit_timeout_min"] = 3
    engine.timeout_changed()  # changed in Settings: it starts over, with the new length
    assert engine._edit_clock.interval() == 3 * 60_000
    engine._edit_timed_out()  # time's up, nothing unsaved: done, and the rules take over
    assert timed_out == ["Work"] and engine.picked is None and not engine.in_edit_mode()
    tick(engine, own())
    assert s.pc_current == "Windows Default" and not engine._edit_clock.isActive()


def test_edit_mode_timing_out_with_unsaved_changes_asks_and_waits(engine):
    s = engine.state
    asked = []
    engine.askTimedOut.connect(lambda editing, wanted: asked.append((editing, wanted)))
    tick(engine, own())
    s.pc_current = "Work"
    tick(engine, own())
    s.pending = True
    engine._edit_timed_out()
    assert asked == [("Work", "Windows Default")] and engine.holding == "asking" and engine.timed_out
    for _ in range(5):  # in G502 Hub or not, the question stays until it's answered
        tick(engine, own())
        tick(engine, ctx(app="notepad"))
    assert engine.holding == "asking" and s.pc_current == "Work" and not engine._edit_clock.isActive()
    engine.note_activity()  # no clock while the question is out
    assert not engine._edit_clock.isActive()
    engine.keep_editing()  # Keep editing: its time starts over
    assert not engine.timed_out and engine.holding == "editing" and engine._edit_clock.isActive()
    engine._edit_timed_out()
    assert len(asked) == 2
    s.pending = False  # answered Save
    engine.finish_editing()
    tick(engine, ctx(app="notepad"))
    assert s.pc_current == "Windows Default" and not engine.timed_out and not engine.in_edit_mode()


def test_a_rule_that_had_game_driven_lighting_shows_cover_art():
    assert "game" not in rules.LIGHTING
    rule = Rule.from_dict({"name": "CS2", "trigger": "app", "value": "cs2", "lighting": "game"})
    assert rule.lighting == "art"


def test_an_app_coming_to_the_front_says_so_for_three_seconds(engine):
    """The rule's note after the profile is brief: the window shows "brief" news for 3 seconds."""
    kinds = []
    engine.state.status.connect(lambda kind, text: kinds.append((kind, text)))
    tick(engine, ctx(app="eldenring"))
    tick(engine, ctx(app="explorer"))
    notes = [k for k, t in kinds if t.startswith("Rule “")]
    assert notes and set(notes) == {"brief"}

