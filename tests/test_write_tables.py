"""write_project_tables and restore_backup_pair report through Issue lists and never raise."""

import errno
import os
import stat

import pytest
from tablefixtures import write_tables_issues

from kicad_lib_manager import fsutil
from kicad_lib_manager import table_generator as tg
from kicad_lib_manager.models import FootprintLibrary, Issue, Severity, SymbolLibrary


def _sym(name="New"):
    return SymbolLibrary(name, f"Custom/Symbols/{name}.kicad_sym", "Custom", selected=True)


def _fp(name="NewFP"):
    return FootprintLibrary(name, f"Custom/Footprints/{name}.pretty", "Custom", selected=True)


def test_write_tables_into_empty_folder_writes_both(tmp_path):
    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])
    assert [(i.code, i.severity) for i in issues] == [
        ("table.written", Severity.SUCCESS),
        ("table.written", Severity.SUCCESS),
    ]
    assert (tmp_path / "sym-lib-table").read_text(encoding="utf-8").startswith("(sym_lib_table")
    assert (tmp_path / "fp-lib-table").read_text(encoding="utf-8").startswith("(fp_lib_table")
    assert not list(tmp_path.glob("*_backup_*"))


def test_unparseable_table_is_not_backed_up_or_written_and_other_table_still_is(tmp_path):
    broken = b"(sym_lib_table\n  (version 7)\n"
    (tmp_path / "sym-lib-table").write_bytes(broken)

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])

    errors = [i for i in issues if i.severity is Severity.ERROR]
    assert len(errors) == 1
    assert "line" in errors[0].text and "col" in errors[0].text
    assert (tmp_path / "sym-lib-table").read_bytes() == broken
    assert not list(tmp_path.glob("sym-lib-table_backup_*"))
    assert (tmp_path / "fp-lib-table").read_text(encoding="utf-8").startswith("(fp_lib_table")
    assert [i.code for i in issues if i.severity is Severity.SUCCESS] == ["table.written"]


def test_restore_pair_restores_both_after_backing_up_current(tmp_path):
    (tmp_path / "sym-lib-table").write_bytes(b"cur-sym")
    (tmp_path / "fp-lib-table").write_bytes(b"cur-fp")
    (tmp_path / "sym-lib-table_backup_2").write_bytes(b"old-sym")
    (tmp_path / "fp-lib-table_backup_2").write_bytes(b"old-fp")

    issues = tg.restore_backup_pair(tmp_path, 2)

    assert (tmp_path / "sym-lib-table").read_bytes() == b"old-sym"
    assert (tmp_path / "fp-lib-table").read_bytes() == b"old-fp"
    assert (tmp_path / "sym-lib-table_backup_3").read_bytes() == b"cur-sym"
    assert (tmp_path / "fp-lib-table_backup_3").read_bytes() == b"cur-fp"
    assert [i.code for i in issues] == [
        "table.backed_up", "table.restored", "table.backed_up", "table.restored",
    ]
    restored = [i for i in issues if i.code == "table.restored"]
    assert [i.severity for i in restored] == [Severity.SUCCESS, Severity.SUCCESS]


def test_restore_pair_with_missing_fp_backup_restores_only_sym(tmp_path):
    (tmp_path / "sym-lib-table").write_bytes(b"cur-sym")
    (tmp_path / "fp-lib-table").write_bytes(b"cur-fp")
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")

    issues = tg.restore_backup_pair(tmp_path, 1)

    assert (tmp_path / "sym-lib-table").read_bytes() == b"old-sym"
    assert (tmp_path / "fp-lib-table").read_bytes() == b"cur-fp"
    assert [i.code for i in issues].count("table.restored") == 1


def test_restore_pair_without_current_table_skips_the_safety_backup(tmp_path):
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")

    issues = tg.restore_backup_pair(tmp_path, 1)

    assert (tmp_path / "sym-lib-table").read_bytes() == b"old-sym"
    assert [i.code for i in issues] == ["table.restored"]


def test_restore_pair_read_only_current_table_is_an_error_issue_not_an_exception(tmp_path):
    current = tmp_path / "sym-lib-table"
    current.write_bytes(b"cur-sym")
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")
    os.chmod(current, stat.S_IREAD)
    try:
        issues = tg.restore_backup_pair(tmp_path, 1)
        errors = [i for i in issues if i.severity is Severity.ERROR]
        assert [i.code for i in errors] == ["fs.read_only"]
        assert not [i for i in issues if i.code == "table.restored"]
        assert current.read_bytes() == b"cur-sym"
    finally:
        for f in tmp_path.iterdir():
            os.chmod(f, stat.S_IREAD | stat.S_IWRITE)


