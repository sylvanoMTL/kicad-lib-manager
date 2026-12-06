#!/usr/bin/env python3
"""The CI-only installer check: install, repair, refuse, upgrade, uninstall (Phase 21, PKG-02, PKG-03, PKG-05).

This script INSTALLS AND UNINSTALLS KiCad Library Manager for the current Windows user, writes keys in the
current user's registry and files in the user's folders. It therefore runs only on the GitHub Actions Windows
runner (GITHUB_ACTIONS=true, RUNNER_OS=Windows, win32) and refuses everywhere else, so it can never touch an
owner's account.

Usage:
    python scripts/check_installer.py [--git-hidden]

Needs dist/KiCad-Library-Manager-<version>-setup.exe and dist/KiCadLibraryManager/ of scripts/build_installer.py.

Normal run, starting from no installed app (an existing one is uninstalled first):
    fresh install; installed selftest; repair (same installer again, a user file kept); running app (the app's
    named mutex held: installer and uninstaller refuse); downgrade refused (an older installer built here);
    upgrade over an older build (the old uninstaller removes its own extra file, a user file, the settings and
    a desktop shortcut survive); uninstall keeps settings (markers and a user file survive, the app's files,
    keys and shortcuts are gone).
--git-hidden: Git must already be gone (the workflow hides it first); fresh install with GitAtInstall `not found`,
    the installed app's --selftest --selftest-expect-no-git, and an uninstall.

Each check prints `check_installer: ok: <name>`. Exit codes: 0 all checks passed; 1 a check failed; 2 refused to run.
Standard library only (winreg and ctypes are imported inside the functions that need them).
"""

import argparse
import ast
import contextlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "KiCad Library Manager"
APP_EXE = "KiCadLibraryManager.exe"
APP_FOLDER = "KiCadLibraryManager"
PYTHON_DLL = "python314.dll"
QT_FOLDER = "PySide6"
OLD_BUNDLE_FOLDER = "_internal"  # the PyInstaller layout this build no longer has
APP_KEY = "Software\\KiCadLibraryManager"
UNINSTALL_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\KiCadLibraryManager"
INSTALLER_NAME = "KiCad-Library-Manager-{version}-setup.exe"
EXTRA_OLD_FILE = "old-build-only.txt"
USER_NOTE = "user-note.txt"
MARKER = "check-installer-marker.txt"
EXIT_RUNNING = 5  # installer.nsi: the app is running
EXIT_DOWNGRADE = 4  # installer.nsi: a newer version is installed
INSTALL_TIMEOUT = 600
SELFTEST_TIMEOUT = 300
MAKENSIS_TIMEOUT = 600
UNINSTALL_VALUES = ("DisplayName", "DisplayVersion", "Publisher", "InstallLocation", "UninstallString", "QuietUninstallString")


class CheckFailed(Exception):
    """A check that did not hold; main() prints it as `check_installer: failed: <name>: <detail>` and exits 1."""

    def __init__(self, name: str, detail: str):
        super().__init__(f"{name}: {detail}")
        self.name = name
        self.detail = detail


class Locations(NamedTuple):
    install_dir: Path
    start_menu: Path
    desktop: Path
    settings: Path
    backups: Path


# ---- pure helpers ----

def refusal(environ: Mapping[str, str], platform: str) -> str | None:
    """The reason this script must not run here, or None on the GitHub Actions Windows runner."""
    if environ.get("GITHUB_ACTIONS") == "true" and environ.get("RUNNER_OS") == "Windows" and platform == "win32":
        return None
    return ("this script installs and uninstalls KiCad Library Manager for the current user, so it runs only on the "
            "GitHub Actions Windows runner (GITHUB_ACTIONS=true, RUNNER_OS=Windows); nothing was done")


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def older_version(version: str) -> str:
    """A valid N.N.N version below the given one: 0.1.0 for anything above 0.1.0, else 0.0.1."""
    have = _version_tuple(version)
    if have > (0, 1, 0):
        return "0.1.0"
    if have > (0, 0, 1):
        return "0.0.1"
    raise ValueError(f"there is no version below {version}")


