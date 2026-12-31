"""SENSITIVITY page: DPI levels, the default and DPI shift levels, report rate, and Windows' double-click speed."""

import copy
from math import log
from time import monotonic

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget

from ... import winplat
from ...device import dpi_range_summary, snap_dpi, step_dpi
from .. import pcactions, theme
from ..chrome import Flip, Menu, caps, dot, glow, text_width
from ..widgets import LinkButton, SegmentBar, Tag, page_heading, section
from . import Page

TICKS = [100, 400, 800, 1600, 3200, 6400, 12800, 25600]
SHIFT_RED = "#ff5a5f"
TICK_GAP = 50  # px between the track's labels
MARKER_GAP = 21  # px between level markers (18 px wide), so close levels never cover each other


def dpi_label(dpi):
    """100, 1600, 25.6k, 44k: the track's labels."""
    if dpi < 10000:
        return str(dpi)
    k = dpi / 1000
    return f"{k:.0f}k" if k == int(k) else f"{k:.1f}k"


class DpiNow(Flip, QWidget):
    """The one big thing on the page: the DPI the mouse is at, and which level that is."""

    def __init__(self):
        super().__init__()
        self.dpi, self.level, self.total, self.default = 0, 0, 0, False
        self.setFixedHeight(104)

    def show_dpi(self, dpi, level, total, default):
        self.dpi, self.level, self.total, self.default = dpi, level, total, default
        self.update()

    def sizeHint(self):
        return QSize(300, 104)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        number = theme.font(72, QFont.Weight.Light)
        number.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -3)
        p.setFont(number)
        p.setPen(QColor(theme.TEXT))
        text = str(self.dpi)
        nw = text_width(number, text)
        p.drawText(self.fr(-4, 0, nw + 8, 76), self.lead(Qt.AlignmentFlag.AlignBottom), text)
        unit = caps(13, QFont.Weight.Bold, 2)
        p.setFont(unit)
        p.setPen(QColor(theme.ACCENT))
        p.drawText(self.fr(nw + 10, 0, 60, 66), self.lead(Qt.AlignmentFlag.AlignBottom), "DPI")
        dot(p, self.fp(4, 94), 7, theme.ACCENT)
        p.setFont(theme.font(13, QFont.Weight.Medium))
        p.setPen(QColor(theme.MUTED))
        line = (self.tr("Level {level} of {total} · default") if self.default
                else self.tr("Level {level} of {total}")).format(level=self.level, total=self.total)
        p.drawText(self.fr(15, 84, self.width() - 15, 20), self.lead(), line)



MEASURE_COUNT = 3  # double-clicks measured before the speed is set
MEASURE_ROOM = 1.3  # the speed set leaves this much room over the slowest of them
PAIR_MAX_MS = 1000  # a second click later than this starts a new double-click instead
BOUNCE_MS = 30  # two presses closer than this are one click read twice
MEASURE_IDLE_MS = 10000  # no clicks for this long while measuring: it stops


def suited_speed(slowest, steps=winplat.DOUBLE_CLICK_STEPS):
    """The quickest of Windows' steps that still takes the slowest double-click measured, with room."""
    need = slowest * MEASURE_ROOM
    fits = [ms for ms in steps if ms >= need]
    return min(fits) if fits else max(steps)


