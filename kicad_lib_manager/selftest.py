"""The --selftest mode the build and CI run against the compiled app (Phase 21: PKG-04).

It starts the real window offscreen on its own tiny collection and scratch folders, waits for the scan,
checks what the scan found, starts the window a second time to see the saved scan reused, checks the icon, the
User Guide, Git, that every module of the package imports and that the five notice files are there, and,
in a compiled build (Nuitka: "__compiled__" is a global of every module), that the app folder is the folder of
the exe and that neither the app folder nor a folder of it with a DLL is on PATH, long and short forms alike, and,
on Windows, the running-app marker. It ends with one result line on stderr (and in the --selftest-report file
when given) and exit code 0 or 1. It never touches the user's settings, KiCad config or collection.

Module level imports are stdlib only. The Qt platform is chosen when the QApplication is made, so run() setting
QT_QPA_PLATFORM still works although the entry has already imported PySide6 (and, in the compiled app, Nuitka's
PySide6 support loads QtGui and QtWidgets with it).
"""

import importlib
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPORT_OPTION = "--selftest-report"
DIR_OPTION = "--selftest-dir"
EXPECT_REUSE = "--selftest-expect-reuse"
EXPECT_NO_GIT = "--selftest-expect-no-git"
GUIDE_MIN_CHARS = 500
SAVED_SCAN = "Showing the saved scan"
SCAN_TIMEOUT = 90.0
PASSED = "selftest passed: {count} checks"
FAILED = "selftest failed: {check}: {detail}"
WORK_PREFIX = "kicad-libmgr-selftest-"

_SYMBOL_TEXT = """(kicad_symbol_lib
  (version 20231120)
  (generator "kicad_symbol_editor")
  (generator_version "8.0")
  (symbol "R_Selftest"
    (property "Reference" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
    (property "Value" "R_Selftest" (at 0 -2 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "Atomic_Footprints:R_0402" (at 0 -4 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Description" "Selftest resistor" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "MPN" "R_Selftest" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Manufacturer" "Selftest" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "R_Selftest_1_1"
      (pin passive line (at 0 3.81 270) (length 1.27)
        (name "~" (effects (font (size 1.27 1.27))))
        (number "1" (effects (font (size 1.27 1.27)))))
      (pin passive line (at 0 -3.81 90) (length 1.27)
        (name "~" (effects (font (size 1.27 1.27))))
        (number "2" (effects (font (size 1.27 1.27)))))
    )
  )
)
"""

_FOOTPRINT_TEXT = """(footprint "R_0402"
  (version 20240108)
  (generator "pcbnew")
  (layer "F.Cu")
  (pad "1" smd rect (at -0.5 0) (size 0.6 0.6) (layers "F.Cu" "F.Paste" "F.Mask"))
  (pad "2" smd rect (at 0.5 0) (size 0.6 0.6) (layers "F.Cu" "F.Paste" "F.Mask"))
)
"""


class CheckFailed(Exception):
    """One check of the selftest failed; check names it and detail says why."""

    def __init__(self, check: str, detail: str):
        super().__init__(f"{check}: {detail}")
        self.check = check
        self.detail = detail


def _write_collection(folder: Path) -> None:
    """Write the smallest valid collection: one symbol library, one footprint library, an empty 3DModels folder."""
    from .collection import FOOTPRINTS_DIR, MODELS_DIR, OWN_DIR, SHARED_FOOTPRINT_LIBRARY, SYMBOLS_DIR

    custom = Path(folder) / OWN_DIR
    symbols = custom / SYMBOLS_DIR
    footprints = custom / FOOTPRINTS_DIR / f"{SHARED_FOOTPRINT_LIBRARY}.pretty"
    models = custom / MODELS_DIR
    for sub in (symbols, footprints, models):
        sub.mkdir(parents=True, exist_ok=True)
    (symbols / "Atomic_Device.kicad_sym").write_text(_SYMBOL_TEXT, encoding="utf-8", newline="\n")
    (footprints / "R_0402.kicad_mod").write_text(_FOOTPRINT_TEXT, encoding="utf-8", newline="\n")


