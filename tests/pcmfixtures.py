"""Helpers for the tests of KiCad's add-on way (Phase 17, plan 17-28; plain helper module, not collected).

No git and no network: a package zip is built with zipfile (under 1 MB), KiCad's settings folder is written into
a tmp folder, and the fetch of a download is a stand-in that copies the zip. Nothing here names a real folder.
"""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace

import catalogfixtures

OFFICIAL_URL = "https://repository.kicad.org/repository.json"


def _default_files(identifier: str) -> dict[str, bytes]:
    folder = identifier.replace(".", "_")
    symbol = catalogfixtures.SYMBOL_TEXT.replace('"Demo:R_0603"', '"PCM_Demo:R_0603"')
    footprint = catalogfixtures.FOOTPRINT_TEXT.rstrip().removesuffix(")")
    footprint += f'  (model "${{KICAD10_3RD_PARTY}}/3dmodels/{folder}/R_0603.step")\n)\n'
    return {
        "symbols/Demo.kicad_sym": symbol.encode("utf-8"),
        "footprints/Demo.pretty/R_0603.kicad_mod": footprint.encode("utf-8"),
        "3dmodels/R_0603.step": b"ISO-10303-21;\nEND-ISO-10303-21;\n",
        "resources/icon.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16,
        "metadata.json": json.dumps({"identifier": identifier}).encode("utf-8"),
    }


def make_pcm_zip(
    path: Path,
    identifier: str,
    files: dict[str, bytes | str] | None = None,
    *,
    extra: dict[str, bytes | str] | None = None,
) -> tuple[str, int, int]:
    """Write a package zip and return (sha256 of the zip, its size, the sum of its uncompressed sizes)."""
    content: dict[str, bytes | str] = dict(_default_files(identifier) if files is None else files)
    content.update(extra or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in content.items():
            archive.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)
    with zipfile.ZipFile(path) as archive:
        install_size = sum(info.file_size for info in archive.infolist())
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data), install_size


def make_package(
    identifier: str,
    *,
    name: str = "Demo Library",
    sha256: str = "",
    size: int = 0,
    install_size: int = 0,
    version: str = "1.0.0",
    status: str = "stable",
    kicad_version: str = "6.0",
    license: str = "CC-BY-4.0",
    resources: dict[str, str] | None = None,
    extra_versions: tuple[dict, ...] = (),
    versions: list[dict] | None = None,
    package_type: str = "library",
    keep_on_update: list[str] | None = None,
) -> dict:
    """A package dict shaped like KiCad's add-on list, with the first version pointing at the fake zip.

    versions, when given, replaces the first version and extra_versions (build them with version_entry).
    """
    first = {
        "version": version,
        "status": status,
        "kicad_version": kicad_version,
        "download_url": "https://example.org/demo.zip",
        "download_sha256": sha256,
        "download_size": size,
        "install_size": install_size,
    }
    package = {
        "$schema": "https://go.kicad.org/pcm/schemas/v1",
        "name": name,
        "description": "A demo library",
        "description_full": "A demo library for the tests",
        "identifier": identifier,
        "type": package_type,
        "author": {"name": "Ada Lovelace", "contact": {"web": "https://example.org/ada"}},
        "license": license,
        "resources": resources if resources is not None else {"Github": "https://github.com/acme/demo-lib"},
        "versions": list(versions) if versions is not None else [first, *extra_versions],
    }
    if keep_on_update is not None:
        package["keep_on_update"] = keep_on_update
    return package


def version_entry(
    version: str,
    *,
    sha256: str = "",
    size: int = 0,
    install_size: int = 0,
    status: str = "stable",
    kicad_version: str = "6.0",
    url: str = "https://example.org/demo.zip",
    **extra,
) -> dict:
    """One version of a package as KiCad's list writes it; a sha256 of '' leaves the check value out."""
    entry = {"version": version, "status": status, "kicad_version": kicad_version, "download_url": url}
    if sha256:
        entry["download_sha256"] = sha256
    entry["download_size"] = size
    entry["install_size"] = install_size
    entry.update(extra)
    return entry


