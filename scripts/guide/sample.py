"""Made-up sample data for the pictures of the User Guide: a small collection, a KiCad project and well-known parts.

Nothing here reads a real folder. Every function writes only below the folder it is given. The names are the neutral
ones the pictures may show (privacy.py): the collection ``Example_Parts``, the person ``Alex Example``, the domain
example.com and addresses at github.com/example.
"""

import os
import subprocess
from pathlib import Path

# What a window shows instead of its real (temporary) folder: a neutral sample folder (privacy.py allows it)
SHOWN_COLLECTION = "C:\\KiCad\\Example_Parts"
SHOWN_PROJECT = "C:\\KiCad\\Projects\\Example_Board"
# The app keeps its backups in its own folder outside every collection (a neutral form of the real place)
SHOWN_BACKUPS = "C:\\KiCad\\Bak"
SHOWN_REMOTE = "https://github.com/example/example-parts"
PERSON = "Alex Example"
PERSON_EMAIL = "alex@example.com"

_EFFECTS = "(effects (font (size 1.27 1.27)))"
_HIDE = "(effects (font (size 1.27 1.27)) hide)"

# (library, symbol, manufacturer, description, footprint, model, datasheet)
PARTS = (
    ("Atomic_Amplifier_Operational", "LM324N", "Texas Instruments", "Quad operational amplifier, DIP-14",
     "DIP-14_W7.62mm", "LM324N.step", "https://www.ti.com/lit/ds/symlink/lm324.pdf"),
    ("Atomic_Amplifier_Operational", "LM358N", "Texas Instruments", "Dual operational amplifier, DIP-8",
     "DIP-8_W7.62mm", "DIP-8_W7.62mm.step", "https://www.ti.com/lit/ds/symlink/lm358.pdf"),
    ("Atomic_Comparator", "LM393DR", "Texas Instruments", "Dual differential comparator, SOIC-8",
     "SOIC-8_3.9x4.9mm_P1.27mm", "LM393DR.step", "https://www.ti.com/lit/ds/symlink/lm393.pdf"),
    ("Atomic_Timer", "NE555P", "Texas Instruments", "Precision timer, DIP-8",
     "DIP-8_W7.62mm_LongPads", "DIP-8_W7.62mm.step", "https://www.ti.com/lit/ds/symlink/ne555.pdf"),
    ("Atomic_Regulator_Linear", "TLV70033DDCR", "Texas Instruments", "200 mA LDO regulator, 3.3 V, SOT-23-5",
     "SOT-23-5", "TLV70033DDCR.step", "https://www.ti.com/lit/ds/symlink/tlv700.pdf"),
    ("Atomic_Regulator_Linear", "LM1117-3.3", "Texas Instruments", "800 mA LDO regulator, 3.3 V, SOT-223",
     "SOT-223-3_TabPin2", "LM1117-3.3.step", "https://www.ti.com/lit/ds/symlink/lm1117.pdf"),
)
# A part that breaks the atomic rule: its 3D model is not in the 3DModels folder
BROKEN_PART = "LM393DR"


def symbol_text(name: str, manufacturer: str, description: str, footprint: str, datasheet: str) -> str:
    """One symbol of a KiCad 8 library, with every property the atomic rule asks for."""

    def prop(key: str, value: str, hide: bool, y: int) -> str:
        return f'    (property "{key}" "{value}" (at 0 {y} 0) {_HIDE if hide else _EFFECTS})\n'

    return (
        f'  (symbol "{name}"\n'
        + prop("Reference", "U", False, 6)
        + prop("Value", name, False, -6)
        + prop("Footprint", f"Atomic_Footprints:{footprint}", True, -8)
        + prop("Datasheet", datasheet, True, -10)
        + prop("Description", description, True, -12)
        + prop("MPN", name, True, -14)
        + prop("Manufacturer", manufacturer, True, -16)
        + f'    (symbol "{name}_1_1"\n'
        + '      (pin passive line (at -5.08 2.54 0) (length 2.54)\n'
        + f'        (name "IN" {_EFFECTS})\n        (number "1" {_EFFECTS}))\n'
        + '      (pin passive line (at 5.08 2.54 180) (length 2.54)\n'
        + f'        (name "OUT" {_EFFECTS})\n        (number "2" {_EFFECTS}))\n'
        + "    )\n  )\n"
    )


