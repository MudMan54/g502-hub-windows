"""Windows Mode (ON-BOARD memory off): profiles saved on this PC, copied into one working slot of
the mouse, with Windows Default always there."""

import json
from pathlib import Path

import pytest

from g502hub import macrostore, onboard, pcprofiles, settings, sharing
from g502hub.device import is_rgb
from g502hub.scripts import ProfileScript

from test_windows import live_state, qapp, saved_dpi, settle, windows  # noqa: F401,F811

DEVICE = "046d:c095"


FACTORY = bytes.fromhex(json.loads((Path(__file__).parent / "fixtures/onboard-c095-probe.json").read_text(encoding="utf-8"))
                        ["sectors"]["0x0101"])


def a_profile(name="Mine", dpi=800):
    p = onboard.Profile.decode(onboard.seal(FACTORY))
    p.name = name
    p.dpi[0] = dpi
    return p


# ------------------------------------------------------------ the files

def test_names_work_as_windows_file_names():
    assert pcprofiles.safe_name('Valorant: "ranked"?') == "Valorant ranked"
    assert pcprofiles.safe_name("  CON ") == "CON profile"
    assert pcprofiles.safe_name("...") == "Profile"
    assert pcprofiles.unique_name("Work", ["work", "Work (2)"]) == "Work (3)"


def test_a_saved_profile_keeps_what_lives_in_the_app(tmp_path):
    profile = a_profile("Aim", 1200)
    profile.buttons[3] = onboard.Macro(page=9, offset=0)
    pc = pcprofiles.PcProfile("Aim trainer", profile, ProfileScript(True, "OnEvent = nil"),
                              {"9": "m1"}, {"0:5": "m2"}, {"0:6": "8001"})
    pcprofiles.write(pc, DEVICE, tmp_path)
    back = pcprofiles.read("Aim trainer", DEVICE, 255, tmp_path)
    assert back.profile.dpi[0] == 1200 and back.profile.buttons[3] == onboard.Macro(page=9, offset=0)
    assert (back.script.enabled, back.script.source) == (True, "OnEvent = nil")
    assert (back.macros, back.app_macros, back.app_toggles) == ({"9": "m1"}, {"0:5": "m2"}, {"0:6": "8001"})
    # it's an ordinary profile file too: Import on another PC takes it (without the macros)
    shared, notes = sharing.load(pcprofiles.path_of("Aim trainer", tmp_path).read_text(encoding="utf-8"), DEVICE, 255)
    assert shared.dpi[0] == 1200 and notes


def test_the_list_holds_this_mouses_profiles_only(tmp_path):
    for name in ("b", "A", "c"):
        pcprofiles.write(pcprofiles.PcProfile(name, a_profile(name)), DEVICE, tmp_path)
    pcprofiles.write(pcprofiles.PcProfile("hero", a_profile()), "046d:c08b", tmp_path)
    (tmp_path / f"junk{pcprofiles.SUFFIX}").write_text("not json")
    assert pcprofiles.names(DEVICE, tmp_path) == ["A", "b", "c"]
    pcprofiles.write(pcprofiles.PcProfile(pcprofiles.DEFAULT, a_profile()), DEVICE, tmp_path)
    assert pcprofiles.names(DEVICE, tmp_path) == ["Windows Default", "A", "b", "c"]  # always first


def test_renaming_importing_and_deleting(tmp_path):
    pcprofiles.write(pcprofiles.PcProfile("One", a_profile()), DEVICE, tmp_path)
    pcprofiles.write(pcprofiles.PcProfile("Two", a_profile()), DEVICE, tmp_path)
    with pytest.raises(FileExistsError):
        pcprofiles.rename("One", "Two", tmp_path)
    assert pcprofiles.rename("One", "Uno", tmp_path) == "Uno"
    elsewhere = tmp_path / "downloads"
    elsewhere.mkdir()
    pcprofiles.write(pcprofiles.PcProfile("Two", a_profile()), DEVICE, elsewhere)
    assert pcprofiles.import_file(elsewhere / f"Two{pcprofiles.SUFFIX}", DEVICE, 255, tmp_path) == "Two (2)"
    assert pcprofiles.in_folder(tmp_path / f"Uno{pcprofiles.SUFFIX}", tmp_path) == "Uno"
    assert pcprofiles.in_folder(elsewhere / f"Two{pcprofiles.SUFFIX}", tmp_path) is None
    pcprofiles.delete("Uno", tmp_path)
    assert pcprofiles.names(DEVICE, tmp_path) == ["Two", "Two (2)"]


