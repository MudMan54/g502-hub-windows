"""Python's garbage collector, run only on the window's thread.

Left to itself, Python collects reference cycles on whichever thread happens to allocate at the
time, and G502 Hub runs Python on background threads too (talking to the mouse, reading it). A Qt
object freed there can't stop its timers ("Timers cannot be stopped from another thread"); they
stay behind and later fire on freed memory, which crashes the app. So automatic collection is off,
and a timer on the window's thread collects as Python itself would, by the same thresholds.
"""

import gc

from PySide6.QtCore import QObject, QTimer


class MainThreadCollector(QObject):
    INTERVAL_MS = 1000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thresholds = gc.get_threshold()
        gc.disable()
        self._timer = QTimer(self, interval=self.INTERVAL_MS)
        self._timer.timeout.connect(self.check)
        self._timer.start()

    def check(self):
        """Collect the generations that are due, the way Python would on its own."""
        first, second, third = gc.get_count()
        if first > self.thresholds[0]:
            if second > self.thresholds[1] and third > self.thresholds[2]:
                gc.collect(2)
            elif second > self.thresholds[1]:
                gc.collect(1)
            else:
                gc.collect(0)

    def stop(self):
        self._timer.stop()
        gc.enable()
