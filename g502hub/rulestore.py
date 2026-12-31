"""The rules, one file each in Documents\\g502\\rules\\<rule name>.g502rule.

Each file is a rule file (see rulefiles.py) with what the app needs to keep the rule as it is:
its id, its ON-BOARD memory slot, and its place in the order the rules are checked. It holds no
copies of the profiles (they're saved in Documents\\g502), and it loads with Load… like any
rule file. A rule file put into the folder by hand is read at the next start.
"""

import json
import os
from pathlib import Path

from . import pcprofiles, winplat
from .rulefiles import FORMAT, SUFFIX

# The files read or written here: the only ones save() removes (a rule deleted or renamed).
# Files it can't read are left alone.
_owned = set()


def folder():
    return winplat.hub_dir() / "rules"


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def load(where=None):
    """The saved rules (dicts for rules.load), in the order they're checked; [] when there are
    none. Files that aren't rule files, or can't be read, are skipped."""
    base = Path(where or folder())
    try:
        files = sorted(base.glob(f"*{SUFFIX}"))
    except OSError:
        return []
    found = []
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("rule"), dict):
            continue
        rule = dict(doc["rule"])
        rule.setdefault("pc", True)  # a file saved with Save… holds a Windows Mode rule
        if "profile" not in rule:
            rule["profile"] = rule.get("default")
        rule.pop("default", None)
        order = doc.get("order")
        place = (0, order, "") if isinstance(order, (int, float)) and not isinstance(order, bool) \
            else (1, 0, f.name.casefold())
        found.append((place, f, rule))
    found.sort(key=lambda x: x[0])
    for _, f, _ in found:
        _owned.add(_key(f))
    return [rule for _, _, rule in found]


def save(items, where=None):
    """Write each rule (dicts from Rule.to_dict, in order) to its file, named after the rule
    ("COD (2)" for a second rule named COD), and remove the files of rules that were deleted or
    renamed. Only the files that changed are written. Raises OSError."""
    base = Path(where or folder())
    base.mkdir(parents=True, exist_ok=True)
    taken, keep = [], set()
    for n, item in enumerate(items):
        name = pcprofiles.unique_name(item.get("name") or "Rule", taken)
        taken.append(name)
        path = base / f"{name}{SUFFIX}"
        doc = {"format": FORMAT, "version": 1, "order": n, "rule": {**item, "default": item.get("profile")}}
        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        key = _key(path)
        keep.add(key)
        try:
            same = path.read_text(encoding="utf-8") == text
        except (OSError, UnicodeDecodeError):
            same = False
        if not same:
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
        _owned.add(key)
    for f in base.glob(f"*{SUFFIX}"):
        key = _key(f)
        if key in _owned and key not in keep:
            try:
                f.unlink()
            except OSError:
                continue
            _owned.discard(key)