# ------------------------------------------------------------ with the mouse

@pytest.fixture
def pc_state(live_state):
    s = live_state
    s.set_onboard(False)
    settle(s)
    return s


def test_windows_mode_starts_on_windows_default(pc_state, windows):
    s = pc_state
    assert not s.onboard and not s.auto_write and s.key_slot == 0
    assert s.pc_names == ["Windows Default"]  # made from what the mouse ran (slot 1)
    assert s.pc_current == "Windows Default" and s.active_slot == 1
    assert settings.load()["onboard_memory"] is False
    assert settings.load()["pc_current"] == {DEVICE: "Windows Default"}


def test_windows_default_comes_from_the_profile_the_mouse_runs(live_state, windows):
    s = live_state
    s.edit(lambda p: p.dpi.__setitem__(0, 950), slot=2)
    s.activate(2)
    s.edit(lambda p: p.dpi.__setitem__(0, 1150), slot=1)
    settle(s, 1000)
    s.set_onboard(False)
    settle(s)
    assert s.pc_names == ["Windows Default"]  # the only profile made for you (slot 1's is in the backup)
    assert pcprofiles.read("Windows Default", DEVICE).profile.dpi[0] == 950
    assert s.pc_current == "Windows Default" and s.active_slot == 1 and saved_dpi(windows, s, 1) == 950


def test_each_start_and_each_switch_to_windows_mode_is_on_windows_default(pc_state, windows):
    s = pc_state
    s.pc_save_copy("Work")
    s.pc_load("Work")
    settle(s)
    s.load()  # the mouse slept and came back: still Work
    settle(s)
    assert s.pc_current == "Work"
    s.set_onboard(True)
    s.set_onboard(False)
    settle(s)
    assert s.pc_current == "Windows Default"



def _game_profile(s, name="Game", default_level=0):
    """A saved profile unlike Windows Default, starting on DPI level `default_level`."""
    pc = pcprofiles.read("Windows Default", DEVICE)
    pc.name = name
    pc.profile.dpi[0] = 777
    pc.profile.default_dpi_index = default_level
    pcprofiles.write(pc, DEVICE)
    s.pc_refresh()


def test_each_profile_keeps_its_own_dpi_level(pc_state, windows):
    """A level picked with the mouse's buttons stays with its window's profile: it doesn't follow
    you into the next one, and it's there again when you come back."""
    s, mouse = pc_state, windows.receiver.mouse
    home = pcprofiles.read("Windows Default", DEVICE).profile.default_dpi_index
    _game_profile(s, default_level=0)
    mouse.dpi_index = 3  # DPI up pressed a few times on the desktop
    settle(s)
    assert s.request_pc("Game")  # a rule: the game came to the front
    settle(s)
    assert mouse.dpi_index == 0 and s.dpi_index == 0  # the first time: its default level
    mouse.dpi_index = 2  # changed in the game
    settle(s)
    assert s.request_pc("Windows Default")  # back to the desktop
    settle(s)
    assert mouse.dpi_index == 3 and s.dpi_index == 3  # where the desktop was left
    assert s.request_pc("Game")  # and back to the game
    settle(s)
    assert mouse.dpi_index == 2 and s.dpi_index == 2
    assert home != 3


def test_a_dpi_button_just_before_the_switch_counts(pc_state, windows):
    """Pressed after the app last looked: it asks the mouse as the profile goes."""
    s, mouse = pc_state, windows.receiver.mouse
    _game_profile(s, default_level=0)
    s._poll_timer.stop()
    mouse.dpi_index = 4  # the app hasn't seen this yet
    assert s.request_pc("Game")
    settle(s)
    assert s.request_pc("Windows Default")
    settle(s)
    assert mouse.dpi_index == 4


