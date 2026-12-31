import sys
import types

import pytest

pytest.importorskip("PySide6")
from g502hub import winplat  # noqa: E402
from g502hub.gui import system  # noqa: E402


class FakeKey:
    def __init__(self, values):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_winreg(values):
    mod = types.SimpleNamespace(HKEY_CURRENT_USER="HKCU", KEY_SET_VALUE=2, REG_SZ=1)
    mod.OpenKey = lambda root, path, *a: FakeKey(values)

    def query(key, name):
        if name not in key.values:
            raise FileNotFoundError(name)
        return key.values[name], 1

    def delete(key, name):
        if name not in key.values:
            raise FileNotFoundError(name)
        del key.values[name]

    mod.QueryValueEx = query
    mod.SetValueEx = lambda key, name, _, kind, value: key.values.__setitem__(name, value)
    mod.DeleteValue = delete
    return mod


def test_start_with_windows_uses_the_run_key(monkeypatch):
    values = {}
    monkeypatch.setitem(sys.modules, "winreg", fake_winreg(values))
    monkeypatch.setattr(winplat, "IS_WINDOWS", True)
    assert not system.autostart_enabled()
    system.set_autostart(True)
    assert system.autostart_enabled()
    command = values[winplat.RUN_VALUE]
    assert "--tray" in command and "g502hub.gui" in command  # a source copy starts the package
    system.set_autostart(False)
    assert not system.autostart_enabled() and values == {}
    system.set_autostart(False)  # turning it off twice is fine


def test_the_exe_starts_itself(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\G502Hub\G502Hub.exe")
    assert system.launch_command("--tray") == [r"C:\Apps\G502Hub\G502Hub.exe", "--tray"]
