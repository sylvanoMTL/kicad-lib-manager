"""Rescanning or dropping one catalog source gives what a full scan gives (D-18, D-21, CAT-05, CAT-08)."""

import copy
import shutil

import pytest
from catalogfixtures import make_third_party
from collectionfixtures import make_collection

from kicad_lib_manager import library_scanner
from kicad_lib_manager.library_scanner import scan_all
from kicad_lib_manager.models import Issue, ScanResult

MODEL_VARS = {"Lib": {"LIB_DIR": ""}}


def _sym(*footprints: str) -> str:
    props = "".join(f'(property "Footprint" "{fp}")' for fp in footprints)
    return f'(kicad_symbol_lib (symbol "S" {props}))\n'


def _mod(*models: str) -> str:
    body = "".join(f'  (model "{m}")\n' for m in models)
    return f'(footprint "A"\n{body})\n'


LIB_FILES = {
    "symbols/Alpha.kicad_sym": _sym("Lib_FP:X", "Nowhere:Y"),
    "symbols/Beta.kicad_sym": _sym("Lib_FP:Z"),
    "footprints/Lib_FP.pretty/A.kicad_mod": _mod("${LIB_DIR}/models/gone.step", "${LIB_DIR}/models/here.step"),
    "models/here.step": "step",
}


@pytest.fixture
def nokicad(tmp_path):
    return tmp_path / "nokicad" / "footprints"


@pytest.fixture
def root(tmp_path):
    root = make_collection(tmp_path / "repo")
    (root / "Custom" / "Symbols" / "Shared.kicad_sym").write_text(_sym(), encoding="utf-8")
    return root


def _key(issue: Issue):
    return (issue.severity.value, issue.code, issue.text)


def _same_as_full_scan(got, full: ScanResult) -> None:
    assert isinstance(got, ScanResult), got
    assert got.symbol_libs == full.symbol_libs
    assert got.footprint_libs == full.footprint_libs
    assert sorted(got.issues, key=_key) == sorted(full.issues, key=_key)
    assert got.skipped_sources == full.skipped_sources
    assert got.models_unchecked == full.models_unchecked


def test_scan_source_equals_full_scan_after_add(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    make_third_party(root, "Lib", LIB_FILES)

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad, model_vars=MODEL_VARS)

    full = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    _same_as_full_scan(got, full)
    assert {lib.nickname for lib in got.symbol_libs} == {"Shared", "Alpha", "Beta"}
    assert any(i.code == "scan.model_missing" and "gone.step" in i.text for i in got.issues)
    assert any(i.code == "scan.footprint_lib_missing" and "Nowhere" in i.text for i in got.issues)


def test_scan_source_after_update_replaces_the_source(root, nokicad):
    make_third_party(root, "Lib", {"symbols/Old.kicad_sym": _sym("Nowhere:Y")})
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    assert any("Nowhere" in i.text for i in previous.issues)
    shutil.rmtree(root / "ThirdParty" / "Lib" / "symbols")
    make_third_party(root, "Lib", {"symbols/New.kicad_sym": _sym()})

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS))
    assert "Old" not in {lib.nickname for lib in got.symbol_libs}
    assert not any("Nowhere" in i.text for i in got.issues)


def test_scan_source_collision_with_custom(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)
    make_third_party(root, "Lib", {"symbols/Shared.kicad_sym": _sym()})

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad))
    peers = {lib.rel_path: lib.collision_peers for lib in got.symbol_libs}
    assert peers == {
        "Custom/Symbols/Shared.kicad_sym": ["ThirdParty/Lib/symbols/Shared.kicad_sym"],
        "ThirdParty/Lib/symbols/Shared.kicad_sym": ["Custom/Symbols/Shared.kicad_sym"],
    }
    assert any(i.code == "scan.nickname_collision" for i in got.issues)


def test_a_clone_folder_named_like_a_skipped_folder_is_part_of_the_source(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)
    make_third_party(root, "Lib", {"tests/Extra.kicad_sym": _sym(), "env/Other.kicad_sym": _sym()})

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad))
    assert {lib.nickname for lib in got.symbol_libs} == {"Shared", "Extra", "Other"}