def test_a_level_that_has_gone_starts_on_the_default(pc_state, windows):
    s, mouse = pc_state, windows.receiver.mouse
    _game_profile(s, default_level=0)
    assert s.request_pc("Game")
    settle(s)
    mouse.dpi_index = 4
    settle(s)
    assert s.request_pc("Windows Default")
    settle(s)
    pc = pcprofiles.read("Game", DEVICE)
    pc.profile.dpi[4] = 0  # level 5 switched off while the game was away
    pcprofiles.write(pc, DEVICE)
    assert s.request_pc("Game")
    settle(s)
    assert mouse.dpi_index == 0 and s.dpi_index == 0


def test_levels_are_remembered_after_g502_hub_restarts(pc_state, windows):
    from g502hub.gui import state as state_mod
    s, mouse = pc_state, windows.receiver.mouse
    _game_profile(s, default_level=0)
    mouse.dpi_index = 3  # the desktop on level 4
    settle(s)
    assert s.request_pc("Game")
    settle(s)
    mouse.dpi_index = 2  # the game on level 3
    settle(s)
    assert s.request_pc("Windows Default")
    settle(s)
    s.shutdown()  # G502 Hub closes
    mouse.dpi_index = 1  # the PC restarted: the mouse came up on a level of its own
    again = state_mod.MouseState()
    try:
        again.load()
        settle(again)
        assert again.pc_current == "Windows Default"
        assert mouse.dpi_index == 3 and again.dpi_index == 3  # the desktop's level from last time
        assert again.request_pc("Game")
        settle(again)
        assert mouse.dpi_index == 2 and again.dpi_index == 2  # and the game's
    finally:
        again.bridge.stop()


def test_nothing_remembered_yet_leaves_the_mouse_as_it_is(pc_state, windows):
    """The first start: no level kept for Windows Default, so the app doesn't move the mouse."""
    from g502hub.gui import state as state_mod
    s, mouse = pc_state, windows.receiver.mouse
    s.shutdown()
    settings.update(pc_dpi_levels={})
    mouse.dpi_index = 4
    again = state_mod.MouseState()
    try:
        again.load()
        settle(again)
        assert mouse.dpi_index == 4 and again.dpi_index == 4
    finally:
        again.bridge.stop()


def test_a_renamed_profile_keeps_its_level_and_a_deleted_one_forgets_it(pc_state, windows):
    s, mouse = pc_state, windows.receiver.mouse
    _game_profile(s, default_level=0)
    assert s.request_pc("Game")
    settle(s)
    mouse.dpi_index = 2
    settle(s)
    assert s.request_pc("Windows Default")
    settle(s)
    assert s.pc_rename("Game", "Shooter") == "Shooter"
    assert s.request_pc("Shooter")
    settle(s)
    assert mouse.dpi_index == 2
    assert s.request_pc("Windows Default")
    settle(s)
    s.pc_delete("Shooter")
    kept = settings.load()["pc_dpi_levels"][s.device_id]
    assert "Shooter" not in kept and "Game" not in kept and "Windows Default" in kept


def test_the_same_settings_under_another_name_still_start_on_their_level(pc_state, windows):
    s, mouse = pc_state, windows.receiver.mouse
    home = pcprofiles.read("Windows Default", DEVICE).profile.default_dpi_index
    s.pc_save_copy("Twin")  # nothing to write when it comes in
    mouse.dpi_index = (home + 2) % 4
    settle(s)
    assert s.request_pc("Twin")
    settle(s)
    assert mouse.dpi_index == home and s.dpi_index == home


def test_the_profile_in_use_keeps_its_level(pc_state, windows):
    """Written again (the mouse woke up, the profile was saved): the level picked stays."""
    s, mouse = pc_state, windows.receiver.mouse
    mouse.dpi_index = 3
    settle(s)
    s.load()  # the mouse slept and came back
    settle(s)
    assert mouse.dpi_index == 3
    s.edit(lambda p: p.dpi.__setitem__(0, 1234))
    assert s.pc_save()
    settle(s)
    assert mouse.dpi_index == 3 and s.dpi_index == 3
    assert s.request_pc("Windows Default")  # already in use: nothing moves
    settle(s)
    assert mouse.dpi_index == 3

def test_windows_default_keeps_its_name_and_stays(pc_state):
    s = pc_state
    with pytest.raises(ValueError):
        s.pc_rename("Windows Default", "Desktop")
    s.pc_save_copy("Work")
    with pytest.raises(ValueError):
        s.pc_rename("Work", "Windows Default")
    with pytest.raises(ValueError):
        s.pc_delete("Windows Default")


