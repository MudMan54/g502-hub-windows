"""SETTINGS page: language, startup, updates, on-screen popups, mouse picture, onboard memory, edit mode."""

import os

from PySide6.QtCore import QCoreApplication, QLocale, QSize, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ... import about, settings
from .. import appmark, photo, system, theme
from ..i18n import AVAILABLE_LANGUAGES, detect_system_language, effective_language, get_current_language
from ..updates import Updates
from ..widgets import LinkButton, Switch, heading, muted
from . import Page


def section(title, icon, color=None):
    """A titled card in a column of settings; returns (card, its column)."""
    card = QFrame()
    card.setObjectName("AboutCard")
    col = QVBoxLayout(card)
    col.setContentsMargins(20, 16, 20, 14)
    col.setSpacing(4)
    head = QHBoxLayout()
    head.setSpacing(8)
    i = QLabel()
    i.setPixmap(theme.icon(icon, color=color or theme.ACCENT, active=color or theme.ACCENT, size=15).pixmap(15, 15))
    head.addWidget(i)
    head.addWidget(heading(title), 1)
    col.addLayout(head)
    col.addSpacing(6)
    card.icon = i
    return card, col


def line():
    sep = QFrame()
    sep.setFixedHeight(1)
    sep.setStyleSheet(f"background: {theme.LINE};")
    return sep


def setting(title, detail=None, control=None):
    """A setting: what it is, maybe a line about it, and its control at the right."""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 9, 0, 9)
    row.setSpacing(16)
    texts = QVBoxLayout()
    texts.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("SettingTitle")
    t.setWordWrap(True)
    texts.addWidget(t)
    w.detail = None
    if detail is not None:
        w.detail = muted(detail)
        texts.addWidget(w.detail)
    row.addLayout(texts, 1)
    if control is not None:
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    w.title = t
    return w


