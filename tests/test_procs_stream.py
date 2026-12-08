"""procs.start_process and StreamedProcess on real Python children (Phase 17, CAT-11).

The children are Python only (never git), so the quick-run repository tripwire does not fire and the
module is not slow. Every wait is bounded.
"""

import io
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from kicad_lib_manager.procs import Stopped, kill_tree, run_process, run_to_end, start_process

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def _python(script: str) -> list[str]:
    return [sys.executable, "-I", "-c", script]


def test_lines_split_on_carriage_return_and_newline():
    seen = []
    script = "import sys; sys.stderr.buffer.write(b'a 10%\\rb 20%\\nc\\n'); sys.stderr.flush()"
    outcome = start_process(_python(script)).run(on_line=seen.append)
    assert seen == ["a 10%", "b 20%", "c"]
    assert outcome.returncode == 0 and not outcome.cancelled and not outcome.timed_out
    assert outcome.lines == ("a 10%", "b 20%", "c")


def test_last_partial_line_reaches_on_line():
    seen = []
    script = "import sys; sys.stderr.buffer.write(b'first\\nlast without newline'); sys.stderr.flush()"
    start_process(_python(script)).run(on_line=seen.append)
    assert seen == ["first", "last without newline"]


def test_stdout_is_captured_when_asked():
    script = "import sys; sys.stdout.buffer.write(b'hello'); sys.stdout.flush()"
    assert start_process(_python(script), capture_stdout=True).run().stdout == b"hello"
    assert start_process(_python(script)).run().stdout == b""


def test_stop_is_polled_while_the_child_is_silent():
    started = time.monotonic()
    process = start_process(_python("import time; time.sleep(60)"))
    outcome = process.run(stop=lambda: time.monotonic() - started > 0.5)
    assert outcome.cancelled and not outcome.timed_out
    assert time.monotonic() - started < 5
    assert outcome.returncode is not None  # the child has ended


def test_timeout_ends_the_child():
    started = time.monotonic()
    outcome = start_process(_python("import time; time.sleep(60)")).run(timeout=0.5)
    assert outcome.timed_out and not outcome.cancelled
    assert time.monotonic() - started < 5
    assert outcome.returncode is not None