def test_edits_wait_for_save_then_go_to_the_file_and_the_mouse(pc_state, windows):
    s = pc_state
    before = saved_dpi(windows, s, 1)
    s.edit(lambda p: p.dpi.__setitem__(0, 1250))
    settle(s, 1000)  # longer than the automatic save would wait
    assert s.has_pending and saved_dpi(windows, s, 1) == before
    assert pcprofiles.read("Windows Default", DEVICE).profile.dpi[0] == before
    s.write_now()  # Save
    settle(s)
    assert not s.has_pending and saved_dpi(windows, s, 1) == 1250
    assert pcprofiles.read("Windows Default", DEVICE).profile.dpi[0] == 1250


def test_loading_copies_the_profile_into_the_working_slot(pc_state, windows):
    s = pc_state
    pcprofiles.write(pcprofiles.PcProfile("Valorant", onboard.Profile.decode(s.profile(1).encode())), DEVICE)
    pc = pcprofiles.read("Valorant", DEVICE)
    pc.profile.dpi[0] = 450
    pcprofiles.write(pc, DEVICE)
    s.pc_refresh()
    assert s.pc_load("Valorant")
    settle(s)
    assert s.pc_current == "Valorant" and saved_dpi(windows, s, 1) == 450
    assert windows.receiver.mouse.current == s.directory.entries[0].sector


def test_rules_and_g9_wait_while_edits_are_unsaved(pc_state, windows):
    s = pc_state
    s.pc_save_copy("Profile 2")
    said = []
    s.status.connect(lambda kind, text: said.append(text))
    s.edit(lambda p: p.dpi.__setitem__(0, 1550))
    assert not s.request_pc("Profile 2")
    assert s.pc_current == "Windows Default" and "waiting" in said[-1]
    said.clear()
    assert not s.request_pc("Profile 2")
    assert said == []  # said once
    s.discard_changes()
    settle(s)
    assert not s.has_pending and s.profile(1).dpi[0] != 1550
    assert s.request_pc("Profile 2")
    settle(s)
    assert s.pc_current == "Profile 2"


def test_g9_cycles_through_the_profiles_on_the_pc(pc_state, windows):
    s = pc_state
    s.pc_save_copy("Profile 2")
    mouse = windows.receiver.mouse
    mouse.current = s.directory.entries[1].sector  # G9: the mouse moved to slot 2 by itself
    s._poll()
    settle(s)
    assert s.pc_current == "Profile 2" and mouse.current == s.directory.entries[0].sector
    s.edit(lambda p: p.dpi.__setitem__(0, 1650))
    mouse.current = s.directory.entries[1].sector
    s._poll()
    settle(s)
    assert s.pc_current == "Profile 2" and mouse.current == s.directory.entries[0].sector  # back, edits kept
    assert s.has_pending


def test_a_profile_plays_its_macros_where_they_are_now(pc_state, windows):
    s = pc_state
    free = sorted(n for n, data in s.pages.items() if data == b"\xff" * len(data))
    old, new = free[0], free[1]
    macrostore.save([{"id": "m1", "name": "x"}])
    settings.update(macro_pages={"m1": new})
    profile = onboard.Profile.decode(s.profile(1).encode())
    profile.buttons[5] = onboard.Macro(page=old, offset=0)
    profile.buttons[6] = onboard.Macro(page=old + 100, offset=0)  # a macro that's gone
    pcprofiles.write(pcprofiles.PcProfile("Macros", profile, macros={str(old): "m1", str(old + 100): "m9"}), DEVICE)
    s.pc_refresh()
    s.pc_load("Macros")
    settle(s)
    assert s.profile(1).buttons[5] == onboard.Macro(page=new, offset=0)
    assert isinstance(s.profile(1).buttons[6], onboard.Disabled)
    assert "m1" in s._pc_macro_ids


def test_macro_memory_stays_while_a_saved_profile_plays_it(pc_state, windows):
    s = pc_state
    page = sorted(n for n, data in s.pages.items() if data == b"\xff" * len(data))[0]
    macrostore.save([{"id": "m1", "name": "x"}])
    settings.update(macro_pages={"m1": page})
    s._pc_macro_ids = {"m1"}
    called = []
    s.bridge.call = lambda fn, done=None: called.append(fn)
    s.free_macro_pages()
    assert called == []
    macrostore.save([])  # deleted: then its memory is freed
    s.free_macro_pages()
    assert len(called) == 1


