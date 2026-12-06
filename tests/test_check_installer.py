"""Tests for scripts/check_installer.py, the CI-only installer check (Phase 21, PKG-02, PKG-03, PKG-05).

No test runs an installer, makensis, the registry or ctypes: every effect goes through an injected system.
The script is loaded by path, and every call passes its own environ and platform, because the CI runner that
runs this test itself sets GITHUB_ACTIONS.
"""

import ast
import importlib.util
import re
import shutil
import sys
from pathlib import Path

import pytest

from runfixtures import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "check_installer.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("check_installer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_installer"] = module
    spec.loader.exec_module(module)
    return module


ci = _load_script()
VERSION = "3.0.0"
INSTALLER = f"KiCad-Library-Manager-{VERSION}-setup.exe"
CI_ENV = {"GITHUB_ACTIONS": "true", "RUNNER_OS": "Windows"}


def boom(*args, **kwargs):
    raise AssertionError("an effect was started")


class BoomSystem:
    """A system whose every method fails the test: the refusal tests prove that nothing is started."""

    def __getattr__(self, name):
        return boom


def _tree(path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return path


def make_root(tmp_path: Path, *, built: bool = True) -> Path:
    """A fake repository: version file, mutex name, installer.nsi and (built) a dist folder with the installer and the app folder."""
    root = tmp_path / "repo"
    _tree(root, {
        "kicad_lib_manager/_version.py": f'__version__ = "{VERSION}"\n',
        "kicad_lib_manager/running_marker.py": 'MUTEX_NAME = "Local\\\\KiCadLibraryManager.Running"\n',
        "packaging/installer.nsi": "; nsi\n",
    })
    if built:
        _tree(root / "dist", {INSTALLER: "installer", "KiCadLibraryManager/KiCadLibraryManager.exe": "exe",
                              "KiCadLibraryManager/python314.dll": "dll", "KiCadLibraryManager/PySide6/Qt6Core.dll": "qt",
                              "KiCadLibraryManager/kicad_lib_manager/resources/app_icon.ico": "ico"})
    return root


def make_environ(tmp_path: Path) -> dict[str, str]:
    for name in ("local", "roaming", "profile"):
        (tmp_path / name).mkdir(exist_ok=True)
    return {**CI_ENV, "LOCALAPPDATA": str(tmp_path / "local"), "APPDATA": str(tmp_path / "roaming"), "USERPROFILE": str(tmp_path / "profile")}


# ---- the guard ----

def test_refuses_outside_github_actions(tmp_path, capsys):
    status = ci.main([], environ={}, platform="win32", system=BoomSystem(), runner=boom, root=make_root(tmp_path))
    assert status == 2
    err = capsys.readouterr().err
    lines = [line for line in err.splitlines() if line.strip()]
    assert len(lines) == 1 and lines[0].startswith("check_installer: "), err
    assert "installs and uninstalls" in lines[0] and "GitHub Actions Windows runner" in lines[0]


@pytest.mark.parametrize("environ, platform", [
    ({"GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux"}, "win32"),
    ({"GITHUB_ACTIONS": "true", "RUNNER_OS": "Windows"}, "linux"),
    ({"GITHUB_ACTIONS": "true"}, "win32"),
    ({"RUNNER_OS": "Windows"}, "win32"),
    ({"GITHUB_ACTIONS": "false", "RUNNER_OS": "Windows"}, "win32"),
])
def test_refuses_on_a_non_windows_runner(tmp_path, capsys, environ, platform):
    status = ci.main([], environ=environ, platform=platform, system=BoomSystem(), runner=boom, root=make_root(tmp_path))
    assert status == 2
    assert capsys.readouterr().err.startswith("check_installer: ")


def test_refuses_without_the_built_installer(tmp_path, capsys):
    root = make_root(tmp_path, built=False)
    (root / "dist").mkdir()
    status = ci.main([], environ=make_environ(tmp_path), platform="win32", system=BoomSystem(), root=root)
    assert status == 2
    err = capsys.readouterr().err
    assert INSTALLER in err and err.startswith("check_installer: ")


def test_git_hidden_refuses_while_git_is_found(tmp_path, capsys):
    system = ci.System(runner=boom, which=lambda name: "C:/tools/git.exe")
    status = ci.main(["--git-hidden"], environ=make_environ(tmp_path), platform="win32", system=system, root=make_root(tmp_path))
    assert status == 2
    assert "C:/tools/git.exe" in capsys.readouterr().err


def test_git_hidden_refuses_while_program_files_git_exists(tmp_path, capsys):
    environ = make_environ(tmp_path)
    git = tmp_path / "pf" / "Git" / "cmd" / "git.exe"
    git.parent.mkdir(parents=True)
    git.write_text("git", encoding="utf-8")
    environ["ProgramFiles"] = str(tmp_path / "pf")
    system = ci.System(runner=boom, which=lambda name: None)
    status = ci.main(["--git-hidden"], environ=environ, platform="win32", system=system, root=make_root(tmp_path))
    assert status == 2
    assert str(git) in capsys.readouterr().err


# ---- the pure helpers ----

@pytest.mark.parametrize("version", ["3.0.0", "3.10.2", "10.0.0", "0.1.1", "0.0.2"])
def test_older_version_is_older(version):
    older = ci.older_version(version)
    assert re.fullmatch(r"\d+\.\d+\.\d+", older)
    assert tuple(map(int, older.split("."))) < tuple(map(int, version.split(".")))


def test_older_version_of_the_oldest_is_refused():
    with pytest.raises(ValueError):
        ci.older_version("0.0.1")


def test_install_and_uninstall_commands(tmp_path):
    assert ci.install_command(tmp_path / INSTALLER) == [str(tmp_path / INSTALLER), "/S"]
    assert ci.uninstall_command(tmp_path / "app") == [str(tmp_path / "app" / "uninstall.exe"), "/S", f"_?={tmp_path / 'app'}"]


def test_the_uninstall_directory_is_never_quoted(tmp_path):
    install = tmp_path / "a folder with spaces" / "KiCad Library Manager"
    line = ci.command_line(ci.uninstall_command(install))
    assert line.endswith(f" /S _?={install}")
    assert '"_?=' not in line and line.startswith('"')  # the program path has a space and is quoted; the directory is not


def test_expected_locations(tmp_path):
    environ = make_environ(tmp_path)
    loc = ci.locations(environ)
    assert loc.install_dir == tmp_path / "local" / "Programs" / "KiCad Library Manager"
    assert loc.start_menu == tmp_path / "roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "KiCad Library Manager.lnk"
    assert loc.desktop == tmp_path / "profile" / "Desktop" / "KiCad Library Manager.lnk"
    assert loc.settings == tmp_path / "roaming" / "KiCadExtLibManager"
    assert loc.backups == tmp_path / "local" / "KiCadExtLibManager"


def test_app_files_are_the_flat_folder(tmp_path):
    files = ci.app_files(tmp_path)
    assert [p.name for p in files] == ["KiCadLibraryManager.exe", "python314.dll", "PySide6"]
    assert all(p.parent == tmp_path for p in files)
    assert not any(p.name == "_internal" for p in files)


def test_older_build_folder_has_one_extra_file(tmp_path):
    app = _tree(tmp_path / "app", {"KiCadLibraryManager.exe": "exe", "PySide6/a.dll": "a"})
    work = tmp_path / "work"
    work.mkdir()
    makensis = tmp_path / "makensis.exe"
    argv = ci.older_build(app, work, VERSION, makensis)
    older = ci.older_version(VERSION)
    copy = work / "older-app"
    assert sorted(p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file()) == ["KiCadLibraryManager.exe", "PySide6/a.dll", "old-build-only.txt"]
    assert not (app / "old-build-only.txt").exists()
    listing = (work / "older-uninstall.nsh").read_text(encoding="utf-8")
    assert 'Delete "$INSTDIR\\old-build-only.txt"' in listing and 'Delete "$INSTDIR\\PySide6\\a.dll"' in listing
    assert argv == [str(makensis), "/V2", f"/DAPPVERSION={older}", f"/DDISTDIR={copy}", f"/DOUTDIR={work}",
                    f"/DUNINSTALL_LIST={work / 'older-uninstall.nsh'}", str(REPO_ROOT / "packaging" / "installer.nsi")]


def test_mutex_name_is_the_one_of_the_app():
    assert ci.mutex_name(REPO_ROOT) == "Local\\KiCadLibraryManager.Running"


def test_script_imports_winreg_and_ctypes_lazily():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    top = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            top.add(node.module.split(".")[0])
    assert top <= set(sys.stdlib_module_names)
    assert not top & {"winreg", "ctypes"}
    inner = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert {"winreg", "ctypes"} <= inner


# ---- the whole run against a model of the installer ----

class FakeSystem:
    """A model of what the NSIS installer and uninstaller do for the current user: files, keys, shortcuts and exit codes."""

    def __init__(self, environ, root, *, git_found=True):
        self.loc = ci.locations(environ)
        self.root = root
        self.git_found = git_found
        self.mutex = False
        self.registry: dict[tuple[str, str], object] = {}
        self.installers: dict[str, tuple[str, Path]] = {INSTALLER: (VERSION, root / "dist" / "KiCadLibraryManager")}
        self.manifest: list[str] = []
        self.calls: list[str] = []
        self.old_uninstaller_forgets = False
        self.codes: dict[str, int] = {}

    # the system seam used by the script
    def which(self, name):
        if name == "makensis":
            return "C:/nsis/makensis.exe"
        return "C:/Git/cmd/git.exe" if self.git_found and name == "git" else None

    def reg_value(self, subkey, name):
        return self.registry.get((subkey, name))

    def reg_key_exists(self, subkey):
        return any(key == subkey for key, _name in self.registry)

    def hold_mutex(self, name):
        system = self

        class Held:
            def __enter__(self):
                system.mutex = True

            def __exit__(self, *exc):
                system.mutex = False

        assert name == "Local\\KiCadLibraryManager.Running"
        return Held()

    def run(self, argv, *, cwd=None, timeout=None):
        argv = [str(a) for a in argv]
        first = Path(argv[0])
        self.calls.append(first.name)
        if first.name == "uninstall.exe":
            return self._result(self._uninstall())
        if first.name == "KiCadLibraryManager.exe":
            return self._selftest(argv)
        if first.name in self.installers:
            return self._result(self._install(*self.installers[first.name]))
        if first.name == "makensis.exe":
            return self._makensis(argv)
        raise AssertionError(f"unexpected command {argv}")

    @staticmethod
    def _result(code, text=""):
        from types import SimpleNamespace

        return SimpleNamespace(returncode=code, stdout=text, stderr="")

    def _selftest(self, argv):
        report = Path(argv[argv.index("--selftest-report") + 1])
        no_git = "--selftest-expect-no-git" in argv
        ok = (no_git == (not self.git_found)) and (self.loc.install_dir / "KiCadLibraryManager.exe").exists()
        report.write_text("selftest passed: 11 checks\n" if ok else "selftest FAILED: git: wrong\n", encoding="utf-8")
        return self._result(0 if ok else 1)

    def _makensis(self, argv):
        define = {a.split("=", 1)[0]: a.split("=", 1)[1] for a in argv if a.startswith("/D")}
        out = Path(define["/DOUTDIR"])
        name = f"KiCad-Library-Manager-{define['/DAPPVERSION']}-setup.exe"
        (out / name).write_text("older installer", encoding="utf-8")
        self.installers[name] = (define["/DAPPVERSION"], Path(define["/DDISTDIR"]))
        return self._result(0)

    def _install(self, version, source):
        loc = self.loc
        if self.mutex:
            return 5
        installed = self.registry.get((ci.APP_KEY, "Version"))
        if installed is not None and tuple(map(int, str(installed).split("."))) > tuple(map(int, version.split("."))):
            return 4
        keep_desktop = loc.desktop.exists()
        if (loc.install_dir / "uninstall.exe").exists():
            self._uninstall()
            (loc.install_dir / "uninstall.exe").unlink(missing_ok=True)
        files = sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())
        for rel in files:
            target = loc.install_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, target)
        (loc.install_dir / "uninstall.exe").write_text("uninstaller", encoding="utf-8")
        self.manifest = files
        loc.start_menu.parent.mkdir(parents=True, exist_ok=True)
        loc.start_menu.write_text("lnk", encoding="utf-8")
        if keep_desktop:
            loc.desktop.parent.mkdir(parents=True, exist_ok=True)
            loc.desktop.write_text("lnk", encoding="utf-8")
        self.registry[(ci.APP_KEY, "InstallDir")] = str(loc.install_dir)
        self.registry[(ci.APP_KEY, "GitAtInstall")] = "C:/Git/cmd/git.exe" if self.git_found else "not found"
        for value in ci.UNINSTALL_VALUES:
            self.registry[(ci.UNINSTALL_KEY, value)] = f"value of {value}"
        self.registry[(ci.UNINSTALL_KEY, "DisplayName")] = ci.APP_NAME
        self.registry[(ci.UNINSTALL_KEY, "DisplayVersion")] = version
        self.registry[(ci.APP_KEY, "Version")] = version
        return 0

    def _uninstall(self):
        loc = self.loc
        if self.mutex:
            return 5
        for rel in self.manifest:
            if self.old_uninstaller_forgets and rel == ci.EXTRA_OLD_FILE:
                continue
            (loc.install_dir / rel).unlink(missing_ok=True)
        for folder in sorted((p for p in loc.install_dir.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
            try:
                folder.rmdir()
            except OSError:
                pass
        loc.start_menu.unlink(missing_ok=True)
        loc.desktop.unlink(missing_ok=True)
        for key in [k for k in self.registry if k[0] in (ci.APP_KEY, ci.UNINSTALL_KEY)]:
            del self.registry[key]
        return 0


def run_main(tmp_path, *extra, git_found=True, **system_options):
    environ = make_environ(tmp_path)
    root = make_root(tmp_path)
    system = FakeSystem(environ, root, git_found=git_found)
    for name, value in system_options.items():
        setattr(system, name, value)
    status = ci.main(list(extra), environ=environ, platform="win32", system=system, root=root)
    return status, system


def test_a_normal_run_passes_every_check(tmp_path, capsys):
    status, system = run_main(tmp_path)
    captured = capsys.readouterr()
    assert status == 0, captured.err
    oks = re.findall(r"check_installer: ok: (.+)", captured.out)
    assert oks == [name for name, _check in ci.NORMAL_CHECKS]
    # the refusals are recorded with their codes
    assert "the installer refused with exit code 5" in captured.out
    assert "the uninstaller refused with exit code 5" in captured.out
    assert "the older installer refused with exit code 4" in captured.out
    # nothing is left behind: no shortcut, no key, no marker
    assert not system.registry and not system.loc.start_menu.exists() and not system.loc.desktop.exists()
    assert not (system.loc.settings / ci.MARKER).exists() and not (system.loc.backups / ci.MARKER).exists()


def test_an_old_uninstaller_that_forgets_its_file_fails_the_upgrade(tmp_path, capsys):
    status, _system = run_main(tmp_path, old_uninstaller_forgets=True)
    assert status == 1
    err = capsys.readouterr().err
    assert err.startswith("check_installer: failed: upgrade over an older build: ") and ci.EXTRA_OLD_FILE in err


def test_another_refusal_code_fails_with_both_numbers(tmp_path, capsys):
    class WrongCode(FakeSystem):
        def _install(self, version, source):
            return 7 if self.mutex else super()._install(version, source)

    environ, root = make_environ(tmp_path), make_root(tmp_path)
    status = ci.main([], environ=environ, platform="win32", system=WrongCode(environ, root), root=root)
    assert status == 1
    err = capsys.readouterr().err
    assert "running app" in err and "code 7, expected 5" in err


def test_a_flat_folder_check_fails_when_the_bundle_folder_is_there(tmp_path, capsys):
    class WithBundle(FakeSystem):
        def _install(self, version, source):
            code = super()._install(version, source)
            (self.loc.install_dir / "_internal").mkdir(exist_ok=True)
            return code

    environ, root = make_environ(tmp_path), make_root(tmp_path)
    status = ci.main([], environ=environ, platform="win32", system=WithBundle(environ, root), root=root)
    assert status == 1
    assert "_internal" in capsys.readouterr().err


def test_an_existing_install_is_uninstalled_first(tmp_path, capsys):
    environ, root = make_environ(tmp_path), make_root(tmp_path)
    system = FakeSystem(environ, root)
    assert system.run([str(root / "dist" / INSTALLER), "/S"]).returncode == 0
    system.calls.clear()
    assert ci.main([], environ=environ, platform="win32", system=system, root=root) == 0
    assert system.calls[0] == "uninstall.exe"
    capsys.readouterr()


def test_the_git_hidden_run_checks_the_not_found_path(tmp_path, capsys):
    status, system = run_main(tmp_path, "--git-hidden", git_found=False)
    captured = capsys.readouterr()
    assert status == 0, captured.err
    assert re.findall(r"check_installer: ok: (.+)", captured.out) == [name for name, _check in ci.GIT_HIDDEN_CHECKS]
    assert "makensis.exe" not in system.calls  # no older installer is needed without Git


def test_the_git_hidden_run_fails_when_the_installer_found_git(tmp_path, capsys):
    class FindsGit(FakeSystem):
        def _install(self, version, source):
            code = super()._install(version, source)
            self.registry[(ci.APP_KEY, "GitAtInstall")] = "PATH"
            return code

    environ, root = make_environ(tmp_path), make_root(tmp_path)
    system = FindsGit(environ, root, git_found=False)
    status = ci.main(["--git-hidden"], environ=environ, platform="win32", system=system, root=root)
    assert status == 1
    assert "GitAtInstall" in capsys.readouterr().err
