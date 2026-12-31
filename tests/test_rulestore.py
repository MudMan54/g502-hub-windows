"""The rules in Documents\\G502 Hub\\rules (one file each) and the profiles in Documents\\G502 Hub."""

import json
import os
from pathlib import Path

from g502hub import pcprofiles, rulefiles, rules, rulestore, winplat
from g502hub.rules import Rule


def _rules():
    return [Rule("Elden Ring", "app", "eldenring", pc=True, profile="Souls", profiles=["Souls", "Boss"],
                 wait_s=2.0),
            Rule("YouTube", "media", "youtube", lighting="art", slot=2),  # ON-BOARD memory's
            Rule("Windows", "default", rules.DEFAULT, pc=True, profile="Windows Default", id="windows")]


# The folder functions as the app has them (the tests' setup points them at a throwaway folder)
from g502hub import macrostore  # noqa: E402
REAL = {"scripts": winplat.scripts_dir, "rules": rulestore.folder, "macros": macrostore.folder}


def _files():
    return sorted(f.name for f in rulestore.folder().glob("*.g502rule"))


def test_the_folders_are_in_documents():
    docs = winplat.documents_dir()
    assert docs.name == "Documents"  # this PC's Documents folder (Windows asks the shell)
    assert winplat.hub_dir() == docs / "g502"  # the profiles
    assert winplat.old_hub_dir() == docs / "G502 Hub"  # 1.0.0's
    assert REAL["scripts"]() == docs / "g502" / "scripts"
    assert REAL["rules"]() == docs / "g502" / "rules"
    assert REAL["macros"]() == docs / "g502" / "macros"


def test_each_rule_has_a_file_named_after_it_and_comes_back_in_order():
    items = [r.to_dict() for r in _rules()]
    rulestore.save(items)
    assert _files() == ["Elden Ring.g502rule", "Windows.g502rule", "YouTube.g502rule"]
    assert rulestore.load() == items  # in the order they're checked, not by file name
    assert [r.to_dict() for r in rules.load(rulestore.load())] == items
    doc = json.loads((rulestore.folder() / "Elden Ring.g502rule").read_text(encoding="utf-8"))
    assert doc["format"] == rulefiles.FORMAT and doc["order"] == 0 and doc["rule"]["default"] == "Souls"
    assert "profiles" not in doc  # no copies: the profiles are saved next to the rules folder


def test_renamed_or_deleted_rules_leave_no_file_behind_and_names_dont_clash():
    first = _rules()
    rulestore.save([r.to_dict() for r in first])
    first[0].name = "Elden Ring NG+"
    first[1].name = "Elden Ring NG+"  # the same name twice
    rulestore.save([r.to_dict() for r in first])
    assert _files() == ["Elden Ring NG+ (2).g502rule", "Elden Ring NG+.g502rule", "Windows.g502rule"]
    rulestore.save([first[0].to_dict(), first[2].to_dict()])  # one deleted
    assert _files() == ["Elden Ring NG+.g502rule", "Windows.g502rule"]


def test_only_changed_files_are_written(monkeypatch):
    items = [r.to_dict() for r in _rules()]
    rulestore.save(items)
    written = []
    real = os.replace
    monkeypatch.setattr(rulestore.os, "replace", lambda a, b: (written.append(Path(b).name), real(a, b)))
    rulestore.save(items)
    assert written == []
    items[0]["wait_s"] = 5.0
    rulestore.save(items)
    assert written == ["Elden Ring.g502rule"]


def test_other_files_in_the_folder_are_left_alone():
    folder = rulestore.folder()
    folder.mkdir(parents=True)
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    (folder / "broken.g502rule").write_text("{ not json", encoding="utf-8")
    rulestore.save([r.to_dict() for r in _rules()])
    rulestore.save([])
    assert sorted(f.name for f in folder.iterdir()) == ["broken.g502rule", "notes.txt"]


def test_a_rule_file_saved_with_save_loads_from_the_folder_and_a_stored_one_loads_with_load(tmp_path):
    rule = _rules()[0]
    folder = rulestore.folder()
    folder.mkdir(parents=True)
    (folder / "shared.g502rule").write_text(rulefiles.export(rule), encoding="utf-8")
    [loaded] = rules.load(rulestore.load())
    assert (loaded.name, loaded.pc, loaded.profiles, loaded.profile, loaded.wait_s) == \
        ("Elden Ring", True, ["Souls", "Boss"], "Souls", 2.0)
    rulestore.save([loaded.to_dict()])  # kept under its own name from then on
    assert _files() == ["Elden Ring.g502rule"]
    again, copies = rulefiles.parse((folder / "Elden Ring.g502rule").read_text(encoding="utf-8"))
    assert (again.name, again.profiles, again.profile, copies) == ("Elden Ring", ["Souls", "Boss"], "Souls", {})


def test_profiles_from_appdata_move_to_documents(tmp_path):
    old, new = tmp_path / "Roaming" / "G502 Hub" / "profiles", tmp_path / "Documents" / "G502 Hub"
    old.mkdir(parents=True)
    for name, body in (("Windows Default", "a"), ("Souls", "b"), ("Work", "c")):
        (old / f"{name}.g502profile").write_text(body, encoding="utf-8")
    assert pcprofiles.move_old(old, new) == ["Souls", "Windows Default", "Work"]
    assert sorted(f.name for f in new.iterdir()) == ["Souls.g502profile", "Windows Default.g502profile",
                                                     "Work.g502profile"]
    assert not old.exists()  # nothing left in it
    old.mkdir()
    (old / "Souls.g502profile").write_text("b", encoding="utf-8")  # the same file: not needed
    (old / "Work.g502profile").write_text("other", encoding="utf-8")  # the name's taken: it stays
    assert pcprofiles.move_old(old, new) == []
    assert [f.name for f in old.iterdir()] == ["Work.g502profile"]
    assert (new / "Work.g502profile").read_text(encoding="utf-8") == "c"
    assert pcprofiles.move_old(tmp_path / "nowhere", new) == []



def test_1_0_0s_documents_folder_moves_to_g502(tmp_path):
    old, new = tmp_path / "Documents" / "G502 Hub", tmp_path / "Documents" / "g502"
    (old / "rules").mkdir(parents=True)
    (old / "Work.g502profile").write_text("w", encoding="utf-8")
    (old / "Windows Default.g502profile").write_text("d", encoding="utf-8")
    (old / "rules" / "Elden Ring.g502rule").write_text("r", encoding="utf-8")
    assert pcprofiles.move_documents(old, new) == ["Windows Default.g502profile", "Work.g502profile",
                                                   "rules/Elden Ring.g502rule"]
    assert (new / "rules" / "Elden Ring.g502rule").read_text(encoding="utf-8") == "r"
    assert (new / "Work.g502profile").read_text(encoding="utf-8") == "w"
    assert not old.exists()  # emptied: gone, rules\\ and all
    (old / "rules").mkdir(parents=True)
    (old / "Work.g502profile").write_text("other", encoding="utf-8")  # taken in g502: it stays
    (old / "rules" / "Elden Ring.g502rule").write_text("r", encoding="utf-8")  # the same: not needed
    assert pcprofiles.move_documents(old, new) == []
    assert sorted(p.relative_to(old).as_posix() for p in old.rglob("*")) == ["Work.g502profile"]
    assert pcprofiles.move_documents(tmp_path / "nowhere", new) == []
