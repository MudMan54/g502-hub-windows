"""The app's icon: a mouse, the rodent, running on a black tile. While G502 Hub
runs it moves on the taskbar button and in the tray (legs striding, tail waving, ears and nose
twitching), eight frames a stride, ten a second; with "Running mouse icon" off in Settings it
stands still. The EXE's icon (packaging/windows/g502hub.ico) is one still frame of the same
drawing, written by tools/make_icon.py."""

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)  # what Windows asks for (taskbar, tray, Explorer)
LIVE_SIZES = (16, 20, 24, 32, 40, 48, 64)  # enough for the taskbar button and the tray
FRAMES = 8  # one stride
FRAME_MS = 100
STILL = 0.25  # the still frame: mid-stride

FUR, FUR_BELLY, FUR_DARK = "#8a7d72", "#d8cfc4", "#5e544c"
LEG_NEAR, LEG_FAR = "#b3a598", "#8c7f74"  # light enough to see stride on black
PINK, PINK_DARK = "#f5a3b5", "#d9728b"
TILE_TOP, TILE_BOTTOM = "#1a1a1a", "#000000"  # black, a touch lighter at the top


def _leg(p, hip, angle, length, width, paw, color=LEG_NEAR):
    """A leg from the hip, swung by angle (degrees, 0 = straight down), with a pink paw."""
    a = math.radians(angle)
    foot = QPointF(hip.x() + math.sin(a) * length, hip.y() + math.cos(a) * length)
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(hip, foot)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(PINK))
    p.drawEllipse(QPointF(foot.x() + paw * 0.5, foot.y()), paw, paw * 0.6)


