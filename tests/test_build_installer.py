"""Tests for scripts/build_installer.py, the one local build command (Phase 21, PKG-01 and the build half of PKG-07).

No test starts a real venv, pip, git, Nuitka or makensis: a fake runner answers every command and records it.
"""

import ast
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from runfixtures import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "build_installer.py"


def _load_script():
    """Load the script by path: a `scripts` package on sys.path could be shadowed by an installed one."""
    spec = importlib.util.spec_from_file_location("build_installer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_installer"] = module
    spec.loader.exec_module(module)
    return module


build = _load_script()

PINS = """# the pinned build environment
PySide6-Essentials==6.12.0
shiboken6==6.12.0
pyinstaller==6.22.3
pyinstaller-hooks-contrib==2026.10
altgraph==0.17.5
pefile==2024.8.26
pywin32-ctypes==0.2.3
packaging==26.4
setuptools==84.2.1
"""
OPTIONS = """# Nuitka options of KiCad Library Manager, one per line (read by scripts/build_installer.py).
# Paths are relative to the repository root, the folder the build script runs Nuitka in.
--mode=standalone
--enable-plugin=pyside6
--windows-console-mode=disable
--windows-icon-from-ico=kicad_lib_manager/resources/app_icon.ico
--include-package=kicad_lib_manager
--include-data-dir=kicad_lib_manager/resources=kicad_lib_manager/resources
--include-data-files=LICENSE=kicad_lib_manager/resources/notices/LICENSE
--output-dir=build/nuitka
--output-folder-name=KiCadLibraryManager
--output-filename=KiCadLibraryManager.exe
--msvc=14.3
--company-name=sylvanoMTL
--product-name=KiCad Library Manager
--file-description=KiCad Library Manager
--copyright=MIT licence; see Help > About > Licences
--update-check=never
--report=build/nuitka-report.xml
"""
INSTALLER = "KiCad-Library-Manager-3.0.0-setup.exe"
FAKE_HASH = "ab" * 32


def ok(stdout="", stderr="", code=0):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


def pin_list(text=PINS):
    """The `pip list --format=json` answer that matches a pins file."""
    rows = []
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, version = line.split("==")
            rows.append({"name": name.replace("-", "_"), "version": version})
    return rows


class FakeRunner:
    """Answers every command of the build and records it; the knobs are plain attributes."""

    def __init__(self, root: Path):
        self.root = root
        self.calls: list[tuple[str, list[str], Path | None]] = []
        self.installed = pin_list()
        self.git_code = 0
        self.nuitka_code = 0
        self.reports = ["selftest passed: 11 checks", "selftest passed: 11 checks"]
        self.selftest_code = 0
        self.makensis_code = 0
        self.partial_installer = False
        self.skip_installer = False
        self.skip_notices = False
        self.skip_exe = False
        self.build_info_at_nuitka = None
        self.env_at_nuitka = None
        self.selftest_runs = 0

    def kind(self, argv):
        if argv[0] == "git":
            return "git"
        if argv[1:3] == ["-m", "venv"]:
            return "venv"
        if argv[1:3] == ["-m", "pip"]:
            return "pip " + argv[3]
        if argv[1:3] == ["-m", "nuitka"]:
            return "nuitka"
        if Path(argv[0]).name == "KiCadLibraryManager.exe":
            return "selftest-reuse" if "--selftest-expect-reuse" in argv else "selftest"
        return "makensis"

    @property
    def kinds(self):
        return [kind for kind, _argv, _cwd in self.calls]

    def argv_of(self, kind):
        return next(argv for k, argv, _cwd in self.calls if k == kind)

    def __call__(self, argv, *, cwd=None, env=None, timeout=None):
        argv = [str(a) for a in argv]
        kind = self.kind(argv)
        self.calls.append((kind, argv, cwd))
        if kind == "venv":
            python = Path(argv[3]) / "Scripts" / "python.exe"
            python.parent.mkdir(parents=True, exist_ok=True)
            python.write_bytes(b"")
            return ok()
        if kind == "pip list":
            return ok(stdout=json.dumps(self.installed))
        if kind in ("pip install", "pip check"):
            return ok()
        if kind == "git":
            return ok(stdout="abc1234\n") if self.git_code == 0 else ok(stderr="fatal: not a git repository", code=self.git_code)
        if kind == "nuitka":
            info = self.root / "kicad_lib_manager" / "_build_info.py"
            self.build_info_at_nuitka = info.read_text(encoding="utf-8") if info.exists() else None
            self.env_at_nuitka = env
            if self.nuitka_code:
                (Path(cwd) / "nuitka-crash-report.xml").write_text("<crash/>", encoding="utf-8")
                return ok(stdout="building\nFATAL: boom", code=self.nuitka_code)
            app = self.root / "build" / "nuitka" / "KiCadLibraryManager.dist"
            app.mkdir(parents=True, exist_ok=True)
            if not self.skip_exe:
                (app / "KiCadLibraryManager.exe").write_bytes(b"MZ")
            if not self.skip_notices:
                notices = app / "kicad_lib_manager" / "resources" / "notices"
                notices.mkdir(parents=True, exist_ok=True)
                for name in build.NOTICE_FILES:
                    (notices / name).write_text("text", encoding="utf-8")
            return ok()
        if kind in ("selftest", "selftest-reuse"):
            index = self.selftest_runs
            self.selftest_runs += 1
            report = Path(argv[argv.index("--selftest-report") + 1])
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(self.reports[index] + "\n", encoding="utf-8")
            return ok(code=self.selftest_code)
        # makensis
        out = Path(next(a for a in argv if a.startswith("/DOUTDIR="))[len("/DOUTDIR="):])
        if self.partial_installer or (not self.skip_installer and self.makensis_code == 0):
            (out / INSTALLER).write_bytes(b"installer-bytes")
        return ok(stdout="done", code=self.makensis_code)


