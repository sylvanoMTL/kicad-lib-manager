#!/usr/bin/env python3
"""The one local build command: freeze KiCad Library Manager with PyInstaller and compile the NSIS installer.

Usage:
    env/Scripts/python.exe scripts/build_installer.py [--no-installer] [--clean]

Steps (each one stops the build with one plain line when it fails):
    1. Check the prerequisites before anything runs: kicad_lib_manager/_version.py equals pyproject.toml,
       requirements-build.txt holds exact name==version pins that match the dev pin of requirements.txt,
       LICENSE and every notice file of the app exist and are not empty, and makensis can be found
       (not with --no-installer).
    2. Prepare the pinned build environment build-env/ (never the project's env/): create it, install
       requirements-build.txt with --no-deps, run pip check, and compare what pip list shows with the pins.
    3. Write kicad_lib_manager/_build_info.py (git-ignored, deleted again after the freeze) and
       build/version_info.txt.
    4. Freeze the app from packaging/kicad_lib_manager.spec into dist/KiCadLibraryManager/ and check that
       the frozen app holds every notice file.
    5. Run the frozen --selftest twice on one folder; the second run must reuse the first run's saved scan.
    6. Compile packaging/installer.nsi into dist/KiCad-Library-Manager-<version>-setup.exe.
    7. Write <installer>.sha256 and print the two paths and the installer size.

--no-installer stops after step 5 (no makensis needed). --clean deletes build/ and dist/ first.
An installer or checksum of an earlier run is removed before the build starts and again when the build fails,
so a failed run never leaves a file under the final installer name.

Exit codes: 0 built; 1 a build step failed (PyInstaller, the frozen selftest, makensis, an empty scan hash,
pip); 2 a prerequisite is missing or wrong (version mismatch, a pin that is not exact or differs from the dev
pin or from what build-env holds, a missing notice file, no makensis).
Standard library only.
"""

import argparse
import ast
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_EXE = "KiCadLibraryManager"
INSTALLER_NAME = "KiCad-Library-Manager-{version}-setup.exe"
# The same tuple as kicad_lib_manager/notices.py (a test keeps them equal); this script reads no package module
NOTICE_FILES = ("LICENSE", "THIRD-PARTY-NOTICES.txt", "LGPL-3.0.txt", "GPL-3.0.txt", "PYTHON-LICENSE.txt")
BUILD_PINS = "requirements-build.txt"
SELFTEST_TIMEOUT = 300
PIP_TIMEOUT = 900
FREEZE_TIMEOUT = 1800
MAKENSIS_TIMEOUT = 600
STAMP_NAME = "requirements-build.sha256"
VERSION_RE = re.compile(r"\d+\.\d+\.\d+")
PIN_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)")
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
    """{name: version} of a pins file; comments and blank lines are skipped, every other line must be name==version."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise BuildError(f"cannot read {path.name}: {error}", 2) from error
    pins: dict[str, str] = {}
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        match = PIN_RE.fullmatch(text)
        if match is None:
            raise BuildError(f"{path.name} holds {text!r}, which is not an exact name==version pin", 2)
        pins[_normal(match.group(1))] = match.group(2)
    return pins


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
    """Run a command and return the CompletedProcess; never raises for a failing command or a timeout."""
    try:
        return subprocess.run(
            list(argv), cwd=cwd, env=None if env is None else dict(env), timeout=timeout,
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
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
        result = _run(runner, [build_python, "-m", "pip", "install", "--disable-pip-version-check", "--no-deps", "-r", root / BUILD_PINS], "pip install", cwd=root, timeout=PIP_TIMEOUT)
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
        raise BuildError("the scan code of the package could not be hashed (empty scan hash), so the frozen app could not reuse a saved scan")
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


def version_info_text(version: str) -> str:
    """The PyInstaller VSVersionInfo literal for the exe's version resource."""
    numbers = tuple(int(part) for part in version.split(".")) + (0,)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={numbers},
    prodvers={numbers},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'sylvanoMTL'),
        StringStruct('FileDescription', 'KiCad Library Manager'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', 'KiCadLibraryManager'),
        StringStruct('LegalCopyright', 'MIT licence; see Help > About > Licences'),
        StringStruct('OriginalFilename', 'KiCadLibraryManager.exe'),
        StringStruct('ProductName', 'KiCad Library Manager'),
        StringStruct('ProductVersion', '{version}')])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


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
    for path in (installer, installer.with_name(installer.name + ".sha256")):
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
    """Every notice file must be inside the frozen app, in a folder named notices."""
    for name in NOTICE_FILES:
        found = [p for p in app_dir.rglob(name) if p.parent.name == "notices" and p.is_file() and p.stat().st_size > 0]
        if not found:
            raise BuildError(f"the frozen app does not hold {name} in its notices folder; check the datas of packaging/kicad_lib_manager.spec")