def paint_mark(p, size, phase=STILL):
    """The running mouse at `size`, `phase` (0 to 1) of the way through a stride. Drawn on a
    100-unit square; at 24 px and smaller it's drawn closer and bolder, without whiskers."""
    small = size <= 24
    t = phase * 2 * math.pi
    stride = math.sin(t)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 100, size / 100)
    tile = QLinearGradient(0, 0, 0, 100)
    tile.setColorAt(0, QColor(TILE_TOP))
    tile.setColorAt(1, QColor(TILE_BOTTOM))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(tile)
    p.drawRoundedRect(QRectF(0, 0, 100, 100), 22, 22)
    if small:  # closer in: the mouse fills the tile
        p.translate(50, 56)
        p.scale(1.18, 1.18)
        p.translate(-54, -58)
    bob = -abs(stride) * 2.5  # up at each stride
    shadow = QRadialGradient(QPointF(54, 85), 34)  # the floor under it: a faint light on black
    shadow.setColorAt(0, QColor(255, 255, 255, 34))
    shadow.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(shadow)
    p.drawEllipse(QPointF(54, 85), 36 + bob, 5)
    p.translate(0, bob)

    wave = math.sin(t - 1.0) * 6  # the tail, a little behind the legs
    tail = QPainterPath()
    tail.moveTo(20, 64)
    tail.cubicTo(8, 66 + wave * 0.3, 4, 52 - wave, 10, 42 + wave * 0.6)
    tail.cubicTo(14, 34 + wave * 0.5, 8, 28, 3, 31 + wave * 0.4)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(PINK_DARK), 4.6 if small else 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(tail)
    p.setPen(QPen(QColor(PINK), 2.8 if small else 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(tail)

    leg_w = 7 if small else 5.5
    _leg(p, QPointF(34, 72), -stride * 30, 10, leg_w, 3.6, LEG_FAR)  # the far legs, a step behind
    _leg(p, QPointF(66, 66), stride * 30, 9, leg_w, 3.0, LEG_FAR)

    body = QPainterPath()  # one silhouette: round rump, arched back, head to a pointed snout
    body.moveTo(28, 76)
    body.cubicTo(12, 72, 12, 50, 30, 44)
    body.cubicTo(42, 37, 56, 37, 64, 42)
    body.cubicTo(72, 40, 83, 45, 94, 57)
    body.cubicTo(87, 63, 77, 67, 66, 67)
    body.cubicTo(56, 75, 40, 79, 28, 76)
    fur = QLinearGradient(0, 38, 0, 78)
    fur.setColorAt(0, QColor(FUR).darker(108))
    fur.setColorAt(0.55, QColor(FUR).lighter(112))
    fur.setColorAt(1, QColor(FUR_BELLY))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fur)
    p.drawPath(body)
    hip = QRadialGradient(QPointF(33, 60), 16)  # a soft shade over the haunch
    hip.setColorAt(0, QColor(60, 45, 35, 0))
    hip.setColorAt(0.7, QColor(60, 45, 35, 22))
    hip.setColorAt(1, QColor(60, 45, 35, 0))
    p.setBrush(hip)
    p.drawEllipse(QPointF(33, 60), 16, 15)

    flick = math.sin(t * 2) * 1.6  # the ears
    p.setBrush(QColor(FUR_DARK))
    p.drawEllipse(QPointF(63, 36 + flick * 0.3), 7.5, 8.5)
    p.setBrush(QColor(FUR))
    p.drawEllipse(QPointF(71, 35 - flick * 0.2), 10.5, 11)
    p.setBrush(QColor(PINK))
    p.drawEllipse(QPointF(71.5, 35.5 - flick * 0.2), 6.8, 7.4)

    _leg(p, QPointF(36, 74), stride * 34, 10, leg_w, 3.8)  # the near legs
    _leg(p, QPointF(68, 66), -stride * 28, 9, leg_w, 3.2)

    eye = QPointF(80, 50)
    p.setBrush(QColor("#111111"))
    p.drawEllipse(eye, 3.8 if small else 3.1, 3.8 if small else 3.1)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(QPointF(eye.x() + 1.0, eye.y() - 1.1), 1.2, 1.2)
    sniff = math.sin(t * 2) * 0.6
    p.setBrush(QColor(PINK_DARK))
    p.drawEllipse(QPointF(93.5 + sniff, 57), 3.4 if small else 2.7, 2.8 if small else 2.3)
    if not small:  # whiskers, twitching
        p.setPen(QPen(QColor(60, 50, 45, 200), 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        root = QPointF(88, 58)
        for k, base in enumerate((-14, 2, 16)):
            a = math.radians(base + math.sin(t * 2 + k) * 5)
            p.drawLine(root, QPointF(root.x() + math.cos(a) * 11, root.y() + math.sin(a) * 11 - 1))
    p.restore()


def mark_image(size, phase=STILL):
    """One frame of the mouse as an image of size x size (clear outside the tile's round corners)."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    paint_mark(p, size, phase)
    p.end()
    return image


def app_icon(phase=STILL, sizes=ICON_SIZES):
    """The icon at the sizes Windows asks for: still, or one frame of the run."""
    icon = QIcon()
    for size in sizes:
        icon.addPixmap(QPixmap.fromImage(mark_image(size, phase)))
    return icon


class IconAnimator(QObject):
    """Runs the mouse: the window's icon (its taskbar button) and the tray icon, frame by frame,
    while on. The frames are drawn once; each tick only hands Windows the next."""

    def __init__(self, window, tray=None):
        super().__init__(window)
        self.window, self.tray = window, tray
        self.frames = []
        self.frame = 0
        self.still = app_icon()
        self._timer = QTimer(self, interval=FRAME_MS)
        self._timer.timeout.connect(self._next)

    @property
    def running(self):
        return self._timer.isActive()

    def set_running(self, on):
        if on and not self.running:
            if not self.frames:
                self.frames = [app_icon(i / FRAMES, LIVE_SIZES) for i in range(FRAMES)]
            self._timer.start()
        elif not on and self.running:
            self._timer.stop()
            self._show(self.still)

    def _next(self):
        self.frame = (self.frame + 1) % FRAMES
        self._show(self.frames[self.frame])

    def _show(self, icon):
        if self.window.isVisible():  # its taskbar button (a window closed to the tray has none)
            self.window.setWindowIcon(icon)
        if self.tray is not None:
            self.tray.setIcon(icon)
