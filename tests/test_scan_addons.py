"""The scan of KiCad's add-on folder (Phase 17 plan 31; CAT-10, D-41): names, footprint links, 3D model paths.

Every test builds a fake add-on folder under tmp_path; nothing real is read. The scanner never imports the catalog
(plan 17-05), so these tests drive library_scanner.scan_addons and summarize_addon_lines directly.
"""

import os
import shutil
import sys
import threading
from pathlib import Path

import pytest

from kicad_lib_manager import kicad_files, library_scanner
from kicad_lib_manager.library_scanner import AddonReadCache, scan_addons, summarize_addon_lines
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
def test_a_package_of_any_kicad_version_finds_its_model(tmp_path, variable):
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


# ── Reuse between reads (quick task 261130-to4) ───────────────────────────────────────────────────────────────

OTHER = "com_github_acme_other"


class Reads:
    """Counts of the file reads and full parses a scan makes."""

    def __init__(self, monkeypatch):
        self.footprints = 0
        self.symbols = 0
        self.parses = 0
        real_source, real_parse, real_symbol = kicad_files.read_source, kicad_files.parse, library_scanner._symbol_file_facts

        def source(path):
            self.footprints += 1
            return real_source(path)

        def parse(*args, **kwargs):
            self.parses += 1
            return real_parse(*args, **kwargs)

        def symbol(path):
            self.symbols += 1
            return real_symbol(path)

        monkeypatch.setattr(kicad_files, "read_source", source)
        monkeypatch.setattr(kicad_files, "parse", parse)
        monkeypatch.setattr(library_scanner, "_symbol_file_facts", symbol)

    def reset(self):
        self.footprints = self.symbols = self.parses = 0

    def counts(self):
        return (self.symbols, self.footprints, self.parses)


def base(third: Path) -> None:
    """Two packages: the first links to the second's library and to one nobody has, and points a model into the second."""
    package(
        third, links=("PCM_Demo:R_0603", "PCM_Other:R_0603", "Gone:X"),
        models=(
            f"${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/R_0603.step",
            f"${{KICAD10_3RD_PARTY}}/3dmodels/{OTHER}/Shared.step",
            "${KICAD10_3RD_PARTY}/3dmodels/nowhere/x.step",
            "C:/models/x.step",
        ),
    )
    package(
        third, OTHER, stem="Other", links=("PCM_Other:R_0603",),
        models=(f"${{KICAD9_3RD_PARTY}}/3dmodels/{OTHER}/R_0603.step",), model_files=("R_0603.step", "Shared.step"),
    )


def later(path: Path, seconds: int = 7) -> None:
    """Give a file a distinct, later modification time: two writes in one clock tick can share st_mtime_ns."""
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + seconds * 1_000_000_000))


def scan_with(third: Path, cache, **kwargs):
    return scan_addons(third, prefix=kwargs.pop("prefix", PREFIX), cache=cache, **kwargs)


def scan_without(third: Path, **kwargs):
    return scan_addons(third, prefix=kwargs.pop("prefix", PREFIX), **kwargs)


def edit_footprint(third: Path) -> None:
    write(third / "footprints" / FOLDER / "Demo.pretty" / "R_0603.kicad_mod", footprint_text("C:/other/longer-path.step"))


def edit_same_size(third: Path) -> None:
    path = third / "footprints" / OTHER / "Other.pretty" / "R_0603.kicad_mod"
    text = path.read_text(encoding="utf-8")
    assert "R_0603.step" in text
    path.write_text(text.replace("R_0603.step", "R_0604.step"), encoding="utf-8")
    later(path)


def add_footprint(third: Path) -> None:
    write(third / "footprints" / OTHER / "Other.pretty" / "New.kicad_mod", footprint_text("C:/new/x.step"))


def remove_footprint(third: Path) -> None:
    write(third / "footprints" / OTHER / "Other.pretty" / "Extra.kicad_mod", footprint_text("C:/extra/x.step"))
    (third / "footprints" / FOLDER / "Demo.pretty" / "R_0603.kicad_mod").unlink()


def add_empty_pretty(third: Path) -> None:
    (third / "footprints" / OTHER / "Empty.pretty").mkdir()


def change_link(third: Path) -> None:
    write(third / "symbols" / FOLDER / "Demo.kicad_sym", symbol_text("PCM_Demo:R_0603", "Elsewhere:Y"))


def new_package(third: Path) -> None:
    package(third, "com_github_acme_third", stem="Third", links=("Nowhere:Z",), models=("C:/t/z.step",))


def delete_package(third: Path) -> None:
    shutil.rmtree(third / "symbols" / OTHER)
    shutil.rmtree(third / "footprints" / OTHER)


def add_model_file(third: Path) -> None:
    write(third / "3dmodels" / "nowhere" / "x.step", "ISO-10303-21;")


def remove_shared_model(third: Path) -> None:
    (third / "3dmodels" / OTHER / "Shared.step").unlink()


# name: (change to the folder, scan arguments before it, scan arguments after it)
CHANGES = {
    "footprint_resized": (edit_footprint, {}, {}),
    "footprint_same_size_later_time": (edit_same_size, {}, {}),
    "footprint_added": (add_footprint, {}, {}),
    "footprint_removed": (remove_footprint, {}, {}),
    "empty_pretty_added": (add_empty_pretty, {}, {}),
    "symbol_link_changed": (change_link, {}, {}),
    "package_added": (new_package, {}, {}),
    "package_deleted": (delete_package, {}, {}),
    "model_file_added": (add_model_file, {}, {}),
    "model_file_of_another_package_removed": (remove_shared_model, {}, {}),
    "known_fp_gains_the_link": (None, {"known_fp": set()}, {"known_fp": {"Gone"}}),
    "known_fp_loses_the_link": (None, {"known_fp": {"Gone"}}, {"known_fp": set()}),
    "names_changed": (None, {"names": {}}, {"names": {FOLDER: "Demo Library"}}),
    "prefix_changed": (None, {}, {"prefix": "X_"}),
}


