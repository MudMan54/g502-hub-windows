"""The macro library in Documents\\g502\\macros, one file each (moved there from the settings file)."""

from g502hub import macrostore, settings


def _names(folder):
    return sorted(f.name for f in folder.glob("*.g502macro"))


def test_each_macro_has_a_file_named_after_it_and_comes_back_in_order(tmp_path):
    items = [{"id": "a", "name": "Reload"}, {"id": "b", "name": "GG"}, {"id": "c", "name": "Reload"},
             {"id": "d", "name": "Copy/Paste"}]
    macrostore.save(items, tmp_path)
    assert _names(tmp_path) == ["CopyPaste.g502macro", "GG.g502macro", "Reload (2).g502macro", "Reload.g502macro"]
    assert macrostore.load(tmp_path, fresh=True) == items  # the list's order, from the files
    assert macrostore.ids(tmp_path) == {"a", "b", "c", "d"}


def test_a_deleted_or_renamed_macro_takes_its_file_with_it(tmp_path):
    macrostore.save([{"id": "a", "name": "Reload"}, {"id": "b", "name": "GG"}], tmp_path)
    (tmp_path / "Mine.g502macro").write_text("not one of ours", encoding="utf-8")
    macrostore.save([{"id": "b", "name": "Good game"}], tmp_path)
    assert _names(tmp_path) == ["Good game.g502macro", "Mine.g502macro"]  # a file not its own stays


def test_one_put_in_the_folder_by_hand_is_read_at_the_next_start(tmp_path):
    macrostore.save([{"id": "a", "name": "Reload"}], tmp_path)
    (tmp_path / "Extra.g502macro").write_text(
        '{"format": "g502-hub-macro", "version": 1, "macro": {"id": "x", "name": "Extra"}}', encoding="utf-8")
    assert macrostore.ids(tmp_path) == {"a"}  # this session goes on with what it has
    assert {m["id"] for m in macrostore.load(tmp_path, fresh=True)} == {"a", "x"}


def test_macros_in_the_settings_file_move_to_the_folder_once(tmp_path):
    settings.update(macros=[{"id": "a", "name": "Reload"}, "junk", {"id": "b", "name": "GG"}])
    assert macrostore.move_from_settings(tmp_path) == 2
    assert _names(tmp_path) == ["GG.g502macro", "Reload.g502macro"]
    assert "macros" not in settings.load()
    assert macrostore.move_from_settings(tmp_path) == 0  # nothing left to move


def test_the_folder_already_has_macros_then_the_settings_ones_are_dropped(tmp_path):
    macrostore.save([{"id": "z", "name": "Mine"}], tmp_path)
    settings.update(macros=[{"id": "a", "name": "Old"}])
    assert macrostore.move_from_settings(tmp_path) == 0
    assert _names(tmp_path) == ["Mine.g502macro"] and "macros" not in settings.load()


def test_the_macro_engine_keeps_the_library_there(tmp_path):
    from unittest.mock import MagicMock
    from g502hub.gui.macro_engine import MacroEngine
    from g502hub.macros import Macro, Step
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    engine = MacroEngine(MagicMock(), MagicMock())
    engine.save(Macro("Reload", [Step("key", {"combo": "r"})]))
    assert _names(macrostore.folder()) == ["Reload.g502macro"]
    assert "macros" not in settings.load()
    again = MacroEngine(MagicMock(), MagicMock())
    assert [m.name for m in again.macros] == ["Reload"]
