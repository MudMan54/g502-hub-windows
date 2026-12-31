"""Label HID key usages the way the user's keyboard layout prints them.

The mouse stores physical key positions (HID usages). On an AZERTY layout the
usage US keyboards call "w" types "z", so labels come from the active Windows
keyboard layout (winplat.key_text).
"""

import re

from . import keys, winplat

# Keys whose label doesn't come from the layout
SPECIAL_LABELS = {
    "enter": "Enter", "esc": "Esc", "backspace": "Backspace", "tab": "Tab",
    "space": "Space", "capslock": "Caps Lock", "printscreen": "Print Screen",
    "scrolllock": "Scroll Lock", "pause": "Pause", "insert": "Insert",
    "home": "Home", "pageup": "Page Up", "delete": "Delete", "end": "End",
    "pagedown": "Page Down", "right": "→", "left": "←", "down": "↓", "up": "↑",
    "numlock": "Num Lock", "kpenter": "Num Enter", "menu": "Menu",
}
MODIFIER_LABELS = {0x01: "Ctrl", 0x02: "Shift", 0x04: "Alt", 0x08: "Win",
                   0x10: "Right Ctrl", 0x20: "Right Shift", 0x40: "AltGr", 0x80: "Right Win"}


class KeyLabels:
    def __init__(self):
        self._typing = None

    def key(self, usage):
        name = keys.key_name(usage)
        if name in SPECIAL_LABELS:
            return SPECIAL_LABELS[name]
        if name.startswith("kp") and name[2:].isdigit():
            return f"Num {name[2:]}"
        if re.fullmatch(r"f\d+", name):
            return name.upper()
        code = keys.HID_TO_EVDEV.get(usage)
        if code is not None:
            text = winplat.key_text(code)
            if text.strip():
                return text.upper()
        return name.upper() if len(name) == 1 else name

    def usage_for(self, char):
        """The HID usage that types `char` (unshifted) on this layout, e.g. 'z' -> 0x1A on AZERTY."""
        char = char.upper()
        for usage in keys.HID_TO_EVDEV:
            if self.key(usage) == char:
                return usage
        return keys.KEYS.get(char.lower())

    def typing(self, char):
        """(HID modifiers, usage) that type `char` on this layout, or None.

        E.g. on AZERTY '1' -> (Shift, 0x1E), '@' -> (AltGr, 0x27). Used to play
        macros that type text.
        """
        if self._typing is None:
            self._typing = self._typing_table()
        return self._typing.get(char)

    def _typing_table(self):
        table = {"\n": (0, keys.KEYS["enter"]), "\t": (0, keys.KEYS["tab"]), " ": (0, keys.KEYS["space"])}
        shift, altgr = 0x02, 0x40
        found = False
        for hid_mods in (0, shift, altgr, shift | altgr):
            for usage, code in keys.HID_TO_EVDEV.items():
                char = winplat.key_text(code, shift=bool(hid_mods & shift), altgr=bool(hid_mods & altgr))
                if len(char) == 1 and char.isprintable():
                    found = True
                    table.setdefault(char, (hid_mods, usage))
        if not found:  # no layout to ask (off Windows): US names
            for name, usage in keys.KEYS.items():
                if len(name) == 1:
                    table.setdefault(name, (0, usage))
                    if name.isalpha():
                        table.setdefault(name.upper(), (shift, usage))
        return table

    def combo(self, modifiers, usage):
        parts = [label for bit, label in MODIFIER_LABELS.items() if modifiers & bit]
        if usage:
            parts.append(self.key(usage))
        return " + ".join(parts) or "None"
