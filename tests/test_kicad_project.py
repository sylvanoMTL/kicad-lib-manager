"""The KiCad project judgement of Phase 18: the resolver, KiCad's global folder, the shared check order.

Qt-free. Nothing here reads the owner's KiCad folders or starts the real process list: every check that could
reach the process list is handed a recorder.
"""

import os

import pytest

from kicad_lib_manager import kicad_project, library_scanner, userdirs
from kicad_lib_manager.kicad_project import (
    EMPTY, GLOBAL, MISSING, NOT_A_PROJECT, PROJECT, SEVERAL, check_write, resolve,
)
from kicad_lib_manager.models import FootprintLibrary, FootprintRef, ScanResult, Severity, SymbolLibrary


def touch(folder, *names):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("{}\n", encoding="utf-8")
    return folder


class Recorder:
    """A stand-in for the process list that records its calls."""

    def __init__(self, answer=()):
        self.answer = answer
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return None if self.answer is None else list(self.answer)


# -- resolve -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["", "  ", "\t\n", '""', '  "  "  '])
def test_resolve_empty(text):
    assert resolve(text, []).kind == EMPTY


def test_resolve_relative_path_is_missing(tmp_path):
    state = resolve("some/where", [])
    assert state.kind == MISSING


def test_resolve_absolute_folder_that_does_not_exist_is_missing(tmp_path):
    state = resolve(str(tmp_path / "gone"), [])
    assert state.kind == MISSING
    assert state.folder == tmp_path / "gone"


def test_resolve_a_folder_that_is_a_file_is_missing(tmp_path):
    touch(tmp_path, "plain.txt")
    assert resolve(str(tmp_path / "plain.txt"), []).kind == MISSING


def test_resolve_global_folder_by_name(tmp_path):
    version = touch(tmp_path / "kicad" / "10.0", "sym-lib-table")
    assert resolve(str(version), [version]).kind == GLOBAL


def test_resolve_any_folder_holding_kicad_common_json_is_global(tmp_path):
    folder = touch(tmp_path / "anywhere", "kicad_common.json", "board.kicad_pro")
    assert resolve(str(folder), []).kind == GLOBAL


def test_resolve_a_kicad_pro_path_in_a_global_folder_is_global(tmp_path):
    version = touch(tmp_path / "10.0", "board.kicad_pro")
    assert resolve(str(version / "board.kicad_pro"), [version]).kind == GLOBAL


def test_resolve_look_alikes_are_not_projects(tmp_path):
    folder = touch(tmp_path / "p", "x.kicad_pro-bak", "~p.kicad_pro.lck")
    (folder / "y.kicad_pro").mkdir()
    state = resolve(str(folder), [])
    assert state.kind == NOT_A_PROJECT
    assert state.folder == folder


def test_resolve_several_projects_sorted_case_insensitively(tmp_path):
    folder = touch(tmp_path / "p", "a.kicad_pro", "B.KICAD_PRO")
    state = resolve(str(folder), [])
    assert state.kind == SEVERAL
    assert state.names == ("a", "B")


def test_resolve_one_project(tmp_path):
    folder = touch(tmp_path / "p", "board.kicad_pro")
    state = resolve(str(folder), [])
    assert state.kind == PROJECT
    assert state.name == "board"
    assert state.folder == folder
    assert state.file == folder / "board.kicad_pro"
    assert state.display == f"board ({folder})"


def test_resolve_a_kicad_pro_path(tmp_path):
    folder = touch(tmp_path / "p", "board.kicad_pro", "other.kicad_pro")
    state = resolve(str(folder / "board.kicad_pro"), [])
    assert state.kind == PROJECT
    assert state.name == "board"
    assert state.folder == folder


def test_resolve_a_kicad_pro_path_with_other_letter_case(tmp_path):
    folder = touch(tmp_path / "p", "Board.KiCad_Pro")
    state = resolve(str(folder / "Board.KiCad_Pro"), [])
    assert state.kind == PROJECT
    assert state.name == "Board"


def test_resolve_text_wrapped_in_double_quotes_with_spaces(tmp_path):
    folder = touch(tmp_path / "p", "board.kicad_pro")
    state = resolve(f'  "{folder}"  ', [])
    assert state.kind == PROJECT
    assert state.folder == folder


