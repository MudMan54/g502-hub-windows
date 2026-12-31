"""Device access off the UI thread, and the editable state of the mouse."""

import time

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QThread, QTimer, Signal, Slot

from .. import backup, macrostore, onboard, pcprofiles, settings
from ..device import (HERO_POSITIONS, MODE_ONBOARD, ROM, DeviceAsleep, DeviceNotFound, G502, NoPermission,
                      dpi_range_summary, is_rgb, led_block, saved_leds)
from ..hidpp import ERR_NOT_ALLOWED, HidppError

SAVE_DELAY_MS = 700
POLL_MS = 250
WIRELESS_POLL_MS = 1000  # each poll is two requests over the radio
RECONNECT_MS = 2000
BATTERY_MS = 60_000
WORK_SLOT = 1  # with ON-BOARD memory off, the onboard slot the profile from the PC is copied into
ONBOARD_DEFAULT = False  # ON-BOARD memory is off until it's turned on


class _Worker(QObject):
    finished = Signal(object, object, object)  # callback, result, error

    def __init__(self):
        super().__init__()
        self.dev = None

    @Slot(object, object)
    def run(self, fn, callback):
        result = error = None
        try:
            if self.dev is None:
                self.dev = G502()
            result = fn(self.dev)
        except (OSError, DeviceNotFound) as e:
            # Unplugged, or never there: reopen on the next call
            self._drop()
            error = e
        except HidppError as e:
            # Through a receiver, look for the mouse again next time: it may be on its cable now,
            # and the receiver says it doesn't know it (#21). An error from the mouse itself
            # means it's there: keep it open, or every refused request reconnects (#29).
            if self.dev is not None and self.dev.wireless and e.receiver:
                self._drop()
            error = ConnectionError(str(e)) if e.unreachable else e
        except Exception as e:  # bad values
            error = e
        self.finished.emit(callback, result, error)

    def _drop(self):
        if self.dev is not None:
            self.dev.close()
        self.dev = None


class Bridge(QObject):
    """Runs callables against the G502 on one worker thread, in order."""

    _submit = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.pending = 0
        self._thread = QThread()
        self._worker = _Worker()
        self._worker.moveToThread(self._thread)
        self._submit.connect(self._worker.run)
        self._worker.finished.connect(self._finished)
        self._thread.start()

    def call(self, fn, done=None):
        """fn(dev) runs on the worker; done(result, error) runs on the UI thread."""
        self.pending += 1
        self._submit.emit(fn, done)

    @Slot(object, object, object)
    def _finished(self, callback, result, error):
        self.pending -= 1
        if callback:
            callback(result, error)

    def wait_idle(self, timeout=5.0):
        deadline = time.monotonic() + timeout
        while self.pending and time.monotonic() < deadline:
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)

    def stop(self):
        self._thread.quit()
        self._thread.wait(2000)


