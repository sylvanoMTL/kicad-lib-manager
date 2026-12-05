"""The saved scan: round trip, freshness fingerprint, fallback notes, atomic save (O-01 to O-06)."""

import hashlib
import json
import os
import shutil
import sys
import types
from pathlib import Path

import pytest
from customfixtures import (
    ATOMIC_LIBRARIES,
    atomic_lib,
    atomic_part,
    write_atomic_custom,
    write_atomic_files,
    write_fake_kicad,
)
from gitfixtures import commit_file, make_superproject, requires_git
from installfixtures import vendor_footprint

from kicad_lib_manager import scan_cache
from kicad_lib_manager.library_scanner import (
    _collect_files,
    find_footprint_libs,
    find_symbol_libs,
    rescan_library,
    scan_all,
)
from kicad_lib_manager.models import Severity

NO_CHANGE = "Showing the saved scan from"
FALLBACK = "scanning the whole repository."
CONNECTOR = "Custom/Symbols/Atomic_Connector.kicad_sym"


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    write_atomic_custom(root)
    return root


@pytest.fixture
def kicad(tmp_path):
    footprints, _models = write_fake_kicad(tmp_path)
    return footprints


@pytest.fixture
def cache_file(tmp_path):
    return tmp_path / "state" / "scan_cache" / "abc.json"


def _saved(repo, kicad, cache_file):
    """Scan, save and return the scan result."""
    fp = scan_cache.fingerprint(repo, kicad)
    result = scan_all(repo, kicad_fp_dir=kicad)
    assert scan_cache.save(cache_file, repo, kicad, fp, result) is None
    return result


def _bump(path: Path, seconds: int = 5) -> None:
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + seconds * 1_000_000_000))


def _rewrite(cache_file: Path, edit) -> None:
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    edit(payload)
    cache_file.write_text(json.dumps(payload), encoding="utf-8")


# ── encode and decode ────────────────────────────────────────────────

def test_round_trip_keeps_every_field_and_drops_selection(repo, kicad):
    result = scan_all(repo, kicad_fp_dir=kicad)
    result.symbol_libs[0].selected = True
    result.footprint_libs[0].selected = True
    assert any(e.violations for lib in result.symbol_libs for e in lib.symbols)
    assert any(e.violations and any(v.fixes or v.fill for v in e.violations)
               for lib in result.symbol_libs for e in lib.symbols)

    data = json.loads(json.dumps(scan_cache.encode_result(result)))
    back = scan_cache.decode_result(data)

    result.symbol_libs[0].selected = False
    result.footprint_libs[0].selected = False
    assert back == result
    assert all(not lib.selected for lib in back.symbol_libs + back.footprint_libs)
    assert any(lib.collision_peers for lib in back.footprint_libs)


def test_round_trip_keeps_change_marks(tmp_path):
    from kicad_lib_manager.models import (
        ChangedFootprint, FootprintLibrary, ScanResult, SymbolEntry, SymbolLibrary,
    )
    result = ScanResult(
        symbol_libs=[SymbolLibrary("A", "Custom/A.kicad_sym", "Custom", symbols=[
            SymbolEntry("S", extends="P", status="new")])],
        footprint_libs=[FootprintLibrary("B", "Custom/B.pretty", "Custom", changed=[
            ChangedFootprint("F", "changed")])],
    )
    assert scan_cache.decode_result(json.loads(json.dumps(scan_cache.encode_result(result)))) == result


@pytest.mark.parametrize("edit", [
    lambda d: d["symbol_libs"][0].pop("nickname"),
    lambda d: d["symbol_libs"][0].update(nickname=5),
    lambda d: d["issues"].append(["loud", "x", "y"]),
    lambda d: d["issues"].append(["info", "x"]),
    lambda d: d["symbol_libs"][0].update(atomic="yes"),
    lambda d: d["footprint_libs"][0].update(changed=[["F", "gone"]]),
    lambda d: d.update(issues="none"),
])
def test_decode_rejects_odd_data(repo, kicad, edit):
    data = json.loads(json.dumps(scan_cache.encode_result(scan_all(repo, kicad_fp_dir=kicad))))
    edit(data)
    with pytest.raises((ValueError, TypeError, KeyError)):
        scan_cache.decode_result(data)


