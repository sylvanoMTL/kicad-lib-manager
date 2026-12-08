"""What is not committed, by part: the rules of importer/pending.py without git or Qt (Phase 22, GIT-01, D-01, D-04).

`classify` takes status entries and two readers (the folder and the last commit), so each case is a few bytes
in a dict. The same rules on real git are in test_pending_git.py.
"""

from pathlib import Path

import pytest
from customfixtures import atomic_lib, atomic_part
from installfixtures import vendor_footprint

from kicad_lib_manager.gitops import StatusEntry
from kicad_lib_manager.importer import pending
from kicad_lib_manager.importer.commit_gate import AtomicFailure, BrokenLink, GateResult
from kicad_lib_manager.importer.commit_plan import kind_of
from kicad_lib_manager.importer.pending import (
    ADDED,
    CHANGED,
    REMOVED,
    PendingChanges,
    PendingFile,
    PendingPart,
    classify,
    linked_toggle_note,
    not_checked,
    pending_commit_plan,
    pending_message,
    reason_rows,
)
from kicad_lib_manager.importer.plan import MODEL_DIR_VAR

REPO = Path("scratch/lib")
CUSTOM = Path("scratch/lib/Custom")
AMP = "Atomic_Amplifier_Operational"
REG = "Atomic_Regulator_Linear"
AMP_SYM = f"Symbols/{AMP}.kicad_sym"
REG_SYM = f"Symbols/{REG}.kicad_sym"
PRETTY = "Footprints/Atomic_Footprints.pretty"
NEW = "??"
MOD = " M"
GONE = " D"


def part(name, **kwargs):
    kwargs.setdefault("replace", {"Footprint": f"Atomic_Footprints:{name}"})
    return atomic_part(name, **kwargs)


def lib(*symbols, eol="\n"):
    return atomic_lib(tuple(symbols), eol=eol)


def footprint(name, model=None):
    return vendor_footprint(name, models=(f"{MODEL_DIR_VAR}/{model}",) if model else ())


def fp_rel(name):
    return f"{PRETTY}/{name}.kicad_mod"


def entries(*pairs):
    return [StatusEntry(code, path) for code, path in pairs]


def run(status, work=None, head=None):
    return classify(entries(*status), (work or {}).get, (head or {}).get, CUSTOM, REPO)


def summary(changes):
    return [(p.name, p.status) for p in changes.parts]


def rels(item):
    return [f.rel for f in item.files]


# -- parts added, changed, removed -----------------------------------------------------------------


def test_a_clean_folder_has_no_parts_and_no_other_files():
    changes = run([])
    assert changes.parts == () and changes.other_files == () and changes.is_empty and changes.count == 0
    assert changes.ties() == () and changes.problems == ()


def test_a_new_library_gives_each_part_with_its_footprint_and_model():
    work = {
        AMP_SYM: lib(part("LM324N")),
        fp_rel("LM324N"): footprint("LM324N", "LM324N.step"),
    }
    changes = run([(NEW, AMP_SYM), (NEW, fp_rel("LM324N")), (NEW, "3DModels/LM324N.step")], work)
    assert summary(changes) == [("LM324N", ADDED)]
    assert rels(changes.parts[0]) == [AMP_SYM, fp_rel("LM324N"), "3DModels/LM324N.step"]
    assert changes.other_files == () and changes.count == 1 and not changes.is_empty
    first = changes.parts[0].files[0]
    assert (first.display, first.path, first.kind, first.status) == (f"Custom/{AMP_SYM}", CUSTOM / AMP_SYM, "symbol_lib", ADDED)
    assert changes.parts[0].library == AMP and changes.parts[0].key == (AMP_SYM, "LM324N")


def test_a_part_added_to_a_committed_library_is_the_only_row():
    head = {AMP_SYM: lib(part("LM358N"))}
    work = {AMP_SYM: lib(part("LM358N"), part("LM324N")), fp_rel("LM324N"): footprint("LM324N")}
    changes = run([(MOD, AMP_SYM), (NEW, fp_rel("LM324N"))], work, head)
    assert summary(changes) == [("LM324N", ADDED)]
    assert rels(changes.parts[0]) == [AMP_SYM, fp_rel("LM324N")]
    assert [f.status for f in changes.parts[0].files] == [CHANGED, ADDED]  # the library file changed, the footprint is new


def test_a_changed_part_is_changed_and_an_untouched_one_is_not_listed():
    head = {AMP_SYM: lib(part("A"), part("B"))}
    work = {AMP_SYM: lib(part("A", replace={"Footprint": "Atomic_Footprints:A", "Description": "new words"}), part("B"))}
    assert summary(run([(MOD, AMP_SYM)], work, head)) == [("A", CHANGED)]


