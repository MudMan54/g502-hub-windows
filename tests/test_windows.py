"""The Windows port (g502hub/winplat.py and the Windows branches), run on any OS.

A fake `hid` module plays a LIGHTSPEED receiver (046d:c547) with a G502 X PLUS paired in slot 1,
built from the X PLUS's real memory dump. Like Windows, it has one device per HID collection,
refuses short reports written to the long collection, and gives every open handle a copy of each
input report. Nothing here touches real hardware, real input or the network.
"""

import json
import queue
import threading
from pathlib import Path

import pytest

from g502hub import device, hidpp, onboard, winplat
from g502hub.effects import spy

FIXTURE = json.loads((Path(__file__).parent / "fixtures/onboard-c095-probe.json").read_text(encoding="utf-8"))
RECEIVER_PID = 0xC547
LONG_PATH, SHORT_PATH = b"\\\\?\\hid#vid_046d&pid_c547&mi_02&col02", b"\\\\?\\hid#vid_046d&pid_c547&mi_02&col01"


class FakeMouse:
    """HID++ 2.0 answers of a G502 X PLUS, from its memory dump."""

    def __init__(self):
        self.features = [int(f, 16) for f in FIXTURE["features"]]
        self.size = FIXTURE["sector_size"]
        self.sectors = {int(k, 16): bytearray.fromhex(v) for k, v in FIXTURE["sectors"].items()}
        self.current = int(FIXTURE["active_sector"], 16)
        if device.ROM not in self.sectors:  # the probe didn't dump the factory directory: rebuild it
            info = bytes.fromhex(FIXTURE["description"])
            rom = [onboard.DirEntry(device.ROM + n + 1, True) for n in range(info[4])]
            self.sectors[device.ROM] = bytearray(onboard.Directory(rom).encode(self.size))
            for e in rom:
                self.sectors.setdefault(e.sector, bytearray(self.sectors[device.ROM + 1]))
        self.mode = 1
        self.writing = None
        self.dpi = 1600
        self.dpi_index = 1

    def answer(self, fidx, fn, p):
        """16 reply bytes, or an int HID++ error code."""
        if fidx >= len(self.features):
            return 0x06
        fid = self.features[fidx]
        if fid == 0x0000:
            if fn == 0:
                want = int.from_bytes(p[:2], "big")
                return bytes([self.features.index(want) if want in self.features else 0, 0, 0])
            return bytes([4, 2, p[2]])
        if fid == 0x0001:
            if fn == 0:
                return bytes([len(self.features) - 1])
            return self.features[p[0]].to_bytes(2, "big") + b"\0"
        if fid == 0x0005:
            name = b"G502 X PLUS"
            return bytes([len(name)]) if fn == 0 else name[p[0]:p[0] + 16]
        if fid == 0x1004 and fn == 1:
            return bytes([82, 8, 0, 0])
        if fid == 0x2201:
            if fn == 1:
                return b"\0" + (100).to_bytes(2, "big") + (0xE000 | 50).to_bytes(2, "big") + (25600).to_bytes(2, "big")
            if fn == 2:
                return b"\0" + self.dpi.to_bytes(2, "big") * 2
            if fn == 3:
                self.dpi = int.from_bytes(p[1:3], "big")
                return p[:3]
        if fid == 0x8100:
            return self.onboard(fn, p)
        return b""

    def onboard(self, fn, p):
        if fn == 0:
            return bytes.fromhex(FIXTURE["description"])
        if fn == 1:
            self.mode = p[0]
            return b""
        if fn == 2:
            return bytes([self.mode])
        if fn == 3:  # loading a profile starts it on its default DPI level, as the real mouse does
            self.current = int.from_bytes(p[:2], "big")
            data = self.sectors.get(self.current)
            if data is not None and data[1] <= 4:
                self.dpi_index = data[1]
            return b""
        if fn == 4:
            return self.current.to_bytes(2, "big")
        if fn == 5:
            sector, offset = int.from_bytes(p[:2], "big"), int.from_bytes(p[2:4], "big")
            if offset + 16 > self.size:
                return 0x02
            data = self.sectors.get(sector, bytearray(b"\xff" * self.size))
            return bytes(data[offset:offset + 16])
        if fn == 6:
            sector, offset, length = (int.from_bytes(p[i:i + 2], "big") for i in (0, 2, 4))
            if sector >= device.ROM:
                return 0x05
            self.writing = [sector, offset, length, b""]
            return b""
        if fn == 7:
            self.writing[3] += bytes(p[:16])
            return b""
        if fn == 8:
            sector, offset, length, data = self.writing
            buf = self.sectors.setdefault(sector, bytearray(b"\xff" * self.size))
            buf[offset:offset + length] = data[:length]
            self.writing = None
            return b"" if onboard.crc_ok(bytes(buf)) else 0x04
        if fn == 11:  # current DPI level
            return bytes([self.dpi_index])
        if fn == 12:
            self.dpi_index = p[0]
            return b""
        return 0x07