def footprint_text(name: str, model: str | None) -> str:
    model_block = f'  (model "${{CUSTOM_3DMODEL_DIR}}/{model}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n' if model else ""
    return (
        f'(footprint "{name}"\n  (version 20240108)\n  (generator "pcbnew")\n  (layer "F.Cu")\n'
        '  (pad "1" smd rect (at -0.5 0) (size 0.6 0.6) (layers "F.Cu" "F.Paste" "F.Mask"))\n'
        '  (pad "2" smd rect (at 0.5 0) (size 0.6 0.6) (layers "F.Cu" "F.Paste" "F.Mask"))\n'
        f"{model_block})\n"
    )


def write_collection(folder: Path, *, with_broken_part: bool = True, only: tuple[str, ...] | None = None) -> Path:
    """Write the collection ``folder/Custom`` of the sample parts (with the line ends of a Windows checkout) (symbols, one footprint library, 3D models).

    ``only`` limits it to the parts of these names (a library file then holds just those); every call rewrites the files.
    """
    custom = Path(folder) / "Custom"
    symbols = custom / "Symbols"
    footprints = custom / "Footprints" / "Atomic_Footprints.pretty"
    models = custom / "3DModels"
    for sub in (symbols, footprints, models):
        sub.mkdir(parents=True, exist_ok=True)
    by_library: dict[str, list[tuple]] = {}
    for part in (p for p in PARTS if only is None or p[1] in only):
        by_library.setdefault(part[0], []).append(part)
    for library, parts in by_library.items():
        text = '(kicad_symbol_lib\n  (version 20231120)\n  (generator "kicad_symbol_editor")\n  (generator_version "8.0")\n'
        text += "".join(symbol_text(p[1], p[2], p[3], p[4], p[6]) for p in parts) + ")\n"
        (symbols / f"{library}.kicad_sym").write_text(text, encoding="utf-8", newline="\r\n")
    for _library, symbol, _man, _desc, footprint, model, _ds in (p for p in PARTS if only is None or p[1] in only):
        broken = with_broken_part and symbol == BROKEN_PART
        (footprints / f"{footprint}.kicad_mod").write_text(
            footprint_text(footprint, None if broken else model), encoding="utf-8", newline="\r\n"
        )
        if not broken:
            (models / model).write_bytes(b"ISO-10303-21;\nEND-ISO-10303-21;\n")
    return custom


def write_project(folder: Path, name: str = "Example_Board") -> Path:
    """A KiCad project folder with its .kicad_pro (no library lists yet); returns the .kicad_pro path."""
    project = Path(folder) / name
    project.mkdir(parents=True, exist_ok=True)
    pro = project / f"{name}.kicad_pro"
    pro.write_text('{"meta": {"filename": "' + name + '.kicad_pro", "version": 1}}\n', encoding="utf-8", newline="\n")
    return pro


