"""Tests for scripts/build_installer.py, the one local build command (Phase 21, PKG-01 and the build half of PKG-07).

No test starts a real venv, pip, git, Nuitka or makensis: a fake runner answers every command and records it.
"""

import ast
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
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

# Read before any test patches them
REAL_DEPENDS_SHA256 = build.DEPENDS_SHA256
REAL_DEFAULT_FETCH = build.default_fetch
DEPENDS_MEMBERS = {"depends.exe": b"fake depends.exe", "depends.dll": b"fake depends.dll"}


def fake_zip() -> bytes:
    """An in-memory stand-in for depends22_x64.zip (fixed dates, so the bytes never change)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in DEPENDS_MEMBERS.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=(2006, 10, 29, 0, 0, 0)), data)
    return buffer.getvalue()


class FakeFetch:
    """Answers the Dependency Walker download with bytes or an error and records every call."""

    def __init__(self, runner=None):
        self.runner = runner
        self.urls: list[str] = []
        self.kinds_seen: list[str] = []
        self.body = fake_zip()
        self.error = None

    def __call__(self, url, max_bytes):
        self.urls.append(url)
        self.kinds_seen = list(self.runner.kinds) if self.runner is not None else []
        if self.error is not None:
            raise self.error
        return self.body


@pytest.fixture(autouse=True)
def _no_real_download(monkeypatch):
    def refuse(url, max_bytes):
        raise AssertionError("a test reached the network")

    monkeypatch.setattr(build, "default_fetch", refuse)
    monkeypatch.setattr(build, "DEPENDS_SHA256", hashlib.sha256(fake_zip()).hexdigest())

HASH_A, HASH_B, HASH_C, HASH_D, HASH_E = ("0a" * 32, "1b" * 32, "2c" * 32, "3d" * 32, "4e" * 32)
SETUPTOOLS_LINE = f"setuptools==84.2.1 --hash=sha256:{HASH_E}"
PINS = f"""# the pinned build environment
PySide6-Essentials==6.12.0 --hash=sha256:{HASH_A} --hash=sha256:{HASH_B}
shiboken6==6.12.0 --hash=sha256:{HASH_C}
Nuitka==4.4.1 --hash=sha256:{HASH_D}
{SETUPTOOLS_LINE}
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
--msvc=latest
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
            name, version = line.split()[0].split("==")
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
        self.compiler_line = "Version C compiler: cl (cl 14.3)."
        self.version_code = 0
        self.installs: list[list[str]] = []
        self.setuptools_pin_file = None
        self.build_info_at_nuitka = None
        self.env_at_nuitka = None
        self.selftest_runs = 0
        self.extra_app_file = None
        self.list_existed_at_makensis = None
        self.list_text_at_makensis = None

    def kind(self, argv):
        if argv[0] == "git":
            return "git"
        if argv[1:3] == ["-m", "venv"]:
            return "venv"
        if argv[1:3] == ["-m", "pip"]:
            return "pip " + argv[3]
        if argv[1:3] == ["-m", "nuitka"]:
            return "nuitka-version" if argv[3:] == ["--version"] else "nuitka"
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
        if kind == "pip install":
            self.installs.append(argv)
            if "-r" in argv and Path(argv[argv.index("-r") + 1]).name == "setuptools-pin.txt":
                self.setuptools_pin_file = Path(argv[argv.index("-r") + 1]).read_text(encoding="utf-8")
            return ok()
        if kind == "pip check":
            return ok()
        if kind == "nuitka-version":
            if self.version_code:
                return ok(stderr="Fatal: boom", code=self.version_code)
            lines = ["4.4.1", "Python: 3.14.0", "Flavor: CPython Official"]
            if self.compiler_line is not None:
                lines.append(self.compiler_line)
            return ok(stdout="\n".join(lines) + "\n")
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
            if self.extra_app_file:
                (app / self.extra_app_file).write_bytes(b"x")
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
        listed = next((a for a in argv if a.startswith("/DUNINSTALL_LIST=")), None)
        self.list_existed_at_makensis = listed is not None and Path(listed[len("/DUNINSTALL_LIST="):]).is_file()
        self.list_text_at_makensis = Path(listed[len("/DUNINSTALL_LIST="):]).read_text(encoding="utf-8") if self.list_existed_at_makensis else None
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
    # the real notes template: the build fills it, so the fake build proves it fills cleanly
    shutil.copyfile(REPO_ROOT / "packaging" / "release-notes.md", root / "packaging" / "release-notes.md")
    makensis = tmp_path / "makensis.exe"
    makensis.write_bytes(b"")
    return root