def test_a_deleted_library_file_gives_one_removed_part_for_each_symbol_with_what_was_deleted_beside_it():
    head = {
        AMP_SYM: lib(part("A"), part("B")),
        fp_rel("A"): footprint("A", "A.step"),
        fp_rel("B"): footprint("B", "B.step"),
    }
    status = [(GONE, AMP_SYM), (GONE, fp_rel("A")), (GONE, fp_rel("B")), (GONE, "3DModels/A.step"), (GONE, "3DModels/B.step")]
    changes = run(status, {}, head)
    assert summary(changes) == [("A", REMOVED), ("B", REMOVED)]
    assert rels(changes.parts[0]) == [AMP_SYM, fp_rel("A"), "3DModels/A.step"]
    assert rels(changes.parts[1]) == [AMP_SYM, fp_rel("B"), "3DModels/B.step"]
    assert changes.other_files == ()
    assert {f.status for p in changes.parts for f in p.files} == {REMOVED}
    assert changes.ties() == (frozenset({(AMP_SYM, "A"), (AMP_SYM, "B")}),)


def test_a_staged_deletion_reads_like_a_deleted_file():
    head = {AMP_SYM: lib(part("A"))}
    assert summary(run([("D ", AMP_SYM)], {}, head)) == [("A", REMOVED)]


def test_an_emptied_library_gives_a_removed_part_for_each_symbol():
    head = {AMP_SYM: lib(part("A"), part("B"))}
    work = {AMP_SYM: lib()}
    changes = run([(MOD, AMP_SYM)], work, head)
    assert summary(changes) == [("A", REMOVED), ("B", REMOVED)]
    assert {f.status for p in changes.parts for f in p.files} == {CHANGED}  # the file itself stays, emptied


def test_a_renamed_part_is_one_removed_and_one_added_part():
    head = {AMP_SYM: lib(part("OLD"))}
    work = {AMP_SYM: lib(part("NEW"))}
    assert summary(run([(MOD, AMP_SYM)], work, head)) == [("NEW", ADDED), ("OLD", REMOVED)]


def test_a_changed_part_also_owns_the_footprint_and_model_its_last_version_linked():
    head = {
        AMP_SYM: lib(part("A", replace={"Footprint": "Atomic_Footprints:OLD"})),
        fp_rel("OLD"): footprint("OLD", "OLD.step"),
    }
    work = {
        AMP_SYM: lib(part("A", replace={"Footprint": "Atomic_Footprints:NEW"})),
        fp_rel("NEW"): footprint("NEW", "NEW.step"),
    }
    status = [
        (MOD, AMP_SYM), (GONE, fp_rel("OLD")), (GONE, "3DModels/OLD.step"),
        (NEW, fp_rel("NEW")), (NEW, "3DModels/NEW.step"),
    ]
    changes = run(status, work, head)
    assert summary(changes) == [("A", CHANGED)]
    owned = rels(changes.parts[0])
    assert owned[0] == AMP_SYM
    assert set(owned) == {AMP_SYM, fp_rel("OLD"), "3DModels/OLD.step", fp_rel("NEW"), "3DModels/NEW.step"}
    assert changes.other_files == ()


def test_a_footprint_still_in_the_last_commit_is_not_taken_with_a_removed_part():
    head = {AMP_SYM: lib(part("A")), fp_rel("A"): footprint("A")}
    changes = run([(GONE, AMP_SYM)], {}, head)  # the footprint was not deleted, so git does not list it
    assert rels(changes.parts[0]) == [AMP_SYM]


# -- what is not a change of a part ------------------------------------------------------------------


def test_layout_line_endings_and_header_changes_are_not_changed_parts():
    text = lib(part("A"))
    crlf = lib(part("A"), eol="\r\n")
    header = text.replace(b'(generator "kicad_symbol_editor")', b'(generator "something_else")')
    assert header != text
    for work in (crlf, header):
        changes = run([(MOD, AMP_SYM)], {AMP_SYM: work}, {AMP_SYM: text})
        assert changes.parts == ()
        assert [(f.rel, f.status) for f in changes.other_files] == [(AMP_SYM, CHANGED)]


def test_files_no_part_owns_are_other_files():
    status = [
        (NEW, "README.md"), (NEW, ".gitignore"), (NEW, "3DModels/.gitkeep"), (NEW, f"{PRETTY}/.gitkeep"),
        (MOD, fp_rel("LOOSE")), (NEW, "Docs/notes.txt"), (NEW, "Other/x.bin"),
    ]
    changes = run(status, {fp_rel("LOOSE"): footprint("LOOSE")})
    assert changes.parts == () and not changes.is_empty and changes.count == 0
    assert [f.display for f in changes.other_files] == [
        "Custom/.gitignore", "Custom/3DModels/.gitkeep", "Custom/Docs/notes.txt",
        "Custom/Footprints/Atomic_Footprints.pretty/.gitkeep", "Custom/Footprints/Atomic_Footprints.pretty/LOOSE.kicad_mod",
        "Custom/Other/x.bin", "Custom/README.md",
    ]
    assert {f.rel: f.kind for f in changes.other_files}["3DModels/.gitkeep"] == "model"
    assert all(f.kind == kind_of(f.rel) for f in changes.other_files)


