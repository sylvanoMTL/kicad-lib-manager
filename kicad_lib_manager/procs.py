"""The only module that starts a child process (Phase 15; streaming and cancellable since Phase 17).

Every start passes the no-console-window flag on Windows, so no console flashes in a windowed or
compiled app; argv is always a list, never a shell string. run_process runs a short child to its end;
run_to_end does the same for a child that may start programs of the user (a Git hook): its time limit ends every
process of the child's tree, so it always returns. start_process starts a long one (a download) whose stderr is streamed line by line and whose whole
process tree can be ended. It also takes the compiled app's own folder off PATH, so a child cannot load a DLL
from there. Stdlib only.
"""

import codecs
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, MutableMapping, Sequence
from dataclasses import dataclass
from pathlib import Path

# Callers catch timeouts and the like without importing subprocess
ProcessError = subprocess.SubprocessError
TimedOut = subprocess.TimeoutExpired


class Stopped(Exception):
    """run_to_end ended the child because its caller asked it to stop."""


_LINE_SPLIT = re.compile(r"[\r\n]")
_KEEP_LINES = 40
# After the child has exited, how long a pipe held open by a grandchild is waited for
_EXIT_GRACE = 2.0


def _long_path(path: str) -> str:
    """The path in its long form, absolute: Windows 8.3 short names expanded, a trailing separator dropped.

    A module-level function so a test can stand in for a volume that makes short names.
    """
    try:
        return str(Path(path).resolve())
    except (OSError, ValueError, RuntimeError):
        return os.path.abspath(path)


def _holds_dll(folder: str) -> bool:
    try:
        return any(Path(folder).glob("*.dll"))
    except OSError:
        return False  # a folder that cannot be listed holds nothing a child could load


def _split_path(path: str, app_dir) -> tuple[list[str], list[str]]:
    """PATH entries split into (kept, removed), each in PATH order and exactly as written."""
    app = os.path.normcase(_long_path(str(app_dir)))
    kept: list[str] = []
    removed: list[str] = []
    for entry in path.split(os.pathsep):
        if entry:
            long_form = _long_path(entry)
            folded = os.path.normcase(long_form)
            if folded == app or (folded.startswith(app + os.sep) and _holds_dll(long_form)):
                removed.append(entry)
                continue
        kept.append(entry)
    return kept, removed


def app_path_entries(path: str, app_dir) -> list[str]:
    """The entries of a PATH string that are the app folder, or a folder inside it that directly holds a DLL.

    The one comparison the strip below and the selftest check share. Entries are compared in their long
    form: Nuitka writes the app folder in its 8.3 short form where the volume makes short names, so a plain
    string comparison would miss it. Entries come back as written, in PATH order; empty entries never do.
    """
    return _split_path(path, app_dir)[1]


def drop_app_dir_from_path(
    app_dir, environ: MutableMapping[str, str] | None = None, *, compiled: bool | None = None
) -> list[str]:
    """Take the app folder (and any DLL-holding folder inside it) off PATH in a compiled build; return what went.

    Nuitka's PySide6 support prepends the app folder (its python_runtime_dir) to PATH at the first import of
    PySide6 on Windows. A child started from here (git, kicad-cli, tasklist) would inherit it and could load
    a DLL from it. Nothing of the app needs the entry: Nuitka loads its own extension modules without PATH
    and the Qt DLLs sit in the exe's folder. A source run changes nothing (and reads nothing): `compiled`
    None means this module is compiled, which Nuitka marks with a `__compiled__` global.
    """
    if compiled is None:
        compiled = "__compiled__" in globals()
    if not compiled:
        return []
    env = os.environ if environ is None else environ
    if "PATH" not in env:
        return []
    kept, removed = _split_path(env["PATH"], app_dir)
    if removed:
        env["PATH"] = os.pathsep.join(kept)
    return removed


