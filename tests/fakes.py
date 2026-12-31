"""A stand-in for winplat.HidLink: tests feed it the mouse's replies and read what was sent."""

import queue


class FakeLink:
    def __init__(self, path="hidapi:L=00"):
        self.path = path
        self.sent = []
        self.closed = False
        self._q = queue.Queue()

    def feed(self, report):
        self._q.put(bytes(report))

    def read(self, timeout):
        try:
            return self._q.get(timeout=max(timeout, 0))
        except queue.Empty:
            return None

    def write(self, data):
        self.sent.append(bytes(data))
        return len(data)

    def close(self):
        self.closed = True
