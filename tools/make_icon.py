"""Writes packaging/windows/g502hub.ico, the EXE's icon, from the app's own drawing of its mark
(gui/appmark.py: the running mouse, one still frame), at every size Windows asks for, so Explorer,
shortcuts and a pinned taskbar button show the same mouse the running app animates.

    python tools/make_icon.py
"""

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def ico_bytes(images):
    """An .ico holding each (size, png bytes): PNG entries, which Windows reads at every size."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        side = 0 if size >= 256 else size  # 0 means 256 in an icon's directory
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def main(out=ROOT / "packaging" / "windows" / "g502hub.ico"):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QGuiApplication
    from g502hub.gui import appmark
    app = QGuiApplication.instance() or QGuiApplication(["make_icon"])  # noqa: F841 - painting needs one
    images = []
    for size in appmark.ICON_SIZES:
        raw = QByteArray()
        buf = QBuffer(raw)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        appmark.mark_image(size).save(buf, "PNG")
        buf.close()
        images.append((size, bytes(raw)))
    Path(out).write_bytes(ico_bytes(images))
    print(f"wrote {out} ({', '.join(str(s) for s, _ in images)} px)")


if __name__ == "__main__":
    main()