@pytest.mark.parametrize("source_dir", [
    "Custom", "ThirdParty", "ThirdParty/.staging", "ThirdParty/a/b", "ThirdParty/", "", "Custom/Symbols",
    "ThirdParty\\Lib",
])
def test_scan_source_refuses(root, nokicad, source_dir):
    make_third_party(root, "Lib", LIB_FILES)
    previous = scan_all(root, kicad_fp_dir=nokicad)

    got = library_scanner.scan_source(root, previous, source_dir, nokicad)

    assert isinstance(got, Issue) and got.code == "rescan.full_needed"


def test_scan_source_without_a_previous_scan_needs_a_full_scan(root, nokicad):
    make_third_party(root, "Lib", LIB_FILES)

    got = library_scanner.scan_source(root, None, "ThirdParty/Lib", nokicad)

    assert isinstance(got, Issue) and got.code == "rescan.full_needed"


def test_scan_source_of_a_folder_that_is_gone_needs_a_full_scan(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad)

    assert isinstance(got, Issue) and got.code == "rescan.full_needed"


def test_remove_source_equals_full_scan_after_delete(root, nokicad):
    make_third_party(root, "Lib", {**LIB_FILES, "symbols/Shared.kicad_sym": _sym()})
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    assert any(i.code == "scan.nickname_collision" for i in previous.issues)
    shutil.rmtree(root / "ThirdParty" / "Lib")

    got = library_scanner.remove_source(previous, "ThirdParty/Lib", nokicad)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS))
    assert [lib.nickname for lib in got.symbol_libs] == ["Shared"]
    assert got.symbol_libs[0].collision_peers == []
    assert not any(i.code == "scan.nickname_collision" for i in got.issues)


def test_remove_source_leaves_the_other_sources_alone(root, nokicad):
    make_third_party(root, "Lib", LIB_FILES)
    make_third_party(root, "Other", {"symbols/Gamma.kicad_sym": _sym("Lib_FP:Z")})
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    shutil.rmtree(root / "ThirdParty" / "Lib")

    got = library_scanner.remove_source(previous, "ThirdParty/Lib", nokicad)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS))
    # the link of Gamma to the removed footprint library is a miss again
    assert any(i.code == "scan.footprint_lib_missing" and "Gamma" in i.text for i in got.issues)


def test_remove_source_refuses_to_drop_anything_else(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)

    for source_dir in ("Custom", "ThirdParty", "ThirdParty/.staging", ""):
        got = library_scanner.remove_source(previous, source_dir, nokicad)
        assert got == previous


def test_previous_is_never_mutated(root, nokicad):
    make_third_party(root, "Lib", {**LIB_FILES, "symbols/Shared.kicad_sym": _sym()})
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS)
    snapshot = copy.deepcopy(previous)

    library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad, model_vars=MODEL_VARS)
    assert previous == snapshot

    library_scanner.remove_source(previous, "ThirdParty/Lib", nokicad)
    assert previous == snapshot


def test_a_skipped_source_is_checked_again_by_scan_source(root, nokicad):
    make_third_party(root, "Lib", LIB_FILES)
    previous = scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS, skip=lambda source: source == "Lib")
    assert previous.skipped_sources == ["Lib"]

    got = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=nokicad, model_vars=MODEL_VARS))
    assert got.skipped_sources == []
    assert not any(i.code == "scan.models_skipped" for i in got.issues)


def test_an_atomic_named_library_of_a_source_is_judged_and_dropped_like_in_a_full_scan(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)
    make_third_party(root, "Lib", {"symbols/Atomic_Thing.kicad_sym": _sym("Lib_FP:Z")})
    full = scan_all(root, kicad_fp_dir=nokicad)
    assert any(i.code.startswith("atomic.") for i in full.issues)

    added = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad)
    _same_as_full_scan(added, full)

    shutil.rmtree(root / "ThirdParty" / "Lib")
    _same_as_full_scan(library_scanner.remove_source(added, "ThirdParty/Lib", nokicad), scan_all(root, kicad_fp_dir=nokicad))


