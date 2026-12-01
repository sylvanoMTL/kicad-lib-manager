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
from kicad_lib_manager.models import Severity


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


def test_resolve_kicad_pro_path_whose_file_is_gone_uses_the_parent_folder(tmp_path):
    folder = touch(tmp_path / "p", "board.kicad_pro")
    state = resolve(str(folder / "gone.kicad_pro"), [])
    assert state.kind == PROJECT
    assert state.name == "board"
    empty = tmp_path / "q"
    empty.mkdir()
    assert resolve(str(empty / "gone.kicad_pro"), []).kind == NOT_A_PROJECT
    assert resolve(str(tmp_path / "nope" / "gone.kicad_pro"), []).kind == MISSING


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
