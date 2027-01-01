"""The window's frame: the rail's buttons and marker, the top bar's chips and pills, their menus.

Painted rather than styled: these are the parts seen on every page, so they get exact sizes,
small capitals and the soft glow of a lit LED.
"""

from PySide6.QtCore import (QCoreApplication, QEasingCurve, QElapsedTimer, QPoint, QPointF,
                            QPropertyAnimation, QRectF, QSize, QTimer, Qt, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QMenu, QWidget, QWidgetAction

from . import theme


def caps(size, weight=QFont.Weight.Bold, spacing=1.3):
    """Small capitals, as G HUB labels its parts."""
    f = theme.font(size, weight)
    f.setCapitalization(QFont.Capitalization.AllUppercase)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def text_width(font, text):
    return QFontMetrics(font).horizontalAdvance(text)


def glow(painter, center, radius, color, strength=0.55):
    """A soft halo, as a lit LED throws on the plastic around it."""
    c = QColor(color)
    g = QRadialGradient(center, radius)
    c.setAlphaF(strength)
    g.setColorAt(0, c)
    c.setAlphaF(0)
    g.setColorAt(1, c)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(g)
    painter.drawEllipse(center, radius, radius)


ONBOARD_RED = "#ff3b3b"  # the mark's dot with ON-BOARD memory


def dot(painter, center, size, color, lit=True):
    if lit:
        glow(painter, center, size * 1.4, color, 0.5)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(center, size / 2, size / 2)


def pill(painter, rect, fill=theme.SURFACE, border=theme.BORDER):
    painter.setPen(QPen(QColor(border), 1))
    painter.setBrush(QColor(fill))
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    painter.drawRoundedRect(r, r.height() / 2, r.height() / 2)


def paint_icon(painter, name, rect, color):
    painter.drawPixmap(rect.toRect(), theme.icon(name, color=color, active=color, size=round(rect.width()))
                       .pixmap(round(rect.width()), round(rect.height())))


LOW_BATTERY = 20  # at or below this (and not charging), the top bar's battery flashes red and green


def battery_color(percent, charging):
    """Green while there's plenty or it charges, amber from 40 %, red at 20 % and below."""
    if charging:
        return theme.OK
    return theme.DANGER if percent <= LOW_BATTERY else theme.AMBER if percent <= 40 else theme.OK


class Flip:
    """Painting that mirrors in right-to-left languages (Arabic): rects, points and text sides."""

    def rtl(self):
        return self.layoutDirection() == Qt.LayoutDirection.RightToLeft

    def fr(self, x, y, w, h):
        return QRectF(self.width() - x - w, y, w, h) if self.rtl() else QRectF(x, y, w, h)

    def fp(self, x, y):
        return QPointF(self.width() - x, y) if self.rtl() else QPointF(x, y)

    def lead(self, v=Qt.AlignmentFlag.AlignVCenter):
        side = Qt.AlignmentFlag.AlignRight if self.rtl() else Qt.AlignmentFlag.AlignLeft
        return side | Qt.AlignmentFlag.AlignAbsolute | v

    def trail(self, v=Qt.AlignmentFlag.AlignVCenter):
        side = Qt.AlignmentFlag.AlignLeft if self.rtl() else Qt.AlignmentFlag.AlignRight
        return side | Qt.AlignmentFlag.AlignAbsolute | v


def _painter(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return p


# ------------------------------------------------------------------------------ the rail

class Mark(QAbstractButton):
    """The app's mark: a dark tile with a lit dot, cyan in Windows Mode and red with ON-BOARD memory.
    Clicking it opens the menu that picks between the two."""

    def __init__(self, size=38, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.onboard = False
        self._hover = False

    def set_onboard(self, on):
        self.onboard = bool(on)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = _painter(self)
        s = self.width()
        p.setPen(QPen(QColor(theme.ACCENT if self._hover else "#262b36"), 1))
        p.setBrush(QColor("#07080b"))
        p.drawRoundedRect(QRectF(0.5, 0.5, s - 1, s - 1), s * 0.27, s * 0.27)
        dot(p, QPointF(s / 2, s / 2), s * 0.42, ONBOARD_RED if self.onboard else theme.ACCENT)


class RailButton(QAbstractButton):
    """A page in the rail: its icon over its name in small capitals; the open one is lit."""

    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(88, 62)
        self._hover = False
        self.compact = False
        self.badge = False  # a dot on the icon: something new on that page (an update, on About)

    def set_compact(self, compact):
        """A little shorter, where the window is too low for every page's button."""
        if compact != self.compact:
            self.compact = compact
            self.setFixedSize(88, 54 if compact else 62)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = _painter(self)
        up = 4 if self.compact else 0
        on, enabled = self.isChecked() and self.isEnabled(), self.isEnabled()
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.10)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        color = theme.ACCENT if on else "#4a5161" if not enabled else theme.TEXT if self._hover else theme.MUTED
        paint_icon(p, self.icon_name, QRectF((self.width() - 22) / 2, 11 - up, 22, 22), color)
        if self.badge:
            dot(p, QPointF(self.width() / 2 + 11, 12 - up), 8, theme.ACCENT)
        f, text = self.label_font()
        p.setFont(f)
        p.setPen(QColor(theme.TEXT if on else "#5a6272" if not enabled else theme.TEXT if self._hover else theme.MUTED))
        p.drawText(QRectF(0, 38 - 1.25 * up, self.width(), 16), Qt.AlignmentFlag.AlignCenter, text)

    def label_font(self):
        """Tighter, then smaller, before a long name (or translation) is cut short."""
        text, room = self.text().replace("&&", "&"), self.width() - 4
        for size, spacing in ((10, 0.9), (10, 0.5), (10, 0.2), (9, 0.2), (8, 0)):
            f = caps(size, QFont.Weight.Bold, spacing)
            if text_width(f, text) <= room:
                return f, text
        return f, QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, room)


class RailAction(QAbstractButton):
    """An action in the rail, not a page (Save and Load in Windows Mode): a small icon beside its
    name, shorter than a page's button."""

    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(88, 40)
        self._hover = False
        self.compact = False

    def set_compact(self, compact):
        if compact != self.compact:
            self.compact = compact
            self.setFixedSize(88, 34 if compact else 40)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = _painter(self)
        enabled = self.isEnabled()
        if enabled and (self._hover or self.isDown()):
            p.setPen(Qt.PenStyle.NoPen)
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.16 if self.isDown() else 0.08)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 10, 10)
        color = "#4a5161" if not enabled else theme.TEXT if self._hover else theme.MUTED
        icon, gap = 18, 6
        room = self.width() - icon - gap - 8  # "ENREGISTRER" (French) still fits
        text, f = self.text().replace("&&", "&"), None
        for size, spacing in ((10, 0.9), (10, 0.5), (9, 0.2), (8, 0)):
            f = caps(size, QFont.Weight.Bold, spacing)
            if text_width(f, text) <= room:
                break
        else:
            text = QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, room)
        tw = text_width(f, text)
        left = (self.width() - icon - gap - tw) / 2
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft  # Arabic: the icon on the right
        icon_x, text_x = (left + tw + gap, left) if rtl else (left, left + icon + gap)
        paint_icon(p, self.icon_name, QRectF(icon_x, (self.height() - icon) / 2, icon, icon), color)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(text_x, 0, tw + 2, self.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignAbsolute, text)


