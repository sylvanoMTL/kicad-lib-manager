"""The scan of KiCad's add-on folder (Phase 17 plan 31; CAT-10, D-41): names, footprint links, 3D model paths.

Every test builds a fake add-on folder under tmp_path; nothing real is read. The scanner never imports the catalog
(plan 17-05), so these tests drive library_scanner.scan_addons and summarize_addon_lines directly.
"""

import json
import os
import re
import shutil
import sys
import threading
from pathlib import Path

import pytest

from kicad_lib_manager import fsutil, kicad_files, library_scanner, scan_cache, settings
from kicad_lib_manager.library_scanner import AddonReadCache, scan_addons, summarize_addon_lines
from kicad_lib_manager.models import Issue, Severity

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


# ── The kept read across app starts (quick task 261201-eao) ───────────────────────────────────────────────────

THIRD_ID = "com_github_acme_third"


def kept_file(tmp_path: Path) -> Path:
    """Never inside the add-on folder (tmp_path / "third")."""
    return tmp_path / "state" / "addons.json"


def primed(third: Path, kept: Path, **kwargs) -> AddonReadCache:
    """A cache that has read third once and written the kept file."""
    cache = AddonReadCache()
    scan_with(third, cache, **kwargs)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    return cache


def reloaded(third: Path, kept: Path) -> AddonReadCache:
    cache = AddonReadCache()
    assert scan_cache.load_addon_store(kept, third, cache) is True
    return cache


class PathReads:
    """The symbol and footprint files a scan reads, by path."""

    def __init__(self, monkeypatch):
        self.paths = []
        real_source, real_symbol = kicad_files.read_source, library_scanner._symbol_file_facts

        def source(path):
            self.paths.append(Path(path))
            return real_source(path)

        def symbol(path):
            self.paths.append(Path(path))
            return real_symbol(path)

        monkeypatch.setattr(kicad_files, "read_source", source)
        monkeypatch.setattr(library_scanner, "_symbol_file_facts", symbol)


def package_files(third: Path, *folder_ids: str) -> list[Path]:
    """The symbol and footprint files now on disk in the symbols/ and footprints/ folders of the packages."""
    found = []
    for folder_id in folder_ids:
        found += (third / "symbols" / folder_id).rglob("*.kicad_sym")
        found += (third / "footprints" / folder_id).rglob("*.kicad_mod")
    return sorted(found)


def test_a_reload_gives_back_the_facts_and_reads_no_file(tmp_path, monkeypatch):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    first = primed(third, kept)
    second = reloaded(third, kept)
    for folder_id in (FOLDER, OTHER):
        assert second.get(third, folder_id) is not None
        assert second.get(third, folder_id) == first.get(third, folder_id)
    assert second.unsaved(third) is None

    expected = scan_without(third)
    reads = Reads(monkeypatch)
    assert scan_with(third, second) == expected
    assert reads.counts() == (0, 0, 0)


TOUCHED = {
    "footprint_resized": (FOLDER,),
    "symbol_link_changed": (FOLDER,),
    "footprint_same_size_later_time": (OTHER,),
    "footprint_added": (OTHER,),
    "empty_pretty_added": (OTHER,),
    "footprint_removed": (FOLDER, OTHER),
    "package_added": (THIRD_ID,),
}


@pytest.mark.parametrize("name", CHANGES)
def test_a_reload_equals_an_uncached_read_after_every_change_and_reads_only_what_changed(tmp_path, monkeypatch, name):
    mutate, before, after = CHANGES[name]
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    primed(third, kept, **before)
    if mutate is not None:
        mutate(third)
    second = reloaded(third, kept)
    arguments = {**before, **after}
    expected = scan_without(third, **arguments)

    reads = PathReads(monkeypatch)
    assert scan_with(third, second, **arguments) == expected
    assert sorted(reads.paths) == package_files(third, *TOUCHED.get(name, ()))


def test_a_2000_file_folder_reads_nothing_after_a_reload(tmp_path, monkeypatch):
    third = tmp_path / "third"
    big_folder(third)
    kept = kept_file(tmp_path)
    primed(third, kept)
    second = reloaded(third, kept)
    expected = scan_without(third)

    reads = Reads(monkeypatch)
    assert scan_with(third, second) == expected
    assert reads.counts() == (0, 0, 0)

    small = third / "footprints" / "small" / "Small0.pretty" / "F0.kicad_mod"
    small.write_text(footprint_text("C:/a/much/longer/path/than/before.step"), encoding="utf-8")
    expected = scan_without(third)
    reads.reset()
    assert scan_with(third, second) == expected
    assert reads.counts() == (1, 10, 0)