def test_a_model_changed_on_its_own_is_an_other_file():
    changes = run([(MOD, "3DModels/x.step")])
    assert changes.parts == () and [f.rel for f in changes.other_files] == ["3DModels/x.step"]


def test_a_library_without_the_atomic_prefix_still_gets_a_row_and_a_derived_symbol_takes_its_parent_footprint():
    plain = lib(part("P"), part("D", drop=("Footprint",), extends="P"))
    work = {"Symbols/Connector_Old.kicad_sym": plain, fp_rel("P"): footprint("P", "P.step")}
    status = [(NEW, "Symbols/Connector_Old.kicad_sym"), (NEW, fp_rel("P")), (NEW, "3DModels/P.step")]
    changes = run(status, work)
    assert summary(changes) == [("D", ADDED), ("P", ADDED)]
    assert {p.library for p in changes.parts} == {"Connector_Old"}
    derived, parent = changes.parts
    assert rels(derived) == rels(parent) == ["Symbols/Connector_Old.kicad_sym", fp_rel("P"), "3DModels/P.step"]


# -- shared files and ties ----------------------------------------------------------------------------


def test_two_parts_in_one_library_file_are_tied():
    work = {AMP_SYM: lib(part("A"), part("B"), part("C"))}
    changes = run([(NEW, AMP_SYM)], work)
    (group,) = changes.ties()
    assert group == frozenset({(AMP_SYM, "A"), (AMP_SYM, "B"), (AMP_SYM, "C")})
    assert changes.tied_with((AMP_SYM, "A")) == ((AMP_SYM, "B"), (AMP_SYM, "C"))
    assert changes.shared_with((AMP_SYM, "A"), AMP_SYM) == ("B", "C")


def test_a_part_alone_in_its_file_is_not_tied():
    changes = run([(NEW, AMP_SYM), (NEW, REG_SYM)], {AMP_SYM: lib(part("A")), REG_SYM: lib(part("B"))})
    assert changes.ties() == () and changes.tied_with((AMP_SYM, "A")) == () and changes.tie_note((AMP_SYM, "A")) == ""


def test_the_tie_note_names_two_parts_or_two_and_a_count():
    two = run([(NEW, AMP_SYM)], {AMP_SYM: lib(part("LM324N"), part("LM358N"))})
    assert two.tie_note((AMP_SYM, "LM324N")) == (
        f"LM324N and LM358N are in the same library file ({AMP}.kicad_sym), so they are committed together."
    )
    three = run([(NEW, AMP_SYM)], {AMP_SYM: lib(part("LM324N"), part("LM358N"), part("TL072"))})
    assert three.tie_note((AMP_SYM, "TL072")) == (
        f"LM324N, LM358N and 1 more are in the same library file ({AMP}.kicad_sym), so they are committed together."
    )
    four = run([(NEW, AMP_SYM)], {AMP_SYM: lib(part("A"), part("B"), part("C"), part("D"))})
    assert "A, B and 2 more are in the same" in four.tie_note((AMP_SYM, "A"))


def test_the_live_note_for_a_tick_and_an_untick():
    assert linked_toggle_note("LM358N", ["LM324N"], True) == "Ticking LM358N also ticked LM324N: they share a library file."
    assert linked_toggle_note("LM358N", ["LM324N"], False) == "Unticking LM358N also unticked LM324N: they share a library file."
    assert linked_toggle_note("A", ["B", "C"], True) == "Ticking A also ticked B and C: they share a library file."
    assert linked_toggle_note("A", ["B", "C", "D"], True) == "Ticking A also ticked B, C and 1 more: they share a library file."
    assert linked_toggle_note("A", [], True) == ""


def _shared_footprint_case():
    work = {
        AMP_SYM: lib(part("A", replace={"Footprint": "Atomic_Footprints:SHARED"})),
        REG_SYM: lib(part("B", replace={"Footprint": "Atomic_Footprints:SHARED"})),
        fp_rel("SHARED"): footprint("SHARED", "SHARED.step"),
    }
    status = [(NEW, AMP_SYM), (NEW, REG_SYM), (NEW, fp_rel("SHARED")), (NEW, "3DModels/SHARED.step")]
    return status, work


