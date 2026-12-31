"""Asking before unsaved edits would be lost, and asking for a profile's name (ON-BOARD memory off)."""

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from .. import pcprofiles


def ask_name(parent, state, title, suggestion=""):
    """A name for a new profile on this PC, or None. Asks before replacing one of the same name."""
    label = QCoreApplication.translate("Unsaved", "Profile name:")
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Normal, suggestion)
    if not ok or not text.strip():
        return None
    name = pcprofiles.safe_name(text)
    if name.lower() in {n.lower() for n in state.pc_names} and name != state.pc_current:
        answer = QMessageBox.question(parent, title, QCoreApplication.translate("Unsaved", "A profile called “{name}” already exists. Replace it?")
                                      .format(name=name))
        if answer != QMessageBox.StandardButton.Yes:
            return None
    return name


def save(parent, state):
    """Save the edits (asking for a name when the profile has none yet). True once saved."""
    if state.onboard or state.pc_current:
        state.write_now()
        return True
    name = ask_name(parent, state, QCoreApplication.translate("Unsaved", "Save profile"),
                    QCoreApplication.translate("Unsaved", "My profile"))
    return bool(name) and state.pc_save(name)


def resolve(parent, state, about_to=None, loading=False):
    """Before something that would leave unsaved edits behind (another profile, ON-BOARD memory
    on, quitting): Save, Discard or Cancel. True when it may go ahead. `loading`: another profile
    is loaded next, so the mouse needn't be read again after a discard."""
    if not state.has_pending:
        return True
    name = state.pc_current
    if about_to is None:
        about_to = QCoreApplication.translate("Unsaved", "switching profiles")
    if name:
        text = QCoreApplication.translate("Unsaved", "Save the changes to “{name}” before {action}?").format(
            name=name, action=about_to)
    else:
        text = QCoreApplication.translate("Unsaved", "Save your changes before {action}?").format(action=about_to)
    answer = QMessageBox.warning(parent, "G502 Hub", text, QMessageBox.StandardButton.Save |
                                 QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                                 QMessageBox.StandardButton.Save)
    if answer == QMessageBox.StandardButton.Save:
        return save(parent, state)
    if answer == QMessageBox.StandardButton.Discard:
        state.discard_changes(reload=not loading)
        return True
    return False


def switch_to(parent, state, name):
    """Load another profile saved on the PC, asking about unsaved edits first."""
    if name == state.pc_current and not state.has_pending:
        return
    if resolve(parent, state, loading=True):
        state.pc_load(name)