class RailMarker(Flip, QWidget):
    """The lit bar on the rail's outer edge, beside the open page. It slides from page to page."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(14, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def follow(self, button, animate=True):
        if button is None or not button.isVisible():
            self.hide()
            return
        x = self.parentWidget().width() - self.width() if self.rtl() else 0
        y = button.mapTo(self.parentWidget(), button.rect().center()).y() - self.height() // 2
        was_shown = self.isVisible()
        self.show()
        self.raise_()
        self._anim.stop()
        if animate and was_shown:
            self._anim.setStartValue(self.pos())
            self._anim.setEndValue(QPoint(x, y))
            self._anim.start()
        else:
            self.move(x, y)

    def paintEvent(self, _):
        p = _painter(self)
        glow(p, self.fp(1.5, self.height() / 2), 12, theme.ACCENT, 0.45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT))
        p.drawRoundedRect(self.fr(0, 7, 3, self.height() - 14), 1.5, 1.5)


# ------------------------------------------------------------------------------ the top bar

CONNECTIONS = {"cable": "cable", "receiver": "receiver", "powerplay": "powerplay", "wireless": "receiver"}


def connection_text(kind):
    return {"cable": QCoreApplication.translate("Chrome", "Cable"),
            "receiver": QCoreApplication.translate("Chrome", "LIGHTSPEED receiver"),
            "powerplay": QCoreApplication.translate("Chrome", "POWERPLAY"),
            "wireless": QCoreApplication.translate("Chrome", "Wireless")}.get(kind, "")


class _Hover:
    _hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()


class DeviceChip(_Hover, Flip, QAbstractButton):
    """The mouse, how it's connected and whether it's there. Opens the device menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model, self.detail, self.kind, self.state = "G502 Hub", "", "cable", "none"
        self.build = ""  # after the mouse's name once it's found: the version and the build day
        self.setFixedHeight(48)

    def set_build(self, text):
        self.build = text
        self.updateGeometry()
        self.update()

    def show_mouse(self, model, detail, kind, state):
        """state: "ok", "asleep" or "none" (no mouse)."""
        self.model, self.detail, self.kind, self.state = model, detail, kind, state
        self.updateGeometry()
        self.update()

    def _fonts(self):
        return theme.font(15, QFont.Weight.Bold), caps(11, QFont.Weight.Bold, 1.2)

    @staticmethod
    def _build_font():
        return theme.font(11)

    def _build_shown(self):
        return bool(self.build) and self.state != "none"

    def sizeHint(self):
        name, sub = self._fonts()
        first = text_width(name, self.model) + 16
        if self._build_shown():
            first += 4 + text_width(self._build_font(), self.build) + 4
        # wide enough for its whole second line ("LIGHTSPEED RECEIVER · PROFILES ON THIS PC"),
        # with room for wider capitals than measured
        w = 10 + 32 + 12 + max(first, round(text_width(sub, self.detail) * 1.03)) + 8 + 30
        return QSize(min(w, 600), 48)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        if self._hover and self.isEnabled():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        on = self.state != "none"
        tile = self.fr(10, 8, 32, 32)
        c = QColor(theme.ACCENT if on else theme.FAINT)
        c.setAlphaF(0.12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(tile, 9, 9)
        icon = CONNECTIONS.get(self.kind, "cable") if on else "unplugged"
        paint_icon(p, icon, tile.adjusted(8, 8, -8, -8), theme.ACCENT if self.state == "ok" else theme.MUTED)
        name_font, sub_font = self._fonts()
        room = self.width() - 54 - (30 if on and self.isEnabled() else 8)
        p.setFont(name_font)
        p.setPen(QColor(theme.TEXT))
        name = QFontMetrics(name_font).elidedText(self.model, Qt.TextElideMode.ElideRight, int(room - 16))
        p.drawText(self.fr(54, 6, room, 20), self.lead(), name)
        if self.state == "ok":
            dot(p, self.fp(54 + text_width(name_font, name) + 10, 16.5), 7, theme.OK)
        if self._build_shown():  # the version and build day, when there's room for all of it
            build_font = self._build_font()
            x = 54 + text_width(name_font, name) + 20
            wide = text_width(build_font, self.build)
            if name == self.model and x + wide <= 54 + room:
                p.setFont(build_font)
                p.setPen(QColor(theme.FAINT))
                p.drawText(self.fr(x, 8, wide + 2, 18), self.lead(), self.build)
        p.setFont(sub_font)
        p.setPen(QColor(theme.MUTED))
        sub = QFontMetrics(sub_font).elidedText(self.detail, Qt.TextElideMode.ElideRight, int(room))
        p.drawText(self.fr(54, 26, room, 16), self.lead(), sub)
        if on and self.isEnabled():
            paint_icon(p, "chevron", self.fr(self.width() - 26, 16, 16, 16), theme.MUTED)


class ProfilePill(_Hover, Flip, QAbstractButton):
    """The profile in use, in the middle of the top bar. Opens the profile menu; right-click:
    rightClicked(global position)."""

    rightClicked = Signal(QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(300, 44)
        self.color = theme.ACCENT
        self.picture = None  # the icon of the program the rule in effect is for

    def show_profile(self, text, color, picture=None):
        """picture: the rule's program's icon; it takes the dot's place, the dot on its corner."""
        self.setText(text)
        self.color = color or theme.ACCENT
        self.picture = picture
        self.update()

    def contextMenuEvent(self, e):
        self.rightClicked.emit(e.globalPos())

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect(), theme.SURFACE, theme.ACCENT if self._hover else theme.BORDER)
        x = 36
        if self.picture is not None and not self.picture.isNull():
            from . import appicons
            appicons.draw(p, self.picture, self.fr(12, (self.height() - 24) / 2, 24, 24), badge=self.color)
            x = 44
        else:
            dot(p, self.fp(22, self.height() / 2), 8, self.color)
        f = caps(13, QFont.Weight.Bold, 1.5)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        text = QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - x - 40)
        p.drawText(self.fr(x, 0, self.width() - x - 40, self.height()), self.lead(), text)
        paint_icon(p, "chevron", self.fr(self.width() - 34, 13, 18, 18), theme.MUTED)


