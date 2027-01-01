"""GAMES & APPS page: rules that change lighting or profile for a game, app, window or video."""

import copy
import html
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QPoint, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from ... import pcprofiles, rulefiles, rules, rulestore, winplat
from ...rules import LIGHTING, TRIGGERS, Rule
from ..rules_engine import WINDOWS_ID
from .. import appicons, labels, theme
from ..chrome import Menu
from ..widgets import ColorPicker, Dropdown, SliderRow, Switch, Switcher, heading, muted
from . import Page


class Cover(QWidget):
    """The picture of what's in front: the playing track's or video's art, the game's cover from the
    Steam library, or the app's icon; the colored tile only when there's none."""

    SIZE = 44
    CACHE = 24  # pictures kept, so going back to a song doesn't fetch it again

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.image = None  # a QImage that fills the tile
        self.icon = None  # or a QIcon drawn on a dark tile
        self.source = None
        self._cache = {}
        self._net = None
        self._pending = None

    def show_art(self, source, fallback_icon=None):
        """source: a file:// or https:// URL, or a path. Until (or unless) it loads, the icon."""
        if source == self.source and (self.image is not None or self._pending == source):
            return
        self.source, self.image, self.icon = source, None, fallback_icon
        if source:
            if source in self._cache:
                self.image = self._cache[source]
            elif source.startswith(("https://", "http://")):
                self._fetch(source)
            else:
                path = QUrl(source).toLocalFile() if source.startswith("file://") else source
                self._keep(source, QImage(path))
        self.update()

    def show_icon(self, icon):
        self.source, self.image, self.icon = None, None, icon
        self.update()

    def _keep(self, source, image):
        if image.isNull():
            return
        image = image.scaled(self.SIZE * 3, self.SIZE * 3, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
        self._cache[source] = image
        while len(self._cache) > self.CACHE:
            self._cache.pop(next(iter(self._cache)))
        if source == self.source:
            self.image = image
            self.update()

    def _fetch(self, url):
        """The player's own picture host (Spotify's, say); once per track, only while this shows."""
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        if self._net is None:
            self._net = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(8000)
        self._pending = url
        reply = self._net.get(request)

        def done():
            if self._pending == url:
                self._pending = None
            if reply.error() == reply.NetworkError.NoError:
                data = reply.read(8 * 1024 * 1024)
                self._keep(url, QImage.fromData(data))
            reply.deleteLater()
        reply.finished.connect(done)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(r, 9, 9)
        p.setClipPath(clip)
        if self.image is not None:
            img = self.image  # cropped to fill the square, from the middle
            side = min(img.width(), img.height())
            src = QRectF((img.width() - side) / 2, (img.height() - side) / 2, side, side)
            p.drawImage(r, img, src)
        elif self.icon is not None and not self.icon.isNull():
            p.fillRect(r, QColor(theme.RAISED))
            p.drawPixmap(8, 8, self.icon.pixmap(self.SIZE - 16, self.SIZE - 16))
        else:  # nothing to show: a quiet tile with a screen
            p.fillRect(r, QColor(theme.RAISED))
            p.drawPixmap(11, 11, theme.icon("monitor-play", color=theme.FAINT, active=theme.FAINT,
                                            size=self.SIZE - 22).pixmap(self.SIZE - 22, self.SIZE - 22))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)


def app_icon(name):
    """A program's icon by its name ("chrome", "spotify"): kept from before, or from its .exe if it
    runs now; None if neither."""
    return appicons.icon_of(name)


def _with_icon(menu, name, text, slot):
    """A menu entry for a program, with its icon when it's known."""
    icon = appicons.icon_of(name)
    return menu.addAction(icon, text, slot) if icon is not None else menu.addAction(text, slot)


def narrow(box):
    """A drop-down that never makes the panel wider than it is (long game names and window titles
    are cut short in it, and shown whole in its list)."""
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(8)
    box.setSizePolicy(QSizePolicy.Policy.Ignored, box.sizePolicy().verticalPolicy())
    return box


def wide_popup(box):
    """Its list as wide as its longest entry, even past the panel's edge."""
    view = box.view()
    view.setMinimumWidth(max(box.width(), view.sizeHintForColumn(0) + 32))



OWN_PROGRAMS = {"g502hub", "python", "pythonw"}  # G502 Hub itself (the EXE, or run from the Python files)


def ask_unsaved_rule(parent, name):
    """The rule editor is left without Done: "save", "discard" or "keep" (editing)."""
    from PySide6.QtWidgets import QMessageBox
    buttons = QMessageBox.StandardButton
    box = QMessageBox(QMessageBox.Icon.Warning, "G502 Hub", QCoreApplication.translate(
        "GamesPage", "The rule “{name}” hasn't been saved.").format(name=name),
        buttons.Save | buttons.Discard | buttons.Cancel, parent)
    box.setInformativeText(QCoreApplication.translate("GamesPage", "Rules are saved with Done. Save the changes now?"))
    box.button(buttons.Cancel).setText(QCoreApplication.translate("GamesPage", "Keep editing"))
    box.setDefaultButton(buttons.Save)
    answer = buttons(box.exec())
    return "save" if answer == buttons.Save else "discard" if answer == buttons.Discard else "keep"


