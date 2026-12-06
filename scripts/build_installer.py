#!/usr/bin/env python3
"""The one local build command: compile KiCad Library Manager with Nuitka and build the NSIS installer.

Usage:
    env/Scripts/python.exe scripts/build_installer.py [--no-installer] [--clean] [--expect-tag TAG]
    env/Scripts/python.exe scripts/build_installer.py --print-version

Steps (each one stops the build with one plain line when it fails):
    1. Check the prerequisites before anything runs: kicad_lib_manager/_version.py equals pyproject.toml,
       requirements-build.txt holds exact name==version pins that match the dev pin of requirements.txt,
       packaging/nuitka-options.txt is a standalone (never onefile) options file, LICENSE and every notice
       file of the app exist and are not empty, and makensis can be found (not with --no-installer).
    2. Prepare the pinned build environment build-env/ (never the project's env/): create it, install setuptools
       and then requirements-build.txt with --no-deps --require-hashes (Nuitka is a source archive, built with
       --no-build-isolation), run pip check, compare what pip list shows with the pins, and refuse unless
       `nuitka --version` reports the Microsoft C++ compiler MSVC 14.3 or newer (the options file asks for
       --msvc=latest, the newest installed MSVC).
    3. Put the one download Nuitka needs, Dependency Walker, into the build's own Nuitka cache: fetched over
       https only and kept only when its SHA-256 equals the pinned value (a mismatch or a failed download is
       exit code 2; the zip is never committed). Write kicad_lib_manager/_build_info.py (git-ignored, deleted
       again after the compile).
    4. Compile the app with Nuitka standalone from packaging/nuitka-options.txt (stdin closed, the Nuitka
       cache under build/nuitka-cache), move build/nuitka/KiCadLibraryManager.dist to
       dist/KiCadLibraryManager/ and check that the compiled app holds every notice file.
    5. Run the compiled --selftest twice on one folder; the second run must reuse the first run's saved scan.
    6. Write build/uninstall-files.nsh from the compiled app folder (one Delete per file, one non-recursive RMDir
       per folder; a file name NSIS cannot take safely or an empty folder stops the build) and compile
       packaging/installer.nsi (that file is its UNINSTALL_LIST define) into dist/KiCad-Library-Manager-<version>-setup.exe.
    7. Write <installer>.sha256 and dist/release-notes.md (packaging/release-notes.md filled with the version, the
       installer name and its SHA-256) and print the two paths and the installer size.

--no-installer stops after step 5 (no makensis needed). --clean deletes build/ and dist/ first.
--expect-tag TAG (the release workflow passes the pushed tag) refuses with code 2, before any command or download,
unless TAG is `v` plus the version of kicad_lib_manager/_version.py. --print-version prints that version and
nothing else (no check, no command), for the workflow.
An installer, checksum or release notes file of an earlier run is removed before the build starts and again when
the build fails, so a failed run never leaves a file under the final installer name. A failed Nuitka run also loses
the nuitka-crash-report.xml it wrote into the repository root.

Exit codes: 0 built; 1 a build step failed (Nuitka, the compiled selftest, the uninstall list, makensis,
an empty scan hash, pip); 2 a prerequisite is missing or wrong (version mismatch, a tag that is not v<version>, a pin that is not exact or differs from the dev
pin or from what build-env holds, a build pin without a SHA-256, Nuitka not finding MSVC 14.3 or newer, a Dependency
Walker download that fails or has another SHA-256, a bad options file, a missing notice file, no makensis).
Standard library only.
"""