@pytest.fixture
def environ(tmp_path):
    return {"MAKENSIS": str(tmp_path / "makensis.exe")}


@pytest.fixture
def fake(repo):
    return FakeRunner(repo)


@pytest.fixture
def fetch(fake):
    return FakeFetch(fake)


def run_build(repo, fake, environ, *extra, code_hash=lambda package: FAKE_HASH, fetch=None):
    return build.main(list(extra), root=repo, runner=fake, environ=environ, code_hash=code_hash, python="python-for-venv",
                      fetch=fetch or FakeFetch(fake))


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
    assert fake.kinds == ["venv", "pip install", "pip install", "pip check", "pip list", "nuitka-version", "git", "nuitka", "selftest", "selftest-reuse", "makensis"]
    first_pass, second_pass = fake.installs
    for argv in fake.installs:
        assert "--no-deps" in argv and "--require-hashes" in argv
    assert first_pass[-2:] == ["-r", str(repo / "build-env" / "setuptools-pin.txt")]
    assert "--no-build-isolation" not in first_pass
    assert "--no-build-isolation" in second_pass and "--no-cache-dir" in second_pass
    assert second_pass[-2:] == ["-r", str(repo / "requirements-build.txt")]
    version = fake.argv_of("nuitka-version")
    assert version == [str(repo / "build-env" / "Scripts" / "python.exe"), "-m", "nuitka", "--version"]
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
    assert f"/DUNINSTALL_LIST={repo / 'build' / 'uninstall-files.nsh'}" in argv
    assert argv.index(f"/DUNINSTALL_LIST={repo / 'build' / 'uninstall-files.nsh'}") > argv.index(f"/DOUTDIR={repo / 'dist'}")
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


# ---- the release: the tag check, the version for the workflow and the release notes (PKG-05) ----

def test_expect_tag_matches_the_version(repo, fake, environ):
    assert run_build(repo, fake, environ, "--expect-tag", "v3.0.0") == 0
    assert (repo / "dist" / INSTALLER).is_file()


@pytest.mark.parametrize("tag", ["v3.0.1", "3.0.0", "v3.0.0-rc1", ""])
def test_expect_tag_refuses_another_tag_before_anything_runs(repo, fake, environ, capsys, tag):
    fetch = FakeFetch(fake)
    status = run_build(repo, fake, environ, "--expect-tag", tag, fetch=fetch)
    assert_refused(capsys, repo, 2, status)
    assert fake.calls == [] and fetch.urls == []
    assert not (repo / "build-env").exists()


def test_expect_tag_refusal_names_the_tag_and_the_version(repo, fake, environ, capsys):
    status = run_build(repo, fake, environ, "--expect-tag", "v3.0.1")
    assert_refused(capsys, repo, 2, status, "v3.0.1", "3.0.0", "kicad_lib_manager/_version.py", "tag the commit as v3.0.0")


def test_print_version(repo, fake, environ, capsys):
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "9.9.9"\n', encoding="utf-8")
    fetch = FakeFetch(fake)
    assert run_build(repo, fake, environ, "--print-version", fetch=fetch) == 0
    assert capsys.readouterr().out == "3.0.0\n"
    assert fake.calls == [] and fetch.urls == []
    assert not (repo / "dist").exists()