def _is_running(pid: int) -> bool:
    if sys.platform == "win32":
        exe = os.path.join(os.environ.get("SystemRoot", ""), "System32", "tasklist.exe")
        done = run_process([exe, "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], timeout=30)
        return f'"{pid}"' in done.stdout.decode("utf-8", errors="replace")
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_kill_ends_the_grandchild():
    script = (
        "import subprocess, sys, time\n"
        "g = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(60)'])\n"
        "sys.stderr.write('grandchild %d\\n' % g.pid); sys.stderr.flush()\n"
        "time.sleep(60)\n"
    )
    process = start_process(_python(script))
    found: list[int] = []

    def on_line(line: str) -> None:
        if line.startswith("grandchild "):
            found.append(int(line.split()[1]))
            process.kill()

    outcome = process.run(on_line=on_line, timeout=30)
    assert found and not outcome.timed_out
    deadline = time.monotonic() + 5
    while _is_running(found[0]) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _is_running(found[0]), "the grandchild survived the kill"


class _FakePopen:
    def __init__(self, argv, **kwargs):
        self.argv, self.kwargs = argv, kwargs
        self.pid = 4242
        self.stderr = io.BytesIO(b"")
        self.stdout = None


def test_start_process_flags():
    made = []

    def popen(argv, **kwargs):
        made.append(_FakePopen(argv, **kwargs))
        return made[-1]

    start_process(("tool", Path("x")), popen=popen)
    (fake,) = made
    assert fake.argv == ["tool", Path("x")] and isinstance(fake.argv, list)
    assert fake.kwargs["stdin"] is subprocess.DEVNULL
    assert fake.kwargs["stdout"] is subprocess.DEVNULL
    assert fake.kwargs["stderr"] is subprocess.PIPE
    assert "shell" not in fake.kwargs
    if sys.platform == "win32":
        assert fake.kwargs["creationflags"] & NO_WINDOW and fake.kwargs["creationflags"] & NEW_GROUP
    else:
        assert fake.kwargs["start_new_session"] is True


def test_kill_tree_uses_taskkill_on_windows():
    calls = []

    def runner(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    kill_tree(123, platform="win32", runner=runner)
    ((argv,),) = [(c,) for c in calls]
    assert argv[0].lower().endswith("taskkill.exe")
    assert argv[-4:] == ["/T", "/F", "/PID", "123"]


class _ExitedPopen(_FakePopen):
    """A child that has already ended, so its process id may belong to another program by now (WR-05)."""

    def __init__(self, argv, returncode, **kwargs):
        super().__init__(argv, **kwargs)
        self.returncode = returncode
        self.killed = 0

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed += 1


def test_kill_never_ends_a_tree_by_the_id_of_a_child_that_has_exited(monkeypatch):
    from kicad_lib_manager import procs

    trees = []
    monkeypatch.setattr(procs, "kill_tree", lambda pid, **kwargs: trees.append(pid))
    gone = _ExitedPopen(["tool"], 0)
    process = start_process(["tool"], popen=lambda argv, **kwargs: gone)
    process.kill()
    assert trees == []  # the id may have been given to an unrelated process
    running = _ExitedPopen(["tool"], None)
    process = start_process(["tool"], popen=lambda argv, **kwargs: running)
    process.kill()
    process.kill()  # once only
    assert trees == [4242]
    assert running.killed == 1


# -- run_to_end: the time limit ends the whole tree (plan 22-28, 22-REVIEW WR-07) -----------------------------------------


def _family(late: Path, *, orphan: bool) -> list[str]:
    """A child that starts a grandchild which holds the output open and writes `late` after 6 s.

    orphan: the process between them ends at once, so the grandchild has no living parent (the shell of Git for Windows
    leaves such processes behind, and a kill that follows the parent ids does not find them).
    """
    grandchild = f"import time, pathlib; time.sleep(6); pathlib.Path({str(late)!r}).write_text('late')"
    start = f"import subprocess, sys; subprocess.Popen([sys.executable, '-I', '-c', {grandchild!r}])"
    if orphan:
        start = f"import subprocess, sys; subprocess.run([sys.executable, '-I', '-c', {start!r}])"
    return _python(f"{start}; import time; print('began', flush=True); time.sleep(60)")


@pytest.mark.parametrize("orphan", [False, True], ids=["child of the child", "without a living parent"])
def test_the_time_limit_of_run_to_end_ends_everything_the_child_started(tmp_path, orphan):
    late = tmp_path / "late.txt"
    began = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        run_to_end(_family(late, orphan=orphan), timeout=3)
    assert time.monotonic() - began < 5.5  # run_process waits here until the grandchild closes the output
    assert caught.value.stdout.strip() == b"began"
    time.sleep(max(0.0, 7.5 - (time.monotonic() - began)))
    assert not late.exists()  # nobody is left who could still write


def test_run_to_end_gives_the_whole_output_the_exit_code_and_takes_input():
    script = "import sys; data = sys.stdin.buffer.read(); sys.stdout.buffer.write(data * 2); sys.stderr.write('e' * 200000); sys.exit(3)"
    done = run_to_end(_python(script), input=b"x" * 300000, timeout=60)
    assert done.returncode == 3 and done.stdout == b"x" * 600000 and done.stderr == b"e" * 200000
    nothing = run_to_end(_python("import sys; sys.exit(len(sys.stdin.buffer.read()))"), timeout=60)
    assert nothing.returncode == 0 and nothing.stdout == b""  # no input: the child reads an empty stdin, never ours


def test_run_to_end_stops_when_it_is_asked_to():
    began = time.monotonic()
    with pytest.raises(Stopped):
        run_to_end(_python("import time; time.sleep(60)"), timeout=50, stop=lambda: time.monotonic() - began > 0.5)
    assert time.monotonic() - began < 10


def test_a_program_left_running_on_purpose_is_neither_waited_for_nor_ended(tmp_path):
    late = tmp_path / "late.txt"
    grandchild = f"import time, pathlib; time.sleep(4); pathlib.Path({str(late)!r}).write_text('still here')"
    began = time.monotonic()
    done = run_to_end(_python(f"import subprocess, sys; subprocess.Popen([sys.executable, '-I', '-c', {grandchild!r}]); print('done')"), timeout=60)
    assert done.returncode == 0 and done.stdout.strip() == b"done" and time.monotonic() - began < 3.9
    time.sleep(max(0.0, 6.0 - (time.monotonic() - began)))
    assert late.read_text() == "still here"


def test_run_to_end_passes_a_start_that_fails_on_and_shows_no_console_window(monkeypatch):
    with pytest.raises(OSError):
        run_to_end(["no-such-program-for-this-test"])
    seen = []
    real = subprocess.Popen

    def popen(argv, **kwargs):
        seen.append(kwargs)
        return real(argv, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    run_to_end(_python("pass"), timeout=60)
    suspended = 0x4 if sys.platform == "win32" else 0  # until the child is in its job object: nothing it starts escapes
    assert seen[0].get("creationflags", 0) == NO_WINDOW | suspended and "shell" not in seen[0]
