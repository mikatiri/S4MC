"""Selectable message dialogs with an explicit copy-full-text action."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QWidget


def make_labels_selectable(parent: QWidget) -> None:
    flags = (
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )
    for label in parent.findChildren(QLabel):
        label.setTextInteractionFlags(flags)


class CopyableMessageBox(QMessageBox):
    def __init__(
        self,
        title: str,
        message: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(QMessageBox.Icon.Critical, title, message, parent=parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.copy_button = self.addButton(
            "Copy full text", QMessageBox.ButtonRole.ActionRole
        )
        self.addButton(QMessageBox.StandardButton.Ok)
        self.buttonClicked.connect(self._copy_if_requested)

    def _copy_if_requested(self, button: QWidget) -> None:
        if button is self.copy_button:
            QApplication.clipboard().setText(self.text())


def show_error_message(
    parent: QWidget | None,
    title: str,
    message: str,
) -> None:
    dialog = CopyableMessageBox(title, message, parent)
    dialog.exec()