def test_a_footprint_two_parts_link_is_listed_under_both_and_does_not_tie_them():
    status, work = _shared_footprint_case()
    changes = run(status, work)
    a, b = changes.parts
    assert rels(a) == [AMP_SYM, fp_rel("SHARED"), "3DModels/SHARED.step"]
    assert rels(b) == [REG_SYM, fp_rel("SHARED"), "3DModels/SHARED.step"]
    assert changes.ties() == ()
    assert changes.shared_with(a.key, fp_rel("SHARED")) == ("B",) and changes.shared_with(b.key, fp_rel("SHARED")) == ("A",)
    assert changes.shared_with(a.key, AMP_SYM) == () and changes.shared_with(a.key, fp_rel("shared")) == ("B",)  # case ignored
    assert changes.other_files == ()


def test_a_shared_footprint_goes_with_whichever_part_is_ticked_and_once_when_both_are():
    status, work = _shared_footprint_case()
    changes = run(status, work)
    a, b = changes.parts
    just_a = pending_commit_plan(changes, {a.key}, False)
    assert sorted(f.rel for f in just_a.files) == sorted([AMP_SYM, fp_rel("SHARED"), "3DModels/SHARED.step"])
    both = pending_commit_plan(changes, {a.key, b.key}, False)
    assert sorted(f.rel for f in both.files) == sorted([AMP_SYM, REG_SYM, fp_rel("SHARED"), "3DModels/SHARED.step"])
    # once the first part is committed, the second is still an added part with its library file alone
    left = run([(NEW, REG_SYM)], work)
    assert summary(left) == [("B", ADDED)] and rels(left.parts[0]) == [REG_SYM]


# -- order, spelling, hostile text ---------------------------------------------------------------------


def test_parts_sort_by_library_then_part_without_letter_case_then_by_spelling():
    work = {
        REG_SYM: lib(part("b"), part("A")),
        AMP_SYM: lib(part("lm324n"), part("LM324N"), part("Z")),
    }
    changes = run([(NEW, REG_SYM), (NEW, AMP_SYM)], work)
    assert [(p.library, p.name) for p in changes.parts] == [
        (AMP, "LM324N"), (AMP, "lm324n"), (AMP, "Z"), (REG, "A"), (REG, "b"),
    ]
    again = run([(NEW, AMP_SYM), (NEW, REG_SYM)], work)  # another order in, the same order out
    assert [p.key for p in again.parts] == [p.key for p in changes.parts]


def test_part_names_compare_exactly_and_file_paths_with_letter_case_folded():
    head = {AMP_SYM: lib(part("lm324n"))}
    work = {AMP_SYM: lib(part("LM324N")), "footprints/ATOMIC_FOOTPRINTS.pretty/lm324n.KICAD_MOD": footprint("LM324N")}
    status = [(MOD, AMP_SYM), (NEW, "footprints/ATOMIC_FOOTPRINTS.pretty/lm324n.KICAD_MOD")]
    changes = run(status, work, head)
    assert summary(changes) == [("LM324N", ADDED), ("lm324n", REMOVED)]  # a different letter case is a different part
    assert rels(changes.parts[0]) == [AMP_SYM, "footprints/ATOMIC_FOOTPRINTS.pretty/lm324n.KICAD_MOD"]  # the file is found by folded name


def test_link_text_never_reaches_a_file_outside_the_footprint_folder():
    bad = lib(part("EVIL", replace={"Footprint": "Atomic_Footprints:..\\..\\Symbols\\x"}))
    work = {AMP_SYM: bad}
    changes = run([(NEW, AMP_SYM), (NEW, "Symbols/x.kicad_sym")], work)
    evil = next(p for p in changes.parts if p.name == "EVIL")
    assert rels(evil) == [AMP_SYM]
    assert "Symbols/x.kicad_sym" in [f.rel for f in changes.other_files]


@pytest.mark.parametrize("name", ["A & B", "Lüfter 1", "with space"])
def test_names_with_spaces_ampersands_and_umlauts_are_parts_with_their_files(name):
    work = {AMP_SYM: lib(part(name)), fp_rel(name): footprint(name, f"{name}.step")}
    changes = run([(NEW, AMP_SYM), (NEW, fp_rel(name)), (NEW, f"3DModels/{name}.step")], work)
    assert summary(changes) == [(name, ADDED)]
    assert rels(changes.parts[0]) == [AMP_SYM, fp_rel(name), f"3DModels/{name}.step"]


def test_a_folder_git_lists_with_a_slash_is_a_repository_of_its_own_and_is_never_committed():
    changes = run([(NEW, "Sub/"), (NEW, "README.md")])
    assert [f.rel for f in changes.other_files] == ["README.md"]
    assert changes.problems == ("Sub/ is a repository of its own, so it is not committed here.",)
    plan = pending_commit_plan(changes, (), True)
    assert [f.rel for f in plan.files] == ["README.md"]


