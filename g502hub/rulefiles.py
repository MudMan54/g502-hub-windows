"""Rule files (.g502rule): a Windows Mode rule and its profiles, to keep or to share.

A rule file holds what the rule watches for, its lighting, which of its profiles is the default,
and a copy of each profile's own file, so loading it on another PC brings the profiles too.
"""

import json

from . import pcprofiles, sharing
from .rules import Rule, new_id

FORMAT = "g502-hub-rule"
SUFFIX = ".g502rule"
KEYS = ("name", "trigger", "value", "lighting", "color", "period_ms", "enabled", "wait_s")


class RuleFileError(ValueError):
    """Not a rule file (or a damaged one)."""


def export(rule, where=None):
    """The text of a rule file for a rule, with a copy of each of its profiles."""
    doc = {"format": FORMAT, "version": 1,
           "rule": {**{k: getattr(rule, k) for k in KEYS}, "default": rule.profile, "profiles": list(rule.profiles)},
           "profiles": {}}
    for name in rule.profiles:
        try:
            doc["profiles"][name] = json.loads(pcprofiles.path_of(name, where).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # no longer saved: the rule keeps its name, the file has no copy
    return json.dumps(doc, indent=2) + "\n"


def parse(text):
    """(Rule, {profile name: profile file contents}) from a rule file's text. The rule gets a new
    id; its profiles are the names in the file. Raises RuleFileError."""
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise RuleFileError(f"not a rule file ({e})") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("rule"), dict):
        raise RuleFileError("not a G502 Hub rule file")
    fields = doc["rule"]
    profiles = [p for p in fields.get("profiles", []) if isinstance(p, str) and p]
    default = fields.get("default") if fields.get("default") in profiles else (profiles[0] if profiles else None)
    try:
        rule = Rule.from_dict({**{k: fields[k] for k in KEYS if k in fields}, "pc": True, "profiles": profiles,
                               "profile": default, "id": new_id()})
    except (TypeError, ValueError) as e:
        raise RuleFileError(f"damaged rule file ({e})") from None
    if rule.trigger == "default":
        raise RuleFileError("the Windows rule can't be loaded from a file")
    copies = {name: body for name, body in (doc.get("profiles") or {}).items()
              if isinstance(name, str) and isinstance(body, dict)}
    return rule, copies


def bring_in(rule, copies, device, taken, where=None):
    """Add a loaded rule's profiles to the profiles saved on the PC. A profile already saved
    with the same contents is used as it is; another with the same name is kept, and the copy
    gets a name of its own ("Elden Ring (2)"). Profiles made for another mouse are left out.
    Returns (the rule with its profiles' names as saved, [names left out])."""
    names = {}
    left_out = []
    taken = list(taken)
    for name in rule.profiles:
        body = copies.get(name)
        if body is None:
            if name in taken:
                names[name] = name  # not in the file, but saved here already
            else:
                left_out.append(name)
            continue
        if body.get("format") != sharing.FORMAT or body.get("device") != device:
            left_out.append(name)
            continue
        path = pcprofiles.path_of(name, where)
        try:
            same = json.loads(path.read_text(encoding="utf-8")) == body
        except (OSError, ValueError):
            same = False
        if same:
            names[name] = name
            continue
        target = pcprofiles.unique_name(name, taken + pcprofiles.names_on_disk(where))
        pcprofiles._write_doc(pcprofiles.path_of(target, where), body)
        taken.append(target)
        names[name] = target
    rule.profiles = [names[n] for n in rule.profiles if n in names]
    rule.profile = names.get(rule.profile) or (rule.profiles[0] if rule.profiles else None)
    return rule, left_out