def install_command(installer: Path) -> list[str]:
    return [str(installer), "/S"]


def uninstall_command(install_dir: Path) -> list[str]:
    """The uninstaller with _?= so that it runs in place and waits (a copy in the temp folder would return at once)."""
    return [str(install_dir / "uninstall.exe"), "/S", f"_?={install_dir}"]


def command_line(argv: Sequence[str]) -> str:
    """The Windows command line of argv. NSIS reads `_?=<dir>` verbatim to the end of the line, so that argument is never quoted."""
    return " ".join(arg if arg.startswith("_?=") else subprocess.list2cmdline([arg]) for arg in argv)


def locations(environ: Mapping[str, str]) -> Locations:
    """Where the installer puts things for the current user, from the user's own folder variables."""
    try:
        local, roaming, profile = Path(environ["LOCALAPPDATA"]), Path(environ["APPDATA"]), Path(environ["USERPROFILE"])
    except KeyError as error:
        raise CheckFailed("environment", f"the variable {error.args[0]} is not set") from error
    return Locations(
        install_dir=local / "Programs" / APP_NAME,
        start_menu=roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{APP_NAME}.lnk",
        desktop=profile / "Desktop" / f"{APP_NAME}.lnk",
        settings=roaming / "KiCadExtLibManager",
        backups=local / "KiCadExtLibManager",
    )


def app_files(install_dir: Path) -> list[Path]:
    """What an installed Nuitka folder must hold: the exe, the Python DLL and the PySide6 folder (no bundle subfolder)."""
    return [install_dir / APP_EXE, install_dir / PYTHON_DLL, install_dir / QT_FOLDER]


