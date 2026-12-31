"""Python's garbage collection runs on the window's thread only (gui/collector.py)."""

import gc

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import collector  # noqa: E402


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_automatic_collection_is_off_while_it_runs(app):
    was = gc.isenabled()
    c = collector.MainThreadCollector()
    try:
        assert not gc.isenabled() and c._timer.isActive()
    finally:
        c.stop()
        assert gc.isenabled()
        if not was:
            gc.disable()


@pytest.mark.parametrize("counts, generation", [
    ((5, 0, 0), None),  # nothing due yet
    ((800, 3, 0), 0),
    ((800, 11, 2), 1),
    ((800, 11, 11), 2),
])
def test_it_collects_what_python_would(app, monkeypatch, counts, generation):
    collected = []
    monkeypatch.setattr(collector.gc, "get_count", lambda: counts)
    monkeypatch.setattr(collector.gc, "collect", lambda g=2: collected.append(g))
    c = collector.MainThreadCollector()
    c.thresholds = (700, 10, 10)
    c._timer.stop()
    c.check()
    assert collected == ([] if generation is None else [generation])
    c.stop()
    gc.disable()  # as the test run has it


def test_the_app_starts_it():
    import inspect
    from g502hub.gui import app as app_mod
    source = inspect.getsource(app_mod.main)
    assert source.index("MainThreadCollector(app)") < source.index("MainWindow(")
