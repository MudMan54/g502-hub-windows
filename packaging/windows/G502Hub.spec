# PyInstaller recipe for G502 Hub (Windows port), no console window, built two ways:
#   dist/G502Hub.exe            one file; it unpacks itself to a temporary folder each time it starts
#   dist/G502Hub-folder/        G502Hub.exe with its parts beside it (_internal): starts faster
# build-exe.bat (in the top folder) does all of this in an environment of its own. By hand:
#   pip install -r requirements-windows.txt pyinstaller
#   pyinstaller packaging/windows/G502Hub.spec --noconfirm
import datetime
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]  # noqa: F821 (SPECPATH is defined by PyInstaller)

# The build date the app shows beside the version (g502hub/buildinfo.py reads it)
(ROOT / "g502hub/_built.py").write_text(
    f'# Written by G502Hub.spec when G502Hub.exe was built\nDATE = "{datetime.date.today().isoformat()}"\n',
    encoding="utf-8")

datas = [
    (str(ROOT / "g502hub/gui/assets"), "g502hub/gui/assets"),
    (str(ROOT / "g502hub/gui/translations/*.qm"), "g502hub/gui/translations"),
]
datas += collect_data_files("soundcard")  # its WASAPI header files are read at runtime

hiddenimports = collect_submodules("g502hub") + ["g502hub._built", "lupa.lua53",
    "hid", "soundcard",
    "winrt.windows.media.control", "winrt.windows.storage.streams",
    "winrt.windows.foundation", "winrt.windows.foundation.collections",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "G502Hub.pyw")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=[
        "evdev", "dbus_fast", "gi", "tkinter", "pytest",
        "yaml",  # only for numpy's optional config printout
        # lupa carries every Lua; the app runs 5.3 (g502hub/effects/luaenv.py)
        "lupa.lua51", "lupa.lua52", "lupa.lua54", "lupa.lua55", "lupa.luajit20", "lupa.luajit21", "lupa.tests",
    ],
    noarchive=False,
)

# Qt parts the app never uses, left out (G502 Hub draws plain widgets: no Qt Quick, OpenGL or PDF):
UNUSED_QT = (
    "opengl32sw",  # the software OpenGL fallback
    "d3dcompiler",  # shaders for Qt Quick's Direct3D
    "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qt6opengl",
)
QT_PLUGINS = {  # plugin folder -> the plugins wanted from it (None: all of them)
    "platforms": ("qwindows",),
    "styles": None,
    "iconengines": None,
    "imageformats": ("qico", "qsvg", "qjpeg"),  # the window icon, the icons, photos (PNG is built in)
    "tls": None,  # cover art for live lighting comes over https
}
# Qt's own words (Yes, No, Save, Cancel...) in the languages G502 Hub speaks (g502hub/gui/i18n.py)
QT_LANGUAGES = ("de", "es", "fr", "it", "pl", "pt_BR", "tr", "ru", "ar", "ja", "ko", "zh_CN")
QT_TRANSLATIONS = {f"qtbase_{code.lower()}.qm" for code in QT_LANGUAGES}


def wanted(dest):
    path = dest.replace("\\", "/").lower()
    name = path.rsplit("/", 1)[-1]
    if "pyside6/" in path and "/plugins/" in path:
        folder, _, plugin = path.split("/plugins/", 1)[1].partition("/")
        if folder not in QT_PLUGINS:
            return False
        keep = QT_PLUGINS[folder]
        return keep is None or any(k in plugin for k in keep)
    if "pyside6/" in path and "/translations/" in path:
        return name in QT_TRANSLATIONS
    return not any(part in name for part in UNUSED_QT)


a.binaries = [entry for entry in a.binaries if wanted(entry[0])]
a.datas = [entry for entry in a.datas if wanted(entry[0])]

pyz = PYZ(a.pure)  # noqa: F821
icon = str(ROOT / "packaging/windows/g502hub.ico")

one_file = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="G502Hub",
    console=False,
    icon=icon,
    upx=False,
)

folder_exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="G502Hub",
    console=False,
    icon=icon,
    upx=False,
)
COLLECT(folder_exe, a.binaries, a.datas, name="G502Hub-folder", upx=False)  # noqa: F821
