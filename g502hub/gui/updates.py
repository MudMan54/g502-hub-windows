"""Checking GitHub for a newer release (off unless turned on in About)."""

import json
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal

import g502hub

from .. import about, settings

LATEST_URL = about.latest_release_api()  # this Windows version's releases, not the original's
DAY = 24 * 3600
ROOT = Path(g502hub.__file__).resolve().parent.parent


@dataclass
class Release:
    version: str
    url: str
    notes: tuple = ()  # its highlights, for About's "What's new"


def highlights(body, count=3):
    """The first few bullets of release notes, by their bold lead ("- **Newer firmware.** It…" ->
    "Newer firmware."), or their first sentence."""
    out = []
    for line in (body or "").splitlines():
        line = line.strip()
        if not line.startswith(("- ", "* ")):
            continue
        text = line[2:].strip()
        if text.startswith("**") and "**" in text[2:]:
            text = text[2:text.index("**", 2)]
        else:
            text = text.split(". ")[0].rstrip(".") + "."
        out.append(text.replace("`", ""))
        if len(out) == count:
            break
    return tuple(out)


def parse_version(text):
    """"v0.3.0" or "0.3.0" -> (0, 3, 0)"""
    return tuple(int(part) for part in text.strip().removeprefix("v").split("."))


def is_newer(version, than=about.VERSION):
    try:
        return parse_version(version) > parse_version(than)
    except ValueError:
        return False


def fetch_latest():
    """The newest release of this Windows version, or None when it has none yet (or no repository)."""
    import urllib.error
    import urllib.request  # only when checking: it costs ~30 ms of every startup otherwise
    if not LATEST_URL:
        return None
    req = urllib.request.Request(LATEST_URL, headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": f"{about.REPO}/{about.VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # no release published yet: nothing newer
            return None
        raise
    return Release(data["tag_name"].removeprefix("v"), data["html_url"], highlights(data.get("body")))


def install_kind(root=ROOT):
    """"exe" (G502Hub.exe) or "source" (run from a copy of the source)."""
    return "exe" if getattr(sys, "frozen", False) or not (root / "pyproject.toml").exists() else "source"


def _reason(error):
    return str(getattr(error, "reason", None) or error)  # URLError keeps the useful part in .reason


class Updates(QObject):
    """Checks for a newer release on a background thread; `changed` fires on the UI thread
    whenever there's something new to show. Updating is by downloading the new release."""

    changed = Signal()
    _checked = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.root = ROOT
        self.kind = install_kind()
        self.latest = None  # the newest Release, once a check went through
        self.error = None  # why the last check failed
        self.checking = False
        self._checked.connect(self._check_done, Qt.ConnectionType.QueuedConnection)

    @property
    def available(self):
        return self.latest is not None and is_newer(self.latest.version)

    def check_if_due(self):
        prefs = settings.load()
        if prefs.get("update_check", False) and time.time() - prefs.get("update_checked_at", 0) >= DAY:
            self.check()

    def check(self):
        if self.checking:
            return
        self.checking = True
        self.changed.emit()

        def run():
            try:
                self._checked.emit(fetch_latest(), None)
            except Exception as e:  # offline, rate limited, an unexpected reply
                self._checked.emit(None, e)
        threading.Thread(target=run, daemon=True).start()

    def _check_done(self, release, error):
        self.checking = False
        self.error = _reason(error) if error else None
        if release is not None:
            self.latest = release
            settings.update(update_checked_at=time.time())
        self.changed.emit()