def run_process(argv: Sequence[str], *, runner: Callable | None = None, **kwargs):
    """Run one child process and return its CompletedProcess; exceptions pass through to the caller.

    Output is captured unless the caller says otherwise, and the child gets no stdin unless the caller
    passes input (or its own stdin). `runner` stands in for subprocess.run in tests; subprocess.run
    is looked up per call, so a test may replace it after import.
    """
    kwargs.setdefault("capture_output", True)
    if "input" not in kwargs and "stdin" not in kwargs:
        kwargs["stdin"] = subprocess.DEVNULL
    kwargs["creationflags"] = kwargs.get("creationflags", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    run = runner if runner is not None else subprocess.run
    return run(list(argv), **kwargs)


class _Job:
    """A Windows job object: it holds a child and every process the child starts, also one whose own parent has ended.

    `taskkill /T` follows the parent ids, so it misses a program whose parent is gone (the shell of Git for Windows leaves
    such programs behind); the job does not. Nothing is ended when the job is closed: a program a script of the user
    started on purpose lives on after a normal end.
    """

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class _Accounting(ctypes.Structure):  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
            _fields_ = [
                ("user", ctypes.c_int64), ("kernel", ctypes.c_int64), ("period_user", ctypes.c_int64),
                ("period_kernel", ctypes.c_int64), ("faults", wintypes.DWORD), ("total", wintypes.DWORD),
                ("active", wintypes.DWORD), ("terminated", wintypes.DWORD),
            ]

        self._ctypes, self._accounting = ctypes, _Accounting
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID,
        ]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel = kernel
        self._handle = kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise OSError(ctypes.get_last_error(), "no job object")

    def add(self, process_handle: int) -> bool:
        return bool(self._kernel.AssignProcessToJobObject(self._handle, process_handle))

    def active(self) -> int:
        """How many processes of the job still run (0 when it cannot be asked)."""
        info = self._accounting()
        ok = self._kernel.QueryInformationJobObject(self._handle, 1, self._ctypes.byref(info), self._ctypes.sizeof(info), None)
        return int(info.active) if ok else 0

    def end(self) -> None:
        self._kernel.TerminateJobObject(self._handle, 1)

    def close(self) -> None:
        self._kernel.CloseHandle(self._handle)


_SUSPENDED = 0x4  # CREATE_SUSPENDED: the child does nothing until _resume


def _new_job() -> "_Job | None":
    """A job object, or None where there are none (then the tree is ended by its process ids)."""
    if sys.platform != "win32":
        return None
    try:
        return _Job()
    except (OSError, AttributeError):
        return None


def _resume(popen) -> None:
    """Let a child that was started suspended run; OSError when Windows refuses (it is ended then)."""
    import ctypes
    from ctypes import wintypes

    resume = ctypes.WinDLL("ntdll").NtResumeProcess
    resume.argtypes = [wintypes.HANDLE]
    if resume(int(popen._handle)) != 0:
        popen.kill()
        raise OSError("the program could not be started")


def _end_tree(popen, job: "_Job | None") -> None:
    """End the child and everything it started, and wait until they are gone."""
    if job is not None:
        job.end()
        for _ in range(100):  # the processes end a moment after the call; at most about 5 s
            if job.active() == 0:
                break
            time.sleep(0.05)
    elif popen.poll() is None:
        kill_tree(popen.pid)
    elif sys.platform != "win32":
        kill_tree(popen.pid)  # the child leads its own group: a grandchild can outlive it
    try:
        popen.kill()
    except OSError:
        pass
    try:
        popen.wait(timeout=15)
    except ProcessError:
        pass