# -- per-table failure matrix (HARD-02) -------------------------------------------------

SYM_TABLE = b"(sym_lib_table\n  (version 7)\n)\n"
FP_TABLE = b"(fp_lib_table\n  (version 7)\n)\n"


def _seed(folder, sym=SYM_TABLE, fp=FP_TABLE):
    (folder / "sym-lib-table").write_bytes(sym)
    (folder / "fp-lib-table").write_bytes(fp)


def _fail_replace_for(monkeypatch, target_name, exc):
    """Make os.replace fail for one table and skip the real 1 s lock-retry wait."""
    real_replace = os.replace
    real_write = fsutil.atomic_write_bytes

    def replace(src, dst):
        if os.path.basename(dst) == target_name:
            raise exc
        return real_replace(src, dst)

    def quick_write(path, data, *, retry_delays=(), sleep=None):
        return real_write(path, data, retry_delays=(0.0,), sleep=lambda s: None)

    monkeypatch.setattr(fsutil.os, "replace", replace)
    monkeypatch.setattr(fsutil, "atomic_write_bytes", quick_write)


def _errors(issues):
    return [i for i in issues if i.severity is Severity.ERROR]


def test_read_only_sym_table_gives_one_error_and_fp_table_is_still_written(tmp_path):
    _seed(tmp_path)
    sym = tmp_path / "sym-lib-table"
    os.chmod(sym, stat.S_IREAD)
    try:
        issues = write_tables_issues(tmp_path, [_sym()], [_fp()])
        (error,) = _errors(issues)
        assert error.code == "fs.read_only" and "sym-lib-table" in error.text
        assert sym.read_bytes() == SYM_TABLE
        assert (tmp_path / "fp-lib-table").read_bytes() != FP_TABLE
        assert [i.code for i in issues if i.severity is Severity.SUCCESS] == ["table.written"]
    finally:
        os.chmod(sym, stat.S_IREAD | stat.S_IWRITE)


def test_locked_fp_table_gives_one_error_and_sym_table_is_still_written(tmp_path, monkeypatch):
    _seed(tmp_path)
    _fail_replace_for(monkeypatch, "fp-lib-table", PermissionError(errno.EACCES, "in use"))

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])

    (error,) = _errors(issues)
    assert error.code == "fs.locked" and "fp-lib-table" in error.text
    assert (tmp_path / "fp-lib-table").read_bytes() == FP_TABLE
    assert (tmp_path / "sym-lib-table").read_bytes() != SYM_TABLE
    assert [i.code for i in issues if i.severity is Severity.SUCCESS] == ["table.written"]
    assert not list(tmp_path.glob(".*.tmp"))


def test_backup_failure_blocks_only_that_table(tmp_path, monkeypatch):
    _seed(tmp_path)
    real_backup = fsutil.backup_file
    failure = Issue(Severity.ERROR, "fs.backup_failed", "Could not back up sym-lib-table: disk full")

    def backup(path, backup_dir, **kwargs):
        return failure if path.name == "sym-lib-table" else real_backup(path, backup_dir, **kwargs)

    monkeypatch.setattr(fsutil, "backup_file", backup)

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])

    assert _errors(issues) == [failure]
    assert (tmp_path / "sym-lib-table").read_bytes() == SYM_TABLE
    assert (tmp_path / "fp-lib-table").read_bytes() != FP_TABLE


def test_interrupted_replace_keeps_the_table_and_the_backup_made_before_it(tmp_path, monkeypatch):
    _seed(tmp_path)
    _fail_replace_for(monkeypatch, "sym-lib-table", OSError(errno.EIO, "I/O error"))

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])

    (error,) = _errors(issues)
    assert error.code == "fs.write_failed"
    assert (tmp_path / "sym-lib-table").read_bytes() == SYM_TABLE
    assert (tmp_path / "sym-lib-table_backup_1").read_bytes() == SYM_TABLE


def test_both_tables_of_one_generate_share_the_next_backup_number(tmp_path):
    _seed(tmp_path)
    (tmp_path / "sym-lib-table_backup_3").write_bytes(b"old-sym")
    (tmp_path / "fp-lib-table_backup_1").write_bytes(b"old-fp")

    write_tables_issues(tmp_path, [_sym()], [_fp()])

    assert (tmp_path / "sym-lib-table_backup_4").read_bytes() == SYM_TABLE
    assert (tmp_path / "fp-lib-table_backup_4").read_bytes() == FP_TABLE
    assert tg.list_backup_pairs(tmp_path)[0] == (
        4, tmp_path / "sym-lib-table_backup_4", tmp_path / "fp-lib-table_backup_4",
    )


