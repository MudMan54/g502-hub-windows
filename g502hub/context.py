"""What the user is doing: the window in front, playing media, the running Steam game.

Each source may fail on its own (see ContextWatcher.errors):
- the window in front: GetForegroundWindow, polled;
- media: Windows' media controls (the sessions the volume popup shows), polled;
- Steam games: the game Steam reports as running (HKCU\\Software\\Valve\\Steam\\RunningAppID), for
  its cover art.
"""

import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from . import winplat

STEAM_SCAN_S = 2.0
WINDOW_POLL_S = 0.2
MEDIA_POLL_S = 1.5
# Steam's own runtimes and redistributables, which aren't games
STEAM_TOOLS = {228980, 1070560, 1391110, 1493710, 1628350, 1826330, 1887720, 2180100, 2230260,
               2348590, 2805730, 3658110}
TOOL_PREFIXES = ("Steamworks", "Steam Linux Runtime", "Proton")  # Steam tools listed as apps, not games
ART_NAMES = ("library_hero.jpg", "header.jpg", "library_header.jpg", "library_600x900.jpg",
             "library_capsule.jpg")


@dataclass(frozen=True)
class Media:
    player: str
    identity: str
    title: str
    artist: str
    album: str
    url: str      # no address on Windows: a browser's window title, so "youtube" still matches
    status: str
    art: str = ""  # a file:// picture of what's playing


@dataclass(frozen=True)
class Game:
    appid: int
    name: str
    pid: int
    art: str | None


@dataclass(frozen=True)
class Context:
    app: str
    title: str
    pid: int | None
    game: Game | None
    media: tuple[Media, ...]
    passing: bool = False  # the taskbar, Alt+Tab or the Start menu in front: on the way to another window


# ------------------------------------------------------------ Steam files

def parse_vdf(text):
    """Valve's text KeyValues format (libraryfolders.vdf, appmanifest_*.acf) as nested dicts."""
    tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text)
    root, stack, key = {}, [], None
    node = root
    for quoted, brace in tokens:
        if brace == "{":
            child = {}
            node[key] = child
            stack.append(node)
            node, key = child, None
        elif brace == "}":
            node = stack.pop() if stack else root
        elif key is None:
            key = quoted.replace('\\"', '"').replace("\\\\", "\\")
        else:
            node[key] = quoted.replace('\\"', '"').replace("\\\\", "\\")
            key = None
    return root


def steam_root():
    """Steam's folder (from the registry), or None."""
    return winplat.steam_root()


