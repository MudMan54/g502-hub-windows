"""build-exe.bat: builds G502Hub.exe on the user's PC the way the GitHub build does."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "build-exe.bat"


def test_the_batch_has_windows_line_endings_and_plain_text():
    data = BAT.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n") > 50  # cmd misreads labels with Unix line endings
    data.decode("ascii")


def test_every_label_it_jumps_to_is_there():
    text = BAT.read_text(encoding="ascii")
    labels = set(re.findall(r"^:(\w+)", text, re.M))
    jumps = set(re.findall(r"goto :(\w+)", text))
    assert jumps and jumps <= labels


def test_it_builds_with_the_same_recipe_and_files_as_the_github_build():
    text = BAT.read_text(encoding="ascii")
    workflow = (ROOT / ".github/workflows/windows.yml").read_text(encoding="utf-8")
    assert "packaging\\windows\\G502Hub.spec" in text and "packaging/windows/G502Hub.spec" in workflow
    assert "requirements-windows.txt" in text and (ROOT / "requirements-windows.txt").is_file()
    assert (ROOT / "packaging/windows/G502Hub.spec").is_file()
    for name in ("README.md", "README.pdf", "LICENSE", "NOTICE.md", "WINDOWS-PORT.md"):
        assert name in text and name in workflow and (ROOT / name).is_file()
    assert ".build-env" in text  # its own environment, not the user's Python