def test_a_library_that_cannot_be_read_is_listed_with_the_other_files_and_one_problem():
    changes = run([(NEW, AMP_SYM)], {AMP_SYM: b"(this is not closed"})
    assert changes.parts == () and [f.rel for f in changes.other_files] == [AMP_SYM]
    assert len(changes.problems) == 1 and AMP_SYM in changes.problems[0]


def test_a_library_over_the_byte_cap_is_listed_and_not_parsed(monkeypatch):
    monkeypatch.setattr(pending, "MAX_KICAD_TEXT_BYTES", 10)
    changes = run([(NEW, AMP_SYM)], {AMP_SYM: lib(part("A"))})
    assert changes.parts == () and [f.rel for f in changes.other_files] == [AMP_SYM]
    assert "too large" in changes.problems[0]


def test_a_last_commit_copy_that_cannot_be_read_makes_every_part_changed():
    work = {AMP_SYM: lib(part("A"), part("B"))}
    changes = run([(MOD, AMP_SYM)], work, {AMP_SYM: b"(broken"})
    assert summary(changes) == [("A", CHANGED), ("B", CHANGED)]


def test_a_deleted_library_whose_last_copy_cannot_be_read_is_listed_with_the_other_files():
    changes = run([(GONE, AMP_SYM)], {}, {AMP_SYM: b"(broken"})
    assert changes.parts == () and [(f.rel, f.status) for f in changes.other_files] == [(AMP_SYM, REMOVED)]
    assert len(changes.problems) == 1


def test_every_path_git_lists_is_somewhere():
    work = {AMP_SYM: lib(part("A")), fp_rel("A"): footprint("A", "A.step")}
    status = [
        (NEW, AMP_SYM), (NEW, fp_rel("A")), (NEW, "3DModels/A.step"), (NEW, "README.md"), (MOD, "3DModels/b.step"),
        (NEW, "Docs/x.txt"), (GONE, "Symbols/gone.txt"),
    ]
    changes = run(status, work)
    seen = {f.rel for p in changes.parts for f in p.files} | {f.rel for f in changes.other_files}
    assert seen == {path for _, path in status}


# -- the commit plan ------------------------------------------------------------------------------------


def test_an_empty_selection_builds_no_commit_plan():
    changes = run([(NEW, AMP_SYM)], {AMP_SYM: lib(part("A"))})
    assert pending_commit_plan(changes, (), False) is None
    assert pending_commit_plan(changes, (), True) is None  # no other files to tick
    assert pending_commit_plan(run([]), (), True) is None
    assert pending_commit_plan(changes, {("Symbols/nope.kicad_sym", "A")}, False) is None


def test_the_plan_holds_each_path_once_marks_deleted_files_and_is_pending():
    head = {AMP_SYM: lib(part("A"), part("B")), fp_rel("B"): footprint("B", "B.step")}
    work = {AMP_SYM: lib(part("A", replace={"Footprint": "Atomic_Footprints:A", "Description": "other"}))}
    status = [(MOD, AMP_SYM), (GONE, fp_rel("B")), (GONE, "3DModels/B.step"), (NEW, "README.md")]
    digests = {AMP_SYM: "d1", "README.md": "d2"}
    changes = classify(entries(*status), work.get, head.get, CUSTOM, REPO, digests.get)
    assert summary(changes) == [("A", CHANGED), ("B", REMOVED)]
    plan = pending_commit_plan(changes, {p.key for p in changes.parts}, True)
    assert plan.pending and plan.repo_root == REPO and plan.custom_dir == CUSTOM and plan.custom_rel == "Custom"
    assert sorted(f.rel for f in plan.files) == sorted([AMP_SYM, fp_rel("B"), "3DModels/B.step", "README.md"])
    by_rel = {f.rel: f for f in plan.files}
    assert by_rel[AMP_SYM].expected_sha256 == "d1" and not by_rel[AMP_SYM].deleted
    assert by_rel[fp_rel("B")].deleted and by_rel[fp_rel("B")].expected_sha256 == ""
    assert by_rel["3DModels/B.step"].deleted
    assert by_rel["README.md"].expected_sha256 == "d2" and by_rel["README.md"].base_sha256 is None
    assert [f.display for f in plan.files] == sorted((f.display for f in plan.files), key=lambda text: (text.casefold(), text))
    assert plan.message == pending_message(changes, {p.key for p in changes.parts}, True)
    assert pending_commit_plan(changes, (), True, message="mine").message == "mine"


def test_the_other_files_are_in_the_plan_only_when_ticked():
    changes = run([(NEW, AMP_SYM), (NEW, "README.md")], {AMP_SYM: lib(part("A"))})
    key = changes.parts[0].key
    assert [f.rel for f in pending_commit_plan(changes, {key}, False).files] == [AMP_SYM]
    assert {f.rel for f in pending_commit_plan(changes, {key}, True).files} == {AMP_SYM, "README.md"}
    assert {f.rel for f in pending_commit_plan(changes, (), True).files} == {"README.md"}


