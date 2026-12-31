from pathlib import Path

from g502hub import context, winplat
from g502hub.context import Media


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text)


def manifest(appid, name):
    return f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n}}\n'


def fake_steam(tmp_path, extra_library=None):
    root = tmp_path / "Steam"
    libs = f'\t"0"\n\t{{\n\t\t"path"\t\t"{root}"\n\t}}\n'
    if extra_library:
        libs += f'\t"1"\n\t{{\n\t\t"path"\t\t"{extra_library}"\n\t}}\n'
    write(root / "steamapps/libraryfolders.vdf", f'"libraryfolders"\n{{\n{libs}}}\n')
    return root


def test_parse_vdf_nested_and_escapes():
    data = context.parse_vdf('"a"\n{\n\t"b"\t"1"\n\t"c"\n\t{\n\t\t"d"\t"x \\"y\\""\n\t}\n\t"e"\t"2"\n}\n')
    assert data == {"a": {"b": "1", "c": {"d": 'x "y"'}, "e": "2"}}


def test_library_paths_and_app_name(tmp_path):
    other = tmp_path / "Games/SteamLibrary"
    root = fake_steam(tmp_path, extra_library=other)
    write(other / "steamapps/appmanifest_42.acf", manifest(42, "Some Game"))
    libs = context.library_paths(root)
    assert libs == [root, other]
    assert context.app_name(42, libs) == "Some Game"
    assert context.app_name(43, libs) is None


def test_is_tool():
    assert context.is_tool(1, "Proton 9.0")
    assert context.is_tool(1, "Steam Linux Runtime 3.0 (sniper)")
    assert context.is_tool(228980, None)
    assert not context.is_tool(291550, "Brawlhalla")


def test_scanner_finds_the_registry_game_and_its_processes(tmp_path, monkeypatch):
    root = fake_steam(tmp_path)
    write(root / "steamapps/appmanifest_291550.acf",
          '"AppState"\n{\n\t"appid"\t\t"291550"\n\t"name"\t\t"Brawlhalla"\n\t"installdir"\t\t"Brawlhalla"\n}\n')
    write(root / "steamapps/appmanifest_1493710.acf", manifest(1493710, "Proton Experimental"))
    game_dir = root / "steamapps" / "common" / "Brawlhalla"
    procs = {10: str(game_dir / "Brawlhalla.exe"), 11: str(game_dir / "bin" / "helper.exe"),
             12: str(tmp_path / "other.exe")}
    running = {"appid": 291550}
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: running["appid"])
    scanner = context.SteamScanner(root)
    assert scanner.scan(procs) == {(291550, False): [(0, 10), (0, 11)]}
    games = context.pick_games(scanner.scan(procs), scanner)
    assert [(g.appid, g.name) for g in games] == [(291550, "Brawlhalla")]
    running["appid"] = 1493710  # a Steam tool, not a game
    assert scanner.scan(procs) == {}
    running["appid"] = 0
    assert scanner.scan(procs) == {}


class Names:
    def __init__(self, names):
        self.names = names

    def name(self, appid, shortcut=False):
        return self.names.get(appid)

    def art(self, appid, shortcut=False):
        return None


def test_pick_games_focus_then_newest():
    running = {(1, False): [(100, 5), (150, 6)], (2, False): [(300, 9)], (3, True): [(200, 7)]}
    names = Names({1: "Old", 2: "New"})
    assert [g.appid for g in context.pick_games(running, names)] == [2, 3, 1]
    focused = context.pick_games(running, names, focused_pid=5)
    assert focused[0].appid == 1 and focused[0].pid == 5
    by_class = context.pick_games(running, names, focused_app="steam_app_1")
    assert by_class[0].appid == 1
    assert next(g for g in by_class if g.appid == 3).name == "Non-Steam game"


def test_find_art_prefers_wide_images(tmp_path):
    root = tmp_path / "Steam"
    cache = root / "appcache/librarycache"
    write(cache / "7/library_600x900.jpg", b"x")
    write(cache / "7/abc123/library_header.jpg", b"x")
    assert Path(context.find_art(7, root)).as_posix().endswith("abc123/library_header.jpg")
    write(cache / "7/header.jpg", b"x")
    assert Path(context.find_art(7, root)).as_posix().endswith("7/header.jpg")
    write(cache / "7/library_hero.jpg", b"x")
    assert Path(context.find_art(7, root)).as_posix().endswith("7/library_hero.jpg")
    write(cache / "8_header.jpg", b"x")
    assert Path(context.find_art(8, root)).as_posix().endswith("8_header.jpg")
    assert context.find_art(9, root) is None
    write(root / "userdata/1/config/grid/55_hero.png", b"x")
    assert Path(context.find_art(55, root, shortcut=True)).as_posix().endswith("55_hero.png")


def test_parse_shortcuts():
    def entry(index, appid, name):
        return (b"\x00" + index + b"\x00\x02appid\x00" + appid.to_bytes(4, "little") +
                b"\x01AppName\x00" + name + b"\x00\x01Exe\x00\"/x\"\x00\x08")
    data = b"\x00shortcuts\x00" + entry(b"0", 3000000000, b"Osu") + entry(b"1", 12345, b"Heroic") + b"\x08\x08"
    assert context.parse_shortcuts(data) == {3000000000: "Osu", 12345: "Heroic"}


def test_media_order():
    playing = Media("a", "", "", "", "", "", "Playing")
    paused = Media("b", "", "", "", "", "", "Paused")
    stopped = Media("c", "", "", "", "", "", "Stopped")
    assert context.order_media([stopped, paused, playing]) == (playing, paused, stopped)


def test_watcher_snapshot_before_start(tmp_path):
    w = context.ContextWatcher(steam=tmp_path)
    c = w.current()
    assert (c.app, c.title, c.pid, c.game, c.media, c.passing) == ("", "", None, None, (), False)
    w.stop()  # stopping a watcher that never started is fine


def test_the_steam_scan_lists_processes_only_while_steam_reports_a_game(monkeypatch, tmp_path):
    from g502hub import winplat
    listed = []
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: 0)
    monkeypatch.setattr(winplat, "processes", lambda: listed.append(1) or {})
    assert context.SteamScanner(tmp_path).scan() == {} and listed == []  # no game: no process list
    monkeypatch.setattr(winplat, "steam_running_appid", lambda: 570)
    monkeypatch.setattr(context, "install_dir", lambda appid, libraries: tmp_path / "dota 2 beta")
    monkeypatch.setattr(context.SteamScanner, "_skip", lambda self, appid, shortcut: False)
    assert context.SteamScanner(tmp_path).scan() == {(570, False): [(0, 0)]} and listed == [1]