def git(folder: Path, *args: str) -> str:
    """Run Git in a folder (the process is isolated by surfaces.py: no global or system settings, no network)."""
    done = subprocess.run(
        ["git", "-C", str(folder), *args], capture_output=True, text=True, check=True, timeout=60,
        env={**os.environ, "GIT_AUTHOR_DATE": "2026-11-20T10:00:00", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00"},
    )
    return done.stdout


def make_repository(custom: Path, *, name: str = PERSON, email: str = PERSON_EMAIL) -> None:
    """Make ``custom`` a Git repository on branch main whose signature is the sample person's (local settings only)."""
    git(custom, "init", "-q", "-b", "main")
    if name:
        git(custom, "config", "user.name", name)
    if email:
        git(custom, "config", "user.email", email)


def commit_all(custom: Path, message: str, when: str) -> None:
    """Commit every file of ``custom`` as it is now, dated ``when`` (ISO)."""
    git(custom, "add", "-A")
    subprocess.run(
        ["git", "-C", str(custom), "commit", "-q", "-m", message], capture_output=True, text=True, check=True, timeout=60,
        env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
    )


def commit_all_staged(custom: Path, message: str, when: str) -> None:
    """Commit what is staged in ``custom``, dated ``when`` (ISO)."""
    subprocess.run(
        ["git", "-C", str(custom), "commit", "-q", "-m", message], capture_output=True, text=True, check=True, timeout=60,
        env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
    )


# -- a vendor package for the import window ----------------------------------------------------------------------

# The part of the package the import pictures show: a well-known dual op amp that the sample collection does not hold yet
IMPORT_PART = "NE5532P"
IMPORT_LIBRARY = "Atomic_Amplifier_Operational"
IMPORT_ZIP = "ul_NE5532P.zip"
_IMPORT_FOOTPRINT = "DIP794W45P254L959H508Q8"
_IMPORT_DATASHEET = "https://www.ti.com/lit/ds/symlink/ne5532.pdf"
_IMPORT_DATE = (2026, 12, 2, 9, 12, 48)
# (name, number, side): the pins of a dual op amp in a DIP-8
_IMPORT_PINS = (
    ("1OUT", "1", "L"), ("1IN-", "2", "L"), ("1IN+", "3", "L"), ("VCC-", "4", "L"),
    ("2IN+", "5", "R"), ("2IN-", "6", "R"), ("2OUT", "7", "R"), ("VCC+", "8", "R"),
)


def _crlf(lines: list[str]) -> bytes:
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def vendor_symbol_bytes() -> bytes:
    """The .kicad_sym of the package, in the shape of a vendor download (KiCad 8 syntax, no Description)."""

    def prop(key: str, value: str, at: str, effects: str) -> list[str]:
        return [f'    (property "{key}" "{value}" (at {at})', f"      (effects {effects})", "    )"]

    small = "(font (size 1.27 1.27)) hide"
    lines = [
        '(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor") (generator_version "8.0")',
        f'  (symbol "{IMPORT_PART}" (pin_names (offset 0.254)) (in_bom yes) (on_board yes)',
    ]
    lines += prop("Reference", "U", "0 7.62 0", "(font (size 1.524 1.524))")
    lines += prop("Value", IMPORT_PART, "0 -7.62 0", "(font (size 1.524 1.524))")
    lines += prop("Footprint", _IMPORT_FOOTPRINT, "0 0 0", "(font (size 1.27 1.27) italic) hide")
    lines += prop("Datasheet", _IMPORT_DATASHEET, "0 0 0", "(font (size 1.27 1.27) italic) hide")
    lines += prop("ki_keywords", IMPORT_PART, "0 0 0", small)
    lines += prop("ki_locked", "", "0 0 0", small)
    lines += prop("ki_fp_filters", _IMPORT_FOOTPRINT, "0 0 0", small)
    lines += [
        f'    (symbol "{IMPORT_PART}_1_1"',
        "      (rectangle (start -5.08 -5.08) (end 5.08 5.08)",
        "        (stroke (width 0.254) (type default) (color 0 0 0 0))",
        "        (fill (type background))",
        "      )",
    ]
    left = right = 0
    for name, number, side in _IMPORT_PINS:
        if side == "L":
            x, angle, y, left = -10.16, 0, 3.81 - 2.54 * left, left + 1
        else:
            x, angle, y, right = 10.16, 180, 3.81 - 2.54 * right, right + 1
        lines += [
            f"      (pin unspecified line (at {x:g} {y:g} {angle}) (length 5.08)",
            f'        (name "{name}" (effects (font (size 1.27 1.27))))',
            f'        (number "{number}" (effects (font (size 1.27 1.27))))',
            "      )",
        ]
    lines += ["    )", "  )", ")"]
    return _crlf(lines)


def vendor_footprint_bytes() -> bytes:
    """The .kicad_mod of the package: an eight pad through-hole footprint."""
    lines = [
        f'(footprint "{_IMPORT_FOOTPRINT}" (version 20240108) (generator "pcbnew") (generator_version "8.0")',
        '  (layer "F.Cu")',
        f'  (tags "{IMPORT_PART} DIP-8")',
        "  (attr through_hole)",
        '  (fp_text reference "REF**" (at 0 -6.35 unlocked) (layer F.SilkS)',
        "    (effects (font (size 1 1) (thickness 0.15)))",
        "  )",
        f"  (fp_text value {_IMPORT_FOOTPRINT} (at 0 6.35 unlocked) (layer F.Fab)",
        "    (effects (font (size 1 1) (thickness 0.15)))",
        "  )",
        '  (fp_line (start -3.81 -5.08) (end 3.81 -5.08) (layer "F.SilkS") (width 0.15))',
        '  (fp_line (start 3.81 -5.08) (end 3.81 5.08) (layer "F.SilkS") (width 0.15))',
        '  (fp_line (start 3.81 5.08) (end -3.81 5.08) (layer "F.SilkS") (width 0.15))',
        '  (fp_line (start -3.81 5.08) (end -3.81 -5.08) (layer "F.SilkS") (width 0.15))',
    ]
    for number in range(1, 9):
        left = number <= 4
        x = -3.81 if left else 3.81
        y = -3.81 + 2.54 * (number - 1 if left else 8 - number)
        lines.append(
            f'  (pad "{number}" thru_hole {"rect" if number == 1 else "circle"} (at {x:g} {y:g}) (size 1.6 1.6) '
            '(drill 0.8) (layers *.Cu *.Mask))'
        )
    lines.append(")")
    return _crlf(lines)


def vendor_model_bytes() -> bytes:
    """The .stp of the package: a generic header and a few entities, starting with the ISO magic."""
    return _crlf([
        "ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('sample 3D model'),'2;1');",
        f"FILE_NAME('{IMPORT_PART}','2026-12-02T09:12:46',('sample'),(''),'sample builder','sample builder','');",
        "FILE_SCHEMA(('CONFIG_CONTROL_DESIGN'));", "ENDSEC;", "DATA;",
        "#1=CARTESIAN_POINT('',(0.E0,0.E0,0.E0));", "#2=DIRECTION('',(0.E0,0.E0,1.E0));",
        "#3=DIRECTION('',(1.E0,0.E0,0.E0));", "#4=AXIS2_PLACEMENT_3D('',#1,#2,#3);",
        "ENDSEC;", "END-ISO-10303-21;",
    ])


def write_vendor_package(folder: Path, *, name: str = IMPORT_ZIP) -> Path:
    """Write the made-up package ``folder/name`` (a zip of a symbol, a footprint and a 3D model); returns its path.

    It is built here from sample texts: no vendor's file and nothing of the owner's collection is in it.
    """
    import zipfile

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    members = (
        (f"{IMPORT_PART}.stp", vendor_model_bytes()),
        ("KiCADv6/2026-12-02_09-12-49.kicad_sym", vendor_symbol_bytes()),
        (f"KiCADv6/footprints.pretty/{_IMPORT_FOOTPRINT}.kicad_mod", vendor_footprint_bytes()),
    )
    target = folder / name
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for member, data in members:
            info = zipfile.ZipInfo(member, date_time=_IMPORT_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            archive.writestr(info, data)
    return target


# -- stand-ins for KiCad's own footprint libraries ---------------------------------------------------------------

STOCK_FOOTPRINTS = {
    "Package_DIP": ("DIP-8_W7.62mm", "DIP-8_W7.62mm_Socket", "DIP-14_W7.62mm", "DIP-14_W7.62mm_Socket"),
    "Package_SO": ("SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-14_3.9x8.7mm_P1.27mm"),
    "Package_TO_SOT_SMD": ("SOT-23-5", "SOT-223-3_TabPin2"),
}


def write_stock_footprints(folder: Path) -> None:
    """Write a few footprint libraries named like KiCad's own below ``folder`` (the app reads KiCad's footprints from there)."""
    for library, names in STOCK_FOOTPRINTS.items():
        pretty = Path(folder) / f"{library}.pretty"
        pretty.mkdir(parents=True, exist_ok=True)
        for name in names:
            (pretty / f"{name}.kicad_mod").write_text(footprint_text(name, None), encoding="utf-8", newline="\r\n")
