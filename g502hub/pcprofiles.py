"""Profiles saved on this PC, for Windows Mode (ON-BOARD memory off).

Each is a file in the profiles folder (Documents\\G502 Hub\\<name>.g502profile; the rules are in its
rules folder, see rulestore.py): the
same format as an exported profile (sharing.py), plus what lives in the app rather than on the
mouse: the Lua script, the macros its buttons play (by macro id, so they survive moving to
another memory page), and the buttons the app runs itself. The app copies the one in use into
one onboard slot (the working slot), so the mouse runs it like any onboard profile. (Which game or
app uses a profile is a rule's business: see rules.Rule.profiles.)
"""

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import onboard, sharing, winplat
from .scripts import ProfileScript

SUFFIX = sharing.SUFFIX
DEFAULT = "Windows Default"  # always there in Windows Mode: used at start and when no rule applies
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}


def folder():
    return winplat.hub_dir()


def old_folder():
    """Where earlier versions kept them: %APPDATA%\\G502 Hub\\profiles."""
    return winplat.config_dir() / "profiles"


def move_old(old=None, new=None):
    """Move the profiles an earlier version saved in %APPDATA%\\G502 Hub\\profiles to the
    profiles folder. One whose name is taken there stays where it was (unless it's the same
    file). Returns the names moved."""
    old, new = Path(old or old_folder()), Path(new or folder())
    try:
        files = sorted(old.glob(f"*{SUFFIX}"))
    except OSError:
        return []
    moved = []
    for f in files:
        target = new / f.name
        try:
            if target.exists():
                if target.read_bytes() == f.read_bytes():
                    f.unlink()  # moved already
                continue
            new.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(target))
            moved.append(f.name[:-len(SUFFIX)])
        except OSError:
            continue
    try:
        old.rmdir()  # only when nothing is left in it
    except OSError:
        pass
    return moved