import argparse
import ast
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path, PurePath

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_EXE = "KiCadLibraryManager"
INSTALLER_NAME = "KiCad-Library-Manager-{version}-setup.exe"
# The same tuple as kicad_lib_manager/notices.py (a test keeps them equal); this script reads no package module
NOTICE_FILES = ("LICENSE", "THIRD-PARTY-NOTICES.txt", "LGPL-3.0.txt", "GPL-3.0.txt", "PYTHON-LICENSE.txt")
BUILD_PINS = "requirements-build.txt"
SELFTEST_TIMEOUT = 300
PIP_TIMEOUT = 900
FREEZE_TIMEOUT = 1800
NUITKA_OPTIONS = "packaging/nuitka-options.txt"
NUITKA_OUTPUT = "build/nuitka"
NUITKA_CACHE = "build/nuitka-cache"
CRASH_REPORT = "nuitka-crash-report.xml"
ENTRY = "kicad_lib_manager.py"
# The lines the options file must hold (the names the installer, the shortcut and the checks rely on)
REQUIRED_OPTIONS = (
    "--mode=standalone", "--enable-plugin=pyside6", "--windows-console-mode=disable", "--include-package=kicad_lib_manager",
    f"--output-dir={NUITKA_OUTPUT}", f"--output-folder-name={APP_EXE}", f"--output-filename={APP_EXE}.exe",
)
MAKENSIS_TIMEOUT = 600
UNINSTALL_LIST = "build/uninstall-files.nsh"
# The release notes: a tracked template filled with $version, $installer and $sha256 (string.Template), written beside the installer
NOTES_TEMPLATE = "packaging/release-notes.md"
NOTES_NAME = "release-notes.md"
# What NSIS would read as a command or a wildcard inside a quoted path: `$`, a double quote, a backtick, `*`, `?` and control characters
NSIS_UNSAFE = re.compile(r'[\x00-\x1f$"`*?]')
STAMP_NAME = "requirements-build.sha256"
VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
PIN_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)")
# A build pin: name==version and one or more sha256 hashes, nothing else (pip --require-hashes)
HASHED_PIN_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)((?: --hash=sha256:[0-9a-f]{64})+)")
COMPILER_RE = re.compile(r"^Version C compiler:(.*)$", re.MULTILINE)
COMPILER_CL_RE = re.compile(r"\s*cl \(cl (\d+)\.(\d+)\)\.?\s*")
# MSVC of Visual Studio Build Tools 2022; newer ones (14.5 of Visual Studio 2026) are accepted, and Nuitka needs 14.3 or newer for Python 3.11 and later
MIN_MSVC = (14, 3)
VERSION_TIMEOUT = 300
# Dependency Walker: the one download Nuitka wants on Windows (closed source, not on PyPI). It is fetched here over
# https only and kept only with this SHA-256. DEPENDS_PARTS is Nuitka's cache folder for it: its architecture name
# is x86_64 (a zip in an x64 folder is not found and Nuitka asks again).
DEPENDS_URL = "https://dependencywalker.com/depends22_x64.zip"
DEPENDS_SHA256 = "35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1"
DEPENDS_MAX_BYTES = 2 * 1024 * 1024
DEPENDS_PARTS = ("downloads", "depends", "x86_64")
DEPENDS_ZIP = "depends22_x64.zip"
HEX_RE = re.compile(r"[0-9a-f]{4,40}")

Runner = Callable[..., object]


class BuildError(Exception):
    """A step that stops the build; main() prints it as one line and returns its code (1 a step failed, 2 a prerequisite)."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


# ---- prerequisites ----

def read_version(root: Path) -> str:
    """The version in kicad_lib_manager/_version.py, read with ast (the module is never imported)."""
    path = root / "kicad_lib_manager" / "_version.py"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read the version from kicad_lib_manager/_version.py: {error}", 2) from error
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets):
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and VERSION_RE.fullmatch(value.value):
                return value.value
    raise BuildError("kicad_lib_manager/_version.py has no __version__ of the form X.Y.Z", 2)


def pyproject_version(root: Path) -> str:
    """The [project] version of pyproject.toml."""
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        version = data["project"]["version"]
    except (OSError, tomllib.TOMLDecodeError, KeyError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read the version from pyproject.toml: {error}", 2) from error
    return str(version)


def check_version(root: Path) -> str:
    """The version of _version.py when pyproject.toml says the same."""
    version = read_version(root)
    other = pyproject_version(root)
    if version != other:
        raise BuildError(f"kicad_lib_manager/_version.py says {version} but pyproject.toml says {other}; make them the same", 2)
    return version


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins(path: Path) -> dict[str, str]:
    """{name: version} of the build pins file; comments and blank lines are skipped, every other line must be an exact hashed pin."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read {path.name}: {error}", 2) from error
    pins: dict[str, str] = {}
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        match = HASHED_PIN_RE.fullmatch(text)
        if match is None:
            raise BuildError(f"{path.name} holds {text!r}; every line must be an exact name==version pin with --hash=sha256:<64 hex>", 2)
        pins[_normal(match.group(1))] = match.group(2)
    return pins


