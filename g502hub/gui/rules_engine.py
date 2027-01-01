"""Runs the rules: watches what's happening and applies the first matching rule.

Windows Mode works like G HUB: each rule (a game or an app) has its own profiles saved on the PC,
one of them its default, loaded while the rule matches. The Windows rule (always there, last)
holds the profiles no other rule has; its default (Windows Default to start with) is used when
nothing else matches, and while G502 Hub itself is in front, unless you pick another profile there
to edit it. ON-BOARD memory has its own rules, which switch the mouse's slots.

The rules are saved one file each in Documents\\G502 Hub\\rules (rulestore.py)."""

import os
import time

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal

from .. import pcprofiles, rules, rulestore, settings
from . import appicons
from ..pcprofiles import DEFAULT
from ..rules import Rule

TICK_MS = 200
# Edit mode (a profile loaded to edit while the rules want another) ends after this many minutes
# without a change to the profile or a click or key press in G502 Hub (Settings › Edit mode)
EDIT_TIMEOUT_CHOICES = tuple(range(1, 16))
EDIT_TIMEOUT_DEFAULT = 5


def edit_timeout_min():
    """Edit mode's timeout in minutes, as Settings has it (1-15)."""
    try:
        minutes = int(settings.load().get("edit_timeout_min", EDIT_TIMEOUT_DEFAULT))
    except (TypeError, ValueError):
        minutes = EDIT_TIMEOUT_DEFAULT
    return min(max(minutes, EDIT_TIMEOUT_CHOICES[0]), EDIT_TIMEOUT_CHOICES[-1])


WINDOWS_ID = "windows"  # the Windows rule: nothing else matches
# How long a rule stays on after what it matched goes away. A song changing, a pause between
# tracks or a notification taking the focus for a moment then doesn't flip the lights (and the
# profile) back to the usual ones and back again.
GRACE_S = rules.WAIT_DEFAULT_S["media"]  # the defaults by kind: see rules.WAIT_DEFAULT_S
WINDOW_GRACE_S = rules.WAIT_DEFAULT_S["app"]


def grace_for(rule):
    """How long a rule that stopped matching is kept, in case it's back at once: its own wait, or
    its kind's."""
    return rule.wait()