def run_to_end(
    argv: Sequence[str],
    *,
    env: dict[str, str] | None = None,
    cwd=None,
    input: bytes | None = None,
    timeout: float | None = None,
    stop: Callable[[], bool] | None = None,
):
    """Run one child to its end and return its CompletedProcess (bytes); the time limit ends the whole process tree.

    run_process cannot promise that: on Windows its time limit ends only the first process and then waits, without a
    limit, until every program that one started has closed the output. Here the child and everything it started are
    ended, this waits until they are gone, and only then the timeout is raised (subprocess.TimeoutExpired, as
    run_process does), so a caller judges files nobody writes any more. stop() is asked about ten times a second; True
    ends the tree the same way and raises Stopped. After a normal end, output a program left running holds open is
    waited for only a moment (_EXIT_GRACE).
    """
    options: dict = {
        "stdin": subprocess.DEVNULL if input is None else subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "env": env,
        "cwd": cwd,
    }
    job = _new_job()
    if sys.platform == "win32":
        # started suspended: the child is in the job before it can start a program of its own (Git for Windows does at once)
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | (_SUSPENDED if job is not None else 0)
    else:
        options["start_new_session"] = True
    argv = list(argv)
    try:
        child = subprocess.Popen(argv, **options)
        if job is not None:
            in_job = job.add(int(child._handle))
            _resume(child)
            if not in_job:
                job.close()
                job = None
    except BaseException:
        if job is not None:
            job.close()
        raise
    parts = {"stdout": bytearray(), "stderr": bytearray()}

    def read(name: str) -> None:
        pipe = getattr(child, name)
        try:
            while chunk := pipe.read1(65536):
                parts[name].extend(chunk)
        except (OSError, ValueError):
            pass  # the pipe was closed under the reader

    def feed() -> None:
        try:
            child.stdin.write(input)
            child.stdin.close()
        except (OSError, ValueError):
            pass  # the child ended without reading everything

    threads = [threading.Thread(target=read, args=(name,), daemon=True) for name in parts]
    if input is not None:
        threads.append(threading.Thread(target=feed, daemon=True))
    for thread in threads:
        thread.start()

    def finish(grace: float) -> tuple[bytes, bytes]:
        until = time.monotonic() + grace
        for thread in threads:
            thread.join(timeout=max(0.0, until - time.monotonic()))
        if not any(thread.is_alive() for thread in threads):
            for pipe in (child.stdout, child.stderr):
                pipe.close()
        return bytes(parts["stdout"]), bytes(parts["stderr"])

    deadline = None if timeout is None else time.monotonic() + timeout
    try:
        while True:
            left = None if deadline is None else deadline - time.monotonic()
            wait = left if stop is None else (0.1 if left is None else min(0.1, left))
            try:
                code = child.wait(timeout=None if wait is None else max(0.0, wait))
                break
            except ProcessError:
                pass
            stopped = stop is not None and stop()
            if stopped or (deadline is not None and time.monotonic() >= deadline):
                _end_tree(child, job)
                stdout, stderr = finish(_EXIT_GRACE)
                if stopped:
                    raise Stopped(argv)
                raise subprocess.TimeoutExpired(argv, timeout, stdout, stderr)
        return subprocess.CompletedProcess(argv, code, *finish(_EXIT_GRACE))
    except BaseException:
        if child.poll() is None:
            _end_tree(child, job)
        raise
    finally:
        if job is not None:
            job.close()


@dataclass(frozen=True)
class StreamOutcome:
    """How a streamed child ended; lines keeps the last 40 stderr lines."""

    returncode: int | None
    stdout: bytes
    lines: tuple[str, ...]
    cancelled: bool
    timed_out: bool


def kill_tree(pid: int, *, platform: str | None = None, runner: Callable | None = None) -> None:
    """End a process and all its children; never raises (a process that is already gone is fine)."""
    if (platform or sys.platform) == "win32":
        root = os.environ.get("SystemRoot") or os.environ.get("windir") or "C:\\Windows"
        exe = os.path.join(root, "System32", "taskkill.exe")
        try:
            run_process([exe, "/T", "/F", "/PID", str(pid)], runner=runner, timeout=15)
        except (OSError, ProcessError):
            pass
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


_EOF = object()


