"""Listens for Mouse Button Spy (HID++ 0x8110) events on a hidapi link of its own."""

import threading
from collections import deque

from .. import winplat

SIZES = {0x10: 7, 0x11: 20}  # HID++ short and long reports


def parse(data, feature_index, device_index=0xFF):
    """(button masks, leftover bytes) from HID++ reports.

    hidapi returns one report per read; joined or split reports are handled too, a partial
    report coming back as leftover for the next read.
    """
    masks = []
    while data:
        size = SIZES.get(data[0])
        if size is None:
            return masks, b""  # another collection's report on this interface
        if len(data) < size:
            return masks, data
        frame, data = data[:size], data[size:]
        # Event 0 from the spy feature, software id 0 (a notification, not a reply)
        if frame[1] == device_index and frame[2] == feature_index and frame[3] == 0x00:
            masks.append(int.from_bytes(frame[4:6], "big"))
    return masks, b""


class ButtonSpy:
    """Reads Mouse Button Spy (HID++ 0x8110) events on its own hidapi link.

    Windows gives every open handle a copy of each input report, so this never takes
    replies away from the app's own requests. The app starts/stops the spy itself
    (device.G502.spy_start/spy_stop); this only listens. `link` stands in for the
    hidapi link (tests).
    """

    def __init__(self, path, feature_index, device_index=0xFF, link=None, on_change=None):
        self.path, self.feature_index, self.device_index = path, feature_index, device_index
        self.state = "idle"
        self.error = None
        self._link, self._own_link = link, link is None
        self._mask = 0
        self._changes = deque(maxlen=256)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        # Called on the reader thread after changes have been queued. GUI users
        # should emit a queued signal here rather than touch widgets directly.
        self._on_change = on_change

    def start(self):
        if self._thread is not None:
            return
        try:
            if self._link is None:
                self._link = winplat.HidLink(self.path, read_only=True)
        except OSError as e:
            self.state, self.error = "error", f"can't open {self.path}: {e}"
            return
        self._stop.clear()
        self.state = "running"
        self._thread = threading.Thread(target=self._read, daemon=True, name="button spy")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(1.0)
            self._thread = None
        if self._own_link and self._link is not None:
            self._link.close()
            self._link = None
        if self.state == "running":
            self.state = "idle"

    @property
    def mask(self):
        """Latest 16-bit physical button bitmask reported by the mouse."""
        return self._mask

    def changes(self):
        """(old_mask, new_mask) for every change since the last call."""
        with self._lock:
            out = list(self._changes)
            self._changes.clear()
        return out

    def _read(self):
        rest = b""
        while not self._stop.is_set():
            try:
                data = self._link.read(0.1)
                if data is None:
                    continue
            except OSError as e:  # unplugged
                self.state, self.error = "error", str(e)
                return
            if not data:
                self.state, self.error = "error", "the device went away"
                return
            masks, rest = parse(rest + data, self.feature_index, self.device_index)
            changed = False
            for mask in masks:
                if mask != self._mask:
                    with self._lock:
                        self._changes.append((self._mask, mask))
                    self._mask = mask
                    changed = True
            if changed and self._on_change is not None:
                self._on_change()