# ── fingerprint ──────────────────────────────────────────────────────

def test_fingerprint_records_exactly_the_scanner_inputs(repo, kicad):
    for skipped in ("env", "tests", "downloaded_examples"):
        (repo / skipped).mkdir()
        (repo / skipped / "X.kicad_sym").write_bytes(b"(kicad_symbol_lib)")
    (repo / "Custom" / "tests").mkdir()
    (repo / "Custom" / "tests" / "Inner.kicad_sym").write_bytes(b"(kicad_symbol_lib)")

    fp = scan_cache.fingerprint(repo, kicad)

    sym_keys = {k for k in fp["files"] if k.endswith(".kicad_sym")}
    assert sym_keys == {lib.rel_path for lib in find_symbol_libs(repo)}
    assert "Custom/tests/Inner.kicad_sym" in sym_keys
    assert not any(k.startswith(("env/", "tests/", "downloaded_examples/")) for k in fp["files"])
    assert set(fp["folders"]) == {lib.rel_path for lib in find_footprint_libs(repo)}
    mod_keys = {k for k in fp["files"] if k.endswith(".kicad_mod")}
    assert mod_keys == {f.relative_to(repo).as_posix() for f in _collect_files(repo, "*.kicad_mod")}
    assert any(k.startswith("Custom/3DModels/") for k in fp["files"])
    assert fp["complete"] is True
    assert json.loads(json.dumps(fp)) == fp


def test_fingerprint_changes_for_every_scanner_input(repo, kicad):
    base = scan_cache.fingerprint(repo, kicad)
    sym = repo / CONNECTOR

    _bump(sym)
    after_edit = scan_cache.fingerprint(repo, kicad)
    assert after_edit != base

    mod = repo / "Custom/Footprints/Atomic_Footprints.pretty/Extra.kicad_mod"
    mod.write_bytes(vendor_footprint("Extra"))
    after_add = scan_cache.fingerprint(repo, kicad)
    assert after_add != after_edit
    mod.unlink()
    assert scan_cache.fingerprint(repo, kicad)["files"] == after_edit["files"]

    (repo / "Custom" / "Footprints" / "Empty.pretty").mkdir()
    after_folder = scan_cache.fingerprint(repo, kicad)
    assert "Custom/Footprints/Empty.pretty" in after_folder["folders"]

    (repo / "Custom" / "3DModels" / "new.step").write_bytes(b"x")
    after_model = scan_cache.fingerprint(repo, kicad)
    assert after_model["files"] != after_folder["files"]

    (repo / "Custom" / ".gitignore").write_bytes(b"*.bak\n")
    assert scan_cache.fingerprint(repo, kicad)["files"] != after_model["files"]


def test_fingerprint_ignores_unrelated_files(repo, kicad):
    base = scan_cache.fingerprint(repo, kicad)
    (repo / "README.md").write_text("hello")
    (repo / "env").mkdir()
    (repo / "env" / "thing.kicad_mod").write_bytes(b"x")
    (repo / "Other" / "notes.txt").write_text("hello")
    assert scan_cache.fingerprint(repo, kicad) == base


def test_fingerprint_ignores_nested_git(repo, kicad):
    base = scan_cache.fingerprint(repo, kicad)
    (repo / "Custom" / ".git" / "objects" / "ab").mkdir(parents=True)
    (repo / "Custom" / ".git" / "objects" / "ab" / "cd.kicad_mod").write_bytes(b"x")
    (repo / "Custom" / ".git" / "x.pretty").mkdir()
    (repo / "Custom" / "Sub" / ".git" / "y.pretty").mkdir(parents=True)
    after = scan_cache.fingerprint(repo, kicad)
    assert after["files"] == base["files"]
    assert after["folders"] == base["folders"]