def _wait_for_scan(window, timeout: float) -> None:
    """Run the event loop until the window's scan has ended; CheckFailed("scan", ...) after timeout seconds."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    started = time.monotonic()
    timer = QTimer()
    timer.setInterval(50)

    def poll():
        if not window._scan_running and window._worker is None:
            loop.quit()
        elif time.monotonic() - started > timeout:
            loop.quit()

    timer.timeout.connect(poll)
    timer.start()
    try:
        loop.exec()
    finally:
        timer.stop()
    if window._scan_running or window._worker is not None:
        raise CheckFailed("scan", f"the scan did not end within {int(timeout)} s")


def _report_path(argv: list[str]) -> str | None:
    """The value after --selftest-report; None when the option is not given."""
    return _option_value(argv, REPORT_OPTION)


_LOG_STAMP = re.compile(r"^\s*\[[^\]]*\]\s*")


def _check_scan(text: str) -> int:
    """The scan must have found exactly the one symbol library and the one footprint library; returns 1 check."""
    wanted = "Found 1 symbol library, 1 footprint library."
    if wanted in text:
        return 1
    # The message part of a log line follows its [HH:MM:SS] stamp; any other wording of the Found line still shows up here
    found = [line for line in text.splitlines() if _LOG_STAMP.sub("", line).startswith("Found ")]
    detail = f"expected '{wanted}' but the log says: {found[-1].strip()}" if found else (
        f"expected '{wanted}' but no Found line was logged"
    )
    raise CheckFailed("scan", detail)


def _option_value(argv: list[str], option: str) -> str | None:
    """The value after option, read by hand; None when the option is not given."""
    for index, argument in enumerate(argv):
        if argument == option and index + 1 < len(argv):
            return argv[index + 1]
    return None


def _pass(argv0: str, collection: Path, scratch: Path, *, inspect=None) -> str:
    """Start the window on the folders, wait for its scan, and return its plain log text.

    inspect, when given, is called with the window and the log text while the window is still open. CheckFailed("start", ...) when the
    window does not start, CheckFailed("scan", ...) when its scan does not end in time.
    """
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from . import startup

    app = QApplication.instance()
    window = startup.start_window([argv0, "--library-root", str(collection), "--scratch-root", str(scratch)], {})
    if isinstance(window, int):
        raise CheckFailed("start", f"the window did not start (exit code {window})")
    try:
        _wait_for_scan(window, SCAN_TIMEOUT)
        text = window._log.plain_text()
        if inspect is not None:
            inspect(window, text)
        return text
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, 0)


def _reuse_detail(text: str) -> str:
    """Why a pass did not show the saved scan: the first line that says so, else a plain sentence."""
    for line in text.splitlines():
        message = line.split("] ", 1)[-1].strip()
        if message.startswith(("No saved scan", "The saved scan")):
            return message
    return "no saved-scan line"


def _check_icon() -> None:
    from . import app_icon

    if app_icon.load_app_icon() is None:
        raise CheckFailed("icon", "the app icon did not load")


def _check_guide(window) -> None:
    """The User Guide opens, shows real text and every picture its pages name draws (the second window of the pass, closed again here)."""
    window.show_guide()
    guide = window._guide
    try:
        length = len(guide._browser.toPlainText())
    finally:
        guide.close()
    if length <= GUIDE_MIN_CHARS:
        raise CheckFailed("guide", f"the User Guide shows {length} characters, expected more than {GUIDE_MIN_CHARS}")
    _check_guide_pictures()


def _check_guide_pictures() -> None:
    """Every picture a page of the guide names is in the guide folder of this installation, reads, and draws something."""
    from .widgets import help_dialog, pic_browser

    pages = "".join(help_dialog.HELP_PAGES.values())
    names = sorted(set(re.findall(r'src="(' + pic_browser.PICTURE_NAME + ')"', pages)))
    if not names:
        raise CheckFailed("guide", "no page of the User Guide shows a picture")
    for name in names:
        picture = pic_browser.load_picture(name, pic_browser.GUIDE_DIR)
        if picture is None:
            raise CheckFailed("guide", f"the picture {name} is missing from {pic_browser.GUIDE_DIR} or cannot be read")
        image = pic_browser.render_picture(picture, 120, 1.0)
        if image is None or image.isNull() or not any(bytes(image.constBits())):
            raise CheckFailed("guide", f"the picture {name} draws nothing")


def _check_git(collection: Path, expect_no_git: bool) -> None:
    """Git is found and its version read through procs; with expect_no_git it must be reported missing."""
    from .catalog import ops as catalog_ops

    refusal = catalog_ops.net_status(collection).refusal
    if expect_no_git:
        if refusal is None:
            raise CheckFailed("git", f"Git was found although {EXPECT_NO_GIT} was given")
    elif refusal is not None:
        raise CheckFailed("git", refusal.text)


def _module_names(frozen: bool) -> tuple[str, ...]:
    """The dotted names of every module of the package: from the build info when compiled, else from the files."""
    if frozen:
        try:
            names = importlib.import_module("kicad_lib_manager._build_info").MODULES
        except (ImportError, AttributeError):
            raise CheckFailed("modules", "the build info is missing") from None
        return tuple(names)
    package = Path(__file__).resolve().parent
    found = []
    for path in package.rglob("*.py"):
        parts = list(path.relative_to(package).with_suffix("").parts)
        if parts == ["_build_info"]:
            continue
        if parts[-1] == "__init__":
            parts.pop()
        found.append(".".join(["kicad_lib_manager", *parts]))
    return tuple(sorted(found))


def _check_modules(names) -> None:
    """Import every module; CheckFailed names how many do not and the first three."""
    failed = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception:
            failed.append(name)
    if failed:
        raise CheckFailed("modules", f"{len(failed)} modules do not import: {', '.join(failed[:3])}")


def _check_marker() -> None:
    from . import running_marker

    if not running_marker.held():
        raise CheckFailed("marker", "the running-app marker is not held")


def _check_notices(compiled: bool) -> None:
    """Every notice file reads as non-empty text; in a compiled build each one sits in the app's notices folder."""
    from . import notices

    for name, text in notices.read_notices():
        if text is None or not text.strip():
            raise CheckFailed("notices", f"{name} is missing or empty")
    if compiled:
        for name in notices.NOTICE_FILES:
            path = notices.notice_path(name)
            if path is None or path.parent != notices.NOTICES_DIR:
                raise CheckFailed("notices", f"{name} is not in the notices folder of the app ({notices.NOTICES_DIR})")


