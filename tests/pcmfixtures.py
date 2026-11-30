"""Helpers for the tests of KiCad's add-on way (Phase 17, plan 17-28; plain helper module, not collected).

No git and no network: a package zip is built with zipfile (under 1 MB), KiCad's settings folder is written into
a tmp folder, and the fetch of a download is a stand-in that copies the zip. Nothing here names a real folder.
"""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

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
    sha256: str,
    size: int,
    install_size: int,
    version: str = "1.0.0",
    status: str = "stable",
    kicad_version: str = "6.0",
    license: str = "CC-BY-4.0",
    resources: dict[str, str] | None = None,
    extra_versions: tuple[dict, ...] = (),
) -> dict:
    """A package dict shaped like KiCad's add-on list, with the first version pointing at the fake zip."""
    first = {
        "version": version,
        "status": status,
        "kicad_version": kicad_version,
        "download_url": "https://example.org/demo.zip",
        "download_sha256": sha256,
        "download_size": size,
        "install_size": install_size,
    }
    return {
        "$schema": "https://go.kicad.org/pcm/schemas/v1",
        "name": name,
        "description": "A demo library",
        "description_full": "A demo library for the tests",
        "identifier": identifier,
        "type": "library",
        "author": {"name": "Ada Lovelace", "contact": {"web": "https://example.org/ada"}},
        "license": license,
        "resources": resources if resources is not None else {"Github": "https://github.com/acme/demo-lib"},
        "versions": [first, *extra_versions],
    }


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