# -- the proposed message -----------------------------------------------------------------------------------


def _file(rel, status=ADDED):
    return PendingFile(rel, f"Custom/{rel}", CUSTOM / rel, kind_of(rel), status, "")


def _changes(parts=(), others=()):
    return PendingChanges(REPO, CUSTOM, tuple(parts), tuple(others), ())


def _p(library, name, status=ADDED):
    return PendingPart(library, f"Symbols/{library}.kicad_sym", name, status, ())


def _all(changes):
    return [p.key for p in changes.parts]


def test_the_full_example_of_the_ui_contract():
    changes = _changes(
        [_p(AMP, "LM324N"), _p(REG, "MCP1703T-1202E_CB"), _p(AMP, "LM358N", CHANGED)],
        [_file(".gitignore"), _file("README.md")],
    )
    assert pending_message(changes, _all(changes), True) == (
        "Add 2 parts, update 1\n\n"
        "Add LM324N to Atomic_Amplifier_Operational\n"
        "Add MCP1703T-1202E_CB to Atomic_Regulator_Linear\n"
        "Update LM358N in Atomic_Amplifier_Operational\n"
        "Add README.md, .gitignore"
    )


def test_one_part_gives_its_sentence_and_no_body():
    for status, text in (
        (ADDED, "Add LM324N to Atomic_Amplifier_Operational"),
        (CHANGED, "Update LM324N in Atomic_Amplifier_Operational"),
        (REMOVED, "Remove LM324N from Atomic_Amplifier_Operational"),
    ):
        changes = _changes([_p(AMP, "LM324N", status)])
        assert pending_message(changes, _all(changes), False) == text


def test_up_to_three_parts_of_one_kind_give_their_names():
    changes = _changes([_p(AMP, "LM324N"), _p(REG, "MCP1703T-1202E_CB")])
    first = pending_message(changes, _all(changes), False).splitlines()[0]
    assert first == "Add LM324N, MCP1703T-1202E_CB"
    three = _changes([_p(AMP, "A"), _p(AMP, "B", ADDED), _p(AMP, "C")])
    assert pending_message(three, _all(three), False).splitlines()[0] == "Add A, B, C"
    removed = _changes([_p(AMP, "A", REMOVED), _p(AMP, "B", REMOVED)])
    assert pending_message(removed, _all(removed), False).splitlines()[0] == "Remove A, B"


@pytest.mark.parametrize(
    ("parts", "subject"),
    [
        ([("A", ADDED), ("B", ADDED), ("C", CHANGED)], "Add 2 parts, update 1"),
        ([("A", ADDED), ("B", CHANGED), ("C", REMOVED)], "Add 1 part, update 1, remove 1"),
        ([("A", ADDED), ("B", REMOVED)], "Add 1 part, remove 1"),
        ([("A", CHANGED), ("B", CHANGED), ("C", CHANGED), ("D", CHANGED)], "Update 4 parts"),
        ([(name, ADDED) for name in "ABCDE"], "Add 5 parts"),
    ],
)
def test_counts_for_mixed_kinds_and_for_more_than_three_parts(parts, subject):
    changes = _changes([_p(AMP, name, status) for name, status in parts])
    message = pending_message(changes, _all(changes), False)
    assert message.splitlines()[0] == subject
    assert message.count("\n") == len(parts) + 1  # the subject, a blank line, one line per part


def test_a_longer_name_list_falls_back_to_counts_at_73_characters_and_not_at_72():
    short = _changes([_p(AMP, "A" * 33), _p(AMP, "B" * 33)])
    assert pending_message(short, _all(short), False).splitlines()[0] == f"Add {'A' * 33}, {'B' * 33}"  # 72 characters
    long = _changes([_p(AMP, "A" * 33), _p(AMP, "B" * 34)])
    assert pending_message(long, _all(long), False).splitlines()[0] == "Add 2 parts"


def test_body_lines_go_adds_first_then_updates_then_removals():
    changes = _changes([_p(AMP, "A", REMOVED), _p(AMP, "B", CHANGED), _p(AMP, "C")])
    assert pending_message(changes, _all(changes), False).splitlines()[2:] == [
        "Add C to Atomic_Amplifier_Operational",
        "Update B in Atomic_Amplifier_Operational",
        "Remove A from Atomic_Amplifier_Operational",
    ]


def test_only_the_ticked_parts_are_in_the_message():
    changes = _changes([_p(AMP, "A"), _p(AMP, "B")])
    assert pending_message(changes, [("Symbols/%s.kicad_sym" % AMP, "B")], False) == "Add B to Atomic_Amplifier_Operational"
    assert pending_message(changes, (), False) == ""


