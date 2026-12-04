"""Detect running KiCad editors so a config write can warn about them (D-15).

Stdlib only, no shell is used. `kicad_running_strict` never maps a failed listing to "KiCad closed": it returns
None (unknown), and the callers that write into KiCad's folders refuse on it (D-43). `kicad_running` returns an
empty list for a failed listing, for the warn-only callers (the path-variable step, the Pin step and the import
hint, D-15).
On Windows the program names are read with the Toolhelp snapshot (A13); the tasklist / ps read, made once more
when the first read fails (A9a), is the fallback.
"""

import csv
import ctypes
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


_TH32CS_SNAPPROCESS = 0x2
# What a pointer-sized HANDLE restype gives for INVALID_HANDLE_VALUE on this interpreter
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    """The Windows PROCESSENTRY32W structure; only szExeFile is read."""

    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32DefaultHeapID", ctypes.c_size_t),  # ULONG_PTR: pointer-sized
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("pcPriClassBase", ctypes.c_int32),
        ("dwFlags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _snapshot_process_names() -> list[str] | None:
    """The image names of the running processes from the Toolhelp snapshot, or None.

    Names only: no subprocess and no per-process query (A13). None when the snapshot cannot be taken or lists
    nothing, never anything on another system: a failed listing is unknown, never "KiCad closed" (WR-01).
    """
    if sys.platform != "win32":
        return None
    try:
        # A private instance: ctypes.windll.kernel32 shares its prototypes with other code
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.argtypes = (ctypes.c_uint32, ctypes.c_uint32)
        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        kernel32.Process32FirstW.argtypes = (ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W))
        kernel32.Process32FirstW.restype = ctypes.c_int
        kernel32.Process32NextW.argtypes = (ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W))
        kernel32.Process32NextW.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.restype = ctypes.c_int
        handle = kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if handle is None or handle == _INVALID_HANDLE_VALUE:
            return None
        names: list[str] = []
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if not kernel32.Process32FirstW(handle, ctypes.byref(entry)):
                return None
            names.append(entry.szExeFile)
            while kernel32.Process32NextW(handle, ctypes.byref(entry)):
                names.append(entry.szExeFile)
        finally:
            kernel32.CloseHandle(handle)
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return None
    # A real process list always holds at least one process (WR-01)
    if not any(name.strip() for name in names):
        return None
    return names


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
    closed (D-43). On Windows the names come from the Toolhelp snapshot (A13), asked once and never retried; only
    when it cannot be taken is the process list read, and a read that fails is made once more, each read with its
    own 5 s limit (right after KiCad starts the list can be slow, A9a); only a second failure gives None. A read
    that succeeds is never repeated.
    """
    platform = sys.platform if platform is None else platform
    names = _snapshot_process_names() if platform == "win32" else None
    if names is None:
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