@pytest.mark.parametrize("name", CHANGES)
def test_a_cached_read_equals_an_uncached_read_after_every_change(tmp_path, name):
    mutate, before, after = CHANGES[name]
    base(tmp_path)
    cache = AddonReadCache()
    first = scan_with(tmp_path, cache, **before)
    assert first == scan_without(tmp_path, **before)
    if mutate is not None:
        mutate(tmp_path)
    arguments = {**before, **after}
    second = scan_with(tmp_path, cache, **arguments)
    assert second == scan_without(tmp_path, **arguments)
    assert second != first


@pytest.mark.parametrize("name", [
    "known_fp_gains_the_link", "known_fp_loses_the_link", "names_changed", "prefix_changed",
    "model_file_added", "model_file_of_another_package_removed",
])
def test_a_change_outside_the_library_files_reads_no_file_again(tmp_path, monkeypatch, name):
    mutate, before, after = CHANGES[name]
    base(tmp_path)
    cache = AddonReadCache()
    scan_with(tmp_path, cache, **before)
    reads = Reads(monkeypatch)
    if mutate is not None:
        mutate(tmp_path)
    scan_with(tmp_path, cache, **{**before, **after})
    assert reads.counts() == (0, 0, 0)


def test_a_removed_package_leaves_the_reuse_store(tmp_path, monkeypatch):
    base(tmp_path)
    cache = AddonReadCache()
    scan_with(tmp_path, cache)
    delete_package(tmp_path)
    scan_with(tmp_path, cache)
    package(tmp_path, OTHER, stem="Other", links=("PCM_Other:R_0603",))
    reads = Reads(monkeypatch)
    scan_with(tmp_path, cache)
    # Brought back with the same files, it is read again: nothing of it was kept
    assert reads.counts() == (1, 1, 0)


def big_folder(third: Path) -> None:
    """Package big with 1,990 footprint files in three .pretty folders, package small with 10; one symbol file each."""
    for kind, count in (("big", 1990), ("small", 10)):
        write(third / "symbols" / kind / f"{kind.title()}.kicad_sym", symbol_text(f"PCM_{kind.title()}0:F0"))
        text = footprint_text(f"${{KICAD10_3RD_PARTY}}/3dmodels/{kind}/R.step")
        write(third / "3dmodels" / kind / "R.step", "x")
        for index in range(count):
            write(third / "footprints" / kind / f"{kind.title()}{index % 3}.pretty" / f"F{index}.kicad_mod", text)


def test_a_2000_file_folder_is_read_once_and_only_a_changed_package_again(tmp_path, monkeypatch):
    big_folder(tmp_path)
    cache = AddonReadCache()
    reads = Reads(monkeypatch)
    first = scan_with(tmp_path, cache)
    assert reads.counts() == (2, 2000, 0)
    reads.reset()
    assert scan_with(tmp_path, cache) == first
    assert reads.counts() == (0, 0, 0)

    small = tmp_path / "footprints" / "small" / "Small0.pretty" / "F0.kicad_mod"
    small.write_text(footprint_text("C:/a/much/longer/path/than/before.step"), encoding="utf-8")
    reads.reset()
    third = scan_with(tmp_path, cache)
    assert reads.counts() == (1, 10, 0)
    assert third == scan_without(tmp_path)

    small.write_text('(footprint "X" (unclosed', encoding="utf-8")
    reads.reset()
    fourth = scan_with(tmp_path, cache)
    assert reads.counts() == (1, 10, 1)
    assert fourth == scan_without(tmp_path)
    assert [issue.code for issue in fourth.issues].count("scan.unreadable") == 1


@pytest.mark.skipif(sys.platform != "win32", reason="a junction is a Windows folder link")
def test_a_package_folder_holding_a_junction_is_read_at_every_cached_read(tmp_path, monkeypatch):
    import _winapi

    third = tmp_path / "third"
    linked = tmp_path / "linked"
    base(third)
    write(linked / "Linked.pretty" / "L.kicad_mod", footprint_text("C:/l/x.step"))
    _winapi.CreateJunction(str(linked), str(third / "footprints" / FOLDER / "Link"))
    cache = AddonReadCache()
    reads = Reads(monkeypatch)
    first = scan_with(third, cache)
    assert first == scan_without(third)
    reads.reset()
    second = scan_with(third, cache)
    assert second == first
    # The package with the junction is read again, the other one is not
    assert reads.counts()[1] >= 1
    assert reads.counts()[1] < 3


def test_concurrent_reads_share_the_store_and_give_the_uncached_result(tmp_path, monkeypatch):
    base(tmp_path)
    cache = AddonReadCache()
    expected = scan_without(tmp_path)
    results = []
    failures = []

    def run():
        try:
            results.append(scan_with(tmp_path, cache))
        except BaseException as e:  # reported below
            failures.append(e)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []
    assert results == [expected] * 4
    reads = Reads(monkeypatch)
    assert scan_with(tmp_path, cache) == expected
    assert reads.counts() == (0, 0, 0)