def test_refused_sym_table_still_leaves_the_fp_backup_on_the_shared_number(tmp_path):
    _seed(tmp_path, sym=b"(sym_lib_table\n  (version 7)\n")
    (tmp_path / "sym-lib-table_backup_3").write_bytes(b"old-sym")

    write_tables_issues(tmp_path, [_sym()], [_fp()])

    assert (tmp_path / "fp-lib-table_backup_4").read_bytes() == FP_TABLE
    assert not (tmp_path / "sym-lib-table_backup_4").exists()


def test_unchanged_table_is_neither_backed_up_nor_rewritten(tmp_path):
    write_tables_issues(tmp_path, [_sym()], [_fp()])
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])

    assert [(i.code, i.severity) for i in issues] == [
        ("table.unchanged", Severity.INFO),
        ("table.unchanged", Severity.INFO),
    ]
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()} == before


def test_deselecting_a_library_is_reported_once_as_removed(tmp_path):
    write_tables_issues(tmp_path, [_sym()], [_fp()])

    deselected = SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=False)
    issues = write_tables_issues(tmp_path, [deselected], [])
    (removed,) = [i for i in issues if i.code == "table.removed_unticked"]
    assert removed.severity is Severity.INFO and "New" in removed.text
    assert removed.text == (
        f"Removed 1 symbol library from the library lists of {tmp_path.name} because it is not ticked: New."
    )


def _seed_managed(folder, sym_names, fp_names):
    """Write a project's two lists holding managed rows for the given library names."""
    write_tables_issues(
        folder, [_sym(name) for name in sym_names], [_fp(name) for name in fp_names],
    )


def _unticked(libs):
    return [type(lib)(lib.nickname, lib.rel_path, lib.source, selected=False) for lib in libs]


def test_removed_rows_are_named_by_reason_after_the_per_file_lines(tmp_path):
    _seed_managed(tmp_path, ["A", "B", "G", "Keep"], ["F", "H", "KeepFP"])
    # A, B and F are scanned but unticked; G and H have left the collection (not in the scan)
    syms = _unticked([_sym("A"), _sym("B")]) + [_sym("Keep")]
    fps = _unticked([_fp("F")]) + [_fp("KeepFP")]

    result = tg.write_project_tables(tmp_path, syms, fps, name="board")

    codes = [(i.code, i.severity) for i in result.issues]
    tail = codes[-4:]
    assert tail == [
        ("table.removed_unticked", Severity.INFO),
        ("table.removed_unticked", Severity.INFO),
        ("table.removed_gone", Severity.WARNING),
        ("table.removed_gone", Severity.WARNING),
    ]
    texts = [i.text for i in result.issues[-4:]]
    assert texts == [
        "Removed 2 symbol libraries from the library lists of board because they are not ticked: A, B.",
        "Removed 1 footprint library from the library lists of board because it is not ticked: F.",
        "Removed 1 symbol library from the library lists of board because it is no longer in your collection: G. "
        "Parts from it stop loading in this project.",
        "Removed 1 footprint library from the library lists of board because it is no longer in your collection: H. "
        "Parts from it stop loading in this project.",
    ]
    # the per-entry stale lines and the old deselected line are gone
    assert not [i for i in result.issues if i.code in ("table.stale_managed", "table.removed")]
    assert result.sym_unticked == ("A", "B") and result.fp_unticked == ("F",)
    assert result.sym_gone == ("G",) and result.fp_gone == ("H",)


def test_gone_lines_pluralise_and_cap_their_names(tmp_path):
    names = [f"L{n}" for n in range(1, 8)]
    _seed_managed(tmp_path, names, [])
    syms = [_sym(n) for n in names[:5]]  # L6 and L7 leave the collection

    result = tg.write_project_tables(tmp_path, syms, [], name="board")

    (line,) = [i for i in result.issues if i.code == "table.removed_gone"]
    assert line.text == (
        "Removed 2 symbol libraries from the library lists of board because they are no longer in your collection: "
        "L6, L7. Parts from them stop loading in this project."
    )

    _seed_managed(tmp_path, names, [])
    result = tg.write_project_tables(tmp_path, _unticked([_sym(n) for n in names]), [], name="board")
    (line,) = [i for i in result.issues if i.code == "table.removed_unticked"]
    assert line.text == (
        "Removed 7 symbol libraries from the library lists of board because they are not ticked: "
        "L1, L2, L3, L4, L5 and 2 more."
    )


