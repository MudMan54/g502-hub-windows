"""Pages of the main window. Each owns a side panel and drives the mouse view."""

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget


class Page:
    title = ""
    icon = ""
    mouse_mode = "plain"
    center = None  # a widget to show instead of the mouse view
    needs_mouse = True  # False: usable with no mouse connected (Settings, About)
    spacing = 24  # between the panel's blocks
    full = False  # True: the page's center takes the whole width (no settings column)

    def __init__(self, state, view, keylabels):
        self.state = state
        self.view = view
        self.keylabels = keylabels
        self.panel = QScrollArea()
        self.panel.setWidgetResizable(True)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.layout = QVBoxLayout(inner)
        self.layout.setContentsMargins(32, 16, 32, 24)
        self.layout.setSpacing(self.spacing)
        self.panel.setWidget(inner)
        self.on_draft = None  # set by the window: editing on this page started, changed or ended

    def tr(self, text, disambiguation=None, n=-1):
        return QCoreApplication.translate(type(self).__name__, text, disambiguation, n)

    @classmethod
    def rail_title(cls):
        """The page's name for the rail, without building the page (pages are built when opened)."""
        return cls.__new__(cls).title  # title only uses tr()

    def activate(self):
        self.view.set_mode(self.mouse_mode)
        self.reset()

    def has_unsaved(self):
        """Something of the page's own isn't saved (a rule not saved with Done)."""
        return False

    def can_leave(self):
        """Before another page opens (or ON-BOARD memory, or quitting): False to stay."""
        return True

    def has_draft(self):
        """Editing under way on the page: changes to the profile it still holds (Sensitivity), a rule
        or a macro in its editor, a script not applied. The top bar then shows Discard and Save."""
        return False

    def draft_unsaved(self):
        """Something in that editing would be lost by Discard ("Unsaved" up top; else "Editing")."""
        return self.has_draft()

    def draft_changed(self):
        """Tell the window: editing started, changed or ended."""
        if getattr(self, "on_draft", None) is not None:
            self.on_draft()

    def show_scroll_hints(self):
        """A view of the page came up (the rule editor, say): its scrollbars hint again."""
        from PySide6.QtWidgets import QScrollArea as _Area
        for part in (self.panel, getattr(self, "center", None)):
            if part is None:
                continue
            for area in part.findChildren(_Area) + ([part] if isinstance(part, _Area) else []):
                hint = getattr(area, "scroll_hint", None)
                if hint is not None:
                    hint.page_shown()

    def apply_draft(self):
        """Hand the page's held changes to the profile (Save does this first)."""

    def discard_draft(self):
        """Forget the page's held changes (Discard and Esc)."""

    def reset(self):
        """A different profile is shown (load, switch): rebuild page state from it."""
        self.refresh()

    def refresh(self):
        """The shown profile was edited: update widgets from it."""

    def on_view_click(self, key):
        pass
