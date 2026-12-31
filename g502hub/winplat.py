"""The Windows side of G502 Hub, in one place: HID++ over hidapi, the cross-process lock,
SendInput, key state, the window in front and running programs, Steam's registry entries, start
with Windows, screen capture, Windows' media controls, folders.

Only ctypes and the standard library are needed to import this module (the Win32 parts load on
Windows only, so the tests also run elsewhere); the HID transport needs `hidapi`, audio needs
`soundcard`, and media detection needs the `winrt-*` packages (see requirements-windows.txt).
Every part fails on its own, so a missing package only switches off the feature that needs it.
"""

import ctypes
import ntpath
import os
import queue
import sys
import tempfile
import threading
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
APP_DIR_NAME = "G502 Hub"
DOCUMENTS_DIR_NAME = "g502"  # Documents\g502: the profiles, and rules\, macros\, scripts\
HID_PREFIX = "hidapi:"


# ------------------------------------------------------------ folders

def config_dir():
    """Settings: %APPDATA%\\G502 Hub."""
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_DIR_NAME


def documents_dir():
    """The user's Documents folder, where Windows keeps it (moved to OneDrive or another drive
    included)."""
    if IS_WINDOWS:
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            documents = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                             (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))  # FOLDERID_Documents
            found = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(documents), 0, None, ctypes.byref(found)) == 0:
                try:
                    if found.value:
                        return Path(found.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(found)
        except (AttributeError, OSError, ValueError):
            pass
    return Path.home() / "Documents"


def hub_dir():
    """Profiles saved on this PC: Documents\\g502 (rules\\, macros\\ and scripts\\ in it)."""
    return documents_dir() / DOCUMENTS_DIR_NAME


def old_hub_dir():
    """Where 1.0.0 kept them: Documents\\G502 Hub."""
    return documents_dir() / APP_DIR_NAME


def scripts_dir():
    """Lua scripts loaded and saved with the Scripts page: Documents\\g502\\scripts."""
    return hub_dir() / "scripts"


def data_dir():
    """Backups, saved profiles' covers and the mouse photo: %LOCALAPPDATA%\\G502 Hub."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_DIR_NAME


def runtime_dir():
    """Lock files: %TEMP%\\g502-hub."""
    return Path(tempfile.gettempdir()) / "g502-hub"


def user_tag():
    """Something unique to this user, for lock and instance names."""
    return "".join(c for c in (os.environ.get("USERNAME") or "user") if c.isalnum()) or "user"


# ------------------------------------------------------------ cross-process lock

_HELD = set()  # off Windows (the tests only): paths locked by this process


class FileLock:
    """A non-blocking exclusive lock on a file, shared by every G502 Hub process of this user
    (msvcrt.locking; Windows drops it if the process dies)."""

    def __init__(self, path):
        self.path = Path(path)
        self._fd = None
        self._held = False

    def try_acquire(self):
        if os.name != "nt":  # running the tests off Windows: a lock within this process
            if self.path in _HELD and not self._held:
                return False
            _HELD.add(self.path)
            self._held = True
            return True
        import msvcrt
        if self._fd is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            os.lseek(self._fd, 0, os.SEEK_SET)
            msvcrt.locking(self._fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def release(self):
        if os.name != "nt":
            if self._held:
                _HELD.discard(self.path)
                self._held = False
            return
        if self._fd is None:
            return
        import msvcrt
        try:
            os.lseek(self._fd, 0, os.SEEK_SET)
            msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass


# ------------------------------------------------------------ HID++ over hidapi

def _hid():
    try:
        import hid
    except ImportError as e:
        raise OSError("the 'hidapi' package is missing (pip install hidapi)") from e
    return hid


def encode_token(long_path, short_path=None):
    """One string naming a mouse's HID++ collections: the "path" G502 Hub opens it by."""
    def enc(p):
        return (p if isinstance(p, bytes) else str(p).encode()).hex()
    token = HID_PREFIX + "L=" + enc(long_path)
    if short_path:
        token += ",S=" + enc(short_path)
    return token


def decode_token(token):
    """{"L": long path, "S": short path} from encode_token()."""
    out = {}
    for part in token[len(HID_PREFIX):].split(","):
        key, _, value = part.partition("=")
        if value:
            out[key] = bytes.fromhex(value)
    return out


def hid_nodes(vid):
    """(token, product id) for every device of this vendor with HID++ collections.

    Windows splits a HID interface into one device per top-level collection: HID++ short reports
    (usage page 0xFF00, usage 1) and long reports (usage 2) are separate paths. Behind a receiver
    the receiver itself is returned, and device.find_mouse() asks it which slot the mouse is in.
    """
    try:
        entries = _hid().enumerate(vid, 0)
    except Exception:  # noqa: BLE001 - no hidapi, or enumeration refused
        return []
    groups = {}
    for d in entries:
        if d.get("usage_page") != 0xFF00 or d.get("usage") not in (1, 2):
            continue
        key = (d.get("product_id"), d.get("interface_number", -1), d.get("serial_number") or "")
        groups.setdefault(key, {})[d["usage"]] = d["path"]
    found = []
    for (pid, _iface, _serial), paths in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        if 2 in paths:
            found.append((encode_token(paths[2], paths.get(1)), pid))
    return found


class HidLink:
    """Reads and writes HID++ reports through hidapi.

    Each collection gets a reader thread that queues whole reports, so read(timeout) waits on one
    queue for whichever collection answers. Windows gives every open handle its own copy of the
    input reports, so another HidLink (the Button Spy's) never steals replies from this one.
    """

    def __init__(self, token, read_only=False):
        hid = _hid()
        paths = decode_token(token)
        if "L" not in paths:
            raise OSError(f"not a HID++ device: {token}")
        self._handles = {}
        self._writers = {}  # a handle of its own per collection for writes, opened on the first one
        self._paths = paths
        self._write_lock = threading.Lock()
        self._queue = queue.Queue(maxsize=1024)
        self._stop = threading.Event()
        self._threads = []
        self.read_only = read_only
        for kind in ("L", "S"):
            if kind not in paths:
                continue
            try:
                self._handles[kind] = self._open(hid, paths[kind])
            except OSError as e:
                if kind == "L":
                    self.close()
                    if "denied" in str(e).lower() or "access" in str(e).lower():
                        raise PermissionError(str(e)) from e
                    raise
        for kind, (style, h) in self._handles.items():
            t = threading.Thread(target=self._reader, args=(style, h), daemon=True, name=f"hid {kind}")
            t.start()
            self._threads.append(t)

    @staticmethod
    def _open(hid, path):
        try:
            if hasattr(hid, "device"):  # cython-hidapi (pip install hidapi)
                h = hid.device()
                h.open_path(path)
                h.set_nonblocking(0)
                return "hidapi", h
            return "hid", hid.Device(path=path)  # the ctypes "hid" package
        except (OSError, IOError, ValueError) as e:
            raise OSError(f"can't open the mouse: {e}") from e

    def _reader(self, style, h):
        while not self._stop.is_set():
            try:
                data = h.read(64, 100) if style == "hidapi" else h.read(64, timeout=100)
            except Exception:  # noqa: BLE001 - unplugged or closed
                if not self._stop.is_set():
                    self._queue.put(None)
                return
            if data:
                try:
                    self._queue.put_nowait(bytes(data))
                except queue.Full:
                    pass

    def read(self, timeout):
        """One report, or None after `timeout` seconds. Raises OSError if the device went away."""
        try:
            data = self._queue.get(timeout=max(timeout, 0)) if timeout > 0 else self._queue.get_nowait()
        except queue.Empty:
            return None
        if data is None:
            raise OSError("the mouse went away")
        return data

    def write(self, msg):
        if self.read_only:
            raise OSError("read-only link")
        msg = bytes(msg)
        kind = "S" if msg[0] == 0x10 else "L"
        if kind == "S" and "S" not in self._handles:
            msg, kind = (b"\x11" + msg[1:]).ljust(20, b"\0"), "L"  # every HID++ 2.0 device takes long ones
        with self._write_lock:
            # hidapi doesn't promise that one handle can be read and written from two threads, and
            # the reader threads sit in read(): writes go through handles nothing reads from
            if kind not in self._writers:
                self._writers[kind] = self._open(_hid(), self._paths[kind])
            style, h = self._writers[kind]
            n = h.write(msg if style == "hid" else list(msg))
        if n is not None and n < 0:
            raise OSError("write to the mouse failed")
        return len(msg)

    def close(self):
        self._stop.set()
        for style, h in list(getattr(self, "_handles", {}).values()) + list(getattr(self, "_writers", {}).values()):
            try:
                h.close()
            except Exception:  # noqa: BLE001
                pass
        self._handles, self._writers = {}, {}
        for t in self._threads:
            t.join(0.3)
        self._threads = []


# ------------------------------------------------------------ battery (0x1001 on Windows)

# Voltage (mV) -> percent for a 1-cell Li-ion, the curve Solaar uses for 0x1001
_VOLTAGE_CURVE = ((4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60), (3811, 50),
                  (3778, 40), (3751, 30), (3717, 20), (3671, 10), (3646, 5), (3579, 2), (3500, 0))


def voltage_percent(mv):
    if mv >= _VOLTAGE_CURVE[0][0]:
        return 100
    for (v_hi, p_hi), (v_lo, p_lo) in zip(_VOLTAGE_CURVE, _VOLTAGE_CURVE[1:]):
        if mv >= v_lo:
            return round(p_lo + (p_hi - p_lo) * (mv - v_lo) / (v_hi - v_lo))
    return 0


# ------------------------------------------------------------ Win32 basics

if IS_WINDOWS:
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetKeyState.restype = ctypes.c_short
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT
    user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
    user32.GetKeyboardLayout.restype = wintypes.HKL
    user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.HKL]
    user32.MapVirtualKeyExW.restype = wintypes.UINT
    user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.LPWSTR,
                                   ctypes.c_int, wintypes.UINT, wintypes.HKL]
    user32.ToUnicodeEx.restype = ctypes.c_int
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
    gdi32.SetBrushOrgEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    gdi32.StretchBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 wintypes.DWORD]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def process_path(pid):
    """Full path of a process's executable, or "" if it can't be read."""
    if not IS_WINDOWS or not pid:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def app_name_of(path):
    """"C:\\...\\Spotify.exe" -> "spotify": how rules and the Games page name an app."""
    name = ntpath.basename(path or "")  # Windows paths, whatever runs the tests
    return (name[:-4] if name.lower().endswith(".exe") else name).lower()