def test_release_notes_are_written(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    notes = (repo / "dist" / "release-notes.md").read_text(encoding="utf-8")
    assert "3.0.0" in notes and INSTALLER in notes
    assert hashlib.sha256(b"installer-bytes").hexdigest() in notes
    assert "$" not in notes


def test_release_notes_removed_on_failure(repo, fake, environ, capsys):
    dist = repo / "dist"
    dist.mkdir()
    (dist / "release-notes.md").write_text("stale", encoding="utf-8")
    fake.makensis_code = 1
    fake.partial_installer = True
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "makensis")
    assert not (dist / "release-notes.md").exists()


def test_missing_release_notes_template_refuses_before_compiling(repo, fake, environ, capsys):
    (repo / "packaging" / "release-notes.md").unlink()
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "release-notes.md")
    assert "nuitka" not in fake.kinds


def test_release_notes_template_with_an_unknown_placeholder_refuses_before_compiling(repo, fake, environ, capsys):
    (repo / "packaging" / "release-notes.md").write_text("# $version $installer $sha256 $nonsense\n", encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "release-notes.md")
    assert "nuitka" not in fake.kinds


def test_the_real_release_notes_say_what_users_need():
    text = (REPO_ROOT / "packaging" / "release-notes.md").read_text(encoding="utf-8")
    for needle in ("$version", "$installer", "$sha256", "Get-FileHash", "More info", "Run anyway", "Smart App Control",
                   "https://git-scm.com/download/win", "not code-signed", "Settings"):
        assert needle in text, needle
    assert "\r" not in text


def test_build_env_is_reused_when_the_pins_are_unchanged(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ) == 0
    kinds = fake.kinds
    assert "venv" not in kinds and "pip install" not in kinds and "pip check" not in kinds
    assert "pip list" in kinds and "nuitka-version" in kinds


def test_changed_pins_install_again_into_the_same_environment(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    text = (repo / "requirements-build.txt").read_text(encoding="utf-8") + "# changed\n"
    (repo / "requirements-build.txt").write_text(text, encoding="utf-8")
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ) == 0
    assert "venv" not in fake.kinds and fake.kinds.count("pip install") == 2 and "pip check" in fake.kinds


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


@pytest.mark.parametrize("old, new, words", [
    (f"shiboken6==6.12.0 --hash=sha256:{HASH_C}", "shiboken6==6.12.0", ("shiboken6==6.12.0",)),
    (f"shiboken6==6.12.0 --hash=sha256:{HASH_C}", f"shiboken6==6.12.0 --hash=md5:{'ab' * 16}", ("--hash=md5",)),
    (f"shiboken6==6.12.0 --hash=sha256:{HASH_C}", f"shiboken6==6.12.0 --hash=sha256:{HASH_C[:-1]}", (HASH_C[:-1],)),
], ids=["no-hash", "md5-hash", "short-hash"])
def test_pins_need_a_hash(repo, fake, environ, capsys, old, new, words):
    (repo / "requirements-build.txt").write_text(PINS.replace(old, new), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "--hash=sha256", *words)
    assert fake.calls == []


def test_unpinned_build_requirement_refuses(repo, fake, environ, capsys):
    (repo / "requirements-build.txt").write_text(PINS.replace("Nuitka==4.4.1", "Nuitka>=4"), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "Nuitka>=4")
    assert fake.calls == []


def test_missing_setuptools_pin_refuses(repo, fake, environ, capsys):
    (repo / "requirements-build.txt").write_text(PINS.replace(SETUPTOOLS_LINE + "\n", ""), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "setuptools", "Nuitka's source archive")
    assert fake.calls == []


def test_setuptools_is_installed_first_with_its_hash(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    assert fake.setuptools_pin_file == SETUPTOOLS_LINE + "\n"
    assert fake.installs[0][-1].endswith("setuptools-pin.txt")


def test_build_pin_differs_from_the_dev_pin(repo, fake, environ, capsys):
    (repo / "requirements-build.txt").write_text(PINS.replace("PySide6-Essentials==6.12.0", "PySide6-Essentials==6.12.1"), encoding="utf-8")
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "6.12.1", "6.12.0")
    assert fake.calls == []