def library_files(
    identifier: str,
    symbols: tuple[str, ...] = ("Demo",),
    footprints: tuple[str, ...] = ("Demo",),
    *,
    marker: str = "1.0",
) -> dict[str, bytes]:
    """The files of a package zip with these symbol and footprint libraries; resources/version.txt holds marker."""
    folder = identifier.replace(".", "_")
    files: dict[str, bytes] = {}
    for stem in symbols:
        text = catalogfixtures.SYMBOL_TEXT.replace('"Demo:R_0603"', f'"PCM_{footprints[0] if footprints else stem}:R_0603"')
        files[f"symbols/{stem}.kicad_sym"] = text.encode("utf-8")
    for stem in footprints:
        footprint = catalogfixtures.FOOTPRINT_TEXT.rstrip().removesuffix(")")
        footprint += f'  (model "${{KICAD10_3RD_PARTY}}/3dmodels/{folder}/R_0603.step")\n)\n'
        files[f"footprints/{stem}.pretty/R_0603.kicad_mod"] = footprint.encode("utf-8")
    files["3dmodels/R_0603.step"] = b"ISO-10303-21;\nEND-ISO-10303-21;\n"
    files["resources/icon.png"] = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    files["resources/version.txt"] = marker.encode("utf-8")
    files["metadata.json"] = json.dumps({"identifier": identifier}).encode("utf-8")
    return files


def place_folders(third_party: Path, identifier: str, files: dict[str, bytes]) -> None:
    """Write the files of a package zip into the add-on folder as KiCad unpacks them: <kind>/<id with . as _>/<rest>."""
    folder = identifier.replace(".", "_")
    for name, data in files.items():
        kind, _, rest = name.partition("/")
        if not rest:
            continue  # a file in the zip root (metadata.json) is never unpacked
        target = Path(third_party) / kind / folder / rest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


OFFICIAL_ID = hashlib.sha256(OFFICIAL_URL.encode("utf-8")).hexdigest()[:16]


def installed_entry(
    package: dict,
    version: str,
    *,
    pinned: bool = False,
    repository_id: str = OFFICIAL_ID,
    repository_name: str = "KiCad official repository",
    timestamp: int = 1700000000,
) -> dict:
    """An entry of installed_packages.json as KiCad writes it (the package without $schema)."""
    saved = {key: value for key, value in package.items() if key != "$schema"}
    return {
        "current_version": version,
        "install_timestamp": timestamp,
        "package": saved,
        "pinned": pinned,
        "repository_id": repository_id,
        "repository_name": repository_name,
    }


def free_space(free_bytes: int):
    """A stand-in for shutil.disk_usage that reports free_bytes free on every folder it is asked about."""

    def usage(path):
        usage.calls.append(Path(path))
        return SimpleNamespace(total=max(free_bytes, 1) * 2, used=max(free_bytes, 1), free=free_bytes)

    usage.calls = []
    return usage


def _record_text(entries: list[dict], eol: str) -> str:
    ordered = sorted(entries, key=lambda entry: entry["package"]["identifier"])  # KiCad keeps its list sorted
    text = json.dumps({"packages": ordered}, indent=4, ensure_ascii=False, sort_keys=True) + "\n"
    return text.replace("\n", eol)


def make_kicad_config(
    base: Path,
    version: str = "10.0",
    *,
    pcm: dict | None = None,
    installed: list[dict] | None = None,
    third_party: Path | None = None,
    eol: str = "\r\n",
) -> Path:
    """Write a KiCad settings folder <base>/<version> and return it.

    kicad_common.json always (with KICAD<major>_3RD_PARTY when third_party is given), kicad.json only when pcm is
    given, installed_packages.json only when installed is not None (rendered like KiCad does).
    """
    folder = Path(base) / version
    folder.mkdir(parents=True, exist_ok=True)
    major = version.split(".")[0]
    common: dict = {"environment": {"vars": None}}
    if third_party is not None:
        common["environment"]["vars"] = {f"KICAD{major}_3RD_PARTY": str(third_party).replace("\\", "/")}
        Path(third_party).mkdir(parents=True, exist_ok=True)
    (folder / "kicad_common.json").write_text(json.dumps(common, indent=2) + "\n", encoding="utf-8", newline="")
    if pcm is not None:
        (folder / "kicad.json").write_text(json.dumps({"pcm": pcm}, indent=2) + "\n", encoding="utf-8", newline="")
    if installed is not None:
        (folder / "installed_packages.json").write_bytes(_record_text(installed, eol).encode("utf-8"))
    return folder


def fake_fetch(zip_path: Path):
    """A fetch callable that copies zip_path to the destination and records its calls in .calls."""

    def fetch(url, dest, *, sha256, max_bytes, progress=None, cancel=None):
        fetch.calls.append({"url": url, "dest": Path(dest), "sha256": sha256, "max_bytes": max_bytes})
        shutil.copyfile(zip_path, dest)
        return None

    fetch.calls = []
    return fetch
