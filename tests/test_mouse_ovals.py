"""The Buttons page's mouse: every button has an oval with its name and what it's mapped to,
set out left and right of the mouse with a line to the button."""

import pytest
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QImage

from g502hub import device
from g502hub.gui import mouse_view
from g502hub.gui.photo import PHOTOS


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def view_for(model, monkeypatch):
    monkeypatch.setattr(mouse_view, "load_image",
                        lambda photo=PHOTOS["hero"], *a: QImage(*photo.size, QImage.Format.Format_ARGB32))
    view = mouse_view.MouseView()
    view.resize(900, 760)
    view.set_layout(model.positions, True, model.photo, model.name)
    view.tooltips = {k: f"{label}\nSome long mapping name for {label}" for k, label in view.badges.items()}
    view.set_mode("assign")
    return view


@pytest.mark.parametrize("model", device.ALL_MODELS, ids=lambda m: m.slug)
def test_every_button_has_an_oval_beside_the_mouse_and_none_overlap(app, monkeypatch, model):
    view = view_for(model, monkeypatch)
    ovals = view._oval_layout()
    buttons = {el.key for el in view.elements if el.kind == "button" and el.key in view.badges}
    assert set(ovals) == buttons and len(buttons) >= 9
    width = PHOTOS[model.photo].size[0]
    rects = [rect for rect, _, _ in ovals.values()]
    for rect, _, side in ovals.values():
        assert rect.width() > rect.height()  # an oval, with room for the mapping
        assert rect.right() < 0 if side == "left" else rect.left() > width  # beside the mouse, not on it
        assert view.skin.canvas.contains(rect)  # and inside the picture
    for i, a in enumerate(rects):
        assert not any(a.intersects(b) for b in rects[i + 1:])
    for side in ("left", "right"):
        column = [(rect.center().y(), anchor) for rect, anchor, s in ovals.values() if s == side]
        column.sort(key=lambda c: c[0])
        edge = -mouse_view.OVAL_MARGIN if side == "left" else width + mouse_view.OVAL_MARGIN
        assert mouse_view._crossings(edge, [a for _, a in column], [y for y, _ in column]) == 0


def test_an_oval_shows_what_its_button_does_and_picks_it(app, monkeypatch):
    model = next(m for m in device.ALL_MODELS if m.photo == "x")
    view = view_for(model, monkeypatch)
    view.tooltips[4] = "G4\nBack"
    view.tooltips[5] = "G5\nA macro with a very long name that won't fit in the oval at all"
    ovals = view._oval_layout()
    assert view._action(4) == "BACK"
    assert ovals[5][0].width() > ovals[4][0].width()
    assert ovals[5][0].width() < ovals[4][0].width() + mouse_view.ACTION_MAX  # cut short
    for key in (4, 5, 0, 1):
        rect = ovals[key][0]
        centre = view._transform().map(rect.center()).toPoint()
        assert view._hit(QPoint(centre)) == key
    dot = ovals[4][1]  # the dot on the button, at the end of the line
    beside = view._transform().map(dot + QPointF(mouse_view.DOT_RADIUS - 2, 0)).toPoint()
    assert view._hit(beside) == 4
    view.grab()  # paints every oval, the picked one lit
    view.set_selected({4})
    view.grab()


def test_no_ovals_while_the_lights_are_shown(app, monkeypatch):
    model = next(m for m in device.ALL_MODELS if m.photo == "x")
    view = view_for(model, monkeypatch)
    rect = view._oval_layout()[4][0]
    centre = view._transform().map(rect.center()).toPoint()
    view.set_mode("light")
    assert view._hit(QPoint(centre)) is None