def _check_install_folder(exe: str, app_dir: Path, path: str) -> None:
    """Compiled only: app_dir is the folder of the exe, and PATH holds neither it nor a folder inside it with a DLL.

    Entries are compared in their long form through procs.app_path_entries, so an 8.3 short entry is seen.
    Nuitka's PySide6 support prepends its python_runtime_dir (the app folder, in short form where the volume
    makes short names) at the first import of PySide6, and the entry takes it off again with
    procs.drop_app_dir_from_path. PySide6 adds its own package folder, which in the compiled app holds .pyd
    files and plugin folders but no DLL, so it may stay.
    """
    from . import procs

    here = os.path.normcase(str(Path(exe).resolve().parent))
    if os.path.normcase(str(Path(app_dir).resolve())) != here:
        raise CheckFailed("folder", f"APP_DIR {app_dir} is not the folder of the exe {here}")
    entries = procs.app_path_entries(path, app_dir)
    if entries:
        raise CheckFailed("folder", f"the app folder or a folder of it that holds a DLL is on PATH: {entries[0]}")


def _run_checks(argv: list[str], work: Path, *, expect_reuse: bool, expect_no_git: bool) -> int:
    from PySide6.QtWidgets import QApplication

    from . import collection as collection_module
    from . import scan_cache, settings, startup

    compiled = "__compiled__" in globals()
    QApplication.instance() or QApplication([argv[0]])
    collection = work / "collection"
    scratch = work / "scratch"
    footprints = scratch / "kicad-footprints"
    footprints.mkdir(parents=True, exist_ok=True)
    if not collection.exists():  # a kept folder is written once, so its files stay unchanged for a later run
        collection.mkdir()
        _write_collection(collection)
    # Before the window exists: otherwise the KiCad footprint detection can open a blocking folder dialog
    startup.apply_scratch_root(scratch)
    settings.save_kicad_fp_dir(footprints)
    count = 0

    first = _pass(argv[0], collection, scratch)
    count += 1  # start
    count += _check_scan(first)
    if expect_reuse and SAVED_SCAN not in first:
        raise CheckFailed("reuse", _reuse_detail(first))
    if not scan_cache._code_signature():
        raise CheckFailed("signature", "the scan signature is empty, so a saved scan can never be reused")
    count += 1  # signature

    def second(window, text):
        """The checks that need the second window, in order: reuse, icon, guide."""
        if SAVED_SCAN not in text:
            raise CheckFailed("reuse", _reuse_detail(text))
        _check_icon()
        _check_guide(window)

    _pass(argv[0], collection, scratch, inspect=second)
    count += 3  # reuse, icon, guide

    _check_git(collection, expect_no_git)
    count += 1
    _check_modules(_module_names(frozen=compiled))
    count += 1
    _check_notices(compiled)
    count += 1
    if compiled:
        _check_install_folder(argv[0], collection_module.APP_DIR, os.environ.get("PATH", ""))
        count += 1
    if compiled and sys.platform == "win32":
        _check_marker()
        count += 1
    return count


def run(argv: list[str]) -> int:
    """Run the selftest: exit code 0 on success, 1 on failure, with one result line written."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    kept = _option_value(argv, DIR_OPTION)
    if kept:  # a folder the caller keeps: a later run on it can see the saved scan of this one
        work = Path(kept)
        work.mkdir(parents=True, exist_ok=True)
    else:
        work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX))
    try:
        try:
            line = PASSED.format(count=_run_checks(argv, work, expect_reuse=EXPECT_REUSE in argv, expect_no_git=EXPECT_NO_GIT in argv))
            code = 0
        except CheckFailed as failure:
            line = FAILED.format(check=failure.check, detail=failure.detail)
            code = 1
        except Exception as error:  # a crash is a failed selftest, not a traceback
            line = FAILED.format(check="crash", detail=f"{type(error).__name__}: {error}")
            code = 1
    finally:
        if not kept:
            shutil.rmtree(work, ignore_errors=True)
    line = " ".join(line.split())  # one line, whatever the detail held
    if sys.stderr is not None:  # a windowed exe has none
        try:
            sys.stderr.write(line + "\n")
            sys.stderr.flush()
        except Exception:
            pass
    report = _report_path(argv)
    if report:
        try:
            Path(report).write_text(line + "\n", encoding="utf-8")
        except OSError:
            pass
    return code
