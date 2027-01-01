"""The update check: versions, how a copy updates, the checker and what Settings shows. No network."""

import io
import json
import time
import urllib.error
import urllib.request
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtWidgets import QApplication

from g502hub import about, settings
from g502hub.gui import updates
from g502hub.gui.app import MainWindow
from g502hub.gui.pages.about import AboutPage
from g502hub.gui.updates import Release, Updates

REAL_FETCH = updates.fetch_latest  # the tests replace it, so nothing reaches the network


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(updates, "fetch_latest", MagicMock(side_effect=AssertionError("no network in tests")))


def wait_for(predicate):
    deadline = time.monotonic() + 2
    while not predicate() and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.005)
    assert predicate()


def test_versions_compare_as_numbers():
    assert updates.parse_version("v0.3.0") == (0, 3, 0)
    assert updates.is_newer("0.10.0", "0.9.9")
    assert updates.is_newer("v1.0.0", "0.3.0")
    assert not updates.is_newer("0.3.0", "0.3.0")
    assert not updates.is_newer("0.2.9", "0.3.0")
    assert not updates.is_newer("garbage", "0.3.0")


def test_fetch_latest_reads_the_release(monkeypatch):
    reply = {"tag_name": "v0.4.0", "html_url": "https://github.com/x/releases/tag/v0.4.0",
             "body": "## New\n\n- **Lighting for the X PLUS.** It works.\n- Faster wake. More text\n\nintro"}
    seen = {}

    def urlopen(req, timeout):
        seen["url"], seen["agent"] = req.full_url, req.get_header("User-agent")
        return io.BytesIO(json.dumps(reply).encode())
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert REAL_FETCH() == Release("0.4.0", reply["html_url"], ("Lighting for the X PLUS.", "Faster wake."))
    assert seen["url"] == "https://api.github.com/repos/MudMan54/g502-hub-windows/releases/latest"  # this version's
    assert "Ahmedxsaad" not in updates.LATEST_URL  # never the original's (Linux) releases
    assert seen["agent"] == f"g502-hub-windows/{about.VERSION}"


def test_no_release_yet_is_nothing_newer(monkeypatch):
    import urllib.error
    import urllib.request

    def missing(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    monkeypatch.setattr(urllib.request, "urlopen", missing)
    assert REAL_FETCH() is None
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: (_ for _ in ()).throw(
        urllib.error.HTTPError(req.full_url, 403, "rate limited", {}, None)))
    try:
        REAL_FETCH()
        raise AssertionError("a 403 is an error")
    except urllib.error.HTTPError:
        pass


def test_install_kind(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").touch()
    assert updates.install_kind(tmp_path) == "source"
    assert updates.install_kind(tmp_path / "elsewhere") == "exe"
    monkeypatch.setattr(updates.sys, "frozen", True, raising=False)
    assert updates.install_kind(tmp_path) == "exe"  # PyInstaller's G502Hub.exe


def test_check_finds_a_newer_release():
    updates.fetch_latest.side_effect = None
    updates.fetch_latest.return_value = Release("99.0.0", "https://example.invalid/release")
    u = Updates()
    u.check()
    wait_for(lambda: not u.checking)
    assert u.available and u.latest.version == "99.0.0" and u.error is None
    assert time.time() - settings.load()["update_checked_at"] < 5


def test_check_reports_why_it_failed():
    updates.fetch_latest.side_effect = urllib.error.URLError("no connection")
    u = Updates()
    u.check()
    wait_for(lambda: not u.checking)
    assert not u.available and u.error == "no connection"
    assert "update_checked_at" not in settings.load()  # try again next time


def test_daily_check_respects_the_setting_and_the_last_check():
    u = Updates()
    u.check = MagicMock()
    u.check_if_due()
    assert u.check.call_count == 0  # off until it's turned on
    settings.update(update_check=True)
    u.check_if_due()
    assert u.check.call_count == 1  # never checked
    settings.update(update_checked_at=time.time() - 3600)
    u.check_if_due()
    assert u.check.call_count == 1  # checked an hour ago
    settings.update(update_checked_at=time.time() - 2 * updates.DAY)
    u.check_if_due()
    assert u.check.call_count == 2
    settings.update(update_check=False)
    u.check_if_due()
    assert u.check.call_count == 2


def page_with(kind, latest=None):
    u = Updates()
    u.kind, u.latest = kind, latest
    page = AboutPage(MagicMock(), MagicMock(), MagicMock(), u)
    page._show_updates()
    return page


def test_about_shows_what_to_do():
    newer = Release("99.0.0", "https://example.invalid/release")
    page = page_with("exe")
    assert page.update_btn.text() == "Check now" and page.notes_btn.isHidden()
    page = page_with("exe", newer)
    assert page.update_btn.text() == "Check now" and not page.notes_btn.isHidden()
    assert "99.0.0 is out" in page.update_status.text()
    page = page_with("source", newer)
    assert "git pull" in page.update_status.text()
    page = page_with("exe", Release(about.VERSION, "https://example.invalid/release"))
    assert "is the latest version" in page.update_status.text() and page.notes_btn.isHidden()


def test_a_new_version_is_announced_once():
    u = Updates()
    u.latest = Release("99.0.0", "https://example.invalid/release")
    window = SimpleNamespace(updates=u, tray=MagicMock(), _status=MagicMock(), tr=lambda text: text)
    MainWindow._update_found(window)
    MainWindow._update_found(window)
    assert window.tray.showMessage.call_count == 1
    assert "99.0.0" in window._status.call_args.args[1]


def test_the_about_page_translates_the_words_from_about_py():
    """about.py is plain Python; the page's table must hold its exact text, or it stays English."""
    from g502hub import about
    from g502hub.gui.pages.about import ABOUT_TEXT
    labels = [label for label, _ in about.links()] + ["Support the project"]
    for text in [about.TAGLINE, about.DISCLAIMER, about.EDITION, *labels]:
        assert text in ABOUT_TEXT


def test_about_names_the_windows_version_and_who_made_g502_hub():
    from PySide6.QtWidgets import QLabel
    page = page_with("exe")
    texts = [label.text() for label in page.center.findChildren(QLabel)]
    assert "WINDOWS-ONLY VERSION" in texts
    assert "Windows-only version by Don Muddiman, based on G502 Hub 0.11.1 by Ahmed Saad" in texts
    assert "Don Muddiman" in texts and "Ahmed Saad" in texts  # the Credits card keeps the original author
    assert not any("saved on the mouse, so they work everywhere" in t for t in texts)


def test_this_computer_names_the_windows_version(monkeypatch):
    from g502hub import winplat
    from g502hub.gui.pages.about import desktop_name
    monkeypatch.setattr(winplat, "windows_version", lambda: "Windows 11 24H2")
    assert desktop_name() == "Windows 11 24H2"


def test_the_links_are_this_versions_and_the_original_is_credited():
    from g502hub import __version__, about
    assert about.repo_url() == "https://github.com/MudMan54/g502-hub-windows"
    assert about.links() == [("Source code", "https://github.com/MudMan54/g502-hub-windows"),
                             ("Report a bug", "https://github.com/MudMan54/g502-hub-windows/issues"),
                             ("Original G502 Hub", "https://github.com/Ahmedxsaad/g502-hub")]
    assert about.guide_url() == "https://github.com/MudMan54/g502-hub-windows#readme"
    assert ("github.com/Ahmedxsaad", "https://github.com/Ahmedxsaad") in about.author_links()  # his own links
    assert (__version__, about.BASED_ON) == ("1.0.4", "0.11.1")