def test_only_other_files_name_them_or_count_them():
    two = _changes(others=[_file(".gitignore"), _file("README.md")])
    assert pending_message(two, (), True) == "Add README.md, .gitignore"
    five = _changes(others=[_file(f"f{n}.txt") for n in range(5)])
    assert pending_message(five, (), True) == "Add 5 collection files"
    assert pending_message(five, (), False) == ""
    removed = _changes(others=[_file("a.txt", REMOVED)])
    assert pending_message(removed, (), True) == "Remove a.txt"
    changed = _changes(others=[_file("README.md", CHANGED)])
    assert pending_message(changed, (), True) == "Update README.md"


def test_other_files_with_mixed_statuses_are_counted_as_updates():
    mixed = _changes(others=[_file("a.txt"), _file("b.txt", CHANGED)])
    assert pending_message(mixed, (), True) == "Update 2 collection files"
    with_part = _changes([_p(AMP, "A")], [_file("a.txt"), _file("b.txt", CHANGED)])
    assert pending_message(with_part, _all(with_part), True).splitlines()[-1] == "Update 2 collection files"


def test_the_other_files_line_names_three_files_then_the_rest():
    others = [_file("README.md"), _file(".gitignore")] + [_file(f"{name}.txt") for name in "abc"]
    changes = _changes([_p(AMP, "A")], others)
    assert pending_message(changes, _all(changes), True).splitlines()[-1] == "Add README.md, .gitignore, a.txt and 2 more"


def test_two_other_files_with_one_name_show_their_folders():
    changes = _changes(others=[_file("3DModels/.gitkeep"), _file("Symbols/.gitkeep")])
    assert pending_message(changes, (), True) == "Add 3DModels/.gitkeep, Symbols/.gitkeep"


def test_control_characters_in_a_name_become_spaces_so_no_trailer_can_be_forged():
    changes = _changes([_p(AMP, "LM\n\nCo-Authored-By: x\x00324N")])
    message = pending_message(changes, _all(changes), False)
    assert "\n" not in message and "\x00" not in message
    assert message == "Add LM Co-Authored-By: x 324N to Atomic_Amplifier_Operational"
    two = _changes([_p(AMP, "A\r\nB"), _p(AMP, "C")])
    assert len(pending_message(two, _all(two), False).splitlines()) == 4  # subject, blank, two part lines


# -- where the gate's sentences are shown (plan 22-05) ---------------------------------------------------------


def _gate_case():
    """LM358N and LM324N added to one new library with their footprints and models, a README, and one deleted footprint."""
    work = {
        AMP_SYM: lib(part("LM324N"), part("LM358N")),
        fp_rel("LM324N"): footprint("LM324N", "LM324N.step"),
        fp_rel("LM358N"): footprint("LM358N", "LM358N.step"),
    }
    head = {fp_rel("OLD"): footprint("OLD")}
    status = [
        (NEW, AMP_SYM), (NEW, fp_rel("LM324N")), (NEW, fp_rel("LM358N")),
        (NEW, "3DModels/LM324N.step"), (NEW, "3DModels/LM358N.step"),
        (NEW, "README.md"), (GONE, fp_rel("OLD")),
    ]
    return run(status, work, head)


def _failure(library, rel, name, text, via=""):
    return AtomicFailure(library, f"Custom/{rel}", name, "datasheet", text, via)


def test_a_failure_goes_to_its_part_row_without_the_library_and_part_words():
    changes = _gate_case()
    gate = GateResult(blocking=(_failure(AMP, AMP_SYM, "LM358N", "no datasheet"),))

    assert reason_rows(changes, gate) == {(AMP_SYM, "LM358N"): ("no datasheet",)}


def test_a_failure_of_a_part_without_a_row_goes_to_the_row_that_owns_the_committed_file():
    changes = _gate_case()
    other_library = "Symbols/Atomic_Other.kicad_sym"
    gate = GateResult(
        blocking=(
            _failure("Atomic_Other", other_library, "Q1", "its 3D model is missing", via=fp_rel("LM358N")),
            _failure("Atomic_Other", other_library, "Q2", "no datasheet", via="3DModels/LM324N.step"),
        )
    )

    assert reason_rows(changes, gate) == {
        (AMP_SYM, "LM358N"): ("Q1: its 3D model is missing",),
        (AMP_SYM, "LM324N"): ("Q2: no datasheet",),
    }


def test_a_failure_with_no_committed_file_goes_to_the_row_of_its_library_file_else_to_other_files():
    changes = _gate_case()
    gate = GateResult(
        blocking=(
            _failure(AMP, AMP_SYM, "DERIVED", "no datasheet"),  # judged because its parent changed, so it has no row
            _failure("Atomic_Nowhere", "Symbols/Atomic_Nowhere.kicad_sym", "Q9", "no datasheet"),
        )
    )

    rows = reason_rows(changes, gate)

    assert rows == {
        (AMP_SYM, "LM324N"): ("DERIVED: no datasheet",),
        pending.OTHER: ("Atomic_Nowhere / Q9: no datasheet",),
    }


