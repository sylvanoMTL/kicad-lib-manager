"""The scan of KiCad's add-on folder (Phase 17 plan 31; CAT-10, D-41): names, footprint links, 3D model paths.

Every test builds a fake add-on folder under tmp_path; nothing real is read. The scanner never imports the catalog
(plan 17-05), so these tests drive library_scanner.scan_addons and summarize_addon_lines directly.
"""

from pathlib import Path

import pytest

from kicad_lib_manager.library_scanner import scan_addons, summarize_addon_lines
from kicad_lib_manager.models import Severity

FOLDER = "com_github_acme_demo-lib"
PREFIX = "PCM_"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def symbol_text(*links: str) -> str:
    symbols = "".join(
        f'  (symbol "S{i}"\n    (property "Reference" "R" (at 0 0 0))\n    (property "Footprint" "{link}" (at 0 0 0))\n  )\n'
        for i, link in enumerate(links)
    )
    return f"(kicad_symbol_lib\n  (version 20231120)\n{symbols})\n"


def footprint_text(*models: str) -> str:
    body = "".join(f'  (model "{path}"\n    (offset (xyz 0 0 0))\n  )\n' for path in models)
    return f'(footprint "R_0603"\n  (version 20240108)\n  (layer "F.Cu")\n{body})\n'


def package(
    third: Path, folder: str = FOLDER, *, stem: str = "Demo", links=("PCM_Demo:R_0603",), models=(),
    model_files=("R_0603.step",),
) -> None:
    """One package: <stem>.kicad_sym with the given links, <stem>.pretty/R_0603 with the given model paths, model files."""
    write(third / "symbols" / folder / f"{stem}.kicad_sym", symbol_text(*links))
    write(third / "footprints" / folder / f"{stem}.pretty" / "R_0603.kicad_mod", footprint_text(*models))
    for name in model_files:
        write(third / "3dmodels" / folder / name, "ISO-10303-21;")


def issues(scan, code):
    return [issue for issue in scan.issues if issue.code == code]


def test_links_resolve_in_the_add_on_folder_kicad_and_the_collection(tmp_path):
    package(tmp_path, links=("PCM_Demo:R_0603", "Device:R", "Nowhere:X"))
    scan = scan_addons(tmp_path, prefix=PREFIX, known_fp={"Device"})
    refs = {ref.library_name: ref.found_in_repo for ref in scan.packages[0].symbol_libs[0].footprint_refs}
    assert refs == {"PCM_Demo": True, "Device": True, "Nowhere": False}
    missing = issues(scan, "scan.footprint_lib_missing")
    assert len(missing) == 1
    assert missing[0].severity is Severity.WARNING
    assert missing[0].text.startswith("[PCM_Demo] Footprint library 'Nowhere' not found")
    assert "referenced by X" in missing[0].text


def test_a_link_to_another_package_of_the_folder_is_found(tmp_path):
    package(tmp_path, links=("PCM_Other:R_0603",))
    write(tmp_path / "footprints" / "com_github_acme_other" / "Other.pretty" / "R.kicad_mod", footprint_text())
    scan = scan_addons(tmp_path, prefix=PREFIX)
    assert issues(scan, "scan.footprint_lib_missing") == []


def test_names_come_from_kicads_record_else_the_folder(tmp_path):
    package(tmp_path)
    package(tmp_path, "com_github_acme_plain", stem="Plain", links=())
    scan = scan_addons(tmp_path, prefix=PREFIX, names={FOLDER: "Demo Library"})
    assert [(p.folder_id, p.name) for p in scan.packages] == [
        (FOLDER, "Demo Library"), ("com_github_acme_plain", "com_github_acme_plain"),
    ]
    lib = scan.packages[0].symbol_libs[0]
    assert (lib.nickname, lib.rel_path, lib.source) == ("PCM_Demo", f"symbols/{FOLDER}/Demo.kicad_sym", FOLDER)
    assert scan.packages[0].footprint_libs[0].rel_path == f"footprints/{FOLDER}/Demo.pretty"


@pytest.mark.parametrize("variable", ["KICAD9_3RD_PARTY", "KICAD10_3RD_PARTY", "KICAD6_3RD_PARTY"])
def test_any_kicad_version_add_on_variable_finds_the_file(tmp_path, variable):
    package(tmp_path, models=(f"${{{variable}}}/3dmodels/{FOLDER}/R_0603.step",))
    assert scan_addons(tmp_path, prefix=PREFIX).issues == []