def process_ids():
    if not IS_WINDOWS:
        return []
    arr = (wintypes.DWORD * 8192)()
    needed = wintypes.DWORD()
    if not kernel32.K32EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed)):
        return []
    return [arr[i] for i in range(needed.value // ctypes.sizeof(wintypes.DWORD)) if arr[i]]


def processes():
    """{pid: executable path} of every process this user can see."""
    out = {}
    for pid in process_ids():
        path = process_path(pid)
        if path:
            out[pid] = path
    return out


def process_running(name):
    """Whether a process named `name` (with or without .exe) runs."""
    want = app_name_of(name)
    return any(app_name_of(p) == want for p in processes().values())


def window_text(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


# Windows' own windows that are only on the way to another one: the taskbar, Alt+Tab and Task
# View, the Start menu and search, the tray's overflow, and the moment between two windows.
# By window class, which doesn't change with the language.
PASSING_CLASSES = frozenset({
    "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "MultitaskingViewFrame", "TaskSwitcherWnd",
    "XamlExplorerHostIslandWindow", "ForegroundStaging", "Windows.UI.Core.CoreWindow",
    "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "Shell_InputSwitchTopLevelWindow",
})


def window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    return buf.value if user32.GetClassNameW(hwnd, buf, 256) else ""


# ------------------------------------------------------------ double-click speed

DOUBLE_CLICK_DEFAULT_MS = 500  # Windows' own default
DOUBLE_CLICK_STEPS = (900, 800, 700, 600, 500, 400, 300, 200)  # slow to fast, as Windows' slider runs
SPI_SETDOUBLECLICKTIME = 0x0020
SPIF_UPDATEINIFILE, SPIF_SENDCHANGE = 0x01, 0x02
_double_click_here = DOUBLE_CLICK_DEFAULT_MS  # off Windows (tests, screenshots): kept in memory
_double_click_live = IS_WINDOWS  # the tests turn it off, so they never change Windows' own setting


def double_click_ms():
    """How far apart two clicks can be, in ms, and still count as a double-click (Windows-wide)."""
    if not _double_click_live:
        return _double_click_here
    return int(user32.GetDoubleClickTime()) or DOUBLE_CLICK_DEFAULT_MS


def set_double_click_ms(ms):
    """Set Windows' double-click time for every mouse and app, kept after a restart. True if it took."""
    global _double_click_here
    ms = max(DOUBLE_CLICK_STEPS[-1], min(int(ms), DOUBLE_CLICK_STEPS[0]))
    if not _double_click_live:
        _double_click_here = ms
        return True
    return bool(user32.SystemParametersInfoW(SPI_SETDOUBLECLICKTIME, ms, None,
                                             SPIF_UPDATEINIFILE | SPIF_SENDCHANGE))

def foreground():
    """(app, title, pid, passing) of the window in front. `passing`: one of Windows' own windows
    that are only on the way to another (the taskbar, Alt+Tab, the Start menu), or none in front."""
    if not IS_WINDOWS:
        return "", "", None, False
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", "", None, True
    pid = window_pid(hwnd)
    return (app_name_of(process_path(pid)), window_text(hwnd), pid or None,
            window_class(hwnd) in PASSING_CLASSES)


def window_titles():
    """[(pid, title)] of every visible titled top-level window."""
    if not IS_WINDOWS:
        return []
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = window_text(hwnd)
            if title:
                out.append((window_pid(hwnd), title))
        return True
    user32.EnumWindows(proto(each), 0)
    return out


# ------------------------------------------------------------ keyboard state

# evdev modifier/lock codes -> virtual-key codes
EVDEV_VK = {29: 0xA2, 97: 0xA3, 42: 0xA0, 54: 0xA1, 56: 0xA4, 100: 0xA5, 125: 0x5B, 126: 0x5C,
            58: 0x14, 69: 0x90, 70: 0x91}
LOCK_VK = {"capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91}


def key_down(evdev_code):
    vk = EVDEV_VK.get(int(evdev_code))
    return bool(IS_WINDOWS and vk and user32.GetAsyncKeyState(vk) & 0x8000)


def lock_on(name):
    vk = LOCK_VK.get(str(name).strip().lower())
    return bool(IS_WINDOWS and vk and user32.GetKeyState(vk) & 1)


def cursor_pos_65535():
    """The pointer across the whole virtual desktop, scaled to 0..65535 (as Lua's GetMousePosition)."""
    if not IS_WINDOWS:
        return None
    pt = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        return None
    x0, y0 = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    w, h = max(1, user32.GetSystemMetrics(78)), max(1, user32.GetSystemMetrics(79))
    return (max(0, min(65535, round((pt.x - x0) * 65535 / max(1, w - 1)))),
            max(0, min(65535, round((pt.y - y0) * 65535 / max(1, h - 1)))))


# ------------------------------------------------------------ synthetic input

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0x00, 0x01, 0x02, 0x03
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0x00, 0x01, 0x06, 0x08
ABS_X, ABS_Y = 0x00, 0x01

# evdev key code -> ("scan", set-1 scancode, extended) or ("vk", virtual key, extended).
# evdev codes 1..83 and 86..88 *are* the PC set-1 scancodes.
EVDEV_TO_WIN = {code: ("scan", code, False) for code in list(range(1, 84)) + [86, 87, 88]}
EVDEV_TO_WIN.update({
    96: ("scan", 0x1C, True), 97: ("scan", 0x1D, True), 98: ("scan", 0x35, True),   # kp enter, rctrl, kp /
    100: ("scan", 0x38, True), 102: ("scan", 0x47, True), 103: ("scan", 0x48, True),  # ralt, home, up
    104: ("scan", 0x49, True), 105: ("scan", 0x4B, True), 106: ("scan", 0x4D, True),  # pgup, left, right
    107: ("scan", 0x4F, True), 108: ("scan", 0x50, True), 109: ("scan", 0x51, True),  # end, down, pgdn
    110: ("scan", 0x52, True), 111: ("scan", 0x53, True), 117: ("scan", 0x59, False), # ins, del, kp =
    125: ("scan", 0x5B, True), 126: ("scan", 0x5C, True), 127: ("scan", 0x5D, True),  # lwin, rwin, menu
    58: ("vk", 0x14, False), 69: ("vk", 0x90, True), 70: ("vk", 0x91, False),         # caps, num, scroll
    99: ("vk", 0x2C, True), 119: ("vk", 0x13, False),                                 # prtsc, pause
    113: ("vk", 0xAD, True), 114: ("vk", 0xAE, True), 115: ("vk", 0xAF, True),        # mute, vol -, vol +
    163: ("vk", 0xB0, True), 164: ("vk", 0xB3, True), 165: ("vk", 0xB1, True),        # next, play, prev
    166: ("vk", 0xB2, True), 155: ("vk", 0xB4, True), 140: ("vk", 0xB7, True),        # stop, mail, calc
    144: ("vk", 0xB6, True), 172: ("vk", 0xAC, True), 158: ("vk", 0xA6, True),        # files, home, back
    159: ("vk", 0xA7, True), 173: ("vk", 0xA8, True), 217: ("vk", 0xAA, True),        # fwd, refresh, search
})
EVDEV_TO_WIN.update({183 + n: ("vk", 0x7C + n, False) for n in range(12)})            # F13..F24
# evdev mouse buttons -> (down flag, up flag, mouseData)
BUTTON_FLAGS = {0x110: (0x0002, 0x0004, 0), 0x111: (0x0008, 0x0010, 0), 0x112: (0x0020, 0x0040, 0),
                0x113: (0x0080, 0x0100, 1), 0x114: (0x0080, 0x0100, 2),
                0x115: (0x0080, 0x0100, 2), 0x116: (0x0080, 0x0100, 1)}
INJECTED_TAG = 0x47353032  # "G502" in dwExtraInfo, so injected events can be told apart

if IS_WINDOWS:
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT


def key_input(code, down):
    """The INPUT for an evdev key code, or None for a key Windows has no counterpart for."""
    entry = EVDEV_TO_WIN.get(int(code))
    if entry is None:
        return None
    kind, value, extended = entry
    inp = INPUT(type=1)
    flags = (0x0001 if extended else 0) | (0 if down else 0x0002)
    if kind == "scan":
        inp.u.ki = KEYBDINPUT(0, value, flags | 0x0008, 0, INJECTED_TAG)
    else:
        inp.u.ki = KEYBDINPUT(value, user32.MapVirtualKeyW(value, 0), flags, 0, INJECTED_TAG)
    return inp


def mouse_input(flags, dx=0, dy=0, data=0):
    inp = INPUT(type=0)
    inp.u.mi = MOUSEINPUT(int(dx), int(dy), ctypes.c_ulong(int(data) & 0xFFFFFFFF).value, flags, 0,
                          INJECTED_TAG)
    return inp


class WinInput:
    """Synthetic input: takes (type, code, value) events in evdev numbering and sends them
    with SendInput when syn() is called. Keys go as scancodes, which games read like a keyboard's.
    Games run as administrator only accept it from a G502 Hub run as administrator too."""

    def __init__(self, *args, **kwargs):
        if not IS_WINDOWS:
            raise OSError("WinInput is Windows only")
        self._pending = []
        self._rel = [0, 0]
        self._abs = [None, None]
        self._lock = threading.Lock()

    def write(self, type_, code, value):
        with self._lock:
            if type_ == EV_KEY:
                if code in BUTTON_FLAGS:
                    down_flag, up_flag, data = BUTTON_FLAGS[code]
                    if value != 2:  # no auto-repeat for buttons
                        self._pending.append(mouse_input(down_flag if value else up_flag, data=data))
                else:
                    inp = key_input(code, value != 0)
                    if inp is not None:
                        self._pending.append(inp)
            elif type_ == EV_REL:
                if code in (REL_X, REL_Y):
                    self._rel[code] += int(value)
                elif code == REL_WHEEL:
                    self._pending.append(mouse_input(0x0800, data=120 * int(value)))
                elif code == REL_HWHEEL:
                    self._pending.append(mouse_input(0x1000, data=120 * int(value)))
                # the hi-res wheel codes (0x0B, 0x0C) duplicate REL_WHEEL/REL_HWHEEL: ignored
            elif type_ == EV_ABS and code in (ABS_X, ABS_Y):
                self._abs[code] = max(0, min(65535, int(value)))

    def syn(self):
        with self._lock:
            events = []
            if self._rel != [0, 0]:
                events.append(mouse_input(0x0001, *self._rel))
                self._rel = [0, 0]
            if self._abs != [None, None]:
                cur = cursor_pos_65535() or (0, 0)
                x = self._abs[0] if self._abs[0] is not None else cur[0]
                y = self._abs[1] if self._abs[1] is not None else cur[1]
                events.append(mouse_input(0x0001 | 0x8000 | 0x4000, x, y))
                self._abs = [None, None]
            events = self._pending + events
            self._pending = []
        if events:
            arr = (INPUT * len(events))(*events)
            sent = user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
            if sent != len(events):
                raise OSError(ctypes.get_last_error(), "SendInput was blocked (is the game running as administrator?)")

    def close(self):
        with self._lock:
            self._pending = []


# ------------------------------------------------------------ Steam

def steam_root():
    """Steam's folder from the registry, or its default place."""
    if not IS_WINDOWS:
        return None
    import winreg
    candidates = []
    for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as k:
                candidates.append(Path(winreg.QueryValueEx(k, value)[0]))
        except OSError:
            continue
    candidates.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    for c in candidates:
        if (c / "steamapps").is_dir():
            return c.resolve()
    return None


def steam_running_appid():
    """The Steam game running now (Steam keeps it in HKCU\\Software\\Valve\\Steam\\RunningAppID), or 0."""
    if not IS_WINDOWS:
        return 0
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return int(winreg.QueryValueEx(k, "RunningAppID")[0] or 0)
    except (OSError, ValueError):
        return 0


# ------------------------------------------------------------ start with Windows

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "G502 Hub"


def launch_command(*args):
    """How to start G502 Hub without a console window: the EXE, or pythonw -m g502hub.gui."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    return [str(pythonw if pythonw.exists() else exe), "-m", "g502hub.gui", *args]


def autostart_enabled():
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_VALUE)
            return True
    except OSError:
        return False


def set_autostart(on, workdir=None):
    import subprocess
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            cmd = subprocess.list2cmdline(launch_command("--tray"))
            if workdir and not getattr(sys, "frozen", False):
                # a source checkout: start in it so "-m g502hub.gui" finds the package
                cmd = f'cmd /c start "" /d "{workdir}" {cmd}'
            winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, RUN_VALUE)
            except FileNotFoundError:
                pass


# ------------------------------------------------------------ screen capture

def monitors():
    """[(left, top, width, height, primary)] of every display, primary first."""
    if not IS_WINDOWS:
        return []
    out = []

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                               ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def each(hmon, _hdc, _rect, _):
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            out.append((r.left, r.top, r.right - r.left, r.bottom - r.top, bool(mi.dwFlags & 1)))
        return True
    user32.EnumDisplayMonitors(None, None, proto(each), 0)
    out.sort(key=lambda m: not m[4])
    return out


class ScreenGrabber:
    """GDI copy of one monitor, scaled down by the graphics driver to a tiny RGB image.

    Works for desktop apps, videos and borderless/windowed games. Exclusive-fullscreen games and
    DRM-protected video can come out black, as with any GDI capture."""

    def __init__(self, size=(64, 36), monitor=0):
        self.width, self.height = size
        mons = monitors() or [(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1), True)]
        self.rect = mons[monitor] if 0 <= monitor < len(mons) else mons[0]
        self._screen = user32.GetDC(None)
        self._dc = gdi32.CreateCompatibleDC(self._screen)
        self._bmp = gdi32.CreateCompatibleBitmap(self._screen, self.width, self.height)
        gdi32.SelectObject(self._dc, self._bmp)
        gdi32.SetStretchBltMode(self._dc, 4)  # HALFTONE: averages, so small lights match the picture
        gdi32.SetBrushOrgEx(self._dc, 0, 0, None)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
        self._bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), self.width, -self.height, 1, 32,
                                     0, 0, 0, 0, 0, 0)
        self._buf = ctypes.create_string_buffer(self.width * self.height * 4)

    @property
    def source_size(self):
        return self.rect[2], self.rect[3]

    def grab(self):
        import numpy as np
        x, y, w, h, _ = self.rect
        if not gdi32.StretchBlt(self._dc, 0, 0, self.width, self.height, self._screen, x, y, w, h, 0x00CC0020):
            return None
        if not gdi32.GetDIBits(self._dc, self._bmp, 0, self.height, self._buf, ctypes.byref(self._bmi), 0):
            return None
        bgra = np.frombuffer(self._buf.raw, dtype=np.uint8).reshape(self.height, self.width, 4)
        return bgra[:, :, 2::-1].copy()

    def close(self):
        if self._bmp:
            gdi32.DeleteObject(self._bmp)
        if self._dc:
            gdi32.DeleteDC(self._dc)
        if self._screen:
            user32.ReleaseDC(None, self._screen)
        self._bmp = self._dc = self._screen = None


# ------------------------------------------------------------ media (Windows' media controls)

# App ids Windows' media controls report -> the name people know
MEDIA_NAMES = {"spotify": "Spotify", "chrome": "Google Chrome", "msedge": "Microsoft Edge",
               "firefox": "Firefox", "308046b0af4a39cb": "Firefox", "vlc": "VLC", "brave": "Brave",
               "opera": "Opera", "zune": "Media Player", "microsoft.zunemusic": "Media Player",
               "mpv": "mpv", "foobar2000": "foobar2000", "itunes": "iTunes", "applemusic": "Apple Music"}
BROWSERS = ("chrome", "msedge", "firefox", "308046b0af4a39cb", "brave", "opera", "vivaldi")
PLAYBACK = {4: "Playing", 5: "Paused"}


def media_player_id(aumid):
    """"SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify" -> "spotify", "chrome.exe" -> "chrome"."""
    tail = aumid.split("!")[-1].lower()
    tail = tail[:-4] if tail.endswith(".exe") else tail
    return tail.rsplit("\\", 1)[-1]


def media_identity(player):
    for key, name in MEDIA_NAMES.items():
        if key in player:
            return name
    return player.capitalize()


def browser_window_title(player, media_title, titles=None):
    """The browser window showing this media ("Song - YouTube — Mozilla Firefox"), or "".

    Windows' media controls give no page address, so rules looking for "youtube" read the window
    title instead (it stands in for MPRIS's xesam:url)."""
    if not media_title or not any(b in player for b in BROWSERS):
        return ""
    want = media_title.lower()
    for _pid, title in (window_titles() if titles is None else titles):
        if want in title.lower():
            return title
    return ""


def media_sessions(art_dir=None):
    """[(player, identity, title, artist, album, page, status, art path)] from Windows' media controls.

    Needs the winrt-Windows.Media.Control packages; raises ImportError without them."""
    import asyncio

    import winrt.windows.foundation.collections  # noqa: F401 - the session list's type
    from winrt.windows.media.control import \
        GlobalSystemMediaTransportControlsSessionManager as Manager

    async def collect():
        manager = await Manager.request_async()
        titles = window_titles()
        out = []
        for s in manager.get_sessions():
            try:
                props = await s.try_get_media_properties_async()
                status = PLAYBACK.get(int(s.get_playback_info().playback_status), "Stopped")
            except Exception:  # noqa: BLE001 - a session closing meanwhile
                continue
            player = media_player_id(s.source_app_user_model_id or "")
            title = props.title or ""
            art = ""
            if art_dir is not None and props.thumbnail is not None and status == "Playing":
                art = await _save_thumbnail(props.thumbnail, art_dir, f"{player}-{title}-{props.artist}")
            out.append((player, media_identity(player), title, props.artist or "", props.album_title or "",
                        browser_window_title(player, title, titles), status, art))
        return out

    return asyncio.run(collect())


async def _save_thumbnail(ref, folder, key):
    """Keep the album/video cover as a file (rules take colors from it), once per track."""
    import hashlib
    path = Path(folder) / (hashlib.sha1(key.encode(errors="replace")).hexdigest()[:16] + ".img")
    if path.exists():
        return str(path)
    try:
        from winrt.windows.storage.streams import Buffer, InputStreamOptions
        stream = await ref.open_read_async()
        size = int(stream.size)
        if not 0 < size <= 8 << 20:
            return ""
        buf = Buffer(size)
        await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
        data = bytes(memoryview(buf)[:buf.length])
        Path(folder).mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)
    except Exception:  # noqa: BLE001 - covers are a nicety
        return ""


# ------------------------------------------------------------ system info

def windows_version():
    if not IS_WINDOWS:
        return ""
    v = sys.getwindowsversion()
    name = "Windows 11" if v.major == 10 and v.build >= 22000 else f"Windows {v.major}"
    return f"{name} (build {v.build})"


def is_admin():
    try:
        return bool(IS_WINDOWS and ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


GHUB_PROCESSES = ("lghub", "lghub_agent", "lghub_system_tray", "lghub_updater", "lcore")


def ghub_running():
    """Names of Logitech G HUB / Gaming Software processes running now."""
    if not IS_WINDOWS:
        return []
    running = {app_name_of(p) for p in processes().values()}
    return [n for n in GHUB_PROCESSES if n in running]




# ------------------------------------------------------------ reading keys typed into the app

# (scancode, extended) -> evdev code, the reverse of EVDEV_TO_WIN's scancode entries
_SCAN_TO_EVDEV = {(value, ext): code for code, (kind, value, ext) in EVDEV_TO_WIN.items() if kind == "scan"}
# virtual key -> evdev code, for the keys sent by virtual key (lock keys, Print Screen, Pause, media, F13-F24).
# Checked first: Pause and Num Lock share scancode 0x45, and media keys often arrive without one.
_VK_TO_EVDEV = {value: code for code, (kind, value, ext) in EVDEV_TO_WIN.items() if kind == "vk"}


def evdev_from_windows(native_scan, native_vk):
    """The evdev code of a key pressed in the app, from Qt's nativeScanCode() and nativeVirtualKey()
    on Windows (scancode in bits 0-7, 0x100 for an extended key), or None for a key with no code.

    Windows reports PC scancodes, which is what the app's key numbers 1-88 already are, so the
    physical key is kept whatever the keyboard layout."""
    if native_vk in _VK_TO_EVDEV:
        return _VK_TO_EVDEV[native_vk]
    scan, extended = native_scan & 0xFF, bool(native_scan & 0x100)
    if not scan and native_vk and IS_WINDOWS:  # a key event with no scancode (e.g. remote desktop)
        scan = user32.MapVirtualKeyW(native_vk, 0)  # MAPVK_VK_TO_VSC
    return _SCAN_TO_EVDEV.get((scan, extended))


def evdev_from_qt(event):
    """The evdev code of a QKeyEvent: what key-capture and macro recording look up in keys.py."""
    return evdev_from_windows(event.nativeScanCode(), event.nativeVirtualKey())


# ------------------------------------------------------------ keyboard layout (key labels, typing text)

def key_text(evdev_code, shift=False, altgr=False):
    """What the key at this position types on the active keyboard layout ("" for none, or off
    Windows): ToUnicodeEx with that layout, without disturbing dead keys being typed."""
    if not IS_WINDOWS:
        return ""
    entry = EVDEV_TO_WIN.get(int(evdev_code))
    if entry is None or entry[0] != "scan":
        return ""
    scan = entry[1] | (0xE000 if entry[2] else 0)
    hkl = user32.GetKeyboardLayout(user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None))
    vk = user32.MapVirtualKeyExW(scan, 3, hkl)  # MAPVK_VSC_TO_VK_EX
    if not vk:
        return ""
    state = (ctypes.c_ubyte * 256)()
    if shift:
        state[0x10] = 0x80
    if altgr:
        state[0x11] = state[0x12] = 0x80  # AltGr is Ctrl+Alt to Windows
    buf = ctypes.create_unicode_buffer(8)
    n = user32.ToUnicodeEx(vk, entry[1], state, buf, 8, 0x4, hkl)  # 0x4: keep the keyboard state
    return buf.value[:n] if n > 0 else ""


# ------------------------------------------------------------ programs with a window (app rules)

SHELL_PROGRAMS = frozenset({"explorer", "applicationframehost", "textinputhost", "shellexperiencehost",
                            "searchhost", "startmenuexperiencehost", "systemsettings", "lockapp",
                            "g502hub", "python", "pythonw"})


def windowed_programs():
    """[(name, window title)] of the programs showing a window, one per program, by name: what an
    app rule can pick from ("Running now")."""
    procs = processes()
    seen = {}
    for pid, title in window_titles():
        name = app_name_of(procs.get(pid, ""))
        if name and name not in SHELL_PROGRAMS and name not in seen:
            seen[name] = title
    return sorted(seen.items())