def test_installed_version_differs_from_the_pin(repo, fake, environ, capsys):
    fake.installed = [dict(row, version="4.4.0") if row["name"] == "Nuitka" else row for row in fake.installed]
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "nuitka", "4.4.0", "delete the build-env folder")
    assert "nuitka" not in fake.kinds


def test_installed_package_missing_is_refused(repo, fake, environ, capsys):
    fake.installed = [row for row in fake.installed if row["name"] != "setuptools"]
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, "setuptools", "delete the build-env folder")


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


@pytest.mark.parametrize("line, shown", [
    ("Version C compiler: gcc (gcc 14.2.0).", "gcc 14.2.0"),
    ("Version C compiler: mingw64/bin/gcc.exe (gcc 14.2.0).", "gcc 14.2.0"),
    ("Version C compiler: clang (clang 19.1.0).", "clang 19.1.0"),
    ("Version C compiler: zig (zig 0.14.0).", "zig 0.14.0"),
    ("Version C compiler: cl (cl 14.2).", "cl 14.2"),
    (None, "no C compiler line"),
], ids=["gcc", "mingw", "clang", "zig", "old-msvc", "no-line"])
def test_missing_msvc_refuses(repo, fake, environ, capsys, line, shown):
    fake.compiler_line = line
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 2, status, shown, "MSVC 14.3 or newer", "Visual Studio Build Tools 2022 or newer",
                   "Desktop development with C++")
    assert "nuitka" not in fake.kinds and "git" not in fake.kinds
    assert not (repo / "kicad_lib_manager" / "_build_info.py").exists()


@pytest.mark.parametrize("line", [
    "Version C compiler: cl (cl 14.3).",
    "Version C compiler: cl (cl 14.4).",
    "Version C compiler: cl (cl 14.5).",
    "Version C compiler: cl (cl 15.0).",
], ids=["msvc-14.3", "msvc-14.4", "msvc-14.5", "msvc-15.0"])
def test_newer_msvc_builds(repo, fake, environ, line):
    fake.compiler_line = line
    assert run_build(repo, fake, environ) == 0
    assert fake.kinds[-4:] == ["nuitka", "selftest", "selftest-reuse", "makensis"]
    assert "--msvc=latest" in fake.argv_of("nuitka")
    assert (repo / "dist" / INSTALLER).is_file()


def test_preflight_ignores_the_msvc_option_value(repo, fake, environ):
    (repo / "packaging" / "nuitka-options.txt").write_text(OPTIONS.replace("--msvc=latest", "--msvc=14.4"), encoding="utf-8")
    fake.compiler_line = "Version C compiler: cl (cl 14.5)."
    assert run_build(repo, fake, environ) == 0
    assert "--msvc=14.4" in fake.argv_of("nuitka")


def test_nuitka_version_failure_is_a_failure(repo, fake, environ, capsys):
    fake.version_code = 1
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "Nuitka could not start", "Fatal: boom")
    assert "nuitka" not in fake.kinds


