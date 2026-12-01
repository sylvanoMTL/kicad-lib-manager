"""The app icon on every window and the Windows taskbar (quick 261201-iqn)."""

import struct
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon, QImage, QPixmap

APP_USER_MODEL_ID = "KiCadExtLibManager.App"
_MAX_ENTRIES = 64


def icon_path() -> Path:
    """The icon file in the package folder, whatever the working directory."""
    return Path(__file__).resolve().parent / "resources" / "app_icon.ico"


def load_app_icon() -> QIcon | None:
    """The icon read from the .ico, or None when it is missing or damaged. Call after the QApplication exists.

    The PNG entries are decoded here, so Qt's ico image plugin is not needed. Nothing is logged and nothing raised.
    """
    try:
        data = icon_path().read_bytes()
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        if reserved != 0 or kind != 1 or not 1 <= count <= _MAX_ENTRIES:
            return None
        entries = []
        for k in range(count):
            start = 6 + 16 * k
            fields = struct.unpack("<BBBBHHII", data[start : start + 16])
            length, offset = fields[6], fields[7]
            if offset + length > len(data):
                return None
            entries.append(data[offset : offset + length])
    except (OSError, struct.error, ValueError):
        return None
    icon = QIcon()
    added = False
    for entry in entries:
        image = QImage.fromData(entry, "PNG")
        if image.isNull():
            continue
        icon.addPixmap(QPixmap.fromImage(image))
        added = True
    return icon if added else None


def apply_app_icon(app: QGuiApplication) -> bool:
    """Set the icon as the window icon of the application; True when it was set."""
    icon = load_app_icon()
    if icon is None:
        return False
    app.setWindowIcon(icon)
    return True


def set_app_user_model_id(platform: str | None = None) -> bool:
    """On Windows, give the process its own taskbar identity; False elsewhere or when the call fails."""
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        import ctypes

        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID) == 0
    except Exception:
        return False