def test_a_table_that_could_not_be_written_reports_no_removal(tmp_path, monkeypatch):
    _seed_managed(tmp_path, ["A", "G"], [])
    syms = _unticked([_sym("A")])
    _fail_replace_for(monkeypatch, "sym-lib-table", PermissionError(errno.EACCES, "in use"))

    result = tg.write_project_tables(tmp_path, syms, [], name="board")

    assert result.failed is True
    assert not [i for i in result.issues if i.code.startswith("table.removed")]
    assert (result.sym_unticked, result.sym_gone) == ((), ())


def test_restore_makes_both_safety_copies_on_one_shared_number(tmp_path):
    _seed(tmp_path, sym=b"cur-sym", fp=b"cur-fp")
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")
    (tmp_path / "sym-lib-table_backup_5").write_bytes(b"newer-sym")
    (tmp_path / "fp-lib-table_backup_1").write_bytes(b"old-fp")

    tg.restore_backup_pair(tmp_path, 1)

    assert (tmp_path / "sym-lib-table_backup_6").read_bytes() == b"cur-sym"
    assert (tmp_path / "fp-lib-table_backup_6").read_bytes() == b"cur-fp"


def test_restore_with_a_locked_fp_table_gives_one_error_and_still_restores_sym(tmp_path, monkeypatch):
    _seed(tmp_path, sym=b"cur-sym", fp=b"cur-fp")
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")
    (tmp_path / "fp-lib-table_backup_1").write_bytes(b"old-fp")
    _fail_replace_for(monkeypatch, "fp-lib-table", PermissionError(errno.EACCES, "in use"))

    issues = tg.restore_backup_pair(tmp_path, 1)

    (error,) = _errors(issues)
    assert error.code == "fs.locked" and "fp-lib-table" in error.text
    assert (tmp_path / "sym-lib-table").read_bytes() == b"old-sym"
    assert (tmp_path / "fp-lib-table").read_bytes() == b"cur-fp"


