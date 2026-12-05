"""The running-app marker (Phase 21: PKG-02): a named mutex the installer and uninstaller look for.

The app creates it once at start on Windows and keeps the handle for the life of the process; Windows
removes it when the process ends, also after a crash. It does not stop a second start. Elsewhere, and on
any failure, nothing happens and nothing is raised. Stdlib only.
"""

import sys

# The Local\ namespace is per logon session; the escaped backslash is the one in the name
MUTEX_NAME = "Local\\KiCadLibraryManager.Running"

_handle = None


def create(platform: str | None = None) -> bool:
    """Create the named mutex on Windows and keep its handle; False elsewhere or when the call fails."""
    global _handle
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        import ctypes

        handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    except Exception:
        return False
    if not handle:
        return False
    _handle = handle  # never closed: the mutex lives as long as the process
    return True


def held() -> bool:
    """Whether this process holds the marker."""
    return _handle is not None