class FakeReceiver:
    """The receiver: forwards slot 1 to the mouse, answers other slots with HID++ 1.0 errors."""

    def __init__(self):
        self.mouse = FakeMouse()
        self.handles = []
        self.lock = threading.Lock()

    def broadcast(self, report):
        kind = "S" if report[0] == 0x10 else "L"
        with self.lock:
            for h in self.handles:
                if h.kind == kind and h.open:
                    h.inbox.put(report)

    def request(self, msg):
        msg = bytes(msg)
        index, fidx, func_sw = msg[1], msg[2], msg[3]
        if index != 1:
            self.broadcast(bytes([0x10, index, 0x8F, fidx, func_sw, 0x08, 0]))
            return
        reply = self.mouse.answer(fidx, func_sw >> 4, msg[4:].ljust(16, b"\0"))
        if isinstance(reply, int):
            self.broadcast(bytes([0x11, index, 0xFF, fidx, func_sw, reply]).ljust(20, b"\0"))
        else:
            self.broadcast(bytes([0x11, index, fidx, func_sw]) + bytes(reply).ljust(16, b"\0")[:16])

    def event(self, fidx, params):
        self.broadcast(bytes([0x11, 1, fidx, 0x00]) + bytes(params).ljust(16, b"\0"))


class FakeHandle:
    def __init__(self, receiver):
        self.receiver, self.inbox, self.open, self.kind = receiver, queue.Queue(), False, None

    def open_path(self, path):
        self.kind = {LONG_PATH: "L", SHORT_PATH: "S"}[path]
        self.open = True
        with self.receiver.lock:
            self.receiver.handles.append(self)

    def set_nonblocking(self, on):
        pass

    def read(self, size, timeout_ms=0):
        if not self.open:
            raise OSError("closed")
        try:
            return list(self.inbox.get(timeout=timeout_ms / 1000))
        except queue.Empty:
            return []

    def write(self, data):
        data = bytes(data)
        expected = 20 if self.kind == "L" else 7
        if len(data) != expected:  # Windows: the report must match the collection
            return -1
        self.receiver.request(data)
        return len(data)

    def close(self):
        self.open = False


class FakeHidModule:
    def __init__(self):
        self.receiver = FakeReceiver()

    def enumerate(self, vid, pid):
        base = {"vendor_id": vid, "product_id": RECEIVER_PID, "interface_number": 2, "serial_number": ""}
        return [
            base | {"usage_page": 0x0001, "usage": 0x0002, "path": b"mouse-collection", "interface_number": 1},
            base | {"usage_page": 0xFF00, "usage": 0x0001, "path": SHORT_PATH},
            base | {"usage_page": 0xFF00, "usage": 0x0002, "path": LONG_PATH},
            base | {"usage_page": 0xFF00, "usage": 0x0004, "path": b"dj-collection"},
        ]

    def device(self):
        return FakeHandle(self.receiver)


@pytest.fixture
def windows(monkeypatch, tmp_path):
    fake = FakeHidModule()
    monkeypatch.setattr(winplat, "IS_WINDOWS", True)
    monkeypatch.setattr(winplat, "_hid", lambda: fake)
    monkeypatch.setattr(winplat, "runtime_dir", lambda: tmp_path)
    yield fake
    for h in fake.receiver.handles:
        h.close()


# ------------------------------------------------------------ finding and opening the mouse

