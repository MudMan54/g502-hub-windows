"""The version is written in the package and pyproject.toml; the EXE recipe and its files exist."""

import tomllib
from pathlib import Path

import g502hub

ROOT = Path(__file__).resolve().parent.parent


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert project == g502hub.__version__


def test_the_exe_recipe_has_what_it_names():
    spec = (ROOT / "packaging/windows/G502Hub.spec").read_text(encoding="utf-8")
    for name in ("G502Hub.pyw", "g502hub.ico", "g502hub/gui/assets", "g502hub/gui/translations"):
        assert name in spec
    assert (ROOT / "G502Hub.pyw").exists() and (ROOT / "packaging/windows/g502hub.ico").exists()