class Readout(Flip, QWidget):
    """What the mouse is doing: its DPI, large, and the DPI level as lit dots."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.dpi, self.level, self.total = 0, 0, 0
        self.setFixedHeight(40)

    def show_dpi(self, dpi, level, total):
        self.dpi, self.level, self.total = dpi, level, total
        self.setToolTip(QCoreApplication.translate("Chrome", "Current DPI on the mouse: level {level} of {total}")
                        .format(level=level, total=total))
        self.updateGeometry()
        self.update()

    def _parts(self):
        value, unit = theme.font(15, QFont.Weight.Bold), caps(11, QFont.Weight.Bold, 1.2)
        return value, unit, text_width(value, str(self.dpi)), text_width(unit, "DPI")

    def sizeHint(self):
        _, _, vw, uw = self._parts()
        return QSize(16 + vw + 5 + uw + 12 + 1 + 12 + self.total * 12 + 12, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect())
        value, unit, vw, uw = self._parts()
        x = 16
        p.setFont(value)
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(x, 0, vw + 2, 40), self.lead(), str(self.dpi))
        x += vw + 5
        p.setFont(unit)
        p.setPen(QColor(theme.MUTED))
        p.drawText(self.fr(x, 1, uw + 4, 40), self.lead(), "DPI")
        x += uw + 12
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.drawLine(self.fp(x, 12), self.fp(x, 28))
        x += 13
        for n in range(1, self.total + 1):
            c = self.fp(x + 4, 20)
            if n == self.level:
                dot(p, c, 9, theme.ACCENT)
            else:
                dot(p, c, 7, "#5b6273" if n < self.level else "#353b4a", lit=False)
            x += 12


class BatteryPill(Flip, QWidget):
    """The battery: a cell that fills to the level, the percentage large, a bolt while it charges.
    At 20 % and below (not charging), its background flashes red and green, the cell and the
    percentage in white on both."""

    FLASH_MS = 500  # red half a second, green half a second
    FLASH_COLORS = ("#d7363e", "#1f9a52")  # deep enough for white to read on either

    def __init__(self, parent=None):
        super().__init__(parent)
        self.percent, self.charging = 100, False
        self.lit = True  # the red half of a flash (False: the green half)
        self._flash = QTimer(self, interval=self.FLASH_MS)
        self._flash.timeout.connect(self._toggle)
        self.setFixedHeight(40)

    def show_battery(self, percent, charging):
        self.percent, self.charging = percent, charging
        if charging:
            tip = QCoreApplication.translate("Chrome", "Battery: {percent} %, charging")
        elif self.low:
            tip = QCoreApplication.translate("Chrome", "Battery: {percent} %, low: charge the mouse soon")
        else:
            tip = QCoreApplication.translate("Chrome", "Battery: {percent} %")
        self.setToolTip(tip.format(percent=percent))
        self._keep_flashing()
        self.updateGeometry()
        self.update()

    @property
    def low(self):
        return self.percent <= LOW_BATTERY and not self.charging

    def _keep_flashing(self):
        """Flash while it's low and on screen (no timer otherwise)."""
        if self.low and self.isVisible():
            if not self._flash.isActive():
                self.lit = True
                self._flash.start()
        else:
            self._flash.stop()
            self.lit = True

    def _toggle(self):
        self.lit = not self.lit
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._keep_flashing()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._keep_flashing()

    def _text(self):
        return QCoreApplication.translate("Chrome", "{percent}%").format(percent=self.percent)

    def sizeHint(self):
        return QSize(13 + 30 + 9 + text_width(theme.font(15, QFont.Weight.Bold), self._text())
                     + (24 if self.charging else 0) + 14, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        if self.low:  # red, then green, then red…
            back = QColor(self.FLASH_COLORS[0] if self.lit else self.FLASH_COLORS[1])
            pill(p, self.rect(), back, back.lighter(130))
        else:
            pill(p, self.rect(), theme.SURFACE, theme.BORDER)
        color = "#ffffff" if self.low else battery_color(self.percent, self.charging)
        outline = QColor("#ffffff" if self.low else theme.TEXT)
        # the cell reads left to right whatever the language, like the battery icon it is
        body = self.fr(13, 12, 30, 16)
        p.setPen(QPen(outline, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(body.x(), 12, 27, 16).adjusted(0.75, 0.75, -0.75, -0.75), 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(outline)
        p.drawRoundedRect(QRectF(body.x() + 27.5, 17, 2.5, 6), 1, 1)
        level = QRectF(body.x() + 3, 15, max(3.0, 21 * self.percent / 100), 10)
        if not self.low:
            glow(p, level.center(), 10, color, 0.35)
        p.setBrush(QColor(color))
        p.drawRoundedRect(level, 2, 2)
        f = theme.font(15, QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#ffffff" if self.low else theme.TEXT))
        tw = text_width(f, self._text())
        p.drawText(self.fr(52, 0, tw + 2, 40), self.lead(), self._text())
        if self.charging:
            paint_icon(p, "powerplay", self.fr(52 + tw + 6, 12, 16, 16), theme.OK)


class UpdatePill(_Hover, Flip, QAbstractButton):
    """In the top bar while a newer G502 Hub is out: says so, and opens About."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40)

    def sizeHint(self):
        return QSize(14 + 16 + 7 + text_width(caps(11, QFont.Weight.Bold, 1.3), self.text()) + 16, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        fill = QColor(theme.ACCENT)
        fill.setAlphaF(0.20 if self._hover else 0.14)
        pill(p, self.rect(), fill.name(QColor.NameFormat.HexArgb), theme.ACCENT)
        paint_icon(p, "history", self.fr(14, 12, 16, 16), theme.ACCENT)
        p.setFont(caps(11, QFont.Weight.Bold, 1.3))
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(37, 0, self.width() - 50, 40), self.lead(), self.text())


class HelpButton(_Hover, QAbstractButton):
    """The ? in the rail, below GAMES & APPS. Opens the help menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 40)

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect(), theme.SURFACE, theme.ACCENT if self._hover else theme.BORDER)
        paint_icon(p, "help", QRectF(11, 11, 18, 18), theme.TEXT)


# ------------------------------------------------------------------------------ menus

class _Row(_Hover, Flip, QWidget):
    """A menu row with a dot or an icon, a title, a second line and a check or a hint."""

    clicked = Signal()
    rightClicked = Signal(QPoint)  # where, on the screen

    def __init__(self, title, sub="", color=None, icon=None, checked=False, hint="", danger=False, picture=None):
        """picture: a program's icon (a profile's rule), in the dot's place with the dot on its corner."""
        super().__init__()
        self.title, self.sub, self.color, self.icon = title, sub, color, icon
        self.picture = picture
        self.checked, self.hint, self.danger = checked, hint, danger
        self.setMouseTracking(True)
        self.setFixedHeight(50 if sub else 38)
        self.setMinimumWidth(240)

    def sizeHint(self):
        w = 44 + max(text_width(theme.font(14, QFont.Weight.DemiBold), self.title), text_width(theme.font(12), self.sub))
        return QSize(max(260, w + 70), self.height())

    def mouseReleaseEvent(self, e):
        if self.isEnabled() and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        elif self.isEnabled() and e.button() == Qt.MouseButton.RightButton:
            self.rightClicked.emit(e.globalPosition().toPoint())

    def paintEvent(self, _):
        p = _painter(self)
        if self._hover and self.isEnabled():
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        mid = self.height() / 2
        enabled = self.isEnabled()
        if self.picture is not None and not self.picture.isNull():
            from . import appicons
            appicons.draw(p, self.picture, self.fr(7, mid - 11, 22, 22), badge=self.color, ring="#151821")  # the menu's
        elif self.color:
            dot(p, self.fp(18, mid), 9, self.color, lit=enabled)
        elif self.icon:
            paint_icon(p, self.icon, self.fr(10, mid - 8, 16, 16),
                       theme.DANGER if self.danger else theme.ACCENT if self._hover else theme.MUTED)
        x, room = 36, self.width() - 36 - 40
        p.setFont(theme.font(14, QFont.Weight.DemiBold if self.checked else QFont.Weight.Medium))
        p.setPen(QColor(theme.DANGER if self.danger else theme.TEXT if enabled else theme.FAINT))
        if self.sub:
            p.drawText(self.fr(x, 7, room, 20), self.lead(), self.title)
            p.setFont(theme.font(12))
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.fr(x, 26, room, 16), self.lead(), self.sub)
        else:
            p.drawText(self.fr(x, 0, room, self.height()), self.lead(), self.title)
        if self.checked:
            p.setPen(QPen(QColor(theme.ACCENT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            r = self.width() - 26
            p.drawPolyline([self.fp(r, mid), self.fp(r + 4, mid + 4), self.fp(r + 11, mid - 4)])
        elif self.hint:
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.setPen(QColor(theme.FAINT))
            p.drawText(self.fr(12, 0, self.width() - 24, self.height()), self.trail(), self.hint)


class _Caption(Flip, QWidget):
    def __init__(self, text):
        super().__init__()
        self.text = text
        self.setFixedHeight(28)
        self.setMinimumWidth(200)

    def paintEvent(self, _):
        p = _painter(self)
        p.setFont(caps(10, QFont.Weight.Bold, 1.5))
        p.setPen(QColor(theme.FAINT))
        p.drawText(self.fr(10, 0, self.width() - 20, self.height()), self.lead(), self.text)


class Menu(QMenu):
    """A rounded popup with rich rows: dots, second lines, checks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)

    def caption(self, text):
        a = QWidgetAction(self)
        a.setDefaultWidget(_Caption(text))
        self.addAction(a)

    def row(self, title, callback=None, on_right=None, **kw):
        """on_right(screen_pos): what a right-click on the row does (it gets a menu of its own)."""
        a = QWidgetAction(self)
        r = _Row(title, **kw)
        if callback is None:
            r.setEnabled(False)
        else:
            r.clicked.connect(lambda: (self.close(), callback()))
        if on_right is not None:
            r.rightClicked.connect(on_right)
        a.setDefaultWidget(r)
        self.addAction(a)
        return r

    def widget(self, w):
        a = QWidgetAction(self)
        a.setDefaultWidget(w)
        self.addAction(a)
        return w


class DeviceCard(Flip, QWidget):
    """The top of the device menu: the mouse, its battery, firmware and memory."""

    def __init__(self, model, connection, battery, facts):
        super().__init__()
        self.model, self.connection, self.battery, self.facts = model, connection, battery, facts
        self.setFixedSize(328, 70 + (36 if battery else 0) + 24 * len(facts))

    def paintEvent(self, _):
        p = _painter(self)
        w = self.width()
        tile = self.fr(12, 12, 36, 36)
        c = QColor(theme.ACCENT)
        c.setAlphaF(0.12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(tile, 10, 10)
        kind, text = self.connection
        paint_icon(p, CONNECTIONS.get(kind, "cable"), tile.adjusted(9, 9, -9, -9), theme.ACCENT)
        p.setFont(theme.font(15, QFont.Weight.Bold))
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(60, 12, w - 72, 20), self.lead(), self.model)
        p.setFont(theme.font(12))
        p.setPen(QColor(theme.MUTED))
        p.drawText(self.fr(60, 31, w - 72, 18), self.lead(), text)
        y = 62
        if self.battery:
            percent, charging = self.battery
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.drawText(self.fr(12, y, w - 24, 18), self.lead(), QCoreApplication.translate("Chrome", "Battery"))
            p.setPen(QColor(theme.TEXT))
            p.setFont(theme.font(12, QFont.Weight.DemiBold))
            state = (QCoreApplication.translate("Chrome", "{percent} %, charging") if charging
                     else QCoreApplication.translate("Chrome", "{percent} %")).format(percent=percent)
            p.drawText(self.fr(12, y, w - 24, 18), self.trail(), state)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.BORDER))
            p.drawRoundedRect(QRectF(12, y + 24, w - 24, 6), 3, 3)
            p.setBrush(QColor(battery_color(percent, charging)))
            p.drawRoundedRect(self.fr(12, y + 24, (w - 24) * percent / 100, 6), 3, 3)
            y += 36
        for label, value in self.facts:
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.fr(12, y, w - 24, 20), self.lead(), label)
            p.setFont(theme.font(12, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            p.drawText(self.fr(12, y, w - 24, 20), self.trail(), value)
            y += 24


# ------------------------------------------------------------------------------ the room light

def _pool(painter, center, radius, color, alpha):
    """A pool of light on the window: strongest in the middle, gone at its edge."""
    c = QColor(color)
    g = QRadialGradient(center, radius)
    c.setAlphaF(alpha)
    g.setColorAt(0, c)
    c.setAlphaF(alpha * 0.35)
    g.setColorAt(0.5, c)
    c.setAlphaF(0)
    g.setColorAt(1, c)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(g)
    painter.drawEllipse(center, radius, radius)


class Backdrop(QWidget):
    """The window behind everything: graphite, with the mouse's light spilling over it.

    "mouse": pools of the light's color around the stage, like the room a lit mouse sits in;
    "page": a soft wash for pages without the mouse. Drawn once per size and color.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Root")
        self.stage = None  # the widget the mouse is shown in
        self.scene, self.color, self.strength = "mouse", theme.ACCENT, 1.0
        self._cache = self._key = None

    def set_scene(self, scene, color=None, strength=1.0):
        color = color or theme.ACCENT
        if (scene, color, strength) != (self.scene, self.color, self.strength):
            only_the_light = scene == self.scene == "mouse"
            self.scene, self.color, self.strength = scene, color, strength
            # the mouse's light stays around the mouse: a new color repaints that part, not the pages
            self.update(self._stage_rect().toAlignedRect() if only_the_light else self.rect())

    def _stage_rect(self):
        if self.stage is None or not self.stage.isVisible():
            return QRectF(self.rect())
        return QRectF(self.stage.mapTo(self, QPoint(0, 0)), QSize(self.stage.width(), self.stage.height()))

    def _pixmap(self):
        s = self._stage_rect()
        dpr = self.devicePixelRatioF()
        key = (self.size(), dpr, self.scene, self.color, self.strength, s.toRect().getRect())
        if key != self._key:
            from PySide6.QtGui import QPixmap
            pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            pix.setDevicePixelRatio(dpr)
            pix.fill(QColor(theme.BG))
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            g = self.strength
            if self.scene == "mouse":  # only the mouse's own light, around it
                p.save()
                p.setClipRect(s)
                _pool(p, QPointF(s.center().x(), s.top() + s.height() * 0.6), s.height() * 0.55, self.color, 0.26 * g)
                p.restore()
            else:  # a faint light from the top
                _pool(p, QPointF(self.width() * 0.55, -40), 460, theme.ACCENT, 0.12)
            # a thin lit edge along the top of the window
            from PySide6.QtGui import QLinearGradient
            edge = QLinearGradient(0, 0, self.width(), 0)
            c = QColor(theme.ACCENT)
            for at, alpha in ((0, 0.0), (0.5, 0.7), (1, 0.0)):
                c.setAlphaF(alpha)
                edge.setColorAt(at, c)
            p.fillRect(QRectF(0, 0, self.width(), 1), edge)
            p.end()
            self._cache, self._key = pix, key
        return self._cache

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.update()

    def paintEvent(self, e):
        QPainter(self).drawPixmap(0, 0, self._pixmap())


class Toast(QWidget):
    """A short note at the bottom of the window, with Undo when there's something to undo."""

    def __init__(self, parent):
        super().__init__(parent)
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 8, 0)
        row.setSpacing(12)
        self.icon = QLabel()
        self.icon.setPixmap(theme.icon("trash", color=theme.MUTED, size=16).pixmap(16, 16))
        row.addWidget(self.icon)
        self.label = QLabel()
        row.addWidget(self.label)
        self.undo = QPushButton(QCoreApplication.translate("Chrome", "Undo"))
        self.undo.setObjectName("UndoButton")
        self.undo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo.clicked.connect(self._undo)
        row.addWidget(self.undo)
        self.setFixedHeight(44)
        self._action = None
        self._timer = QTimer(self, singleShot=True, interval=6000, timeout=self.hide)
        self.hide()

    def show_message(self, text, undo=None):
        self.label.setText(text)
        self._action = undo
        self.undo.setVisible(undo is not None)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self._timer.start()

    def place(self):
        parent = self.parentWidget()
        self.adjustSize()
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 28)

    def _undo(self):
        action, self._action = self._action, None
        self.hide()
        if action is not None:
            action()


class ScrollHint(QWidget):
    """Over a scroll area's scrollbar: when part of the page is out of sight, pills light up one
    after another along the bar, from the handle toward it, a few times. It stops as soon as the
    page is scrolled, and comes back when the page is opened again or stops fitting again. Once
    scrolling stops at the bottom it points up to what's above, and at the top down to what's
    below (once each time it gets there)."""

    SWEEPS = 3
    SWEEP_MS = 900
    GAP_MS = 250
    PILL, STEP = 8, 14  # px tall, px from one to the next
    TRAIL = 3  # pills lit behind the brightest
    MIN_HIDDEN = 24  # px out of sight before it's worth a hint
    SETTLE_MS = 600  # scrolling has stopped

    def __init__(self, area):
        bar = area.verticalScrollBar()
        super().__init__(bar)
        self.area, self.bar = area, bar
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.direction = None  # "down" or "up" while it runs
        self._hinted = None  # the direction already hinted since the page was shown
        self._seen = False  # scrolled since then: the reader knows
        self._clock = QElapsedTimer()
        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._tick)
        self._check_soon = QTimer(self, singleShot=True, interval=350)  # once the layout settles
        self._check_soon.timeout.connect(self.check)
        self._end = None  # "top" or "bottom": the end it last pointed away from
        self._settle = QTimer(self, singleShot=True, interval=self.SETTLE_MS)
        self._settle.timeout.connect(self._at_end)
        bar.rangeChanged.connect(self._range_changed)  # the page or the window changed size
        bar.valueChanged.connect(self._scrolled)
        self.hide()

    def page_shown(self):
        """The page came into view (the window calls this): hint again if it doesn't fit."""
        self._hinted, self._seen, self._end = None, False, None
        self._check_soon.start()

    def _range_changed(self, *_):
        self._check_soon.start()

    def hidden_direction(self):
        """Where the rest of the page is: "down", "up" or None (it all fits)."""
        bar = self.bar
        if not self.area.isVisible() or bar.maximum() - bar.minimum() < self.MIN_HIDDEN:
            return None
        if bar.maximum() - bar.value() >= self.MIN_HIDDEN:
            return "down"
        if bar.value() - bar.minimum() >= self.MIN_HIDDEN:
            return "up"
        return None

    def check(self):
        direction = self.hidden_direction()
        if direction is None:  # it fits: hint again if it stops fitting
            self.stop()
            self._hinted, self._seen = None, False
            return
        if self._seen or direction == self._hinted:
            return
        self._hinted = direction
        self._end = self._which_end()  # pointing away from an end already: no second hint for it
        self.start(direction)

    def _which_end(self):
        bar = self.bar
        if bar.maximum() - bar.minimum() < self.MIN_HIDDEN:
            return None
        if bar.value() >= bar.maximum() - 1:
            return "bottom"
        if bar.value() <= bar.minimum() + 1:
            return "top"
        return None

    def _at_end(self):
        """Scrolling stopped: at the bottom it points up to what's above, at the top down."""
        end = self._which_end() if self.area.isVisible() else None
        if end != self._end:
            self._end = end
            if end is not None:
                self.start("up" if end == "bottom" else "down")

    def start(self, direction):
        self.direction = direction
        self.setGeometry(self.bar.rect())
        self.raise_()
        self.show()
        self._clock.start()
        self._timer.start()
        self.update()

    def stop(self):
        self._timer.stop()
        self.direction = None
        self.hide()

    def _scrolled(self, _value):
        if self.direction is not None or self.hidden_direction() is not None:
            self._seen = True
        self.stop()
        self._settle.start()  # then, at an end: which way the rest is

    def _tick(self):
        if self._clock.elapsed() >= self.SWEEPS * (self.SWEEP_MS + self.GAP_MS) or not self.area.isVisible():
            self.stop()
        else:
            self.setGeometry(self.bar.rect())  # following the bar as the window is resized
            self.update()

    def _handle(self):
        """Top and bottom of the scrollbar's handle, as Qt places it."""
        bar, track = self.bar, self.height()
        span = bar.maximum() - bar.minimum()
        length = max(24, round(track * bar.pageStep() / max(1, span + bar.pageStep())))
        top = (track - length) * (bar.value() - bar.minimum()) / max(1, span)
        return top, top + length

    def pills(self):
        """(top, alpha) of each pill lit right now."""
        if self.direction is None:
            return []
        cycle = self.SWEEP_MS + self.GAP_MS
        phase = (self._clock.elapsed() % cycle) / self.SWEEP_MS
        if phase > 1:
            return []  # the pause between sweeps
        top, bottom = self._handle()
        down = self.direction == "down"
        start, end = (bottom + 4, self.height() - 2) if down else (top - 4, 2)
        if abs(end - start) < 2 * self.STEP:  # the handle is almost at the end: the whole bar
            start, end = (2, self.height() - 2) if down else (self.height() - 2, 2)
        count = max(2, int(abs(end - start) // self.STEP))
        head = phase * (count + self.TRAIL)
        lit = []
        for i in range(count):
            behind = head - i
            if 0 <= behind < self.TRAIL:
                y = start + i * self.STEP if down else start - i * self.STEP - self.PILL
                lit.append((y, 1 - behind / self.TRAIL))
        return lit

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for y, alpha in self.pills():
            color = QColor(theme.ACCENT)
            color.setAlphaF(alpha)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(0.5, y, self.width() - 1, self.PILL), 3, 3)