def test_nuitka_version_runs_with_the_nuitka_environment(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    kind, argv, cwd = next(call for call in fake.calls if call[0] == "nuitka-version")
    assert Path(cwd) == repo


def test_check_c_compiler():
    for version in ("14.3", "14.4", "14.5", "15.0"):
        text = f"4.4.1\nFlavor: CPython Official\nVersion C compiler: cl (cl {version}).\nOS: Windows\n"
        assert build.check_c_compiler(text) is None
    for bad in ("Version C compiler: gcc (gcc 14.2.0).\n", "Version C compiler: cl (cl 14.2).\n", ""):
        with pytest.raises(build.BuildError) as stop:
            build.check_c_compiler(bad)
        assert stop.value.code == 2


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


# ---- the uninstall list (D-08: the uninstaller deletes exactly the files of the build) ----

def _tree(root: Path) -> Path:
    """A stand-in for the compiled app folder: root files, a PySide6 folder, a deep plugin folder and the notices."""
    for rel in ("KiCadLibraryManager.exe", "python314.dll", "PySide6/QtCore.pyd", "PySide6/qt-plugins/platforms/qwindows.dll",
                "kicad_lib_manager/resources/notices/LICENSE"):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
    return root


def test_uninstall_list_deletes_every_file_and_folder(tmp_path):
    app = _tree(tmp_path / "app")
    text = build.uninstall_list_text(app)
    lines = text.splitlines()
    assert lines[0].startswith(";") and "scripts/build_installer.py" in lines[0]
    assert "\r" not in text and text.endswith("\n")
    body = lines[1:]
    deletes = [line for line in body if line.startswith("Delete ")]
    rmdirs = [line for line in body if line.startswith("RMDir ")]
    assert len(deletes) + len(rmdirs) == len(body), "every other line starts Delete or RMDir"
    for line in body:
        assert line.startswith(('Delete "$INSTDIR\\', 'RMDir "$INSTDIR\\')) and line.endswith('"'), line
        assert "*" not in line and "/r" not in line and ".." not in line, line
    files = sorted(p.relative_to(app) for p in app.rglob("*") if p.is_file())
    assert sorted(deletes) == sorted('Delete "$INSTDIR\\' + "\\".join(rel.parts) + '"' for rel in files)
    assert 'Delete "$INSTDIR\\KiCadLibraryManager.exe"' in deletes
    assert 'Delete "$INSTDIR\\PySide6\\qt-plugins\\platforms\\qwindows.dll"' in deletes
    folders = {"PySide6", "PySide6\\qt-plugins", "PySide6\\qt-plugins\\platforms", "kicad_lib_manager", "kicad_lib_manager\\resources",
               "kicad_lib_manager\\resources\\notices"}
    assert sorted(rmdirs) == sorted(f'RMDir "$INSTDIR\\{folder}"' for folder in folders)
    # all files first, then the folders, the deeper ones before the folders that hold them
    assert body.index(rmdirs[0]) > max(body.index(line) for line in deletes)
    depths = [line.count("\\") for line in rmdirs]
    assert depths == sorted(depths, reverse=True)
    assert body.index('RMDir "$INSTDIR\\PySide6\\qt-plugins\\platforms"') < body.index('RMDir "$INSTDIR\\PySide6\\qt-plugins"') < body.index('RMDir "$INSTDIR\\PySide6"')


def test_uninstall_list_lists_an_empty_folder_too(tmp_path):
    app = _tree(tmp_path / "app")
    (app / "leftover").mkdir()
    assert 'RMDir "$INSTDIR\\leftover"' in build.uninstall_list_text(app).splitlines()


@pytest.mark.parametrize("name", ["a$b.dll", "a\"b.dll", "a`b.dll", "a\tb.dll", "a\nb.dll", "a*b.dll"])
def test_uninstall_list_refuses_an_unsafe_name(name):
    from pathlib import PurePath

    files = [PurePath("KiCadLibraryManager.exe"), PurePath("PySide6", name)]
    with pytest.raises(build.BuildError) as stop:
        build.uninstall_list_for(files, [PurePath("PySide6")])
    assert stop.value.code == 1
    assert "NSIS cannot take safely" in str(stop.value) and "PySide6" in str(stop.value)


def test_uninstall_list_refuses_a_dollar_in_a_real_file_name(tmp_path):
    app = _tree(tmp_path / "app")
    (app / "PySide6" / "$odd.pyd").write_bytes(b"x")
    with pytest.raises(build.BuildError) as stop:
        build.uninstall_list_text(app)
    assert stop.value.code == 1 and "$odd.pyd" in str(stop.value)


def test_uninstall_list_refuses_an_empty_folder(tmp_path):
    app = tmp_path / "app"
    (app / "PySide6").mkdir(parents=True)
    with pytest.raises(build.BuildError) as stop:
        build.uninstall_list_text(app)
    assert stop.value.code == 1 and "holds no file" in str(stop.value)


def test_write_uninstall_list_writes_utf8_with_unix_line_ends(tmp_path):
    app = _tree(tmp_path / "app")
    target = tmp_path / "out" / "uninstall-files.nsh"
    assert build.write_uninstall_list(app, target) == target
    raw = target.read_bytes()
    assert b"\r" not in raw and raw.decode("utf-8") == build.uninstall_list_text(app)


def test_makensis_gets_the_uninstall_list(repo, fake, environ):
    assert run_build(repo, fake, environ) == 0
    argv = fake.argv_of("makensis")
    assert f"/DUNINSTALL_LIST={repo / 'build' / 'uninstall-files.nsh'}" in argv
    assert fake.list_existed_at_makensis is True
    assert 'Delete "$INSTDIR\\KiCadLibraryManager.exe"' in fake.list_text_at_makensis.splitlines()
    assert 'RMDir "$INSTDIR\\kicad_lib_manager\\resources\\notices"' in fake.list_text_at_makensis.splitlines()


def test_no_installer_writes_no_uninstall_list(repo, fake, environ):
    assert run_build(repo, fake, environ, "--no-installer") == 0
    assert not (repo / "build" / "uninstall-files.nsh").exists()


def test_an_unsafe_compiled_file_name_stops_the_build_before_makensis(repo, fake, environ, capsys):
    fake.extra_app_file = "bad$name.pyd"
    status = run_build(repo, fake, environ)
    assert_refused(capsys, repo, 1, status, "NSIS cannot take safely", "bad$name.pyd")
    assert "makensis" not in fake.kinds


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


def test_read_pins_rejects_anything_but_exact_hashed_pins(tmp_path):
    path = tmp_path / "pins.txt"
    good = "0f" * 32
    path.write_text(f"# c\n\nFoo_Bar==1.0 --hash=sha256:{good} --hash=sha256:{good}\n", encoding="utf-8")
    assert build.read_pins(path) == {"foo-bar": "1.0"}
    for bad in ("foo>=1", "foo", "foo==1.*", "-e .", "git+https://example.invalid/x.git", "foo==1.0", f"foo==1.0 --hash=sha256:{good} extra"):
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
    (_without("--msvc=latest"), ("--msvc=",)),
    (OPTIONS.replace("--msvc=latest", "--msvc="), ("--msvc=",)),
    (_without("--output-folder-name=KiCadLibraryManager"), ("--output-folder-name=KiCadLibraryManager",)),
    (_without("--output-filename=KiCadLibraryManager.exe"), ("--output-filename=KiCadLibraryManager.exe",)),
    (OPTIONS.replace("--output-dir=build/nuitka", "--output-dir=elsewhere"), ("--output-dir=build/nuitka",)),
], ids=[
    "mode-onefile", "onefile", "onefile-option", "download-consent", "file-version", "product-version", "entry-file",
    "no-standalone", "no-msvc", "empty-msvc", "no-folder-name", "no-filename", "other-output-dir",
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


# ---- Dependency Walker, the one download ----

def _depends_folder(repo):
    return repo / "build" / "nuitka-cache" / "downloads" / "depends" / "x86_64"


def test_dependency_walker_is_fetched_once_into_the_cache(repo, fake, fetch, environ):
    assert run_build(repo, fake, environ, fetch=fetch) == 0
    assert fetch.urls == ["https://dependencywalker.com/depends22_x64.zip"]
    assert "nuitka-version" in fetch.kinds_seen and "nuitka" not in fetch.kinds_seen
    assert (_depends_folder(repo) / "depends22_x64.zip").read_bytes() == fake_zip()
    fetch.urls.clear()
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ, fetch=fetch) == 0
    assert fetch.urls == []