def pin_line(path: Path, name: str) -> str:
    """The raw line of one package in the build pins file (it was checked by read_pins)."""
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        match = HASHED_PIN_RE.fullmatch(text)
        if match and _normal(match.group(1)) == _normal(name):
            return text
    raise BuildError(f"{path.name} has no pin for {name}, which builds Nuitka's source archive", 2)


def check_dev_pin(pins: Mapping[str, str], root: Path) -> None:
    """PySide6-Essentials and shiboken6 must be at the version requirements.txt pins for PySide6."""
    try:
        text = (root / "requirements.txt").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read requirements.txt: {error}", 2) from error
    dev = None
    for line in text.splitlines():
        match = PIN_RE.fullmatch(line.strip())
        if match and _normal(match.group(1)) == "pyside6":
            dev = match.group(2)
    if dev is None:
        raise BuildError("requirements.txt has no exact PySide6==version pin", 2)
    for name in ("pyside6-essentials", "shiboken6"):
        if name not in pins:
            raise BuildError(f"{BUILD_PINS} has no pin for {name}", 2)
        if pins[name] != dev:
            raise BuildError(f"{BUILD_PINS} pins {name} {pins[name]} but requirements.txt pins PySide6 {dev}; they must be the same", 2)


def check_notices(root: Path) -> None:
    """LICENSE and every notice file of the app must exist and hold text; the build refuses otherwise."""
    for name in NOTICE_FILES:
        if name == "LICENSE":
            path, shown = root / "LICENSE", "LICENSE"
        else:
            path, shown = root / "kicad_lib_manager" / "resources" / "notices" / name, f"kicad_lib_manager/resources/notices/{name}"
        try:
            size = path.stat().st_size if path.is_file() else 0
        except OSError:
            size = 0
        if size == 0:
            raise BuildError(f"{shown} is missing or empty; the app must ship {name}", 2)


