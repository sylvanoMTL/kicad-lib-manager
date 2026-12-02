"""Detect running KiCad editors so a config write can warn about them (D-15).

Stdlib only. No shell is used and a failure to list processes is silent; the strict check reads the list once
more when the first read fails (A9a).
"""

import csv
import io
import os
import subprocess
import sys
from pathlib import Path

from .procs import run_process

# Exact image names; kicad-cli is deliberately absent because it never rewrites the config
_KICAD_PROCESSES = frozenset(
    {"kicad", "eeschema", "pcbnew", "pl_editor", "gerbview", "pcb_calculator"}
)


def _read_process_names(platform: str) -> list[str] | None:
    """One read of the process list: the raw names, or None when it could not be read.

    A command that cannot start, times out, ends with a non-zero exit code or lists no process at all gives
    None: a real process list always holds at least one process (WR-01).
    """
    try:
        if platform == "win32":
            exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tasklist.exe"
            result = run_process([str(exe), "/NH", "/FO", "CSV"], text=True, errors="replace", timeout=5)
            # A process row has five fields; an "INFO:" or "ERROR:" line is not a process
            names = [row[0] for row in csv.reader(io.StringIO(result.stdout)) if len(row) >= 2]
        else:
            result = run_process(["ps", "-A", "-o", "comm="], text=True, errors="replace", timeout=5)
            names = [
                Path(line.strip()).name
                for line in result.stdout.splitlines()
                if line.strip()
            ]
    except (OSError, subprocess.SubprocessError):
        return None
    # A failed or empty listing is unknown, never "KiCad closed" (WR-01)
    if result.returncode != 0 or not any(name.strip() for name in names):
        return None
    return names


def kicad_running_strict(*, platform: str | None = None) -> list[str] | None:
    """Names of running KiCad processes; None when the process list could not be read.

    None means the caller cannot know whether KiCad runs, so a write into KiCad's folders must not count it as
    closed (D-43). A read that fails is made once more, each read with its own 5 s limit (right after KiCad
    starts the list can be slow, A9a); only a second failure gives None. A read that succeeds is never repeated.
    """
    platform = sys.platform if platform is None else platform
    names = _read_process_names(platform)
    if names is None:
        names = _read_process_names(platform)
    if names is None:
        return None
    found = {
        n for n in (name.lower().removesuffix(".exe") for name in names)
        if n in _KICAD_PROCESSES
    }
    return sorted(found)


def kicad_running(*, platform: str | None = None) -> list[str]:
    """Names of running KiCad processes; empty when none or when detection fails."""
    return kicad_running_strict(platform=platform) or []