@pytest.fixture
def repo(tmp_path):
    """A fake repository root with everything the build checks."""
    root = tmp_path / "repo"
    pkg = root / "kicad_lib_manager"
    notices = pkg / "resources" / "notices"
    notices.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "_version.py").write_text('__version__ = "3.0.0"\n', encoding="utf-8")
    (pkg / "other.py").write_text("X = 1\n", encoding="utf-8")
    for name in build.NOTICE_FILES[1:]:
        (notices / name).write_text("notice text", encoding="utf-8")
    (root / "LICENSE").write_text("MIT", encoding="utf-8")
    (root / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "3.0.0"\n', encoding="utf-8")
    (root / "requirements.txt").write_text("PySide6==6.12.0\n", encoding="utf-8")
    (root / "requirements-build.txt").write_text(PINS, encoding="utf-8")
    (root / "packaging").mkdir()
    (root / "packaging" / "nuitka-options.txt").write_text(OPTIONS, encoding="utf-8")
    (root / "packaging" / "installer.nsi").write_text("; nsi\n", encoding="utf-8")
    makensis = tmp_path / "makensis.exe"
    makensis.write_bytes(b"")
    return root


@pytest.fixture
def environ(tmp_path):
    return {"MAKENSIS": str(tmp_path / "makensis.exe")}


@pytest.fixture
def fake(repo):
    return FakeRunner(repo)


def run_build(repo, fake, environ, *extra, code_hash=lambda package: FAKE_HASH):
    return build.main(list(extra), root=repo, runner=fake, environ=environ, code_hash=code_hash, python="python-for-venv")


def assert_refused(capsys, repo, code, status, *words):
    """One stderr line `build_installer: ...`, the exit code, no installer and no checksum left."""
    assert status == code
    err = capsys.readouterr().err
    lines = [line for line in err.splitlines() if line.strip()]
    assert len(lines) == 1 and lines[0].startswith("build_installer: "), err
    for word in words:
        assert word in lines[0]
    assert not (repo / "dist" / INSTALLER).exists()
    assert not (repo / "dist" / (INSTALLER + ".sha256")).exists()


# ---- the happy path ----

def test_build_runs_every_step_in_order(repo, fake, environ, capsys):
    assert run_build(repo, fake, environ) == 0
    assert fake.kinds == ["venv", "pip install", "pip check", "pip list", "git", "nuitka", "selftest", "selftest-reuse", "makensis"]
    install = fake.argv_of("pip install")
    assert "--no-deps" in install and install[-2:] == ["-r", str(repo / "requirements-build.txt")]
    assert fake.argv_of("venv")[3] == str(repo / "build-env")
    freeze = fake.argv_of("nuitka")
    assert freeze[:3] == [str(repo / "build-env" / "Scripts" / "python.exe"), "-m", "nuitka"]
    options = [line for line in OPTIONS.splitlines() if line and not line.startswith("#")]
    assert freeze[3:3 + len(options)] == options
    assert "--product-name=KiCad Library Manager" in freeze
    assert freeze[3 + len(options):] == ["--file-version=3.0.0.0", "--product-version=3.0.0.0", "kicad_lib_manager.py"]
    kind, argv, cwd = next(call for call in fake.calls if call[0] == "nuitka")
    assert Path(cwd) == repo
    assert fake.env_at_nuitka["PYTHONDONTWRITEBYTECODE"] == "1"
    assert fake.env_at_nuitka["NUITKA_CACHE_DIR"] == str(repo / "build" / "nuitka-cache")
    first = fake.argv_of("selftest")
    assert first[0] == str(repo / "dist" / "KiCadLibraryManager" / "KiCadLibraryManager.exe")
    assert "--selftest" in first
    second = fake.argv_of("selftest-reuse")
    assert second[second.index("--selftest-dir") + 1] == first[first.index("--selftest-dir") + 1]
    assert not Path(first[first.index("--selftest-dir") + 1]).exists()
    kind, argv, cwd = next(call for call in fake.calls if call[0] == "makensis")
    assert argv[0] == environ["MAKENSIS"]
    assert "/DAPPVERSION=3.0.0" in argv
    assert f"/DDISTDIR={repo / 'dist' / 'KiCadLibraryManager'}" in argv
    assert f"/DOUTDIR={repo / 'dist'}" in argv
    assert argv[-1] == str(repo / "packaging" / "installer.nsi")
    assert Path(cwd) == repo / "packaging"
    assert (repo / "dist" / INSTALLER).is_file()
    assert (repo / "dist" / (INSTALLER + ".sha256")).is_file()
    assert fake.build_info_at_nuitka is not None
    assert not (repo / "kicad_lib_manager" / "_build_info.py").exists()
    out = capsys.readouterr().out
    assert str(repo / "dist" / INSTALLER) in out
    assert INSTALLER + ".sha256" in out
    assert "MB" in out


def test_nuitka_folder_is_moved_to_dist(repo, fake, environ):
    stale = repo / "dist" / "KiCadLibraryManager"
    stale.mkdir(parents=True)
    (stale / "stale.txt").write_text("old", encoding="utf-8")
    assert run_build(repo, fake, environ) == 0
    assert not (stale / "stale.txt").exists()
    assert not (repo / "build" / "nuitka" / "KiCadLibraryManager.dist").exists()
    assert (stale / "KiCadLibraryManager.exe").is_file()


def test_nuitka_failure_removes_the_crash_report(repo, fake, environ, capsys):
    fake.nuitka_code = 1
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "Nuitka failed", "FATAL: boom")
    assert not (repo / "nuitka-crash-report.xml").exists()
    assert not (repo / "kicad_lib_manager" / "_build_info.py").exists()
    assert "selftest" not in fake.kinds and "makensis" not in fake.kinds