def read_nuitka_options(path: Path) -> list[str]:
    """The option lines of the Nuitka options file, each kept whole as one argv item; a wrong file is a BuildError of code 2."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read {NUITKA_OPTIONS}: {error.strerror or error}", 2) from error
    options = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("--"):
            raise BuildError(f"{NUITKA_OPTIONS} holds {line!r}, which is not an option (the script adds the entry file itself)", 2)
        if line.startswith(("--onefile", "--mode=")) and line != "--mode=standalone":
            raise BuildError(f"{NUITKA_OPTIONS} holds {line!r}; the app is built as a standalone folder so that Qt stays separate files", 2)
        if line.startswith("--assume-yes"):
            raise BuildError(f"{NUITKA_OPTIONS} holds {line!r}; Nuitka must never download anything on its own", 2)
        if line.startswith(("--file-version", "--product-version")):
            raise BuildError(f"{NUITKA_OPTIONS} holds {line!r}; the script sets the version from kicad_lib_manager/_version.py", 2)
        options.append(line)
    for wanted in REQUIRED_OPTIONS:
        if wanted not in options:
            raise BuildError(f"{NUITKA_OPTIONS} has no {wanted} line", 2)
    if not any(line.startswith("--msvc=") and len(line) > len("--msvc=") for line in options):
        raise BuildError(f"{NUITKA_OPTIONS} has no --msvc= line (without it Nuitka may download a MinGW compiler)", 2)
    return options


def nuitka_command(build_python: Path, options: Sequence[str], version: str) -> list[str]:
    """The Nuitka command: the options of the file, the two version options and the entry file."""
    return [str(build_python), "-m", "nuitka", *options, f"--file-version={version}.0", f"--product-version={version}.0", ENTRY]


def find_makensis(environ: Mapping[str, str], which: Callable[[str], str | None] | None = None, exists: Callable[[str], bool] = os.path.isfile) -> Path | None:
    """makensis: the MAKENSIS variable, then PATH, then NSIS under ProgramFiles(x86) and ProgramFiles."""
    named = environ.get("MAKENSIS")
    if named and exists(named):
        return Path(named)
    found = (which or shutil.which)("makensis")
    if found:
        return Path(found)
    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        base = environ.get(key)
        if base:
            candidate = Path(base) / "NSIS" / "makensis.exe"
            if exists(str(candidate)):
                return candidate
    return None


# ---- running commands ----

def default_runner(argv: Sequence[str], *, cwd: Path | None = None, env: Mapping[str, str] | None = None, timeout: float | None = None):
    """Run a command with stdin closed (Nuitka must never wait on a prompt) and return the CompletedProcess; never raises for a failing command or a timeout."""
    try:
        return subprocess.run(
            list(argv), cwd=cwd, env=None if env is None else dict(env), timeout=timeout,
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as error:
        return subprocess.CompletedProcess(list(argv), 124, "", f"timed out after {timeout} s ({error.cmd[0] if error.cmd else ''})")


def _last_line(result) -> str:
    """The last non-empty line of a result's error output, else of its output."""
    for text in (getattr(result, "stderr", "") or "", getattr(result, "stdout", "") or ""):
        lines = [line.strip() for line in str(text).splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return "no output"


def _run(runner: Runner, argv: Sequence[object], what: str, **kwargs):
    """Run a command; a runner that raises (program not found) is a BuildError of code 1."""
    try:
        return runner([str(a) for a in argv], **kwargs)
    except OSError as error:
        raise BuildError(f"{what} could not start: {error}") from error


# ---- the build environment ----

def ensure_build_env(root: Path, runner: Runner, python: str, pins: Mapping[str, str]) -> Path:
    """Make build-env/ hold exactly the pins and return its python."""
    env_dir = root / "build-env"
    build_python = env_dir / "Scripts" / "python.exe"
    stamp = env_dir / STAMP_NAME
    if not build_python.is_file():
        result = _run(runner, [python, "-m", "venv", env_dir], "creating the build environment", cwd=root, timeout=PIP_TIMEOUT)
        if result.returncode != 0 or not build_python.is_file():
            raise BuildError(f"creating build-env failed: {_last_line(result)}")
        stamp.unlink(missing_ok=True)
    digest = hashlib.sha256((root / BUILD_PINS).read_bytes()).hexdigest()
    try:
        current = stamp.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        current = ""
    if current != digest:
        stamp.unlink(missing_ok=True)
        # setuptools first, in its own pass: Nuitka is a source archive that is built with --no-build-isolation,
        # and without a pinned setuptools in build-env pip would fetch unpinned build tools to build it
        setuptools_pin = env_dir / "setuptools-pin.txt"
        setuptools_pin.write_text(pin_line(root / BUILD_PINS, "setuptools") + "\n", encoding="utf-8", newline="\n")
        pip = [build_python, "-m", "pip", "install", "--disable-pip-version-check", "--no-deps", "--require-hashes"]
        result = _run(runner, [*pip, "-r", setuptools_pin], "pip install", cwd=root, timeout=PIP_TIMEOUT)
        if result.returncode != 0:
            raise BuildError(f"pip install of setuptools failed: {_last_line(result)}")
        result = _run(runner, [*pip, "--no-build-isolation", "--no-cache-dir", "-r", root / BUILD_PINS], "pip install", cwd=root, timeout=PIP_TIMEOUT)
        if result.returncode != 0:
            raise BuildError(f"pip install of {BUILD_PINS} failed: {_last_line(result)}")
        result = _run(runner, [build_python, "-m", "pip", "check", "--disable-pip-version-check"], "pip check", cwd=root, timeout=PIP_TIMEOUT)
        if result.returncode != 0:
            raise BuildError(f"pip check failed: {_last_line(result)}")
        stamp.write_text(digest + "\n", encoding="ascii")
    result = _run(runner, [build_python, "-m", "pip", "list", "--format=json", "--disable-pip-version-check"], "pip list", cwd=root, timeout=PIP_TIMEOUT)
    try:
        rows = json.loads(result.stdout)
        installed = {_normal(str(row["name"])): str(row["version"]) for row in rows}
    except (ValueError, KeyError, TypeError) as error:
        raise BuildError(f"pip list gave no usable answer: {error}") from error
    for name, version in pins.items():
        if name not in installed:
            raise BuildError(f"build-env does not hold {name} (pinned {version}); delete the build-env folder, then build again", 2)
        if installed[name] != version:
            raise BuildError(f"build-env holds {name} {installed[name]} but {BUILD_PINS} pins {version}; delete the build-env folder, then build again", 2)
    return build_python


def check_c_compiler(output: str) -> None:
    """Nuitka's `nuitka --version` output must say `Version C compiler: cl (cl X.Y).` with X.Y of MIN_MSVC or newer; anything else is a BuildError of code 2."""
    match = COMPILER_RE.search(output)
    line = f"Version C compiler:{match.group(1)}".strip() if match else "no C compiler line"
    cl = COMPILER_CL_RE.fullmatch(match.group(1)) if match else None
    if cl is None or (int(cl.group(1)), int(cl.group(2))) < MIN_MSVC:
        raise BuildError(
            f"Nuitka does not find the Microsoft C++ compiler MSVC 14.3 or newer (it says: {line}); install Visual Studio Build Tools 2022 or newer "
            f'with the "Desktop development with C++" workload, then build again', 2)


# ---- the one download: Dependency Walker ----

class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to an https:// address (Nuitka's own downloader falls back to plain HTTP; this one never does)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError(f"redirect to {newurl} refused: only https:// addresses are followed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_fetch(url: str, max_bytes: int) -> bytes:
    """The bytes of an https:// address, at most max_bytes of them (ValueError for any other address or a longer answer)."""
    if not url.startswith("https://"):
        raise ValueError(f"{url} is not an https:// address")
    opener = urllib.request.build_opener(_HttpsOnlyRedirects)
    with opener.open(url, timeout=60) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"the answer from {url} is longer than {max_bytes} bytes")
    return data


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clear_folder(folder: Path) -> None:
    """Delete every file and folder inside a folder (inside the build's own cache only)."""
    try:
        for entry in folder.iterdir():
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    except OSError as error:
        raise BuildError(f"cannot clear {folder}: {error.strerror or error}") from error