class RuleCard(QFrame):
    """A rule: its name, what it watches for, what it does, a switch; ⋯ for the rest.
    Clicking it opens it in the editor; the one in effect is tinted with its color."""

    def __init__(self, page, rule, active):
        super().__init__()
        self.setObjectName("RuleCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page, self.rule = page, rule
        color = QColor(rule.color if rule.lighting in ("color", "breathing") else theme.ACCENT)
        if active:
            self.setStyleSheet(f"#RuleCard {{ background: rgba({color.red()}, {color.green()}, {color.blue()}, 22);"
                               f" border: 1px solid rgba({color.red()}, {color.green()}, {color.blue()}, 170); }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 10, 12)
        row.setSpacing(12)
        self.tile = appicons.AppTile(rule)  # its program's icon
        row.addWidget(self.tile, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        title = QHBoxLayout()
        title.setSpacing(8)
        name = QLabel(labels.rule_name(rule))
        name.setObjectName("CardTitle" if rule.enabled else "Muted")
        name.setStyleSheet("font-size: 14px; font-weight: 600;")
        title.addWidget(name)
        if active:
            badge = QLabel(self.tr("ACTIVE"))
            badge.setStyleSheet(f"color: {color.lighter(130).name()}; font-size: 10px; font-weight: 700; letter-spacing: 1.3px;")
            title.addWidget(badge)
        title.addStretch()
        texts.addLayout(title)
        said = (self.tr("When no other rule matches, and while G502 Hub is in front")
                if rule.id == WINDOWS_ID else labels.rule_trigger(rule))
        if rule.wait_s is not None and rule.id != WINDOWS_ID:  # its own wait, not its kind's
            said += " · " + self.tr("lets go after {wait}").format(wait=labels.wait_text(rule.wait_s))
        trigger = muted(said)
        texts.addWidget(trigger)
        missing = rule.pc and rule.id != WINDOWS_ID and (not rule.value or not rule.profiles)
        if missing:
            note = muted(self.tr("Not used yet: pick what it watches for, and add a profile.")
                         if not rule.value and not rule.profiles else
                         self.tr("Not used yet: pick what it watches for.") if not rule.value else
                         self.tr("Not used yet: add a profile."), "Faint")
            note.setStyleSheet(f"color: {theme.AMBER};")
            note.setWordWrap(True)
            texts.addWidget(note)
        action = QHBoxLayout()
        action.setSpacing(6)
        if rule.lighting in ("color", "breathing"):
            dot = QLabel()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(f"background: {rule.color}; border-radius: 4px;")
            action.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        if rule.pc:  # Windows Mode: its profiles, the default first and marked
            shown = page.engine.windows_profiles() if rule.id == WINDOWS_ID else rule.profiles
            ordered = sorted(shown, key=lambda n: n != rule.profile)
            parts = [f"★ <b>{html.escape(n)}</b>" if n == rule.profile else html.escape(n) for n in ordered]
            profiles = QLabel("  ·  ".join(parts) or html.escape(self.tr("No profile yet")))
            profiles.setObjectName("Muted")
            profiles.setWordWrap(True)
            texts.addWidget(profiles)
            if rule.lighting:
                action.addWidget(muted(labels.rule_action(replace(rule, profile=None), False), "Faint"), 1)
            else:
                action.addStretch()
        else:
            action.addWidget(muted(labels.rule_action(rule, page.state.onboard), "Faint"), 1)
        texts.addLayout(action)
        row.addLayout(texts, 1)
        if rule.id == WINDOWS_ID:  # always on, and always there
            return
        on = Switch()
        on.setToolTip(self.tr("Turn this rule on or off"))
        on.setChecked(rule.enabled)
        on.toggled.connect(lambda v: page.engine.update(replace(rule, enabled=v)))
        row.addWidget(on)
        more = QToolButton()
        more.setObjectName("More")
        more.setText("···")
        more.setFixedSize(28, 28)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(lambda: self._menu(more))
        row.addWidget(more)

    def _menu(self, anchor):
        page, rule = self.page, self.rule
        menu = Menu(self)
        menu.row(self.tr("Edit"), lambda: page.edit(rule), icon="macros")
        if rule.pc:
            menu.row(self.tr("Copy"), lambda: page.copy_rule(rule), icon="copy")
            menu.row(self.tr("Save…"), lambda: page.save_rule_file(rule), icon="file-down")
        menu.row(self.tr("Check this rule earlier"), lambda: page.engine.move(rule.id, -1), icon="chevron-up")
        menu.row(self.tr("Check this rule later"), lambda: page.engine.move(rule.id, 1), icon="chevron-down")
        menu.addSeparator()
        menu.row(self.tr("Delete"), lambda: page.delete(rule), icon="trash", danger=True)
        menu.adjustSize()
        menu.popup(anchor.mapToGlobal(QPoint(anchor.width() - menu.sizeHint().width(), anchor.height() + 4)))
        self._open_menu = menu

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.page.edit(self.rule)


class GamesPage(Page):
    icon = "games"

    @property
    def title(self):
        return self.tr("GAMES & APPS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self.toast = None  # set by the window: a note with Undo
        self.editing = None
        self.pages = Switcher()
        self.pages.addWidget(self._list_page())
        self.editor_page = self._editor_page()
        self.pages.addWidget(self.editor_page)
        self.layout.addWidget(self.pages)
        self.layout.addStretch()
        self._show_intro()
        self._binding = False
        engine.changed.connect(self._engine_changed)
        state.onboardChanged.connect(lambda _: self.refresh())
        state.pcChanged.connect(self._profiles_changed)

    # ------------------------------------------------------------ list

    def _list_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(20)
        head = QHBoxLayout()
        title = QLabel(self.tr("Games & apps"))
        title.setObjectName("Title")
        title.setWordWrap(True)  # a long title wraps rather than widen the column
        head.addWidget(title, 1)
        self.add_btn = QPushButton(self.tr("+  New rule"))
        self.add_btn.setObjectName("Primary")
        self.add_menu = QMenu(self.add_btn)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_btn.setMenu(self.add_menu)
        self.load_btn = QPushButton(self.tr("Load…"))  # Windows Mode: a rule file
        self.load_btn.setObjectName("Quiet")
        self.load_btn.setIcon(theme.icon("file-up"))
        self.load_btn.setToolTip(self.tr("Load a rule file (the rule and its profiles)"))
        self.load_btn.clicked.connect(self._load_rule_file)
        head.addWidget(self.load_btn, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        self.intro = QLabel()
        self.intro.setObjectName("Lead")
        self.intro.setWordWrap(True)
        col.addWidget(self.intro)
        col.addSpacing(-6)
        now = QFrame()
        now.setObjectName("NowCard")
        ncol = QVBoxLayout(now)
        ncol.setContentsMargins(16, 14, 16, 14)
        ncol.setSpacing(10)
        nhead = QHBoxLayout()
        nhead.setSpacing(8)
        live = QLabel()
        live.setFixedSize(7, 7)
        live.setStyleSheet(f"background: {theme.OK}; border-radius: 3px;")
        nhead.addWidget(live)
        nhead.addWidget(heading(self.tr("Right now")))
        nhead.addStretch()
        ncol.addLayout(nhead)
        playing = QHBoxLayout()
        playing.setSpacing(12)
        self.cover = Cover()
        playing.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        ptexts = QVBoxLayout()
        ptexts.setSpacing(2)
        self.now_title = QLabel()
        self.now_title.setObjectName("CardTitle")
        self.now_title.setStyleSheet("font-size: 14px;")
        self.now_title.setTextFormat(Qt.TextFormat.PlainText)
        self.now_title.setMinimumWidth(60)
        ptexts.addWidget(self.now_title)
        self.now = muted("")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        ptexts.addWidget(self.now)
        playing.addLayout(ptexts, 1)
        ncol.addLayout(playing)
        col.addWidget(now)
        rules_box = QVBoxLayout()
        rules_box.setSpacing(8)
        rules_box.addWidget(heading(self.tr("Rules")))
        self.rule_list = QVBoxLayout()
        self.rule_list.setSpacing(8)
        rules_box.addLayout(self.rule_list)
        col.addLayout(rules_box)
        return w

    def _fill_add_menu(self):
        m = self.add_menu
        m.clear()
        if not self.state.onboard:
            self._fill_add_menu_windows(m)
            return
        now = []
        for title in self.engine.seen_media[:5]:
            short = title if len(title) <= 40 else title[:39] + "…"
            now.append((self.tr("While “{short}” plays").format(short=short),
                        Rule(short, "media", title, lighting="color")))
        for app in self.engine.seen_apps[:5]:
            now.append((self.tr("While {app} is in front").format(app=app),
                        Rule(app, "app", app, lighting="color")))
        if now:
            sub = m.addMenu(self.tr("For something you did recently"))
            for text, rule in now:
                sub.addAction(text, lambda r=rule: self.edit(r, new=True))
        m.addSeparator()
        if not any(r.trigger == "default" for r in self.engine.rules):
            m.addAction(self.tr("Windows default"),
                        lambda: self.edit(Rule(self.tr("Windows default"), "default", rules.DEFAULT,
                                               profile=None if self.state.onboard else pcprofiles.DEFAULT), new=True))
        m.addAction(self.tr("Blank rule"), lambda: self.edit(Rule(self.tr("New rule"), "media", ""), new=True))

    def _fill_add_menu_windows(self, m):
        """Windows Mode: an app (or game) you used recently, every program running now with a
        window (whether or not it's been in front yet), or a blank rule (a program to pick)."""
        recent = [a for a in self.engine.seen_apps[:5] if a.lower() not in OWN_PROGRAMS]
        if recent:
            m.addSection(self.tr("Used recently"))
        for app in recent:
            _with_icon(m, app, self.tr("While {app} is in front").format(app=app), lambda a=app: self.new_rule(a, "app", a))
        listed = {a.lower() for a in recent}
        running = [(n, t) for n, t in winplat.windowed_programs() if n.lower() not in listed | OWN_PROGRAMS]
        if running:
            m.addSection(self.tr("Running now"))
        for name, title in running:
            short = title if len(title) <= 40 else title[:39] + "…"
            _with_icon(m, name, self.tr("While {app} is in front").format(app=name) + f"  ·  {short}",
                       lambda a=name: self.new_rule(a, "app", a))
        if not m.isEmpty():
            m.addSeparator()
        m.addAction(self.tr("Blank rule"), lambda: self.new_rule(self.tr("New rule"), "app", ""))
        m.addAction(self.tr("From a rule file…"), self._load_rule_file)

    def new_rule(self, name, trigger, value):
        self.edit(Rule(name, trigger, value, pc=True), new=True)

    def _show_rules(self):
        while self.rule_list.count():
            item = self.rule_list.takeAt(0)
            if item.widget():
                item.widget().hide()  # gone at once, not when it's finally deleted
                item.widget().deleteLater()
        active = self.engine.active.id if self.engine.active else None
        if not self.state.onboard:  # Windows Mode: the games' and apps' rules, then Windows
            for rule in self.engine.game_rules():
                self.rule_list.addWidget(RuleCard(self, rule, rule.id == active))
            if not self.engine.game_rules():
                self.rule_list.addWidget(muted(self.tr("No rules for games or apps yet: + New rule adds one."),
                                               "Faint"))
            windows = self.engine.windows_rule()
            self.rule_list.addWidget(RuleCard(self, windows, active is None))
            return
        shown = [r for r in self.engine.rules if not r.pc]  # ON-BOARD memory's own rules
        for rule in shown:
            self.rule_list.addWidget(RuleCard(self, rule, rule.id == active))
        if not shown:
            self.rule_list.addWidget(muted(self.tr("No rules yet: + New rule adds one."), "Faint"))

    def _show_now(self):
        e = self.engine
        if e.error or e.watcher is None:
            self.now_title.setText(e.error or self.tr("Not watching yet."))
            self.now.setText("")
            self.cover.hide()
            return
        ctx = e.context
        lines = []
        title = ""
        if ctx is None:
            title = self.tr("Looking…")
        else:
            playing = [m for m in ctx.media if m.status == "Playing"][:2]
            if playing:
                m = playing[0]
                title = m.title or self.tr("(untitled)")
                lines.append(self.tr("Playing in {player}").format(player=m.identity or m.player))
                self.cover.show_art(m.art or (ctx.game.art if ctx.game else None),
                                    app_icon(m.identity) or app_icon(m.player.rsplit(".", 1)[-1]))
            elif ctx.game:
                title = ctx.game.name
                lines.append(self.tr("Game: {name}").format(name=ctx.game.name))
                self.cover.show_art(ctx.game.art, app_icon("steam"))
            elif ctx.app:
                win = ctx.title if len(ctx.title) <= 60 else ctx.title[:59] + "…"
                title = win or ctx.app
                lines.append(self.tr("In front: {app}{sub}").format(app=ctx.app, sub=""))
                self.cover.show_icon(app_icon(ctx.app))
            if playing and ctx.game:
                lines.append(self.tr("Game: {name}").format(name=ctx.game.name))
            for m in playing[1:]:
                lines.append(self.tr("Playing: {title} · {player}").format(title=m.title or self.tr("(untitled)"),
                                                                           player=m.identity or m.player))
        if e.active and lines:
            lines[0] = f"{lines[0]} · {e.active.name}"  # "Playing in Firefox · YouTube", as designed
        else:
            lines.append(self.tr("Rule: {name}").format(name=e.active.name) if e.active else self.tr("No rule matches"))
        for source, problem in (e.watcher.errors or {}).items():
            lines.append(f"({source}: {problem})")
        self.now_title.setText(title if len(title) <= 70 else title[:69] + "…")
        self.cover.setVisible(ctx is not None and bool(ctx.media or ctx.game or ctx.app))
        self.now.setText("\n".join(lines))

    def _engine_changed(self):
        self._show_now()
        if self.pages.currentIndex() == 0:
            self._show_rules()

    def _profiles_changed(self):
        """Profiles saved, renamed, added or deleted: the lists that show them follow."""
        if self.state.onboard:
            return
        if self.pages.currentIndex() == 0:
            self._show_rules()
        elif self.editing is not None:
            names = self.state.pc_names
            live = next((r for r in self.engine.rules if r.id == self.editing.id), None)
            if live is not None:  # a rename or delete reached the rule: take its profiles as they are now
                self._rule_profiles, self._rule_default = list(live.profiles), live.profile
            self._rule_profiles = [p for p in self._rule_profiles if p in names]
            if self._rule_default not in self._rule_profiles:
                self._rule_default = self._rule_profiles[0] if self._rule_profiles else None
            self._show_profiles()

    # ------------------------------------------------------------ editor

    def _editor_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        self.editor_title = QLabel(self.tr("Rule"))
        self.editor_title.setObjectName("Title")
        self.editor_title.setWordWrap(True)
        col.addWidget(self.editor_title)
        col.addSpacing(4)
        col.addWidget(heading(self.tr("Name")))
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.name.textEdited.connect(self._changed)
        col.addWidget(self.name)
        self.profile_note = muted("", "Faint")  # Windows Mode: what the rule does
        self.profile_note.setWordWrap(True)
        col.addWidget(self.profile_note)
        self._rule_profiles, self._rule_default = [], None  # Windows Mode: the rule's profiles
        # The Windows rule watches for nothing (it's what's left): When is hidden for it
        self.rule_fields = QWidget()
        outer = col
        col = QVBoxLayout(self.rule_fields)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(outer.spacing())
        outer.addWidget(self.rule_fields)

        col.addWidget(heading(self.tr("When")))
        triggers = [(k, self.tr(v)) for k, v in TRIGGERS.items()]
        self.trigger = narrow(Dropdown(triggers))
        self.trigger.changed.connect(lambda _: (self._show_value_inputs(), self._fill_wait(), self._changed()))
        col.addWidget(self.trigger)
        self.value = QLineEdit()
        self.value.textEdited.connect(self._changed)
        col.addWidget(self.value)
        self.recent = narrow(QComboBox())
        self.recent.setIconSize(QSize(18, 18))  # the programs' icons
        self.recent.activated.connect(self._recent_picked)
        col.addWidget(self.recent)
        self.value_hint = muted("", "Faint")
        col.addWidget(self.value_hint)
        col.addWidget(heading(self.tr("Wait before letting go")))
        self.wait_box = narrow(QComboBox())
        self.wait_box.setToolTip(self.tr("How long the rule stays on after what it watches for goes away, "
                                         "in case it's back at once"))
        self.wait_box.activated.connect(self._changed)
        col.addWidget(self.wait_box)
        self.wait_hint = muted("", "Faint")
        self.wait_hint.setWordWrap(True)
        col.addWidget(self.wait_hint)
        outer.addWidget(self._profiles_section(outer.spacing()))

        self.lighting_box = QWidget()  # hidden for a mouse without lights
        lcol = QVBoxLayout(self.lighting_box)
        lcol.setContentsMargins(0, 0, 0, 0)
        lcol.setSpacing(col.spacing())
        lcol.addWidget(heading(self.tr("Lighting")))
        lighting = [(None, self.tr("Don't change"))] + [(k, self.tr(v)) for k, v in LIGHTING.items()]
        self.lighting = narrow(Dropdown(lighting))
        self.lighting.changed.connect(lambda _: (self._show_lighting_inputs(), self._changed()))
        lcol.addWidget(self.lighting)
        self.color = ColorPicker()
        self.color.changed.connect(self._changed)
        lcol.addWidget(self.color)
        self.period = SliderRow(self.tr("Breathing speed"), 1000, 12000, "{:,} ms", step=100)
        self.period.committed.connect(self._changed)
        lcol.addWidget(self.period)
        self.lighting_hint = muted("", "Faint")
        lcol.addWidget(self.lighting_hint)
        outer.addWidget(self.lighting_box)
        col = outer

        # ON-BOARD memory on: an onboard slot to switch to
        self.slot_box = QWidget()
        scol = QVBoxLayout(self.slot_box)
        scol.setContentsMargins(0, 0, 0, 0)
        scol.setSpacing(col.spacing())
        scol.addWidget(heading(self.tr("Profile slot")))
        scol.addWidget(muted(self.tr("Switch to an onboard profile (its DPI levels, buttons and report rate) "
                                     "while the rule matches."), "Faint"))
        slot_choices = [(None, self.tr("Don't change"))] + [(n, self.tr("Slot {n}").format(n=n)) for n in range(1, 6)]
        self.slot = narrow(Dropdown(slot_choices))
        scol.addWidget(self.slot)
        col.addWidget(self.slot_box)

        # ON-BOARD memory: Delete, Cancel and Save rule. Windows Mode: Done saves the rule; leaving
        # it another way (Esc, another page…) with changes asks first.
        self.onboard_buttons = QWidget()
        row = QHBoxLayout(self.onboard_buttons)
        row.setContentsMargins(0, 6, 0, 0)
        self.delete_btn = QPushButton(self.tr("Delete"))
        self.delete_btn.setObjectName("Quiet")
        self.delete_btn.setIcon(theme.icon("trash"))
        self.delete_btn.clicked.connect(self._delete)
        row.addWidget(self.delete_btn)
        row.addStretch()
        cancel = QPushButton(self.tr("Cancel"))
        cancel.setObjectName("Quiet")
        cancel.clicked.connect(self._close_editor)
        row.addWidget(cancel)
        save = QPushButton(self.tr("Save rule"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        row.addWidget(save)
        col.addWidget(self.onboard_buttons)
        # Windows Mode: Done saves; New, Copy, Delete, Save… and Load…
        self.windows_buttons = QWidget()
        wcol = QVBoxLayout(self.windows_buttons)
        wcol.setContentsMargins(0, 6, 0, 0)
        wcol.setSpacing(8)
        wcol.addWidget(muted(self.tr("Done saves the rule; Discard (or Esc) throws the changes away. Leaving it "
                                     "another way asks first. Save… writes the rule and its profiles to a file, to "
                                     "keep or share; Load… brings one in."), "Faint"))
        row = QHBoxLayout()  # two rows, so the panel stays narrow
        row.setSpacing(6)
        second = QHBoxLayout()
        second.setSpacing(6)
        self.rule_buttons = {}
        for key, text, icon, tip, slot in (
                ("new", self.tr("New"), "plus", self.tr("A new rule"), self._new_from_editor),
                ("copy", self.tr("Copy"), "copy", self.tr("A copy of this rule, with the same profiles"), self._copy_rule),
                ("delete", self.tr("Delete"), "trash", self.tr("Delete this rule (its profiles stay saved)"), self._delete),
                ("save", self.tr("Save…"), "file-down", self.tr("Save this rule and its profiles to a file"),
                 self._save_rule_file),
                ("load", self.tr("Load…"), "file-up", self.tr("Load a rule file (the rule and its profiles)"),
                 self._load_rule_file)):
            b = QPushButton(text)
            b.setObjectName("Quiet")
            b.setIcon(theme.icon(icon))
            b.setToolTip(tip)
            b.clicked.connect(slot)
            (row if key in ("new", "copy", "delete") else second).addWidget(b)
            self.rule_buttons[key] = b
        row.addStretch()
        second.addStretch()
        discard = QPushButton(self.tr("Discard"))
        discard.setObjectName("Discard")
        discard.setIcon(theme.icon("undo-2", color="#000000", active="#000000", size=16))
        discard.setToolTip(self.tr("Throw away the changes and go back to the list of rules (Esc)"))
        discard.clicked.connect(self._discard_rule)
        self.discard_rule_btn = discard
        second.addWidget(discard)
        back = QPushButton(self.tr("Done"))
        back.setObjectName("Primary")
        back.setToolTip(self.tr("Save the rule and go back to the list of rules"))
        back.clicked.connect(self._done)
        self.done_btn = back
        second.addWidget(back)
        wcol.addLayout(row)
        wcol.addLayout(second)
        col.addWidget(self.windows_buttons)
        leave = QShortcut(QKeySequence(Qt.Key.Key_Escape), w)
        leave.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        leave.activated.connect(self._escape)
        return w

    def _profiles_section(self, spacing):
        """Windows Mode: the rule's profiles, its default picked with ●, and a way to add more."""
        self.profiles_box = QWidget()
        pcol = QVBoxLayout(self.profiles_box)
        pcol.setContentsMargins(0, 0, 0, 0)
        pcol.setSpacing(spacing)
        pcol.addWidget(heading(self.tr("Profiles")))
        self.profiles_note = muted("", "Faint")
        self.profiles_note.setWordWrap(True)
        pcol.addWidget(self.profiles_note)
        self.profile_rows = QVBoxLayout()
        self.profile_rows.setSpacing(4)
        pcol.addLayout(self.profile_rows)
        self.add_profile = narrow(QComboBox())
        self.add_profile.activated.connect(self._profile_added)
        pcol.addWidget(self.add_profile)
        self.profiles_hint = muted("", "Faint")
        pcol.addWidget(self.profiles_hint)
        return self.profiles_box

    NEW_PROFILE = "__new_profile__"

    def _show_profiles(self):
        """The rule's profiles (●: the default) with × to take one out, and the add drop-down."""
        from PySide6.QtWidgets import QButtonGroup, QRadioButton
        while self.profile_rows.count():
            item = self.profile_rows.takeAt(0)
            if item.widget():
                item.widget().hide()  # gone at once, not when it's finally deleted
                item.widget().deleteLater()
        windows = self.editing is not None and self.editing.id == WINDOWS_ID
        shown = self.engine.windows_profiles() if windows else self._rule_profiles
        if getattr(self, "_default_group", None) is not None:
            self._default_group.deleteLater()
        self._default_group = QButtonGroup(self.profiles_box)
        for name in shown:
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            pick = QRadioButton(name)
            pick.setToolTip(self.tr("The default: loaded while the rule matches"))
            pick.setChecked(name == self._rule_default)
            pick.toggled.connect(lambda on, n=name: on and self._default_picked(n))
            self._default_group.addButton(pick)
            line.addWidget(pick, 1)
            if name == self._rule_default:
                line.addWidget(muted(self.tr("default"), "Faint"))
            if not windows:
                out = QToolButton()
                out.setObjectName("More")
                out.setText("×")
                out.setFixedSize(24, 24)
                out.setCursor(Qt.CursorShape.PointingHandCursor)
                out.setToolTip(self.tr("Take this profile out of the rule (it stays saved)"))
                out.clicked.connect(lambda _=False, n=name: self._profile_removed(n))
                line.addWidget(out)
            self.profile_rows.addWidget(row)
        box = self.add_profile
        box.clear()
        box.setVisible(not windows)
        if not windows:
            box.addItem(self.tr("Add a profile…"), "")
            for name in self.state.pc_names:
                if name not in self._rule_profiles:
                    box.addItem(name, name)
            box.addItem(self.tr("New profile from the settings in use…"), self.NEW_PROFILE)
            wide_popup(box)
        if windows:
            self.profiles_note.setText(self.tr("The profiles no other rule has. The default is used when nothing "
                                               "else matches, and while G502 Hub is in front."))
        else:
            self.profiles_note.setText(self.tr("While the rule matches, its default profile is used. Its other "
                                               "profiles are there to switch to in the Profile window."))
        self.profiles_hint.setText("" if shown else self.tr("Add a profile: one saved on this PC, or a new one from "
                                                            "the settings in use."))

    def _default_picked(self, name):
        if name != self._rule_default:
            self._rule_default = name
            self._show_profiles()
            self._changed()

    def _profile_removed(self, name):
        self._rule_profiles = [p for p in self._rule_profiles if p != name]
        if self._rule_default == name:
            self._rule_default = self._rule_profiles[0] if self._rule_profiles else None
        self._show_profiles()
        self._changed()

    def _profile_added(self, index):
        value = self.add_profile.itemData(index)
        if value == self.NEW_PROFILE:
            value = self._new_profile()
        if value and value not in self._rule_profiles:
            self._rule_profiles.append(value)
            if self._rule_default is None:
                self._rule_default = value
            self._changed()
        self._show_profiles()

    def _new_profile(self):
        """Save the settings in use as a new profile (its name asked, the rule's to start with)."""
        from .. import unsaved
        s = self.state
        if not s.connected:
            return None
        base = self.name.text().strip() or self.tr("New profile")
        name = unsaved.ask_name(self.panel, s, self.tr("New profile"), pcprofiles.unique_name(base, s.pc_names))
        if not name:
            return None
        s.pc_save_copy(name)
        return name if name in s.pc_names else None

    def edit(self, rule, new=False):
        self._binding = True  # filling the fields isn't a change
        try:
            self._edit(rule, new)
        finally:
            self._binding = False

    def _edit(self, rule, new):
        self.editing, self.editing_new = copy.deepcopy(rule), new
        self._touched = False  # anything changed in the editor (Windows Mode: Done saves it)
        r = self.editing
        self.name.setText(r.name)
        self.trigger.set_value(r.trigger)
        self.value.setText("" if r.trigger == "default" else r.value)
        self.lighting.set_value(r.lighting if self._has_lights() else None)
        self.lighting_box.setVisible(self._has_lights())
        self.color.set_color(QColor(r.color))
        self.period.set_value(r.period_ms)
        self._fill_wait(r.wait_s)
        self.slot.set_value(r.slot)
        self._rule_profiles, self._rule_default = list(r.profiles), r.profile
        self._show_profile_inputs()
        self.delete_btn.setVisible(not new)
        self._show_value_inputs()
        self._show_lighting_inputs()
        self._baseline = self._snapshot()  # Windows Mode: what Done would save if nothing changed
        self._show_unsaved()
        self.pages.setCurrentIndex(1)
        self.panel.verticalScrollBar().setValue(0)
        self.show_scroll_hints()  # more of the editor below: its scrollbar says so
        self.draft_changed()  # editing: Discard and Save up top

    # ------------------------------------------------------------ the program an app rule watches for

    BROWSE = "__browse__"

    def _recent_picked(self, index):
        """Recently seen / running now: the value; Browse…: a program file's name."""
        value = self.recent.itemData(index)
        if value == self.BROWSE:
            from PySide6.QtWidgets import QFileDialog
            path, _ = QFileDialog.getOpenFileName(self.panel, self.tr("Pick the program"),
                                                  r"C:\Program Files", self.tr("Programs (*.exe)"))
            value = winplat.app_name_of(path) if path else None
            if value:
                appicons.remember(value, path)  # its icon, from the file picked
        self.recent.setCurrentIndex(0)
        if value:
            self.value.setText(value)
            self._changed()

    # ------------------------------------------------------------ Windows Mode or ON-BOARD memory

    def _show_profile_inputs(self):
        onboard = self.state.onboard
        windows = not onboard and self.editing is not None and self.editing.id == WINDOWS_ID
        self.slot_box.setVisible(onboard)
        self.onboard_buttons.setVisible(onboard)
        self.windows_buttons.setVisible(not onboard)
        self.profiles_box.setVisible(not onboard)
        self.rule_fields.setVisible(not windows)
        self.name.setReadOnly(windows)
        self.name.setProperty("fixed", windows)
        self.name.style().unpolish(self.name)
        self.name.style().polish(self.name)
        self.trigger.set_choice_visible("default", onboard)  # Windows Mode: that's the Windows rule
        self.profile_note.setVisible(windows)
        self.profile_note.setText(self.tr("Used when no other rule matches, and while G502 Hub is in front."))
        if windows and self.editing is not None:
            self.name.setText(labels.rule_name(self.editing))
        if not onboard:
            saved = self.editing is not None and not self.editing_new
            for key in ("copy", "delete"):
                self.rule_buttons[key].setEnabled(saved and not windows)
            self.rule_buttons["save"].setEnabled(not windows)  # writes what the editor shows
            if self._has_lights():
                self.lighting_box.setVisible(not windows)
            self._show_profiles()

    # ------------------------------------------------------------ the rest of the editor

    def _fill_wait(self, wait_s=False):
        """The wait drop-down: the default for the rule's kind (as it is in the editor now), then
        right away to 10 seconds. wait_s False: keep what's picked."""
        box = self.wait_box
        if wait_s is False:
            wait_s = box.currentData()
        probe = Rule("", self.trigger.value() or "app", self.value.text())
        default = probe.default_wait()
        box.clear()
        box.addItem(self.tr("Default for this kind ({wait})").format(wait=labels.wait_text(default)), None)
        for seconds in rules.WAIT_CHOICES_S:
            box.addItem(labels.wait_text(seconds), seconds)
        if wait_s is not None and box.findData(wait_s) < 0:  # an odd one from a rule file: shown as it is
            box.addItem(labels.wait_text(wait_s), wait_s)
        box.setCurrentIndex(max(box.findData(wait_s), 0) if wait_s is not None else 0)
        self.wait_hint.setText(self.tr("Playing media comes and goes for a moment (the next song), so it waits "
                                       "3 s; an app or a window title 0.5 s."))

    def _show_value_inputs(self):
        trigger = self.trigger.value()
        self.value.setVisible(trigger != "default")
        self.recent.clear()
        if trigger == "default":
            seen = []
            self.value_hint.setText(self.tr("Applies whenever no other rule matches, like G HUB's Desktop "
                                            "default. Only the first one counts."))
        elif trigger == "app":
            self.value.setPlaceholderText(self.tr("Program name, e.g. chrome, spotify, cs2"))
            seen = [a for a in self.engine.seen_apps if a.lower() not in OWN_PROGRAMS]
            self.value_hint.setText(self.tr("Matches while that program is in front, games too: pick one "
                                            "running now, seen recently, or its program file."))
        elif trigger == "title":
            self.value.setPlaceholderText(self.tr("Text in the window title, e.g. YouTube"))
            seen = []
            self.value_hint.setText(self.tr("Matches any window title containing this text, upper or lower case."))
        elif trigger == "media":
            self.value.setPlaceholderText(self.tr("Text in the title, artist or page, e.g. youtube or One Piece"))
            seen = self.engine.seen_media
            self.value_hint.setText(self.tr("Matches while something is playing (browsers, mpv, VLC, Spotify, "
                                            "anime apps…) and its title, artist or web address contains this text."))
        else:
            seen = []
        running = [] if trigger != "app" else \
            [(n, t) for n, t in winplat.windowed_programs() if n not in seen and n.lower() not in OWN_PROGRAMS]
        if seen or trigger == "app":
            self.recent.addItem(self.tr("Pick a program…") if trigger == "app" else self.tr("Recently seen…"), None)
            for v in seen:
                self.recent.addItem(v if len(v) <= 50 else v[:49] + "…", v)
                icon = appicons.icon_of(v) if trigger == "app" else None
                if icon is not None:
                    self.recent.setItemIcon(self.recent.count() - 1, icon)
            if running:
                self.recent.insertSeparator(self.recent.count())
            for name, title in running:
                short = title if len(title) <= 40 else title[:39] + "…"
                self.recent.addItem(self.tr("Running now: {name}.exe · {title}").format(name=name, title=short), name)
                icon = appicons.icon_of(name)
                if icon is not None:
                    self.recent.setItemIcon(self.recent.count() - 1, icon)
            if trigger == "app":
                self.recent.insertSeparator(self.recent.count())
                self.recent.addItem(self.tr("Browse for a program file…"), self.BROWSE)
            wide_popup(self.recent)
        self.recent.setVisible(bool(seen) or trigger == "app")

    def _show_lighting_inputs(self):
        kind = self.lighting.value()
        self.color.setVisible(kind in ("color", "breathing"))
        self.period.setVisible(kind == "breathing")
        hints = {
            "art": self.tr("Takes two colors from the picture of what's playing: the album in Spotify, the "
                           "video's thumbnail, or the game's cover in your Steam library. They change with "
                           "each song."),
            "screen": self.tr("Uses your Screen sampler settings from Lightsync."),
            "audio": self.tr("Uses your Audio visualizer settings from Lightsync."),
            "wave": self.tr("Uses your Color wave settings from Lightsync."),
            "dpi": self.tr("Uses your DPI colors from Lightsync."),
        }
        self.lighting_hint.setText(hints.get(kind, ""))
        self.lighting_hint.setVisible(kind in hints)

    def _read_rule(self, quiet=False):
        """The rule as the editor shows it, or None (with the reason in the hint) when it can't be
        saved. quiet: the hint isn't touched."""
        r = self.editing
        r.name = self.name.text().strip() or self.tr("Rule")
        if not self.state.onboard:
            r.pc = True
            r.profiles, r.profile = list(self._rule_profiles), self._rule_default
            if r.id == WINDOWS_ID:
                r.name, r.trigger, r.value, r.lighting = "Windows", "default", rules.DEFAULT, None
                return r
        r.trigger = self.trigger.value() or "media"
        r.value = rules.DEFAULT if r.trigger == "default" else self.value.text().strip()
        r.lighting = self.lighting.value() if self._has_lights() else None
        r.color = self.color.color().name()
        r.period_ms = self.period.slider.value()
        r.slot = self.slot.value()
        r.wait_s = self.wait_box.currentData()
        if not r.value:
            if not quiet:
                self.value_hint.setText(self.tr("Pick or type the program first.") if r.trigger == "app" else
                                        self.tr("Type what to look for first."))
            if self.state.onboard:
                return None
            r.value = ""  # Windows Mode: kept as it is, and not used until it has one
        return r  # Windows Mode: one with no profile yet is kept too (the profiles section says what to do)

    def _save(self, require_profile=True):
        r = self._read_rule()
        if r is None:
            return
        if require_profile and self.state.onboard and not r.lighting and not r.slot and not self._has_lights():
            self.value_hint.setText(self.tr("Pick a profile slot for this rule to switch to."))
            return
        if self.editing_new:
            self.engine.add(r)
        else:
            self.engine.update(r)
        self._close_editor()

    def _changed(self, *_):
        """Windows Mode: something in the editor changed; Done saves it."""
        if self.editing is not None and not self.state.onboard and not self._binding:
            self._touched = True
            self._show_unsaved()

    def _snapshot(self):
        """Windows Mode: the rule as the editor shows it (a dict), to tell whether it changed."""
        if self.editing is None or self.state.onboard:
            return None
        r = self._read_rule(quiet=True)
        return None if r is None else copy.deepcopy(r).to_dict()

    def rule_unsaved(self):
        """Windows Mode: the editor holds changes Done hasn't saved. A new rule counts once anything
        in it is set (it watches for something, has a profile, or was changed)."""
        if self.editing is None or self.state.onboard:
            return False
        now = self._snapshot()
        if self.editing_new:
            return bool(self._touched or (now and (now.get("value") or now.get("profiles"))))
        return now != self._baseline

    def _show_unsaved(self):
        title = self.tr("New rule") if self.editing_new else self.tr("Edit rule")
        self.editor_title.setText(title + (" •" if self.rule_unsaved() else ""))
        self.draft_changed()

    def _commit(self):
        """Windows Mode: save the rule as the editor shows it (Done, or Save when asked). A rule
        without a game or an app to watch for, or without a profile, is kept too, and isn't used
        until it has both."""
        r = self._read_rule()
        if r is None:
            return False
        if self.editing_new or not any(x.id == r.id for x in self.engine.rules):
            self.engine.add(copy.deepcopy(r))
            self.editing_new = False
        else:
            self.engine.update(copy.deepcopy(r))
        self._touched = False
        self._baseline = self._snapshot()
        self._show_profile_inputs()  # Copy and Delete, now that it's saved
        self._show_unsaved()
        return True

    def _done(self):
        """Done: save the rule (if anything changed, or it's a new one with something set) and go
        back to the list."""
        if self.rule_unsaved() and not self._commit():
            return
        self._close_editor()

    def _escape(self):
        """Esc: the changes are thrown away and it's back to the list (Discard)."""
        self._discard_rule()

    def _discard_rule(self):
        """Discard (or Esc): back to the list, the rule as it was saved (a new one: not added)."""
        if self.editing is not None:
            self._close_editor()

    # the top bar's Discard and Save while a rule is in the editor
    def has_draft(self):
        return self.editing is not None

    def draft_unsaved(self):
        return self.editing is not None and not self.state.onboard and self.rule_unsaved()

    def apply_draft(self):
        if self.state.onboard:
            self._save()
        else:
            self._done()

    def discard_draft(self):
        self._discard_rule()

    def resolve_rule(self):
        """Before leaving the rule editor (Windows Mode) with changes Done hasn't saved: Save,
        Discard or Keep editing. True when it may go ahead; the editor is then closed."""
        if not self.rule_unsaved():
            return True
        answer = ask_unsaved_rule(self.panel.window(), self.name.text().strip() or self.tr("New rule"))
        if answer == "save":
            if not self._commit():
                return False
        elif answer != "discard":
            return False  # keep editing
        self._close_editor()
        return True

    def has_unsaved(self):
        return self.rule_unsaved()

    def can_leave(self):
        """Another page, ON-BOARD memory, quitting: a rule not saved with Done asks first. An editor
        left with nothing changed closes (Windows Mode), so the top bar's editing ends too."""
        if not self.resolve_rule():
            return False
        if self.editing is not None and not self.state.onboard:  # resolved: nothing left to lose
            self._close_editor()
        return True

    def _new_from_editor(self):
        if self.resolve_rule():
            self.new_rule(self.tr("New rule"), "app", "")

    def _copy_rule(self):
        rule_id = self.editing.id if self.editing is not None and not self.editing_new else None
        if rule_id is None or not self.resolve_rule():
            return
        saved = next((r for r in self.engine.rules if r.id == rule_id), None)
        if saved is not None:
            self.copy_rule(saved)

    def copy_rule(self, rule):
        """Copy: a new rule like this one, with the same profiles, opened to change what it watches
        for; Done saves it."""
        new = replace(copy.deepcopy(rule), id=rules.new_id(), name=self.tr("{name} copy").format(name=rule.name))
        self.edit(new, new=True)

    def _save_rule_file(self):
        """Save… in the editor: the rule as it shows it (saving it in G502 Hub is Done's job)."""
        r = self._read_rule() if self.editing is not None else None
        if r is not None:
            self.save_rule_file(copy.deepcopy(r))

    def save_rule_file(self, rule):
        """Save…: the rule and a copy of its profiles in a rule file, to keep or to share."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        where = rulestore.folder()  # Documents\g502\rules
        where.mkdir(parents=True, exist_ok=True)
        start = str(where / (pcprofiles.safe_name(rule.name) + rulefiles.SUFFIX))
        path, _ = QFileDialog.getSaveFileName(self.panel, self.tr("Save the rule"), start,
                                              self.tr("G502 Hub rules (*{suffix})").format(suffix=rulefiles.SUFFIX))
        if not path:
            return
        if not path.lower().endswith(rulefiles.SUFFIX):
            path += rulefiles.SUFFIX
        try:
            Path(path).write_text(rulefiles.export(rule), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self.panel, self.tr("Save the rule"), str(e))
            return
        self.state.status.emit("ok", self.tr("Saved the rule “{name}” to {file}").format(name=rule.name,
                                                                                       file=Path(path).name))

    def _load_rule_file(self):
        """Load…: a rule file: the rule is added, and its profiles join the ones saved on this PC."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        s = self.state
        title = self.tr("Load a rule")
        if s.onboard or not s.connected:
            return
        if not self.resolve_rule():
            return
        where = rulestore.folder()  # Documents\g502\rules
        where.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(self.panel, title, str(where),
                                              self.tr("G502 Hub rules (*{suffix})").format(suffix=rulefiles.SUFFIX))
        if not path:
            return
        try:
            rule, copies = rulefiles.parse(Path(path).read_text(encoding="utf-8"))
            rule, left_out = rulefiles.bring_in(rule, copies, s.device_id, s.pc_names)
        except (OSError, UnicodeDecodeError, rulefiles.RuleFileError) as e:
            QMessageBox.warning(self.panel, title, self.tr("Couldn't load {filename}: {error}").format(
                filename=Path(path).name, error=e))
            return
        s.pc_refresh()
        rule.profiles = [p for p in rule.profiles if p in s.pc_names]
        if rule.profile not in rule.profiles:
            rule.profile = rule.profiles[0] if rule.profiles else None
        if left_out:
            QMessageBox.information(self.panel, title, self.tr(
                "These profiles weren't in the file, or are for another mouse, so they weren't added: {names}")
                .format(names=", ".join(left_out)))
        self.state.status.emit("ok", self.tr("Loaded the rule “{name}”: Done saves it").format(name=rule.name))
        self.edit(rule, new=True)

    def _delete(self):
        if self.editing is not None and not self.editing_new:
            rule = next((r for r in self.engine.rules if r.id == self.editing.id), self.editing)
            self.delete(rule)
        self._close_editor(keep=False)

    def delete(self, rule):
        """Delete a rule; Undo puts it back where it was."""
        index = next((i for i, r in enumerate(self.engine.rules) if r.id == rule.id), len(self.engine.rules))
        self.engine.remove(rule.id)
        if self.toast:
            self.toast(self.tr("Rule “{name}” deleted").format(name=rule.name), lambda: self.engine.insert(rule, index))

    def _close_editor(self, keep=True):
        """Back to the list (what's saved stays as it is; Done saves first)."""
        self.editing = None
        self.pages.setCurrentIndex(0)
        self._show_rules()
        self.show_scroll_hints()
        self.draft_changed()  # editing's over: the DPI and battery come back

    # ------------------------------------------------------------ page

    def _has_lights(self):
        return bool(self.state.zones) or not self.state.connected

    def refresh(self):
        self._show_intro()
        self.slot_names()
        self._show_now()
        self.load_btn.setVisible(not self.state.onboard)
        if self.editing is not None and self.editing.pc == self.state.onboard:  # the other mode's rule
            self.editing = None
            self.pages.setCurrentIndex(0)
        if self.editing is not None:
            self._show_profile_inputs()
        if self.pages.currentIndex() == 0:
            self._show_rules()

    def _show_intro(self):
        if not self.state.onboard:
            self.intro.setText(self.tr("Like G HUB: each game or app has its own profiles, and its default one "
                                       "loads while it's in front. Windows has the rest: its default is used when "
                                       "nothing else matches."))
            return
        self.intro.setText(self.tr("The mouse follows what you do: a game, an app, a video. The first rule that "
                                   "matches wins; when none does, your profile comes back."))

    def slot_names(self):
        count = len(self.state.profiles) or 5  # the HERO's 5 until a mouse is read
        for value in self.slot.values:
            if value:
                self.slot.set_choice_visible(value, value <= count)
                profile = self.state.profile(value) if value <= len(self.state.profiles) else None
                name_suffix = f" · {profile.label}" if profile and profile.label else ""
                self.slot.set_choice_text(value, self.tr("Slot {value}").format(value=value) + name_suffix)
