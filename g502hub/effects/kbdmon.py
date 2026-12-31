"""Keyboard state for Lua's IsModifierPressed() and lock-key queries.

Windows answers both directly (GetAsyncKeyState / GetKeyState), so nothing reads or grabs the
keyboard and only the modifier and lock keys are ever looked at.

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse); its Linux keyboard reading
was replaced by Windows' own answers in the Windows version.
"""

from .. import winplat
from ..lua_keys import ALL_MODIFIER_CODES

LOCK_LEDS = frozenset({"capslock", "numlock", "scrolllock"})


def lock_on(name: str) -> bool:
    """True if Caps Lock, Num Lock or Scroll Lock ('capslock', 'numlock', 'scrolllock') is on."""
    target = str(name).strip().lower()
    return target in LOCK_LEDS and winplat.lock_on(target)


class KeyboardMonitor:
    """Whether a modifier key (by evdev key number) is held. start()/stop() only mark it in use."""

    def __init__(self):
        self.started = False
        self.available = True
        self.error = None

    def start(self):
        self.started, self.available, self.error = True, True, None

    def stop(self, wait: float = 1.0):
        self.started = False

    def is_pressed(self, code: int) -> bool:
        code = int(code)
        return code in ALL_MODIFIER_CODES and winplat.key_down(code)