def ensure_dependency_walker(cache_dir: Path, fetch: Callable[[str, int], bytes], expected: str) -> Path:
    """Put the hash-checked Dependency Walker zip where Nuitka looks for it, so Nuitka never downloads or asks.

    The zip is fetched over https only and kept only when its SHA-256 equals `expected`; a cached zip is checked
    again every build, and an unpacked file beside it that differs from the zip's member of the same name is deleted
    (Nuitka unpacks it again from the checked zip). Returns the zip's path; a wrong or failed download is code 2.
    """
    folder = cache_dir.joinpath(*DEPENDS_PARTS)
    target = folder / DEPENDS_ZIP
    data = None
    if target.is_file():
        try:
            cached = target.read_bytes() if target.stat().st_size <= DEPENDS_MAX_BYTES else b""
        except OSError:
            cached = b""
        if _sha256_hex(cached) == expected:
            data = cached
        else:
            _clear_folder(folder)
    if data is None:
        try:
            data = fetch(DEPENDS_URL, DEPENDS_MAX_BYTES)
        except (OSError, ValueError) as error:
            raise BuildError(f"could not download Dependency Walker from {DEPENDS_URL} ({error}); Nuitka needs it once to find the DLLs of the app", 2) from error
        got = _sha256_hex(data)
        if got != expected:
            raise BuildError(f"the Dependency Walker download from {DEPENDS_URL} has SHA-256 {got}, not the pinned {expected}; nothing was kept", 2)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError as error:
            raise BuildError(f"cannot write {target}: {error.strerror or error}") from error
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = {Path(info.filename).name.lower(): archive.read(info) for info in archive.infolist() if not info.is_dir()}
    except (zipfile.BadZipFile, OSError, ValueError) as error:
        raise BuildError(f"the Dependency Walker zip {target} cannot be read: {error}", 2) from error
    try:
        for entry in folder.iterdir():
            expected_bytes = members.get(entry.name.lower())
            if entry.is_file() and expected_bytes is not None and entry.read_bytes() != expected_bytes:
                entry.unlink()
    except OSError as error:
        raise BuildError(f"cannot check the files beside {target}: {error.strerror or error}") from error
    return target


# ---- generated files ----