def test_the_receivers_hidpp_collections_become_one_node(windows):
    nodes = hidpp.hidpp_nodes(device.VID)
    assert len(nodes) == 1
    token, pid = nodes[0]
    assert pid == RECEIVER_PID
    assert winplat.decode_token(token) == {"L": LONG_PATH, "S": SHORT_PATH}


def test_the_mouse_is_found_in_its_receiver_slot(windows):
    token, pid, index = device.find_mouse()
    assert pid == RECEIVER_PID and index == 1


def test_the_x_plus_opens_through_the_receiver(windows):
    with device.G502() as mouse:
        assert mouse.model == "G502 X PLUS"
        assert mouse.connection == "receiver" and mouse.wireless
        assert mouse.name() == "G502 X PLUS"
        assert mouse.battery() == (82, False)
        assert mouse.onboard_info().sector_size == 255


def test_short_requests_go_to_the_short_collection(windows):
    """protocol_version() is a short report: written to the long collection, Windows would refuse it."""
    link = hidpp.Hidpp(device.find_mouse()[0], 1)
    try:
        assert link.protocol_version() == (4, 2)
    finally:
        link.close()


def test_without_a_short_collection_short_requests_go_long(windows, monkeypatch):
    token = winplat.encode_token(LONG_PATH)
    link = hidpp.Hidpp(token, 1)
    try:
        assert link.protocol_version() == (4, 2)
    finally:
        link.close()


def test_an_empty_slot_answers_with_a_receiver_error(windows):
    link = hidpp.Hidpp(device.find_mouse()[0], 3)
    try:
        with pytest.raises(hidpp.HidppError) as e:
            link.protocol_version(timeout=0.5, retries=0)
        assert e.value.unreachable
    finally:
        link.close()


# ------------------------------------------------------------ onboard memory over hidapi

def test_factory_profiles_are_copied_and_read_back_over_hidapi(windows):
    mouse_mem = windows.receiver.mouse
    assert 1 not in mouse_mem.sectors  # G HUB never set this one up: the factory profile runs
    with device.G502() as mouse:
        mouse.init_user_profiles()
        directory = mouse.read_directory()
        assert directory is not None and directory.entries
        first = mouse.read_profile(directory.entries[0].sector)
        first.dpi[0] = 1250
        mouse.write_sector(directory.entries[0].sector, first.encode())
        assert mouse.read_profile(directory.entries[0].sector).dpi[0] == 1250
    assert onboard.crc_ok(bytes(mouse_mem.sectors[1]))


def test_factory_sectors_stay_read_only(windows):
    with device.G502() as mouse:
        with pytest.raises((IOError, ValueError, hidpp.HidppError)):
            mouse.write_sector(device.ROM + 1, bytes(mouse.read_sector(device.ROM + 1)))


def test_the_lock_is_held_across_a_sequence(windows, tmp_path):
    with device.G502() as mouse:
        with mouse.exclusive():
            other = winplat.FileLock(tmp_path / "g502-hub.lock")
            assert not other.try_acquire()  # another process waits
        assert other.try_acquire()
        other.release()


def test_live_dpi(windows):
    with device.G502() as mouse:
        mouse.set_dpi(3200)
        assert mouse.get_dpi() == 3200


# ------------------------------------------------------------ Button Spy on its own handle

def test_button_spy_reads_events_on_a_second_handle(windows):
    fidx = windows.receiver.mouse.features.index(0x8110)
    token = device.find_mouse()[0]
    got = threading.Event()
    watcher = spy.ButtonSpy(token, fidx, device_index=1, on_change=got.set)
    watcher.start()
    try:
        assert watcher.state == "running"
        windows.receiver.event(fidx, b"\x00\x08")
        assert got.wait(2)
        assert watcher.changes() == [(0, 0x0008)]
    finally:
        watcher.stop()


def test_the_app_link_and_the_spy_both_get_replies(windows):
    """Windows gives each handle its own copy, so the spy never steals the app's replies."""
    token = device.find_mouse()[0]
    fidx = windows.receiver.mouse.features.index(0x8110)
    watcher = spy.ButtonSpy(token, fidx, device_index=1)
    watcher.start()
    link = hidpp.Hidpp(token, 1)
    try:
        for _ in range(5):
            assert link.protocol_version() == (4, 2)
    finally:
        link.close()
        watcher.stop()