def test_nuitka_without_the_exe_fails(repo, fake, environ, capsys):
    stale = repo / "build" / "nuitka" / "KiCadLibraryManager.dist"
    stale.mkdir(parents=True)
    (stale / "KiCadLibraryManager.exe").write_bytes(b"old")
    fake.skip_exe = True
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "Nuitka did not write KiCadLibraryManager.exe")
    assert "selftest" not in fake.kinds


def test_sha256_file_matches_the_installer(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    sha = repo / "dist" / (INSTALLER + ".sha256")
    text = sha.read_bytes().decode("ascii")
    assert re.fullmatch(r"[0-9a-f]{64}  " + re.escape(INSTALLER) + r"\n", text), text
    assert text.split()[0] == hashlib.sha256(b"installer-bytes").hexdigest()


def test_build_env_is_reused_when_the_pins_are_unchanged(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ) == 0
    kinds = fake.kinds
    assert "venv" not in kinds and "pip install" not in kinds
    assert "pip list" in kinds


def test_changed_pins_install_again_into_the_same_environment(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    text = (repo / "requirements-build.txt").read_text(encoding="utf-8") + "# changed\n"
    (repo / "requirements-build.txt").write_text(text, encoding="utf-8")
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ) == 0
    assert "venv" not in fake.kinds and "pip install" in fake.kinds and "pip check" in fake.kinds


def test_build_info_text():
    modules = ("kicad_lib_manager", "kicad_lib_manager.other")
    text = build.build_info_text("3.0.0", FAKE_HASH, "2026-12-05T10:11:12Z", "abc1234", modules)
    scope = {}
    exec(compile(text, "_build_info", "exec"), scope)
    assert scope["VERSION"] == "3.0.0"
    assert scope["SCAN_CODE_HASH"] == FAKE_HASH
    assert scope["BUILD_STAMP"] == "2026-12-05T10:11:12Z"
    assert scope["COMMIT"] == "abc1234"
    assert scope["MODULES"] == modules


def test_written_build_info_holds_the_modules_and_a_stamp(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    scope = {}
    exec(compile(fake.build_info_at_nuitka, "_build_info", "exec"), scope)
    assert scope["SCAN_CODE_HASH"] == FAKE_HASH
    assert scope["COMMIT"] == "abc1234"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", scope["BUILD_STAMP"])
    assert "kicad_lib_manager" in scope["MODULES"] and "kicad_lib_manager.other" in scope["MODULES"]
    assert "kicad_lib_manager._build_info" not in scope["MODULES"]


def test_commit_is_unknown_when_git_fails(repo, fake, environ):
    fake.git_code = 128
    assert run_build(repo, fake, environ) == 0
    scope = {}
    exec(compile(fake.build_info_at_nuitka, "_build_info", "exec"), scope)
    assert scope["COMMIT"] == "unknown"


# ---- the refusals ----

def test_missing_makensis_refuses(repo, fake, capsys, monkeypatch):
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    assert run_build(repo, fake, {}) == 2
    assert_refused(capsys, repo, 2, 2, "makensis was not found")
    assert fake.calls == []


def test_version_mismatch_refuses(repo, fake, environ, capsys):
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "3.0.1"\n', encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "3.0.0", "3.0.1")
    assert fake.calls == []


def test_unpinned_build_requirement_refuses(repo, fake, environ, capsys):
    (repo / "requirements-build.txt").write_text(PINS.replace("pyinstaller==6.22.3", "pyinstaller>=6"), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "pyinstaller>=6")
    assert fake.calls == []


def test_build_pin_differs_from_the_dev_pin(repo, fake, environ, capsys):
    (repo / "requirements-build.txt").write_text(PINS.replace("PySide6-Essentials==6.12.0", "PySide6-Essentials==6.12.1"), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "6.12.1", "6.12.0")
    assert fake.calls == []


def test_installed_version_differs_from_the_pin(repo, fake, environ, capsys):
    fake.installed = [dict(row, version="6.22.2") if row["name"] == "pyinstaller" else row for row in fake.installed]
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "pyinstaller", "6.22.2", "delete the build-env folder")
    assert "nuitka" not in fake.kinds


def test_installed_package_missing_is_refused(repo, fake, environ, capsys):
    fake.installed = [row for row in fake.installed if row["name"] != "pefile"]
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "pefile", "delete the build-env folder")


