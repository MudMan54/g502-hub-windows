"""Main window: top bar, navigation rail, mouse view and page panels."""

import os
import sys
import time

from PySide6.QtCore import (QByteArray, QCoreApplication, QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, Qt,
                            QTimer, QUrl)
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QSystemTrayIcon, QTextEdit, QVBoxLayout, QWidget)

from .. import about, pcprofiles, settings, winplat
from ..device import saved_leds
from ..keylabels import KeyLabels
from . import appicons, appmark, labels, pcactions, system, theme, unsaved
from ..pcprofiles import DEFAULT as DEFAULT_PROFILE
from .collector import MainThreadCollector
from .chrome import (ONBOARD_RED, Backdrop, BatteryPill, DeviceCard, DeviceChip, HelpButton, Mark, Menu, ProfilePill,
                     RailAction, RailButton, RailMarker, Readout, ScrollHint, Toast, UpdatePill, connection_text)
from .i18n import setup_translation
from .live import LiveLighting
from .lua_engine import LuaEngine
from .macro_engine import MacroEngine
from .mouse_view import MouseView
from .pages.about import AboutPage
from .pages.assignments import AssignmentsPage
from .pages.games import GamesPage
from .pages.lighting import LightingPage
from .pages.macros import MacrosPage
from .pages.profiles import ProfilesPage
from .pages.scripts import ScriptsPage
from .pages.sensitivity import SensitivityPage
from .pages.settings import SettingsPage
from .doneediting import DoneEditingCard
from .rules_engine import RulesEngine
from .widgets import ElideLabel
from .state import MouseState
from .tour import Step, Tour
from .updates import Updates

STATUS_CLEAR_MS = {"ok": 5000, "info": 12000, "brief": 3000}  # brief: a profile switched as an app came to the front
SLIDE_MS = 180  # Discard and Save sliding in
QWIDGETSIZE_MAX = (1 << 24) - 1
LED_RESYNC_S = 15 * 60  # the picture's color cycle and the mouse's drift apart this slowly  # errors and work in progress stay until replaced

# The rail, top to bottom. What's saved in the profile comes first, Lighting third, so a mouse
# without lights loses it without moving the others; then what the app does while it runs; then
# the app itself, pinned to the bottom.
RAIL = (SensitivityPage, AssignmentsPage, LightingPage, ProfilesPage, MacrosPage, ScriptsPage, GamesPage, SettingsPage,
        AboutPage)
RAIL_DIVIDER_AFTER = ProfilesPage
RAIL_BOTTOM = (SettingsPage, AboutPage)
RAIL_COMPACT_BELOW = 720  # a window this low gets shorter rail buttons
PANEL_WIDTH = 440  # the settings column


class Searching(QWidget):
    """The mouse, dark, inside a searching pulse; a moon on it while a wireless one sleeps."""

    def __init__(self, view=None):
        super().__init__()
        self.view = view
        self.asleep = False
        self.setFixedSize(320, 320)

    def paintEvent(self, _):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QColor, QPainter, QPen
        from .chrome import glow
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        c = QPointF(160, 160)
        tint = theme.FAINT if self.asleep else theme.ACCENT
        for r, alpha in ((159, 0.10), (123, 0.18), (87, 0.30)):
            col = QColor(tint)
            col.setAlphaF(alpha)
            p.setPen(QPen(col, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r, r)
        if not self.asleep:
            pen = QPen(QColor(theme.ACCENT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(c.x() - 123, c.y() - 123, 246, 246), 90 * 16, -70 * 16)
        skin = self.view.skin if self.view is not None else None
        if skin is not None and skin.ready:
            w, h = skin.photo.size
            scale = 234 / h
            p.save()
            p.setOpacity(0.45 if self.asleep else 0.55)
            p.translate(c.x() - w * scale / 2, c.y() - h * scale / 2)
            p.scale(scale, scale)
            p.drawImage(0, 0, skin.base)
            p.restore()
        else:
            p.drawPixmap(136, 136, theme.icon("assignments", color=theme.FAINT, size=48).pixmap(48, 48))
        if self.asleep:
            moon = QPointF(232, 70)
            glow(p, moon, 40, theme.MUTED, 0.25)
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.setBrush(QColor("#151821"))
            p.drawEllipse(moon, 28, 28)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.TEXT))
            p.drawEllipse(moon, 11, 11)
            p.setBrush(QColor("#151821"))
            p.drawEllipse(QPointF(moon.x() + 6, moon.y() - 5), 10, 10)