# ------------------------------------------------------------ input translation

def test_every_key_the_app_can_send_has_a_windows_code():
    from g502hub import keys, lua_keys
    from g502hub.effects.macroplayer import CONSUMER_EVDEV
    needed = set(keys.HID_TO_EVDEV.values()) | set(keys.MODIFIER_EVDEV.values())
    needed |= {code for name, code in lua_keys.EVDEV_CODES.items() if name.startswith("KEY_")}
    missing = sorted(c for c in needed if c not in winplat.EVDEV_TO_WIN)
    assert missing == []
    # media keys: everything but brightness, which Windows has no key for
    media = {c for u, c in CONSUMER_EVDEV.items() if u not in (0x006F, 0x0070)}
    assert sorted(c for c in media if c not in winplat.EVDEV_TO_WIN) == []


def test_mouse_buttons_map_to_windows_buttons():
    from g502hub.effects.macroplayer import BUTTON_EVDEV
    for code in BUTTON_EVDEV.values():
        assert code in winplat.BUTTON_FLAGS
    assert winplat.BUTTON_FLAGS[0x113][2] == 1 and winplat.BUTTON_FLAGS[0x114][2] == 2  # back = X1, forward = X2


def test_scancodes_follow_the_pc_layout():
    assert winplat.EVDEV_TO_WIN[30] == ("scan", 0x1E, False)   # A
    assert winplat.EVDEV_TO_WIN[103] == ("scan", 0x48, True)   # Up arrow is extended
    assert winplat.EVDEV_TO_WIN[183] == ("vk", 0x7C, False)    # F13
    assert winplat.EVDEV_TO_WIN[164] == ("vk", 0xB3, True)     # play/pause


def test_modifier_monitor_codes_have_virtual_keys():
    from g502hub.lua_keys import ALL_MODIFIER_CODES
    assert set(ALL_MODIFIER_CODES) <= set(winplat.EVDEV_VK)


# ------------------------------------------------------------ battery, paths, wording

def test_battery_voltage_curve():
    assert winplat.voltage_percent(4300) == 100
    assert winplat.voltage_percent(3400) == 0
    levels = [winplat.voltage_percent(mv) for mv in range(3500, 4200, 10)]
    assert levels == sorted(levels)


def test_folders_follow_windows_conventions(monkeypatch, tmp_path):
    monkeypatch.setattr(winplat, "IS_WINDOWS", True)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert winplat.config_dir() == tmp_path / "Roaming" / "G502 Hub"
    assert winplat.data_dir() == tmp_path / "Local" / "G502 Hub"


# ------------------------------------------------------------ games, apps and media

def steam_library(tmp_path, appid=730, name="Counter-Strike 2", folder="Counter-Strike Global Offensive"):
    root = tmp_path / "Steam"
    (root / "steamapps" / "common" / folder).mkdir(parents=True)
    (root / "steamapps" / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n\t"installdir"\t\t"{folder}"\n}}\n')
    return root


def test_the_running_steam_game_comes_from_the_registry(monkeypatch, tmp_path):
    from g502hub import context
    root = steam_library(tmp_path)
    game_exe = root / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "bin" / "cs2.exe"
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: 730)
    monkeypatch.setattr(winplat, "processes", lambda: {4242: str(game_exe), 17: r"C:\Windows\explorer.exe"})
    scanner = context.SteamScanner(root)
    assert scanner.scan() == {(730, False): [(0, 4242)]}
    game = scanner.games(focused_pid=4242)[0]
    assert (game.appid, game.name, game.pid) == (730, "Counter-Strike 2", 4242)


def test_no_steam_game_running(monkeypatch, tmp_path):
    from g502hub import context
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: 0)
    assert context.SteamScanner(steam_library(tmp_path)).scan() == {}