def test_dependency_walker_with_another_hash_refuses(repo, fake, fetch, environ, capsys):
    fetch.body = b"not the zip"
    status = run_build(repo, fake, environ, fetch=fetch)
    assert_refused(capsys, repo, 2, status, hashlib.sha256(b"not the zip").hexdigest(), build.DEPENDS_SHA256, "nothing was kept")
    assert not list(_depends_folder(repo).glob("*"))
    assert "nuitka" not in fake.kinds


def test_dependency_walker_download_failure_refuses(repo, fake, fetch, environ, capsys):
    fetch.error = OSError("offline")
    status = run_build(repo, fake, environ, fetch=fetch)
    assert_refused(capsys, repo, 2, status, "https://dependencywalker.com/depends22_x64.zip", "offline")
    assert "nuitka" not in fake.kinds


def test_a_cached_zip_with_another_hash_is_fetched_again(repo, fake, fetch, environ):
    folder = _depends_folder(repo)
    folder.mkdir(parents=True)
    (folder / "depends22_x64.zip").write_bytes(b"planted")
    (folder / "depends.exe").write_bytes(b"planted program")
    assert run_build(repo, fake, environ, fetch=fetch) == 0
    assert len(fetch.urls) == 1
    assert (folder / "depends22_x64.zip").read_bytes() == fake_zip()
    assert not (folder / "depends.exe").exists()


