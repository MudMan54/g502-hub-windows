"""Screen sampler source: the picture on one monitor, a few dozen times a second, tiny.

Windows port: GDI copies (winplat.ScreenGrabber). Works with desktop apps, videos and
borderless or windowed games; exclusive-fullscreen games and protected video can come out black.
"""

import threading
import time


class ScreenCapture:
    """A GDI copy of one monitor, scaled down by the graphics driver to a tiny RGB image.

    restore_token "monitor:N" picks the monitor (0 = the primary); "pick another screen" moves
    to the next one. frame() is the latest (height, width, 3) uint8 picture, or None."""

    def __init__(self, restore_token=None, size=(64, 36), fps=30):
        self.restore_token = restore_token or "monitor:0"
        self.size, self.fps = size, fps
        self.state = "idle"
        self.error = None
        self.source_size = None
        self._lock = threading.Lock()
        self._frame = None
        self._stop = threading.Event()
        self._thread = None

    @staticmethod
    def monitor_index(token):
        try:
            return int(str(token).split(":", 1)[1])
        except (IndexError, ValueError):
            return 0

    def start(self):
        with self._lock:
            if self.state in ("starting", "running"):
                return
            self.state, self.error = "starting", None
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True, name="g502hub-screen")
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        with self._lock:
            if self.state in ("starting", "running"):
                self.state = "idle"

    def frame(self):
        with self._lock:
            return self._frame

    def _run(self):
        from ..winplat import ScreenGrabber
        try:
            grabber = ScreenGrabber(self.size, self.monitor_index(self.restore_token))
        except Exception as e:  # noqa: BLE001
            with self._lock:
                self.state, self.error = "error", str(e) or type(e).__name__
            return
        self.source_size = grabber.source_size
        with self._lock:
            self.state = "running"
        period = 1.0 / max(1, self.fps)
        failures = 0
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                img = grabber.grab()
                if img is not None:
                    failures = 0
                    with self._lock:
                        self._frame = img
                else:  # the secure desktop (UAC, lock screen) refuses copies for a moment
                    failures += 1
                    if failures > 300:
                        with self._lock:
                            self.state, self.error = "error", "Windows stopped giving screen pictures"
                        return
                self._stop.wait(max(0.0, period - (time.monotonic() - started)))
        finally:
            grabber.close()


def next_monitor_token(token):
    """The restore token for the monitor after `token`'s, wrapping round."""
    from ..winplat import monitors
    count = max(1, len(monitors()))
    return f"monitor:{(ScreenCapture.monitor_index(token) + 1) % count}"