class SettingsPage(Page):
    needs_mouse = False
    icon = "settings"
    mouse_mode = "plain"

    @property
    def title(self):
        return self.tr("SETTINGS")

    full = True  # two columns of cards across the window

    def __init__(self, state, view, keylabels, updates=None):
        super().__init__(state, view, keylabels)
        self.updates = updates or Updates(self.panel)
        self.show_tour = None  # set by the window (the ? menu has the tour)
        self.toggle_onboard = None  # set by the window: asks about unsaved changes first
        self.edit_timeout_changed = None  # set by the window: edit mode's time starts over
        self.open_about = None  # set by the window: updates live in About
        self.animate_icon_changed = None  # set by the window: the mouse on the taskbar runs, or stops
        self.icon_style_changed = None  # set by the window: the icon's tile, dark or light
        self.center = QScrollArea()
        self.center.setWidgetResizable(True)
        inner = QWidget()
        page = QVBoxLayout(inner)
        page.setContentsMargins(32, 16, 32, 24)
        page.setSpacing(18)
        title = QLabel(self.tr("Settings"))
        title.setObjectName("Title")
        page.addWidget(title)
        columns = QHBoxLayout()
        columns.setSpacing(16)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(16)
        right.setSpacing(16)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        page.addLayout(columns)
        page.addStretch()
        self.center.setWidget(inner)

        general, col = section(self.tr("General"), "settings")
        self.lang_box = QComboBox()
        for code, label in AVAILABLE_LANGUAGES.items():
            if code == "auto":  # say which language that is, so it doesn't look like a language of its own
                label = self.tr("System default ({language})").format(
                    language=AVAILABLE_LANGUAGES.get(detect_system_language(), "English"))
            self.lang_box.addItem(label, code)
        self.lang_box.setMinimumWidth(200)
        self.restart_app = None  # set by the window: quit and start again
        self.start_lang = get_current_language()  # the one this run is showing
        idx = self.lang_box.findData(self.start_lang)
        if idx >= 0:
            self.lang_box.setCurrentIndex(idx)
        self.lang_box.currentIndexChanged.connect(self._lang_changed)
        col.addWidget(setting(self.tr("Language"), None, self.lang_box))
        self.lang_hint = muted(self.tr("Restart required. Please quit G502 Hub from the tray menu and open it again to apply."), "Faint")
        self.lang_hint.hide()  # until a different language is picked
        col.addWidget(self.lang_hint)
        col.addWidget(line())
        self.autostart = Switch()
        self.autostart.setChecked(system.autostart_enabled())
        self.autostart.toggled.connect(system.set_autostart)
        col.addWidget(setting(self.tr("Start G502 Hub when I log in"),
                              self.tr("In the tray, ready for your rules and live effects."), self.autostart))
        col.addWidget(line())
        self.close_to_tray = Switch()
        self.close_to_tray.setChecked(settings.load().get("close_to_tray", True))
        self.close_to_tray.toggled.connect(lambda on: settings.update(close_to_tray=on))
        tray = setting(self.tr("Keep running in the tray when I close the window"), None, self.close_to_tray)
        tray.setToolTip(self.tr("Game rules, Lua scripts, macros run by the app, live lighting and the DPI popup only "
                                "work while G502 Hub runs. Settings saved on the mouse work either way."))
        col.addWidget(tray)
        col.addWidget(line())
        self.osd = Switch()
        self.osd.setChecked(settings.load().get("osd", True))
        self.osd.toggled.connect(lambda on: settings.update(osd=on))
        col.addWidget(setting(self.tr("Show DPI and profile changes on screen"), None, self.osd))
        col.addWidget(line())
        self.profile_popup = Switch()
        self.profile_popup.setChecked(settings.load().get("profile_popup", True))
        self.profile_popup.toggled.connect(lambda on: settings.update(profile_popup=on))
        col.addWidget(setting(self.tr("Pop-up from the tray icon when the profile switches"),
                              self.tr("With the rule that switched it; not while G502 Hub is in front."),
                              self.profile_popup))
        col.addWidget(line())
        self.animate_icon = Switch()
        self.animate_icon.setChecked(settings.load().get("animate_icon", True))
        self.animate_icon.toggled.connect(self._animate_icon)
        col.addWidget(setting(self.tr("Running mouse icon"),
                              self.tr("The mouse on the taskbar and in the tray runs while G502 Hub is open; "
                                      "off, it stands still."),
                              self.animate_icon))
        col.addWidget(line())
        self.icon_style = QComboBox()
        for style, label in (("dark", self.tr("Dark")), ("light", self.tr("Light"))):
            self.icon_style.addItem(appmark.app_icon(style=style, sizes=(16, 20, 24, 32, 40)), label, style)
        self.icon_style.setIconSize(QSize(20, 20))
        self.icon_style.setCurrentIndex(self.icon_style.findData(appmark.style_setting()))
        self.icon_style.setMinimumWidth(110)
        self.icon_style.currentIndexChanged.connect(self._icon_style_picked)
        col.addWidget(setting(self.tr("App icon"),
                              self.tr("The mouse on a black tile or a white one, on the taskbar and in the tray."),
                              self.icon_style))
        col.addWidget(line())
        to_about = LinkButton(self.tr("Updates in About") + "  ›")
        to_about.clicked.connect(lambda: self.open_about and self.open_about())
        self.update_row = setting(self.tr("Updates"), "", to_about)
        col.addWidget(self.update_row)
        left.addWidget(general)

        picture, col = section(self.tr("Mouse picture"), "image")
        self.picture_btn = QPushButton()
        self.picture_btn.setObjectName("Quiet")
        self.picture_btn.setIcon(theme.icon("download"))
        self.picture_btn.clicked.connect(self._toggle_photo)
        self.picture_row = setting(self.tr("Logitech's photo of your mouse"), "", self.picture_btn)
        self.picture = self.picture_row.detail
        col.addWidget(self.picture_row)
        self.view.photoChanged.connect(self.refresh)
        left.addWidget(picture)
        left.addStretch()

        memory, col = section(self.tr("Onboard memory"), "file-down")
        self.onboard = Switch()
        self.onboard.setChecked(state.onboard)
        self.onboard.clicked.connect(self._onboard_clicked)
        self.onboard_row = setting(self.tr("ON-BOARD memory"), "", self.onboard)
        col.addWidget(self.onboard_row)
        col.addWidget(line())
        self.confirm_main = Switch()
        self.confirm_main.setChecked(settings.load().get("confirm_main_buttons", True))
        self.confirm_main.toggled.connect(lambda on: settings.update(confirm_main_buttons=on))
        col.addWidget(setting(self.tr("Ask before changing the primary and secondary buttons"),
                              self.tr("G1 and G2, the left and right buttons."), self.confirm_main))
        self.erase_line = line()
        col.addWidget(self.erase_line)
        self.erase_btn = QPushButton(self.tr("Erase…"))
        self.erase_btn.setObjectName("Danger")
        self.erase_btn.clicked.connect(self._erase)
        # Onboard slots only: shown with ON-BOARD memory on
        self.erase_row = setting(self.tr("Erase onboard profiles"),
                                 self.tr("Empties onboard profile slots. A backup is saved first."), self.erase_btn)
        col.addWidget(self.erase_row)
        right.addWidget(memory)
        state.onboardChanged.connect(self.refresh)

        # Windows Mode: how long a profile stays loaded to edit without a change or a click
        from ..rules_engine import EDIT_TIMEOUT_CHOICES, edit_timeout_min
        self.edit_mode, col = section(self.tr("Edit mode"), "timer")
        self.edit_timeout = QComboBox()
        for minutes in EDIT_TIMEOUT_CHOICES:
            self.edit_timeout.addItem(self.tr("{minutes} min").format(minutes=QLocale().toString(minutes)), minutes)
        self.edit_timeout.setCurrentIndex(self.edit_timeout.findData(edit_timeout_min()))
        self.edit_timeout.setMinimumWidth(110)
        self.edit_timeout.currentIndexChanged.connect(self._edit_timeout_picked)
        col.addWidget(setting(self.tr("Edit mode ends after"),
                              self.tr("A profile loaded to edit (the EDITING chip) goes back to the rules' "
                                      "profile after this long without a change or a click in G502 Hub. If it "
                                      "has unsaved changes, you're asked first."), self.edit_timeout))
        right.addWidget(self.edit_mode)

        right.addStretch()
        self.updates.changed.connect(self._show_update_line)
        self._show_update_line()

    def _show_update_line(self):
        u = self.updates
        text = (self.tr("G502 Hub {version} is out (you have {current}).").format(version=u.latest.version, current=about.VERSION)
                if u.available else
                self.tr("G502 Hub {version} is the latest version.").format(version=about.VERSION) if u.latest else
                self.tr("You have G502 Hub {version}.").format(version=about.VERSION))
        self.update_row.detail.setText(text)

    def _lang_changed(self, idx):
        code = self.lang_box.itemData(idx)
        if code != get_current_language():
            settings.update(language=code)
        # "System Default" can be the language already on screen
        changed = effective_language(code) != effective_language(self.start_lang)
        self.lang_hint.setVisible(changed)
        if changed and self.restart_app and QMessageBox.question(
                self.panel, self.tr("Restart G502 Hub?"),
                self.tr("The new language shows after a restart. Restart now?")) == QMessageBox.StandardButton.Yes:
            self.restart_app()

    def refresh(self):
        ready = self.view.skin.ready
        photo_desc = self.tr("Logitech's product photo of the {model}. It's their image, so G502 Hub doesn't include "
                             "it: it was downloaded from logitechg.com the first time the app saw this mouse, and is "
                             "kept in {path}.")
        home = os.path.expanduser("~")
        path = str(photo.DATA_DIR)
        path = "~" + path[len(home):] if path.startswith(home + os.sep) else path
        self.picture.setText(self.tr("Downloaded once from logitechg.com and kept in {path}.").format(path=path)
                             if ready else self.view.skin.message)
        self.picture_row.setToolTip(photo_desc.format(model=self.view.model, path=photo.DATA_DIR) if ready else "")
        self.picture_btn.setText(self.tr("Downloading…") if self.view.fetcher.busy else self.tr("Download again"))
        self.picture_btn.setEnabled(not self.view.fetcher.busy)
        self.onboard.setChecked(self.state.onboard)
        self.onboard_row.detail.setText(
            self.tr("On: the profiles are the mouse's own slots, and changes go to the mouse right away.")
            if self.state.onboard else
            self.tr("Off (Windows Mode): the profiles are saved on this PC. The one in use is copied into "
                    "slot 1 of the mouse when it's loaded or saved."))
        for w in (self.erase_line, self.erase_row):
            w.setVisible(self.state.onboard)
        self.edit_mode.setVisible(not self.state.onboard)  # edit mode is Windows Mode's

    def _edit_timeout_picked(self, _index):
        settings.update(edit_timeout_min=self.edit_timeout.currentData())
        if self.edit_timeout_changed is not None:
            self.edit_timeout_changed()

    def _onboard_clicked(self, on):
        if self.toggle_onboard is not None:
            self.toggle_onboard(on)
        else:
            self.state.set_onboard(on)
        self.onboard.setChecked(self.state.onboard)  # stays put if Cancel was picked

    def _erase(self):
        if not self.state.connected or self.state.directory is None:
            return
        dialog = EraseDialog(self.state, self.panel)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.state.erase_slots(dialog.slots())

    def _icon_style_picked(self):
        style = self.icon_style.currentData()
        settings.update(icon_style=style)
        if self.icon_style_changed:
            self.icon_style_changed(style)

    def _animate_icon(self, on):
        settings.update(animate_icon=on)
        if self.animate_icon_changed:
            self.animate_icon_changed(on)

    def _toggle_photo(self):
        self.view.fetch_photo()
        self.refresh()


