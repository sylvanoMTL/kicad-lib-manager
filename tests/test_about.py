"""Help > About shows the running version, the tool repository, the licence and the Qt line, and its Licences...
button opens the notices window (Phase 21, PKG-07). The box is recorded, never opened for real."""

import pytest
from PySide6.QtCore import Qt, qVersion
from PySide6.QtWidgets import QMessageBox

import PySide6
from test_main_window import _isolated_settings, make_window  # noqa: F401
from kicad_lib_manager import _version, main_window, notices
from kicad_lib_manager.models import ScanResult
from kicad_lib_manager.widgets.licences_dialog import LicencesDialog


@pytest.fixture
def about_box(monkeypatch):
    """Records the About box instead of running it; `choose` names the button its clickedButton answers."""
    record = {"boxes": [], "choose": None}

    def fake_exec(self):
        record["boxes"].append(self)
        return 0

    def fake_clicked(self):
        choose = record["choose"]
        if choose is None:
            return None
        return next((b for b in self.buttons() if choose in b.text().replace("&", "")), None)

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "clickedButton", fake_clicked)
    return record


def test_about_shows_version_repository_licence_and_qt(make_window, about_box):
    w = make_window([ScanResult()])
    w._on_about()

    box = about_box["boxes"][0]
    text = box.text()
    assert box.windowTitle() == f"About {main_window.APP_TITLE}"
    assert box.windowModality() == Qt.WindowModality.WindowModal
    assert f"{main_window.APP_TITLE} {_version.__version__}" in text
    assert "https://github.com/sylvanoMTL/kicad-lib-manager" in text
    assert "sylvanoMTL/kicad_libraries" not in text
    assert "Licence: MIT" in text
    assert "LGPL" in text
    assert qVersion() in text
    assert PySide6.__version__ in text
    labels = [b.text().replace("&", "") for b in box.buttons()]
    assert "Licences..." in labels
    assert "OK" in labels


def test_licences_button_opens_the_licences_window(qtbot, make_window, about_box):
    w = make_window([ScanResult()])
    about_box["choose"] = "Licences..."
    w._on_about()

    dialog = w._licences_dialog
    assert isinstance(dialog, LicencesDialog)
    qtbot.addWidget(dialog)
    assert dialog.isVisible()
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.parent() is w
    assert "MIT License" in dialog.text_view.toPlainText()
    dialog.close()


def test_closing_about_opens_nothing_else(make_window, about_box):
    w = make_window([ScanResult()])
    about_box["choose"] = None
    w._on_about()

    assert w._licences_dialog is None
    assert w.findChildren(LicencesDialog) == []


def test_pressing_ok_opens_nothing_else(make_window, about_box):
    w = make_window([ScanResult()])
    about_box["choose"] = "OK"
    w._on_about()

    assert w._licences_dialog is None


def test_notice_path_finds_the_repository_licence_from_source():
    found = notices.notice_path("LICENSE")
    assert found is not None
    assert found.read_text(encoding="utf-8").lstrip().startswith("MIT License")
    assert notices.notice_path("NO-SUCH.txt") is None
    pairs = notices.read_notices()
    assert [name for name, _ in pairs] == list(notices.NOTICE_FILES)


def test_read_notices_gives_none_for_a_missing_file(monkeypatch, tmp_path):
    monkeypatch.setattr(notices, "NOTICES_DIR", tmp_path)
    monkeypatch.setattr(notices, "REPO_LICENSE", tmp_path / "no-licence")
    pairs = notices.read_notices()
    assert [name for name, _ in pairs] == list(notices.NOTICE_FILES)
    assert all(text is None for _, text in pairs)
