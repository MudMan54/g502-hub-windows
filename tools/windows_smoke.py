"""Starts the app on a real Windows machine with no mouse and no screen use, then quits.

CI runs it on windows-latest: it checks that every module imports on Windows and that the Win32
calls in g502hub/winplat.py have working signatures. It sends no input, opens no mouse and uses
no network. Run: python tools/windows_smoke.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def check(name, fn, must=False):
    try:
        result = fn()
        print(f"ok    {name}: {str(result)[:100]}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"{'FAIL' if must else 'note'}  {name}: {type(e).__name__}: {e}")
        if must:
            raise


def main():
    from g502hub import winplat
    assert winplat.IS_WINDOWS, "run this on Windows"
    check("processes", lambda: len(winplat.processes()) or (_ for _ in ()).throw(RuntimeError("none")), must=True)
    check("foreground window and its class", lambda: (winplat.foreground(),
                                                     winplat.window_class(winplat.user32.GetShellWindow())), must=True)
    check("Documents folder (profiles and rules go in G502 Hub there)",
          lambda: winplat.hub_dir() if winplat.documents_dir().is_dir() else
          (_ for _ in ()).throw(RuntimeError(f"not found: {winplat.documents_dir()}")), must=True)
    check("monitors", winplat.monitors, must=True)
    check("cursor", winplat.cursor_pos_65535)
    check("key input (built, not sent)", lambda: winplat.key_input(30, True).u.ki.wScan, must=True)
    check("mouse input (built, not sent)", lambda: winplat.mouse_input(0x0001, 1, 1).u.mi.dx, must=True)
    check("lock keys", lambda: (winplat.lock_on("capslock"), winplat.key_down(29)), must=True)
    check("HID devices", lambda: winplat.hid_nodes(0x046D), must=True)
    check("Steam", lambda: (winplat.steam_root(), winplat.steam_running_appid()), must=True)
    check("autostart query", winplat.autostart_enabled, must=True)
    check("G HUB check", winplat.ghub_running, must=True)
    check("programs with a window", winplat.windowed_programs, must=True)
    check("keyboard layout", lambda: (winplat.key_text(30), winplat.key_text(30, shift=True)), must=True)

    def grab():
        g = winplat.ScreenGrabber()
        try:
            img = g.grab()
            return None if img is None else img.shape
        finally:
            g.close()
    check("screen grab", grab)
    check("media sessions", lambda: winplat.media_sessions())
    check("audio devices", lambda: __import__("soundcard").default_speaker())

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from g502hub.gui import app as gui, mouse_view, system, theme
    mouse_view.MouseView.fetch_photo = lambda self: None  # no download
    qt = QApplication(sys.argv[:1])
    qt.setStyle("Fusion")
    qt.setWindowIcon(system.app_icon())
    qt.setPalette(theme.palette())
    qt.setStyleSheet(theme.STYLESHEET)
    window = gui.MainWindow()
    window.show()
    for i in range(window.side.count()):
        QTimer.singleShot(300 + 200 * i, lambda i=i: window.show_page(i))
    QTimer.singleShot(300 + 200 * window.side.count() + 500, window.quit)
    qt.exec()
    print("ok    the window opened, showed every page and closed")


if __name__ == "__main__":
    main()
