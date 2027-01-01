"""Shared test setup: settings, backups, photos, saved profiles and rules go to a throwaway
folder, never the user's."""

import gc
import os
import sys
import tempfile

import pytest

_HOME = tempfile.mkdtemp(prefix="g502hub-tests-")
os.environ["APPDATA"] = os.path.join(_HOME, "Roaming")
os.environ["LOCALAPPDATA"] = os.path.join(_HOME, "Local")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _isolated_profiles(monkeypatch, tmp_path):
    """Each test gets its own profiles folder. Most tests were written for the mouse's own
    profiles, so they start with ON-BOARD memory on; tests of the PC profiles turn it off."""
    from g502hub import macrostore, pcprofiles, rulestore, winplat
    monkeypatch.setattr(pcprofiles, "folder", lambda: tmp_path / "pc-profiles")
    monkeypatch.setattr(rulestore, "folder", lambda: tmp_path / "pc-profiles" / "rules")
    monkeypatch.setattr(macrostore, "folder", lambda: tmp_path / "pc-profiles" / "macros")
    monkeypatch.setattr(macrostore, "_cache", {})
    monkeypatch.setattr(winplat, "scripts_dir", lambda: tmp_path / "pc-profiles" / "scripts")
    from g502hub import winplat  # Windows' double-click time stays as the user set it
    monkeypatch.setattr(winplat, "_double_click_live", False)
    monkeypatch.setattr(winplat, "_double_click_here", winplat.DOUBLE_CLICK_DEFAULT_MS)
    try:
        from g502hub.gui import appicons, state
    except ImportError:
        return
    monkeypatch.setattr(state, "ONBOARD_DEFAULT", True)
    monkeypatch.setattr(appicons, "folder", lambda: tmp_path / "icons")  # programs' icons: each test its own
    appicons.forget_all()


# As in the app (gui/collector.py): Python's garbage collection only on the main thread, between tests,
# never on the simulated mice's reader threads, where freeing a Qt object leaves its timers behind.
gc.disable()


def pytest_runtest_teardown(item, nextitem):
    gc.collect()


# The whole-window tests leave their windows open (deleting the app's window mid-run leaves one of its
# timers to fire later on a deleted object). Once the run is over, Python freeing those Qt objects in no
# particular order can crash after every test has passed, so the run ends here, with its own result.
_run_result = None


def pytest_sessionfinish(session, exitstatus):
    global _run_result
    _run_result = int(exitstatus)


def pytest_unconfigure(config):
    if _run_result is not None:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(_run_result)
