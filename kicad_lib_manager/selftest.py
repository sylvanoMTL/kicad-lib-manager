"""The --selftest mode the build and CI run against the frozen app (Phase 21: PKG-04).

It starts the real window offscreen on its own tiny collection and scratch folders, waits for the scan,
checks what the scan found, starts the window a second time to see the saved scan reused, and ends with one result line on stderr (and in the --selftest-report file
when given) and exit code 0 or 1. It never touches the user's settings, KiCad config or collection.

Module level imports are stdlib only, so QT_QPA_PLATFORM is set before PySide6 loads.
"""

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPORT_OPTION = "--selftest-report"
DIR_OPTION = "--selftest-dir"
EXPECT_REUSE = "--selftest-expect-reuse"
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


def _check_scan(text: str) -> int:
    """The scan must have found exactly the one symbol library and the one footprint library; returns 1 check."""
    wanted = "Found 1 symbol libraries, 1 footprint libraries."
    if wanted in text:
        return 1
    found = [line for line in text.splitlines() if "Found " in line and "footprint libraries" in line]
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

    inspect, when given, is called with the window while it is still open. CheckFailed("start", ...) when the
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
            inspect(window)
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


def _run_checks(argv: list[str], work: Path, *, expect_reuse: bool) -> int:
    from PySide6.QtWidgets import QApplication

    from . import scan_cache, settings, startup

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
    if expect_reuse:
        if SAVED_SCAN not in first:
            raise CheckFailed("reuse", _reuse_detail(first))
    if not scan_cache._code_signature():
        raise CheckFailed("signature", "the scan signature is empty, so a saved scan can never be reused")
    count += 1  # signature

    second = _pass(argv[0], collection, scratch)
    if SAVED_SCAN not in second:
        raise CheckFailed("reuse", _reuse_detail(second))
    count += 1  # reuse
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
            line = PASSED.format(count=_run_checks(argv, work, expect_reuse=EXPECT_REUSE in argv))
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