def test_held_edits_survive_a_reconnect_and_can_be_discarded(pc_state, windows):
    s = pc_state
    before = saved_dpi(windows, s, 1)
    s.edit(lambda p: p.dpi.__setitem__(0, 1350))
    s.load()  # the mouse slept and came back
    settle(s)
    assert s.has_pending and s.profile(1).dpi[0] == 1350
    s.discard_changes()
    settle(s)
    assert not s.has_pending and s.profile(1).dpi[0] == before == saved_dpi(windows, s, 1)


def test_turning_onboard_memory_on_writes_what_was_held(pc_state, windows):
    s = pc_state
    s.edit(lambda p: p.dpi.__setitem__(0, 1450))
    s.set_onboard(True)
    settle(s)
    assert s.onboard and s.key_slot == s.active_slot
    assert not s.has_pending and saved_dpi(windows, s, 1) == 1450


def test_the_app_keeps_each_profiles_script_and_buttons(pc_state, windows):
    s = pc_state
    s.pc_save_copy("Profile 2")
    applied = []

    class Part:
        def pc_store(self, pc, slot):
            pc.script = ProfileScript(True, f"-- from {slot}")

        def pc_apply(self, pc):
            applied.append(pc.script.source)

    s.add_pc_part(Part())
    assert s.pc_save("Scripted")
    assert pcprofiles.read("Scripted", DEVICE).script.source == "-- from 0"
    s.pc_set_script("Scripted", ProfileScript(True, "-- edited"))
    assert s.pc_script("Scripted").source == "-- edited"
    s.pc_load("Profile 2")
    settle(s)
    assert applied[-1] == ""  # Profile 2 was saved before the part came along
    with pytest.raises(ValueError):
        s.pc_delete("Profile 2")  # the one in use
    s.pc_delete("Scripted")
    assert "Scripted" not in s.pc_names


def test_windows_mode_says_what_was_saved_not_saved_to_mouse(pc_state, windows):
    s = pc_state
    said = []
    s.status.connect(lambda kind, text: said.append(text))
    s.edit(lambda p: p.dpi.__setitem__(0, 1350))
    s.write_now()
    settle(s)
    assert said[-1] == "Saved “Windows Default”"
    assert not any("to mouse" in text for text in said)


def test_x_plus_colors_show_at_once_in_windows_mode(pc_state, windows, monkeypatch):
    from g502hub.onboard import LedEffect
    from g502hub.device import RGB_EFFECTS, LedZone
    s = pc_state
    s.zones = [LedZone(0, 1, {0x01: 1}, RGB_EFFECTS)]  # the X PLUS's lights: a claim to show anything
    assert is_rgb(s.zones)
    sent, released = [], []

    class Dev:
        def set_led(self, zone, effect, persistence=0):
            sent.append((zone, effect))

        def set_led_software_control(self, on):
            released.append(on)

    monkeypatch.setattr(s.bridge, "call", lambda fn, done=None: done(fn(Dev()), None) if done else fn(Dev()))
    s.preview_led(0, LedEffect.fixed((255, 0, 0)))
    s._send_led_preview()
    assert sent and s._rgb_preview
    s.discard_changes(reload=False)
    assert released == [False] and not s._rgb_preview  # Discard: the profile's own lighting again
    s.set_onboard(True)
    sent.clear()
    s.preview_led(0, LedEffect.fixed((0, 255, 0)))
    s._send_led_preview()
    assert sent == []  # with ON-BOARD memory the edit is saved a moment later instead



def test_a_profile_a_rule_loads_is_announced_briefly(pc_state, windows):
    """Loaded "X" after a rule's switch (an app came to the front) shows for 3 seconds ("brief");
    a profile picked by hand gets the usual message."""
    s = pc_state
    _game_profile(s)
    said = []
    s.status.connect(lambda kind, text: said.append((kind, text)))
    assert s.request_pc("Game")  # a rule asks
    settle(s)
    assert ("brief", "Loaded “Game”") in said
    said.clear()
    assert s.pc_load("Windows Default")  # picked in the Profile window
    settle(s)
    assert ("ok", "Loaded “Windows Default”") in said