def test_any_kicad_version_add_on_variable(tmp_path):
    package(tmp_path, models=(
        f"${{KICAD9_3RD_PARTY}}/3dmodels/{FOLDER}/R_0603.step",
        f"${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/R_0603.step",
        f"${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/r_0603.STEP",
        "${KICAD8_3DMODEL_DIR}/x.step",
        "kicad-embed://x.step",
        "C:/models/x.step",
    ))
    scan = scan_addons(tmp_path, prefix=PREFIX)
    assert sorted(issue.code for issue in scan.issues) == ["scan.model_absolute", "scan.model_missing"]
    missing = issues(scan, "scan.model_missing")[0]
    assert missing.severity is Severity.WARNING
    assert missing.text.startswith(f"[footprints/{FOLDER}/Demo.pretty/R_0603.kicad_mod] 3D model not found in KiCad's add-on folder")
    assert "(names are case-sensitive)" in missing.text and missing.text.endswith("/r_0603.STEP")
    assert issues(scan, "scan.model_absolute")[0].text.endswith(": C:/models/x.step")


def test_a_model_path_cannot_leave_the_add_on_folder(tmp_path):
    package(tmp_path, models=("${KICAD10_3RD_PARTY}/3dmodels/../../outside.step",))
    scan = scan_addons(tmp_path, prefix=PREFIX)
    assert [issue.code for issue in scan.issues] == ["scan.model_missing"]


def test_a_footprint_file_that_cannot_be_read_is_one_line(tmp_path):
    package(tmp_path)
    write(tmp_path / "footprints" / FOLDER / "Demo.pretty" / "Broken.kicad_mod", "(footprint \"X\" (unclosed")
    scan = scan_addons(tmp_path, prefix=PREFIX)
    unreadable = issues(scan, "scan.unreadable")
    assert len(unreadable) == 1
    assert unreadable[0].text.startswith(f"[footprints/{FOLDER}/Demo.pretty/Broken.kicad_mod] ")


def test_never_reads_staging_or_plugins(tmp_path):
    package(tmp_path)
    write(tmp_path / ".lib-manager-staging" / "symbols" / "staged" / "Staged.kicad_sym", symbol_text("Nowhere:X"))
    write(tmp_path / "symbols" / ".hidden" / "Hidden.kicad_sym", symbol_text("Nowhere:X"))
    write(tmp_path / "plugins" / "com_github_acme_plug" / "Plug.kicad_sym", symbol_text("Nowhere:X"))
    write(tmp_path / "colors" / "x" / "C.kicad_sym", symbol_text("Nowhere:X"))
    write(tmp_path / "3dmodels" / "only_models" / "a.step", "x")
    scan = scan_addons(tmp_path, prefix=PREFIX)
    assert [p.folder_id for p in scan.packages] == [FOLDER]
    assert scan.issues == []


def test_a_folder_without_a_library_is_no_package_and_a_missing_folder_gives_none(tmp_path):
    (tmp_path / "symbols" / "empty_pkg").mkdir(parents=True)
    assert scan_addons(tmp_path, prefix=PREFIX).packages == []
    assert scan_addons(tmp_path / "nope", prefix=PREFIX).packages == []


def test_summary_lines(tmp_path):
    many = tuple(f"${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/m{i}.step" for i in range(7))
    package(tmp_path, models=many, links=("Nowhere:X",))
    package(tmp_path, "com_github_acme_one", stem="One", links=("PCM_Demo:R_0603", "Gone:Y"), models=("C:/x/one.step",))
    scan = scan_addons(tmp_path, prefix=PREFIX, names={FOLDER: "Demo Library", "com_github_acme_one": "One"})
    raw = len(scan.issues)
    lines = summarize_addon_lines(scan)
    assert len(scan.issues) == raw  # the scan keeps every line
    assert all(line.severity is Severity.WARNING and line.code == "scan.addon_summary" for line in lines)
    texts = [line.text for line in lines]
    assert (
        "Demo Library: 7 3D models were not found (names are case-sensitive), for example "
        f"${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/m0.step, "
    ) in " ".join(texts)
    missing = next(t for t in texts if t.startswith("Demo Library: 7 3D models"))
    assert missing.endswith("and 2 more.") and missing.count(".step") == 5
    assert "One: 1 footprint points its 3D model at a fixed folder instead of a path variable: C:/x/one.step." in texts
    assert sum(1 for t in texts if t.startswith("Demo Library:") and "footprint link" in t) == 1
    assert sum(1 for t in texts if t.startswith("One:") and "footprint link" in t) == 1
    # one line per package and kind
    assert len(texts) == 4