class RulesEngine(QObject):
    changed = Signal()  # the context, the rules or the matching rule changed
    # Windows Mode: G502 Hub lost the front while a profile picked to edit (or unsaved changes) is
    # loaded and the rules want another: (the profile edited, the rules' profile). Answer with
    # finish_editing() or keep_editing(); askClosed when the question is moot (back in G502 Hub).
    askDone = Signal(str, str)
    askClosed = Signal()
    editingChanged = Signal()  # rule_profile, picked or holding changed (the Profile window shows them)
    # Edit mode's time ran out: (the profile edited, the rules' profile). askTimedOut: it has
    # unsaved changes, so answer as for askDone; editTimedOut: it had none, and the rules took over.
    askTimedOut = Signal(str, str)
    editTimedOut = Signal(str)

    def __init__(self, state, live):
        super().__init__()
        self.state = state
        self.live = live
        saved = rulestore.load()  # both modes' (see Rule.pc)
        old = None if saved else settings.load().get("rules")  # where earlier versions kept them
        self.rules = rules.load(saved or old)
        self._upgrade_rules(moving=bool(old))
        if old and self._store():
            settings.remove("rules")
        self.watcher = None
        self.context = None
        self.active = None       # the matching Rule
        self.error = None
        self.seen_apps = []    # recently active window classes, newest first
        self.seen_media = []   # recently playing media titles, newest first
        self._slot_before = None  # where to go back to when a rule that switched slots ends
        self._gone_since = None  # when the active rule stopped matching (it ends after GRACE_S)
        if hasattr(state, "pcRenamed"):
            state.pcRenamed.connect(self._profile_renamed)
        for signal in ("onboardChanged", "connectedChanged"):
            if hasattr(state, signal):
                getattr(state, signal).connect(self._forget_wanted)
        # Windows Mode
        self._wanted = None   # the profile the rules last asked for
        self._waiting = False  # it waits for unsaved changes to be saved or discarded
        self.picked = None     # a profile picked in G502 Hub, to edit: kept while G502 Hub is in front
        self._was_own = False  # G502 Hub was in front at the last look
        self.rule_profile = None  # the profile the active rule wants (the Windows rule's in G502 Hub)
        self.holding = None    # "asking": the done-editing question is out; "editing": kept on purpose
        self.timed_out = False  # edit mode's time ran out and the question about unsaved changes is out
        self._timer = QTimer(self, interval=TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._edit_clock = QTimer(self, singleShot=True)
        self._timeout_ms = None  # edit mode's length while it lasts
        self._edit_clock.timeout.connect(self._edit_timed_out)
        self.editingChanged.connect(self._watch_edit_mode)
        for signal in ("profileEdited", "pendingChanged"):  # changes to the profile count as activity
            if hasattr(state, signal):
                getattr(state, signal).connect(self.note_activity)

    def start(self):
        try:
            from ..context import ContextWatcher
        except ImportError as e:
            self.error = f"Can't watch apps and games: {e}"
            return
        self.watcher = ContextWatcher()
        self.watcher.start()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        if self.watcher is not None:
            self.watcher.stop()

    # ------------------------------------------------------------ editing

    def save(self):
        self._store()
        self.changed.emit()

    def _store(self):
        """Write the rules to their files; False (and the status line says why) when that fails."""
        try:
            rulestore.save([r.to_dict() for r in self.rules])
        except OSError as e:
            if hasattr(self.state, "status"):
                self.state.status.emit("error", QCoreApplication.translate(
                    "RulesEngine", "Couldn't save the rules in {folder}: {error}").format(
                    folder=str(rulestore.folder()), error=e))
            return False
        return True

    def add(self, rule):
        if rule.pc:  # before the Windows rule, which stays last
            at = next((n for n, r in enumerate(self.rules) if r.id == WINDOWS_ID), len(self.rules))
            self.rules.insert(at, rule)
        else:
            self.rules.append(rule)
        self.save()

    def update(self, rule):
        self.rules = [rule if r.id == rule.id else r for r in self.rules]
        self.save()

    def remove(self, rule_id):
        if rule_id == WINDOWS_ID:
            return  # always there
        self.rules = [r for r in self.rules if r.id != rule_id]
        self.save()

    def insert(self, rule, index):
        """Put a rule back at its place in the order (undoing a delete)."""
        self.rules.insert(min(max(index, 0), len(self.rules)), rule)
        self.save()

    def _profile_renamed(self, old, new):
        """A profile saved on the PC got another name (or none: it was deleted): the rules that
        have it follow. A rule losing its default takes its first other profile."""
        if self._wanted == old:
            self._wanted = new or None
        if self.picked == old:
            self.picked = new or None
        changed = False
        for rule in self.rules:
            if not rule.pc or (old not in rule.profiles and rule.profile != old):
                continue
            rule.profiles = [new if p == old else p for p in rule.profiles if new or p != old]
            if rule.profile == old:
                rule.profile = new or (rule.profiles[0] if rule.profiles else
                                       DEFAULT if rule.id == WINDOWS_ID else None)
            changed = True
        if changed:
            self.save()

    # ------------------------------------------------------------ Windows Mode: rules and their profiles

    def windows_rule(self):
        """The Windows rule: nothing else matches. Always there (see _upgrade_rules)."""
        return next(r for r in self.rules if r.id == WINDOWS_ID)

    def game_rules(self):
        """Windows Mode's rules for games and apps, in the order they're checked."""
        return [r for r in self.rules if r.pc and r.id != WINDOWS_ID]

    def windows_profiles(self, names=None):
        """The Windows rule's profiles: the saved ones no other rule has (Windows Default first)."""
        names = list(self.state.pc_names if names is None else names)
        taken = {p for r in self.game_rules() for p in r.profiles}
        return [n for n in names if n == DEFAULT or n not in taken]

    def rules_with(self, profile):
        """The rules a saved profile is in (the Windows rule when no other has it)."""
        out = [r for r in self.game_rules() if profile in r.profiles]
        return out or [self.windows_rule()]

    def _upgrade_rules(self, moving=False):
        """Make sure the Windows rule is there, and bring rules from earlier versions over: a
        rule that loaded one profile has it as its only profile; a Windows default rule's profile
        becomes the Windows rule's default; a profile file holding a rule (the version before)
        gives it up to a rule named after the profile."""
        before = [r.to_dict() for r in self.rules]
        fallback = None
        kept = []
        for rule in self.rules:
            if rule.id == WINDOWS_ID:
                fallback = fallback or rule
                continue
            if rule.profile and not rule.pc:
                if rule.trigger == "default":
                    fallback = fallback or Rule(rule.name, "default", rules.DEFAULT, pc=True, profile=rule.profile)
                    continue
                rule.pc, rule.profiles = True, [rule.profile]
            if rule.pc and rule.profile and rule.profile not in rule.profiles:
                rule.profiles.insert(0, rule.profile)
            kept.append(rule)
        for name in pcprofiles.names_on_disk():
            saved = pcprofiles.read_rule(name)
            if saved is None:
                continue
            if name != DEFAULT:
                try:
                    kept.append(Rule.from_dict({**saved, "name": name, "pc": True, "profile": name,
                                                "profiles": [name], "id": rules.new_id()}))
                except (TypeError, ValueError):
                    pass
            try:
                pcprofiles.write_rule(name, None)
            except (OSError, ValueError):
                pass
        windows = Rule("Windows", "default", rules.DEFAULT, pc=True, profile=DEFAULT, id=WINDOWS_ID)
        if fallback is not None:
            windows.profile = fallback.profile or DEFAULT
            windows.name = "Windows"
        self.rules = kept + [windows]  # the Windows rule last: it's checked last
        if [r.to_dict() for r in self.rules] != before and not moving:  # moving: stored by the caller
            self._store()

    def _forget_wanted(self, *_):
        """ON-BOARD memory turned on or off, or the mouse (re)connected: ask again."""
        self._wanted, self._waiting = None, False
        self.timed_out = False
        if self.holding:
            self.holding = None
            self.askClosed.emit()
            self.editingChanged.emit()

    @property
    def editing(self):
        """Windows Mode: the profile loaded to edit when the rules want another (or None)."""
        s = self.state
        if getattr(s, "onboard", True) or not s.connected or not s.pc_current or self.rule_profile is None:
            return None
        return s.pc_current if s.pc_current != self.rule_profile else None

    def finish_editing(self):
        """Done editing: the rules take over again (the profile they want loads)."""
        was = (self.picked, self.holding)
        # what's loaded counts as asked for, so it isn't taken for a new pick; the rules' profile follows
        self.picked, self.holding, self._waiting = None, None, False
        self.timed_out = False
        self._wanted = getattr(self.state, "pc_current", None)
        self.askClosed.emit()
        if was != (None, None):
            self.editingChanged.emit()

    def keep_editing(self):
        """Keep editing: the edited profile stays loaded everywhere until finish_editing()."""
        self.holding = "editing"
        self.picked = self.picked or getattr(self.state, "pc_current", None)
        self.timed_out = False
        self.askClosed.emit()
        self.editingChanged.emit()
        self._start_edit_clock()  # its time starts over

    # ------------------------------------------------------------ edit mode's timeout

    def in_edit_mode(self):
        """Windows Mode: a profile is loaded to edit (the Editing chip: picked, or waiting on
        unsaved changes), or the question is out. Not just after Done, while the rules' profile
        is on its way."""
        return self.holding is not None or (self.editing is not None and (self.picked is not None or self._waiting))

    def _watch_edit_mode(self):
        if not self.in_edit_mode():
            self._edit_clock.stop()
            self._timeout_ms = None  # read again when edit mode next starts
        elif not self._edit_clock.isActive() and not self.timed_out:
            self._start_edit_clock()

    def note_activity(self, *_):
        """A change to the profile, or a click or key press in G502 Hub: edit mode's time starts over."""
        if self.in_edit_mode() and not self.timed_out:
            self._start_edit_clock()

    def timeout_changed(self):
        """Settings has a new length for edit mode: it applies from now (the time starts over)."""
        self._timeout_ms = None
        self.note_activity()

    def _start_edit_clock(self):
        if self._timeout_ms is None:  # from the settings once per edit mode, not on every click and key
            self._timeout_ms = edit_timeout_min() * 60_000
        self._edit_clock.start(self._timeout_ms)

    def _edit_timed_out(self):
        """Edit mode's time ran out: the rules take over again. With unsaved changes, ask first
        (they're never thrown away or saved without asking)."""
        self._edit_clock.stop()
        if not self.in_edit_mode():
            return
        s = self.state
        editing = self.editing or getattr(s, "pc_current", None) or ""
        if getattr(s, "has_pending", False):
            self.timed_out = True
            self.holding = "asking"
            self.askTimedOut.emit(editing, self.rule_profile or "")
            self.editingChanged.emit()
            return
        self.finish_editing()
        self.editTimedOut.emit(editing)

    def move(self, rule_id, step):
        i = next(n for n, r in enumerate(self.rules) if r.id == rule_id)
        j = min(max(i + step, 0), len(self.rules) - 1)
        self.rules.insert(j, self.rules.pop(i))
        self.save()

    # ------------------------------------------------------------ running

    def _tick(self):
        try:
            self._tick_once()
        finally:
            self._watch_edit_mode()  # a profile loading can end edit mode, too

    def _tick_once(self):
        ctx = self.watcher.current()
        if ctx != self.context:
            self.context = ctx
            self._remember(self.seen_apps, ctx.app)
            if ctx.app and ctx.pid:
                try:
                    appicons.seen(ctx.app, ctx.pid)  # its icon, kept for its rules and profiles
                except Exception:  # noqa: BLE001 - an icon is never worth a rule
                    pass
            for m in ctx.media:
                if m.status == "Playing":
                    self._remember(self.seen_media, m.title)
            self.changed.emit()
        windows_mode = not getattr(self.state, "onboard", True)
        own = windows_mode and is_own(ctx)
        if own:  # G502 Hub in front: no rule, straight away (the profile shown is the one edited)
            self._gone_since = None
            rule = None
        else:
            rule = self._settled(rules.first_match(self.mode_rules(), ctx))
        if windows_mode:
            self._follow(rule, own)
        if (rule.to_dict() if rule else None) != (self.active.to_dict() if self.active else None):
            self._switch(rule)
        # Recomputed every tick, so e.g. "any game" follows the game that's running; while a rule
        # waits out its grace, it keeps the game it had (no flash of the fallback color)
        game, art = ctx.game, rules.art_for(rule, ctx)
        if self._gone_since is not None and self.live.override:  # waiting out the grace: as it was
            game = game or self.live.override.get("game")
            art = art or self.live.override.get("art")
        self.live.set_override(None if rule is None or not rule.lighting else {
            "lighting": rule.lighting, "color": rule.color, "period_ms": rule.period_ms,
            "game": game, "art": art, "name": rule.name})

    def _settled(self, rule):
        """The rule to apply: the one that matches, but the active one for a moment more (grace_for)
        when nothing does (another rule matching takes over at once, and so does turning a rule off)."""
        active = self.active
        if rule is not None or active is None:
            self._gone_since = None
            return rule
        still_on = any(r.id == active.id and r.enabled for r in self.mode_rules())
        now = time.monotonic()
        if self._gone_since is None:
            self._gone_since = now
        current = next((r for r in self.mode_rules() if r.id == active.id), None) if still_on else None
        if current is not None and now - self._gone_since < grace_for(current):
            return current  # as it is now, should it have been edited meanwhile
        self._gone_since = None
        return None

    @staticmethod
    def _remember(seen, value, keep=12):
        if value:
            if value in seen:
                seen.remove(value)
            seen.insert(0, value)
            del seen[keep:]

    def _switch(self, rule):
        s = self.state
        before, self.active = self.active, rule
        if not getattr(s, "onboard", True):
            self._announce(rule, before)  # the profile follows in _follow
            return
        if rule and rule.slot and s.connected:
            if self._slot_before is None:
                self._slot_before = s.active_slot
            if s.active_slot != rule.slot:
                s.activate(rule.slot)
        elif self._slot_before is not None:
            # Go back, unless the user moved to another slot meanwhile
            if s.connected and before is not None and s.active_slot == before.slot:
                s.activate(self._slot_before)
            self._slot_before = None
        self._announce(rule, before)

    def _announce(self, rule, before):
        s = self.state
        # an app came to the front or went: said after the profile for 2 seconds
        if rule and rule.trigger != "default":
            s.status.emit("brief", self.tr("Rule “{name}” is on").format(name=rule.name))
        elif before and before.trigger != "default" and not (rule and rule.pc and not s.onboard):
            s.status.emit("brief", self.tr("Rule “{name}” ended").format(name=before.name))
        self.changed.emit()

    def mode_rules(self):
        """The rules that apply now: Windows Mode's for games and apps (the Windows rule is the
        fallback, see wanted_profile), or ON-BOARD memory's."""
        if getattr(self.state, "onboard", True):
            return [r for r in self.rules if not r.pc]
        return [r for r in self.game_rules() if r.value and r.profiles]  # one without both isn't used yet

    def wanted_profile(self, rule, own=False):
        """Windows Mode: the profile the rules ask for: the matching rule's default (or its first
        profile still saved); the Windows rule's default when none matches; the one picked in
        G502 Hub while it's in front."""
        names = self.state.pc_names
        if own and self.picked in names:
            return self.picked
        if rule is not None:
            for name in [rule.profile, *rule.profiles]:
                if name in names:
                    return name
        fallback = self.windows_rule().profile
        if fallback in names:
            return fallback
        return DEFAULT if DEFAULT in names else None

    def _follow(self, rule, own):
        """Windows Mode: load the profile the rules ask for. Unsaved changes make it wait (they're
        never thrown away or saved without asking); G9 or a script moving to another profile is
        left alone until the rules ask for something else."""
        s = self.state
        rule_profile = self.wanted_profile(rule)  # what the rules want, whatever's picked
        if rule_profile != self.rule_profile:
            self.rule_profile = rule_profile
            self.editingChanged.emit()
        if not s.connected:
            self._was_own = own
            return
        if own and self._was_own and self.holding != "editing" and not self._waiting \
                and s.pc_current in s.pc_names and s.pc_current != self._wanted:
            self.picked = s.pc_current  # picked in G502 Hub (the drop-down, Load, Save as): keep it to edit
            self.editingChanged.emit()
        leaving = self._was_own and not own
        self._was_own = own
        if own and self.holding == "asking" and not self.timed_out:  # back in G502 Hub before answering
            self.holding = None
            self.askClosed.emit()
            self.editingChanged.emit()
        if self.timed_out:
            return  # edit mode timed out with unsaved changes: the question waits for its answer
        wanted = self.wanted_profile(rule, own)
        if self.holding and not own:
            return  # the question is out, or the user keeps editing: the edited profile stays
        if self.holding == "editing" and own:
            wanted = s.pc_current if s.pc_current in s.pc_names else wanted
        if leaving and wanted is not None and wanted != s.pc_current \
                and (self.picked or getattr(s, "has_pending", False)):
            self.holding = "asking"  # ask before the edited profile goes
            self.askDone.emit(s.pc_current or "", wanted)
            self.editingChanged.emit()
            return
        if wanted is None or (wanted == self._wanted and not self._waiting):
            return
        self._wanted = wanted
        if s.request_pc(wanted):
            self._waiting = False
            if not own and wanted != self.picked and self.picked is not None:
                self.picked = None  # left G502 Hub and the rules took over
                self.editingChanged.emit()
        else:
            self._waiting = bool(getattr(s, "has_pending", False))


def is_own(ctx):
    """G502 Hub (any of its windows) is the window in front."""
    return ctx is not None and ctx.pid == os.getpid()