def test_resolve_a_kicad_pro_path_whose_file_is_gone_is_missing(tmp_path):
    # IN-05: a typed .kicad_pro that does not exist is never read as another project of its folder
    folder = touch(tmp_path / "p", "board.kicad_pro")
    state = resolve(str(folder / "gone.kicad_pro"), [])
    assert state.kind == MISSING
    assert state.folder == folder
    assert state.file == folder / "gone.kicad_pro"
    assert state.name is None
    empty = tmp_path / "q"
    empty.mkdir()
    state = resolve(str(empty / "gone.kicad_pro"), [])
    assert (state.kind, state.folder, state.file) == (MISSING, empty, empty / "gone.kicad_pro")
    nowhere = tmp_path / "nope"
    state = resolve(str(nowhere / "gone.kicad_pro"), [])
    assert (state.kind, state.folder, state.file) == (MISSING, nowhere, nowhere / "gone.kicad_pro")


def test_display_is_empty_unless_a_project(tmp_path):
    assert resolve("", []).display == ""
    assert resolve(str(tmp_path), []).display == ""


def test_list_projects_ignores_everything_but_files(tmp_path):
    folder = touch(tmp_path / "p", "b.kicad_pro", "A.kicad_pro", "c.kicad_pro-bak")
    (folder / "d.kicad_pro").mkdir()
    assert [p.name for p in kicad_project.list_projects(folder)] == ["A.kicad_pro", "b.kicad_pro"]
    assert kicad_project.list_projects(tmp_path / "gone") == []


# -- check_write: the order ---------------------------------------------------------------------------------


def codes(check):
    return None if check.issue is None else check.issue.code