@pytest.mark.parametrize("name", build.NOTICE_FILES)
def test_missing_notice_refuses(repo, fake, environ, capsys, name):
    path = repo / "LICENSE" if name == "LICENSE" else repo / "kicad_lib_manager" / "resources" / "notices" / name
    path.unlink()
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, name)
    assert fake.calls == []


def test_empty_notice_refuses(repo, fake, environ, capsys):
    (repo / "kicad_lib_manager" / "resources" / "notices" / "LGPL-3.0.txt").write_text("", encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "LGPL-3.0.txt")
    assert fake.calls == []


def test_frozen_build_without_a_notice_fails(repo, fake, environ, capsys):
    fake.skip_notices = True
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "LICENSE", "notices folder", "packaging/nuitka-options.txt")
    assert "selftest" not in fake.kinds


def test_empty_scan_hash_refuses(repo, fake, environ, capsys):
    status = run_build(repo, fake, environ, code_hash=lambda package: "")
    assert_refused(capsys, repo, 1, status, "scan")
    assert "nuitka" not in fake.kinds
    assert not (repo / "kicad_lib_manager" / "_build_info.py").exists()


def test_selftest_failure_names_the_check(repo, fake, environ, capsys):
    fake.reports[1] = "selftest failed: reuse: no saved-scan line"
    fake.selftest_code = 0
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "selftest failed: reuse: no saved-scan line")
    assert "makensis" not in fake.kinds


