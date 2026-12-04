"""The one seam every test uses for the path-variables dialog.

MainWindow._exec_path_var_dialog is the single place that runs the Now / After dialog, so a test never
opens it for real (the conftest guard fails a test that does). `install` replaces it by a recorder: the
fields of each dialog are read when it is shown, because the window deletes the dialog afterwards.

The recorder answers yes only for a Question dialog whose answer is True, ConfirmAnswer.WRITE or
QMessageBox.StandardButton.Yes; anything else (None, False, No, DECLINE, RETRY) is a No, so a fixture can
reuse the answer it gave the old Yes/No box.
"""

from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtWidgets import QMessageBox

from kicad_lib_manager import main_window
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.widgets.path_vars_dialog import QUESTION


class PathVarCall(NamedTuple):
    """What one dialog showed, read while it lived."""

    window: object
    parent: object
    title: str
    variant: str
    rows: list
    text: str
    settings_file: str
    dialog: object
    folder: str = ""
    keep_is_default: bool = False


def is_yes(answer) -> bool:
    """True only for True, ConfirmAnswer.WRITE and QMessageBox.StandardButton.Yes."""
    if answer is True:
        return True
    if isinstance(answer, ConfirmAnswer):
        return answer is ConfirmAnswer.WRITE
    return answer == QMessageBox.StandardButton.Yes


def install(monkeypatch, record: list, answer: Callable[[], object]) -> None:
    """Replace MainWindow._exec_path_var_dialog: append a PathVarCall to `record`, answer with `answer()`."""

    def fake_exec(self, dialog):
        record.append(
            PathVarCall(
                self,
                dialog.parentWidget(),
                dialog.windowTitle(),
                dialog.variant,
                dialog.rows(),
                dialog.summary_text(),
                dialog.settings_file_text(),
                dialog,
                dialog.folder_text(),
                dialog.keep_button() is not None and dialog.keep_button().isDefault(),
            )
        )
        return dialog.variant == QUESTION and is_yes(answer())

    monkeypatch.setattr(main_window.MainWindow, "_exec_path_var_dialog", fake_exec)