def test_unpacked_files_that_differ_from_the_zip_are_removed(repo, fake, fetch, environ):
    folder = _depends_folder(repo)
    folder.mkdir(parents=True)
    (folder / "depends22_x64.zip").write_bytes(fake_zip())
    (folder / "depends.exe").write_bytes(b"planted program")
    (folder / "depends.dll").write_bytes(DEPENDS_MEMBERS["depends.dll"])
    assert run_build(repo, fake, environ, fetch=fetch) == 0
    assert fetch.urls == []
    assert not (folder / "depends.exe").exists()
    assert (folder / "depends.dll").read_bytes() == DEPENDS_MEMBERS["depends.dll"]


def test_clean_build_fetches_again(repo, fake, fetch, environ):
    assert run_build(repo, fake, environ, fetch=fetch) == 0
    fake.calls.clear()
    fake.selftest_runs = 0
    assert run_build(repo, fake, environ, "--clean", fetch=fetch) == 0
    assert len(fetch.urls) == 2


def test_fetch_follows_only_https_redirects():
    handler = build._HttpsOnlyRedirects()
    request = urllib.request.Request("https://dependencywalker.com/depends22_x64.zip")
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://dependencywalker.com/depends22_x64.zip")
    followed = handler.redirect_request(request, None, 302, "Found", {}, "https://www.dependencywalker.com/depends22_x64.zip")
    assert followed.full_url == "https://www.dependencywalker.com/depends22_x64.zip"


def test_default_fetch_refuses_a_plain_http_address(monkeypatch):
    def no_connection(*args, **kwargs):
        raise AssertionError("a connection was prepared")

    monkeypatch.setattr(build.urllib.request, "build_opener", no_connection)
    with pytest.raises(ValueError):
        REAL_DEFAULT_FETCH("http://example.invalid/x", 10)


class _FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit):
        return self.data[:limit]


class _FakeOpener:
    def __init__(self, data):
        self.data = data
        self.urls = []

    def open(self, url, timeout=None):
        self.urls.append((url, timeout))
        return _FakeResponse(self.data)


def test_default_fetch_reads_at_most_the_cap(monkeypatch):
    opener = _FakeOpener(b"x" * 11)
    monkeypatch.setattr(build.urllib.request, "build_opener", lambda *handlers: opener)
    with pytest.raises(ValueError):
        REAL_DEFAULT_FETCH("https://example.invalid/x", 10)
    opener.data = b"y" * 10
    assert REAL_DEFAULT_FETCH("https://example.invalid/x", 10) == b"y" * 10
    assert opener.urls[-1][0] == "https://example.invalid/x"


def test_dependency_walker_constants_are_the_measured_ones():
    assert REAL_DEPENDS_SHA256 == "35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1"
    assert build.DEPENDS_URL == "https://dependencywalker.com/depends22_x64.zip"
    assert build.DEPENDS_PARTS[-2:] == ("depends", "x86_64")
    assert build.DEPENDS_ZIP == "depends22_x64.zip"
    assert build.DEPENDS_MAX_BYTES >= 468618