def test_selftest_nonzero_exit_is_a_failure(repo, fake, environ, capsys):
    fake.selftest_code = 1
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "selftest")
    assert "makensis" not in fake.kinds


def test_makensis_failure_leaves_no_installer(repo, fake, environ, capsys):
    fake.makensis_code = 1
    fake.partial_installer = True
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "makensis")


def test_makensis_without_an_installer_is_a_failure(repo, fake, environ, capsys):
    fake.skip_installer = True
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "installer")


def test_stale_outputs_are_removed_before_a_build(repo, fake, environ, capsys):
    dist = repo / "dist"
    dist.mkdir()
    (dist / INSTALLER).write_bytes(b"old")
    (dist / (INSTALLER + ".sha256")).write_text("old\n", encoding="utf-8")
    fake.nuitka_code = 1
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status)


def test_no_installer_option(repo, fake, environ, capsys, monkeypatch):
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    assert run_build(repo, fake, {}, "--no-installer") == 0
    assert "makensis" not in fake.kinds
    assert fake.kinds[-1] == "selftest-reuse"
    assert not (repo / "dist" / INSTALLER).exists()
    assert not (repo / "dist" / (INSTALLER + ".sha256")).exists()
    assert "KiCadLibraryManager" in capsys.readouterr().out


def test_clean_option_removes_old_build_and_dist(repo, fake, environ):
    (repo / "build").mkdir()
    (repo / "build" / "old.txt").write_text("x", encoding="utf-8")
    (repo / "dist").mkdir()
    (repo / "dist" / "old.txt").write_text("x", encoding="utf-8")
    assert run_build(repo, fake, environ, "--clean") == 0
    assert not (repo / "build" / "old.txt").exists()
    assert not (repo / "dist" / "old.txt").exists()


def test_stale_nuitka_crash_report_is_not_left_after_a_failure(repo, fake, environ, capsys):
    fake.nuitka_code = 2
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "exit 2")
    assert not (repo / "nuitka-crash-report.xml").exists()


def test_help_names_the_options(capsys):
    assert build.main(["--help"]) == 0
    assert "--no-installer" in capsys.readouterr().out


# ---- helpers ----

def test_find_makensis_order(tmp_path):
    named = tmp_path / "named" / "makensis.exe"
    on_path = tmp_path / "path" / "makensis.exe"
    x86 = tmp_path / "x86" / "NSIS" / "makensis.exe"
    plain = tmp_path / "pf" / "NSIS" / "makensis.exe"
    for path in (named, on_path, x86, plain):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"")
    environ = {"MAKENSIS": str(named), "ProgramFiles(x86)": str(tmp_path / "x86"), "ProgramFiles": str(tmp_path / "pf")}
    which = lambda name: str(on_path)
    assert build.find_makensis(environ, which=which) == named
    environ["MAKENSIS"] = str(tmp_path / "missing.exe")
    assert build.find_makensis(environ, which=which) == on_path
    assert build.find_makensis(environ, which=lambda name: None) == x86
    del environ["ProgramFiles(x86)"]
    assert build.find_makensis(environ, which=lambda name: None) == plain
    del environ["ProgramFiles"]
    assert build.find_makensis(environ, which=lambda name: None) is None