def _run_selftests(runner: Runner, exe: Path, work: Path, build_dir: Path, environ: Mapping[str, str]) -> None:
    """The frozen --selftest twice on one folder; the second run must reuse the first run's saved scan."""
    _remove_tree(work)
    try:
        for number, extra in ((1, []), (2, ["--selftest-expect-reuse"])):
            report = build_dir / f"selftest-{number}.txt"
            report.unlink(missing_ok=True)
            result = _run(runner, [exe, "--selftest", "--selftest-dir", work, "--selftest-report", report, *extra], "the frozen selftest", env=dict(environ), timeout=SELFTEST_TIMEOUT)
            try:
                lines = [line.strip() for line in report.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
            except OSError:
                lines = []
            line = lines[0] if lines else _last_line(result)
            if result.returncode != 0 or not line.startswith("selftest passed:"):
                raise BuildError(f"the frozen selftest (run {number} of 2) failed: {line}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _build(args, root: Path, runner: Runner, environ: Mapping[str, str], code_hash: Callable[[Path], str], python: str, state: dict) -> int:
    version = check_version(root)
    state["installer"] = root / "dist" / INSTALLER_NAME.format(version=version)
    pins = read_pins(root / BUILD_PINS)
    check_dev_pin(pins, root)
    check_notices(root)
    makensis = None
    if not args.no_installer:
        makensis = find_makensis(environ)
        if makensis is None:
            raise BuildError("makensis was not found; install NSIS 3 (for example with choco install nsis) or set the MAKENSIS variable to makensis.exe", 2)
    build_dir, dist = root / "build", root / "dist"
    if args.clean:
        _remove_tree(build_dir)
        _remove_tree(dist)
    installer = state["installer"]
    _remove_outputs(installer)
    build_python = ensure_build_env(root, runner, python, pins)
    build_dir.mkdir(exist_ok=True)
    (build_dir / "version_info.txt").write_text(version_info_text(version), encoding="utf-8", newline="\n")
    info = root / "kicad_lib_manager" / "_build_info.py"
    freeze_env = {**environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        write_build_info(root, version, runner, code_hash)
        spec = root / "packaging" / "kicad_lib_manager.spec"
        result = _run(runner, [build_python, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", dist, "--workpath", build_dir / "pyinstaller", spec], "PyInstaller", cwd=root, env=freeze_env, timeout=FREEZE_TIMEOUT)
    finally:
        info.unlink(missing_ok=True)
    app_dir = dist / APP_EXE
    exe = app_dir / f"{APP_EXE}.exe"
    if result.returncode != 0:
        raise BuildError(f"PyInstaller failed (exit {result.returncode}): {_last_line(result)}")
    if not exe.is_file():
        raise BuildError(f"PyInstaller did not write {exe.name}")
    check_frozen_notices(app_dir)
    _run_selftests(runner, exe, build_dir / "selftest", build_dir, environ)
    if args.no_installer:
        print(f"Frozen app: {app_dir}")
        return 0
    result = _run(runner, [makensis, "/V2", f"/DAPPVERSION={version}", f"/DDISTDIR={app_dir}", f"/DOUTDIR={dist}", root / "packaging" / "installer.nsi"], "makensis", cwd=root / "packaging", env=dict(environ), timeout=MAKENSIS_TIMEOUT)
    if result.returncode != 0:
        raise BuildError(f"makensis failed (exit {result.returncode}): {_last_line(result)}")
    if not installer.is_file():
        raise BuildError(f"makensis did not write the installer {installer.name}")
    checksum = write_sha256(installer)
    print(f"Installer: {installer} ({installer.stat().st_size / (1024 * 1024):.1f} MB)")
    print(f"SHA-256:   {checksum}")
    return 0


def main(argv: Sequence[str] | None = None, *, root: Path = REPO_ROOT, runner: Runner | None = None,
         environ: Mapping[str, str] | None = None, code_hash: Callable[[Path], str] | None = None,
         python: str = sys.executable) -> int:
    parser = argparse.ArgumentParser(prog="build_installer.py", description="Build the frozen app and the Windows installer.")
    parser.add_argument("--no-installer", action="store_true", help="freeze the app and run the frozen selftest only; no makensis needed")
    parser.add_argument("--clean", action="store_true", help="delete build/ and dist/ before the build")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else 2
    state: dict = {"installer": None}
    try:
        return _build(args, Path(root), runner or default_runner, os.environ if environ is None else environ, code_hash or default_code_hash, python, state)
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