def test_the_watcher_reports_window_media_and_game(monkeypatch, tmp_path):
    from g502hub import context, rules
    root = steam_library(tmp_path)
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: 730)
    monkeypatch.setattr(winplat, "processes", lambda: {99: r"C:\Program Files\Google\Chrome\chrome.exe"})
    monkeypatch.setattr(winplat, "foreground", lambda: ("chrome", "Lo-fi beats - YouTube - Google Chrome", 99, False))
    monkeypatch.setattr(winplat, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(winplat, "media_sessions", lambda art_dir=None: [
        ("chrome", "Google Chrome", "Lo-fi beats", "Lofi Girl", "", "Lo-fi beats - YouTube - Google Chrome",
         "Playing", "")])
    watcher = context.ContextWatcher(steam=root)
    watcher.start()
    try:
        for _ in range(50):
            ctx = watcher.current()
            if ctx.media and ctx.app and ctx.game:
                break
            threading.Event().wait(0.05)
    finally:
        watcher.stop()
    assert ctx.app == "chrome" and ctx.pid == 99
    assert ctx.game.appid == 730  # for its cover art
    youtube = rules.Rule("YouTube", "media", "youtube")
    assert youtube.matches(ctx)  # the window title stands in for the page address


def test_media_helpers():
    assert winplat.media_player_id("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "spotify"
    assert winplat.media_player_id("Chrome.exe") == "chrome"
    assert winplat.media_identity("spotify") == "Spotify"
    titles = [(1, "Daily Mix - YouTube — Mozilla Firefox"), (2, "Notes")]
    assert winplat.browser_window_title("308046b0af4a39cb", "Daily Mix", titles).endswith("Firefox")
    assert winplat.browser_window_title("spotify", "Daily Mix", titles) == ""


def test_pick_another_screen_moves_to_the_next_monitor(monkeypatch):
    from g502hub.effects import screen
    monkeypatch.setattr(winplat, "monitors", lambda: [(0, 0, 3840, 2160, True), (3840, 0, 2560, 1440, False)])
    assert screen.next_monitor_token(None) == "monitor:1"
    assert screen.next_monitor_token("monitor:1") == "monitor:0"


# ------------------------------------------------------------ keys typed into the app (key capture, recording)

def native_windows_key(code):
    """What Qt on Windows reports for the key evdev calls `code`: (nativeScanCode, nativeVirtualKey)."""
    kind, value, extended = winplat.EVDEV_TO_WIN[code]
    if kind == "scan":
        return value | (0x100 if extended else 0), 0
    real_scan = {58: 0x3A, 69: 0x145, 70: 0x46, 99: 0x137, 119: 0x45}  # lock keys, Print Screen, Pause
    return real_scan.get(code, 0), value


def test_f_is_captured_as_f():
    from g502hub import keys
    code = winplat.evdev_from_windows(0x21, 0x46)  # F: scancode 0x21, virtual key 'F'
    assert code == 33 and keys.EVDEV_TO_HID[code] == 0x09  # KEY_F, HID usage F (was P: 0x21 - 8)


def test_every_key_the_app_can_bind_is_captured_as_itself():
    from g502hub import keys
    for code in set(keys.HID_TO_EVDEV.values()) | set(keys.MODIFIER_EVDEV.values()):
        assert winplat.evdev_from_windows(*native_windows_key(code)) == code, code


def test_extended_keys_and_shared_scancodes():
    assert winplat.evdev_from_windows(0x148, 0x26) == 103   # Up arrow (extended)
    assert winplat.evdev_from_windows(0x48, 0x68) == 72     # Num 8 (same scancode, not extended)
    assert winplat.evdev_from_windows(0x11D, 0xA3) == 97    # right Ctrl
    assert winplat.evdev_from_windows(0x1D, 0xA2) == 29     # left Ctrl
    assert winplat.evdev_from_windows(0x145, 0x90) == 69    # Num Lock
    assert winplat.evdev_from_windows(0x45, 0x13) == 119    # Pause (also scancode 0x45)
    assert winplat.evdev_from_windows(0x64, 0x7C) == 183    # F13
    assert winplat.evdev_from_windows(0, 0xB3) == 164       # Play/Pause with no scancode
    assert winplat.evdev_from_windows(0x2A | 0x100, 0) is None  # Windows' fake shift around numpad keys


@pytest.fixture
def qapp():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class _Event:
    def __init__(self, scan, vk):
        self.scan, self.vk = scan, vk

    def nativeScanCode(self):
        return self.scan

    def nativeVirtualKey(self):
        return self.vk


def test_qt_events_give_the_physical_key():
    assert winplat.evdev_from_qt(_Event(0x21, 0x46)) == 33  # F, by its scancode
    assert winplat.evdev_from_qt(_Event(0x21, 0x52)) == 33  # still F where the layout types R there


def test_the_key_capture_box_binds_f(monkeypatch, qapp):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from g502hub.gui.widgets import KeyCapture
    monkeypatch.setattr(winplat, "IS_WINDOWS", True)
    box, got = KeyCapture(), []
    box.captured.connect(lambda mods, usage: got.append((mods, usage)))
    box.setChecked(True)
    press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F, Qt.KeyboardModifier.NoModifier, 0x21, 0x46, 0, "f")
    box.keyPressEvent(press)
    assert got == [(0, 0x09)]
    box.setChecked(True)  # Ctrl+F
    box.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier,
                                0x1D, 0xA2, 0))
    box.keyPressEvent(press)
    assert got[-1] == (0x01, 0x09), (got, box.isChecked(), box._mods)