def test_a_broken_deletion_goes_to_the_row_that_owns_the_deleted_file_else_to_other_files():
    changes = _gate_case()
    text = "OLD.kicad_mod was deleted, but LM358N still uses it."
    gate = GateResult(broken=(BrokenLink(fp_rel("OLD"), f"Custom/{fp_rel('OLD')}", ("LM358N",), text),))
    assert reason_rows(changes, gate) == {pending.OTHER: (text,)}  # no part owns the deleted footprint: it is an other file

    removed = run(
        [(GONE, AMP_SYM), (GONE, fp_rel("A"))], {}, {AMP_SYM: lib(part("A")), fp_rel("A"): footprint("A")}
    )
    gone = GateResult(broken=(BrokenLink(fp_rel("A"), f"Custom/{fp_rel('A')}", ("B",), "A.kicad_mod was deleted, but B still uses it."),))
    assert reason_rows(removed, gone) == {(AMP_SYM, "A"): ("A.kicad_mod was deleted, but B still uses it.",)}

    unknown = GateResult(broken=(BrokenLink("Footprints/X.pretty/Y.kicad_mod", "Custom/x", (), "Y.kicad_mod was deleted, but ..."),))
    assert list(reason_rows(changes, unknown)) == [pending.OTHER]


def test_a_library_that_could_not_be_checked_marks_its_parts_not_checked_and_says_so_on_its_first_row():
    changes = _gate_case()
    line = f"{AMP}: the library could not be checked (the file is damaged)"
    gate = GateResult(problems=(line,))

    assert reason_rows(changes, gate) == {(AMP_SYM, "LM324N"): (line,)}
    assert not_checked(changes, gate) == frozenset({(AMP_SYM, "LM324N"), (AMP_SYM, "LM358N")})
    assert not_checked(changes, GateResult()) == frozenset()


def test_a_line_about_a_library_outside_the_commit_or_the_symbols_folder_goes_to_other_files():
    changes = _gate_case()
    outside = "Atomic_Broken: the parts in this library could not be checked against the committed footprints and 3D models (x)."
    folder = "Custom/Symbols: the symbol libraries could not be listed (x), so their parts could not be checked."
    gate = GateResult(problems=(outside, folder))

    assert reason_rows(changes, gate) == {pending.OTHER: (outside, folder)}
    assert not_checked(changes, gate) == frozenset()


def test_every_sentence_of_the_gate_is_on_exactly_one_row():
    changes = _gate_case()
    gate = GateResult(
        blocking=(
            _failure(AMP, AMP_SYM, "LM358N", "a"),
            _failure("Atomic_Other", "Symbols/Atomic_Other.kicad_sym", "Q1", "b", via=fp_rel("LM324N")),
            _failure("Atomic_Nowhere", "Symbols/Atomic_Nowhere.kicad_sym", "Q9", "c"),
        ),
        problems=(f"{AMP}: could not be checked", "Atomic_Broken: could not be checked"),
        broken=(BrokenLink(fp_rel("OLD"), "Custom/x", (), "d"),),
    )

    rows = reason_rows(changes, gate)

    assert sum(len(lines) for lines in rows.values()) == 6
    assert len({line for lines in rows.values() for line in lines}) == 6


# -- a file taken out of Git's list that is still in the folder (22-REVIEW IN-03) ------------------------------------


def test_a_path_with_a_removed_and_an_untracked_entry_is_changed():
    before, after = lib(part("LM358N")), lib(part("LM358N"), part("LM324N"))
    status = [("D ", AMP_SYM), ("D ", "README.md"), (NEW, AMP_SYM), (NEW, "README.md")]

    changes = run(status, {AMP_SYM: after, "README.md": b"new"}, {AMP_SYM: before, "README.md": b"old"})

    assert summary(changes) == [("LM324N", ADDED)]  # LM358N is the same in both, so it is no change and not removed
    assert [(f.rel, f.status) for f in changes.other_files] == [("README.md", CHANGED)]
    cplan = pending_commit_plan(changes, [p.key for p in changes.parts], True)
    assert [(f.rel, f.deleted) for f in cplan.files] == [("README.md", False), (AMP_SYM, False)]


@pytest.mark.parametrize("order", [1, -1])
def test_two_spellings_of_one_file_are_one_change_under_the_spelling_of_the_last_commit(order):
    status = [("D ", "3DModels/LM324N.step"), (NEW, "3DModels/LM324N.STEP")][::order]
    changes = run(status, {"3DModels/LM324N.step": b"x", "3DModels/LM324N.STEP": b"x"})
    assert [(f.rel, f.status) for f in changes.other_files] == [("3DModels/LM324N.step", CHANGED)]