def move_documents(old=None, new=None):
    """Move what 1.0.0 kept in Documents\\G502 Hub (profiles, rules\\) to Documents\\g502,
    folders and all. A file whose name is taken there stays where it was (unless it's the same
    file); emptied folders go. Returns the files moved (paths inside the folder)."""
    old, new = Path(old or winplat.old_hub_dir()), Path(new or folder())
    try:
        if not old.is_dir() or old.resolve() == new.resolve():
            return []
        files = sorted((p for p in old.rglob("*") if p.is_file()),
                       key=lambda p: p.relative_to(old).as_posix())  # the same order on every system
    except OSError:
        return []
    moved = []
    for f in files:
        inside = f.relative_to(old)
        target = new / inside
        try:
            if target.exists():
                if target.read_bytes() == f.read_bytes():
                    f.unlink()  # moved already
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(target))
            moved.append(inside.as_posix())
        except OSError:
            continue
    for d in sorted((p for p in old.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True) + [old]:
        try:
            d.rmdir()  # only when nothing is left in it
        except OSError:
            pass
    return moved


@dataclass
class PcProfile:
    name: str
    profile: onboard.Profile
    script: ProfileScript = field(default_factory=ProfileScript)
    macros: dict = field(default_factory=dict)       # memory page (str) -> macro id it played when saved
    app_macros: dict = field(default_factory=dict)   # "layer:button" -> macro id the app plays
    app_toggles: dict = field(default_factory=dict)  # "layer:button" -> held binding, hex
    notes: list = field(default_factory=list)


def safe_name(text):
    """A profile name that works as a Windows file name."""
    name = _BAD.sub("", str(text or "")).strip().rstrip(". ")
    name = re.sub(r"\s+", " ", name)[:60].strip()
    if not name:
        name = "Profile"
    if name.lower() in _RESERVED:
        name += " profile"
    return name


def path_of(name, where=None):
    return Path(where or folder()) / f"{name}{SUFFIX}"


def unique_name(base, taken):
    base = safe_name(base)
    lower = {t.lower() for t in taken}
    if base.lower() not in lower:
        return base
    n = 2
    while f"{base} ({n})".lower() in lower:
        n += 1
    return f"{base} ({n})"


def names(device, where=None):
    """The saved profiles for this mouse, by name: Windows Default first, then the rest in
    alphabetical order."""
    out = []
    for f in Path(where or folder()).glob(f"*{SUFFIX}"):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("format") == sharing.FORMAT and doc.get("device") == device:
            out.append(f.name[:-len(SUFFIX)])
    return sorted(out, key=lambda n: (n != DEFAULT, n.casefold()))


def read(name, device, sector_size=255, where=None):
    """The saved profile `name`; raises sharing.ShareError or OSError."""
    text = path_of(name, where).read_text(encoding="utf-8")
    profile, notes = sharing.load(text, device, sector_size, keep_macros=True)
    extra = json.loads(text).get("pc") or {}
    if not isinstance(extra, dict):
        extra = {}
    return PcProfile(name, profile, ProfileScript.from_dict(extra.get("script")),
                     {str(k): str(v) for k, v in dict(extra.get("macros") or {}).items()},
                     {str(k): str(v) for k, v in dict(extra.get("app_macros") or {}).items()},
                     {str(k): str(v) for k, v in dict(extra.get("app_toggles") or {}).items()}, notes)


def write(pc, device, where=None):
    """Save a profile under its name (replacing a file of that name). Written to a temporary
    file first, so a crash never leaves half a profile."""
    doc = json.loads(sharing.export(pc.profile, device))
    doc["pc"] = {"script": pc.script.to_dict(), "macros": pc.macros, "app_macros": pc.app_macros,
                 "app_toggles": pc.app_toggles}
    return _write_doc(path_of(pc.name, where), doc)


def _write_doc(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def names_on_disk(where=None):
    """Every profile file's name, whichever mouse it's for."""
    try:
        return sorted(f.name[:-len(SUFFIX)] for f in Path(where or folder()).glob(f"*{SUFFIX}"))
    except OSError:
        return []


def read_rule(name, where=None):
    """The rule a profile's file held in the version before rules had profiles (a dict), or None."""
    try:
        doc = json.loads(path_of(name, where).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rule = (doc.get("pc") or {}).get("rule") if isinstance(doc, dict) and isinstance(doc.get("pc"), dict) else None
    return rule if isinstance(rule, dict) else None


def write_rule(name, rule, where=None):
    """Put a rule into a profile's file (None takes it out), leaving the rest as it is.
    Raises OSError (no such profile) or ValueError (not a profile file)."""
    path = path_of(name, where)
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path.name} isn't a profile")
    pc = doc.get("pc") if isinstance(doc.get("pc"), dict) else {}
    if rule:
        pc["rule"] = rule
    else:
        pc.pop("rule", None)
    doc["pc"] = pc
    _write_doc(path, doc)


def rename(old, new, where=None):
    new = safe_name(new)
    src, dst = path_of(old, where), path_of(new, where)
    if src == dst:
        return new
    if dst.exists() and dst.name.lower() != src.name.lower():
        raise FileExistsError(f"a profile called “{new}” already exists")
    os.replace(src, dst)
    return new


def delete(name, where=None):
    path_of(name, where).unlink(missing_ok=True)


def import_file(path, device, sector_size=255, where=None):
    """Copy a profile file from elsewhere into the profiles folder; returns its name there."""
    text = Path(path).read_text(encoding="utf-8")
    sharing.load(text, device, sector_size, keep_macros=True)  # it's a profile for this mouse
    stem = Path(path).name
    stem = stem[:-len(SUFFIX)] if stem.lower().endswith(SUFFIX) else Path(path).stem
    name = unique_name(stem, names(device, where))
    target = path_of(name, where)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return name


def in_folder(path, where=None):
    """The profile name if `path` is a file in the profiles folder, else None."""
    p = Path(path)
    try:
        same = p.resolve().parent == Path(where or folder()).resolve()
    except OSError:
        return None
    return p.name[:-len(SUFFIX)] if same and p.name.endswith(SUFFIX) else None