# ------------------------------------------------------------ onboard memory options (Settings › Onboard memory)

@pytest.fixture
def live_state(windows, qapp, monkeypatch, tmp_path):
    """The app's MouseState on the simulated receiver, read and ready."""
    from g502hub import backup, settings
    from g502hub.gui import state as state_mod
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    s = state_mod.MouseState()
    said = []
    s.status.connect(lambda kind, text: said.append((kind, text)))
    s.load()
    settle(s)
    assert s.connected and s.directory is not None, said
    yield s
    s.bridge.wait_idle()
    s.bridge.stop()


def settle(state, ms=0):
    from PySide6.QtCore import QCoreApplication, QEventLoop
    import time
    end = time.monotonic() + ms / 1000
    while True:
        state.bridge.wait_idle()
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        if time.monotonic() >= end and not state.bridge.pending and not state._loading:
            return


def saved_dpi(windows, state, slot):
    sector = state.directory.entries[slot - 1].sector
    return onboard.Profile.decode(bytes(windows.receiver.mouse.sectors[sector])).dpi[0]


def test_auto_write_saves_on_its_own(live_state, windows):
    s = live_state
    assert s.auto_write  # ON-BOARD memory on
    s.edit(lambda p: p.dpi.__setitem__(0, 1550), slot=1)
    settle(s, 1000)
    assert saved_dpi(windows, s, 1) == 1550


def test_erasing_a_slot_leaves_it_out_and_backs_up_first(live_state, windows, tmp_path):
    s = live_state
    mem = windows.receiver.mouse
    sector = s.directory.entries[1].sector
    done = []
    s.erase_slots([2], done.append)
    settle(s)
    assert done == [None]
    assert bytes(mem.sectors[sector]) == b"\xff" * mem.size  # erased
    assert not s.directory.entries[1].enabled and 2 in s.empty  # out of the cycle, shown as empty
    assert s.directory.entries[0].enabled
    assert list((tmp_path / "backups").glob("*.json"))  # a backup came first


def test_erasing_the_active_slot_moves_the_mouse_off_it(live_state, windows):
    s = live_state
    s.activate(1)
    settle(s)
    s.erase_slots([1])
    settle(s)
    assert windows.receiver.mouse.current == s.directory.entries[1].sector  # now on slot 2
    assert s.active_slot == 2 and s.directory.entries[1].enabled


def test_every_slot_at_once_is_never_erased(live_state, windows):
    s = live_state
    before = {n: bytes(sector) for n, sector in windows.receiver.mouse.sectors.items()}
    called = []
    s.bridge.call = lambda fn, done=None: called.append(fn)
    s.erase_slots(range(1, len(s.directory.entries) + 1))
    assert called == []  # one profile always stays
    assert {n: bytes(sector) for n, sector in windows.receiver.mouse.sectors.items()} == before


def test_held_edits_keep_macro_pages_the_mouse_still_plays(live_state):
    s = live_state
    s.set_onboard(False)
    settle(s)
    s.edit(lambda p: None, slot=1)
    called = []
    s.bridge.call = lambda fn, done=None: called.append(fn)  # nothing may be erased while edits are held
    s.free_macro_pages()
    assert called == [] and s._free_pages_later