class MouseState(QObject):
    """What the UI edits: the onboard profiles (5 on most G502s), plus live device state."""

    connectedChanged = Signal(bool)
    loaded = Signal()
    profileEdited = Signal(int)  # slot
    activeChanged = Signal()
    batteryChanged = Signal()
    status = Signal(str, str)  # kind (busy, ok, error, info), text
    ledsSynced = Signal()  # an animated effect on the mouse restarted: led_epoch says when
    lightsReset = Signal()  # the mouse just showed its saved lighting again (a profile (re)loaded)
    pendingChanged = Signal(bool)  # edits wait for Save (ON-BOARD memory off) / they're saved
    onboardChanged = Signal(bool)  # ON-BOARD memory turned on or off
    pcChanged = Signal()  # the profiles saved on the PC, or the one in use, changed
    pcRenamed = Signal(str, str)  # old name, new name

    def __init__(self):
        super().__init__()
        self.bridge = Bridge()
        self.connected = False
        self.no_permission = False
        self.name = ""
        self.model, self.device_id = "G502 HERO", "046d:c08b"  # until a mouse is read
        self.positions = HERO_POSITIONS  # where each button slot is (device.Model.positions)
        self.photo = "hero"  # which picture of the mouse (gui/photo.py PHOTOS)
        self.wireless = False
        self.connection = "cable"  # "receiver", "powerplay" or "wireless" (device.G502.connection)
        self.battery = None  # (percent, charging) on a mouse with a battery
        self.asleep = None  # the model of a wireless mouse that's asleep or out of range
        self.asleep_since = None
        self.firmware = []
        self.info = None
        self.zones = []
        self.dpi_range = (100, 25600, 50)
        self.dpi_ranges = [(100, 25600, 50)]
        self.intervals = [1, 2, 4, 8]
        self.directory = None
        self.profiles = []  # slot n is profiles[n - 1]
        self.empty = set()  # slots whose sector holds no valid profile (erased, or a bad CRC)
        self.factory = []
        self.pages = {}  # sector -> bytes, for sectors that aren't profiles (onboard macros)
        self.active_slot = None
        self.dpi_index = None
        self._dirty = {}  # slot -> needs a firmware reload to apply
        # ON-BOARD memory on: the profiles are the mouse's slots, and edits go to the mouse on
        # their own. Off (the default): the profiles are files on this PC; the one in use is
        # copied into WORK_SLOT, and edits wait for Save.
        self.onboard = bool(settings.load().get("onboard_memory", ONBOARD_DEFAULT))
        self.pc_names = []  # profiles saved on the PC for this mouse
        self.pc_current = None  # the one in use (in WORK_SLOT)
        self._pc_parts = []  # the app's own per-profile things: the Lua script, app-run buttons
        self._pc_macro_ids = set()  # macros the saved profiles play: their memory isn't freed
        self._pc_waiting = None  # a profile a rule or G9 asked for while edits weren't saved
        self._pc_started_for = None  # the mouse Windows Mode has started on Windows Default for
        self._free_pages_later = False  # macro pages to free once held edits are written
        self._dpi_target = None  # DPI index to land on after the next reload
        self._after_load = None  # said in place of "Ready" once the mouse has been read again
        # Windows Mode: each profile's DPI level as it was last left, for each mouse, kept in settings
        self._pc_levels, self._pc_levels_for = {}, None
        self.activeChanged.connect(self._pc_note_level)
        self._backed_up = False
        self._loading = False
        self._led_pending = {}
        # zone -> time.monotonic() when the mouse's effect on it last started, so the picture's
        # color cycle and breathing run in step with the real lights
        self.led_epoch = {}
        self.live_leds = False  # a live effect drives the lights: leave them alone
        self._rgb_preview = False  # Windows Mode shows X PLUS lighting edits by holding the lights
        self._dpi_pending = None  # the DPI the slider is on, until it's sent
        self._dpi_sending = False
        self._dpi_live = True  # False once the mouse refuses live DPI on this connection

        self._save_timer = QTimer(self, singleShot=True, interval=SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self.flush)
        self.poll_ms = POLL_MS
        self._poll_timer = QTimer(self, interval=POLL_MS)
        self._poll_timer.timeout.connect(self._poll)
        self._led_timer = QTimer(self, singleShot=True, interval=40)
        self._led_timer.timeout.connect(self._send_led_preview)
        self._dpi_timer = QTimer(self, singleShot=True, interval=40)
        self._dpi_timer.timeout.connect(self._send_dpi_preview)
        self._battery_timer = QTimer(self, interval=BATTERY_MS)
        self._battery_timer.timeout.connect(self._read_battery)

    # ------------------------------------------------------------ loading

    def start(self):
        self.load()
        self._poll_timer.start()

    def load(self):
        if self._loading:
            return
        self._loading = True

        def job(dev):
            if dev.get_mode() != MODE_ONBOARD:
                dev.set_mode(MODE_ONBOARD)
            # A mouse G HUB never set up runs its factory profiles, which can't be written (#12)
            copied = dev.user_directory() is None
            if copied:
                backup.save(backup.dump(dev))
                dev.init_user_profiles()
            directory = dev.read_directory()
            rom = onboard.Directory.decode(dev.read_sector(ROM))
            dpi_ranges = dev.dpi_ranges()
            return {
                "name": dev.name(), "model": dev.model, "device_id": dev.device_id,
                "positions": dev.info.positions, "photo": dev.info.photo, "wireless": dev.wireless,
                "connection": dev.connection,
                "battery": dev.battery(),
                "firmware": dev.firmware(), "info": dev.onboard_info(),
                "zones": dev.led_zones(), "dpi_range": dpi_range_summary(dpi_ranges),
                "dpi_ranges": dpi_ranges,
                "intervals": dev.report_intervals(), "directory": directory,
                "profiles": [dev.read_profile(e.sector) for e in directory.entries],
                "factory": [dev.read_profile(e.sector) for e in rom.entries],
                # Sectors that aren't profiles hold onboard macros (or nothing)
                "pages": {n: dev.read_sector(n) for n in range(1, dev.onboard_info().sector_count)
                          if n not in {e.sector for e in directory.entries}},
                "active": dev.get_current_profile(), "dpi_index": dev.get_current_dpi_index(),
                "copied": copied,
            }

        if not self.connected:
            self.status.emit("busy", self.tr("Looking for the mouse…"))
        self.bridge.call(job, self._loaded)

    def _loaded(self, data, error):
        self._loading = False
        self.no_permission = isinstance(error, NoPermission)
        if self.no_permission:
            self._set_connected(False)
            self.status.emit("error", self.tr("The mouse is plugged in, but this user isn't allowed to open it yet."))
            return
        if error:
            self._set_connected(False)
            if not isinstance(error, (OSError, DeviceNotFound)):
                self.status.emit("error", self.tr("Could not read the mouse: {error}").format(error=error))
            elif isinstance(error, DeviceAsleep):
                self._fell_asleep(error.model)
                self.status.emit("info", self._asleep_text(error.model))
            else:
                self.asleep = self.asleep_since = None  # its receiver is gone too: not just asleep
                self.status.emit("info", self.tr("No supported G502 found (is it plugged in?)")
                                 if isinstance(error, DeviceNotFound) else self.tr("Mouse disconnected"))
            return
        # Held edits (auto_write off) survive the mouse sleeping or reconnecting, if it's the same
        # mouse with the same profile sectors
        held = {}
        if (not self.auto_write and self._dirty and self.directory is not None
                and data["device_id"] == self.device_id
                and [e.sector for e in data["directory"].entries] == [e.sector for e in self.directory.entries]):
            held = {slot: (self.profiles[slot - 1], reload) for slot, reload in self._dirty.items()}
        for key in ("name", "model", "device_id", "firmware", "info", "zones", "dpi_range", "dpi_ranges",
                    "intervals", "directory", "profiles", "factory", "dpi_index", "pages", "positions",
                    "photo", "wireless", "connection", "battery"):
            setattr(self, key, data[key])
        self.active_slot = self.slot_of(data["active"])
        self.empty = {n for n, p in enumerate(self.profiles, 1) if not onboard.crc_ok(p.raw)}
        self.set_poll_ms(POLL_MS)
        self._dirty.clear()
        for slot, (profile, reload) in held.items():
            self.profiles[slot - 1] = profile
            self.empty.discard(slot)
            self._dirty[slot] = reload
        self.pendingChanged.emit(bool(self._dirty))
        self._backed_up |= data["copied"]  # the copy was backed up first
        self._dpi_live = True
        self.asleep = self.asleep_since = None
        self._set_connected(True)
        self.batteryChanged.emit()
        self.loaded.emit()
        self._lights_reset()
        note, self._after_load = self._after_load, None
        self.status.emit("ok", self.tr("Copied the factory profiles to the mouse's memory, so they can be edited")
                         if data["copied"] else note or self.tr("Ready"))
        if not self.onboard:
            self._pc_enter()

    def _fell_asleep(self, model):
        if self.asleep is None:
            self.asleep, self.asleep_since = model, time.time()

    def _asleep_text(self, model):
        return self.tr("The {model} is asleep or out of range. Move it to wake it up.").format(model=model)

    def _set_connected(self, connected):
        if connected != self.connected:
            self.connected = connected
            self._poll_timer.setInterval(self.poll_ms if connected else RECONNECT_MS)
            if connected and self.battery is not None:
                self._battery_timer.start()
            else:
                self._battery_timer.stop()
            self.connectedChanged.emit(connected)

    def _read_battery(self):
        if self.connected and not self.bridge.pending:
            self.bridge.call(lambda dev: dev.battery(), self._battery_read)

    def _battery_read(self, battery, error):
        if not error and battery != self.battery:
            self.battery = battery
            self.batteryChanged.emit()

    def set_poll_ms(self, ms):
        """How often to read the active profile and DPI level (faster for DPI-linked effects)."""
        self.poll_ms = max(ms, WIRELESS_POLL_MS) if self.wireless else ms
        if self.connected:
            self._poll_timer.setInterval(self.poll_ms)

    def slot_of(self, sector):
        for n, entry in enumerate(self.directory.entries, 1):
            if entry.sector == sector:
                return n
        return None

    def sector_of(self, slot):
        return self.directory.entries[slot - 1].sector

    def _poll(self):
        if not self.connected:
            self.load()
            return
        if self.bridge.pending:
            return
        self.bridge.call(lambda dev: (dev.get_current_profile(), dev.get_current_dpi_index()),
                         self._polled)

    def _polled(self, result, error):
        if error:
            if self.wireless:
                self._fell_asleep(self.model)
            self._set_connected(False)
            self.status.emit("info", self._asleep_text(self.model) if self.wireless
                             else self.tr("Mouse disconnected"))
            return
        slot, dpi_index = self.slot_of(result[0]), result[1]
        if not self.onboard and self.pc_current is not None and slot not in (None, WORK_SLOT):
            self._pc_cycled()  # G9 on the mouse: the next profile on the PC, in the working slot
            return
        if (slot, dpi_index) != (self.active_slot, self.dpi_index):
            switched = slot != self.active_slot
            self.active_slot, self.dpi_index = slot, dpi_index
            self.activeChanged.emit()
            if switched:  # G9 on the mouse: its new profile's lights started at some point we missed
                self._lights_reset()

    # ------------------------------------------------------------ editing

    def profile(self, slot=None):
        slot = slot or self.active_slot
        return self.profiles[slot - 1] if slot else None

    def edit(self, mutate, slot=None, reload=True, dpi_index=None):
        """Change a profile in memory and save it to the mouse shortly after.

        `dpi_index`: the DPI level the active profile should be on once reloaded,
        for edits that move levels around.
        """
        slot = slot or self.active_slot
        self.fill_empty(slot)  # an edit to an empty slot starts from its factory profile
        mutate(self.profiles[slot - 1])
        if dpi_index is not None and slot == self.active_slot:
            self.dpi_index = self._dpi_target = dpi_index
        self._dirty[slot] = self._dirty.get(slot, False) or reload
        self.profileEdited.emit(slot)
        if not self.auto_write:  # held until Save
            self.status.emit("info", self.tr("Unsaved"))
            self.pendingChanged.emit(True)
            return
        self.status.emit("busy", self.tr("Unsaved changes…"))
        self._save_timer.start()

    @property
    def auto_write(self):
        """Edits go to the mouse on their own (ON-BOARD memory on), or wait for Save (off)."""
        return self.onboard

    @property
    def key_slot(self):
        """Which profile the app's own per-profile things (Lua script, app-run buttons) belong to:
        the active slot with ON-BOARD memory on, 0 (the profile from the PC) with it off."""
        return self.active_slot if self.onboard else 0

    @property
    def has_pending(self):
        """Edits not saved yet."""
        return bool(self._dirty)

    def set_onboard(self, on):
        """Turn ON-BOARD memory on or off. The caller has asked about unsaved edits first."""
        on = bool(on)
        if on == self.onboard:
            return
        if not on:
            self.flush()  # what's waiting goes to its slot first
            self._pc_started_for = None  # Windows Mode starts on Windows Default
        self.onboard = on
        self._pc_waiting = None
        settings.update(onboard_memory=on)
        if on and self._dirty:
            self.flush()
        self.onboardChanged.emit(on)
        if not on:
            self._pc_enter()
        self.pcChanged.emit()
        self.pendingChanged.emit(self.has_pending)
        self.status.emit("ok", self.tr("ON-BOARD memory: the profiles are the mouse's own") if on else
                         self.tr("Windows Mode: the profiles are saved on this PC"))

    def write_now(self):
        """Save the held edits: to the profile file and the mouse (ON-BOARD memory off)."""
        if not self.onboard and self.pc_current is not None:
            self.pc_save()
        else:
            self.flush(force=True)

    def discard_changes(self, reload=True, note=None):
        """Forget the held edits and read the profiles from the mouse again (which holds the profile
        as it was last saved or loaded). reload=False: another profile is about to be loaded.
        `note`: said once the mouse has been read (in place of "Ready")."""
        self._after_load = note
        self._save_timer.stop()
        self._dirty.clear()
        self._free_pages_later = False
        self._pc_waiting = None
        self.pendingChanged.emit(False)
        if not self.onboard and self.pc_current is not None:
            try:
                pc = pcprofiles.read(self.pc_current, self.device_id, self._sector_size())
                self._pc_apply_parts(pc)
            except (OSError, ValueError):
                pass
        if reload:
            self.load()
        self._end_rgb_preview()

    def flush(self, force=False):
        """Write the edited profiles to the mouse. With auto_write off, only when forced ("Write to mouse")."""
        self._save_timer.stop()
        if not self._dirty or not self.connected or not (self.auto_write or force):
            return
        jobs = []
        held = dict(self._dirty)
        for slot, reload in sorted(self._dirty.items()):
            data = self.profiles[slot - 1].encode()
            self.profiles[slot - 1].raw = data
            jobs.append((self.sector_of(slot), data, reload))
        self._dirty.clear()
        self.pendingChanged.emit(False)
        need_backup = not self._backed_up
        dpi_target, self._dpi_target = self._dpi_target, None

        def job(dev):
            if need_backup:
                backup.save(backup.dump(dev))
            for sector, data, _ in jobs:
                dev.write_sector(sector, data)
            current = dev.get_current_profile()
            if any(sector == current and reload for sector, _, reload in jobs):
                dev.reload_current_profile(dpi_target)
            return len(jobs)

        def done(count, error):
            if error:
                self.status.emit("error", self.tr("Saving failed: {error}").format(error=error))
                if not self.auto_write:  # still held: "Write to mouse" can try again
                    for slot, reload in held.items():
                        self._dirty[slot] = self._dirty.get(slot, False) or reload
                    self.pendingChanged.emit(True)
                return
            self._backed_up = True
            if self.onboard:  # Windows Mode says what was saved or loaded itself
                self.status.emit("ok", self.tr("Saved to mouse"))
            if any(reload for _, _, reload in jobs):
                self._rgb_preview = False  # reloading gave X PLUS lights back to the profile
                self._lights_reset()  # reloading the profile restarted its lights
            if self._free_pages_later and not self._dirty:
                self._free_pages_later = False
                self.free_macro_pages()

        if self.onboard:
            self.status.emit("busy", self.tr("Saving to mouse…"))
        self.bridge.call(job, done)

    def fill_empty(self, slot):
        """Put the factory profile into an empty slot before it's used, so the mouse never runs garbage."""
        if slot in self.empty and self.factory:
            self.reset_slot(slot)

    def activate(self, slot):
        if not 1 <= slot <= len(self.directory.entries):
            return  # a rule made for a mouse with more slots
        self.fill_empty(slot)
        self.flush()
        if not self.directory.entries[slot - 1].enabled:
            self.set_slot_enabled(slot, True)  # the mouse won't switch to a disabled slot
        sector = self.sector_of(slot)

        def done(_, error):
            if error:
                self.status.emit("error", self.tr("Could not switch profile: {error}").format(error=error))
                return
            self.active_slot, self.dpi_index = slot, self.profile(slot).default_dpi_index
            self.activeChanged.emit()
            self._lights_reset()

        self.bridge.call(lambda dev: dev.set_current_profile(sector), done)

    def set_slot_enabled(self, slot, enabled):
        if enabled:
            self.fill_empty(slot)
        entries = self.directory.entries
        if not enabled and not any(e.enabled for e in entries[:slot - 1] + entries[slot:]):
            self.status.emit("error", self.tr("At least one profile has to stay included"))
            self.profileEdited.emit(slot)  # puts the checkbox back
            return
        entries[slot - 1].enabled = enabled
        data = self.directory.encode(self.info.sector_size)
        self.directory.raw = data
        sectors = {e.sector for e in entries if e.enabled}

        def job(dev):
            current = dev.get_current_profile()
            dev.write_sector(0, data)
            # Directory writes can shift it. Disabling the active slot moves the mouse on to
            # the next enabled one, and the next poll shows that.
            if current in sectors:
                dev.set_current_profile(current)

        def done(_, e):
            if e:
                self.status.emit("error", f"Saving failed: {e}")
            elif self.onboard:
                self.status.emit("ok", "Saved to mouse")

        self.bridge.call(job, done)

    def erase_slots(self, slots, done=None):
        """Erase profile slots from the mouse's memory. A backup of all of it is saved first.

        Their sectors are erased and they leave the profile cycle (an erased slot is filled from
        its factory profile again when it's next used). The directory is written first, so the
        mouse never points at an erased slot, and a mouse on an erased slot moves to one that
        stays. At least one slot always stays: asking for all of them does nothing. Held edits
        are dropped. done(error) runs once the mouse is read again.
        """
        slots = sorted({n for n in slots if 1 <= n <= len(self.directory.entries)})
        if not slots or len(slots) == len(self.directory.entries) or not self.connected:
            return
        size = self.info.sector_size
        self._save_timer.stop()
        self._dirty.clear()
        self._free_pages_later = False
        self.pendingChanged.emit(False)
        erased = b"\xff" * size
        entries = [onboard.DirEntry(e.sector, e.enabled) for e in self.directory.entries]
        gone = [entries[n - 1].sector for n in slots]
        target = None
        for n in slots:
            entries[n - 1].enabled = False
        kept = [e for n, e in enumerate(entries, 1) if n not in slots]
        if not any(e.enabled for e in kept):
            kept[0].enabled = True  # the mouse needs one profile in its cycle
        directory = onboard.Directory(entries).encode(size)
        if self.active_slot in slots:
            target = next(e.sector for e in kept if e.enabled)

        def job(dev):
            backup.save(backup.dump(dev))
            if target is not None:
                dev.set_current_profile(target)
            dev.write_sector(0, directory)
            for sector in gone:
                dev.write_sector(sector, erased, allow_bad_crc=True)

        def finished(_, error):
            if error:
                self.status.emit("error", self.tr("Erasing failed: {error}").format(error=error))
            else:
                self.status.emit("ok", self.tr("Erased"))
            self._erase_done = (done, error, True)
            self.loaded.connect(self._after_erase)
            self.load()  # what the mouse holds now

        self._backed_up = True
        self.status.emit("busy", self.tr("Erasing…"))
        self.bridge.call(job, finished)

    def _after_erase(self):
        self.loaded.disconnect(self._after_erase)
        done, error, some = getattr(self, "_erase_done", (None, None, False))
        self._erase_done = None
        if some and not error:
            self.free_macro_pages()  # macros only the erased profiles played
        if done:
            done(error)

    def reset_slot(self, slot):
        """Replace a slot with its factory profile."""
        factory = self.factory[(slot - 1) % len(self.factory)]
        self.profiles[slot - 1] = onboard.Profile.decode(onboard.seal(factory.raw))
        self.empty.discard(slot)
        self.edit(lambda p: None, slot)

    # ------------------------------------------------------------ profiles saved on the PC

    def _sector_size(self):
        return self.info.sector_size if self.info else 255

    def add_pc_part(self, part):
        """Something the app keeps per profile: part.pc_store(pc, slot) puts it into a profile
        being saved (from `slot`, 0 for the profile in use), part.pc_apply(pc) takes it from a
        profile being loaded."""
        self._pc_parts.append(part)

    def _pc_store_parts(self, pc, slot):
        for part in self._pc_parts:
            part.pc_store(pc, slot)

    def _pc_apply_parts(self, pc):
        for part in self._pc_parts:
            part.pc_apply(pc)

    def pc_refresh(self):
        """Read the list of saved profiles again (and which macros they play)."""
        self.pc_names = pcprofiles.names(self.device_id)
        ids = set()
        for name in self.pc_names:
            try:
                pc = pcprofiles.read(name, self.device_id, self._sector_size())
            except (OSError, ValueError):
                continue
            ids |= set(pc.macros.values()) | set(pc.app_macros.values())
        self._pc_macro_ids = ids
        self.pcChanged.emit()

    def _pc_remember(self, name):
        self.pc_current = name
        current = dict(settings.load().get("pc_current", {}))
        if name:
            current[self.device_id] = name
        else:
            current.pop(self.device_id, None)
        settings.update(pc_current=current)

    def _pc_macro_map(self, profile):
        """{page: macro id} for the macros a profile's buttons play."""
        owned = settings.load().get("macro_pages", {})
        by_page = {int(n): mid for mid, n in owned.items()}
        pages = {b.page for b in profile.buttons + profile.gshift if isinstance(b, onboard.Macro)}
        return {str(p): by_page[p] for p in sorted(pages) if p in by_page}

    def _pc_relink(self, pc):
        """Point a saved profile's macro buttons at where their macros are now; a macro that's
        gone leaves its button disabled."""
        owned = settings.load().get("macro_pages", {})
        alive = macrostore.ids()
        for bindings in (pc.profile.buttons, pc.profile.gshift):
            for i, b in enumerate(bindings):
                if not isinstance(b, onboard.Macro):
                    continue
                mid = pc.macros.get(str(b.page))
                page = owned.get(mid) if mid in alive else None
                if page is not None and int(page) in self.pages:
                    bindings[i] = onboard.Macro(page=int(page), offset=b.offset)
                else:
                    bindings[i] = onboard.Disabled()
                    pc.notes.append(self.tr("A button's macro no longer exists, so it's disabled"))
        return pc

    def _pc_enter(self):
        """Windows Mode and the mouse read: make sure the working slot holds the profile in use.
        Windows Default is made the first time (from what the mouse runs now) and is what each
        session, and each switch to Windows Mode, starts on."""
        if self.onboard or not self.connected or self.directory is None or not self.profiles:
            return
        self.pc_refresh()
        if pcprofiles.DEFAULT not in self.pc_names:
            self._pc_make_default()
        if pcprofiles.DEFAULT not in self.pc_names:
            return
        starting = self._pc_started_for != self.device_id
        self._pc_started_for = self.device_id
        current = self.pc_current if self.pc_current in self.pc_names else pcprofiles.DEFAULT
        if starting:
            current = pcprofiles.DEFAULT
        if WORK_SLOT in self._dirty:  # edits held across a reconnect: keep them
            self._pc_remember(current)
            self.pcChanged.emit()
            return
        self._pc_put(current, quiet=True)

    def _pc_make_default(self):
        """Save Windows Default from the profile the mouse runs now (with its script and app-run
        buttons): the only profile made for you. (What slot 1 held before is in the backup of the
        mouse's memory.)"""
        slot = self.active_slot or WORK_SLOT
        pc = pcprofiles.PcProfile(pcprofiles.DEFAULT, onboard.Profile.decode(self.profiles[slot - 1].encode()))
        pc.macros = self._pc_macro_map(pc.profile)
        self._pc_store_parts(pc, slot)
        try:
            pcprofiles.write(pc, self.device_id)
        except OSError as e:
            self.status.emit("error", self.tr("Couldn't save the profiles on this PC: {error}").format(error=e))
            return
        self.pc_refresh()
        self.status.emit("ok", self.tr("Saved the mouse's profile on this PC as Windows Default"))

    def _levels(self):
        """Windows Mode: {profile name: DPI level as last left} for this mouse."""
        if self._pc_levels_for != self.device_id:
            stored = settings.load().get("pc_dpi_levels")
            mine = stored.get(self.device_id) if isinstance(stored, dict) else None
            self._pc_levels = dict(mine) if isinstance(mine, dict) else {}
            self._pc_levels_for = self.device_id
        return self._pc_levels

    def _save_levels(self):
        stored = settings.load().get("pc_dpi_levels")
        stored = dict(stored) if isinstance(stored, dict) else {}
        stored[self.device_id] = dict(self._levels())
        settings.update(pc_dpi_levels=stored)

    def _remember_level(self, name, level):
        levels = self._levels()
        if name is None or level is None or levels.get(name) == level:
            return
        levels[name] = level
        self._save_levels()

    def _pc_note_level(self):
        """The level the profile in use is on now (a DPI button, a switch), kept for next time."""
        if not self.onboard and self.connected and self.pc_current and self.active_slot == WORK_SLOT:
            self._remember_level(self.pc_current, self.dpi_index)

    def _pc_leaving(self, name):
        """Remember the DPI level the profile `name` is leaving on."""
        if name is None or self.dpi_index is None:
            return
        self._remember_level(name, self.dpi_index)
        if self.active_slot == WORK_SLOT:  # ask the mouse, in case a DPI button came after the last poll
            def got(level, error):
                if not error:
                    self._remember_level(name, level)
            self.bridge.call(lambda dev: dev.get_current_dpi_index(), got)

    def _pc_level(self, name, profile):
        """(level, remembered): where `name` was last left if it still has that level, else its default."""
        level = self._levels().get(name)
        if isinstance(level, int) and level in [slot for slot, _ in profile.dpi_levels()]:
            return level, True
        return profile.default_dpi_index, False

    def _pc_put(self, name, quiet=False, switch=False, brief=False):
        """Copy a saved profile into the working slot and switch the mouse to it (`switch`: even
        if the app thinks it's there already)."""
        try:
            pc = self._pc_relink(pcprofiles.read(name, self.device_id, self._sector_size()))
        except (OSError, ValueError) as e:
            self.status.emit("error", self.tr("Couldn't load “{name}”: {error}").format(name=name, error=e))
            return False
        profile = pc.profile
        if is_rgb(self.zones):  # one saved from another G502 stores its lighting a little differently
            block = led_block(0, self.zones)
            profile.set_led(block, profile.leds[block], rgb=True)
        data = profile.encode()
        same = WORK_SLOT not in self.empty and self.profiles[WORK_SLOT - 1].encode() == data
        # Each profile keeps its own DPI level, from one switch to the next and from one session to the
        # next: the one going away is remembered as it is, and the one coming in goes back to where it
        # was (never left yet: its default level). The same one written again (a reconnect) keeps
        # the level it's on.
        switching = name != self.pc_current
        starting = self.pc_current is None  # the app starting, or Windows Mode coming on
        if switching and not starting:
            self._pc_leaving(self.pc_current)
        start_dpi, remembered = self._pc_level(name, profile)
        # Starting with nothing remembered and nothing to write, the mouse stays as it is.
        land = switching and (not starting or remembered or not same)
        if not same:
            profile.raw = data
            self.profiles[WORK_SLOT - 1] = profile
            self.empty.discard(WORK_SLOT)
            self._dirty[WORK_SLOT] = True
            if land:
                self._dpi_target = start_dpi
            self.flush(force=True)
        elif land and self.active_slot == WORK_SLOT:
            # the same settings under another name: nothing to write, but it still goes to its level
            self.bridge.call(lambda dev: dev.set_current_dpi_index(start_dpi))
        new_level = land and self.dpi_index != start_dpi
        if new_level:
            self.dpi_index = start_dpi
        if switch or self.active_slot != WORK_SLOT or not self.directory.entries[WORK_SLOT - 1].enabled:
            self.activate(WORK_SLOT)  # loading the slot starts it on its default level…
            if land:  # …so then over to its own
                def landed(_, error):
                    if not error and self.active_slot == WORK_SLOT and self.dpi_index != start_dpi:
                        self.dpi_index = start_dpi
                        self.activeChanged.emit()
                self.bridge.call(lambda dev: dev.set_current_dpi_index(start_dpi), landed)
        self._pc_apply_parts(pc)
        self._pc_remember(name)
        self._pc_waiting = None
        self._end_rgb_preview()
        self.pcChanged.emit()
        if new_level:  # after pc_current, so it's seen as part of the switch
            self.activeChanged.emit()
        self.profileEdited.emit(WORK_SLOT)
        if pc.notes:
            self.status.emit("info", " ".join(dict.fromkeys(pc.notes)))
        elif not quiet:  # a rule's switch (an app came to the front) says so for 2 seconds
            self.status.emit("brief" if brief else "ok", self.tr("Loaded “{name}”").format(name=name))
        return True

    def pc_load(self, name):
        """Load a saved profile (the caller has asked about unsaved edits first)."""
        if self.onboard or not self.connected:
            return False
        self._save_timer.stop()
        self._dirty.pop(WORK_SLOT, None)
        self.pendingChanged.emit(self.has_pending)
        return self._pc_put(name)

    def request_pc(self, name):
        """A rule, G9 or a script asks for a saved profile. With unsaved edits it waits: they're
        never thrown away or saved without asking."""
        if self.onboard or not self.connected or name not in self.pc_names:
            return False
        if name == self.pc_current:
            self._pc_waiting = None
            return True
        if self._dirty:
            if self._pc_waiting != name:
                self._pc_waiting = name
                self.status.emit("info", self.tr("“{name}” is waiting: save or discard your changes first")
                                 .format(name=name))
            return False
        return self._pc_put(name, brief=True)

    def _pc_cycled(self):
        """G9 moved the mouse off the working slot: load the next saved profile into it instead,
        or go back when there's nothing else to load or edits aren't saved."""
        if self.bridge.pending:
            return
        names = self.pc_names
        if len(names) > 1 and not self._dirty:
            i = names.index(self.pc_current) if self.pc_current in names else -1
            self._pc_put(names[(i + 1) % len(names)], switch=True)
            return
        if self._dirty:
            self.status.emit("info", self.tr("Save or discard your changes before switching profiles"))
        self.activate(WORK_SLOT)

    def pc_save(self, name=None):
        """Save the profile being edited, under its name or a new one, and write it to the mouse."""
        name = pcprofiles.safe_name(name) if name else self.pc_current
        if not name or not self.connected:
            return False
        self.fill_empty(WORK_SLOT)
        pc = pcprofiles.PcProfile(name, onboard.Profile.decode(self.profiles[WORK_SLOT - 1].encode()))
        pc.macros = self._pc_macro_map(pc.profile)
        self._pc_store_parts(pc, 0)
        try:
            pcprofiles.write(pc, self.device_id)
        except OSError as e:
            self.status.emit("error", self.tr("Couldn't save “{name}”: {error}").format(name=name, error=e))
            return False
        self._pc_remember(name)
        self._pc_waiting = None
        self.flush(force=True)
        self.pc_refresh()
        self.status.emit("ok", self.tr("Saved “{name}”").format(name=name))
        return True

    def pc_save_copy(self, name):
        """Save what's being edited as another profile, leaving the one in use as it is."""
        name = pcprofiles.safe_name(name)
        self.fill_empty(WORK_SLOT)
        pc = pcprofiles.PcProfile(name, onboard.Profile.decode(self.profiles[WORK_SLOT - 1].encode()))
        pc.macros = self._pc_macro_map(pc.profile)
        self._pc_store_parts(pc, 0)
        pcprofiles.write(pc, self.device_id)
        self.pc_refresh()
        return name

    def pc_new(self, name):
        """A new profile saved on the PC with the mouse's factory settings (no Lua script, no
        buttons the app runs). With no factory profile read, the settings in use."""
        name = pcprofiles.safe_name(name)
        if self.factory:
            profile = onboard.Profile.decode(onboard.seal(self.factory[0].raw))
        else:
            self.fill_empty(WORK_SLOT)
            profile = onboard.Profile.decode(self.profiles[WORK_SLOT - 1].encode())
        pc = pcprofiles.PcProfile(name, profile)
        pc.macros = self._pc_macro_map(pc.profile)
        pcprofiles.write(pc, self.device_id)
        self.pc_refresh()
        return name

    def pc_rename(self, old, new):
        if pcprofiles.DEFAULT in (old, pcprofiles.safe_name(new)):
            raise ValueError(self.tr("Windows Default keeps its name"))
        new = pcprofiles.rename(old, new)
        levels = self._levels()
        if new != old and old in levels:  # its DPI level goes with it
            levels[new] = levels.pop(old)
            self._save_levels()
        if old == self.pc_current:
            self._pc_remember(new)
        self.pc_refresh()
        if new != old:
            self.pcRenamed.emit(old, new)
        return new

    def pc_delete(self, name):
        if name == pcprofiles.DEFAULT:
            raise ValueError(self.tr("Windows Default can't be deleted"))
        if name == self.pc_current:
            raise ValueError(self.tr("Load another profile first"))
        pcprofiles.delete(name)
        if self._levels().pop(name, None) is not None:
            self._save_levels()
        self.pc_refresh()
        self.free_macro_pages()  # macros only it played

    def pc_import(self, path):
        name = pcprofiles.import_file(path, self.device_id, self._sector_size())
        self.pc_refresh()
        return name

    def pc_script(self, name):
        """The Lua script saved with a profile on the PC."""
        try:
            return pcprofiles.read(name, self.device_id, self._sector_size()).script
        except (OSError, ValueError):
            from ..scripts import ProfileScript
            return ProfileScript()

    def pc_set_script(self, name, script):
        """Save a Lua script into a profile on the PC (Apply on the Scripts page), leaving the
        rest of the file as it was saved."""
        try:
            pc = pcprofiles.read(name, self.device_id, self._sector_size())
            pc.script = script
            pcprofiles.write(pc, self.device_id)
        except (OSError, ValueError) as e:
            self.status.emit("error", self.tr("Couldn't save “{name}”: {error}").format(name=name, error=e))

    # ------------------------------------------------------------ onboard macros

    def macro_references(self, sector):
        """(slot, layer, button) of every binding that plays the macro stored in `sector`."""
        out = []
        for slot, profile in enumerate(self.profiles, 1):
            for layer, bindings in enumerate((profile.buttons, profile.gshift)):
                out += [(slot, layer, i) for i, b in enumerate(bindings)
                        if isinstance(b, onboard.Macro) and b.page == sector]
        return out

    def macro_sector(self, macro_id):
        """Where a macro stored in the mouse lives, reusing its sector or taking a blank one."""
        owned = settings.load().get("macro_pages", {})
        if macro_id in owned and int(owned[macro_id]) in self.pages:
            return int(owned[macro_id])
        mine = {int(v) for v in owned.values()}
        for n, data in sorted(self.pages.items()):
            if n not in mine and data == b"\xff" * len(data) and not self.macro_references(n):
                return n
        raise IOError("the mouse's memory has no room for another macro; delete one first")

    def store_macro(self, macro_id, data, done=None):
        """Write macro bytes (format 1, ending with END) into the mouse; done(sector, error)."""
        try:
            sector = self.macro_sector(macro_id)
        except IOError as e:
            if done:
                done(None, e)
            return
        size = self.info.sector_size
        if len(data) > size - 2:
            if done:
                done(None, ValueError("macro too long for one sector"))
            return
        page = onboard.seal(data + b"\xff" * (size - 2 - len(data)) + b"\0\0")
        need_backup = not self._backed_up

        def job(dev):
            if need_backup:
                backup.save(backup.dump(dev))
            dev.write_sector(sector, page)
            return sector

        def finished(result, error):
            if not error:
                self._backed_up = True
                self.pages[sector] = page
                owned = settings.load().get("macro_pages", {})
                owned[macro_id] = sector
                settings.update(macro_pages=owned)
            if done:
                done(result, error)
        self.bridge.call(job, finished)

    def free_macro_pages(self, keep=()):
        """Erase sectors holding our macros that no binding plays any more (except ids in `keep`).

        While edits are held (auto_write off), the profiles saved on the mouse may still play them:
        that waits until the edits are written."""
        if not self.auto_write and self._dirty:
            self._free_pages_later = True
            return
        owned = settings.load().get("macro_pages", {})
        alive = macrostore.ids()
        keep = set(keep) | (self._pc_macro_ids & alive)  # profiles saved on the PC still play them
        unused = {mid: int(n) for mid, n in owned.items()
                  if mid not in keep and not self.macro_references(int(n))}
        if not unused:
            return
        size = self.info.sector_size

        def job(dev):
            for sector in unused.values():
                dev.write_sector(sector, b"\xff" * size, allow_bad_crc=True)

        def finished(_, error):
            if error:
                self.status.emit("error", self.tr("Couldn't free macro memory: {error}").format(error=error))
                return
            left = settings.load().get("macro_pages", {})
            for mid, sector in unused.items():
                left.pop(mid, None)
                self.pages[sector] = b"\xff" * size
            settings.update(macro_pages=left)
        self.bridge.call(job, finished)

    def replace_slot(self, slot, profile):
        """Put an imported profile into a slot."""
        profile = onboard.Profile.decode(profile.encode())
        if is_rgb(self.zones):  # one shared from another G502 stores its lighting a little differently
            block = led_block(0, self.zones)
            profile.set_led(block, profile.leds[block], rgb=True)
        self.profiles[slot - 1] = profile
        self.empty.discard(slot)
        self.edit(lambda p: None, slot)

    def copy_slot(self, source, target):
        copy = onboard.Profile.decode(self.profiles[source - 1].encode())
        self.profiles[target - 1] = copy
        self.empty.discard(target)
        self.edit(lambda p: None, target)

    # ------------------------------------------------------------ live previews

    def preview_led(self, zone, effect):
        """Show lighting on the mouse right away, throttled, without saving.

        0x8071 lights (the X PLUS) have to be taken from the firmware to show anything. With
        ON-BOARD memory the edit is saved a moment later anyway, so they wait for that; in Windows
        Mode edits wait for Save, so they're shown now and given back on Save, Discard or Load."""
        if is_rgb(self.zones) and self.onboard:
            return
        self._led_pending[zone] = effect
        if not self._led_timer.isActive():
            self._led_timer.start()

    def _send_led_preview(self):
        pending, self._led_pending = self._led_pending, {}

        def job(dev):
            if self.live_leds:
                return False  # a rule or a live effect took the lights meanwhile: leave them to it
            for zone, effect in pending.items():
                dev.set_led(zone, effect, persistence=0)
            return True
        rgb = is_rgb(getattr(self, "zones", ()))  # some callers lend this to a stand-in state

        def done(sent, error):
            if rgb and (sent or error):
                self._rgb_preview = True  # the app holds the X PLUS lights until they're given back
            if not error and sent:
                now = time.monotonic()
                self.led_epoch.update({zone: now for zone in pending})
                self.ledsSynced.emit()

        if self.connected:
            self.bridge.call(job, done)

    def _lights_reset(self):
        """The mouse is showing its saved lighting again: a live effect or a rule takes it back right
        away, otherwise the picture gets in step with it."""
        self.lightsReset.emit()
        self.sync_leds()

    def sync_leds(self, older_than=None):
        """Start the active profile's color cycle or breathing over (in RAM: nothing is saved) and
        note when, so the picture can run in step with the mouse. older_than: only if the last
        start is at least that many seconds ago (clocks drift a little)."""
        profile = self.profile()
        if not (self.connected and profile is not None and self.zones) or self.live_leds:
            return
        animated = {z: e for z, e in saved_leds(profile, self.zones).items() if e is not None
                    and e.effect in (0x03, 0x0A)}
        if is_rgb(self.zones):  # it can't be restarted by itself: it did when the profile loaded
            if older_than is None:
                self.led_epoch.update({z: time.monotonic() for z in animated})
                self.ledsSynced.emit()
            return
        if older_than is not None:
            now = time.monotonic()
            animated = {z: e for z, e in animated.items() if now - self.led_epoch.get(z, 0) >= older_than}
        for zone, effect in animated.items():
            if zone not in self._led_pending:  # a color being picked right now wins
                self.preview_led(zone, effect)

    def _end_rgb_preview(self):
        """Windows Mode: the lighting being shown isn't wanted any more (discarded, or another
        profile loaded): the X PLUS shows the profile's own lighting again."""
        if self._rgb_preview and not self.live_leds:
            self._rgb_preview = False
            self.release_lighting()

    def release_lighting(self):
        """Give 0x8071 lights back to the firmware, which shows the profile's lighting again."""
        if self.connected:
            self.bridge.call(lambda dev: dev.set_led_software_control(False), lambda _, error: error or self._lights_reset())

    def preview_dpi(self, dpi):
        """Set the mouse to `dpi` right away, without saving, while a DPI level is dragged.

        Throttled, with one request on its way at a time, so a drag never queues up behind a
        save. Some firmware refuses this in onboard mode (the G502 X LIGHTSPEED's 0x2202 says
        "not allowed", #29): then it isn't asked again, and the DPI applies once it's saved.
        """
        if not (self.connected and self._dpi_live):
            return
        self._dpi_pending = dpi
        if not self._dpi_sending and not self._dpi_timer.isActive():
            self._dpi_timer.start()

    def _send_dpi_preview(self):
        dpi, self._dpi_pending = self._dpi_pending, None
        if dpi is None or not self.connected:
            return
        self._dpi_sending = True
        self.bridge.call(lambda dev: dev.set_dpi(dpi), self._dpi_previewed)

    def _dpi_previewed(self, _, error):
        self._dpi_sending = False
        if isinstance(error, HidppError) and error.means(ERR_NOT_ALLOWED):
            self._dpi_live, self._dpi_pending = False, None
        elif self._dpi_pending is not None:
            self._dpi_timer.start()

    # ------------------------------------------------------------ backups

    def backup_now(self, done):
        self.bridge.call(lambda dev: str(backup.save(backup.dump(dev))), done)

    def restore(self, path, done):
        def job(dev):
            backup.save(backup.dump(dev))
            return backup.restore(dev, backup.load(path), log=lambda _: None)

        def finished(result, error):
            done(result, error)
            if not error:
                self.load()

        if not self.auto_write:  # restoring a backup replaces held edits too
            self._dirty.clear()
            self.pendingChanged.emit(False)
        self.flush()
        self.bridge.call(job, finished)

    def shutdown(self):
        self._poll_timer.stop()
        if not self.onboard and self.connected and self.pc_current:
            self._pc_leaving(self.pc_current)  # its level, from the mouse, for next time
        self.flush()
        self.bridge.wait_idle()
        self.bridge.stop()