class StreamedProcess:
    """A started child whose stderr is read by a thread, so a caller can poll, stop and time out.

    Built only by start_process. stderr is split on carriage returns and newlines (git redraws its
    progress with \\r); stdout is kept as bytes when it was captured.
    """

    def __init__(self, popen, *, capture_stdout: bool = False):
        self._proc = popen
        self.pid = popen.pid
        self._lines: queue.SimpleQueue = queue.SimpleQueue()
        self._stdout = bytearray()
        self._kill_lock = threading.Lock()
        self._killed = False
        self._threads = []
        if popen.stderr is not None:
            self._threads.append(self._spawn(self._read_stderr))
        self._stdout_thread = None
        if capture_stdout and popen.stdout is not None:
            self._stdout_thread = self._spawn(self._read_stdout)
            self._threads.append(self._stdout_thread)

    @staticmethod
    def _spawn(target) -> threading.Thread:
        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return thread

    def _read_stderr(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        pending = ""
        try:
            while True:
                chunk = self._proc.stderr.read1(4096)
                if not chunk:
                    break
                parts = _LINE_SPLIT.split(pending + decoder.decode(chunk))
                pending = parts.pop()
                for part in parts:
                    if part:
                        self._lines.put(part)
            pending += decoder.decode(b"", final=True)
            if pending:
                self._lines.put(pending)
        except (OSError, ValueError):
            pass  # the pipe was closed under the reader
        finally:
            self._lines.put(_EOF)

    def _read_stdout(self) -> None:
        try:
            while True:
                chunk = self._proc.stdout.read1(65536)
                if not chunk:
                    break
                self._stdout.extend(chunk)
        except (OSError, ValueError):
            pass

    def _exited(self) -> bool:
        try:
            return self._proc.poll() is not None
        except (OSError, AttributeError):
            return False  # cannot tell: end the tree as before

    def kill(self) -> None:
        """End the child and its children, once; later calls do nothing.

        The tree is ended by process id only while the child has not exited (WR-05): once poll() has seen it
        end, its id may already belong to an unrelated process. While it has not been seen to end, the id is not
        free for reuse (Popen holds the process handle on Windows; elsewhere the child is not reaped yet).
        """
        with self._kill_lock:
            if self._killed:
                return
            self._killed = True
        if not self._exited():
            kill_tree(self.pid)
        try:
            self._proc.kill()
        except (OSError, AttributeError):
            pass

    def run(
        self,
        *,
        stop: Callable[[], bool] | None = None,
        timeout: float | None = None,
        on_line: Callable[[str], None] | None = None,
        poll: float = 0.2,
    ) -> StreamOutcome:
        """Wait for the child, handing each stderr line to on_line.

        stop() and the clock are checked after every line and at least every poll seconds, also while the
        child prints nothing. On stop or timeout the child and its children are ended before this returns.
        """
        deadline = None if timeout is None else time.monotonic() + timeout
        tail: deque[str] = deque(maxlen=_KEEP_LINES)
        cancelled = timed_out = eof = False
        exited_at: float | None = None

        def take(item) -> None:
            nonlocal eof
            if item is _EOF:
                eof = True
                return
            tail.append(item)
            if on_line is not None:
                on_line(item)

        while True:
            try:
                take(self._lines.get(timeout=poll))
            except queue.Empty:
                pass
            if stop is not None and stop():
                cancelled = True
                self.kill()
                break
            if deadline is not None and time.monotonic() >= deadline:
                timed_out = True
                self.kill()
                break
            if eof:
                break
            if self._proc.poll() is not None:
                # a grandchild may hold the pipe open after the child is gone
                exited_at = exited_at or time.monotonic()
                if time.monotonic() - exited_at > _EXIT_GRACE:
                    break
        try:
            returncode = self._proc.wait(timeout=15)
        except ProcessError:
            returncode = None
        for thread in self._threads:
            thread.join(timeout=2)
        while not eof:
            try:
                take(self._lines.get_nowait())
            except queue.Empty:
                break
        return StreamOutcome(returncode, bytes(self._stdout), tuple(tail), cancelled, timed_out)


def start_process(
    argv: Sequence[str],
    *,
    env: dict[str, str] | None = None,
    cwd=None,
    capture_stdout: bool = False,
    popen: Callable | None = None,
) -> StreamedProcess:
    """Start a child without waiting: no stdin, stderr piped for streaming, its own process group.

    `popen` stands in for subprocess.Popen in tests; subprocess.Popen is looked up per call. Exceptions
    from the start (OSError) pass through to the caller.
    """
    options: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        "stderr": subprocess.PIPE,
        "env": env,
        "cwd": cwd,
    }
    if sys.platform == "win32":
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        options["start_new_session"] = True
    start = popen if popen is not None else subprocess.Popen
    return StreamedProcess(start(list(argv), **options), capture_stdout=capture_stdout)


# -- is a file or a folder still in the hands of a running program? (plan 22-30) ---------------------------------------------


def nobody_has_open(path) -> bool:
    """True when no program has this file open: Windows opens it for this app alone. False where that cannot be asked."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(str(path), 0xC0000000, 0, None, 3, 0x80, None)  # read and write, shared with nobody, existing
    if handle in (None, wintypes.HANDLE(-1).value):
        return False
    kernel.CloseHandle(handle)
    return True


def runs_since_before(image: str, moment: float) -> bool:
    """True when a program of this user with this file name (`git.exe`) started before `moment` (time.time()) and still runs.

    True also when Windows cannot list the programs, and on other systems: a caller that wants to clear something away then
    leaves it alone. A program of another user cannot be asked and is left out.
    """
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.K32EnumProcesses.argtypes = [wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    ]
    times = [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *times]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    pids, used = (wintypes.DWORD * 65536)(), wintypes.DWORD()
    if not kernel.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(used)) or not used.value:
        return True
    for pid in pids[: used.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            name, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            if not kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
                continue
            if name.value.rpartition("\\")[2].lower() != image.lower():
                continue
            made, ended, system, user = (wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(item) for item in (made, ended, system, user))):
                return True
            if ended.dwHighDateTime or ended.dwLowDateTime:
                continue  # it has ended; somebody only still holds a handle of it
            started = ((made.dwHighDateTime << 32) + made.dwLowDateTime) / 10_000_000 - 11_644_473_600  # since 1601 -> 1970
            if started < moment:
                return True
        finally:
            kernel.CloseHandle(handle)
    return False
