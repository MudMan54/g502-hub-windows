"""Programs' icons, for the rules that watch for them and the profiles those rules load: on the
rule cards, beside the profile name in the top bar, in the profile menu, on the card over the
tray icon and in the rule editor's list of programs.

Windows draws each one from the program's .exe. Rules keep only a program's name ("eldenring"),
so the icon is taken when the program is seen (in front, running, or picked with Browse…) and kept
as a PNG in %LOCALAPPDATA%\\G502 Hub\\icons. It shows after the program has closed, and after a
restart."""

import re
import time

from PySide6.QtCore import QFileInfo, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from .. import rules as rules_mod
from .. import winplat
from . import theme

SIZE = 64  # kept at this size: sharp on the cards and at 150 % scaling
RETRY_S = 30.0  # a program not found running is looked for again after this long
PROCESSES_S = 2.0  # one list of running programs serves the lookups made close together

_icons = {}  # name -> QIcon
_missing = {}  # name -> when it was last looked for and not found
_processes = (0.0, {})  # (when, {pid: path})


class _Notifier(QObject):
    changed = Signal(str)  # a program's icon was just found: its name


_notifier = None


def notifier():
    """changed(name) once a program's icon is found, so what shows it can draw it."""
    global _notifier
    if _notifier is None:
        _notifier = _Notifier()
    return _notifier


def folder():
    return winplat.data_dir() / "icons"


def key(name):
    """ "EldenRing.exe", "eldenring" -> "eldenring": how rules name a program."""
    return winplat.app_name_of(str(name or "").strip())


def _file(name):
    return folder() / (re.sub(r"[^\w.\- ]", "_", name) + ".png")


def exe_icon(path):
    """Windows' icon for a program file (its own, from the .exe)."""
    from PySide6.QtWidgets import QFileIconProvider
    return QFileIconProvider().icon(QFileInfo(path))


def remember(name, exe_path):
    """Take the icon of `name` from its program file and keep it; the icon, or None."""
    name = key(name)
    if not name or not exe_path:
        return None
    if name in _icons:
        return _icons[name]
    icon = exe_icon(exe_path)
    pixmap = icon.pixmap(QSize(SIZE, SIZE)) if not icon.isNull() else QPixmap()
    if pixmap.isNull():
        return None
    try:
        folder().mkdir(parents=True, exist_ok=True)
        pixmap.save(str(_file(name)), "PNG")
    except OSError:
        pass  # still shown this time
    kept = QIcon(pixmap)
    _icons[name] = kept
    _missing.pop(name, None)
    notifier().changed.emit(name)
    return kept


def seen(name, pid):
    """A program came to the front (the rules engine's look at the window in front)."""
    name = key(name)
    if name and name not in _icons and not _file(name).is_file():
        try:
            path = winplat.process_path(pid)
        except Exception:  # noqa: BLE001
            return
        remember(name, path)


def _running():
    global _processes
    when, procs = _processes
    if time.monotonic() - when > PROCESSES_S:
        try:
            procs = winplat.processes()
        except Exception:  # noqa: BLE001 - no icon is better than a page that won't open
            procs = {}
        _processes = (time.monotonic(), procs)
    return procs


def icon_of(name, look=True):
    """The program's icon: kept from before, or from its .exe if it runs now. None if neither
    (it's looked for again after RETRY_S). look=False: only what's kept, no looking."""
    name = key(name)
    if not name:
        return None
    if name in _icons:
        return _icons[name]
    path = _file(name)
    if path.is_file():
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            _icons[name] = QIcon(pixmap)
            return _icons[name]
    if not look:
        return None
    last = _missing.get(name)
    if last is not None and time.monotonic() - last < RETRY_S:
        return None
    _missing[name] = time.monotonic()
    for exe in _running().values():
        if winplat.app_name_of(exe) == name:
            return remember(name, exe)
    return None


def rule_program(rule):
    """The program an app rule watches for ("eldenring"), or "" (a window title, media, the
    Windows rule)."""
    if rule is None:
        return ""
    value = rule.value or ""
    if value.startswith(rules_mod.EXE):  # earlier versions' "a game is running" rules
        return key(value[len(rules_mod.EXE):])
    return key(value) if rule.trigger == "app" else ""


def rule_icon(rule, look=True):
    """The icon of the program a rule watches for, or None."""
    program = rule_program(rule)
    return icon_of(program, look) if program else None


def profile_icon(rules):
    """The icon for a profile, from the rules that load it (those it's the default of first)."""
    for rule in rules:
        icon = rule_icon(rule)
        if icon is not None:
            return icon
    return None


def forget_all():
    """Tests, and a fresh look: what's kept in memory goes (the PNGs stay)."""
    global _processes
    _icons.clear()
    _missing.clear()
    _processes = (0.0, {})


def draw(p, icon, rect, badge=None, ring=theme.SURFACE):
    """The icon in rect, sharp on any scaling; badge: a small dot of that color at its corner
    (the profile's lighting color), ringed with the background so it stands apart."""
    ratio = p.device().devicePixelRatioF() if p.device() is not None else 1.0
    side = int(round(min(rect.width(), rect.height())))
    pixmap = icon.pixmap(QSize(side, side), ratio)
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))
    if badge:
        r = max(3.0, side / 6)
        c = QPointF(rect.right() - r * 0.6, rect.bottom() - r * 0.6)  # over the icon's corner
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ring))
        p.drawEllipse(c, r + 1.5, r + 1.5)
        p.setBrush(QColor(badge))
        p.drawEllipse(c, r, r)
    p.restore()


GLYPHS = {"app": "gamepad-2", "title": "search", "media": "list-video", "default": "monitor"}


class AppTile(QWidget):
    """A rule's picture: its program's icon on a dark rounded tile; until the icon is known (or
    for a window title, media or the Windows rule), a quiet glyph of its kind."""

    def __init__(self, rule, size=40):
        super().__init__()
        self.setFixedSize(size, size)
        self.program = rule_program(rule)
        self.glyph = GLYPHS.get(rule.trigger, "gamepad-2")
        self.icon = icon_of(self.program) if self.program else None
        if self.program and self.icon is None:
            notifier().changed.connect(self._found)

    def _found(self, name):
        if name == self.program:
            self.icon = icon_of(name, look=False)
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(r, 9, 9)
        p.setClipPath(clip)
        p.fillRect(r, QColor(theme.RAISED))
        inset = r.width() * 0.16
        if self.icon is not None and not self.icon.isNull():
            draw(p, self.icon, r.adjusted(inset, inset, -inset, -inset))
        else:
            side = int(r.width() * 0.5)
            glyph = theme.icon(self.glyph, color=theme.FAINT, active=theme.FAINT, size=side)
            off = (r.width() - side) / 2
            p.drawPixmap(QRectF(off, off, side, side).toRect(), glyph.pixmap(side, side))
