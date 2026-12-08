"""Made-up sample data for the Library Catalog pictures: KiCad's add-on list, KiCad's own settings and its add-on folder.

The packages are the ones of an invented author (Alex Example) at example.org: nothing here is a real package, and nothing
reads a real folder. ``write_kicad_world`` writes KiCad's settings folder, its list of installed add-ons and the add-on
folders of the installed packages below one folder; ``listings`` is what KiCad's add-on list would hold.
"""

import hashlib
import json
from pathlib import Path

import sample

# (identifier, name, licence, description, newest version, installed version or None, pinned)
PACKAGES = (
    ("com.github.example.connectors", "Example Connectors", "MIT", "Headers, USB and board-to-board connectors", "2.1.0", "2.0.0", False),
    ("com.github.example.passives", "Example Passives", "CC0-1.0", "Resistors, capacitors and inductors", "1.2.0", "1.2.0", False),
    ("com.github.example.power", "Example Power Parts", "CC-BY-4.0", "Regulators, converters and protection", "0.9.0", "0.9.0", True),
    ("com.github.example.sensors", "Example Sensors", "CC-BY-SA-4.0", "Temperature, pressure and motion sensors", "1.0.0", None, False),
    ("com.github.example.rf", "Example RF Modules", "CC-BY-4.0", "Radio modules and antennas", "1.4.0", None, False),
)
OFFICIAL_URL = "https://repository.kicad.org/repository.json"
OFFICIAL_ID = hashlib.sha256(OFFICIAL_URL.encode("utf-8")).hexdigest()[:16]
VERSION = "10.0"

SYMBOL = """(kicad_symbol_lib
  (version 20231120)
  (generator "kicad_symbol_editor")
  (generator_version "8.0")
  (symbol "R_Example"
    (property "Reference" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
    (property "Value" "R_Example" (at 0 -2 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "PCM_Example:R_0603" (at 0 -4 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "R_Example_1_1"
      (pin passive line (at 0 3.81 270) (length 1.27)
        (name "~" (effects (font (size 1.27 1.27))))
        (number "1" (effects (font (size 1.27 1.27)))))
      (pin passive line (at 0 -3.81 90) (length 1.27)
        (name "~" (effects (font (size 1.27 1.27))))
        (number "2" (effects (font (size 1.27 1.27)))))
    )
  )
)
"""
FOOTPRINT = """(footprint "R_0603"
  (version 20240108)
  (generator "pcbnew")
  (layer "F.Cu")
  (pad "1" smd rect (at -0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Paste" "F.Mask"))
  (pad "2" smd rect (at 0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Paste" "F.Mask"))
)
"""


def version_entry(version: str) -> dict:
    """One version of a package as KiCad's list writes it."""
    return {
        "version": version, "status": "stable", "kicad_version": "6.0", "download_url": "https://example.org/package.zip",
        "download_sha256": "0" * 64, "download_size": 480_000, "install_size": 1_300_000,
    }


def package(identifier: str, name: str, licence: str, description: str, version: str) -> dict:
    """A package shaped like KiCad's add-on list."""
    return {
        "$schema": "https://go.kicad.org/pcm/schemas/v1", "name": name, "description": description,
        "description_full": description, "identifier": identifier, "type": "library",
        "author": {"name": sample.PERSON, "contact": {"web": "https://example.com/alex"}}, "license": licence,
        "resources": {"Github": "https://github.com/example/" + identifier.rsplit(".", 1)[1]},
        "versions": [version_entry(version)],
    }


def listings():
    """What KiCad's add-on list holds: the listings the catalog reads (made by the app's own reader)."""
    from kicad_lib_manager.catalog import addons

    document = {"packages": [package(i, n, lic, d, v) for i, n, lic, d, v, _installed, _pinned in PACKAGES]}
    found = addons.parse_packages(json.dumps(document).encode("utf-8"))
    if not isinstance(found, tuple):
        raise RuntimeError(f"the sample add-on list was not read: {found}")
    return found


def _folder(identifier: str) -> str:
    return identifier.replace(".", "_")


def write_kicad_world(base: Path) -> tuple[Path, Path]:
    """Write KiCad's settings (``base/10.0``), its list of installed add-ons and their folders; returns (settings, add-on folder)."""
    settings = Path(base) / "config" / VERSION
    third = Path(base) / "3rdparty"
    settings.mkdir(parents=True, exist_ok=True)
    third.mkdir(parents=True, exist_ok=True)
    common = {"environment": {"vars": {"KICAD10_3RD_PARTY": third.as_posix()}}}
    (settings / "kicad_common.json").write_text(json.dumps(common, indent=2) + "\n", encoding="utf-8", newline="\n")
    entries = []
    for identifier, name, licence, description, version, installed, pinned in PACKAGES:
        if installed is None:
            continue
        saved = package(identifier, name, licence, description, installed)
        saved.pop("$schema")
        entries.append({
            "current_version": installed, "install_timestamp": 1_795_000_000, "package": saved, "pinned": pinned,
            "repository_id": OFFICIAL_ID, "repository_name": "KiCad official repository",
        })
        folder = _folder(identifier)
        for kind, rest, text in (
            ("symbols", f"{name.replace(' ', '_')}.kicad_sym", SYMBOL),
            ("footprints", f"{name.replace(' ', '_')}.pretty/R_0603.kicad_mod", FOOTPRINT),
        ):
            target = third / kind / folder / rest
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
    entries.sort(key=lambda entry: entry["package"]["identifier"])
    text = json.dumps({"packages": entries}, indent=4, ensure_ascii=False, sort_keys=True) + "\n"
    (settings / "installed_packages.json").write_text(text, encoding="utf-8", newline="\n")
    return settings, third
