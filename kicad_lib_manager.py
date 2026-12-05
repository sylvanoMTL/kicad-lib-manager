#!/usr/bin/env python3
"""KiCad Library Manager - PySide6 GUI for managing KiCad library tables.

Usage: python kicad_lib_manager.py [--library-root PATH] [--scratch-root PATH] [--selftest [--selftest-report FILE]]
(or set KICAD_LIBMGR_ROOT to the library folder and KICAD_LIBMGR_SCRATCH_ROOT to a scratch folder;
the command line wins). With a scratch folder the app's settings, saved scans, backups and KiCad's
settings are read and written under it, never in your real folders: for rehearsals and owner checks.
The selftest starts the app offscreen on its own scratch folders and exits 0 or 1 with one result line.
"""

import sys

from kicad_lib_manager import _pyversion


def main():
    _pyversion.require()  # before anything of the app is imported
    from kicad_lib_manager.procs import strip_bundle_from_path
    from kicad_lib_manager.running_marker import create as create_running_marker

    strip_bundle_from_path()  # a frozen build keeps its own folders off the PATH its child processes get
    create_running_marker()  # the installer's running-app check
    if "--selftest" in sys.argv[1:]:
        from kicad_lib_manager.selftest import run as run_selftest

        sys.exit(run_selftest(sys.argv))
    from kicad_lib_manager.startup import run

    sys.exit(run(sys.argv))


if __name__ == "__main__":
    main()