def test_read_pins_rejects_anything_but_exact_pins(tmp_path):
    path = tmp_path / "pins.txt"
    path.write_text("# c\n\nFoo_Bar==1.0\n", encoding="utf-8")
    assert build.read_pins(path) == {"foo-bar": "1.0"}
    for bad in ("foo>=1", "foo", "foo==1.*", "-e .", "git+https://example.invalid/x.git"):
        path.write_text(bad + "\n", encoding="utf-8")
        with pytest.raises(build.BuildError) as stop:
            build.read_pins(path)
        assert stop.value.code == 2


def test_notice_files_match_the_package():
    from kicad_lib_manager import notices
    assert tuple(build.NOTICE_FILES) == tuple(notices.NOTICE_FILES)


def test_default_code_hash_hashes_the_real_package():
    value = build.default_code_hash(REPO_ROOT / "kicad_lib_manager")
    assert re.fullmatch(r"[0-9a-f]{64}", value)


def test_script_imports_only_the_standard_library():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.add(node.module.split(".")[0])
    assert names
    assert names <= set(sys.stdlib_module_names), names - set(sys.stdlib_module_names)


# ---- the options file ----

def test_options_file_is_read_in_order(tmp_path):
    path = tmp_path / "options.txt"
    wanted = [line for line in OPTIONS.splitlines() if line and not line.startswith("#")]
    noisy = ["# c", "", *(("  " + line + "  ") if "Library Manager" in line else line for line in wanted), "", "# d"]
    path.write_text("\n".join(noisy) + "\n", encoding="utf-8")
    assert build.read_nuitka_options(path) == wanted
    assert "--product-name=KiCad Library Manager" in wanted


def test_the_test_options_are_valid():
    lines = [line for line in OPTIONS.splitlines() if line and not line.startswith("#")]
    for name in build.REQUIRED_OPTIONS:
        assert name in lines


def _without(*unwanted):
    return "".join(line + "\n" for line in OPTIONS.splitlines() if line not in unwanted)


@pytest.mark.parametrize("text, words", [
    (OPTIONS + "--mode=onefile\n", ("--mode=onefile",)),
    (OPTIONS + "--onefile\n", ("--onefile",)),
    (OPTIONS + "--onefile-tempdir-spec=x\n", ("--onefile-tempdir-spec=x",)),
    (OPTIONS + "--assume-yes-for-downloads\n", ("--assume-yes-for-downloads",)),
    (OPTIONS + "--file-version=1.0.0.0\n", ("--file-version=1.0.0.0",)),
    (OPTIONS + "--product-version=1.0.0.0\n", ("--product-version=1.0.0.0",)),
    (OPTIONS + "kicad_lib_manager.py\n", ("kicad_lib_manager.py",)),
    (_without("--mode=standalone"), ("--mode=standalone",)),
    (_without("--msvc=14.3"), ("--msvc=",)),
    (_without("--output-folder-name=KiCadLibraryManager"), ("--output-folder-name=KiCadLibraryManager",)),
    (_without("--output-filename=KiCadLibraryManager.exe"), ("--output-filename=KiCadLibraryManager.exe",)),
    (OPTIONS.replace("--output-dir=build/nuitka", "--output-dir=elsewhere"), ("--output-dir=build/nuitka",)),
], ids=[
    "mode-onefile", "onefile", "onefile-option", "download-consent", "file-version", "product-version", "entry-file",
    "no-standalone", "no-msvc", "no-folder-name", "no-filename", "other-output-dir",
])
def test_bad_options_file_refuses(repo, fake, environ, capsys, text, words):
    (repo / "packaging" / "nuitka-options.txt").write_text(text, encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "packaging/nuitka-options.txt", *words)
    assert fake.calls == []


def test_missing_options_file_refuses(repo, fake, environ, capsys):
    (repo / "packaging" / "nuitka-options.txt").unlink()
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "packaging/nuitka-options.txt")
    assert fake.calls == []


def test_default_runner_closes_stdin():
    result = build.default_runner([sys.executable, "-c", "import sys; print(len(sys.stdin.read()))"], timeout=60)
    assert result.returncode == 0
    assert result.stdout.strip() == "0"


def test_default_runner_passes_devnull_as_stdin(monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen.update(kwargs)
        return ok()

    monkeypatch.setattr(build.subprocess, "run", fake_run)
    build.default_runner(["x"], timeout=1)
    assert seen["stdin"] is build.subprocess.DEVNULL
