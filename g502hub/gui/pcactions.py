"""What can be done to a profile saved on the PC (Windows Mode): rename, duplicate, export, delete.
The Profile drop-down offers these when a profile is right-clicked."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMessageBox

from .. import pcprofiles, rules, rulestore, settings, sharing


def new_profile(parent, state):
    """New profile: a name, then a profile with the mouse's factory settings, loaded to edit
    (asking about unsaved changes first). Its name, or None."""
    from PySide6.QtWidgets import QMessageBox
    from . import unsaved
    if state.onboard or not state.connected:
        return None
    title = QCoreApplication.translate("PcProfiles", "New profile")
    suggestion = pcprofiles.unique_name(QCoreApplication.translate("PcProfiles", "New profile"), state.pc_names)
    name = unsaved.ask_name(parent, state, title, suggestion)
    if not name:
        return None
    if name.casefold() in (pcprofiles.DEFAULT.casefold(), (state.pc_current or "").casefold()):
        QMessageBox.warning(parent, title, QCoreApplication.translate(
            "PcProfiles", "“{name}” is the profile in use or Windows Default: pick another name.").format(name=name))
        return None
    if not unsaved.resolve(parent, state, loading=True):
        return None
    try:
        name = state.pc_new(name)
    except (OSError, ValueError) as e:
        QMessageBox.warning(parent, title, str(e))
        return None
    state.pc_load(name)
    return name


def used_by(name):
    """The names of the rules a saved profile is in (besides the Windows rule)."""
    return [r.name for r in rules.load(rulestore.load() or settings.load().get("rules"))
            if r.pc and r.trigger != "default" and name in r.profiles]


def rename(parent, state, name):
    title = QCoreApplication.translate("PcProfiles", "Rename profile")
    text, ok = QInputDialog.getText(parent, title, QCoreApplication.translate("PcProfiles", "Profile name:"),
                                    QLineEdit.EchoMode.Normal, name)
    if not ok or not text.strip() or text.strip() == name:
        return None
    try:
        return state.pc_rename(name, text)
    except (OSError, ValueError) as e:
        QMessageBox.warning(parent, title, str(e))
        return None


def duplicate(parent, state, name):
    try:
        pc = pcprofiles.read(name, state.device_id, state.info.sector_size)
        pc.name = pcprofiles.unique_name(QCoreApplication.translate("PcProfiles", "{name} copy").format(name=name),
                                         state.pc_names)
        pcprofiles.write(pc, state.device_id)
    except (OSError, ValueError) as e:
        QMessageBox.warning(parent, QCoreApplication.translate("PcProfiles", "Duplicate"), str(e))
        return None
    state.pc_refresh()
    return pc.name


def export(parent, state, name):
    title = QCoreApplication.translate("PcProfiles", "Export profile")
    where = pcprofiles.folder()  # Documents\g502, with the profiles
    where.mkdir(parents=True, exist_ok=True)
    path, _ = QFileDialog.getSaveFileName(parent, title, str(where / f"{name}{sharing.SUFFIX}"),
                                          f"G502 Hub profiles (*{sharing.SUFFIX})")
    if not path:
        return None
    if not path.endswith(sharing.SUFFIX):
        path += sharing.SUFFIX
    try:
        Path(path).write_bytes(pcprofiles.path_of(name).read_bytes())
    except OSError as e:
        QMessageBox.warning(parent, title, QCoreApplication.translate(
            "PcProfiles", "Couldn't save the file: {error}").format(error=e))
        return None
    state.status.emit("ok", QCoreApplication.translate("PcProfiles", "Exported “{name}” to {path}").format(
        name=name, path=path))
    return path


def delete(parent, state, name):
    title = QCoreApplication.translate("PcProfiles", "Delete profile")
    text = QCoreApplication.translate("PcProfiles", "Delete “{name}” from this PC?").format(name=name)
    users = used_by(name)
    if users:
        text += "\n\n" + QCoreApplication.translate(
            "PcProfiles", "It's taken out of these rules: {names}").format(names=", ".join(users))
    if QMessageBox.question(parent, title, text) != QMessageBox.StandardButton.Yes:
        return False
    try:
        state.pc_delete(name)
    except (OSError, ValueError) as e:
        QMessageBox.warning(parent, title, str(e))
        return False
    state.pcRenamed.emit(name, "")  # rules that loaded it forget it
    return True
