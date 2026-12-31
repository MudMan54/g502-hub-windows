"""The version and build day: after the mouse's name, on the About page, in bug reports."""

import datetime
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QLocale  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from g502hub import __version__, buildinfo  # noqa: E402
from g502hub.gui import chrome, labels, system  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DAY = datetime.date(2026, 12, 28)


@pytest.fixture
def english():
    QApplication.instance() or QApplication([])
    before = QLocale()
    QLocale.setDefault(QLocale("en_US"))
    yield
    QLocale.setDefault(before)


def test_the_source_copy_has_a_day_and_the_exe_reads_its_build_day(monkeypatch):
    assert buildinfo.date() == datetime.date.fromisoformat(buildinfo.DATE)
    monkeypatch.setitem(sys.modules, "g502hub._built", types.SimpleNamespace(DATE="2027-01-05"))
    assert buildinfo.date() == datetime.date.fromisoformat(buildinfo.DATE)  # from the source: not the EXE's
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    import g502hub
    monkeypatch.setattr(g502hub, "_built", sys.modules["g502hub._built"], raising=False)
    assert buildinfo.date() == datetime.date(2027, 1, 5)
    sys.modules["g502hub._built"].DATE = "not a day"
    assert buildinfo.date() == datetime.date.fromisoformat(buildinfo.DATE)


def test_building_the_exe_writes_the_day_into_it():
    spec = (ROOT / "packaging/windows/G502Hub.spec").read_text(encoding="utf-8")
    assert 'g502hub/_built.py' in spec and "datetime.date.today().isoformat()" in spec
    assert '"g502hub._built"' in spec  # carried by the EXE
    assert spec.index("_built.py") < spec.index("collect_submodules(")
    assert "g502hub/_built.py" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_the_day_reads_as_the_language_writes_it(english):
    assert labels.build_date(DAY) == "Dec 28, 2026"
    assert labels.build_line().startswith(f"v{__version__} · ")
    QLocale.setDefault(QLocale("de_DE"))
    assert labels.build_date(DAY) == "28. Dez. 2026"
    QLocale.setDefault(QLocale("ja_JP"))
    assert labels.build_date(DAY) == "2026年12月28日"


def test_the_version_and_day_follow_the_mouse_name_once_its_found(english):
    chip = chrome.DeviceChip()
    chip.set_build(f"v{__version__} · Dec 28, 2026")
    chip.show_mouse("No mouse", "Looking for your mouse…", "cable", "none")
    without = chip.sizeHint().width()
    chip.show_mouse("No mouse", "Looking for your mouse…", "cable", "none")
    assert not chip._build_shown()  # not before a mouse is found
    chip.show_mouse("G502 X PLUS", "LIGHTSPEED", "receiver", "ok")
    assert chip._build_shown()
    shown = chip.sizeHint().width()
    chip.set_build("")
    assert shown > chip.sizeHint().width() and without > 0
    chip.set_build(f"v{__version__} · Dec 28, 2026")
    chip.resize(chip.sizeHint())
    chip.grab()  # paints with it
    chip.resize(140, 48)
    chip.grab()  # too narrow: the name keeps its room, the version waits


def test_about_and_bug_reports_have_the_build_day(english):
    from g502hub.gui.updates import Updates
    from g502hub.gui.pages.about import AboutPage
    page = AboutPage(MagicMock(), MagicMock(), MagicMock(), Updates())
    texts = [w.text() for w in page.center.widget().findChildren(QLabel)]
    day = labels.build_date().upper()
    assert f"VERSION {__version__} · BUILT {day}" in texts
    assert ("G502 Hub", f"{__version__}, built {labels.build_date()}") in page._facts()
    assert f"G502 Hub {__version__} (Windows), built {buildinfo.date().isoformat()}" in system.session_info()