def test_check_write_order_and_texts(tmp_path):
    version = touch(tmp_path / "kicad" / "10.0", "sym-lib-table", "fp-lib-table")
    none_here = tmp_path / "plain"
    none_here.mkdir()
    many = touch(tmp_path / "many", "a.kicad_pro", "b.kicad_pro")
    one = touch(tmp_path / "one", "board.kicad_pro")
    running = Recorder([])
    kwargs = dict(global_folders=[version], running=running, user="me", hosts={"pc1"})

    check = check_write("", **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.no_destination", Severity.WARNING)
    assert check.issue.text == kicad_project.NO_PROJECT_TEXT
    assert check.state.kind == EMPTY

    check = check_write(str(tmp_path / "gone"), **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.destination_missing", Severity.ERROR)
    assert check.issue.text == (
        f"The folder {tmp_path / 'gone'} does not exist. Press Browse... and pick a KiCad project."
    )

    check = check_write(str(one / "gone.kicad_pro"), **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.project_file_missing", Severity.ERROR)
    assert check.issue.text == (
        "The project file gone.kicad_pro does not exist. Press Browse... and pick a KiCad project."
    )

    check = check_write(str(version), **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.global_folder", Severity.ERROR)
    assert check.issue.text == "KiCad's global library lists are not written. Pick a KiCad project."

    check = check_write(str(none_here), **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.not_a_project", Severity.ERROR)
    assert check.issue.text == "This folder is not a KiCad project (no .kicad_pro). Pick a project."

    check = check_write(str(many), **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.several_projects", Severity.ERROR)
    assert check.issue.text == (
        "This folder holds several KiCad projects: a, b. Press Browse... and pick the one you mean."
    )

    check = check_write(str(one), ticked=False, **kwargs)
    assert (codes(check), check.issue.severity) == ("generate.nothing_selected", Severity.WARNING)
    assert check.issue.text == "No libraries selected."
    assert check.state.kind == PROJECT

    check = check_write(str(one), **kwargs)
    assert check.issue is None
    assert check.state.name == "board" and check.state.folder == one
    assert running.calls == 0  # no lock file: the process list is never read


def test_check_write_caps_the_names_of_several_projects(tmp_path):
    folder = touch(tmp_path / "many", *[f"p{n}.kicad_pro" for n in range(8)])
    check = check_write(str(folder), global_folders=[], running=Recorder([]), user="me", hosts={"pc1"})
    assert "p0, p1, p2, p3, p4 and 3 more" in check.issue.text


def test_check_write_stops_at_the_first_failure_before_the_lock(tmp_path):
    """A folder with a lock but no project is refused as not a project, and the process list is not read."""
    folder = touch(tmp_path / "p", "~x.kicad_pro.lck")
    running = Recorder(["kicad"])
    check = check_write(str(folder), global_folders=[], running=running, user="me", hosts={"pc1"})
    assert codes(check) == "generate.not_a_project"
    assert running.calls == 0


def test_conftest_stub_never_starts_the_real_process_list():
    assert kicad_project.process_check() == []


# -- kicad_global_folders -----------------------------------------------------------------------------------


def test_kicad_global_folders_lists_every_version_newest_first(tmp_path):
    base = tmp_path / "kicad"
    for version in ("7.0", "9.0", "10.0"):
        (base / version).mkdir(parents=True)
    (base / "not-a-version").mkdir()
    found = library_scanner.kicad_global_folders(base)
    assert [p.name for p in found[:3]] == ["10.0", "9.0", "7.0"]
    assert base / "not-a-version" not in found


def test_kicad_global_folders_adds_the_config_home_versions(tmp_path, monkeypatch):
    base = tmp_path / "kicad"
    (base / "10.0").mkdir(parents=True)
    other = tmp_path / "other_home"
    (other / "9.0").mkdir(parents=True)
    monkeypatch.setenv("KICAD_CONFIG_HOME", str(other))
    found = library_scanner.kicad_global_folders(base)
    assert base / "10.0" in found
    assert other / "9.0" in found


def test_kicad_global_folders_does_not_repeat_the_config_home_when_it_is_the_base(tmp_path, monkeypatch):
    base = tmp_path / "kicad"
    (base / "10.0").mkdir(parents=True)
    monkeypatch.setenv("KICAD_CONFIG_HOME", str(base))
    assert library_scanner.kicad_global_folders(base) == [base / "10.0"]


def test_kicad_global_folders_reads_the_scratch_folder_while_the_switch_is_set(tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    (scratch / "kicad" / "10.0").mkdir(parents=True)
    monkeypatch.delenv("KICAD_CONFIG_HOME", raising=False)
    userdirs.set_scratch_root(scratch)
    assert library_scanner.kicad_global_folders() == [scratch / "kicad" / "10.0"]


def test_kicad_global_folders_without_a_base_or_folders_is_empty(tmp_path, monkeypatch):
    monkeypatch.delenv("KICAD_CONFIG_HOME", raising=False)
    assert library_scanner.kicad_global_folders(tmp_path / "nothing") == []
    assert os.path.isdir(tmp_path)


# -- the lock judgement of D-05: one test per row of the decision table -------------------------------------

ME = "me"
HOSTS = {"PC1"}
OPEN_UNKNOWN_KICAD = (
    "KiCad is open (kicad), and the app cannot tell whether it has this project open. "
    "Close KiCad, then try again."
)


def project_folder(tmp_path, name="board"):
    return touch(tmp_path / "project", f"{name}.kicad_pro")


def put_lock(folder, username=ME, hostname="PC1", name="~board.kicad_pro.lck"):
    import json

    path = folder / name
    path.write_text(json.dumps({"username": username, "hostname": hostname}), encoding="utf-8")
    return path


def judge(folder, running):
    return kicad_project.judge_lock(folder, running=running, user=ME, hosts=HOSTS)


def assert_open(issue):
    assert issue is not None
    assert (issue.code, issue.severity, issue.text) == (
        "generate.project_open", Severity.WARNING, kicad_project.PROJECT_OPEN_TEXT,
    )


def assert_check_failed(issue):
    assert issue is not None
    assert (issue.code, issue.severity, issue.text) == (
        "generate.project_open_unknown", Severity.WARNING, kicad_project.CHECK_FAILED_TEXT,
    )


def assert_unknown_kicad_open(issue):
    assert issue is not None
    assert (issue.code, issue.severity, issue.text) == (
        "generate.project_open_unknown", Severity.WARNING, OPEN_UNKNOWN_KICAD,
    )


def assert_undecided_lock_answers(folder):
    """The three answers of rows 2 and 3: the process list decides."""
    assert_check_failed(judge(folder, Recorder(None)))
    assert_unknown_kicad_open(judge(folder, Recorder(["kicad"])))
    assert judge(folder, Recorder([])) is None


def test_lock_row1_no_lock_reads_no_process_list(tmp_path):
    folder = project_folder(tmp_path)
    recorder = Recorder(["kicad"])
    assert judge(folder, recorder) is None
    assert recorder.calls == 0
    # an entry that only looks like a lock does not count
    touch(folder, "x.kicad_pro.lck", "~x.kicad_pro", "~x.lck")
    assert judge(folder, recorder) is None
    assert recorder.calls == 0


def test_lock_row2_unreadable_lock(tmp_path):
    folder = project_folder(tmp_path)
    big = folder / "~board.kicad_pro.lck"
    big.write_text('{"username": "me", "hostname": "PC1", "pad": "' + "x" * 5000 + '"}', encoding="utf-8")
    assert_undecided_lock_answers(folder)
    big.unlink()
    (folder / "~board.kicad_pro.lck").mkdir()  # a folder named like a lock: never opened
    assert_undecided_lock_answers(folder)


def test_lock_row3_malformed_lock(tmp_path):
    folder = project_folder(tmp_path)
    lock = folder / "~board.kicad_pro.lck"
    for content in ("not json at all", '{"username": "me"}', '{"username": 7, "hostname": "PC1"}', "[]", ""):
        lock.write_text(content, encoding="utf-8")
        assert_undecided_lock_answers(folder)
    lock.write_bytes(b"\xff\xfe\x00")  # not UTF-8
    assert_undecided_lock_answers(folder)


def test_lock_row4_other_owner(tmp_path):
    folder = project_folder(tmp_path)
    for username, hostname in (("you", "PC1"), (ME, "PC2")):
        put_lock(folder, username, hostname)
        recorder = Recorder([])
        assert_open(judge(folder, recorder))
        assert recorder.calls == 0  # closing KiCad here cannot fix it: the process list is not read


def test_lock_row5_mine_and_kicad_running(tmp_path):
    folder = project_folder(tmp_path)
    put_lock(folder)
    assert_open(judge(folder, Recorder(["eeschema"])))


def test_lock_row6_mine_and_kicad_closed(tmp_path):
    folder = project_folder(tmp_path)
    lock = put_lock(folder)
    before = lock.read_bytes()
    assert judge(folder, Recorder([])) is None  # a stale lock: KiCad itself overrides it
    assert lock.read_bytes() == before  # and the app leaves it where it is


def test_lock_row7_mine_and_process_list_unreadable(tmp_path):
    folder = project_folder(tmp_path)
    put_lock(folder)
    assert_check_failed(judge(folder, Recorder(None)))


def test_lock_compares_user_and_host_ignoring_letter_case(tmp_path):
    folder = project_folder(tmp_path)
    put_lock(folder, "ME", "pc1")
    assert judge(folder, Recorder([])) is None
    assert_open(judge(folder, Recorder(["kicad"])))


def test_lock_of_another_project_in_the_folder_counts(tmp_path):
    folder = project_folder(tmp_path)
    put_lock(folder, "you", "PC1", name="~other.kicad_pro.lck")
    assert_open(judge(folder, Recorder([])))


def test_lock_of_another_owner_wins_over_an_unreadable_one(tmp_path):
    folder = project_folder(tmp_path)
    (folder / "~a.kicad_pro.lck").write_text("garbage", encoding="utf-8")
    put_lock(folder, "you", "PC1", name="~b.kicad_pro.lck")
    recorder = Recorder([])
    assert_open(judge(folder, recorder))
    assert recorder.calls == 0


def test_lock_with_an_unknown_user_is_never_mine(tmp_path):
    folder = project_folder(tmp_path)
    put_lock(folder)
    assert_open(kicad_project.judge_lock(folder, running=Recorder([]), user="", hosts=HOSTS))


def test_check_write_default_process_check_is_looked_up_at_call_time(tmp_path, monkeypatch):
    folder = project_folder(tmp_path)
    put_lock(folder)
    seen = Recorder([])
    monkeypatch.setattr(kicad_project, "process_check", seen)
    check = check_write(str(folder), global_folders=[], user=ME, hosts=HOSTS)
    assert check.issue is None  # mine, and nobody runs KiCad
    assert seen.calls == 1
    seen.answer = ["kicad"]
    assert_open(check_write(str(folder), global_folders=[], user=ME, hosts=HOSTS).issue)


def test_check_write_never_touches_the_lock(tmp_path):
    folder = project_folder(tmp_path)
    lock = put_lock(folder)
    before = (lock.read_bytes(), lock.stat().st_mtime_ns)
    check_write(str(folder), global_folders=[], running=Recorder([]), user=ME, hosts=HOSTS)
    check_write(str(folder), global_folders=[], running=Recorder(["kicad"]), user=ME, hosts=HOSTS)
    assert (lock.read_bytes(), lock.stat().st_mtime_ns) == before
    assert sorted(p.name for p in folder.iterdir()) == ["board.kicad_pro", "~board.kicad_pro.lck"]


def make_junction(target, link):
    """A directory junction (Windows) or symlink to target; skipped when the OS refuses to make one."""
    try:
        import _winapi
    except ImportError:
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            pytest.skip(f"this OS refuses to make a link here: {error}")
        return
    try:
        _winapi.CreateJunction(str(target), str(link))
    except OSError as error:
        pytest.skip(f"this OS refuses to make a junction here: {error}")


def test_lock_entry_that_is_not_a_file(tmp_path):
    """A folder named like a lock is never opened: it counts as an unreadable lock."""
    folder = project_folder(tmp_path)
    (folder / "~board.kicad_pro.lck").mkdir()
    assert_undecided_lock_answers(folder)


def test_lock_entry_that_is_a_symlink(tmp_path):
    """A symlink to a valid lock of another user is never followed, so it is not 'open elsewhere' either."""
    folder = project_folder(tmp_path)
    target = put_lock(folder, "you", "PC9", name="real.lck")
    try:
        os.symlink(target, folder / "~board.kicad_pro.lck")
    except (OSError, NotImplementedError) as error:
        pytest.skip(f"this OS refuses to make a symlink here: {error}")
    assert_undecided_lock_answers(folder)


def test_lock_entry_that_is_a_junction(tmp_path):
    folder = project_folder(tmp_path)
    target = touch(tmp_path / "elsewhere", "real.lck")
    (target / "real.lck").write_text('{"username": "you", "hostname": "PC9"}', encoding="utf-8")
    make_junction(target, folder / "~board.kicad_pro.lck")
    assert_undecided_lock_answers(folder)


def test_global_folder_through_a_link(tmp_path):
    version = touch(tmp_path / "kicad" / "10.0", "sym-lib-table")  # only a list: no kicad_common.json
    link = tmp_path / "elsewhere" / "linked"
    link.parent.mkdir()
    make_junction(version, link)
    assert kicad_project.resolve(str(link), [version]).kind == GLOBAL
    refused = check_write(str(link), global_folders=[version], running=Recorder([]), user=ME, hosts=HOSTS)
    assert refused.issue.code == "generate.global_folder"


def test_read_lock_reads_at_most_four_kib_and_never_raises(tmp_path):
    path = tmp_path / "lock"
    path.write_text('{"username": "me", "hostname": "PC1"}', encoding="utf-8")
    assert kicad_project.read_lock(path) == ("me", "PC1")
    assert kicad_project.read_lock(tmp_path / "gone") is None
    assert kicad_project.MAX_LOCK_BYTES == 4096


# -- shadowing of KiCad's global lists (TBL-07, D-12) -----------------------------------------------------


def _lib_row(name: str, *, disabled: bool = False) -> str:
    flag = "(disabled)" if disabled else ""
    return f'  (lib (name "{name}")(type "KiCad")(uri "${{KICAD_SYMBOL_DIR}}/{name}.kicad_sym")(options "")(descr ""){flag})\n'


def _global_lists(folder, sym_rows=(), fp_rows=()):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + "".join(sym_rows) + ")\n", encoding="utf-8",
    )
    (folder / "fp-lib-table").write_text(
        "(fp_lib_table\n  (version 7)\n" + "".join(fp_rows) + ")\n", encoding="utf-8",
    )
    return folder


def test_shadowed_names_counts_enabled_disabled_and_pcm_rows_of_the_global_lists(tmp_path):
    config = _global_lists(
        tmp_path / "10.0",
        [_lib_row("Atomic_Device"), _lib_row("WE_LED", disabled=True), _lib_row("PCM_Foo"), _lib_row("Other")],
        [_lib_row("Atomic_Footprints")],
    )

    names = kicad_project.shadowed_names(
        ["Atomic_Device", "WE_LED", "PCM_Foo", "Mine"], ["Atomic_Footprints"], [config],
    )

    assert names == ["Atomic_Device", "Atomic_Footprints", "PCM_Foo", "WE_LED"]


def test_shadowed_names_compare_exactly_and_by_kind(tmp_path):
    config = _global_lists(tmp_path / "10.0", [_lib_row("Atomic_Device")], [_lib_row("Atomic_Footprints")])

    # another letter case is another name for KiCad
    assert kicad_project.shadowed_names(["atomic_device"], ["ATOMIC_FOOTPRINTS"], [config]) == []
    # a symbol name found only in the global footprint list does not count, and the other way round
    assert kicad_project.shadowed_names(["Atomic_Footprints"], ["Atomic_Device"], [config]) == []


def test_shadowed_names_reads_every_version_folder_once(tmp_path):
    new = _global_lists(tmp_path / "10.0", [_lib_row("Atomic_Device"), _lib_row("Shared")])
    old = _global_lists(tmp_path / "9.0", [_lib_row("Old9"), _lib_row("Shared")], [_lib_row("OldFP")])

    names = kicad_project.shadowed_names(["Old9", "Atomic_Device", "Shared", "Mine"], ["OldFP"], [new, old])

    assert names == ["Atomic_Device", "Old9", "OldFP", "Shared"]


def test_shadowed_names_skips_a_list_it_cannot_read_and_never_raises(tmp_path):
    missing = tmp_path / "missing"
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "sym-lib-table").write_bytes(b"")
    (empty / "fp-lib-table").write_bytes(b"")
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "sym-lib-table").write_bytes(b"(sym_lib_table\n  (version 7)\n")
    (broken / "fp-lib-table").write_bytes(b"\xff\xfe not a table")
    unreadable = tmp_path / "unreadable"
    (unreadable / "sym-lib-table").mkdir(parents=True)  # a folder where the list should be
    good = _global_lists(tmp_path / "good", [_lib_row("Atomic_Device")])

    folders = [missing, empty, broken, unreadable]
    assert kicad_project.shadowed_names(["Atomic_Device"], ["Atomic_Footprints"], folders) == []
    assert kicad_project.shadowed_names(["Atomic_Device"], [], folders + [good]) == ["Atomic_Device"]
    # no KiCad config folder at all
    assert kicad_project.shadowed_names(["Atomic_Device"], ["Atomic_Footprints"], []) == []
    assert kicad_project.global_nicknames(missing / "sym-lib-table") == set()
    assert kicad_project.global_nicknames(unreadable / "sym-lib-table") == set()


def test_shadow_issue_wording():
    assert kicad_project.shadow_issue([]) is None

    one = kicad_project.shadow_issue(["Atomic_Device"])
    assert (one.severity, one.code) == (Severity.WARNING, "generate.shadowed")
    assert one.text == "KiCad's global lists also hold 1 of these libraries; this project uses its own row: Atomic_Device."

    many = kicad_project.shadow_issue(["A", "B", "C", "D", "E", "F", "G"])
    assert many.text == (
        "KiCad's global lists also hold 7 of these libraries; this project uses its own rows: "
        "A, B, C, D, E and 2 more."
    )
    two = kicad_project.shadow_issue(["A", "B"])
    assert two.text == "KiCad's global lists also hold 2 of these libraries; this project uses its own rows: A, B."


# -- the split pair (D-08, assumption A5) -----------------------------------------------------------------


def _sym(name, source, links=()):
    return SymbolLibrary(
        name, f"{source}/Symbols/{name}.kicad_sym", source,
        footprint_refs=[FootprintRef(link, "x") for link in links],
    )


def _fp(name, source):
    return FootprintLibrary(name, f"{source}/Footprints/{name}.pretty", source)


def _split_scan():
    return ScanResult(
        symbol_libs=[
            _sym("SymA", "Custom", ["Beta", "Alpha"]), _sym("SymB", "Custom", ["Beta"]),
            _sym("SymWe", "Vendor", ["Beta"]),
        ],
        footprint_libs=[_fp("Alpha", "Custom"), _fp("Beta", "Custom"), _fp("beta2", "Custom"),
                        _fp("Lonely", "Custom"), _fp("Beta", "Vendor")],
    )


def test_split_footprints_returns_listed_footprint_libraries_whose_symbols_are_all_absent():
    result = _split_scan()
    fp_paths = {"Custom/Footprints/Beta.pretty", "Custom/Footprints/Alpha.pretty", "Custom/Footprints/Lonely.pretty"}

    # SymA and SymB link to Alpha and Beta; neither is listed; Lonely is linked by no symbol library
    assert kicad_project.split_footprints(result, set(), fp_paths) == ["Alpha", "Beta"]
    # one linking symbol library listed is enough, per footprint library
    assert kicad_project.split_footprints(result, {"Custom/Symbols/SymB.kicad_sym"}, fp_paths) == ["Alpha"]
    assert kicad_project.split_footprints(result, {"Custom/Symbols/SymA.kicad_sym"}, fp_paths) == []
    # a footprint library that is not listed is never named
    assert kicad_project.split_footprints(result, set(), {"Custom/Footprints/beta2.pretty"}) == []
    assert kicad_project.split_footprints(result, set(), set()) == []


def test_split_footprints_keeps_each_source_apart_and_sorts_without_case():
    result = _split_scan()
    # Beta of the source Vendor is linked only by SymWe (Vendor); Custom symbols do not count for it
    vendor_fp = {"Vendor/Footprints/Beta.pretty"}
    assert kicad_project.split_footprints(result, {"Custom/Symbols/SymA.kicad_sym"}, vendor_fp) == ["Beta"]
    assert kicad_project.split_footprints(result, {"Vendor/Symbols/SymWe.kicad_sym"}, vendor_fp) == []

    mixed = ScanResult(
        symbol_libs=[_sym("S", "C", ["b", "A", "c"])],
        footprint_libs=[_fp(n, "C") for n in ("b", "A", "c")],
    )
    assert kicad_project.split_footprints(mixed, set(), {f"C/Footprints/{n}.pretty" for n in "bAc"}) == ["A", "b", "c"]


def test_split_issue_wording():
    assert kicad_project.split_issue("board", []) is None

    one = kicad_project.split_issue("board", ["Beta"])
    assert (one.severity, one.code) == (Severity.WARNING, "generate.split_pair")
    assert one.text == (
        "1 footprint library is listed in board without a symbol library that uses it: Beta. "
        "Symbol and footprint libraries belong on or off together."
    )
    many = kicad_project.split_issue("board", ["A", "B", "C", "D", "E", "F"])
    assert many.text == (
        "6 footprint libraries are listed in board without a symbol library that uses them: "
        "A, B, C, D, E and 1 more. Symbol and footprint libraries belong on or off together."
    )


# -- remembered_projects (the recent list of the KiCad project box, D-06) ------------------------------------------


def test_remembered_projects_keeps_projects_once_in_order(tmp_path):
    board = touch(tmp_path / "board", "board.kicad_pro")
    other = touch(tmp_path / "b", "b.kicad_pro")
    no_project = touch(tmp_path / "c", "readme.txt")
    config = touch(tmp_path / "cfg" / "10.0", "kicad_common.json")
    entries = [
        str(board / "board.kicad_pro"), str(board), str(other), str(no_project), str(config),
        str(tmp_path / "missing"), "  ",
    ]

    states = kicad_project.remembered_projects(entries, [config])

    assert [s.kind for s in states] == [PROJECT, PROJECT]
    assert [s.file for s in states] == [board / "board.kicad_pro", other / "b.kicad_pro"]
    assert [s.display for s in states] == [f"board ({board})", f"b ({other})"]


def test_remembered_projects_drops_a_project_file_that_is_gone(tmp_path):
    board = touch(tmp_path / "board", "board.kicad_pro")
    entries = [str(board / "gone.kicad_pro"), str(board / "board.kicad_pro")]

    states = kicad_project.remembered_projects(entries, [])

    assert [s.file for s in states] == [board / "board.kicad_pro"]


def test_remembered_projects_compares_a_file_by_its_normalised_case(tmp_path):
    board = touch(tmp_path / "board", "board.kicad_pro")
    entries = [str(board / "board.kicad_pro"), str(board / "board.kicad_pro").upper()]

    states = kicad_project.remembered_projects(entries, [])

    assert len(states) == 1


def test_remembered_projects_holds_at_most_ten(tmp_path):
    entries = [str(touch(tmp_path / f"p{n}", f"p{n}.kicad_pro") / f"p{n}.kicad_pro") for n in range(12)]

    states = kicad_project.remembered_projects(entries, [])

    assert [s.name for s in states] == [f"p{n}" for n in range(10)]


def test_state_line(tmp_path):
    folder = tmp_path / "gone"
    assert kicad_project.state_line(kicad_project.ProjectState(EMPTY)) is None
    assert kicad_project.state_line(kicad_project.ProjectState(PROJECT, folder=folder, name="p")) is None
    assert (
        kicad_project.state_line(kicad_project.ProjectState(MISSING, folder=folder))
        == "This folder does not exist. Press Browse... and pick a KiCad project."
    )
    assert (
        kicad_project.state_line(kicad_project.ProjectState(MISSING, folder=folder, file=folder / "gone.kicad_pro"))
        == "The project file gone.kicad_pro does not exist. Press Browse... and pick a KiCad project."
    )
    assert (
        kicad_project.state_line(kicad_project.ProjectState(GLOBAL, folder=folder))
        == kicad_project.GLOBAL_LISTS_TEXT
    )
    assert (
        kicad_project.state_line(kicad_project.ProjectState(NOT_A_PROJECT, folder=folder))
        == kicad_project.NOT_A_PROJECT_TEXT
    )
    several = kicad_project.ProjectState(SEVERAL, folder=folder, names=("a", "b"))
    assert (
        kicad_project.state_line(several)
        == "This folder holds several KiCad projects: a, b. Press Browse... and pick one."
    )
    many = kicad_project.ProjectState(SEVERAL, folder=folder, names=tuple("abcdefg"))
    assert "a, b, c, d, e and 2 more. Press Browse..." in kicad_project.state_line(many)


def test_state_note(tmp_path):
    folder = tmp_path / "gone"
    note = kicad_project.state_note
    assert note(kicad_project.ProjectState(PROJECT, folder=folder, name="p")) is None
    assert note(kicad_project.ProjectState(EMPTY)) == (
        "No KiCad project is picked. Press Browse... to pick the project the library lists go into."
    )
    assert note(kicad_project.ProjectState(MISSING, folder=folder)) == (
        "This folder does not exist. Press Browse... and pick a KiCad project."
    )
    assert note(kicad_project.ProjectState(MISSING, folder=folder, file=folder / "gone.kicad_pro")) == (
        "The project file gone.kicad_pro does not exist. Press Browse... and pick a KiCad project."
    )
    assert note(kicad_project.ProjectState(GLOBAL, folder=folder)) == (
        "KiCad's global library lists are not written. Press Browse... and pick a KiCad project."
    )
    assert note(kicad_project.ProjectState(NOT_A_PROJECT, folder=folder)) == (
        "This folder is not a KiCad project (no .kicad_pro). Press Browse... and pick a project."
    )
    assert note(kicad_project.ProjectState(SEVERAL, folder=folder, names=("a", "b"))) == (
        "This folder holds several KiCad projects. Press Browse... and pick one."
    )


def test_project_from_file():
    """The PROJECT state a stored .kicad_pro path stands for, from the path alone: no disk access (WR-02)."""
    from pathlib import Path

    file = Path("/x/p/Board.KICAD_PRO")  # nothing of this exists

    state = kicad_project.project_from_file(file)

    assert state.kind == PROJECT
    assert state.name == "Board"
    assert state.folder == Path("/x/p")
    assert state.file == file
    assert state.display == f"Board ({Path('/x/p')})"
    assert kicad_project.project_from_file(Path("/x/q/a.kicad_pro")).name == "a"


def test_box_labels():
    """The item texts of the project box: the name, and the parent folder's name only for a shared stem (A1)."""
    from pathlib import Path

    labels = kicad_project.box_labels
    assert labels([Path("a/p1/alpha.kicad_pro"), Path("b/p2/beta.kicad_pro")]) == ["alpha", "beta"]
    # letter case of the stem is ignored when comparing, and kept in the text
    assert labels([Path("x/board.kicad_pro"), Path("y/Board.kicad_pro")]) == ["board (x)", "Board (y)"]
    assert labels([Path("x/board.KICAD_PRO"), Path("y/other.kicad_pro")]) == ["board", "other"]
    # three share a stem, one does not
    assert labels(
        [Path("a/f1/b.kicad_pro"), Path("a/f2/b.kicad_pro"), Path("a/f3/c.kicad_pro"), Path("a/f4/b.kicad_pro")]
    ) == ["b (f1)", "b (f2)", "c", "b (f4)"]
    assert labels([]) == []

    # a project whose folder has no name (a drive root) shows the whole folder in the brackets
    root = Path(Path("x/y").resolve().anchor)
    shown = labels([root / "board.kicad_pro", Path("z/folder/board.kicad_pro")])
    assert shown == [f"board ({root})", "board (folder)"]

    # nothing of this exists: the function reads no disk
    assert labels([Path("/nowhere/at/all/ghost.kicad_pro")]) == ["ghost"]


def test_box_labels_tell_same_named_parents_apart():
    """IN-03: items of one name in folders of one name show the shortest end of the folder that tells them apart."""
    from pathlib import Path

    labels = kicad_project.box_labels
    shown = labels([Path("work/proj/board.kicad_pro"), Path("old/proj/board.kicad_pro")])
    assert shown == ["board (" + str(Path("work/proj")) + ")", "board (" + str(Path("old/proj")) + ")"]

    # two share the parent's name, the third does not: it keeps the short form
    shown = labels([Path("a/x/proj/board.kicad_pro"), Path("b/y/proj/board.kicad_pro"), Path("c/other/board.kicad_pro")])
    assert shown == [
        "board (" + str(Path("x/proj")) + ")", "board (" + str(Path("y/proj")) + ")", "board (other)",
    ]

    # the shorter folder has nothing more to show: it reads the whole folder, the other one its two names
    shown = labels([Path("proj/board.kicad_pro"), Path("x/proj/board.kicad_pro")])
    assert shown == ["board (proj)", "board (" + str(Path("x/proj")) + ")"]

    # a deeper clash needs three folder names, and the data of the item is still the file, never the label
    shown = labels([Path("a/z/proj/board.kicad_pro"), Path("b/z/proj/board.kicad_pro")])
    assert shown == ["board (" + str(Path("a/z/proj")) + ")", "board (" + str(Path("b/z/proj")) + ")"]

    # folder names are compared without letter case
    shown = labels([Path("work/Proj/board.kicad_pro"), Path("old/proj/board.kicad_pro")])
    assert shown == ["board (" + str(Path("work/Proj")) + ")", "board (" + str(Path("old/proj")) + ")"]