def test_fingerprint_reads_the_kicad_folder(repo, kicad, tmp_path):
    fp = scan_cache.fingerprint(repo, kicad)
    assert fp["kicad"][0] == str(kicad)
    assert fp["kicad"][1] is not None and fp["kicad"][2] is not None
    other = scan_cache.fingerprint(repo, tmp_path / "nowhere")
    assert other["kicad"] == [str(tmp_path / "nowhere"), None, None]


@pytest.mark.slow
@requires_git
def test_custom_git_part_follows_commits_not_pack_refs(tmp_path):
    repos = make_superproject(tmp_path / "git", populate=write_atomic_files)
    kicad = tmp_path / "no_kicad"
    detached = scan_cache.fingerprint(repos.parent, kicad)["custom_git"]
    assert detached and detached != "none"

    commit_file(repos, repos.custom, "Symbols/Extra.txt", b"x", "Add a file")
    committed = scan_cache.fingerprint(repos.parent, kicad)["custom_git"]
    assert committed != detached

    repos.git(repos.custom, "checkout", "-b", "feature")
    commit_file(repos, repos.custom, "Symbols/More.txt", b"y", "More")
    on_branch = scan_cache.fingerprint(repos.parent, kicad)["custom_git"]
    assert on_branch.startswith("ref: refs/heads/feature|")
    repos.git(repos.custom, "pack-refs", "--all")
    assert scan_cache.fingerprint(repos.parent, kicad)["custom_git"] == on_branch


