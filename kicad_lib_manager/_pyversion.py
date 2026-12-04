"""The Python version check the entry file runs before anything of the app is imported.

It must stay readable by old Pythons: ASCII only, standard library only, no new syntax (no f-strings,
no annotations, no keyword-only parameters), and no import of the app. The message box needs no PySide6.
"""

import sys

MINIMUM = (3, 14)
TITLE = "KiCad Library Manager"
_MB_ICONERROR = 0x10
_MB_SETFOREGROUND = 0x10000


def message(version_info):
    """The one sentence an older Python gets: what is needed, what runs, what to do."""
    return (
        "KiCad Library Manager needs Python %d.%d or newer. This is Python %s. "
        "Install Python %d.%d from python.org, then start the app again."
        % (
            MINIMUM[0],
            MINIMUM[1],
            ".".join(str(part) for part in tuple(version_info[:3])),
            MINIMUM[0],
            MINIMUM[1],
        )
    )


def show_box(text):
    """A small Windows error box that works without a console; any failure is ignored."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, TITLE, _MB_ICONERROR | _MB_SETFOREGROUND)
    except Exception:
        pass


def require(version_info=None, platform=None, stderr=None, box=None, exit_with=None):
    """Return None on Python 3.14 or newer; otherwise say why and exit with code 1."""
    if version_info is None:
        version_info = sys.version_info
    if tuple(version_info[:2]) >= MINIMUM:
        return None
    text = message(version_info)
    stream = sys.stderr if stderr is None else stderr
    if stream is not None:  # a pythonw start has no stderr
        try:
            stream.write(text + "\n")
            stream.flush()
        except Exception:
            pass
    if (sys.platform if platform is None else platform) == "win32":
        # show_box is looked up here, at call time, so the test guard can replace it
        (show_box if box is None else box)(text)
    (sys.exit if exit_with is None else exit_with)(1)