def test_scan_source_reports_file_progress(root, nokicad):
    previous = scan_all(root, kicad_fp_dir=nokicad)
    files = {f"symbols/S{n}.kicad_sym": _sym() for n in range(2)}
    files.update({f"footprints/F{n}.pretty/A.kicad_mod": _mod() for n in range(3)})
    make_third_party(root, "Lib", files)
    calls: list[tuple[int, int]] = []

    got = library_scanner.scan_source(
        root, previous, "ThirdParty/Lib", nokicad, progress=lambda done, total: calls.append((done, total))
    )

    assert isinstance(got, ScanResult)
    assert calls and calls[-1] == (5, 5)
    assert {total for _done, total in calls} == {5}
    assert [done for done, _total in calls] == sorted(done for done, _total in calls)
    # without the keyword the call reports nothing and gives the same result
    plain = library_scanner.scan_source(root, previous, "ThirdParty/Lib", nokicad)
    _same_as_full_scan(plain, got)


# -- scan_own: Custom read again and merged into the last scan (Phase 22-16) -------------------------------------------------


@pytest.fixture
def own(tmp_path):
    """(collection root, fake KiCad footprint folder) with the atomic inventory in Custom and a catalog library beside it."""
    from customfixtures import write_atomic_files, write_fake_kicad

    root = make_collection(tmp_path / "repo")
    write_atomic_files(root / "Custom")
    footprints, _models = write_fake_kicad(tmp_path)
    make_third_party(root, "Lib", LIB_FILES)
    return root, footprints


def _atomic_symbols(*names: str) -> bytes:
    from customfixtures import atomic_lib, atomic_part

    return atomic_lib(tuple(atomic_part(name) for name in names))


def _of(issues, text: str):
    return sorted((i for i in issues if text in i.text), key=_key)


def test_scan_own_equals_a_full_scan_after_a_library_is_added(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    (root / "Custom" / "Symbols" / "Atomic_Brand_New.kicad_sym").write_bytes(_atomic_symbols("NEW-1", "NEW-2"))

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS))
    assert "Atomic_Brand_New" in {lib.nickname for lib in got.symbol_libs}
    assert "Atomic_Brand_New" not in {lib.nickname for lib in previous.symbol_libs}  # the old scan is never changed


def test_scan_own_equals_a_full_scan_after_a_library_changed(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    (root / "Custom" / "Symbols" / "Atomic_Connector.kicad_sym").write_bytes(_atomic_symbols("ONLY-ONE"))
    broken = root / "Custom" / "Footprints" / "Atomic_Footprints.pretty" / "GENERIC-2PIN.kicad_mod"
    broken.write_text(broken.read_text(encoding="utf-8").replace("GENERIC-2PIN.step", "GONE.step"), encoding="utf-8")

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS))
    assert any("GONE.step" in i.text for i in got.issues)
    assert not any("DS-EMPTY" in i.text for i in got.issues)  # the lines of the parts that left are gone


def test_scan_own_equals_a_full_scan_after_a_library_and_a_footprint_were_removed(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    (root / "Custom" / "Symbols" / "Atomic_Connector.kicad_sym").unlink()
    shutil.rmtree(root / "Custom" / "Footprints" / "Dup_Footprints.pretty")

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS))
    assert "Atomic_Connector" not in {lib.nickname for lib in got.symbol_libs}


def test_scan_own_equals_a_full_scan_for_an_emptied_custom(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    for child in (root / "Custom").iterdir():
        shutil.rmtree(child)

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS))
    assert {lib.source for lib in got.symbol_libs} == {"Lib"}  # only the catalog library is left