def module_names(package: Path) -> tuple[str, ...]:
    """The dotted names of every module of the package (the generated _build_info itself left out)."""
    names = []
    for path in sorted(package.rglob("*.py")):
        parts = list(path.relative_to(package.parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        name = ".".join(parts)
        if name != f"{package.name}._build_info":
            names.append(name)
    return tuple(names)


def build_info_text(version: str, scan_hash: str, stamp: str, commit: str, modules: Sequence[str]) -> str:
    return (
        '"""Written by scripts/build_installer.py; not in git."""\n'
        f'VERSION = "{version}"\n'
        f'SCAN_CODE_HASH = "{scan_hash}"\n'
        f'BUILD_STAMP = "{stamp}"\n'
        f'COMMIT = "{commit}"\n'
        f"MODULES = {tuple(modules)!r}\n"
    )


def write_build_info(root: Path, version: str, runner: Runner, code_hash: Callable[[Path], str]) -> Path:
    """Write kicad_lib_manager/_build_info.py; an empty scan hash is a BuildError."""
    package = root / "kicad_lib_manager"
    scan_hash = code_hash(package)
    if not scan_hash or not re.fullmatch(r"[0-9a-f]+", scan_hash):
        raise BuildError("the scan code of the package could not be hashed (empty scan hash), so the compiled app could not reuse a saved scan")
    commit = "unknown"
    try:
        result = runner(["git", "rev-parse", "--short", "HEAD"], cwd=root, timeout=60)
        text = str(result.stdout).strip()
        if result.returncode == 0 and HEX_RE.fullmatch(text):
            commit = text
    except OSError:
        pass
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = package / "_build_info.py"
    path.write_text(build_info_text(version, scan_hash, stamp, commit, module_names(package)), encoding="utf-8", newline="\n")
    return path


def sha256_line(path: Path) -> str:
    """`<hex>  <file name>` and a newline, the format sha256sum -c reads."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return f"{digest.hexdigest()}  {path.name}\n"


def write_sha256(installer: Path) -> Path:
    """Write <installer>.sha256 (ASCII, LF) and return its path."""
    target = installer.with_name(installer.name + ".sha256")
    target.write_bytes(sha256_line(installer).encode("ascii"))
    return target


def read_notes_template(root: Path) -> string.Template:
    """The release notes template; it must fill with the three known placeholders (checked now, before anything is compiled)."""
    try:
        template = string.Template((root / NOTES_TEMPLATE).read_text(encoding="utf-8"))
        template.substitute(version="0.0.0", installer="installer", sha256="0" * 64)
    except (OSError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read {NOTES_TEMPLATE}: {getattr(error, 'strerror', None) or error}", 2) from error
    except (KeyError, ValueError) as error:
        raise BuildError(f"{NOTES_TEMPLATE} holds a placeholder other than $version, $installer and $sha256 ({error!r}); write a literal dollar sign as $$", 2) from error
    return template


def write_release_notes(template: string.Template, installer: Path, version: str, checksum: Path) -> Path:
    """Write dist/release-notes.md next to the installer from the checked template and the checksum file; returns its path."""
    try:
        digest = checksum.read_text(encoding="ascii").split()[0]
        target = installer.with_name(NOTES_NAME)
        text = template.substitute(version=version, installer=installer.name, sha256=digest)
        target.write_bytes(text.encode("utf-8"))
    except (OSError, IndexError, UnicodeDecodeError, KeyError, ValueError) as error:
        raise BuildError(f"cannot write the release notes: {getattr(error, 'strerror', None) or error}") from error
    return target


def default_code_hash(package: Path) -> str:
    """The hash of the package files the scan depends on, from scan_cache of the package being built."""
    import importlib

    sys.path.insert(0, str(package.parent))
    try:
        scan_cache = importlib.import_module(f"{package.name}.scan_cache")
        return scan_cache._code_signature_of(package)
    finally:
        try:
            sys.path.remove(str(package.parent))
        except ValueError:
            pass


# ---- the build ----

def _remove_outputs(installer: Path | None) -> None:
    if installer is None:
        return
    for path in (installer, installer.with_name(installer.name + ".sha256"), installer.with_name(NOTES_NAME)):
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            raise BuildError(f"cannot remove {path}: {error.strerror or error}") from error


def _remove_tree(path: Path) -> None:
    try:
        if path.exists():
            shutil.rmtree(path)
    except OSError as error:
        raise BuildError(f"cannot remove {path}: {error.strerror or error}") from error


def check_frozen_notices(app_dir: Path) -> None:
    """Every notice file must be inside the compiled app, in a folder named notices."""
    for name in NOTICE_FILES:
        found = [p for p in app_dir.rglob(name) if p.parent.name == "notices" and p.is_file() and p.stat().st_size > 0]
        if not found:
            raise BuildError(f"the compiled app does not hold {name} in its notices folder; check the --include-data options of packaging/nuitka-options.txt")


def uninstall_list_for(files: Sequence[PurePath], folders: Sequence[PurePath] = ()) -> str:
    """The NSIS text of the uninstall list: one `Delete` per file, then one non-recursive `RMDir` per folder, deepest first.

    Paths are relative to the app folder. A name NSIS cannot take safely, or no file at all, is a BuildError of code 1.
    """
    if not files:
        raise BuildError("the compiled app folder holds no file, so there is nothing for the uninstaller to remove")
    wanted = {PurePath(*rel.parts) for rel in files}
    listed = {PurePath(*folder.parts) for folder in folders} | {parent for rel in wanted for parent in rel.parents if parent.parts}
    for rel in sorted(wanted | listed):
        shown = "\\".join(rel.parts)
        if NSIS_UNSAFE.search(shown):
            raise BuildError(f"a file name NSIS cannot take safely: {shown!r}")
    lines = ["; written by scripts/build_installer.py from the compiled app folder; do not edit"]
    # concatenation, never an f-string with a backslash before a brace: the path separator is a backslash in NSIS
    lines += ['Delete "$INSTDIR\\' + "\\".join(rel.parts) + '"' for rel in sorted(wanted)]
    lines += ['RMDir "$INSTDIR\\' + "\\".join(folder.parts) + '"' for folder in sorted(listed, key=lambda f: (-len(f.parts), f.parts))]
    return "\n".join(lines) + "\n"


def uninstall_list_text(app_dir: Path) -> str:
    """The uninstall list of a compiled app folder (see uninstall_list_for)."""
    found = list(app_dir.rglob("*"))
    files = [path.relative_to(app_dir) for path in found if path.is_file()]
    folders = [path.relative_to(app_dir) for path in found if path.is_dir()]
    return uninstall_list_for(files, folders)


def write_uninstall_list(app_dir: Path, target: Path) -> Path:
    """Write the uninstall list to target (UTF-8, LF line ends) and return it."""
    text = uninstall_list_text(app_dir)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    except OSError as error:
        raise BuildError(f"cannot write {target}: {error.strerror or error}") from error
    return target


def _run_selftests(runner: Runner, exe: Path, work: Path, build_dir: Path, environ: Mapping[str, str]) -> None:
    """The compiled --selftest twice on one folder; the second run must reuse the first run's saved scan."""
    _remove_tree(work)
    try:
        for number, extra in ((1, []), (2, ["--selftest-expect-reuse"])):
            report = build_dir / f"selftest-{number}.txt"
            report.unlink(missing_ok=True)
            result = _run(runner, [exe, "--selftest", "--selftest-dir", work, "--selftest-report", report, *extra], "the compiled selftest", env=dict(environ), timeout=SELFTEST_TIMEOUT)
            try:
                lines = [line.strip() for line in report.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
            except OSError:
                lines = []
            line = lines[0] if lines else _last_line(result)
            if result.returncode != 0 or not line.startswith("selftest passed:"):
                raise BuildError(f"the compiled selftest (run {number} of 2) failed: {line}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _build(args, root: Path, runner: Runner, environ: Mapping[str, str], code_hash: Callable[[Path], str], python: str, state: dict,
           fetch: Callable[[str, int], bytes]) -> int:
    version = check_version(root)
    state["installer"] = root / "dist" / INSTALLER_NAME.format(version=version)
    if args.expect_tag is not None and args.expect_tag != f"v{version}":
        raise BuildError(f"The tag {args.expect_tag} does not match the app version {version} in kicad_lib_manager/_version.py: tag the commit as v{version}.", 2)
    pins = read_pins(root / BUILD_PINS)
    check_dev_pin(pins, root)
    pin_line(root / BUILD_PINS, "setuptools")
    check_notices(root)
    options = read_nuitka_options(root / NUITKA_OPTIONS)
    makensis = None
    notes = None
    if not args.no_installer:
        makensis = find_makensis(environ)
        if makensis is None:
            raise BuildError("makensis was not found; install NSIS 3 (for example with choco install nsis) or set the MAKENSIS variable to makensis.exe", 2)
        notes = read_notes_template(root)
    build_dir, dist = root / "build", root / "dist"
    if args.clean:
        _remove_tree(build_dir)
        _remove_tree(dist)
    installer = state["installer"]
    _remove_outputs(installer)
    build_python = ensure_build_env(root, runner, python, pins)
    build_dir.mkdir(exist_ok=True)
    info = root / "kicad_lib_manager" / "_build_info.py"
    nuitka_env = {**environ, "PYTHONDONTWRITEBYTECODE": "1", "NUITKA_CACHE_DIR": str(root / NUITKA_CACHE)}
    # Nuitka needs MSVC 14.3 or newer; the options file's --msvc=latest takes the newest installed MSVC and never falls back
    # to downloading MinGW, so refuse before anything is compiled when Nuitka reports another compiler
    result = _run(runner, [build_python, "-m", "nuitka", "--version"], "Nuitka", cwd=root, env=nuitka_env, timeout=VERSION_TIMEOUT)
    if result.returncode != 0:
        raise BuildError(f"Nuitka could not start: {_last_line(result)}")
    check_c_compiler(f"{result.stdout}\n{result.stderr}")
    ensure_dependency_walker(root / NUITKA_CACHE, fetch, DEPENDS_SHA256)
    built = root / NUITKA_OUTPUT / f"{APP_EXE}.dist"
    _remove_tree(built)
    try:
        write_build_info(root, version, runner, code_hash)
        result = _run(runner, nuitka_command(build_python, options, version), "Nuitka", cwd=root, env=nuitka_env, timeout=FREEZE_TIMEOUT)
    finally:
        info.unlink(missing_ok=True)
    if result.returncode != 0:
        (root / CRASH_REPORT).unlink(missing_ok=True)
        raise BuildError(f"Nuitka failed (exit {result.returncode}): {_last_line(result)}")
    if not (built / f"{APP_EXE}.exe").is_file():
        raise BuildError(f"Nuitka did not write {APP_EXE}.exe")
    app_dir = dist / APP_EXE
    exe = app_dir / f"{APP_EXE}.exe"
    _remove_tree(app_dir)
    try:
        dist.mkdir(exist_ok=True)
        shutil.move(str(built), str(app_dir))
    except OSError as error:
        raise BuildError(f"cannot move {built} to {app_dir}: {error.strerror or error}") from error
    check_frozen_notices(app_dir)
    _run_selftests(runner, exe, build_dir / "selftest", build_dir, environ)
    if args.no_installer:
        print(f"Compiled app: {app_dir}")
        return 0
    uninstall_list = write_uninstall_list(app_dir, root / UNINSTALL_LIST)
    result = _run(runner, [makensis, "/V2", f"/DAPPVERSION={version}", f"/DDISTDIR={app_dir}", f"/DOUTDIR={dist}", f"/DUNINSTALL_LIST={uninstall_list}",
                           root / "packaging" / "installer.nsi"], "makensis", cwd=root / "packaging", env=dict(environ), timeout=MAKENSIS_TIMEOUT)
    if result.returncode != 0:
        raise BuildError(f"makensis failed (exit {result.returncode}): {_last_line(result)}")
    if not installer.is_file():
        raise BuildError(f"makensis did not write the installer {installer.name}")
    checksum = write_sha256(installer)
    notes_file = write_release_notes(notes, installer, version, checksum)
    print(f"Installer: {installer} ({installer.stat().st_size / (1024 * 1024):.1f} MB)")
    print(f"SHA-256:   {checksum}")
    print(f"Notes:     {notes_file}")
    return 0


def main(argv: Sequence[str] | None = None, *, root: Path = REPO_ROOT, runner: Runner | None = None,
         environ: Mapping[str, str] | None = None, code_hash: Callable[[Path], str] | None = None,
         python: str = sys.executable, fetch: Callable[[str, int], bytes] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="build_installer.py", description="Build the compiled app and the Windows installer.")
    parser.add_argument("--no-installer", action="store_true", help="compile the app and run the compiled selftest only; no makensis needed")
    parser.add_argument("--clean", action="store_true", help="delete build/ and dist/ before the build")
    parser.add_argument("--expect-tag", metavar="TAG", help="refuse (exit code 2) unless TAG is v<version> of kicad_lib_manager/_version.py; the release workflow passes the pushed tag")
    parser.add_argument("--print-version", action="store_true", help="print the app version and nothing else (no check, no command)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else 2
    state: dict = {"installer": None}
    try:
        if args.print_version:
            print(read_version(Path(root)))
            return 0
        return _build(args, Path(root), runner or default_runner, os.environ if environ is None else environ, code_hash or default_code_hash, python, state, fetch or default_fetch)
    except BuildError as error:
        message, code = str(error), error.code
    except OSError as error:
        message, code = f"{error.strerror or error}", 1
    try:
        _remove_outputs(state["installer"])
    except BuildError:
        pass
    print(f"build_installer: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
