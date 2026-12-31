"""G502 Hub on Windows: double-click to start (no console window), or run `pythonw G502Hub.pyw`.

The same as `python -m g502hub.gui`; the EXE is built from this file (packaging/windows/G502Hub.spec).
"""

from g502hub.gui.app import main

if __name__ == "__main__":
    main()
