"""Inter comes with the app, so Windows draws the same letters as the screenshots."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtGui import QFont, QFontDatabase, QFontInfo  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import theme  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_every_weight_the_app_uses_ships_with_its_licence():
    names = {p.name for p in theme.FONTS_DIR.iterdir()}
    for weight in ("Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold"):
        assert f"Inter-{weight}.ttf" in names
    assert "SIL Open Font License" in (theme.FONTS_DIR / "LICENSE.txt").read_text(encoding="utf-8")


def test_the_app_draws_in_inter(app):
    theme.load_fonts()
    assert "Inter" in QFontDatabase.families()
    for weight in (QFont.Weight.Light, QFont.Weight.Normal, QFont.Weight.Bold):
        assert QFontInfo(theme.font(13, weight)).family() == "Inter"


def test_loading_twice_adds_nothing(app):
    theme.load_fonts()
    before = len(QFontDatabase.families())
    theme.load_fonts()
    assert len(QFontDatabase.families()) == before