def test_scan_own_keeps_every_other_sources_libraries_and_lines(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    (root / "Custom" / "Symbols" / "Atomic_Brand_New.kicad_sym").write_bytes(_atomic_symbols("NEW-1"))

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    assert [lib for lib in got.symbol_libs if lib.source == "Lib"] == [lib for lib in previous.symbol_libs if lib.source == "Lib"]
    assert [lib for lib in got.footprint_libs if lib.source == "Lib"] == [
        lib for lib in previous.footprint_libs if lib.source == "Lib"
    ]
    for marker in ("ThirdParty/Lib", "[Alpha]"):
        assert _of(got.issues, marker) == _of(previous.issues, marker) and _of(previous.issues, marker)


def test_scan_own_reads_nothing_of_another_source(own, monkeypatch):
    import builtins
    import io

    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    (root / "Custom" / "Symbols" / "Atomic_Brand_New.kicad_sym").write_bytes(_atomic_symbols("NEW-1"))
    opened: list[str] = []
    real_open = builtins.open

    def spy(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    walked: list[str] = []
    real_walk = library_scanner.os.walk

    def walk_spy(top, *args, **kwargs):
        walked.append(str(top))
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(library_scanner.os, "walk", walk_spy)

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    assert isinstance(got, ScanResult)
    here = str(root).replace(chr(92), "/")
    inside = [path.replace(chr(92), "/") for path in walked if here in path.replace(chr(92), "/")]
    assert inside and all(path.startswith(here + "/Custom") for path in inside)  # nothing outside Custom is listed
    assert not [path for path in opened if "ThirdParty" in path.replace(chr(92), "/")]  # and no file of another source is read


def test_scan_own_after_a_skip_of_custom_checks_it_and_no_longer_counts_it_as_skipped(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS, skip=lambda source: source == "Custom")
    assert previous.skipped_sources == ["Custom"] and previous.models_unchecked

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS)

    _same_as_full_scan(got, scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS))
    assert got.skipped_sources == [] and got.models_unchecked == []
    assert previous.skipped_sources == ["Custom"]  # the old scan is never changed


def test_scan_own_calls_progress_without_going_down_and_ends_with_the_total(own):
    root, kicad = own
    previous = scan_all(root, kicad_fp_dir=kicad, model_vars=MODEL_VARS)
    seen = []

    got = library_scanner.scan_own(root, previous, kicad, model_vars=MODEL_VARS, progress=lambda done, total: seen.append((done, total)))

    assert isinstance(got, ScanResult) and seen
    assert [done for done, _total in seen] == sorted(done for done, _total in seen)
    assert seen[-1][0] == seen[-1][1] and len({total for _done, total in seen}) == 1


def test_scan_own_without_an_earlier_scan_or_without_custom_needs_a_full_scan(own, tmp_path):
    root, kicad = own
    got = library_scanner.scan_own(root, None, kicad)
    assert isinstance(got, Issue) and got.code == "rescan.full_needed"
    previous = scan_all(root, kicad_fp_dir=kicad)
    shutil.rmtree(root / "Custom")
    got = library_scanner.scan_own(root, previous, kicad)
    assert isinstance(got, Issue) and got.code == "rescan.full_needed"


def test_scan_own_needs_a_full_scan_when_an_atomic_name_is_shared_with_another_source(own):
    root, kicad = own
    make_third_party(root, "Other", {"symbols/Atomic_Connector.kicad_sym": _sym()})
    previous = scan_all(root, kicad_fp_dir=kicad)

    got = library_scanner.scan_own(root, previous, kicad)

    assert isinstance(got, Issue) and got.code == "rescan.full_needed"


def test_scan_own_needs_a_full_scan_when_an_atomic_library_of_another_source_links_a_footprint_of_custom(own):
    root, kicad = own
    make_third_party(root, "Other", {"symbols/Atomic_Third.kicad_sym": _sym("Atomic_Footprints:GENERIC-2PIN")})
    previous = scan_all(root, kicad_fp_dir=kicad)

    got = library_scanner.scan_own(root, previous, kicad)

    assert isinstance(got, Issue) and got.code == "rescan.full_needed"
