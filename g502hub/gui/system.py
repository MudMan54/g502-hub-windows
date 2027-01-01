"""Desktop integration: start with Windows, the on-screen DPI/profile popup, system info, the app icon."""

import sys
from pathlib import Path

import g502hub

from .. import buildinfo, winplat


def launch_command(*args):
    """The command that starts this app without a console window: the EXE, or pythonw -m g502hub.gui."""
    return winplat.launch_command(*args)


def process_running(name):
    """Whether a program named `name` (with or without .exe) is running."""
    return winplat.process_running(name)


def autostart_enabled():
    return winplat.autostart_enabled()


def set_autostart(on):
    """Start with Windows, in the tray (HKCU\\...\\CurrentVersion\\Run)."""
    winplat.set_autostart(on, workdir=str(Path(g502hub.__file__).resolve().parent.parent))


_osd = None


def show_osd(text, icon="input-mouse"):
    """A popup near the bottom of the screen the pointer is on, like Windows' volume popup."""
    global _osd
    if _osd is None:
        _osd = WinOsd()
    _osd.show_text(text)
    return True


def show_tray_card(title, text, anchor=None, icon=None):
    """A two-line card just above the tray icon (anchor: its place on screen), drawn by the app:
    it shows at once and a newer one replaces it, unlike Windows' notifications, which take a
    second or more to slide in and queue up behind each other. icon: the rule's program's."""
    global _tray_card
    if _tray_card is None:
        _tray_card = _tray_card_class()()
    _tray_card.show_card(title, text, anchor, icon)
    return _tray_card


_tray_card = None


def session_info():
    """Lines for bug reports."""
    from PySide6 import __version__ as pyside_version
    from PySide6.QtCore import qVersion
    return [
        f"G502 Hub {g502hub.__version__} (Windows), built {buildinfo.date().isoformat()}",
        f"Python {sys.version.split()[0]}, Qt {qVersion()}, PySide6 {pyside_version}",
        f"{winplat.windows_version()}{', administrator' if winplat.is_admin() else ''}",
    ]


# ------------------------------------------------------------ the popup

def _osd_class():
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter
    from PySide6.QtWidgets import QWidget

    class _WinOsd(QWidget):
        """A rounded box near the bottom of the screen the pointer is on, like Windows' volume popup.
        It never takes focus or clicks, so games keep both."""

        def __init__(self):
            flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                     Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput |
                     Qt.WindowType.WindowDoesNotAcceptFocus)
            super().__init__(None, flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.text = ""
            self.font_ = QFont(self.font())
            self.font_.setPointSize(16)
            self.font_.setBold(True)
            self.timer = QTimer(self, singleShot=True, interval=1400, timeout=self.hide)

        def show_text(self, text):
            from PySide6.QtGui import QFontMetrics
            self.text = text
            fm = QFontMetrics(self.font_)
            w, h = max(180, fm.horizontalAdvance(text) + 56), fm.height() + 30
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            geo = screen.availableGeometry()
            self.setGeometry(geo.center().x() - w // 2, geo.bottom() - h - 90, w, h)
            self.update()
            self.show()
            self.raise_()
            self.timer.start()

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(24, 26, 30, 228))
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)
            p.setPen(QColor(240, 242, 245))
            p.setFont(self.font_)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)

    return _WinOsd


def WinOsd():  # noqa: N802 - builds the widget class only when Qt is up
    return _osd_class()()


TRAY_CARD_MS = 2500  # how long the card above the tray icon shows


def _tray_card_class():
    from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
    from PySide6.QtWidgets import QWidget
    from . import theme
    from .chrome import dot

    class _TrayCard(QWidget):
        """Profile and rule, just above the tray icon. Like the DPI popup, it never takes focus or
        clicks, so a game keeps both."""

        MARGIN = 12  # from the taskbar and the screen's edge

        def __init__(self):
            flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                     Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput |
                     Qt.WindowType.WindowDoesNotAcceptFocus)
            super().__init__(None, flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.title = self.text = ""
            self.icon = None
            self.title_font = QFont(self.font())
            self.title_font.setPointSize(11)
            self.title_font.setBold(True)
            self.text_font = QFont(self.font())
            self.text_font.setPointSize(10)
            self.timer = QTimer(self, singleShot=True, interval=TRAY_CARD_MS, timeout=self.hide)

        def show_card(self, title, text, anchor=None, icon=None):
            self.title, self.text, self.icon = title, text, icon
            w = max(QFontMetrics(self.title_font).horizontalAdvance(title),
                    QFontMetrics(self.text_font).horizontalAdvance(text)) + 72
            w = max(220, w)
            h = QFontMetrics(self.title_font).height() + QFontMetrics(self.text_font).height() + 30
            self.setGeometry(*self.place(w, h, anchor))
            self.update()
            self.show()
            self.raise_()
            self.timer.start()  # a newer card restarts it

        def place(self, w, h, anchor):
            """Above the tray icon, inside the screen it's on, clear of the taskbar; without the
            icon's place (hidden in the overflow), the main screen's corner by the clock."""
            valid = anchor is not None and anchor.isValid() and not anchor.isEmpty()
            screen = (QGuiApplication.screenAt(anchor.center()) if valid else None) or QGuiApplication.primaryScreen()
            room = screen.availableGeometry()
            right = room.right() - self.MARGIN
            x = min(max(anchor.center().x() - w // 2, room.left() + self.MARGIN), right - w + 1) if valid \
                else right - w + 1
            above = valid and anchor.center().y() > room.center().y()  # taskbar at the bottom
            y = room.bottom() - self.MARGIN - h + 1 if above or not valid else room.top() + self.MARGIN
            return x, y, w, h

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor("#262b36"), 1))
            p.setBrush(QColor(16, 18, 22, 240))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            if self.icon is not None and not self.icon.isNull():
                from . import appicons
                appicons.draw(p, self.icon, QRectF(12, self.height() / 2 - 14, 28, 28), ring="#101216")
            else:
                dot(p, QPointF(26, self.height() / 2), 9, theme.ACCENT)
            title_h = QFontMetrics(self.title_font).height()
            p.setPen(QColor(theme.TEXT))
            p.setFont(self.title_font)
            p.drawText(QRectF(48, 14, self.width() - 60, title_h), Qt.AlignmentFlag.AlignLeft |
                       Qt.AlignmentFlag.AlignVCenter, self.title)
            p.setPen(QColor(theme.MUTED))
            p.setFont(self.text_font)
            p.drawText(QRectF(48, 16 + title_h, self.width() - 60, self.height() - 30 - title_h),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text)

    return _TrayCard


# ------------------------------------------------------------ app icon

def app_icon():
    """The app's mark (a dark tile with a lit cyan dot) at the sizes Windows asks for."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
    from . import theme
    from .chrome import dot
    icon = QIcon()
    for s in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#262b36"), max(1, s / 38)))
        p.setBrush(QColor("#07080b"))
        p.drawRoundedRect(QRectF(0.5, 0.5, s - 1, s - 1), s * 0.27, s * 0.27)
        dot(p, QPointF(s / 2, s / 2), s * 0.42, theme.ACCENT)
        p.end()
        icon.addPixmap(pm)
    return icon