class Placeholder(QWidget):
    """What the window shows until a mouse is connected, or while a wireless one sleeps."""

    def __init__(self, view=None):
        super().__init__()
        col = QVBoxLayout(self)
        col.setSpacing(0)
        col.addStretch()
        self.art = Searching(view)
        col.addWidget(self.art, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addSpacing(20)
        self.title = QLabel(self.tr("Connect your mouse"))
        self.title.setObjectName("EmptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.title)
        col.addSpacing(10)
        self.hint = QLabel(self.tr("Plug in its cable or its receiver. A wireless mouse may need a nudge to wake up."))
        self.hint.setObjectName("Lead")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setWordWrap(True)
        col.addWidget(self.hint)
        col.addSpacing(8)
        self.detail = QLabel(self.tr("Looking for the mouse…"))
        self.detail.setObjectName("Faint")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        col.addWidget(self.detail)
        col.addSpacing(18)
        from .. import device
        self.models = QWidget()  # the mice it knows: the G502s, then the Proteus ones on a second row
        rows = QVBoxLayout(self.models)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        for proteus in (False, True):
            chips = QHBoxLayout()
            chips.setSpacing(6)
            chips.addStretch()
            for m in device.ALL_MODELS:
                if ("Proteus" in m.name) == proteus:
                    chip = QLabel(m.name.removeprefix("G502 ") if proteus else m.name)
                    chip.setObjectName("ModelChip")
                    chips.addWidget(chip)
            chips.addStretch()
            rows.addLayout(chips)
        col.addWidget(self.models)
        self.last_seen = QLabel()
        self.last_seen.setObjectName("ModelChip")
        self.last_seen.hide()
        col.addWidget(self.last_seen, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addStretch()
        col.setContentsMargins(48, 0, 48, 40)

    def show_asleep(self, model, battery=None, since=None):
        """A wireless mouse that went to sleep: say so, and what it had left."""
        asleep = model is not None
        self.art.asleep = asleep
        self.art.update()
        self.models.setVisible(not asleep)
        self.detail.setVisible(not asleep)
        if asleep:
            self.title.setText(self.tr("Your {model} is asleep").format(model=model))
            self.hint.setText(self.tr("Move it or click a button to wake it up. Everything you set is saved on the mouse."))
            if battery is not None:
                minutes = max(0, round((time.time() - since) / 60)) if since else 0
                self.last_seen.setText(self.tr("{percent} % when it went to sleep, {minutes} min ago").format(
                    percent=battery[0], minutes=minutes))
            self.last_seen.setVisible(battery is not None)
        else:
            self.title.setText(self.tr("Connect your mouse"))
            self.hint.setText(self.tr("Plug in its cable or its receiver. A wireless mouse may need a nudge to wake up."))
            self.last_seen.hide()


class ActivityWatch(QObject):
    """Clicks, key presses and wheel turns anywhere in G502 Hub: edit mode's time starts over."""

    KINDS = (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel)

    def __init__(self, note, parent=None):
        super().__init__(parent)
        self.note = note

    def eventFilter(self, obj, event):
        if event.type() in self.KINDS:
            self.note()
        return False


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # A new install has no settings file yet: that's when the tour shows by itself
        self._first_run = not settings.PATH.exists()
        self._tour = None
        self.setWindowTitle("G502 Hub")
        self.resize(1280, 800)
        self.setMinimumSize(980, 640)
        # Where you left it: size, monitor, maximized (saved a moment after it moves, and on closing)
        self._position_timer = QTimer(self, singleShot=True, interval=POSITION_SAVE_MS,
                                      timeout=self._remember_position)
        self._saved_position = None  # what it opened with, and its monitor (kept to while it settles)
        self._placed_on = None
        self._settling = False
        self._restore_position()
        self.state = MouseState()
        self.live = LiveLighting(self.state)
        self.rules = RulesEngine(self.state, self.live)
        self.done_card = DoneEditingCard()
        self.done_card.answered.connect(self._done_answered)
        self.rules.askDone.connect(self._ask_done)
        self.rules.askTimedOut.connect(lambda editing, wanted: self.done_card.ask(
            editing, wanted, self.state.has_pending, near=self, timed_out=True))
        self.rules.editTimedOut.connect(lambda editing: self.state.status.emit("ok", self.tr(
            "Edit mode timed out: “{name}” is done, and the rules pick the profile again").format(name=editing)))
        self.rules.askClosed.connect(self.done_card.hide)
        self._activity = ActivityWatch(self.rules.note_activity, self)
        QApplication.instance().installEventFilter(self._activity)
        self.rules.editingChanged.connect(self._fill_profile_box)
        self.rules.changed.connect(self._check_profile_picture)  # another rule, another program's icon
        appicons.notifier().changed.connect(lambda _name: self._fill_profile_box())
        self.keylabels = KeyLabels()
        self.macros = MacroEngine(self.state, self.keylabels)
        self.lua = LuaEngine(self.state, self.macros)
        self.view = MouseView()
        self.updates = Updates(self)
        self._shown_slot = None
        self._resumed = False

        # the rail runs the whole height, the mark at its top; the top bar and the pages sit beside it
        root = self.backdrop = Backdrop()
        self.setCentralWidget(root)
        frame = QHBoxLayout(root)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._top_bar())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        col.addLayout(body, 1)

        self._page_extra = {AssignmentsPage: (self.macros,), LightingPage: (self.live,), MacrosPage: (self.macros,),
                            GamesPage: (self.rules,), ScriptsPage: (self.lua,), SettingsPage: (self.updates,), AboutPage: (self.updates,)}
        # Pages are built the first time they open: most of the window's memory, and the app often
        # runs for days in the tray without opening them
        self.pages = [None] * len(RAIL)
        bottom = set(RAIL_BOTTOM)  # pinned to the bottom of the rail, like G HUB's gear
        divider_after = RAIL_DIVIDER_AFTER

        rail = self.rail = QWidget()
        rail.setObjectName("Rail")
        rail.setFixedWidth(96)
        rail_col = QVBoxLayout(rail)
        rail_col.setContentsMargins(4, 16, 4, 14)  # the mark centered on the top bar's height
        rail_col.setSpacing(4)
        self.mark = Mark()
        self.mark.setToolTip(self.tr("Windows Mode or ON-BOARD memory"))
        self.mark.set_onboard(self.state.onboard)
        self.mark.clicked.connect(self._mode_menu)
        rail_col.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_col.addSpacing(16)
        self.rail_group = QButtonGroup(self)
        bottom_buttons = []
        for i, kind in enumerate(RAIL):
            b = RailButton(kind.rail_title().replace("&", "&&"), kind.icon)  # a lone & would mark a shortcut key
            self.rail_group.addButton(b, i)
            if kind in bottom:
                bottom_buttons.append(b)
            else:
                rail_col.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            if kind is GamesPage:  # the ? for help, below GAMES & APPS
                self.help_btn = HelpButton()
                self.help_btn.setToolTip(self.tr("Help"))
                self.help_btn.clicked.connect(self._help_menu)
                rail_col.addSpacing(4)
                rail_col.addWidget(self.help_btn, 0, Qt.AlignmentFlag.AlignHCenter)
            if kind is divider_after:
                line = QFrame()
                line.setFixedSize(32, 1)
                line.setStyleSheet(f"background: {theme.BORDER};")
                rail_col.addSpacing(4)
                rail_col.addWidget(line, 0, Qt.AlignmentFlag.AlignHCenter)
                rail_col.addSpacing(4)
        rail_col.addStretch()
        # Windows Mode: Save and Load, above Settings
        self.save_action = RailAction(self.tr("Save"), "file-down")
        self.save_action.setToolTip(self.tr("Save the settings as a profile on this PC"))
        self.save_action.clicked.connect(self.save_profile_as)
        self.load_action = RailAction(self.tr("Load"), "file-up")
        self.load_action.setToolTip(self.tr("Load a profile saved on this PC"))
        self.load_action.clicked.connect(self.load_profile_file)
        for action in (self.save_action, self.load_action):
            rail_col.addWidget(action, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_col.addSpacing(6)
        for b in bottom_buttons:
            rail_col.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        self.rail_marker = RailMarker(rail)
        frame.addWidget(rail)
        frame.addLayout(col, 1)

        # G HUB layout: section rail, then the settings panel, then the device
        self.side = QStackedWidget()
        self.side.setObjectName("SidePanel")
        self.side.setFixedWidth(PANEL_WIDTH)
        for _ in RAIL:
            self.side.addWidget(QWidget())  # until the page is built
        body.addWidget(self.side)

        self.placeholder = Placeholder(self.view)
        self.center = QStackedWidget()
        self.center.setObjectName("Stage")
        self.center.addWidget(self.placeholder)
        self.center.addWidget(self.view)
        body.addWidget(self.center, 1)
        self.backdrop.stage = self.center
        self.toast = Toast(self.backdrop)

        self.rail_group.idClicked.connect(self.show_page)
        self._shortcuts = []
        for n in range(1, len(self.pages) + 1):  # Ctrl+1… opens the nth page shown in the rail
            shortcut = QShortcut(QKeySequence(f"Ctrl+{n}"), self)
            shortcut.activated.connect(lambda n=n: self._rail_shortcut(n))
            self._shortcuts.append(shortcut)
        self._show_profiles_button()
        self._status_timer = QTimer(self, singleShot=True, timeout=self._clear_status)
        self.view.clicked.connect(lambda key: self.page is not None and self.page.on_view_click(key))
        self.state.loaded.connect(self._loaded)
        self.state.activeChanged.connect(self._active_changed)
        self.state.profileEdited.connect(self._profile_edited)
        self.state.status.connect(self._status)
        self.state.connectedChanged.connect(self._connected)
        self.state.ledsSynced.connect(lambda: self.view.set_epochs(self.state.led_epoch))
        self.state.batteryChanged.connect(self._show_battery)
        self.state.pendingChanged.connect(self._show_pending)
        self.state.pcChanged.connect(self._fill_profile_box)
        self.state.onboardChanged.connect(self._onboard_changed)
        write_key = QShortcut(QKeySequence("Ctrl+S"), self)
        write_key.activated.connect(lambda: self.editing_profile() and self._save_changes())
        self.live.colors.connect(self.view.set_live)
        self.live.colors.connect(self._live_notes)
        self._live_color_at = 0.0
        self._live_color = None  # the logo's color while a live effect or a rule drives the lights
        self._light_timer = QTimer(self, singleShot=True, interval=300, timeout=self._sync_light)
        self.live.colors.connect(self._live_light)
        self.live.status.connect(self._status)
        self.tray = self._make_tray()
        self.icon_animator = appmark.IconAnimator(self, self.tray, appmark.style_setting())  # the running mouse
        self.icon_animator.set_running(settings.load().get("animate_icon", True))
        # A pop-up from the tray icon when the profile switches (the last one, once switching settles)
        self._seen_profile = None
        self._popup_timer = QTimer(self, singleShot=True, interval=PROFILE_POPUP_DELAY_MS,
                                   timeout=self._announce_profile)
        # The tray icon's menu and pop-up say which profile and rule are on
        for signal in (self.rules.changed, self.rules.editingChanged, self.state.pcChanged,
                       self.state.connectedChanged, self.state.activeChanged, self.state.onboardChanged):
            signal.connect(self._update_tray_status)
        self._update_tray_status()
        self.rules.start()
        self.restarting = False
        self.updates.changed.connect(self._update_found)
        self.updates.changed.connect(self._show_update_signs)
        QTimer.singleShot(15_000, self.updates.check_if_due)  # once startup has settled
        self._update_timer = QTimer(self, interval=3_600_000, timeout=self.updates.check_if_due)
        self._update_timer.start()  # the app can run in the tray for days
        self.rail_group.button(0).setChecked(True)
        self.side.setCurrentIndex(0)  # built when the window first shows
        self._connected(False)
        self.state.start()
        self._warn_ghub()

    def _top_bar(self):
        """The mouse on the left, the profile in the middle (as in G HUB), what it's doing on the right."""
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(72)
        row = QHBoxLayout(bar)
        row.setContentsMargins(32, 0, 20, 0)  # the chip lines up with the page's title below it
        left = QHBoxLayout()
        self.device_chip = DeviceChip()
        self.device_chip.set_build(labels.build_line())
        self.device_chip.setToolTip(self.tr("The mouse, and how it's connected") + "\n" + self.tr(
            "G502 Hub {version}, built {date}").format(version=about.VERSION, date=labels.build_date()))
        self.device_chip.clicked.connect(self._device_menu)
        left.addWidget(self.device_chip)
        left.addStretch()
        row.addLayout(left, 1)
        self.profile_box = ProfilePill()
        self.profile_box.setToolTip(self.tr("Active onboard profile"))
        self.profile_box.clicked.connect(self._profile_menu)
        self.profile_box.rightClicked.connect(self._profile_box_actions)
        row.addWidget(self.profile_box)
        # Windows Mode: a profile loaded to edit that isn't the active rule's
        self.editing_chip = QPushButton()
        self.editing_chip.setObjectName("EditingChip")
        self.editing_chip.setIcon(theme.icon("check", color=theme.AMBER, active=theme.AMBER))
        self.editing_chip.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # the check after the words
        self.editing_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.editing_chip.setToolTip(self.tr("Click when you're done editing: the active rule's profile loads"))
        self.editing_chip.clicked.connect(self.done_editing)
        self.editing_chip.hide()
        row.addSpacing(8)
        row.addWidget(self.editing_chip)
        right = QHBoxLayout()
        right.setSpacing(10)
        right.addStretch(1)
        self.status_icon = QLabel()  # ✓ saved, ! a problem, just before the words
        self.status_icon.setFixedSize(16, 16)
        self.status_icon.hide()
        status = QHBoxLayout()
        status.setSpacing(6)
        status.addWidget(self.status_icon)
        self.status_label = ElideLabel()  # as wide as its text, shorter (with "…") when there's no room
        self.status_label.setObjectName("Status")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        status.addWidget(self.status_label)
        right.addLayout(status)
        # While a profile is edited: what's waiting, and Discard (yellow) and Save (dark red), with the DPI
        # and battery out of the way to make room
        self.discard_btn = QPushButton(self.tr("Discard"))
        self.discard_btn.setObjectName("Discard")
        self.discard_btn.setIcon(theme.icon("undo-2", color="#000000", active="#000000", size=16))
        self.discard_btn.setToolTip("Esc")
        self.discard_btn.clicked.connect(self._discard_changes)
        self.discard_btn.hide()
        self.write_btn = QPushButton(self.tr("Write to mouse"))
        self.write_btn.setObjectName("Save")
        self.write_btn.setIcon(theme.icon("file-down", color="#ffffff", active="#ffffff", size=16))
        self.write_btn.setToolTip("Ctrl+S")
        self.write_btn.clicked.connect(self._save_changes)
        self.write_btn.hide()
        self.edit_buttons = QWidget()  # Discard and Save, sliding in from the right while editing
        both = QHBoxLayout(self.edit_buttons)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(8)
        both.addWidget(self.discard_btn)
        both.addWidget(self.write_btn)
        self.edit_buttons.hide()
        self._slide = QPropertyAnimation(self.edit_buttons, b"maximumWidth", self)
        self._slide.setDuration(SLIDE_MS)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.finished.connect(lambda: self.edit_buttons.setMaximumWidth(QWIDGETSIZE_MAX))
        right.addWidget(self.edit_buttons)
        right.addSpacing(6)
        self.live_dpi = Readout()
        self.live_dpi.hide()
        right.addWidget(self.live_dpi)
        self.battery = BatteryPill()
        self.battery.hide()
        right.addWidget(self.battery)
        self.update_pill = UpdatePill()
        self.update_pill.setToolTip(self.tr("See what's new and how to update"))
        self.update_pill.clicked.connect(lambda: self.open_page(AboutPage))
        self.update_pill.hide()
        right.addWidget(self.update_pill)
        row.addLayout(right, 1)
        return bar

    def _popup(self, menu, widget, align_right=False, beside=False):
        """Open a menu just under a top-bar control (beside: to the right of a rail button)."""
        menu.adjustSize()
        if beside:
            menu.popup(widget.mapToGlobal(QPoint(widget.width() + 8, 0)))
        else:
            x = widget.width() - menu.sizeHint().width() if align_right else 0
            menu.popup(widget.mapToGlobal(QPoint(x, widget.height() + 6)))
        self._menu = menu  # kept until the next one

    def _profile_menu(self):
        s = self.state
        menu = Menu(self)
        if not s.onboard:
            self._pc_profile_menu(menu)
            return
        menu.caption(self.tr("On the mouse"))
        entries = s.directory.entries if s.directory else []
        for n, (profile, entry) in enumerate(zip(s.profiles, entries), 1):
            name = profile.label or self.tr("Profile {n}").format(n=n)
            cycle = self.tr("In the G9 cycle") if entry.enabled else self.tr("Not in the G9 cycle")
            sub = self.tr("{cycle} · {hz} Hz").format(cycle=cycle, hz=profile.report_rate_hz)
            menu.row(f"{n} · {name}", lambda n=n: s.activate(n), sub=sub, color=self._profile_color(profile),
                     checked=n == s.active_slot,
                     picture=appicons.profile_icon(r for r in self.rules.mode_rules() if r.slot == n))
        menu.addSeparator()
        menu.row(self.tr("Manage profiles"), lambda: self.open_page(ProfilesPage), icon="profiles")
        self._popup(menu, self.profile_box)

    def _pc_profile_menu(self, menu):
        """Windows Mode: the profiles saved on this PC, nothing else, each with the rules that load
        it. Pick one to edit it; right-click one for Rename, Duplicate, Export and Delete."""
        s = self.state
        menu.caption(self.tr("Windows Mode"))
        for name in s.pc_names:
            current = name == s.pc_current
            ruled = name == self.rules.rule_profile
            parts = ([self.tr("In use")] if current and (ruled or self.rules.rule_profile is None) else
                     [self.tr("Editing")] if current else [self.tr("Active rule")] if ruled else [])
            parts.append(", ".join(self.tr("{rule} (default)").format(rule=labels.rule_name(r))
                                   if r.profile == name else labels.rule_name(r) for r in self.rules.rules_with(name)))
            if current and s.has_pending:
                parts.append(self.tr("unsaved changes"))
            sub = " · ".join(parts)
            menu.row(name, lambda n=name: unsaved.switch_to(self, s, n), sub=sub, checked=current,
                     color=self._profile_color(s.profile(1)) if current and s.profiles else None,
                     picture=appicons.profile_icon(sorted(self.rules.rules_with(name), key=lambda r: r.profile != name)),
                     on_right=lambda pos, n=name: self._pc_profile_actions(menu, n, pos))
        if not s.pc_names:
            menu.row(self.tr("No saved profiles yet"))
        self._popup(menu, self.profile_box)

    def _profile_box_actions(self, pos):
        """Right-click on the Profile window (Windows Mode): New profile…"""
        s = self.state
        if s.onboard or not s.connected:
            return
        actions = Menu(self)
        actions.row(self.tr("New profile…"), lambda: pcactions.new_profile(self, s), icon="plus",
                    sub=self.tr("With the mouse's factory settings"))
        actions.popup(pos)
        self._actions_menu = actions

    def _pc_profile_actions(self, menu, name, pos):
        """Right-click on a saved profile in the Profile drop-down."""
        s = self.state
        actions = Menu(self)
        actions.row(self.tr("New profile…"), lambda: (menu.close(), pcactions.new_profile(self, s)), icon="plus")
        actions.addSeparator()
        actions.caption(name)
        fixed = name == DEFAULT_PROFILE
        rename = actions.row(self.tr("Rename…"), lambda: (menu.close(), pcactions.rename(self, s, name)), icon="macros")
        rename.setEnabled(not fixed)
        actions.row(self.tr("Duplicate"), lambda: (menu.close(), pcactions.duplicate(self, s, name)), icon="copy")
        actions.row(self.tr("Export to a file…"), lambda: (menu.close(), pcactions.export(self, s, name)), icon="folder")
        actions.addSeparator()
        delete = actions.row(self.tr("Delete"), lambda: (menu.close(), pcactions.delete(self, s, name)),
                             icon="trash", danger=True)
        delete.setEnabled(not fixed and name != s.pc_current)
        actions.popup(pos)
        self._actions_menu = actions

    def save_profile_as(self):
        """Save (the rail, Windows Mode): the settings as a profile on this PC, under the name of
        the one in use or another. Another name becomes the profile in use."""
        s = self.state
        if s.onboard or not s.connected:
            return
        name = unsaved.ask_name(self, s, self.tr("Save profile"), s.pc_current or self.tr("My profile"))
        if name:
            s.pc_save(name)

    def load_profile_file(self):
        """Load (the rail, Windows Mode): a profile from this PC's profiles folder, or a file from
        elsewhere (added to the folder), asking about unsaved changes first."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from .. import sharing
        s = self.state
        if s.onboard or not s.connected:
            return
        folder = pcprofiles.folder()
        folder.mkdir(parents=True, exist_ok=True)
        title = self.tr("Load a profile")
        path, _ = QFileDialog.getOpenFileName(self, title, str(folder), self.tr("G502 Hub profiles (*{suffix})")
                                              .format(suffix=pcprofiles.SUFFIX))
        if not path:
            return
        name = pcprofiles.in_folder(path)
        if name is None:
            try:
                name = s.pc_import(path)
            except (OSError, UnicodeDecodeError, ValueError, sharing.ShareError) as e:
                QMessageBox.warning(self, title, self.tr("Couldn't load {filename}: {error}").format(
                    filename=path.replace("\\", "/").rsplit("/", 1)[-1], error=e))
                return
        else:
            s.pc_refresh()
        unsaved.switch_to(self, s, name)

    def done_editing(self):
        """The Editing chip: done editing the profile loaded to edit (unsaved changes: Save,
        Discard or Cancel first); the active rule's profile loads."""
        from PySide6.QtWidgets import QMessageBox
        s = self.state
        editing = self.rules.editing
        if editing is not None and s.has_pending:
            box = QMessageBox(QMessageBox.Icon.Question, self.tr("Done editing"),
                              self.tr("Are you done editing “{name}”? It has unsaved changes.").format(name=editing),
                              QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                              | QMessageBox.StandardButton.Cancel, self)
            box.setDefaultButton(QMessageBox.StandardButton.Save)
            answer = box.exec()
            if answer == QMessageBox.StandardButton.Save:
                s.write_now()
            elif answer == QMessageBox.StandardButton.Discard:
                s.discard_changes(reload=False)
            else:
                return
        self.rules.finish_editing()

    def _ask_done(self, editing, rules_profile):
        """G502 Hub lost the front while a profile was loaded to edit: ask, without taking the focus."""
        self.done_card.ask(editing, rules_profile, self.state.has_pending, near=self)

    def _done_answered(self, choice):
        s = self.state
        if choice == "keep":
            self.rules.keep_editing()
            return
        if choice == "save":
            s.write_now()
        elif choice == "discard":
            s.discard_changes(reload=False)
        self.rules.finish_editing()

    def _mode_menu(self):
        """The G502 Hub mark: Windows Mode (profiles saved on this PC) or ON-BOARD memory."""
        s = self.state
        menu = Menu(self)
        menu.caption(self.tr("Profiles"))
        menu.row(self.tr("Windows Mode"), lambda: self.toggle_onboard(False), checked=not s.onboard,
                 sub=self.tr("Saved on this PC, picked by your rules"), color=theme.ACCENT)
        menu.row(self.tr("ON-BOARD memory"), lambda: self.toggle_onboard(True), checked=s.onboard,
                 sub=self.tr("The mouse's own profiles"), color=ONBOARD_RED)
        menu.adjustSize()
        menu.popup(self.mark.mapToGlobal(QPoint(self.mark.width() + 8, 0)))
        self._menu = menu

    def toggle_onboard(self, on):
        """Windows Mode (off) or ON-BOARD memory (on), from the G502 Hub mark or Settings."""
        s = self.state
        if on == s.onboard:
            return
        if not self._pages_can_leave():
            self._onboard_changed(s.onboard)  # put the switch back
            return
        if on and not unsaved.resolve(self, s, self.tr("turning ON-BOARD memory on")):
            self._onboard_changed(s.onboard)  # put the switch back
            return
        s.set_onboard(on)

    def _onboard_changed(self, _on=None):
        self.mark.set_onboard(self.state.onboard)
        self._show_profiles_button()
        if self.state.connected:
            self.device_chip.show_mouse(self.state.model, self._connection_line(), self.state.connection, "ok")
        self._fill_profile_box()
        self._show_pending(self.state.has_pending)
        if self.page is not None:
            self.page.refresh()

    def _profile_color(self, profile):
        """The color a profile shows on the mouse's logo: the one its dot wears in menus and pills."""
        if not self.state.zones or not profile.leds:
            return theme.ACCENT
        led = profile.leds[-1]
        if led.effect in (0x01, 0x0A) and any(led.color):
            return "#" + bytes(led.color).hex()
        return theme.ACCENT

    def _device_menu(self):
        s = self.state
        if not s.connected:
            return
        menu = Menu(self)
        menu.widget(DeviceCard(s.model, (s.connection, self._connection_line()), s.battery, []))
        menu.addSeparator()
        menu.row(self.tr("Back up the mouse now"), self._backup_now, icon="shield")
        menu.row(self.tr("Restore a backup…"), self._restore_backup, icon="history")
        menu.row(self.tr("Open the backups folder"), lambda: self.page_of(ProfilesPage)._open_folder(), icon="folder")
        menu.addSeparator()
        menu.row(self.tr("Copy details for a bug report"),
                 lambda: (self.page_of(AboutPage)._copy(),
                          self._status("ok", self.tr("Copied. Paste it into your bug report."))), icon="copy")
        self._popup(menu, self.device_chip)

    def _restore_backup(self):
        if self.state.onboard:
            self.open_page(ProfilesPage)  # the slots it restores, beside the dialog
        self.page_of(ProfilesPage)._restore()

    def _backup_now(self):
        self._status("busy", self.tr("Backing up…"))
        self.state.backup_now(lambda path, e: self._status("error", self.tr("Backup failed: {error}").format(error=e))
                              if e else self._status("ok", self.tr("Saved a backup of the mouse")))

    def _help_menu(self):
        menu = Menu(self)
        tour = menu.row(self.tr("Take the tour"), self.start_tour, icon="play")
        tour.setEnabled(self.state.connected)
        if about.repo_url():
            menu.row(self.tr("Report a bug"), lambda: QDesktopServices.openUrl(QUrl(about.repo_url() + "/issues")),
                     icon="bug")
        menu.row(self.tr("Website and guides"), lambda: QDesktopServices.openUrl(QUrl(about.guide_url())), icon="globe")
        menu.addSeparator()
        menu.row(self.tr("About G502 Hub"), lambda: self.open_page(AboutPage), icon="about")
        self._popup(menu, self.help_btn, beside=True)

    def _connection_line(self):
        s = self.state
        if not s.onboard:
            return self.tr("{connection} · profiles on this PC").format(connection=connection_text(s.connection))
        return self.tr("{connection} · onboard memory").format(connection=connection_text(s.connection))

    @property
    def page(self):
        """The page shown, or None before it's been built."""
        return self.pages[self.side.currentIndex()]

    def page_at(self, i):
        """The page at rail position i, built (and wired to the window) the first time it's asked for."""
        page = self.pages[i]
        if page is None:
            kind = RAIL[i]
            page = self.pages[i] = kind(self.state, self.view, self.keylabels, *self._page_extra.get(kind, ()))
            current = self.side.currentIndex()
            stub = self.side.widget(i)
            self.side.insertWidget(i, page.panel)
            self.side.removeWidget(stub)
            stub.deleteLater()
            self.side.setCurrentIndex(current)
            if page.center is not None:
                self.center.addWidget(page.center)
            self._wire(page, i)
        return page

    def _hint_scrolling(self, page):
        """The page just opened: each of its scroll areas flashes its scrollbar toward what's out of
        sight, if anything is."""
        for part in (page.panel, page.center):
            if part is None:
                continue
            areas = part.findChildren(QScrollArea) + ([part] if isinstance(part, QScrollArea) else [])
            for area in areas:
                if not hasattr(area, "scroll_hint"):
                    area.scroll_hint = ScrollHint(area)
                area.scroll_hint.page_shown()

    def page_of(self, kind):
        return self.page_at(RAIL.index(kind))

    def _wire(self, page, i):
        """What a page asks of the window."""
        page.on_draft = self._show_pending  # editing on it: the top bar's Discard and Save
        if isinstance(page, ProfilesPage):
            page.open_editor = lambda: self.open_page(SensitivityPage)
        if isinstance(page, (MacrosPage, GamesPage)):
            page.toast = self.toast.show_message
        if isinstance(page, SensitivityPage):  # its draft: Discard and Save up top, a dot on its rail button
            page.on_pending = lambda on, b=self.rail_group.button(i): (setattr(b, "badge", on), b.update(),
                                                                       self._show_pending())
        if isinstance(page, AssignmentsPage):
            page.open_macros = lambda: self.open_page(MacrosPage)
        if isinstance(page, SettingsPage):
            page.toggle_onboard = self.toggle_onboard
            page.edit_timeout_changed = self.rules.timeout_changed  # a new length counts from now
        if isinstance(page, SettingsPage):
            page.restart_app = self.restart
            page.show_tour = self.start_tour
            page.open_about = lambda: self.open_page(AboutPage)
            page.animate_icon_changed = self.icon_animator.set_running
            page.icon_style_changed = self.icon_animator.set_style
        if isinstance(page, AboutPage):
            page.restart_app = self.restart

    def show_page(self, i):
        here = self.side.currentIndex()
        if i != here and self.page is not None and not self.page.can_leave():
            self.rail_group.button(here).setChecked(True)  # staying (a rule not saved with Done)
            return
        self.page_at(i)
        self.side.setCurrentIndex(i)
        self.rail_marker.follow(self.rail_group.button(i))
        self._sync_center()
        if self.state.connected or not self.page.needs_mouse:
            self.page.activate()
        self._hint_scrolling(self.page)

    def open_page(self, page_type):
        i = RAIL.index(page_type)
        self.rail_group.button(i).setChecked(True)
        self.show_page(i)

    def _sync_center(self):
        """With no mouse, only Settings and About open; the other pages wait for it."""
        kind, page = RAIL[self.side.currentIndex()], self.page
        center = page.center if page is not None else None
        usable = self.state.connected or not kind.needs_mouse
        self.side.setVisible(usable and not kind.full)
        if self.state.connected:
            self.center.setCurrentWidget(center or self.view)
        elif usable and center is not None:
            self.center.setCurrentWidget(center)  # About doesn't need the mouse
        else:
            self.center.setCurrentWidget(self.placeholder)
        self._sync_light()

    def _live_light(self, colors):
        """A live effect or a rule streams the lights' colors: the room takes the logo's, a few
        times a second at most (the backdrop is redrawn for each)."""
        logo = colors.get(1) or colors.get(0)
        color = logo.name() if logo is not None and logo.value() > 30 else None
        if color == self._live_color:
            return
        if color is not None and self._live_color is not None:
            # every change redraws the room: follow the live colors loosely, at most every 2 s
            a, b = QColor(color), QColor(self._live_color)
            near = abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) < 60
            if near or time.monotonic() - self._live_color_at < 2.0:
                return
        self._live_color, self._live_color_at = color, time.monotonic()
        if not self._light_timer.isActive():
            self._light_timer.start()

    def _live_notes(self, colors):
        """Under each light's name on the picture, what the live effect makes it follow."""
        from .live import EFFECT_NAMES, effect_name
        from .pages.lighting import SCREEN_AREAS
        kind = self.live.active
        notes = {}
        if colors and kind == "screen":
            areas = dict(SCREEN_AREAS)
            o = self.live.options["screen"]
            notes = {zone: QCoreApplication.translate("LightingPage", areas[o[key]])
                     for zone, key in ((0, "dpi_area"), (1, "logo_area")) if o.get(key) in areas}
        elif colors and kind:
            from ..rules import LIGHTING
            name = (effect_name(kind) if kind in EFFECT_NAMES else
                    QCoreApplication.translate("GamesPage", LIGHTING[kind]) if kind in LIGHTING else "")
            notes = {zone: name for zone in colors}
        self.view.set_notes(notes)

    def _sync_light(self):
        """The room light: the color the mouse's logo shows, around the mouse; a wash elsewhere."""
        s = self.state
        profile = s.profile() if s.connected else None
        color = self._profile_color(profile) if profile is not None else theme.ACCENT
        if self._live_color and s.zones:
            color = self._live_color
        on_mouse = self.center.currentWidget() is self.view
        self.backdrop.set_scene("mouse" if on_mouse else "page", color, 1.0 if s.zones else 0.75)
        self.view.set_ambient(color if s.zones else None)
        if profile is not None and s.zones and not isinstance(self.page, LightingPage):
            self.view.set_leds(saved_leds(profile, s.zones))  # lit as it is, on every page

    def _rail_buttons(self):
        """The rail's buttons that are shown, top to bottom (Lighting is hidden on a mouse without lights)."""
        return [self.rail_group.button(i) for i in range(len(self.pages)) if not self.rail_group.button(i).isHidden()]

    def _rail_shortcut(self, n):
        buttons = self._rail_buttons()
        if n <= len(buttons) and buttons[n - 1].isEnabled():
            buttons[n - 1].click()

    def _name_rail(self):
        for n, b in enumerate(self._rail_buttons(), 1):
            name = RAIL[self.rail_group.id(b)].rail_title().replace("&", "&&").capitalize()
            b.setToolTip(self.tr("{page}  (Ctrl+{n})").format(page=name, n=n))

    # ------------------------------------------------------------ state signals

    def _loaded(self):
        s = self.state
        self.view.set_layout(s.positions, bool(s.zones), s.photo, s.model)
        self._show_lighting(bool(s.zones))
        self.live.mouse_loaded()
        self._fill_profile_box()
        self._shown_slot = self.state.active_slot
        self._sync_center()
        if self.page is not None:
            self.page.activate()
        if not self._resumed:
            self._resumed = True
            self.live.resume()
            self.macros.sync()
            self.lua.sync()
        if self._first_run and self._tour is None and not settings.load().get("tour_done"):
            if self.isVisible():
                QTimer.singleShot(400, self.start_tour)  # once the window has its size and the page its data
            else:
                self._tour_pending = True  # started in the tray: wait until the window is opened

    def _active_changed(self):
        self._show_osd()
        self._fill_profile_box()
        self._sync_light()
        if self.state.active_slot != self._shown_slot:
            self._shown_slot = self.state.active_slot
            if self.page is not None:
                self.page.reset()
        elif self.page is not None:
            self.page.refresh()

    def _profile_edited(self, slot):
        if self.page is not None and (slot == self.state.active_slot or isinstance(self.page, (ProfilesPage, ScriptsPage))):
            self.page.refresh()
        self._fill_profile_box()
        self._sync_light()

    def _connected(self, connected):
        s = self.state
        self._show_pending(s.has_pending)  # held edits wait for the mouse to come back
        if connected:
            self.device_chip.show_mouse(s.model, self._connection_line(), s.connection, "ok")
        else:
            self.live_dpi.hide()
        if not connected and self._tour is not None:
            self._tour.cancel()
        self.device_chip.setEnabled(connected)
        for action in (self.save_action, self.load_action):
            action.setEnabled(connected)
        self._show_battery()
        self._show_away()
        for i, kind in enumerate(RAIL):
            self.rail_group.button(i).setEnabled(connected or not kind.needs_mouse)
        checked = self.rail_group.checkedButton()
        self.rail_marker.follow(checked if checked is not None and checked.isEnabled() else None, animate=False)
        self.profile_box.setVisible(connected)
        self.status_label.setVisible(connected)  # with no mouse, the middle of the window says why
        self.status_icon.setVisible(connected and not self.status_icon.isHidden())
        self._sync_center()

    def _show_away(self):
        """No mouse, or a wireless one asleep: the top bar and the middle of the window say which."""
        s = self.state
        if s.connected:
            return
        if s.asleep:
            kind = s.connection if s.connection != "cable" else "wireless"  # asleep: on a receiver
            self.device_chip.show_mouse(s.asleep, self.tr("{connection} · asleep").format(
                connection=connection_text(kind)), kind, "asleep")
            from .. import device
            model = next((m for m in device.ALL_MODELS if m.name == s.asleep), None)
            if model is not None and self.view.model != model.name:
                self.view.set_layout(model.positions, False, model.photo, model.name)  # its own picture
            if s.battery is not None:
                self.battery.show_battery(*s.battery)  # as it was when it went to sleep
                self.battery.show()
        else:
            self.device_chip.show_mouse(self.tr("No mouse"), self.tr("Looking for your mouse…"), "cable", "none")
        self.placeholder.show_asleep(s.asleep, s.battery, s.asleep_since)

    def _show_lighting(self, has_lights):
        """A mouse without RGB (the G502 X) gets no lighting page or live lighting."""
        lighting = RAIL.index(LightingPage)
        self.rail_group.button(lighting).setVisible(has_lights)
        self._name_rail()
        QTimer.singleShot(0, lambda: self.rail_marker.follow(self.rail_group.checkedButton(), animate=False))
        if not has_lights:
            if self.live.running:
                self.live.stop(remember=False)
            if self.side.currentIndex() == lighting:
                self.open_page(AssignmentsPage)

    def _show_profiles_button(self):
        """The Profiles page lists the mouse's own slots: only with ON-BOARD memory. Save and Load
        only in Windows Mode."""
        profiles = RAIL.index(ProfilesPage)
        self.rail_group.button(profiles).setVisible(self.state.onboard)
        for action in (self.save_action, self.load_action):
            action.setVisible(not self.state.onboard)
            action.setEnabled(self.state.connected)
        self._name_rail()
        QTimer.singleShot(0, lambda: self.rail_marker.follow(self.rail_group.checkedButton(), animate=False))
        if not self.state.onboard and self.side.currentIndex() == profiles:
            self.open_page(AssignmentsPage)

    def _show_battery(self):
        battery = self.state.battery if self.state.connected else None
        self.battery.setVisible(battery is not None and not self._making_room())
        if battery is not None:
            self.battery.show_battery(*battery)

    def _making_room(self):
        """The DPI and battery step aside for the text after the profile name: while anything is
        edited, and while news shows there (a rule taking over as an app comes to the front, Saved…)."""
        label = getattr(self, "status_label", None)
        return self.editing_profile() or (self.state.connected and label is not None and bool(label.text()))

    def _show_readouts(self):
        """The DPI and battery back, or out of the way, as the text after the profile name comes and goes."""
        if getattr(self, "live_dpi", None) is None:
            return
        self.live_dpi.setVisible(getattr(self, "_has_dpi", False) and not self._making_room())
        self._show_battery()

    def _drafts(self):
        """Pages holding changes of their own (made so far; a page left keeps its draft)."""
        return [page for page in getattr(self, "pages", ()) if page is not None and page.has_draft()]

    def editing_profile(self):
        """A profile has changes waiting: held for Save, or still on the page (Sensitivity's)."""
        return self.state.connected and (self.state.has_pending or bool(self._drafts()))

    def _editing_text(self):
        """After the profile name while editing: "Unsaved" when Discard would lose something."""
        unsaved = self.state.has_pending or any(page.draft_unsaved() for page in self._drafts())
        return self.tr("Unsaved") if unsaved else self.tr("Editing")

    def _show_pending(self, _pending=None):
        """While anything is edited (a profile, a rule, a macro, a script) the top bar shows what's
        waiting, with Discard and Save slid in at the right; the DPI and battery come back once it's
        saved or discarded."""
        editing = self.editing_profile()
        self.write_btn.setText(self.tr("Write to mouse") if self.state.onboard else self.tr("Save"))
        was_shown = not self.edit_buttons.isHidden()
        for button in (self.discard_btn, self.write_btn):
            button.setMinimumWidth(0)
            button.setVisible(editing)
        if editing:  # the same size, side by side
            wide = max(self.discard_btn.sizeHint().width(), self.write_btn.sizeHint().width())
            for button in (self.discard_btn, self.write_btn):
                button.setMinimumWidth(wide)
            if not was_shown:  # in from the right
                self._slide.stop()
                self.edit_buttons.setMaximumWidth(0)
                self.edit_buttons.show()
                self._slide.setStartValue(0)
                self._slide.setEndValue(self.edit_buttons.sizeHint().width())
                self._slide.start()
        else:
            self._slide.stop()
            self.edit_buttons.hide()
            self.edit_buttons.setMaximumWidth(QWIDGETSIZE_MAX)
        kind = self.status_label.property("kind")
        if editing and (not was_shown and kind != "error" or not self.status_label.text()
                        or kind in (None, "", "info", "editing")):
            # editing began: it says so straight away (an error stays); later news goes first, then it's back
            self._status("editing", self._editing_text())
        elif not editing and kind == "editing":
            self._clear_status()
        self._show_battery()
        self._fill_profile_box()  # the dot for unsaved changes, and the DPI

    def _save_changes(self):
        """Save (or Write to mouse): the page's draft first, then the profile."""
        for page in self._drafts():
            page.apply_draft()
        if self.state.has_pending:
            unsaved.save(self, self.state)
        self._show_pending()

    def _discard_changes(self):
        s = self.state
        text = (self.tr("Discard the unsaved changes to “{name}”?").format(name=s.pc_current)
                if not s.onboard and s.pc_current else self.tr("Discard unsaved changes and read the mouse again?"))
        if QMessageBox.question(self, "G502 Hub", text) == QMessageBox.StandardButton.Yes:
            self.revert_changes()

    def revert_changes(self):
        """Back to the profile as it was before the editing started (Discard, Esc)."""
        note = self.tr("Changes discarded")
        for page in self._drafts():
            page.discard_draft()
        self._show_pending()
        if self.state.has_pending:
            self.state.discard_changes(note=note)  # said once the mouse has been read again
        else:
            self._status("ok", note)

    def keyPressEvent(self, e):
        """Esc while a profile is edited: put back everything changed since the editing began.
        Reaches here only when nothing closer wanted it (a menu, a dialog, the rule editor, a key
        being recorded)."""
        if e.key() == Qt.Key.Key_Escape and not e.modifiers() and self.editing_profile():
            if isinstance(QApplication.focusWidget(), (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QTextEdit)):
                self.setFocus()  # the first Esc leaves the box being typed in, the next one discards
            else:
                self.revert_changes()
            e.accept()
            return
        super().keyPressEvent(e)

    def _status(self, kind, text):
        self.status_label.setText(text)
        icon = {"ok": ("check", theme.OK), "brief": ("check", theme.OK), "error": ("alert", theme.DANGER)}.get(kind)
        if icon and text:
            self.status_icon.setPixmap(theme.icon(icon[0], color=icon[1], active=icon[1], size=16).pixmap(16, 16))
        self.status_icon.setVisible(bool(icon and text) and self.state.connected)  # with no mouse, the middle says it
        self.status_icon.setToolTip(text)  # what it means when a narrow window leaves no room for the words
        self.status_label.setProperty("kind", kind)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        # "Saved", "Ready" and the like fade out; errors stay until something replaces them
        if kind in STATUS_CLEAR_MS:
            self._status_timer.start(STATUS_CLEAR_MS[kind])
        else:
            self._status_timer.stop()
        self._show_readouts()  # room for the words
        if not self.state.connected:
            self.placeholder.detail.setText(text)
            self._show_away()

    def _clear_status(self):
        self.status_label.clear()
        self.status_icon.hide()
        self.status_label.setProperty("kind", "")
        if self.editing_profile():  # news gone: what's being edited shows again
            self._status("editing", self._editing_text())
        else:
            self._show_readouts()  # the DPI and battery are back

    def _fill_profile_box(self):
        s = self.state
        profile = s.profile()
        engine = getattr(self, "rules", None)
        editing = engine.editing if engine is not None else None
        chip = getattr(self, "editing_chip", None)
        if chip is not None:
            chip.setVisible(editing is not None)
            if editing is not None:
                chip.setText(self.tr("EDITING {name}").format(name=editing.upper()) + (" •" if s.has_pending else ""))
        if not s.onboard and s.pc_current and profile is not None:
            # Windows Mode: the active rule's profile (another one loaded to edit has the chip)
            name = (engine.rule_profile if engine is not None else None) or s.pc_current
            self.profile_box.show_profile(name.upper() + (" •" if s.has_pending and editing is None else ""),
                                          self._profile_color(profile), self._profile_picture())
        elif s.active_slot and profile is not None:
            # An unnamed profile is just "PROFILE 2", not "PROFILE 2:  PROFILE 2"
            text = (self.tr("PROFILE {n}:  {name}").format(n=s.active_slot, name=profile.label.upper())
                    if profile.label else self.tr("PROFILE {n}").format(n=s.active_slot))
            self.profile_box.show_profile(text, self._profile_color(profile), self._profile_picture())
        levels = [slot for slot, _ in profile.dpi_levels()] if profile else []
        if profile and s.dpi_index in levels:
            self.live_dpi.show_dpi(profile.dpi[s.dpi_index], levels.index(s.dpi_index) + 1, len(levels))
        self._has_dpi = bool(profile and s.dpi_index in levels)
        self.live_dpi.setVisible(self._has_dpi and not self._making_room())

    def _profile_picture(self):
        """The icon of the program the rule in effect is for (None: no rule, or not an app's)."""
        engine = getattr(self, "rules", None)
        active = engine.active if engine is not None else None
        return appicons.rule_icon(active, look=False) if active is not None else None  # kept as it came to the front

    def _check_profile_picture(self):
        program = appicons.rule_program(self.rules.active)
        if program != getattr(self, "_shown_program", ""):
            self._shown_program = program
            if getattr(self, "profile_box", None) is not None:
                self._fill_profile_box()

    def _warn_ghub(self):
        if winplat.ghub_running():
            self._status("error", self.tr("Logitech G HUB is running and may overwrite the mouse's settings. "
                                          "Quit it from the tray and turn it off in Task Manager › Startup apps."))

    def _show_osd(self):
        """Popup on DPI or profile changes, like G HUB's."""
        s = self.state
        now = (s.active_slot, s.dpi_index, None if s.onboard else s.pc_current)
        before, self._osd_seen = getattr(self, "_osd_seen", None), now
        if before is None or before == now or not settings.load().get("osd", True):
            return
        if now[2] != before[2]:
            return  # Windows Mode switched profiles: the pop-up over the tray icon says so
        profile = s.profile()
        if now[0] != before[0]:
            name = profile.label if profile and profile.label else self.tr("Profile {slot}").format(slot=now[0])
            system.show_osd(self.tr("{name}  ·  slot {slot}").format(name=name, slot=now[0]))
        elif profile and now[1] is not None and now[1] < 5 and profile.dpi[now[1]]:
            system.show_osd(f"{profile.dpi[now[1]]} DPI")

    # ------------------------------------------------------------ tour

    def start_tour(self):
        """Walk through the window, page by page. Needs the mouse: the pages show its settings."""
        if self._tour is not None or not self.state.connected:
            return
        self._first_run = False
        self._page_before_tour = type(self.page)
        tour = self._tour = Tour(self, self._tour_steps())
        tour.finished.connect(self._tour_finished)
        tour.destroyed.connect(lambda *_: setattr(self, "_tour", None) if self._tour is tour else None)
        tour.start()

    def _tour_finished(self, completed):
        settings.update(tour_done=True)
        self._tour = None
        self.open_page(self._page_before_tour)

    def _tour_steps(self):
        s = self.state
        has_lights = bool(s.zones)

        def page(page_type):
            return lambda: self.open_page(page_type)

        def settings_area():
            return self.center if self.page.full else self.side  # a full-width page has no side column
        steps = [
            Step(self.tr("Welcome to G502 Hub"),
                 self.tr("Set up your {model} on Windows: lighting, buttons, DPI, profiles and macros.\n\n"
                         "What you change is saved on the mouse itself, so it keeps working on any computer, "
                         "even without this app. This short tour shows where everything is.")
                 .format(model=s.model) if has_lights else
                 self.tr("Set up your {model} on Windows: buttons, DPI, profiles and macros.\n\n"
                         "What you change is saved on the mouse itself, so it keeps working on any computer, "
                         "even without this app. This short tour shows where everything is.").format(model=s.model)),
            Step(self.tr("Profiles"),
                 self.tr("Your mouse holds {n} profiles. This is the one in use: pick another here, or press "
                         "G9 on the mouse. Every page edits the profile shown here.").format(n=len(s.profiles)),
                 lambda: self.profile_box, side="below"),
        ]
        if has_lights:
            steps.append(Step(self.tr("Lighting"),
                              self.tr("Colors and effects for the DPI lights and the logo, saved on the mouse. "
                                      "Live effects follow your screen, your music or your game while the app runs."),
                              settings_area, page(LightingPage)))
        steps += [
            Step(self.tr("Buttons"),
                 self.tr("Click a button on the picture, then choose what it does on the left: a click, a key, "
                         "a media key, a DPI change or a macro. Try it now.\n\nThe G-Shift tab gives every button "
                         "a second action, used while you hold the button set to G-Shift."),
                 lambda: self.view, page(AssignmentsPage)),
            Step(self.tr("Sensitivity"),
                 self.tr("Up to 5 DPI levels: G8 and G7 step up and down through them, and the DPI shift level "
                         "applies while you hold G6. The top bar shows the level in use."),
                 settings_area, page(SensitivityPage)),
            Step(self.tr("Onboard profiles"),
                 self.tr("Name each profile, leave it out of the G9 cycle, copy it to another slot, save it to "
                         "a file or reset it. Backups of the mouse's memory are under the cards."),
                 lambda: self.center, page(ProfilesPage)),
            Step(self.tr("Macros"),
                 self.tr("Record keys, clicks, scrolling and waits, then put the macro on a button. Macros "
                         "saved on the mouse work anywhere; ones run by G502 Hub can also type text and repeat "
                         "while you hold the button."),
                 settings_area, page(MacrosPage)),
            Step(self.tr("Games & apps"),
                 (self.tr("Rules change the lighting or switch profile while a game, an app or a video is in "
                          "front, and switch back when it's gone.") if has_lights else
                  self.tr("Rules switch profile while a game, an app or a video is in front, and switch back "
                          "when it's gone.")),
                 settings_area, page(GamesPage)),
            Step(self.tr("Settings"),
                 self.tr("Start G502 Hub with your computer, keep it in the tray and change the language. "
                         "Updates are in About, and the ? button at the top shows this tour again."),
                 settings_area, page(SettingsPage)),
        ]
        return steps

    # ------------------------------------------------------------ tray

    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(system.app_icon(), self)
        tray.setToolTip("G502 Hub")
        menu = QMenu(self)
        # The profile and the rule on now (clicking either opens the window)
        self.tray_profile = menu.addAction("", self._show_window)
        self.tray_rule = menu.addAction("", self._show_window)
        menu.addSeparator()
        menu.addAction(self.tr("Open G502 Hub"), self._show_window)
        menu.addSeparator()
        menu.addAction(self.tr("Quit"), self.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self._show_window()
                               if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        return tray

    def _add_tray(self):
        """A tray turned up after G502 Hub started: put the icon in it."""
        self.tray = self._make_tray()
        self.icon_animator.tray = self.tray
        if self.tray is not None:
            self._update_tray_status()

    def _show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def _tray_status(self):
        """(profile, rule) as the top bar and Games & apps show them, or (None, None) with no mouse."""
        s = self.state
        engine = getattr(self, "rules", None)
        if not s.connected:
            return None, None
        if not s.onboard and s.pc_current:
            editing = engine.editing if engine is not None else None
            profile = (self.tr("{name}, editing").format(name=editing) if editing else
                       (engine.rule_profile if engine is not None else None) or s.pc_current)
        else:
            p = s.profile()
            profile = (self.tr("Profile {n}: {name}").format(n=s.active_slot, name=p.label) if p is not None and p.label
                       else self.tr("Profile {slot}").format(slot=s.active_slot))
        active = engine.active if engine is not None else None
        if active is None and not s.onboard and engine is not None:
            active = engine.windows_rule()  # Windows Mode: what applies when nothing else does
        rule = labels.rule_name(active) if active is not None else self.tr("None")
        return profile, rule

    def _update_tray_status(self, *_):
        """The tray icon's menu rows and hover pop-up, and the window's title while it's minimized
        (the taskbar shows it): the profile and the rule on now."""
        profile, rule = self._tray_status()
        if profile is None:
            lines = [self.tr("No mouse connected")]
        else:
            lines = [self.tr("Profile: {name}").format(name=_short(profile)),
                     self.tr("Rule: {name}").format(name=_short(rule))]
        self._watch_profile(profile)
        if self.tray is not None:
            self.tray_profile.setText(lines[0])
            self.tray_rule.setText(lines[1] if len(lines) > 1 else "")
            self.tray_rule.setVisible(len(lines) > 1)
            tip = "\n".join(["G502 Hub", *lines])
            self.tray.setToolTip(tip[:TRAY_TIP_MAX])  # Windows shows 127 characters at most
        self.setWindowTitle("G502 Hub · " + " · ".join(lines) if self.isMinimized() else "G502 Hub")

    def _watch_profile(self, profile):
        """The profile on now: a switch is announced a moment later. The first one after starting
        or connecting isn't a switch."""
        if profile is None:
            self._seen_profile = None  # no mouse: connecting again doesn't pop up
            return
        if self._seen_profile is None:
            self._seen_profile = profile
            return
        if profile != self._seen_profile:
            self._seen_profile = profile
            self._popup_timer.start()  # again with each switch: quick ones end in one pop-up

    def _announce_profile(self):
        """The pop-up by the tray icon: the profile and the rule that switched it, drawn by the app
        so it shows at once (Windows' notifications are slow to appear and queue up). Not while
        G502 Hub is in front (its top bar shows it), with the pop-ups turned off in Settings, or
        for an ON-BOARD slot change the on-screen popup already shows."""
        prefs = settings.load()
        if self.tray is None or not prefs.get("profile_popup", True):
            return
        if self.isVisible() and self.isActiveWindow() and not self.isMinimized():
            return
        if self.state.onboard and prefs.get("osd", True):
            return
        profile, rule = self._tray_status()
        if profile is None:
            return
        system.show_tray_card(self.tr("Profile: {name}").format(name=_short(profile)),
                              self.tr("Rule: {name}").format(name=_short(rule)), self.tray.geometry(),
                              icon=self._profile_picture())

    def _pages_can_leave(self):
        """The built pages that hold something unsaved of their own (a rule not saved with Done)."""
        for page in self.pages:
            if page is not None and not page.can_leave():
                return False
        return True

    # ------------------------------------------------------------ where the window was

    def _restore_position(self):
        """Back where it was last: its size, its monitor (one of several too), maximized or not.

        A window that doesn't exist yet belongs to the main monitor, and Qt turns the saved place
        into pixels with that monitor's scaling; with monitors scaled differently (150 % and 100 %),
        Windows then sends it back to the main one as it appears. So it's put on the saved monitor
        first, and the place restored again in that monitor's terms."""
        saved = settings.load().get(POSITION_KEY)
        if isinstance(saved, str) and saved:
            data = QByteArray.fromBase64(saved.encode("ascii"))
            if self.restoreGeometry(data):
                frame = self.geometry()
                target = QGuiApplication.screenAt(QPoint(frame.center().x(), frame.top() + 12))
                if target is not None:
                    self.setScreen(target)
                    self.restoreGeometry(data)
                    self._saved_position, self._placed_on = data, target
        self._onto_a_screen()

    def _settle_after_show(self):
        if self._saved_position is not None and not self._settling:
            # Kept on its monitor while it settles: anything that moves it off just then (Windows
            # placing it, a scaling change) is put back, and isn't saved as where it was
            self._settling = True
            for ms in POSITION_SETTLE_MS:
                QTimer.singleShot(ms, self._keep_placed)
            QTimer.singleShot(POSITION_SETTLE_MS[-1] + 50, self._settled)

    def _keep_placed(self):
        target, data = self._placed_on, self._saved_position
        if target is None or data is None or target not in QGuiApplication.screens():
            return  # that monitor went away meanwhile
        if self.screen() is not target:
            self.setScreen(target)
            self.restoreGeometry(data)

    def _settled(self):
        self._settling = False
        self._saved_position = None  # from now on, where you put it is what's kept

    def _onto_a_screen(self):
        """A window whose monitor is gone (unplugged, or the layout changed) comes back to the main
        monitor, centred, no larger than it."""
        frame = self.geometry()
        title_bar = QPoint(frame.center().x(), frame.top() + 12)  # what you'd grab to move it
        if QGuiApplication.screenAt(title_bar) is not None:
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        room = screen.availableGeometry()
        size = frame.size().boundedTo(room.size())
        self.resize(size)
        self.move(room.x() + (room.width() - size.width()) // 2, room.y() + (room.height() - size.height()) // 2)

    def _remember_position(self):
        self._position_timer.stop()
        if self._settling:
            return  # just opened: where it was is still the saved place
        if self.isVisible() and not self.isMinimized():
            settings.update(**{POSITION_KEY: bytes(self.saveGeometry().toBase64()).decode("ascii")})

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible():
            self._position_timer.start()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            if self.isVisible():
                self._position_timer.start()  # maximized or back
            # minimized: the picture's lights and the screen preview stop; back: they go on
            self.view._sync_animation()
            lighting = self.pages[RAIL.index(LightingPage)]
            if lighting is not None:
                lighting.screen_map.sync()
            if hasattr(self, "tray"):
                self._update_tray_status()  # minimized: the taskbar's pop-up says the profile and rule

    def quit(self):
        if any(page is not None and page.has_unsaved() for page in self.pages):  # a rule not saved with Done
            self._show_window()  # from the tray: ask where it can be seen
            if not self._pages_can_leave():
                self.restarting = False
                return
        if self.state.has_pending and self.state.connected:  # edits waiting for Save
            self._show_window()  # from the tray: say it where it can be seen
            if not unsaved.resolve(self, self.state, self.tr("quitting"), loading=True):
                self.restarting = False
                return  # Save went to the file and the mouse: shutdown() waits for the mouse
        self._remember_position()
        QApplication.instance().removeEventFilter(self._activity)  # it watched the whole app
        self.rules.stop()
        self.lua.shutdown()
        self.macros.shutdown()
        self.live.shutdown()  # the saved lighting comes back; a live effect resumes next start
        self.state.shutdown()
        QApplication.quit()

    def _show_update_signs(self):
        """While a newer version is out: a pill in the top bar and a dot on About in the rail."""
        u = self.updates
        out = bool(u.available)
        if out:
            self.update_pill.setText(self.tr("{version} is out").format(version=u.latest.version).upper())
            self.update_pill.updateGeometry()
        self.update_pill.setVisible(out)
        about_button = self.rail_group.button(RAIL.index(AboutPage))
        about_button.badge = out
        about_button.update()

    def _update_found(self):
        """Say once per version that a newer one is out; Settings shows how to get it."""
        u = self.updates
        if not u.available or settings.load().get("update_notified") == u.latest.version:
            return
        settings.update(update_notified=u.latest.version)
        text = self.tr("G502 Hub {version} is out. See About to update it.").format(version=u.latest.version)
        self._status("info", text)
        if self.tray is not None:
            self.tray.showMessage("G502 Hub", text, QSystemTrayIcon.MessageIcon.Information, 6000)

    def restart(self):
        """Quit, and have main() start a new copy (to show another language)."""
        self.restarting = True
        self.quit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.isVisible():
            self._position_timer.start()
        low = self.height() < RAIL_COMPACT_BELOW
        if low != self.rail_group.button(0).compact:
            for b in [*self.rail_group.buttons(), self.save_action, self.load_action]:
                b.set_compact(low)
            QTimer.singleShot(0, lambda: self.rail_marker.follow(self.rail_group.checkedButton(), animate=False))
        if self.toast.isVisible():
            self.toast.place()

    def showEvent(self, e):
        super().showEvent(e)
        self._settle_after_show()  # the first time: kept on the monitor it was left on
        if self.page is None:  # the first time the window opens: build the page it shows
            self.show_page(self.side.currentIndex())
        self.state.sync_leds(older_than=LED_RESYNC_S)  # back from the tray: catch up with any drift
        if getattr(self, "_tour_pending", False):
            self._tour_pending = False
            QTimer.singleShot(400, self.start_tour)

    def closeEvent(self, e):
        self._remember_position()
        prefs = settings.load()
        if self.tray is not None and prefs.get("close_to_tray", True):
            # Keep rules, app macros, live lighting and the DPI popup going from the tray
            e.ignore()
            self.hide()
            if not prefs.get("tray_hint_shown"):
                settings.update(tray_hint_shown=True)
                self.tray.showMessage("G502 Hub", self.tr("G502 Hub keeps running in the tray. Quit it from the "
                                                          "tray menu."), QSystemTrayIcon.MessageIcon.Information, 4000)
            return
        self.quit()
        super().closeEvent(e)


TRAY_TIP_MAX = 127  # characters Windows shows in a tray icon's pop-up
PROFILE_POPUP_DELAY_MS = 250  # after the profile switches (quick switches give one pop-up)


def _short(name, most=40):
    """A name kept short enough for the tray's pop-up."""
    return name if len(name) <= most else name[:most - 1] + "…"


POSITION_KEY = "window_geometry"  # in settings: Qt's saveGeometry, base64
POSITION_SAVE_MS = 600  # after the window stops moving
POSITION_SETTLE_MS = (0, 150, 400, 900)  # after it first shows: back on its monitor if it was moved off

INSTANCE = f"g502-hub-{winplat.user_tag()}"
# Started with --tray at login, G502 Hub can come up before the panel that holds the tray (#32)
TRAY_WAIT_MS = 20_000


def _wait_for_tray(window, timeout_ms=TRAY_WAIT_MS, every_ms=500):
    """Add the tray icon once a tray appears, or open the window if none does in time."""
    timer = QTimer(window, interval=every_ms)
    waited = 0

    def check():
        nonlocal waited
        waited += every_ms
        if QSystemTrayIcon.isSystemTrayAvailable():
            timer.stop()
            window._add_tray()
        elif waited >= timeout_ms:
            timer.stop()
            if not window.isVisible():  # not already opened from the app menu meanwhile
                window._show_window()

    timer.timeout.connect(check)
    timer.start()
    return timer


def _hand_over(message):
    """If G502 Hub is already running, pass it the message and return True."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE)
    if not sock.waitForConnected(500):
        return False
    sock.write(message)
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def _listen(window):
    """Bring the window up when G502 Hub is started again (one copy talks to the mouse)."""
    QLocalServer.removeServer(INSTANCE)  # left behind by a crash
    server = QLocalServer(window)

    def connected():
        sock = server.nextPendingConnection()

        def read():
            if bytes(sock.readAll()).strip() == b"show":
                window._show_window()
        sock.readyRead.connect(read)
    server.newConnection.connect(connected)
    server.listen(INSTANCE)
    return server


def _startup_check(app):
    """G502Hub.exe --startup-check, for the build: the window opens, shows every page and closes;
    the exit code is 0 if all of that worked and 1 if anything raised. No other copy is asked, nothing
    is moved, and it's meant for the build machine (it doesn't look for a mouse any differently)."""
    failures = []
    default_hook = sys.excepthook

    def note(kind, value, tb):
        failures.append(value)
        default_hook(kind, value, tb)
    sys.excepthook = note
    try:
        window = MainWindow()
        window.show()
        for i in range(window.side.count()):
            QTimer.singleShot(400 + 250 * i, lambda i=i: window.show_page(i))
        QTimer.singleShot(400 + 250 * window.side.count() + 800, window.quit)
        app.exec()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        failures.append(e)
    if failures:  # said above; out straight away, with whatever is still running
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    sys.exit(0)


def main():
    try:  # the taskbar groups and labels the app as G502 Hub, not Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("G502Hub.App")
    except (AttributeError, OSError):
        pass
    app = QApplication(sys.argv)
    app.collector = MainThreadCollector(app)  # Python's garbage collection on this thread only
    tray_only = "--tray" in sys.argv[1:]
    checking = "--startup-check" in sys.argv[1:]  # the build machine's check that the EXE starts
    if not checking and _hand_over(b"tray" if tray_only else b"show"):
        sys.exit(0)
    setup_translation(app)
    app.setApplicationName("G502 Hub")
    app.setQuitOnLastWindowClosed(False)  # the tray keeps live effects running
    app.setStyle("Fusion")
    app.setWindowIcon(system.app_icon())
    app.setPalette(theme.palette())
    theme.load_fonts()  # before any style or window uses Inter
    app.setStyleSheet(theme.STYLESHEET)
    if checking:
        _startup_check(app)
    moved = pcprofiles.move_old()  # earlier versions kept them in %APPDATA%
    moved_documents = pcprofiles.move_documents()  # and 1.0.0 in Documents\G502 Hub
    from .. import macrostore
    moved_macros = macrostore.move_from_settings()  # and the macros in the settings file
    window = MainWindow()
    window._instance_server = _listen(window)
    if moved or moved_documents or moved_macros:
        window.state.status.emit("ok", QCoreApplication.translate(
            "MainWindow", "Moved the saved profiles, rules and macros to {folder}").format(
                folder=str(pcprofiles.folder())))
    if not tray_only:
        window.show()
    elif window.tray is None:
        window._tray_wait = _wait_for_tray(window)
    code = app.exec()
    if window.restarting:
        # Everything is shut down and the mouse released; replace this process with a new copy
        import subprocess
        subprocess.Popen(system.launch_command(), close_fds=True,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        sys.exit(0)
    sys.exit(code)