def edit_payload(path: Path, change) -> None:
    """Load the kept file, let change(payload) edit the decoded structure, write it back."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    change(payload)
    path.write_text(json.dumps(payload), encoding="utf-8")


def file_entry(package: list) -> list:
    """The first ["f", name, size, mtime_ns, born] entry of a package's footprints/ fingerprint part."""
    return next(entry for entry in package[1][1] if entry[0] == "f")


def write_bytes(data: bytes):
    def change(path: Path) -> None:
        path.write_bytes(data)
    return change


def payload_change(change):
    def apply(path: Path) -> None:
        edit_payload(path, change)
    return apply


def _duplicate(payload):
    payload["packages"].append(payload["packages"][0])


def _unreadable_with_paths(payload):
    model = payload["packages"][0][4][0]
    model[1] = f"[{model[0]}] unreadable"


def _bad_second_package(payload):
    payload["packages"][1][2][0][3] = 1


def _set(keys, value):
    """A payload edit that sets packages[0][keys...] to value."""
    def change(payload):
        target = payload["packages"][0]
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return change


BAD_FILES = {
    "empty": write_bytes(b""),
    "not_json": write_bytes(b"{ this is not json"),
    "not_utf8": write_bytes(b"\xff\xfe\x00\xd8 not text"),
    "a_list": write_bytes(b"[]"),
    "truncated": lambda path: path.write_bytes(path.read_bytes()[: path.stat().st_size // 2]),
    "deeply_nested": write_bytes(b"[" * 100_000 + b"]" * 100_000),
    "nan_birth_time": payload_change(lambda payload: file_entry(payload["packages"][0]).__setitem__(4, float("nan"))),
    "next_format": payload_change(lambda payload: payload.__setitem__("format", payload["format"] + 1)),
    "format_as_text": payload_change(lambda payload: payload.__setitem__("format", str(payload["format"]))),
    "other_code": payload_change(lambda payload: payload.__setitem__("code", "0" * 64)),
    "other_add_on_folder": payload_change(lambda payload: payload.__setitem__("addon_folder", "elsewhere")),
    "size_as_text": payload_change(lambda payload: file_entry(payload["packages"][0]).__setitem__(2, "5")),
    "size_as_bool": payload_change(lambda payload: file_entry(payload["packages"][0]).__setitem__(2, True)),
    "negative_size": payload_change(lambda payload: file_entry(payload["packages"][0]).__setitem__(2, -1)),
    "flag_as_number": payload_change(_set((2, 0, 3), 1)),
    "symbol_with_extra_element": payload_change(lambda payload: payload["packages"][0][2][0].append(0)),
    "package_without_models": payload_change(lambda payload: payload["packages"][0].pop()),
    "null_fingerprint": payload_change(_set((1,), None)),
    "fingerprint_part_not_entries": payload_change(_set((1, 1), ["nothing"])),
    "symbol_in_another_package": payload_change(_set((2, 0, 0), f"symbols/{OTHER}/Demo.kicad_sym")),
    "folder_id_with_slash": payload_change(_set((0,), "a/b")),
    "folder_id_with_dot": payload_change(_set((0,), ".hidden")),
    "duplicate_folder_id": payload_change(_duplicate),
    "unreadable_model_with_paths": payload_change(_unreadable_with_paths),
    "bad_package_after_a_good_one": payload_change(_bad_second_package),
}


@pytest.mark.parametrize("name", [*BAD_FILES, "missing", "oversized"])
def test_a_bad_kept_file_is_ignored_read_in_full_and_written_again(tmp_path, monkeypatch, name):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    primed(third, kept)
    if name == "missing":
        kept.unlink()
    elif name != "oversized":
        BAD_FILES[name](kept)
    cache = AddonReadCache()
    if name == "oversized":
        with monkeypatch.context() as patch:
            patch.setattr(scan_cache, "MAX_CACHE_BYTES", kept.stat().st_size - 1)
            assert scan_cache.load_addon_store(kept, third, cache) is False
    else:
        assert scan_cache.load_addon_store(kept, third, cache) is False
    assert cache.get(third, FOLDER) is None and cache.get(third, OTHER) is None

    expected = scan_without(third)
    reads = Reads(monkeypatch)
    assert scan_with(third, cache) == expected
    assert reads.counts() == (2, 2, 0)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    assert reloaded(third, kept).get(third, FOLDER) == cache.get(third, FOLDER)


def test_an_empty_code_signature_neither_loads_nor_saves(tmp_path, monkeypatch):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    primed(third, kept)
    cache = AddonReadCache()
    scan_with(third, cache)

    monkeypatch.setattr(scan_cache, "_code_signature", lambda: "")
    writes = []
    monkeypatch.setattr(fsutil, "atomic_write_text", lambda path, text, **kwargs: writes.append(path))
    assert scan_cache.load_addon_store(kept, third, AddonReadCache()) is False
    kept.unlink()
    assert scan_cache.save_addon_store(kept, third, cache) is False
    assert writes == [] and not kept.exists()


def holds_what_cache_holds(third: Path, kept: Path, cache: AddonReadCache) -> None:
    """A fresh cache loaded from the file holds the same entries and has nothing left to write."""
    fresh = reloaded(third, kept)
    assert fresh._packages == cache._packages
    assert fresh.unsaved(third) is None


def test_the_file_is_written_only_when_a_read_changed_the_store(tmp_path, monkeypatch):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    real = fsutil.atomic_write_text
    writes = []

    def counting(path, text, **kwargs):
        writes.append(path)
        return real(path, text, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_text", counting)
    cache = AddonReadCache()
    scan_with(third, cache)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    assert len(writes) == 1
    holds_what_cache_holds(third, kept, cache)

    scan_with(third, cache)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    assert len(writes) == 1

    edit_footprint(third)
    scan_with(third, cache)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    assert len(writes) == 2
    holds_what_cache_holds(third, kept, cache)

    second = reloaded(third, kept)
    scan_with(third, second)
    assert scan_cache.save_addon_store(kept, third, second) is True
    assert len(writes) == 2

    delete_package(third)
    scan_with(third, second)
    assert scan_cache.save_addon_store(kept, third, second) is True
    assert len(writes) == 3
    holds_what_cache_holds(third, kept, second)
    assert second.get(third, OTHER) is None

    # A failed write is silent and the next save writes again
    write(third / "footprints" / FOLDER / "Demo.pretty" / "R_0603.kicad_mod", footprint_text("C:/yet/another.step"))
    scan_with(third, second)
    monkeypatch.setattr(fsutil, "atomic_write_text", lambda path, text, **kwargs: Issue(Severity.WARNING, "x", "no"))
    assert scan_cache.save_addon_store(kept, third, second) is False
    monkeypatch.setattr(fsutil, "atomic_write_text", counting)
    assert scan_cache.save_addon_store(kept, third, second) is True
    assert len(writes) == 4
    holds_what_cache_holds(third, kept, second)


def test_a_file_deleted_while_the_app_runs_comes_back_at_the_next_change(tmp_path):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    cache = primed(third, kept)
    kept.unlink()
    scan_with(third, cache)
    assert scan_cache.save_addon_store(kept, third, cache) is True and not kept.exists()
    edit_footprint(third)
    scan_with(third, cache)
    assert scan_cache.save_addon_store(kept, third, cache) is True
    holds_what_cache_holds(third, kept, cache)


def test_the_kept_file_follows_the_scratch_switch_and_names_one_add_on_folder(tmp_path):
    settings.use_scratch_settings(tmp_path / "scratch")
    folder = settings.scan_cache_folder()
    assert (tmp_path / "scratch" / "settings").resolve() in folder.resolve().parents
    assert folder == settings.scan_cache_file(tmp_path / "repo").parent

    third = tmp_path / "third"
    (third / "sub").mkdir(parents=True)
    name = settings.addon_read_store_file(folder, third).name
    assert re.fullmatch(r"addons-[0-9a-f]{16}\.json", name)
    assert settings.addon_read_store_file(folder, third).parent == folder
    assert settings.addon_read_store_file(folder, tmp_path / "other").name != name
    assert settings.addon_read_store_file(folder, third / "sub" / "..").name == name


def test_two_saves_at_once_leave_a_file_that_loads(tmp_path):
    third = tmp_path / "third"
    base(third)
    kept = kept_file(tmp_path)
    caches = [AddonReadCache(), AddonReadCache()]
    for cache in caches:
        scan_with(third, cache)
    edit_footprint(third)
    add_footprint(third)
    barrier = threading.Barrier(2)
    failures = []

    def run(cache):
        try:
            barrier.wait(10)
            scan_with(third, cache)
            scan_cache.save_addon_store(kept, third, cache)
        except BaseException as e:  # reported below
            failures.append(e)

    threads = [threading.Thread(target=run, args=(cache,)) for cache in caches]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []
    reloaded(third, kept)
    assert [p.name for p in kept.parent.iterdir()] == [kept.name]


def test_load_once_runs_the_loader_once_and_makes_a_second_read_wait(tmp_path):
    third = tmp_path / "third"
    cache = AddonReadCache()
    started, release, runs = threading.Event(), threading.Event(), []

    def loader():
        runs.append(1)
        started.set()
        release.wait(10)

    first = threading.Thread(target=cache.load_once, args=(third, loader))
    second = threading.Thread(target=cache.load_once, args=(third, loader))
    first.start()
    assert started.wait(10)
    second.start()
    second.join(timeout=0.2)
    assert second.is_alive()
    release.set()
    first.join(10)
    second.join(10)
    assert not first.is_alive() and not second.is_alive()
    assert runs == [1]

    cache.load_once(third, loader)
    assert runs == [1]
    cache.load_once(tmp_path / "another", loader)
    assert runs == [1, 1]
