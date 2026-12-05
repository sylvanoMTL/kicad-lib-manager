"""The running-app marker: the named mutex the installer and uninstaller look for (Phase 21: PKG-02).

Every call of the real function goes through the autouse guard's `real` behind a fake `ctypes.windll`;
no test creates the real mutex.
"""

import ctypes
from types import SimpleNamespace

import pytest

from kicad_lib_manager import running_marker


class FakeKernel32:
    """Records CreateMutexW calls and answers with a handle (0 means failure)."""

    def __init__(self, handle=1234, error=None):
        self.calls = []
        self._handle = handle
        self._error = error

    def CreateMutexW(self, attributes, initial_owner, name):  # noqa: N802
        self.calls.append((attributes, initial_owner, name))
        if self._error is not None:
            raise self._error
        return self._handle


def install_windll(monkeypatch, kernel32=None, bare=False):
    windll = SimpleNamespace() if bare else SimpleNamespace(kernel32=kernel32)
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)


@pytest.fixture(autouse=True)
def _fresh_handle(monkeypatch):
    monkeypatch.setattr(running_marker, "_handle", None)


def test_creates_the_named_mutex_on_windows(monkeypatch, _no_real_running_marker):
    fake = FakeKernel32()
    install_windll(monkeypatch, fake)
    assert _no_real_running_marker.real(platform="win32") is True
    assert fake.calls == [(None, False, running_marker.MUTEX_NAME)]
    assert running_marker.held() is True


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_other_systems_do_nothing(monkeypatch, _no_real_running_marker, platform):
    fake = FakeKernel32()
    install_windll(monkeypatch, fake)
    assert _no_real_running_marker.real(platform=platform) is False
    assert fake.calls == []
    assert running_marker.held() is False


@pytest.mark.parametrize(
    "kernel32, bare",
    [(FakeKernel32(handle=0), False), (FakeKernel32(error=OSError("boom")), False), (None, True)],
    ids=["no-handle", "oserror", "no-windll"],
)
def test_failures_are_silent(monkeypatch, _no_real_running_marker, kernel32, bare):
    install_windll(monkeypatch, kernel32, bare=bare)
    assert _no_real_running_marker.real(platform="win32") is False
    assert running_marker.held() is False


def test_mutex_name_has_one_backslash():
    assert running_marker.MUTEX_NAME == "Local" + "\\" + "KiCadLibraryManager.Running"
    assert running_marker.MUTEX_NAME.count("\\") == 1


def test_the_guard_records_instead_of_creating(_no_real_running_marker):
    assert running_marker.create() is False
    assert len(_no_real_running_marker.calls) == 1
    assert running_marker.held() is False