def _load_build_installer():
    """scripts/build_installer.py, loaded by path and not registered as a module (a test may have loaded its own copy)."""
    spec = importlib.util.spec_from_file_location("_check_installer_build_installer", REPO_ROOT / "scripts" / "build_installer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mutex_name(root: Path) -> str:
    """MUTEX_NAME of kicad_lib_manager/running_marker.py, read with ast (the package is not imported)."""
    tree = ast.parse((root / "kicad_lib_manager" / "running_marker.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "MUTEX_NAME" for t in node.targets):
            return ast.literal_eval(node.value)
    raise CheckFailed("running app", "kicad_lib_manager/running_marker.py has no MUTEX_NAME")


def older_build(app_dir: Path, work: Path, version: str, makensis: Path, *, root: Path = REPO_ROOT) -> list[str]:
    """Prepare an installer of an older version and return the makensis command that compiles it (run it in packaging/).

    The compiled app folder is copied to <work>/older-app with one extra file, old-build-only.txt, and its own
    uninstall list is written; the older installer's uninstaller will therefore remove that file, and a newer
    installer can prove that it lets the old uninstaller run first.
    """
    older = older_version(version)
    copy = work / "older-app"
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(app_dir, copy)
    (copy / EXTRA_OLD_FILE).write_text("only in the older build\n", encoding="utf-8")
    uninstall_list = work / "older-uninstall.nsh"
    uninstall_list.write_bytes(_load_build_installer().uninstall_list_text(copy).encode("utf-8"))
    return [str(makensis), "/V2", f"/DAPPVERSION={older}", f"/DDISTDIR={copy}", f"/DOUTDIR={work}",
            f"/DUNINSTALL_LIST={uninstall_list}", str(root / "packaging" / "installer.nsi")]


# ---- the effects: every one goes through this class, so a test can replace it ----

def default_runner(argv: Sequence[str], *, cwd: Path | None = None, timeout: float | None = None):
    """Run a command line (stdin closed) and return the CompletedProcess; a timeout is exit code 124."""
    try:
        return subprocess.run(command_line(argv), cwd=cwd, timeout=timeout, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", check=False, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(argv), 124, "", f"timed out after {timeout} s")


class System:
    """The real effects: processes, the current user's registry and a named mutex (winreg and ctypes only here)."""

    def __init__(self, runner: Callable | None = None, which: Callable[[str], str | None] | None = None):
        self._runner = runner or default_runner
        self._which = which or shutil.which

    def run(self, argv: Sequence[str], *, cwd: Path | None = None, timeout: float | None = None):
        return self._runner(list(argv), cwd=cwd, timeout=timeout)

    def which(self, name: str) -> str | None:
        return self._which(name)

    def reg_value(self, subkey: str, name: str):
        """A value of HKEY_CURRENT_USER\\<subkey>, or None when the key or the value is not there."""
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as key:
                return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None

    def reg_key_exists(self, subkey: str) -> bool:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey):
                return True
        except FileNotFoundError:
            return False

    @contextlib.contextmanager
    def hold_mutex(self, name: str):
        """Own the named mutex while the block runs, as the running app does."""
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.CreateMutexW(None, False, name)
        if not handle:
            raise CheckFailed("running app", f"could not create the mutex {name}")
        try:
            yield
        finally:
            kernel32.CloseHandle(handle)


class Context(NamedTuple):
    system: object
    loc: Locations
    installer: Path
    app_dir: Path
    version: str
    work: Path
    root: Path
    environ: Mapping[str, str]


def _tail(result) -> str:
    for text in (getattr(result, "stderr", "") or "", getattr(result, "stdout", "") or ""):
        lines = [line.strip() for line in str(text).splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return "no output"


def _require(condition: bool, name: str, detail: str) -> None:
    if not condition:
        raise CheckFailed(name, detail)


# ---- steps shared by the checks ----

def _run_ok(ctx: Context, name: str, argv: Sequence[str], what: str, *, cwd: Path | None = None, timeout: float = INSTALL_TIMEOUT) -> None:
    result = ctx.system.run(argv, cwd=cwd, timeout=timeout)
    _require(result.returncode == 0, name, f"{what} exited with code {result.returncode}: {_tail(result)}")


def _install(ctx: Context, name: str, installer: Path | None = None) -> None:
    _run_ok(ctx, name, install_command(installer or ctx.installer), "the installer")


def _uninstall(ctx: Context, name: str) -> None:
    _require((ctx.loc.install_dir / "uninstall.exe").is_file(), name, f"{ctx.loc.install_dir / 'uninstall.exe'} does not exist")
    _run_ok(ctx, name, uninstall_command(ctx.loc.install_dir), "the uninstaller")


def _remove_leftovers(ctx: Context) -> None:
    """After an uninstall: the uninstaller that ran in place, the user's note and the install folder when it is empty."""
    for leftover in ("uninstall.exe", USER_NOTE, EXTRA_OLD_FILE):
        (ctx.loc.install_dir / leftover).unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        ctx.loc.install_dir.rmdir()


def _selftest(ctx: Context, name: str, *extra: str) -> None:
    """The installed exe's own selftest: exit 0 and a report that starts `selftest passed:`."""
    report = ctx.work / "selftest-report.txt"
    report.unlink(missing_ok=True)
    result = ctx.system.run([str(ctx.loc.install_dir / APP_EXE), "--selftest", "--selftest-report", str(report), *extra], timeout=SELFTEST_TIMEOUT)
    try:
        lines = [line.strip() for line in report.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    except OSError:
        lines = []
    line = lines[0] if lines else _tail(result)
    _require(result.returncode == 0 and line.startswith("selftest passed:"), name, f"the installed selftest failed: {line}")


def _check_installed_files(ctx: Context, name: str) -> None:
    loc = ctx.loc
    for path in app_files(loc.install_dir):
        _require(path.exists(), name, f"{path} is missing after the install")
    _require(not (loc.install_dir / OLD_BUNDLE_FOLDER).exists(), name, f"{loc.install_dir / OLD_BUNDLE_FOLDER} exists: the app folder must be flat")
    _require((loc.install_dir / "uninstall.exe").is_file(), name, "uninstall.exe is missing after the install")


def _check_keys(ctx: Context, name: str, version: str) -> None:
    system, loc = ctx.system, ctx.loc
    got = system.reg_value(APP_KEY, "Version")
    _require(got == version, name, f"{APP_KEY} Version is {got!r}, expected {version!r}")
    got = system.reg_value(APP_KEY, "InstallDir")
    _require(got is not None and Path(str(got)) == loc.install_dir, name, f"{APP_KEY} InstallDir is {got!r}, expected {str(loc.install_dir)!r}")
    for value in UNINSTALL_VALUES:
        _require(bool(system.reg_value(UNINSTALL_KEY, value)), name, f"the uninstall key has no value {value}")
    shown = system.reg_value(UNINSTALL_KEY, "DisplayName")
    _require(shown == APP_NAME, name, f"DisplayName is {shown!r}, expected {APP_NAME!r}")
    shown = system.reg_value(UNINSTALL_KEY, "DisplayVersion")
    _require(shown == version, name, f"DisplayVersion is {shown!r}, expected {version!r}")


def _refusal_code(ctx: Context, name: str, argv: Sequence[str], expected: int, what: str) -> None:
    result = ctx.system.run(argv, timeout=INSTALL_TIMEOUT)
    code = result.returncode
    print(f"check_installer: info: {what} refused with exit code {code} (expected {expected})")
    _require(code != 0, name, f"{what} exited with code 0 but must refuse (expected {expected})")
    _require(code == expected, name, f"{what} exited with code {code}, expected {expected}")


# ---- the checks ----

def check_fresh_install(ctx: Context) -> None:
    name = "fresh install"
    system, loc = ctx.system, ctx.loc
    _install(ctx, name)
    _check_installed_files(ctx, name)
    _check_keys(ctx, name, ctx.version)
    _require(loc.start_menu.is_file(), name, f"the Start menu shortcut {loc.start_menu} is missing")
    _require(not loc.desktop.exists(), name, f"a desktop shortcut {loc.desktop} exists after a silent install")
    git = system.reg_value(APP_KEY, "GitAtInstall")
    _require(git is not None and git != "not found", name, f"GitAtInstall is {git!r}: the runner has Git, so the installer must have found it")


def check_installed_selftest(ctx: Context) -> None:
    _selftest(ctx, "installed selftest")


def check_repair(ctx: Context) -> None:
    name = "repair"
    note = ctx.loc.install_dir / USER_NOTE
    note.write_text("kept\n", encoding="utf-8")
    _install(ctx, name)
    _check_keys(ctx, name, ctx.version)
    _check_installed_files(ctx, name)
    _require(note.is_file(), name, "the user's file in the install folder was removed by the repair")
    _selftest(ctx, name)


def check_running_app(ctx: Context) -> None:
    name = "running app"
    loc, system = ctx.loc, ctx.system
    exe = loc.install_dir / APP_EXE
    before = exe.stat().st_mtime_ns
    with system.hold_mutex(mutex_name(ctx.root)):
        _refusal_code(ctx, name, install_command(ctx.installer), EXIT_RUNNING, "the installer")
        _refusal_code(ctx, name, uninstall_command(loc.install_dir), EXIT_RUNNING, "the uninstaller")
    _require(exe.exists() and exe.stat().st_mtime_ns == before, name, "the app's exe changed or vanished while the app was running")
    _check_keys(ctx, name, ctx.version)
    _check_installed_files(ctx, name)


def _build_older_installer(ctx: Context) -> Path:
    """Compile the older installer once per run (kept in the work folder) and return its path."""
    name = "older installer"
    older = older_version(ctx.version)
    target = ctx.work / INSTALLER_NAME.format(version=older)
    if target.is_file():
        return target
    build = _load_build_installer()
    makensis = build.find_makensis(ctx.environ, ctx.system.which)
    _require(makensis is not None, name, "makensis was not found (the workflow installs NSIS before this check)")
    argv = older_build(ctx.app_dir, ctx.work, ctx.version, makensis, root=ctx.root)
    _run_ok(ctx, name, argv, "makensis", cwd=ctx.root / "packaging", timeout=MAKENSIS_TIMEOUT)
    _require(target.is_file(), name, f"makensis did not write {target.name}")
    return target


def check_downgrade_refused(ctx: Context) -> None:
    name = "downgrade refused"
    older_installer = _build_older_installer(ctx)
    _refusal_code(ctx, name, install_command(older_installer), EXIT_DOWNGRADE, "the older installer")
    _check_keys(ctx, name, ctx.version)


def check_upgrade_over_older_build(ctx: Context) -> None:
    name = "upgrade over an older build"
    loc = ctx.loc
    older = older_version(ctx.version)
    older_installer = _build_older_installer(ctx)
    _uninstall(ctx, name)
    _remove_leftovers(ctx)
    _install(ctx, name, older_installer)
    _check_keys(ctx, name, older)
    _require((loc.install_dir / EXTRA_OLD_FILE).is_file(), name, f"the older build did not install {EXTRA_OLD_FILE}")
    note, marker = loc.install_dir / USER_NOTE, loc.settings / MARKER
    note.write_text("kept\n", encoding="utf-8")
    loc.settings.mkdir(parents=True, exist_ok=True)
    marker.write_text("kept\n", encoding="utf-8")
    loc.desktop.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(loc.start_menu, loc.desktop)
    _install(ctx, name)
    _check_keys(ctx, name, ctx.version)
    _check_installed_files(ctx, name)
    _require(not (loc.install_dir / EXTRA_OLD_FILE).exists(), name, f"{EXTRA_OLD_FILE} of the older build is still there: the old uninstaller did not run first")
    _require(note.is_file(), name, "the user's file in the install folder was removed by the upgrade")
    _require(marker.is_file(), name, "the settings marker was removed by the upgrade")
    _require(loc.desktop.is_file(), name, "the desktop shortcut was not made again by the upgrade")
    _require(loc.start_menu.is_file(), name, "the Start menu shortcut is missing after the upgrade")
    _selftest(ctx, name)


def check_uninstall_keeps_settings(ctx: Context) -> None:
    name = "uninstall keeps settings"
    loc, system = ctx.loc, ctx.system
    settings_marker, backups_marker, note = loc.settings / MARKER, loc.backups / MARKER, loc.install_dir / USER_NOTE
    for path in (settings_marker, backups_marker, note):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("kept\n", encoding="utf-8")
    _uninstall(ctx, name)
    for path in app_files(loc.install_dir):
        _require(not path.exists(), name, f"{path} is still there after the uninstall")
    _require(not loc.start_menu.exists(), name, "the Start menu shortcut is still there after the uninstall")
    _require(not loc.desktop.exists(), name, "the desktop shortcut is still there after the uninstall")
    _require(not system.reg_key_exists(APP_KEY), name, f"the key {APP_KEY} is still there after the uninstall")
    _require(not system.reg_key_exists(UNINSTALL_KEY), name, "the uninstall key is still there after the uninstall")
    _require(note.is_file() and loc.install_dir.is_dir(), name, "the user's file or the install folder was removed")
    _require(settings_marker.is_file(), name, "the settings marker was removed by a silent uninstall")
    _require(backups_marker.is_file(), name, "the backups marker was removed by a silent uninstall")
    _remove_leftovers(ctx)
    settings_marker.unlink(missing_ok=True)
    backups_marker.unlink(missing_ok=True)
    for folder in (loc.settings, loc.backups):
        with contextlib.suppress(OSError):
            folder.rmdir()  # only when this check made it and nothing else is in it


def check_git_hidden_install(ctx: Context) -> None:
    name = "fresh install without Git"
    _install(ctx, name)
    _check_installed_files(ctx, name)
    _check_keys(ctx, name, ctx.version)
    got = ctx.system.reg_value(APP_KEY, "GitAtInstall")
    _require(got == "not found", name, f"GitAtInstall is {got!r}, expected 'not found'")


def check_git_hidden_selftest(ctx: Context) -> None:
    _selftest(ctx, "installed selftest without Git", "--selftest-expect-no-git")


def check_git_hidden_uninstall(ctx: Context) -> None:
    name = "uninstall without Git"
    _uninstall(ctx, name)
    for path in app_files(ctx.loc.install_dir):
        _require(not path.exists(), name, f"{path} is still there after the uninstall")
    _remove_leftovers(ctx)


NORMAL_CHECKS: tuple[tuple[str, Callable[[Context], None]], ...] = (
    ("fresh install", check_fresh_install),
    ("installed selftest", check_installed_selftest),
    ("repair", check_repair),
    ("running app", check_running_app),
    ("downgrade refused", check_downgrade_refused),
    ("upgrade over an older build", check_upgrade_over_older_build),
    ("uninstall keeps settings", check_uninstall_keeps_settings),
)
GIT_HIDDEN_CHECKS: tuple[tuple[str, Callable[[Context], None]], ...] = (
    ("fresh install without Git", check_git_hidden_install),
    ("installed selftest without Git", check_git_hidden_selftest),
    ("uninstall without Git", check_git_hidden_uninstall),
)


def start_clean(ctx: Context) -> None:
    """Start from no installed app: an install of an earlier step or run is uninstalled with its own uninstaller."""
    name = "clean start"
    recorded = ctx.system.reg_value(APP_KEY, "InstallDir")
    if ctx.system.reg_value(APP_KEY, "Version") is not None or ctx.system.reg_key_exists(APP_KEY):
        folder = Path(str(recorded)) if recorded else ctx.loc.install_dir
        _require((folder / "uninstall.exe").is_file(), name, f"{APP_KEY} exists but {folder / 'uninstall.exe'} does not")
        _run_ok(ctx, name, uninstall_command(folder), "the uninstaller")
        _require(not ctx.system.reg_key_exists(APP_KEY), name, f"{APP_KEY} is still there after the uninstall")
    _remove_leftovers(ctx)


def main(argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None, platform: str | None = None,
         runner: Callable | None = None, which: Callable[[str], str | None] | None = None,
         system: object | None = None, root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(prog="check_installer.py", description="Check the installer on the GitHub Actions Windows runner.")
    parser.add_argument(
        "--git-hidden", action="store_true",
        help="run the Git-missing checks only: Git must already be hidden (the workflow does that)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else 2
    environ = os.environ if environ is None else environ
    reason = refusal(environ, sys.platform if platform is None else platform)
    if reason is not None:
        print(f"check_installer: {reason}", file=sys.stderr)
        return 2
    system = system or System(runner, which)
    try:
        if args.git_hidden:
            found = system.which("git")
            program_files = environ.get("ProgramFiles")
            git_cmd = Path(program_files) / "Git" / "cmd" / "git.exe" if program_files else None
            if found or (git_cmd is not None and git_cmd.exists()):
                print(f"check_installer: --git-hidden needs Git to be gone, but it is found at {found or git_cmd}", file=sys.stderr)
                return 2
        try:
            version = _load_build_installer().read_version(root)
        except Exception as error:  # the version file is not there or not readable: nothing to check yet
            print(f"check_installer: cannot read the version of the app in {root}: {error}", file=sys.stderr)
            return 2
        installer = root / "dist" / INSTALLER_NAME.format(version=version)
        app_dir = root / "dist" / APP_FOLDER
        for needed in (installer, app_dir / APP_EXE):
            if not needed.is_file():
                print(f"check_installer: {needed.name} was not found in {needed.parent}; run scripts/build_installer.py first", file=sys.stderr)
                return 2
        with tempfile.TemporaryDirectory(prefix="check-installer-") as work:
            ctx = Context(system, locations(environ), installer, app_dir, version, Path(work), root, environ)
            start_clean(ctx)
            for name, check in (GIT_HIDDEN_CHECKS if args.git_hidden else NORMAL_CHECKS):
                check(ctx)
                print(f"check_installer: ok: {name}")
    except CheckFailed as failure:
        print(f"check_installer: failed: {failure.name}: {failure.detail}", file=sys.stderr)
        return 1
    except Exception as error:  # a crash is a failed check, not a traceback that hides the step
        print(f"check_installer: failed: crash: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