def test_custom_git_state_rejects_unsafe_refs(tmp_path):
    custom = tmp_path / "Custom"
    (custom / ".git").mkdir(parents=True)
    (custom / ".git" / "HEAD").write_text("ref: refs/../../escape\n")
    assert scan_cache._custom_git_state(custom) is None
    (custom / ".git" / "HEAD").write_text("ref: heads/main\n")
    assert scan_cache._custom_git_state(custom) is None
    (custom / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    assert scan_cache._custom_git_state(custom) == "ref: refs/heads/main|"
    assert scan_cache._custom_git_state(tmp_path / "Missing") == "none"


# ── load_fresh ───────────────────────────────────────────────────────

def test_unchanged_repo_reuses_the_saved_result(repo, kicad, cache_file):
    result = _saved(repo, kicad, cache_file)

    check = scan_cache.load_fresh(cache_file, repo, kicad)

    assert check.result == result
    assert check.note.code == "cache.reused"
    assert check.note.severity is Severity.INFO
    assert check.note.text.startswith(NO_CHANGE)
    assert "no library file changed since then. Use Rescan for a full scan." in check.note.text
    assert check.fingerprint is not None


def test_missing_file(repo, kicad, cache_file):
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.missing"
    assert check.note.text == f"No saved scan yet; {FALLBACK}"


@pytest.mark.parametrize("text", ["{not json", "[]", "null", '{"format": 1}', "\x00\x01"])
def test_garbage_is_unreadable(repo, kicad, cache_file, text):
    cache_file.parent.mkdir(parents=True)
    cache_file.write_text(text, encoding="utf-8")
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.unreadable"
    assert check.note.text == f"The saved scan could not be read; {FALLBACK}"


def test_invalid_utf8_is_unreadable(repo, kicad, cache_file):
    cache_file.parent.mkdir(parents=True)
    cache_file.write_bytes(b"\xff\xfe\x00{")
    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.unreadable"


def test_oversized_file_is_unreadable(repo, kicad, cache_file, monkeypatch):
    _saved(repo, kicad, cache_file)
    monkeypatch.setattr(scan_cache, "MAX_CACHE_BYTES", 10)
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.unreadable"


def test_bad_saved_time_is_unreadable(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _rewrite(cache_file, lambda p: p.update(saved_at="yesterday"))
    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.unreadable"


def test_wrong_format_and_other_code_are_a_different_version(repo, kicad, cache_file, monkeypatch):
    _saved(repo, kicad, cache_file)
    text = f"The saved scan was made by a different version of this app; {FALLBACK}"

    _rewrite(cache_file, lambda p: p.update(format=99))
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert (check.result, check.note.code, check.note.text) == (None, "cache.other_version", text)

    _saved(repo, kicad, cache_file)
    monkeypatch.setattr(scan_cache, "_code_signature", lambda: "different")
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert (check.result, check.note.code, check.note.text) == (None, "cache.other_version", text)

    monkeypatch.setattr(scan_cache, "_code_signature", lambda: "")
    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.other_version"


def test_another_repo_root(repo, kicad, cache_file, tmp_path):
    _saved(repo, kicad, cache_file)
    other = tmp_path / "other"
    shutil.copytree(repo, other)
    check = scan_cache.load_fresh(cache_file, other, kicad)
    assert check.result is None
    assert check.note.code == "cache.other_copy"
    assert check.note.text == f"The saved scan belongs to another copy of the repository; {FALLBACK}"


def test_other_kicad_folder(repo, kicad, cache_file, tmp_path):
    _saved(repo, kicad, cache_file)
    check = scan_cache.load_fresh(cache_file, repo, tmp_path / "other_kicad")
    assert check.result is None
    assert check.note.code == "cache.kicad_changed"
    assert check.note.text == f"The KiCad footprint folder changed since the saved scan; {FALLBACK}"


def test_one_and_many_edited_files(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _bump(repo / CONNECTOR)
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.stale"
    assert check.note.text == f"1 library file changed since the saved scan; {FALLBACK}"
    assert check.fingerprint is not None

    _bump(repo / "Custom/Symbols/Atomic_Empty.kicad_sym")
    _bump(repo / "Custom/Symbols/Atomic_Regulator.kicad_sym")
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.note.text == f"3 library files changed since the saved scan; {FALLBACK}"


def test_added_and_removed_folder_and_model_count(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    (repo / "Custom" / "Footprints" / "Empty.pretty").mkdir()
    assert "1 library file changed" in scan_cache.load_fresh(cache_file, repo, kicad).note.text
    (repo / "Custom" / "Footprints" / "Empty.pretty").rmdir()
    (repo / "Custom" / "3DModels" / "z.step").write_bytes(b"1")
    assert "1 library file changed" in scan_cache.load_fresh(cache_file, repo, kicad).note.text


@pytest.mark.slow
@requires_git
def test_a_custom_commit_forces_a_full_scan(tmp_path):
    repos = make_superproject(tmp_path / "git", populate=write_atomic_files)
    kicad = tmp_path / "no_kicad"
    cache_file = tmp_path / "cache.json"
    fp = scan_cache.fingerprint(repos.parent, kicad)
    result = scan_all(repos.parent, kicad_fp_dir=kicad)
    assert scan_cache.save(cache_file, repos.parent, kicad, fp, result) is None
    assert scan_cache.load_fresh(cache_file, repos.parent, kicad).note.code == "cache.reused"

    commit_file(repos, repos.custom, "Notes.txt", b"x", "Commit that touches no library file")

    check = scan_cache.load_fresh(cache_file, repos.parent, kicad)
    assert check.result is None
    assert check.note.code == "cache.custom_commit"
    assert check.note.text == (
        "The Custom library was committed or switched to another version since the "
        f"saved scan; {FALLBACK}"
    )


def test_incomplete_fingerprint_is_never_fresh(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _rewrite(cache_file, lambda p: p["fingerprint"].update(complete=False))
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.incomplete"
    assert check.note.text == f"Could not check every library file for changes; {FALLBACK}"


def test_library_the_freshness_check_did_not_see(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)

    def add_ghost(payload):
        payload["result"]["symbol_libs"][0]["rel_path"] = "Custom/Symbols/Ghost.kicad_sym"

    _rewrite(cache_file, add_ghost)
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.unreadable"


def test_decode_failure_is_unreadable(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _rewrite(cache_file, lambda p: p["result"]["issues"].append(["loud", "x", "y"]))
    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.unreadable"


# ── save ─────────────────────────────────────────────────────────────

def test_save_into_a_folder_warns_and_raises_nothing(repo, kicad, tmp_path):
    target = tmp_path / "is_a_folder"
    target.mkdir()
    fp = scan_cache.fingerprint(repo, kicad)
    issue = scan_cache.save(target, repo, kicad, fp, scan_all(repo, kicad_fp_dir=kicad))
    assert issue is not None
    assert issue.severity is Severity.WARNING
    assert issue.code == "cache.save_failed"
    assert issue.text.startswith("Could not save this scan for the next start: ")


def test_save_without_fingerprint_warns(repo, kicad, cache_file):
    issue = scan_cache.save(cache_file, repo, kicad, None, scan_all(repo, kicad_fp_dir=kicad))
    assert issue.code == "cache.save_failed"
    assert "the library files could not be listed" in issue.text
    assert not cache_file.exists()


def test_save_leaves_no_temp_file_and_no_selection(repo, kicad, cache_file):
    result = scan_all(repo, kicad_fp_dir=kicad)
    result.symbol_libs[0].selected = True
    assert scan_cache.save(cache_file, repo, kicad, scan_cache.fingerprint(repo, kicad), result) is None
    assert [p.name for p in cache_file.parent.iterdir()] == [cache_file.name]
    assert '"selected"' not in cache_file.read_text(encoding="utf-8")


def test_code_signature_is_stable_and_hex():
    first = scan_cache._code_signature()
    assert first == scan_cache._code_signature()
    assert len(first) == 64


PACKAGE = Path(scan_cache.__file__).parent


def test_code_signature_covers_the_scan_modules_only():
    files = set(scan_cache._scan_code_files(PACKAGE))

    assert files >= {
        "library_scanner.py", "scan_cache.py", "models.py", "atomic_check.py", "changes.py",
        "kicad_files.py", "sexpr.py", "fsutil.py", "manufacturers.py", "gitops.py",
        "importer/__init__.py", "importer/fieldrules.py", "importer/package.py",
    }
    assert not files & {"main_window.py", "settings.py", "table_generator.py", "importer/planner.py"}
    assert not any(name.startswith("widgets/") for name in files)
    assert not any(name.startswith("..") or name == "kicad_lib_manager.py" for name in files)
    assert sorted(files) == scan_cache._scan_code_files(PACKAGE)


@pytest.fixture
def package_copy(tmp_path):
    copy = tmp_path / "copy" / "kicad_lib_manager"
    shutil.copytree(PACKAGE, copy, ignore=shutil.ignore_patterns("__pycache__"))
    return copy


def _append(path: Path, text: str = "\n# edited\n") -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(text)


def test_code_signature_follows_scan_code_edits(package_copy):
    base = scan_cache._code_signature_of(package_copy)
    assert len(base) == 64 and all(c in "0123456789abcdef" for c in base)
    assert base == scan_cache._code_signature_of(package_copy)

    for outside in ("widgets/help_dialog.py", "main_window.py", "settings.py"):
        _append(package_copy / outside)
        assert scan_cache._code_signature_of(package_copy) == base, outside

    for inside in ("atomic_check.py", "importer/fieldrules.py", "models.py"):
        before = scan_cache._code_signature_of(package_copy)
        _append(package_copy / inside)
        assert scan_cache._code_signature_of(package_copy) != before, inside

    before = scan_cache._code_signature_of(package_copy)
    (package_copy / "newmod.py").write_text("VALUE = 1\n", encoding="utf-8")
    _append(package_copy / "library_scanner.py", "\nfrom . import newmod  # noqa\n")
    assert "newmod.py" in scan_cache._scan_code_files(package_copy)
    assert scan_cache._code_signature_of(package_copy) != before


def test_code_signature_of_an_unparsable_closure_module_is_empty(package_copy):
    _append(package_copy / "atomic_check.py", "\ndef broken(:\n")
    assert scan_cache._code_signature_of(package_copy) == ""


# ── the compiled signature (Phase 21: PKG-04, D-06 Nuitka) ───────────

def _compiled_with(monkeypatch, value=None, *, build_info=True):
    """Fake a compiled build (Nuitka sets __compiled__ in every module) whose generated _build_info holds SCAN_CODE_HASH=value."""
    scan_cache._code_signature.cache_clear()
    monkeypatch.setattr(scan_cache, "__compiled__", True, raising=False)
    if build_info:
        namespace = types.SimpleNamespace() if value is None else types.SimpleNamespace(SCAN_CODE_HASH=value)
        monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", namespace)
    else:
        monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", None)


@pytest.fixture(autouse=True)
def _fresh_signature_cache():
    real = scan_cache._code_signature  # a test may replace it by a lambda; the real one is cleared at both ends
    real.cache_clear()
    yield
    real.cache_clear()


def test_compiled_signature_comes_from_the_build_hash(monkeypatch):
    _compiled_with(monkeypatch, "a1" * 32)
    signature = scan_cache._code_signature()
    assert len(signature) == 64 and all(c in "0123456789abcdef" for c in signature)
    assert signature == hashlib.sha256(("frozen|" + "a1" * 32).encode()).hexdigest()


def test_compiled_signature_is_stable_for_one_build(monkeypatch):
    _compiled_with(monkeypatch, "b2" * 32)
    first = scan_cache._code_signature()
    scan_cache._code_signature.cache_clear()
    assert scan_cache._code_signature() == first != ""


def test_compiled_signature_changes_with_the_scan_code(monkeypatch):
    _compiled_with(monkeypatch, "c3" * 32)
    first = scan_cache._code_signature()
    _compiled_with(monkeypatch, "d4" * 32)
    assert scan_cache._code_signature() not in ("", first)


def test_compiled_signature_differs_from_the_source_one(monkeypatch):
    source = scan_cache._code_signature()
    _compiled_with(monkeypatch, "e5" * 32)
    assert scan_cache._code_signature() != source


def test_sys_frozen_alone_is_a_source_run(monkeypatch):
    # PyInstaller's marker is no longer a detection: only Nuitka's __compiled__ switches the signature
    source = scan_cache._code_signature_of(Path(scan_cache.__file__).parent)
    scan_cache._code_signature.cache_clear()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", types.SimpleNamespace(SCAN_CODE_HASH="a0" * 32))
    assert scan_cache._code_signature() == source != ""


@pytest.mark.parametrize("how", ["no module", "no attribute", "empty value", "not text"])
def test_compiled_signature_is_empty_without_build_info(how, repo, kicad, cache_file, monkeypatch):
    _saved(repo, kicad, cache_file)  # a saved scan of the source run
    if how == "no module":
        _compiled_with(monkeypatch, build_info=False)
    elif how == "no attribute":
        _compiled_with(monkeypatch)
    elif how == "empty value":
        _compiled_with(monkeypatch, "")
    else:
        _compiled_with(monkeypatch, 12345)
    assert scan_cache._code_signature() == ""
    # an empty signature never matches a saved scan, as today
    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.other_version"


def test_compiled_saved_scan_is_reused_by_the_next_process(repo, kicad, cache_file, monkeypatch):
    _compiled_with(monkeypatch, "f6" * 32)
    saved = _saved(repo, kicad, cache_file)
    scan_cache._code_signature.cache_clear()  # a new process of the same build
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.note.code == "cache.reused"
    assert check.result == saved


def test_build_info_is_not_part_of_the_source_hash(package_copy):
    base = scan_cache._code_signature_of(package_copy)
    (package_copy / "_build_info.py").write_text('SCAN_CODE_HASH = "x"\n', encoding="utf-8")
    assert scan_cache._code_signature_of(package_copy) == base
    assert "_build_info.py" not in scan_cache._scan_code_files(package_copy)


# ── skipped sources in the saved scan (G-12-21) ──────────────────────

WE_TEST = "WurthElektronik/KiCad-Library/footprints/WE_Test.pretty"
WE_OTHER = "WurthElektronik/KiCad-Library/footprints/WE_Other.pretty"
SKIPPED_NOTE = "The 3D model paths of WurthElektronik were skipped in that scan; use Rescan for a full scan."
SKIPPED_NOTE_EXCEPT = (
    "The 3D model paths of WurthElektronik were skipped in that scan, except WE_Test (rescanned since); "
    "use Rescan for a full scan."
)


def _write_wurth(repo):
    """Two WurthElektronik footprint libraries, each with one footprint holding an absolute model path."""
    for folder, name in ((WE_TEST, "WE_FP_A"), (WE_OTHER, "WE_FP_C")):
        path = repo / folder
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{name}.kicad_mod").write_bytes(f'(footprint "{name}"\n  (model "C:/m/{name}.step")\n)\n'.encode())


def _skip_wurth(source):
    return source == "WurthElektronik"


def test_skipped_scan_round_trips(repo, kicad):
    _write_wurth(repo)
    result = scan_all(repo, kicad_fp_dir=kicad, skip=lambda s: True)
    assert result.skipped_sources and result.models_unchecked
    assert any(i.code == "scan.models_skipped" for i in result.issues)

    back = scan_cache.decode_result(json.loads(json.dumps(scan_cache.encode_result(result))))

    assert back == result
    assert back.skipped_sources == result.skipped_sources
    assert back.models_unchecked == result.models_unchecked


@pytest.mark.parametrize("edit", [
    lambda d: d.pop("skipped_sources"),
    lambda d: d.pop("models_unchecked"),
    lambda d: d.update(skipped_sources="WurthElektronik"),
    lambda d: d.update(models_unchecked={"a": 1}),
    lambda d: d.update(skipped_sources=["WurthElektronik", 5]),
    lambda d: d.update(models_unchecked=[None]),
])
def test_decode_rejects_odd_skip_records(repo, kicad, edit):
    data = json.loads(json.dumps(scan_cache.encode_result(scan_all(repo, kicad_fp_dir=kicad))))
    edit(data)
    with pytest.raises((ValueError, TypeError, KeyError)):
        scan_cache.decode_result(data)


def test_reuse_note_names_the_skipped_sources(repo, kicad, cache_file):
    _write_wurth(repo)
    fp = scan_cache.fingerprint(repo, kicad)
    result = scan_all(repo, kicad_fp_dir=kicad, skip=_skip_wurth)
    assert result.skipped_sources == ["WurthElektronik"]
    assert scan_cache.save(cache_file, repo, kicad, fp, result) is None

    check = scan_cache.load_fresh(cache_file, repo, kicad)

    assert check.result == result
    assert check.result.skipped_sources == ["WurthElektronik"]
    assert check.result.models_unchecked == [WE_OTHER, WE_TEST]
    assert check.note.code == "cache.reused"
    assert "no library file changed since then." in check.note.text
    assert SKIPPED_NOTE in check.note.text


def test_reuse_note_names_a_library_rescanned_since(repo, kicad, cache_file):
    _write_wurth(repo)
    fp = scan_cache.fingerprint(repo, kicad)
    skipped = scan_all(repo, kicad_fp_dir=kicad, skip=_skip_wurth)
    result = rescan_library(repo, skipped, "footprint", WE_TEST, kicad).result
    assert result.models_unchecked == [WE_OTHER]
    assert scan_cache.save(cache_file, repo, kicad, fp, result) is None

    check = scan_cache.load_fresh(cache_file, repo, kicad)

    assert check.result == result
    assert SKIPPED_NOTE_EXCEPT in check.note.text


def test_unskipped_scan_keeps_todays_note(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.note.code == "cache.reused"
    assert check.note.text.endswith("no library file changed since then. Use Rescan for a full scan.")
    assert "were skipped" not in check.note.text


def test_format_1_saved_scan_is_a_different_version(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _rewrite(cache_file, lambda p: p.update(format=1))
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.other_version"


# ── update_library ───────────────────────────────────────────────────

def _edit_connector(repo):
    path = repo / CONNECTOR
    symbols = next(lib.symbols for lib in ATOMIC_LIBRARIES if lib.name == "Atomic_Connector")
    path.write_bytes(atomic_lib(symbols + (atomic_part("NEW-ONE"),)))
    return path


def test_update_library_refreshes_only_that_librarys_keys(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _edit_connector(repo)
    entries = scan_cache.library_entries(repo, scan_cache.KIND_SYMBOL, CONNECTOR)
    assert entries["complete"] is True and list(entries["files"]) == [CONNECTOR]
    new_result = scan_all(repo, kicad_fp_dir=kicad)

    note = scan_cache.update_library(
        cache_file, repo, kicad, new_result, scan_cache.KIND_SYMBOL, CONNECTOR, entries
    )

    assert note is None
    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.note.code == "cache.reused"
    assert check.result == new_result
    assert any(e.name == "NEW-ONE" for lib in check.result.symbol_libs for e in lib.symbols)


def test_update_library_keeps_other_changes_stale(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    _edit_connector(repo)
    _bump(repo / "Custom/Symbols/Atomic_Empty.kicad_sym")
    entries = scan_cache.library_entries(repo, scan_cache.KIND_SYMBOL, CONNECTOR)

    assert scan_cache.update_library(
        cache_file, repo, kicad, scan_all(repo, kicad_fp_dir=kicad),
        scan_cache.KIND_SYMBOL, CONNECTOR, entries,
    ) is None

    check = scan_cache.load_fresh(cache_file, repo, kicad)
    assert check.result is None
    assert check.note.code == "cache.stale"
    assert "1 library file changed" in check.note.text


def test_update_footprint_library_replaces_its_folder_keys(repo, kicad, cache_file):
    rel = "Custom/Footprints/Atomic_Footprints.pretty"
    _saved(repo, kicad, cache_file)
    (repo / rel / "Brand_New.kicad_mod").write_bytes(vendor_footprint("Brand_New"))
    (repo / rel / "GENERIC-2PIN.kicad_mod").unlink()
    entries = scan_cache.library_entries(repo, scan_cache.KIND_FOOTPRINT, rel)
    assert rel in entries["folders"]
    assert f"{rel}/Brand_New.kicad_mod" in entries["files"]
    assert f"{rel}/GENERIC-2PIN.kicad_mod" not in entries["files"]

    assert scan_cache.update_library(
        cache_file, repo, kicad, scan_all(repo, kicad_fp_dir=kicad),
        scan_cache.KIND_FOOTPRINT, rel, entries,
    ) is None

    assert scan_cache.load_fresh(cache_file, repo, kicad).note.code == "cache.reused"


def test_update_library_without_a_saved_scan_writes_nothing(repo, kicad, cache_file):
    entries = scan_cache.library_entries(repo, scan_cache.KIND_SYMBOL, CONNECTOR)
    note = scan_cache.update_library(
        cache_file, repo, kicad, scan_all(repo, kicad_fp_dir=kicad),
        scan_cache.KIND_SYMBOL, CONNECTOR, entries,
    )
    assert note.code == "cache.not_updated"
    assert note.text == "The saved scan was not updated, so the next start scans the whole repository."
    assert not cache_file.exists()


def test_update_library_with_incomplete_entries_writes_nothing(repo, kicad, cache_file):
    _saved(repo, kicad, cache_file)
    before = cache_file.read_bytes()
    entries = scan_cache.library_entries(repo, scan_cache.KIND_SYMBOL, "Custom/Symbols/Gone.kicad_sym")
    assert entries["complete"] is False
    note = scan_cache.update_library(
        cache_file, repo, kicad, scan_all(repo, kicad_fp_dir=kicad),
        scan_cache.KIND_SYMBOL, "Custom/Symbols/Gone.kicad_sym", entries,
    )
    assert note.code == "cache.not_updated"
    assert cache_file.read_bytes() == before
    assert scan_cache.update_library(
        cache_file, repo, kicad, scan_all(repo, kicad_fp_dir=kicad),
        scan_cache.KIND_SYMBOL, CONNECTOR, None,
    ).code == "cache.not_updated"