def library_paths(root):
    """Every Steam library folder, the main one first."""
    if root is None:
        return []
    paths = [Path(root)]
    try:
        folders = parse_vdf((Path(root) / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return paths
    for entry in folders.get("libraryfolders", {}).values():
        if isinstance(entry, dict) and entry.get("path"):
            p = Path(entry["path"])
            if p.resolve() not in [q.resolve() for q in paths]:
                paths.append(p)
    return paths


def app_name(appid, libraries):
    """The installed game's name from its appmanifest, or None."""
    for lib in libraries:
        try:
            text = (Path(lib) / f"steamapps/appmanifest_{appid}.acf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        name = parse_vdf(text).get("AppState", {}).get("name")
        if name:
            return name
    return None


def is_tool(appid, name):
    return appid in STEAM_TOOLS or bool(name and name.startswith(TOOL_PREFIXES))




def shortcut_names(root):
    """Names of non-Steam games added to Steam, from each user's binary shortcuts.vdf."""
    names = {}
    if root is None:
        return names
    for path in (Path(root) / "userdata").glob("*/config/shortcuts.vdf"):
        try:
            names.update(parse_shortcuts(path.read_bytes()))
        except OSError:
            pass
    return names


def parse_shortcuts(data):
    """{shortcut appid: name} from binary shortcuts.vdf.

    Each entry has an int field "appid" (type byte 0x02, uint32) followed by a
    string field "AppName" (type byte 0x01), the order modern Steam writes.
    """
    out = {}
    starts = [m.start() for m in re.finditer(rb"\x02appid\x00", data, re.I)]
    for i, start in enumerate(starts):
        chunk = data[start:starts[i + 1] if i + 1 < len(starts) else len(data)]
        name = re.search(rb"\x01appname\x00([^\x00]*)\x00", chunk, re.I)
        if name and len(chunk) >= 11:
            out[int.from_bytes(chunk[7:11], "little")] = name.group(1).decode(errors="replace")
    return out


def find_art(appid, root, shortcut=False):
    """The widest local cover image Steam has cached for a game, or None."""
    if root is None:
        return None
    if shortcut:
        for grid in sorted((Path(root) / "userdata").glob("*/config/grid")):
            for name in (f"{appid}_hero", f"{appid}", f"{appid}p"):
                for ext in (".png", ".jpg", ".jpeg", ".webp"):
                    if (grid / (name + ext)).is_file():
                        return str(grid / (name + ext))
        return None
    folder = Path(root) / "appcache/librarycache" / str(appid)
    flat = Path(root) / "appcache/librarycache"
    for name in ART_NAMES:
        for candidate in (folder / name, *sorted(folder.glob(f"*/{name}"))):
            if candidate.is_file():
                return str(candidate)
    # Older Steam clients kept flat files named <appid>_<kind>.jpg
    for kind in ("library_hero", "header", "library_600x900"):
        if (flat / f"{appid}_{kind}.jpg").is_file():
            return str(flat / f"{appid}_{kind}.jpg")
    return None


def install_dir(appid, libraries):
    """The folder a Steam game is installed in, from its appmanifest's installdir, or None."""
    for lib in libraries:
        try:
            text = (Path(lib) / f"steamapps/appmanifest_{appid}.acf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        folder = parse_vdf(text).get("AppState", {}).get("installdir")
        if folder:
            return Path(lib) / "steamapps" / "common" / folder
    return None


# ------------------------------------------------------------ running games

class SteamScanner:
    """Finds the running Steam game: Steam writes it to the registry (RunningAppID), and the
    game's processes are the ones whose executable is inside its install folder."""

    def __init__(self, root=None):
        self.root = root
        self._names, self._art, self._dirs = {}, {}, {}

    def scan(self, processes=None):
        """{(appid, False): [(0, pid), ...]} of the running Steam game, or {}."""
        appid = winplat.steam_running_appid()
        if not appid or self._skip(appid, False):
            return {}
        if appid not in self._dirs:
            self._dirs[appid] = install_dir(appid, library_paths(self.root))
        folder = self._dirs[appid]
        pids = []
        if folder is not None:
            prefix = str(folder).lower().rstrip("\\/") + os.sep
            procs = winplat.processes() if processes is None else processes
            pids = [pid for pid, path in procs.items() if path.lower().startswith(prefix)]
        return {(appid, False): [(0, pid) for pid in sorted(pids)] or [(0, 0)]}

    def _skip(self, appid, shortcut):
        return not shortcut and is_tool(appid, self.name(appid, shortcut))

    def name(self, appid, shortcut=False):
        key = (appid, shortcut)
        if self._names.get(key) is None:
            if shortcut:
                name = shortcut_names(self.root).get(appid)
            else:
                name = app_name(appid, library_paths(self.root))
            self._names[key] = name
        return self._names[key]

    def art(self, appid, shortcut=False):
        key = (appid, shortcut)
        if key not in self._art:
            self._art[key] = find_art(appid, self.root, shortcut)
        return self._art[key]

    def games(self, focused_pid=None, focused_app=""):
        return pick_games(self.scan(), self, focused_pid, focused_app)


def pick_games(running, scanner, focused_pid=None, focused_app=""):
    """Game tuples for `running`, the focused one first, then the most recently started."""
    out = []
    for (appid, shortcut), procs in running.items():
        procs = sorted(procs)
        pids = {pid for _, pid in procs}
        focused = (focused_pid in pids) or (not shortcut and focused_app == f"steam_app_{appid}")
        pid = focused_pid if focused_pid in pids else procs[-1][1]
        name = scanner.name(appid, shortcut) or ("Non-Steam game" if shortcut else f"Steam app {appid}")
        game = Game(appid, name, pid, scanner.art(appid, shortcut))
        out.append((not focused, -procs[0][0], game))
    out.sort(key=lambda t: (t[0], t[1]))
    return [g for _, _, g in out]


def order_media(players):
    """Playing players first, then paused, then stopped; stable within each."""
    rank = {"Playing": 0, "Paused": 1}
    return tuple(sorted(players, key=lambda m: rank.get(m.status, 2)))


# ------------------------------------------------------------ the watcher

class ContextWatcher:
    """Collects the context in background threads; current() is a cheap snapshot."""

    def __init__(self, steam=None):
        self.errors = {}
        self._lock = threading.Lock()
        self._window = ("", "", None)
        self._passing = False
        self._players = {}
        self._running = {}
        self._scanner = SteamScanner(steam_root() if steam is None else steam)
        self._stop = threading.Event()
        self._threads = []

    def start(self):
        if self._threads:
            return
        self._stop.clear()
        for target in (self._window_thread, self._media_thread, self._steam_thread):
            t = threading.Thread(target=target, daemon=True, name=f"g502hub-{target.__name__}")
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=2.5)
        self._threads = []

    def current(self):
        with self._lock:
            app, title, pid = self._window
            passing = self._passing
            players = list(self._players.values())
            running = dict(self._running)
        games = pick_games(running, self._scanner, pid, app) if running else []
        return Context(app, title, pid, games[0] if games else None, order_media(players), passing)

    def _error(self, source, message):
        with self._lock:
            if message is None:
                self.errors.pop(source, None)
            else:
                self.errors[source] = str(message)

    def _window_thread(self):
        while not self._stop.is_set():
            try:
                self._look_at_window()
                self._error("window", None)
            except Exception as e:  # noqa: BLE001
                self._error("window", f"{type(e).__name__}: {e}")
            self._stop.wait(WINDOW_POLL_S)

    def _look_at_window(self):
        app, title, pid, passing = winplat.foreground()
        with self._lock:
            if not passing:  # the taskbar, Alt+Tab and the Start menu keep the window before them
                self._window = (app, title, pid)
            self._passing = passing

    def _steam_thread(self):
        """The running Steam game."""
        while not self._stop.is_set():
            try:
                running = self._scanner.scan()  # lists processes only while Steam reports a game
                with self._lock:
                    self._running = running
                self._error("steam", None)
            except Exception as e:  # noqa: BLE001 - keep scanning; report why
                self._error("steam", f"{type(e).__name__}: {e}")
            self._stop.wait(STEAM_SCAN_S)

    def _media_thread(self):
        covers = winplat.data_dir() / "covers"
        while not self._stop.is_set():
            try:
                sessions = winplat.media_sessions(art_dir=covers)
                players = {}
                for n, (player, identity, title, artist, album, page, status, art) in enumerate(sessions):
                    players[f"{player}.{n}"] = Media(player, identity, title, artist, album, page, status,
                                                     Path(art).as_uri() if art else "")
                with self._lock:
                    self._players = players
                self._error("media", None)
            except ImportError:
                self._error("media", "media rules need the winrt-Windows.Media.Control package")
                return
            except Exception as e:  # noqa: BLE001
                self._error("media", f"{type(e).__name__}: {e}")
            self._stop.wait(MEDIA_POLL_S)
