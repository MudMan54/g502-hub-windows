"""When this copy of G502 Hub was built: shown after the mouse's name in the top bar, on the About
page and in bug reports.

DATE is the day this copy of the source was made. Building G502Hub.exe (build-exe.bat or the
GitHub workflow, both through packaging/windows/G502Hub.spec) writes the day of the build into
_built.py, which only the EXE reads.
"""

import datetime
import sys

DATE = "2027-01-01"


def date():
    """The day it was built (a datetime.date)."""
    text = DATE
    if getattr(sys, "frozen", False):
        try:
            from . import _built  # written by G502Hub.spec
            text = _built.DATE
        except (ImportError, AttributeError):
            pass
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return datetime.date.fromisoformat(DATE)