class DoubleClickSpeed(Flip, QWidget):
    """Windows' double-click speed, beside the DPI: the time now, a row of steps from slow to fast
    with Windows' default (500 ms) ringed and starred. Clicking the number measures yours: three
    double-clicks at your own pace, and the step that suits them is set."""

    committed = Signal(int)  # ms, once a step is chosen
    measured = Signal(int, int, int)  # the speed it came to, and the quickest and slowest double-click (ms)
    WIDTH = 122
    FLASH_MS = 1500

    def __init__(self):
        super().__init__()
        self.steps = winplat.DOUBLE_CLICK_STEPS
        self.default = winplat.DOUBLE_CLICK_DEFAULT_MS
        self.ms = self.default
        self._preview = None  # the step under the pointer while dragging
        self.measuring = False
        self.gaps = []  # ms between the two clicks of each double-click measured so far
        self._open = None  # when the first click of a double-click being measured came
        self._last = None  # when the last click came (a bounce right after it isn't a click)
        self._started_by_click = False  # the next event may be that click's own second half
        self.flashing = False
        self.keyboard_focus = False
        self._flash = QTimer(self, singleShot=True, interval=self.FLASH_MS)
        self._flash.timeout.connect(self._flash_over)
        self._idle = QTimer(self, singleShot=True, interval=MEASURE_IDLE_MS)
        self._idle.timeout.connect(self.stop_measuring)
        self.setFixedSize(self.WIDTH, 104)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)  # the number and the steps both take a click
        self.setToolTip(self.tr("How quickly two clicks must follow each other to count as a double-click. "
                                "A Windows setting, for every mouse and program; Windows' own default is "
                                "starred.\nClick the number to measure yours: double-click here three times "
                                "at your usual pace, and the speed that suits you is set, with room to "
                                "spare. Esc stops."))

    def set_ms(self, ms):
        self.ms = int(ms)
        self.update()

    def shown(self):
        return self._preview if self._preview is not None else self.ms

    # ---- geometry: the number at the top, the steps along the bottom
    def _track(self):
        return QRectF(6, 78, self.width() - 12, 2)

    def _x(self, i):
        r = self._track()
        return r.left() + r.width() * i / (len(self.steps) - 1)

    def _nearest(self, x):
        """The step nearest x (x as painted, so mirrored in right-to-left languages)."""
        if self.rtl():
            x = self.width() - x
        return min(range(len(self.steps)), key=lambda i: abs(self._x(i) - x))

    def _index(self, ms):
        return min(range(len(self.steps)), key=lambda i: abs(self.steps[i] - ms))

    def _on_track(self, pos):
        return pos.y() >= 60

    # ---- painting
    def paintEvent(self, _):
        if self.measuring:
            return self._paint_measuring()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ms = self.shown()
        caption = caps(10, QFont.Weight.Bold, 1.2)
        p.setFont(caption)
        p.setPen(QColor(theme.MUTED))
        title = QFontMetrics(caption).elidedText(self.tr("Double-click"), Qt.TextElideMode.ElideRight,
                                                 self.width())
        p.drawText(self.fr(0, 2, self.width(), 16), self.lead(), title)
        number = theme.font(30, QFont.Weight.Light)
        p.setFont(number)
        p.setPen(QColor(theme.OK if self.flashing else theme.TEXT))
        text = str(ms)
        nw = text_width(number, text)
        p.drawText(self.fr(-1, 14, nw + 4, 44), self.lead(Qt.AlignmentFlag.AlignBottom), text)
        p.setFont(caps(10, QFont.Weight.Bold, 1.5))
        p.setPen(QColor(theme.OK if self.flashing else theme.ACCENT))
        p.drawText(self.fr(nw + 6, 14, 40, 40), self.lead(Qt.AlignmentFlag.AlignBottom), "ms")
        r = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(self.fr(r.left(), r.top(), r.width(), r.height()), 1, 1)
        chosen, default = self._index(ms), self._index(self.default)
        y = r.center().y()
        # Windows' default: a star over its step and a ring around it, chosen or not
        star = theme.icon("star", theme.ACCENT, theme.ACCENT, 12).pixmap(12, 12)
        sp = self.fp(self._x(default), 0)
        p.drawPixmap(QPointF(sp.x() - 6, 60), star)
        for i in range(len(self.steps)):
            c = self.fp(self._x(i), y)
            if i == chosen:
                dot(p, c, 10, theme.ACCENT)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.FAINT if i != default else theme.ACCENT_DIM))
                p.drawEllipse(c, 3, 3)
            if i == default:
                p.setPen(QPen(QColor(theme.ACCENT), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 7.5, 7.5)
        small = theme.font(10, QFont.Weight.Medium)
        p.setFont(small)
        p.setPen(QColor(theme.FAINT))
        half = self.width() / 2 - 2
        fm = QFontMetrics(small)
        p.drawText(self.fr(0, 88, half, 16), self.lead(),
                   fm.elidedText(self.tr("Slow"), Qt.TextElideMode.ElideRight, int(half)))
        p.drawText(self.fr(self.width() - half, 88, half, 16), self.trail(),
                   fm.elidedText(self.tr("Fast"), Qt.TextElideMode.ElideRight, int(half)))
        self._paint_focus(p)

    def _paint_focus(self, p):
        if self.hasFocus() and self.keyboard_focus:
            p.setPen(QPen(QColor(theme.ACCENT_DIM), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)

    def _paint_measuring(self):
        """Measuring: the last double-click's time in green, a dot for each of the three, and how
        many are still to come."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        caption = caps(10, QFont.Weight.Bold, 1.2)
        p.setFont(caption)
        p.setPen(QColor(theme.ACCENT))
        title = QFontMetrics(caption).elidedText(self.tr("Measuring"), Qt.TextElideMode.ElideRight, self.width())
        p.drawText(self.fr(0, 2, self.width(), 16), self.lead(), title)
        number = theme.font(30, QFont.Weight.Light)
        p.setFont(number)
        if self.gaps:
            text = str(self.gaps[-1])
            p.setPen(QColor(theme.OK))
            nw = text_width(number, text)
            p.drawText(self.fr(-1, 14, nw + 4, 44), self.lead(Qt.AlignmentFlag.AlignBottom), text)
            p.setFont(caps(10, QFont.Weight.Bold, 1.5))
            p.drawText(self.fr(nw + 6, 14, 40, 40), self.lead(Qt.AlignmentFlag.AlignBottom), "ms")
        else:
            p.setPen(QColor(theme.FAINT))
            p.drawText(self.fr(-1, 14, 60, 44), self.lead(Qt.AlignmentFlag.AlignBottom), "–")
        y = self._track().center().y()
        for i in range(MEASURE_COUNT):
            c = self.fp(self.width() / 2 + (i - (MEASURE_COUNT - 1) / 2) * 20, y)
            if i < len(self.gaps):
                dot(p, c, 10, theme.ACCENT)
            else:
                p.setPen(QPen(QColor(theme.ACCENT if i == len(self.gaps) else theme.FAINT), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 4.5, 4.5)
        small = theme.font(10, QFont.Weight.Medium)
        p.setFont(small)
        p.setPen(QColor(theme.MUTED))
        left = self.tr("Double-click ×{n}").format(n=MEASURE_COUNT - len(self.gaps))
        p.drawText(QRectF(0, 88, self.width(), 16), Qt.AlignmentFlag.AlignCenter,
                   QFontMetrics(small).elidedText(left, Qt.TextElideMode.ElideRight, self.width()))
        self._paint_focus(p)

    # ---- the mouse: click or drag along the steps; click the number to measure your double-click
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        if self.measuring:
            return self._measure_press(e.type() == QEvent.Type.MouseButtonDblClick)
        pos = e.position()
        if self._on_track(pos):
            self._preview = self.steps[self._nearest(pos.x())]
            self.update()
            return
        self.start_measuring(by_click=True)

    def mouseMoveEvent(self, e):
        if self._preview is not None:
            self._preview = self.steps[self._nearest(e.position().x())]
            self.update()

    # ---- measuring: three double-clicks at your own pace
    def start_measuring(self, by_click=False):
        self.measuring, self.gaps, self._open, self._last = True, [], None, None
        self._started_by_click = by_click
        self.flashing = False
        self._flash.stop()
        self._idle.start()
        self.update()

    def stop_measuring(self):
        """Esc, the page left, ten seconds without a click: back as it was, nothing set."""
        if self.measuring:
            self.measuring, self._open = False, None
            self._idle.stop()
            self.update()

    def _measure_press(self, second_half):
        if self._started_by_click:
            self._started_by_click = False
            if second_half:  # the click that started it was a double-click: its second half isn't one to measure
                return
        now = monotonic()
        if self._last is not None and (now - self._last) * 1000 < BOUNCE_MS:
            return  # one click read twice
        self._last = now
        self._idle.start()
        if self._open is not None:
            gap = (now - self._open) * 1000
            if gap <= PAIR_MAX_MS:
                self._open = None
                self.gaps.append(round(gap))
                if len(self.gaps) >= MEASURE_COUNT:
                    self._measured()
                else:
                    self.update()
                return
        self._open = now  # the first click of a double-click (or one too slow to be one: start again)

    def _measured(self):
        quickest, slowest = min(self.gaps), max(self.gaps)
        ms = suited_speed(slowest, self.steps)
        self.measuring = False
        self._idle.stop()
        self._choose(ms)
        self.flashing = True  # the speed set, in green for a moment
        self._flash.start()
        self.update()
        self.measured.emit(ms, quickest, slowest)

    def mouseReleaseEvent(self, e):
        if self._preview is None:
            return super().mouseReleaseEvent(e)
        ms, self._preview = self._preview, None
        self._choose(ms)

    def keyPressEvent(self, e):
        if self.measuring and e.key() == Qt.Key.Key_Escape:
            self.stop_measuring()  # only the measuring: the page's edits stay
            e.accept()
            return
        if not self.measuring and e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.start_measuring()
            return
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        if step is None:
            return super().keyPressEvent(e)
        self.stop_measuring()
        if self.rtl():
            step = -step
        i = min(max(self._index(self.ms) + step, 0), len(self.steps) - 1)
        self._choose(self.steps[i])

    def _choose(self, ms):
        changed = ms != self.ms
        self.ms = ms
        self.update()
        if changed:
            self.committed.emit(ms)

    def _flash_over(self):
        self.flashing = False
        self.update()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        # the outline only when reached from the keyboard, not after every click
        self.keyboard_focus = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                                             Qt.FocusReason.ShortcutFocusReason)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.keyboard_focus = False
        self.stop_measuring()
        self.update()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.stop_measuring()

class DpiTrack(QWidget):
    """Log-scale track with one draggable marker per DPI level."""

    dragging = Signal(int, int)  # level slot, dpi
    committed = Signal(int, int)
    add = Signal(int)  # dpi

    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        self.ranges = [(100, 25600, 50)]
        self.lo, self.hi, self.step = 100, 25600, 50
        self.levels = []  # [(slot, dpi)]
        self.default = self.shift = self.active = None
        self._drag = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.tr("Drag a level to change it. Click the track to add a level there."))

    def set_ranges(self, ranges):
        self.ranges = list(ranges)
        self.lo, self.hi, self.step = dpi_range_summary(self.ranges)

    def _x(self, dpi):
        r = self._track()
        if self.hi <= self.lo:
            return r.left()
        clamped = min(max(dpi, self.lo), self.hi)
        return r.left() + r.width() * log(clamped / self.lo) / log(self.hi / self.lo)

    def _dpi(self, x):
        r = self._track()
        frac = min(max((x - r.left()) / r.width(), 0), 1) if r.width() > 0 else 0
        dpi = self.lo * (self.hi / self.lo) ** frac if self.hi > self.lo else self.lo
        return snap_dpi(dpi, self.ranges)

    def _ticks(self):
        ticks = [self.lo]
        for t in TICKS:
            if self.lo < t < self.hi and self._x(t) - self._x(ticks[-1]) >= TICK_GAP:
                ticks.append(t)
        if self.hi > self.lo:
            if len(ticks) > 1 and self._x(self.hi) - self._x(ticks[-1]) < TICK_GAP:
                ticks.pop()
            ticks.append(self.hi)
        return ticks

    def _track(self):
        return QRectF(9, 13, self.width() - 18, 2)

    def _positions(self):
        """{slot: x} of each level's marker: at its DPI, nudged apart where levels sit close together."""
        r = self._track()
        clusters = []  # [sum of the levels' x, [slots]], left to right
        for x, slot in sorted((self._x(dpi), slot) for slot, dpi in self.levels):
            clusters.append([x, [slot]])
            while len(clusters) > 1:
                (a_sum, a), (b_sum, b) = clusters[-2], clusters[-1]
                a_right = a_sum / len(a) + (len(a) - 1) * MARKER_GAP / 2
                b_left = b_sum / len(b) - (len(b) - 1) * MARKER_GAP / 2
                if b_left - a_right >= MARKER_GAP:
                    break
                clusters[-2:] = [[a_sum + b_sum, a + b]]
        out = {}
        for total, slots in clusters:
            span = (len(slots) - 1) * MARKER_GAP
            start = min(max(total / len(slots) - span / 2, r.left()), r.right() - span)
            for i, slot in enumerate(slots):
                out[slot] = start + i * MARKER_GAP
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(r, 1, 1)
        active = dict(self.levels).get(self.active)
        if active is not None:
            fill = QRectF(r.left() - 9, r.top(), self._x(active) - r.left() + 9, r.height())
            g = QLinearGradient(fill.topLeft(), fill.topRight())
            g.setColorAt(0, QColor(theme.ACCENT).darker(220))
            g.setColorAt(1, QColor(theme.ACCENT))
            glow(p, QPointF(self._x(active), r.center().y()), 10, theme.ACCENT, 0.25)
            p.setBrush(g)
            p.drawRoundedRect(fill, 1, 1)
        f = theme.font(11, QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(theme.FAINT))
        ticks = self._ticks()
        for t in ticks:
            x = self._x(t)
            label = dpi_label(t)
            if t == ticks[0]:
                rect, align = QRectF(r.left() - 9, 30, 60, 16), Qt.AlignmentFlag.AlignLeft
            elif t == ticks[-1]:
                rect, align = QRectF(r.right() + 9 - 60, 30, 60, 16), Qt.AlignmentFlag.AlignRight
            else:
                rect, align = QRectF(x - 30, 30, 60, 16), Qt.AlignmentFlag.AlignHCenter
            p.drawText(rect, align | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter, label)
        spots = self._positions()
        for slot, dpi in self.levels:
            c = QPointF(spots[slot], r.center().y())
            if slot == self.active:
                glow(p, c, 18, theme.ACCENT, 0.55)
                p.setPen(QPen(QColor("#ffffff"), 2))
                p.setBrush(QColor(theme.ACCENT))
                p.drawEllipse(c, 8, 8)
            else:
                p.setPen(QPen(QColor(SHIFT_RED if slot == self.shift else "#5b6273"), 1.5))
                p.setBrush(QColor(theme.BG))
                p.drawEllipse(c, 5.25, 5.25)

    def mousePressEvent(self, e):
        x = e.position().x()
        near = [(abs(spot - x), slot) for slot, spot in self._positions().items()]
        if near and min(near)[0] < 14:
            self._drag = min(near)[1]
        elif len(self.levels) < 5 and abs(e.position().y() - self._track().center().y()) < 16:
            self.add.emit(self._dpi(x))

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            dpi = self._dpi(e.position().x())
            self.levels = [(s, dpi if s == self._drag else d) for s, d in self.levels]
            self.update()
            self.dragging.emit(self._drag, dpi)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            slot, self._drag = self._drag, None
            self.committed.emit(slot, dict(self.levels)[slot])


class DpiSpinBox(QSpinBox):
    """QSpinBox that steps cleanly across piecewise DPI ranges (0x2201 and 0x2202)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ranges = [(100, 25600, 50)]

    def set_ranges(self, ranges):
        self.ranges = list(ranges)
        lo, hi, step = dpi_range_summary(self.ranges)
        self.setRange(lo, hi)
        self.setSingleStep(step)

    def stepBy(self, steps):
        self.setValue(step_dpi(self.value(), steps, self.ranges))


TAGS_ROOM = 178  # what a level's row leaves for its tags: 376 px less the number, a 5-digit DPI and ⋯


class LevelRow(QFrame):
    """One DPI level: its number, its DPI (type over it), its tags, and a ⋯ menu for the rest."""

    changed = Signal(int, int)
    make_default = Signal(int)
    make_shift = Signal(int)
    remove = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("LevelRow")
        self.setFixedHeight(44)
        self.slot = 0
        self.is_default = self.is_shift = False
        self.removable = True
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 8, 0)
        row.setSpacing(8)
        self.name = QLabel()  # the level's number
        self.name.setFixedWidth(12)
        row.addWidget(self.name)
        self.spin = DpiSpinBox()
        self.spin.setObjectName("LevelDpi")
        self.spin.setKeyboardTracking(False)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setFixedWidth(72)
        self.spin.valueChanged.connect(self._on_value)
        row.addWidget(self.spin)
        unit = QLabel("DPI")
        unit.setObjectName("Faint")
        row.addWidget(unit)
        row.addStretch()
        self.shift_tag = Tag(self.tr("DPI shift"), SHIFT_RED, "sensitivity", "#ff8a8e")
        row.addWidget(self.shift_tag)
        self.default_tag = Tag(self.tr("Default"), theme.ACCENT, "star")
        row.addWidget(self.default_tag)
        self.more = QToolButton()
        self.more.setObjectName("More")
        self.more.setText("···")
        self.more.setFixedSize(30, 30)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setToolTip(self.tr("More for this level"))
        self.more.clicked.connect(self._menu)
        row.addWidget(self.more)

    def _menu(self):
        menu = Menu(self)
        menu.row(self.tr("Make it the default level"), lambda: self.make_default.emit(self.slot),
                 icon="star", checked=self.is_default)
        menu.row(self.tr("Use it as the DPI shift level"), lambda: self.make_shift.emit(self.slot),
                 icon="sensitivity", checked=self.is_shift)
        menu.addSeparator()
        menu.row(self.tr("Remove this level"), (lambda: self.remove.emit(self.slot)) if self.removable else None,
                 icon="trash", danger=self.removable)
        menu.adjustSize()
        menu.popup(self.more.mapToGlobal(QPoint(self.more.width() - menu.sizeHint().width(), self.more.height() + 4)))
        self._open_menu = menu

    def _fit(self):
        """As wide as the number it shows, so DPI sits right after it."""
        self.spin.setFixedWidth(text_width(theme.font(15, QFont.Weight.Medium), str(self.spin.value())) + 14)

    def _on_value(self, value):
        snapped = snap_dpi(value, self.spin.ranges)
        if snapped != value:
            self.spin.blockSignals(True)
            self.spin.setValue(snapped)
            self.spin.blockSignals(False)
        self._fit()
        self.changed.emit(self.slot, snapped)

    def show_level(self, n, slot, dpi, rng, is_default, is_shift, active, removable):
        self.slot, self.is_default, self.is_shift, self.removable = slot, is_default, is_shift, removable
        self.name.setText(str(n))
        self.name.setToolTip(self.tr("Level {n}").format(n=n))
        self.name.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {theme.ACCENT if active else theme.FAINT};")
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        ranges = [rng] if (len(rng) == 3 and isinstance(rng[0], int)) else list(rng)
        self.spin.blockSignals(True)
        self.spin.set_ranges(ranges)
        self.spin.setValue(dpi)
        self.spin.blockSignals(False)
        self._fit()
        self.default_tag.setVisible(is_default)
        self.shift_tag.setVisible(is_shift)
        # one level can be both: where the two names don't fit beside it, DPI SHIFT is just its crosshair
        both = self.default_tag.sizeHint().width() + self.shift_tag.full_width()
        self.shift_tag.set_short(is_default and is_shift and both > TAGS_ROOM)


class SensitivityPage(Page):
    icon = "sensitivity"
    mouse_mode = "plain"
    spacing = 28

    @property
    def title(self):
        return self.tr("SENSITIVITY")

    def __init__(self, *args):
        super().__init__(*args)
        # Changes wait in a draft until Save in the top bar: trying values doesn't keep changing the
        # mouse's DPI
        self.pending = []  # edits to the profile, in order
        self.pending_index = None  # the level the mouse should be on once they're applied
        self.pending_slot = None
        self._draft = None
        self.on_pending = None  # set by the window: the top bar's Discard and Save, a dot on the rail
        if hasattr(self.state, "activeChanged"):
            self.state.activeChanged.connect(self._slot_changed)
        title = page_heading(self.layout, self.tr("Sensitivity"),
                             self.tr("G7 and G8 step through your levels. Hold G6 for DPI shift."))
        # Windows Mode: New profile, right after the title
        self.new_profile_btn = QPushButton(self.tr("New profile"))
        self.new_profile_btn.setObjectName("Quiet")
        self.new_profile_btn.setIcon(theme.icon("plus"))
        self.new_profile_btn.setToolTip(self.tr("A new profile on this PC with the mouse's factory settings, "
                                                "loaded to edit"))
        self.new_profile_btn.clicked.connect(lambda: pcactions.new_profile(self.panel.window(), self.state))
        head = title.parentWidget().layout()
        at = head.indexOf(title)
        head.removeWidget(title)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(title)
        row.addWidget(self.new_profile_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        head.insertLayout(at, row)
        for signal in ("onboardChanged", "connectedChanged"):
            if hasattr(self.state, signal):
                getattr(self.state, signal).connect(lambda *_: self._show_new_profile())
        self._show_new_profile()
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.now = DpiNow()
        top.addWidget(self.now, 1)
        self.double_click = DoubleClickSpeed()
        self.double_click.committed.connect(self._set_double_click)
        self.double_click.measured.connect(self._double_click_measured)
        top.addWidget(self.double_click, 0, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(top)
        self.track = DpiTrack()
        self.track.committed.connect(self._set_dpi)
        self.track.add.connect(self._add_at)
        self.layout.addWidget(self.track)

        levels = QWidget()
        col = QVBoxLayout(levels)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        head = QWidget()
        hrow = QHBoxLayout(head)
        hrow.setContentsMargins(0, 0, 0, 0)
        self.levels_heading = QLabel()
        self.levels_heading.setObjectName("Heading")
        hrow.addWidget(self.levels_heading)
        hrow.addStretch()
        self.add_btn = LinkButton(self.tr("+  Add level"))
        self.add_btn.clicked.connect(self._add)
        hrow.addWidget(self.add_btn)
        col.addWidget(head)
        col.addSpacing(6)
        self.rows = []
        for _ in range(5):
            row = LevelRow()
            row.changed.connect(self._set_dpi)
            row.make_default.connect(lambda s: self._edit(lambda p: setattr(p, "default_dpi_index", s)))
            row.make_shift.connect(lambda s: self._edit(lambda p: setattr(p, "shift_dpi_index", s)))
            row.remove.connect(self._remove)
            self.rows.append(row)
            col.addWidget(row)
        col.addSpacing(8)
        self.layout.addWidget(levels)

        rate = QWidget()
        rcol = QVBoxLayout(rate)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.setSpacing(10)
        rcol.addWidget(section(self.tr("Report rate")))
        self.rate = SegmentBar([(8, "125"), (4, "250"), (2, "500"), (1, "1000 Hz")])
        self.rate.changed.connect(lambda ms: self._edit(lambda p: setattr(p, "report_interval_ms", ms)))
        rcol.addWidget(self.rate)
        note = QLabel(self.tr("1000 Hz is the most responsive. Lower rates use slightly less CPU."))
        note.setObjectName("Faint")
        note.setWordWrap(True)
        rcol.addWidget(note)
        self.layout.addWidget(rate)
        self.layout.addStretch()

    # ------------------------------------------------------------ the draft

    def _profile(self):
        """The profile as it will be once applied: the mouse's, with the draft's changes."""
        base = self.state.profile()
        if base is None or not self.pending:
            return base
        if self._draft is None:
            self._draft = copy.deepcopy(base)
            for change in self.pending:
                change(self._draft)
        return self._draft

    def _active_index(self):
        return self.pending_index if self.pending and self.pending_index is not None else self.state.dpi_index

    def _edit(self, change, dpi_index=None):
        if not self.pending:
            self.pending_slot = self.state.active_slot
        self.pending.append(change)
        if dpi_index is not None:
            self.pending_index = dpi_index
        self._draft = None
        self.refresh()
        self._show_pending()

    def apply(self):
        """Save the draft to the mouse: one write, right away."""
        if not self.pending:
            return
        changes, index = list(self.pending), self.pending_index

        def change(p):
            for c in changes:
                c(p)
        self._clear()
        self.state.edit(change, dpi_index=index)
        if callable(getattr(self.state, "flush", None)):
            self.state.flush()
        self.refresh()

    def discard(self):
        self._clear()
        self.refresh()

    def _clear(self):
        self.pending, self.pending_index, self.pending_slot, self._draft = [], None, None, None
        self._show_pending()

    def _show_pending(self):
        if self.on_pending is not None:
            self.on_pending(bool(self.pending))

    def has_draft(self):
        return bool(self.pending)

    def apply_draft(self):
        self.apply()

    def discard_draft(self):
        self.discard()

    def _slot_changed(self):
        """Another profile came up (G9, the picker, a rule): the draft was for the one before."""
        if self.pending and self.state.active_slot != self.pending_slot:
            self._clear()
            self.state.status.emit("info", self.tr("The DPI changes weren't applied: the profile changed."))
            self.refresh()

    def _show_new_profile(self):
        self.new_profile_btn.setVisible(not getattr(self.state, "onboard", True))
        self.new_profile_btn.setEnabled(bool(getattr(self.state, "connected", False)))

    def reset(self):
        self._slot_changed()
        self.double_click.set_ms(winplat.double_click_ms())  # may have changed in Windows' own settings
        self.refresh()

    def _set_double_click(self, ms):
        """A Windows setting, not the profile's: it takes at once, with no Apply."""
        if winplat.set_double_click_ms(ms):
            QGuiApplication.styleHints().setMouseDoubleClickInterval(ms)  # this app follows straight away
        self.double_click.set_ms(winplat.double_click_ms())

    def _double_click_measured(self, ms, quickest, slowest):
        text = self.tr("Double-click speed: {ms} ms, to suit your double-clicks ({quickest}–{slowest} ms)")
        self.state.status.emit("ok", text.format(ms=ms, quickest=quickest, slowest=slowest))

    # ------------------------------------------------------------ edits

    def _set_dpi(self, slot, dpi):
        self._edit(lambda p: p.dpi.__setitem__(slot, dpi))

    def _relevel(self, values):
        """Store levels contiguously, keeping the default, DPI shift and active levels on the same DPI."""
        profile = self._profile()
        remap = {s: i for i, (s, _) in enumerate(values)}
        default = remap.get(profile.default_dpi_index, 0)
        shift = remap.get(profile.shift_dpi_index, 0)

        def change(p):
            p.dpi = [d for _, d in values] + [0] * (5 - len(values))
            p.default_dpi_index, p.shift_dpi_index = default, shift
        self._edit(change, dpi_index=remap.get(self._active_index(), default))

    def _remove(self, slot):
        self._relevel([(s, d) for s, d in self._profile().dpi_levels() if s != slot])

    def _dpi_ranges(self):
        ranges = getattr(self.state, "dpi_ranges", None)
        if isinstance(ranges, (list, tuple)) and ranges and isinstance(ranges[0], (list, tuple)):
            return ranges
        return [self.state.dpi_range]

    def _add(self):
        levels = self._profile().dpi_levels()
        last = levels[-1][1] if levels else 800
        self._relevel(levels + [(10, snap_dpi(last * 2, self._dpi_ranges()))])

    def _add_at(self, dpi):
        levels = self._profile().dpi_levels()
        at = next((i for i, (_, d) in enumerate(levels) if d > dpi), len(levels))
        self._relevel(levels[:at] + [(10, dpi)] + levels[at:])

    def refresh(self):
        profile = self._profile()
        if profile is None:
            return
        active = self._active_index()
        levels = profile.dpi_levels()
        ranges = self._dpi_ranges()
        t = self.track
        t.set_ranges(ranges)
        t.levels = levels
        t.default, t.shift, t.active = profile.default_dpi_index, profile.shift_dpi_index, active
        t.update()
        slots = [s for s, _ in levels]
        if active in slots:
            n = slots.index(active)
            self.now.show_dpi(levels[n][1], n + 1, len(levels), active == profile.default_dpi_index)
        self.levels_heading.setText(self.tr("DPI levels · {count} of 5").format(count=len(levels)).upper())
        for i, row in enumerate(self.rows):
            if i < len(levels):
                slot, dpi = levels[i]
                row.show_level(i + 1, slot, dpi, ranges, slot == profile.default_dpi_index,
                               slot == profile.shift_dpi_index, slot == active, len(levels) > 1)
                row.show()
            else:
                row.hide()
        self.add_btn.setEnabled(len(levels) < 5)
        self.rate.set_value(profile.report_interval_ms)