class EraseDialog(QDialog):
    """Pick the onboard profile slots to erase. At least one has to stay."""

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.setWindowTitle(self.tr("Erase onboard memory"))
        self.setMinimumWidth(420)
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 16)
        col.setSpacing(8)
        col.addWidget(QLabel(self.tr("Pick the profile slots to erase.")))
        self.boxes = []
        for n, profile in enumerate(state.profiles, 1):
            name = "" if n in state.empty else profile.label
            text = f"{n} · {name}" if name else QCoreApplication.translate("MainWindow", "Profile {n}").format(n=n)
            box = QCheckBox(text)
            box.toggled.connect(self._picked)
            col.addWidget(box)
            self.boxes.append(box)
        self.keep_one = QLabel(self.tr("Keep at least one profile."))
        self.keep_one.setObjectName("Muted")
        self.keep_one.hide()
        col.addWidget(self.keep_one)
        col.addSpacing(8)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.erase = buttons.addButton(self.tr("Erase"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.erase.setObjectName("Danger")
        self.erase.setEnabled(False)
        buttons.accepted.connect(self._confirm)
        buttons.rejected.connect(self.reject)
        col.addWidget(buttons)

    def slots(self):
        return [n for n, box in enumerate(self.boxes, 1) if box.isChecked()]

    def _picked(self):
        picked, every = len(self.slots()), len(self.boxes)
        self.keep_one.setVisible(picked == every)
        self.erase.setEnabled(0 < picked < every)

    def _confirm(self):
        if not self.erase.isEnabled():
            return
        text = self.tr("Erase the selected profile slots? Only the backup saved first can bring them back.")
        if QMessageBox.warning(self, self.windowTitle(), text, QMessageBox.StandardButton.Yes |
                               QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == \
                QMessageBox.StandardButton.Yes:
            self.accept()
