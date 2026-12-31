"""Rule files: a Windows Mode rule and copies of its profiles, to keep or share."""

import json

import pytest

from g502hub import pcprofiles, rulefiles, sharing
from g502hub.rules import Rule


def profile_doc(device="g502-x-plus", note=""):
    return {"format": sharing.FORMAT, "device": device, "profile": {}, "pc": {"note": note}}


def save(name, doc):
    pcprofiles.path_of(name).parent.mkdir(parents=True, exist_ok=True)
    pcprofiles.path_of(name).write_text(json.dumps(doc), encoding="utf-8")


def test_a_rule_file_carries_the_rule_and_its_profiles():
    save("Souls", profile_doc())
    save("Boss", profile_doc(note="boss"))
    rule = Rule("Elden Ring", "app", "eldenring", pc=True, profile="Boss", profiles=["Souls", "Boss", "Gone"],
                lighting="color", color="#ff0000", wait_s=5.0)
    loaded, copies = rulefiles.parse(rulefiles.export(rule))
    assert loaded.wait_s == 5.0
    assert (loaded.name, loaded.value, loaded.lighting, loaded.color) == ("Elden Ring", "eldenring", "color", "#ff0000")
    assert loaded.pc and loaded.profiles == ["Souls", "Boss", "Gone"] and loaded.profile == "Boss"
    assert loaded.id != rule.id and set(copies) == {"Souls", "Boss"}  # "Gone" isn't saved: no copy


def test_bringing_in_reuses_the_same_profile_and_renames_a_different_one():
    save("Souls", profile_doc())
    save("Boss", profile_doc(note="mine"))
    rule = Rule("Elden Ring", "app", "eldenring", pc=True, profile="Boss", profiles=["Souls", "Boss", "Other"])
    copies = {"Souls": profile_doc(), "Boss": profile_doc(note="theirs"), "Other": profile_doc(device="g502-hero")}
    rule, left_out = rulefiles.bring_in(rule, copies, "g502-x-plus", ["Windows Default", "Souls", "Boss"])
    assert rule.profiles == ["Souls", "Boss (2)"] and rule.profile == "Boss (2)"
    assert left_out == ["Other"]  # made for another mouse
    assert json.loads(pcprofiles.path_of("Boss (2)").read_text(encoding="utf-8"))["pc"]["note"] == "theirs"
    assert json.loads(pcprofiles.path_of("Boss").read_text(encoding="utf-8"))["pc"]["note"] == "mine"


@pytest.mark.parametrize("text", ["not json", "[]", json.dumps({"format": "something else"}),
                                  json.dumps({"format": rulefiles.FORMAT, "rule": {"trigger": "nope", "value": "x"}}),
                                  json.dumps({"format": rulefiles.FORMAT, "rule": {"name": "W", "trigger": "default",
                                                                                   "value": "*"}})])
def test_a_damaged_or_foreign_file_says_so(text):
    with pytest.raises(rulefiles.RuleFileError):
        rulefiles.parse(text)


def test_a_game_rule_from_an_earlier_version_loads_as_an_app_rule():
    old = json.loads(rulefiles.export(Rule("Elden Ring", "app", "eldenring", pc=True)))
    old["rule"].update(trigger="game", value="exe:eldenring")
    loaded, _ = rulefiles.parse(json.dumps(old))
    assert (loaded.trigger, loaded.value, loaded.wait_s) == ("app", "eldenring", 1.0)
