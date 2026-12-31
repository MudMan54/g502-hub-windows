"""The macro library, one file each in Documents\\g502\\macros\\<macro name>.g502macro.

Each file holds one macro (Macro.to_dict) and its place in the list. A macro file put into the
folder by hand is read at the next start. Earlier versions kept the library in the settings
file; move_from_settings() brings it here once.
"""

import json
import os
from pathlib import Path

from . import pcprofiles, settings, winplat

FORMAT = "g502-hub-macro"
SUFFIX = ".g502macro"

_owned = set()  # the files read or written here: the only ones save() removes
_cache = {}  # folder -> the macros as last read or saved (files added by hand: at the next start)


def folder():
    return winplat.hub_dir() / "macros"


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def load(where=None, fresh=False):
    """The macros (dicts for macros.load), in the library's order; [] when there are none."""
    base = Path(where or folder())
    if not fresh and _key(base) in _cache:
        return [dict(m) for m in _cache[_key(base)]]
    try:
        files = sorted(base.glob(f"*{SUFFIX}"))
    except OSError:
        files = []
    found = []
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("macro"), dict):
            continue
        order = doc.get("order")
        place = (0, order, "") if isinstance(order, (int, float)) and not isinstance(order, bool) \
            else (1, 0, f.name.casefold())
        found.append((place, f, doc["macro"]))
    found.sort(key=lambda x: x[0])
    for _, f, _ in found:
        _owned.add(_key(f))
    items = [macro for _, _, macro in found]
    _cache[_key(base)] = items
    return [dict(m) for m in items]


def ids(where=None):
    return {m.get("id") for m in load(where)}


def save(items, where=None):
    """Write each macro (dicts from Macro.to_dict, in order) to its file, named after the macro
    ("Reload (2)" for a second one named Reload), and remove the files of macros deleted or
    renamed. Only the files that changed are written. Raises OSError."""
    base = Path(where or folder())
    base.mkdir(parents=True, exist_ok=True)
    taken, keep = [], set()
    for n, item in enumerate(items):
        name = pcprofiles.unique_name(pcprofiles.safe_name(item.get("name") or "Macro"), taken)
        taken.append(name)
        path = base / f"{name}{SUFFIX}"
        text = json.dumps({"format": FORMAT, "version": 1, "order": n, "macro": item}, indent=2,
                          ensure_ascii=False) + "\n"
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
    _cache[_key(base)] = [dict(m) for m in items]


def move_from_settings(where=None):
    """Earlier versions kept the macros in the settings file: write them here (unless this folder
    has macros already) and take them out of the settings. Returns how many were moved."""
    kept = settings.load().get("macros")
    if not isinstance(kept, list):
        return 0
    items = [m for m in kept if isinstance(m, dict)]
    if items and not load(where, fresh=True):
        save(items, where)
        moved = len(items)
    else:
        moved = 0
    settings.remove("macros")
    return moved
