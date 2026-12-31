"""Windows Mode: "Are you done editing?" when G502 Hub loses the front while a profile picked to
edit is loaded and the rules want another one.

The question is a small card at the bottom right of the screen, above the other windows. It never
takes the focus from the app you clicked into, so a click on its buttons answers it without
pulling G502 Hub back to the front.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

MARGIN = 24  # from the screen's edges (above the taskbar)


class DoneEditingCard(QWidget):
    """The question. answered(choice): "done", "save", "discard" or "keep"."""

    answered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("DoneEditing")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("DoneEditingCard")
        outer.addWidget(card)
        col = QVBoxLayout(card)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(8)
        self.title = QLabel()
        self.title.setObjectName("CardTitle")
        self.title.setWordWrap(True)
        col.addWidget(self.title)
        self.text = QLabel()
        self.text.setObjectName("Muted")
        self.text.setWordWrap(True)
        col.addWidget(self.text)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch()
        self.buttons = {}
        for key, text, primary in (("keep", self.tr("Keep editing"), False), ("discard", self.tr("Discard"), False),
                                   ("save", self.tr("Save"), True), ("done", self.tr("Done"), True)):
            b = QPushButton(text)
            b.setObjectName("Primary" if primary else "Quiet")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=key: self._answer(k))
            row.addWidget(b)
            self.buttons[key] = b
        col.addLayout(row)
        self.setFixedWidth(420)

    def ask(self, editing, rules_profile, unsaved, near=None, timed_out=False):
        """Show the question about `editing` (the rules want `rules_profile`), with Save and
        Discard when it has unsaved changes, else Done; at the bottom right of the screen `near`
        (a widget) is on. timed_out: edit mode's time ran out (Settings › Edit mode)."""
        self.title.setText(self.tr("Edit mode timed out. Are you done editing “{name}”?").format(name=editing)
                           if timed_out else self.tr("Are you done editing “{name}”?").format(name=editing))
        text = self.tr("The rules want “{name}” for what's in front now.").format(name=rules_profile)
        if unsaved:
            text = self.tr("“{name}” has unsaved changes.").format(name=editing) + " " + text
        self.text.setText(text + " " + self.tr("Keep editing keeps “{name}” loaded until you're done.")
                          .format(name=editing))
        self.buttons["save"].setVisible(unsaved)
        self.buttons["discard"].setVisible(unsaved)
        self.buttons["done"].setVisible(not unsaved)
        self.adjustSize()
        screen = (near.screen() if near is not None else None) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - MARGIN, area.bottom() - self.height() - MARGIN)
        self.show()
        self.raise_()

    def _answer(self, key):
        self.hide()
        self.answered.emit(key)