def test_destination_that_is_a_file_gives_one_error_and_no_exception(tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_bytes(b"x")

    issues = write_tables_issues(blocker, [_sym()], [_fp()])

    assert len(issues) == 1 and issues[0].severity is Severity.ERROR


def test_writers_refuse_kicads_settings_folder(tmp_path):
    # A folder holding kicad_common.json is KiCad's settings folder, whoever calls the writers (D-02)
    sym = b"(sym_lib_table\r\n  (version 7)\r\n)\r\n"
    fp = b"(fp_lib_table\r\n  (version 7)\r\n)\r\n"
    (tmp_path / "kicad_common.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "sym-lib-table").write_bytes(sym)
    (tmp_path / "fp-lib-table").write_bytes(fp)

    def state():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}

    before = state()
    refusal = [("table.global_folder", Severity.ERROR, tg.GLOBAL_LISTS_TEXT)]

    issues = write_tables_issues(tmp_path, [_sym()], [_fp()])
    assert [(i.code, i.severity, i.text) for i in issues] == refusal
    written = tg.write_project_tables(tmp_path, [_sym()], [_fp()], name="board")
    assert [(i.code, i.severity, i.text) for i in written.issues] == refusal
    assert written.failed is True and written.changed is False
    assert state() == before  # bytes and modification times, and no backup file
    assert not list(tmp_path.glob("*_backup_*"))

    # Restore Backup keeps working in this folder (D-02)
    (tmp_path / "sym-lib-table_backup_1").write_bytes(b"old-sym")
    (tmp_path / "fp-lib-table_backup_1").write_bytes(b"old-fp")
    assert not [i for i in tg.restore_backup_pair(tmp_path, 1) if i.severity is Severity.ERROR]
    assert (tmp_path / "sym-lib-table").read_bytes() == b"old-sym"
    assert (tmp_path / "fp-lib-table").read_bytes() == b"old-fp"


def test_table_generator_has_no_leftover_direct_file_writes():
    assert not hasattr(tg, "backup_existing")
    assert not hasattr(tg, "shutil")


def _moved_line(name, rel, carried=""):
    return (
        f'(lib (name "{name}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")'
        f'(options "")(descr "Kept"){carried})'
    )


def _old_new(name):
    old = f"WurthElektronik/KiCad-Library/Symbols/{name}.kicad_sym"
    new = f"ThirdParty/WurthElektronik/Symbols/{name}.kicad_sym"
    return (
        SymbolLibrary(name, old, "WurthElektronik", selected=False),
        SymbolLibrary(name, new, "WurthElektronik", selected=True),
    )


def test_a_moved_entry_is_reported_as_moved_not_removed(tmp_path):
    old_lib, new_lib = _old_new("WE_LED")
    entry = _moved_line("WE_LED", old_lib.rel_path, "(disabled)")
    (tmp_path / "sym-lib-table").write_text(
        f"(sym_lib_table\n  (version 7)\n  {entry}\n)\n", encoding="utf-8"
    )

    issues = write_tables_issues(tmp_path, [old_lib, new_lib], [])

    moved = [i for i in issues if i.code == "table.moved"]
    assert [(i.severity, i.text) for i in moved] == [
        (Severity.INFO, "Moved 1 entry of sym-lib-table to its new folder: WE_LED")
    ]
    codes = [i.code for i in issues]
    assert "table.removed" not in codes and "table.stale_managed" not in codes
    data = (tmp_path / "sym-lib-table").read_text(encoding="utf-8")
    assert new_lib.rel_path in data and old_lib.rel_path not in data and "(disabled)" in data
    assert (tmp_path / "sym-lib-table_backup_1").exists()


def test_the_moved_line_names_five_entries_then_counts_the_rest(tmp_path):
    names = [f"L{i}" for i in range(7)]
    pairs = [_old_new(n) for n in names]
    entries = "\n".join(
        f"  {_moved_line(n, old.rel_path, '(disabled)')}" for n, (old, _) in zip(names, pairs)
    )
    (tmp_path / "sym-lib-table").write_text(
        f"(sym_lib_table\n  (version 7)\n{entries}\n)\n", encoding="utf-8"
    )

    issues = write_tables_issues(tmp_path, [lib for pair in pairs for lib in pair], [])

    (line,) = [i for i in issues if i.code == "table.moved"]
    assert line.text == (
        "Moved 7 entries of sym-lib-table to their new folder: L0, L1, L2, L3, L4 and 2 more"
    )
    assert (tmp_path / "sym-lib-table").read_text(encoding="utf-8").count("(disabled)") == 7


def test_write_project_tables_reports_what_it_wrote(tmp_path):
    result = tg.write_project_tables(tmp_path, [_sym("A")], [_fp("B")], name="board")

    assert [(i.code, i.severity) for i in result.issues] == [
        ("table.written", Severity.SUCCESS),
        ("table.written", Severity.SUCCESS),
    ]
    assert result.sym_written == ("A",)
    assert result.fp_written == ("B",)
    assert result.changed is True
    assert result.failed is False


def test_write_project_tables_issues_equal_write_tables(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    for folder in (first, second):
        (folder / "sym-lib-table").write_text(
            '(sym_lib_table\n  (version 7)\n'
            '  (lib (name "Old")(type "KiCad")(uri "${KICAD_LIB_GITHUB}/Custom/Symbols/Old.kicad_sym")'
            '(options "")(descr ""))\n)\n',
            encoding="utf-8",
        )
    expected = write_tables_issues(first, [_sym("A")], [_fp("B")])
    result = tg.write_project_tables(second, [_sym("A")], [_fp("B")], name=first.name)
    assert [(i.code, i.severity, i.text.replace(str(second), str(first))) for i in result.issues] == [
        (i.code, i.severity, i.text) for i in expected
    ]


def test_write_project_tables_second_identical_call_changes_nothing(tmp_path):
    tg.write_project_tables(tmp_path, [_sym("A")], [_fp("B")], name="board")

    again = tg.write_project_tables(tmp_path, [_sym("A")], [_fp("B")], name="board")

    assert again.changed is False
    assert again.failed is False
    assert again.sym_written == ("A",)
    assert again.fp_written == ("B",)
    assert [i.code for i in again.issues] == ["table.unchanged", "table.unchanged"]


def test_write_project_tables_read_only_table_is_a_failure(tmp_path):
    path = tmp_path / "sym-lib-table"
    path.write_text("(sym_lib_table\n  (version 7)\n)\n", encoding="utf-8")
    os.chmod(path, stat.S_IREAD)
    try:
        result = tg.write_project_tables(tmp_path, [_sym("A")], [_fp("B")], name="board")
    finally:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)

    assert result.failed is True
    assert any(i.severity is Severity.ERROR for i in result.issues)


def test_library_counts_follow_the_number_they_stand_after():
    assert tg.library_counts(14, 3) == "14 symbol and 3 footprint libraries"
    assert tg.library_counts(1, 1) == "1 symbol and 1 footprint library"
    assert tg.library_counts(1, 3) == "1 symbol and 3 footprint libraries"
    assert tg.library_counts(14, 1) == "14 symbol and 1 footprint library"
    assert tg.library_counts(14, 0) == "14 symbol libraries"
    assert tg.library_counts(0, 1) == "1 footprint library"
    assert tg.library_counts(1, 0) == "1 symbol library"
    assert tg.library_counts(0, 0) == "0 symbol and 0 footprint libraries"
