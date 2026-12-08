"""Delete Part below the window, without git (Phase 22, plan 07, PART-02; D-13 to D-15, T-22-13 to T-22-15).

Every test builds a scratch Custom/ under tmp_path. Git is replaced by a stand-in that answers "not a repository"
(so every part counts as not committed) or by a scripted answer for the committed case; nothing here starts git.
The rules these tests hold: the symbol goes and every other byte of the library stays; a footprint or 3D model goes
only when nobody else uses it and nothing could be read wrongly; every changed or deleted file is in the backup
first; a failure at any step puts everything back; nothing outside Custom is touched.
"""

import dataclasses
import os
import subprocess
import sys
from pathlib import Path

import pytest
from collectionfixtures import recording_git
from customfixtures import atomic_lib, atomic_part
from installfixtures import vendor_footprint

from kicad_lib_manager import fsutil
from kicad_lib_manager.importer import applier, delete_part, usage
from kicad_lib_manager.importer.delete_part import (
    DeletePlan,
    apply_delete,
    base_of_text,
    delete_commit_plan,
    delete_failed_text,
    delete_message,
    kept_text,
    library_status_text,
    plan_delete,
)
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.plan import KeptFile
from kicad_lib_manager.models import Issue, Severity

SHARED = "Atomic_Footprints"
LIB = "Atomic_Amplifier"
BOM = b"\xef\xbb\xbf"
STEP = b"ISO-10303-21;\nHEADER;\nENDSEC;\n"
BROKEN_LIBRARY = b"(kicad_symbol_lib (version"


@pytest.fixture(autouse=True)
def _fresh_cache():
    usage._cache.clear()
    yield
    usage._cache.clear()


@pytest.fixture
def layout(tmp_path) -> RepoLayout:
    layout = RepoLayout.for_repo(tmp_path / "collection")
    for folder in (layout.symbols_dir, layout.footprints_dir / f"{SHARED}.pretty", layout.models_dir):
        folder.mkdir(parents=True)
    return layout


def no_git():
    """A git that says Custom is not a repository: every part counts as not committed."""
    git, _ = recording_git({"rev-parse": (128, "")})
    return git


def _part(name: str, footprint: str | None = None, **kwargs):
    """An atomic part whose Footprint field is Atomic_Footprints:<footprint> (its own name by default)."""
    replace = {**kwargs.pop("replace", {}), "Footprint": f"{SHARED}:{footprint or name}"}
    return atomic_part(name, replace=replace, **kwargs)


def _library(layout: RepoLayout, stem: str, *parts, eol: str = "\n", bom: bool = False, folder: Path | None = None) -> Path:
    folder = folder if folder is not None else layout.symbols_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stem}.kicad_sym"
    path.write_bytes((BOM if bom else b"") + atomic_lib(tuple(parts), eol=eol))
    return path


def _footprint(layout: RepoLayout, name: str, *models: str) -> Path:
    path = layout.footprints_dir / f"{SHARED}.pretty" / f"{name}.kicad_mod"
    path.write_bytes(vendor_footprint(name, models=tuple(models)))
    return path


def _model(layout: RepoLayout, name: str) -> Path:
    path = layout.models_dir / name
    path.write_bytes(STEP)
    return path


def _with_files(layout: RepoLayout, name: str) -> None:
    """The footprint and the 3D model of one part, named after it."""
    _footprint(layout, name, f"${{CUSTOM_3DMODEL_DIR}}/{name}.step")
    _model(layout, f"{name}.step")


def _rel(layout: RepoLayout, path: Path) -> str:
    return path.relative_to(layout.custom_dir).as_posix()


def _plan(layout: RepoLayout, library: Path, part: str, git=None) -> DeletePlan:
    plan = plan_delete(layout, _rel(layout, library), part, git=git or no_git())
    assert not isinstance(plan, Issue), plan
    return plan


def _refusal(layout: RepoLayout, library: Path, part: str) -> Issue:
    found = plan_delete(layout, _rel(layout, library), part, git=no_git())
    assert isinstance(found, Issue), found
    return found


def _snapshot(layout: RepoLayout) -> dict[str, str]:
    from customfixtures import digest_tree

    return digest_tree(layout.custom_dir)


def _link_dir(link: Path, target: Path) -> None:
    """Make link a directory link to target (symlink, or a junction on Windows); skip when neither works."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        made = (
            sys.platform == "win32"
            and subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True).returncode == 0
        )
        if not made:
            pytest.skip("directory links are not available here")


# -- one symbol, every other byte kept -------------------------------------------------------------------------


@pytest.mark.parametrize("bom", [False, True], ids=["no-bom", "bom"])
@pytest.mark.parametrize("eol", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("which", [0, 1, 2], ids=["first", "middle", "last"])
def test_deleting_one_of_three_parts_keeps_every_other_byte(layout, tmp_path, eol, bom, which):
    names = ["LM358N", "LM324N", "LM2904"]
    parts = [_part(name) for name in names]
    library = _library(layout, LIB, *parts, eol=eol, bom=bom)
    for name in names:
        _with_files(layout, name)
    gone = names[which]
    plan = _plan(layout, library, gone)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    remaining = [part for part in parts if part.name != gone]
    assert library.read_bytes() == (BOM if bom else b"") + atomic_lib(tuple(remaining), eol=eol)
    assert plan.remaining == 2 and not plan.last_part
    # its own footprint and 3D model went, the other parts' stayed
    assert not (layout.footprints_dir / f"{SHARED}.pretty" / f"{gone}.kicad_mod").exists()
    assert not (layout.models_dir / f"{gone}.step").exists()
    for name in names:
        if name != gone:
            assert (layout.footprints_dir / f"{SHARED}.pretty" / f"{name}.kicad_mod").is_file()
            assert (layout.models_dir / f"{name}.step").is_file()


def test_the_rows_are_symbol_footprint_model_in_that_order_with_the_where_texts(layout):
    library = _library(layout, LIB, _part("LM358N"), _part("LM324N"))
    _with_files(layout, "LM324N")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "3D model"]
    assert [row.where for row in plan.rows] == [
        f"LM324N in Custom/Symbols/{LIB}.kicad_sym",
        f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod",
        "Custom/3DModels/LM324N.step",
    ]
    assert plan.footprint == f"{SHARED}:LM324N" and plan.model == "LM324N.step" and plan.kept == ()


def test_deleting_the_only_part_deletes_the_library_file_too(layout, tmp_path):
    library = _library(layout, LIB, _part("LM358N"))
    _with_files(layout, "LM358N")
    plan = _plan(layout, library, "LM358N")

    assert plan.last_part and plan.remaining == 0
    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "3D model", "Library file"]
    assert plan.rows[-1].where == f"Custom/Symbols/{LIB}.kicad_sym"  # only the path: the sentence under the table says the rest

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert not library.exists()
    assert set(result.removed) == {library, layout.footprints_dir / f"{SHARED}.pretty" / "LM358N.kicad_mod", layout.models_dir / "LM358N.step"}
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").is_file()


def test_part_names_are_matched_exactly(layout, tmp_path):
    library = _library(layout, LIB, _part("LM358N"), _part("lm358n"))
    _with_files(layout, "LM358N")
    _with_files(layout, "lm358n")

    result = apply_delete(_plan(layout, library, "lm358n"), backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert library.read_bytes() == atomic_lib((_part("LM358N"),))


def test_a_part_that_is_gone_from_the_file_is_refused_in_plain_words(layout):
    library = _library(layout, LIB, _part("LM358N"))

    refusal = _refusal(layout, library, "LM324N")

    assert refusal.severity is Severity.WARNING and refusal.code == "delete.not_found"
    assert refusal.text == f"LM324N is no longer in {LIB}. Rescan the libraries, then try again."


def test_a_library_file_that_is_gone_is_refused_the_same_way(layout):
    refusal = plan_delete(layout, f"Symbols/{LIB}.kicad_sym", "LM358N", git=no_git())

    assert isinstance(refusal, Issue)
    assert refusal.text == f"LM358N is no longer in {LIB}. Rescan the libraries, then try again."


def test_a_part_that_appears_twice_in_a_library_is_refused(layout):
    library = _library(layout, LIB, _part("LM358N"), _part("LM358N"))

    refusal = _refusal(layout, library, "LM358N")

    assert refusal.code == "delete.repeated" and "more than once" in refusal.text


def test_a_library_that_cannot_be_read_is_refused(layout):
    library = layout.symbols_dir / f"{LIB}.kicad_sym"
    library.write_bytes(BROKEN_LIBRARY)

    refusal = _refusal(layout, library, "LM358N")

    assert refusal.code == "delete.unreadable" and refusal.severity is Severity.ERROR
    assert refusal.text == (
        f"{LIB} could not be read, so LM358N cannot be deleted. Nothing was changed. Rescan the libraries, then try again."
    )


@pytest.mark.parametrize(
    "rel",
    [
        "Footprints/Atomic_Footprints.pretty/LM358N.kicad_mod",
        "Symbols/../Atomic_Amplifier.kicad_sym",
        "../Atomic_Amplifier.kicad_sym",
        "Other/Atomic_Amplifier.kicad_sym",
        "Symbols/Atomic_Amplifier.txt",
        "Symbols",
        "",
        "/Symbols/Atomic_Amplifier.kicad_sym",
        "C:/x/Atomic_Amplifier.kicad_sym",
    ],
)
def test_a_library_outside_custom_symbols_is_refused(layout, rel):
    _library(layout, LIB, _part("LM358N"))
    before = _snapshot(layout)

    refusal = plan_delete(layout, rel, "LM358N", git=no_git())

    assert isinstance(refusal, Issue) and refusal.code == "delete.not_own"
    assert refusal.text.endswith(
        "is not one of your own libraries in Custom, so a part cannot be deleted from it here. "
        "Select a part of one of your own libraries in Custom instead."
    )
    assert _snapshot(layout) == before


# -- a part other parts are built on ----------------------------------------------------------------------------


def test_a_part_with_derived_parts_is_refused_and_names_them(layout):
    library = _library(
        layout,
        LIB,
        _part("BASE"),
        atomic_part("CHILD-A", drop=("Footprint",), extends="BASE"),
        atomic_part("CHILD-B", drop=("Footprint",), extends="BASE"),
    )

    refusal = _refusal(layout, library, "BASE")

    assert refusal.severity is Severity.WARNING and refusal.code == "delete.base"
    assert refusal.text == (
        "BASE is the base of CHILD-A, CHILD-B, so it cannot be deleted on its own. Delete those parts first, or keep it."
    )
    assert base_of_text("BASE", ("CHILD-A",), "replaced") == (
        "BASE is the base of CHILD-A, so it cannot be replaced on its own. Delete those parts first, or keep it."
    )


def test_a_derived_part_itself_deletes_and_its_inherited_footprint_stays_for_its_base(layout, tmp_path):
    library = _library(layout, LIB, _part("BASE"), atomic_part("CHILD", drop=("Footprint",), extends="BASE"))
    _with_files(layout, "BASE")

    plan = _plan(layout, library, "CHILD")

    assert [row.what for row in plan.rows] == ["Symbol"]
    assert [(k.kind, k.name, k.users) for k in plan.kept] == [("footprint", "BASE", ("BASE",)), ("model", "BASE.step", ("BASE",))]
    result = apply_delete(plan, backup_root=tmp_path / "bk")
    assert result.ok, result.issues
    assert library.read_bytes() == atomic_lib((_part("BASE"),))


# -- what stays, and why (D-14) ----------------------------------------------------------------------------------


def test_a_footprint_another_part_uses_stays_and_names_the_part(layout, tmp_path):
    library = _library(layout, LIB, _part("LM358N", "SOIC-8"), _part("LM324N", "SOIC-8"))
    _footprint(layout, "SOIC-8", "${CUSTOM_3DMODEL_DIR}/SOIC-8.step")
    _model(layout, "SOIC-8.step")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol"]
    assert plan.footprint == "" and plan.model == ""
    assert [kept_text(item, layout.repo_root) for item in plan.kept] == [
        "The footprint SOIC-8 stays: LM358N also uses it.",
        "The 3D model SOIC-8.step stays: LM358N also uses it.",
    ]
    result = apply_delete(plan, backup_root=tmp_path / "bk")
    assert result.ok and result.removed == ()
    assert (layout.footprints_dir / f"{SHARED}.pretty" / "SOIC-8.kicad_mod").is_file()
    assert (layout.models_dir / "SOIC-8.step").is_file()


def test_a_part_of_another_library_that_links_the_footprint_with_other_letter_case_keeps_it(layout):
    library = _library(layout, LIB, _part("LM324N", "SOIC-8"), _part("LM358N"))
    _library(layout, "Atomic_Other", atomic_part("OTHER", replace={"Footprint": "atomic_footprints:soic-8"}))
    _footprint(layout, "SOIC-8")

    plan = _plan(layout, library, "LM324N")

    assert [(k.kind, k.users) for k in plan.kept] == [("footprint", ("OTHER",))]
    assert [row.what for row in plan.rows] == ["Symbol"]


def test_the_footprint_and_model_are_found_in_the_listing_without_regard_to_letter_case(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N", "soic-8"), _part("LM358N"))
    _footprint(layout, "SOIC-8", "${CUSTOM_3DMODEL_DIR}/soic-8.STEP")
    _model(layout, "SOIC-8.step")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "3D model"]
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert not (layout.models_dir / "SOIC-8.step").exists()


def test_a_derived_part_of_another_library_that_inherits_the_footprint_keeps_it(layout):
    library = _library(layout, LIB, _part("LM324N", "SOIC-8"))
    _library(layout, "Atomic_Other", _part("BASE", "SOIC-8"), atomic_part("CHILD", drop=("Footprint",), extends="BASE"))
    _footprint(layout, "SOIC-8")

    plan = _plan(layout, library, "LM324N")

    (item,) = plan.kept
    assert item.kind == "footprint" and set(item.users) == {"BASE", "CHILD"}


def test_a_footprint_with_the_same_part_name_in_the_same_library_is_not_the_deleted_part(layout):
    # two parts of one library use one footprint: deleting one keeps the footprint for the other
    library = _library(layout, LIB, _part("A", "SHARED-FP"), _part("B", "SHARED-FP"))
    _footprint(layout, "SHARED-FP")

    plan = _plan(layout, library, "A")

    assert [(k.kind, k.users) for k in plan.kept] == [("footprint", ("B",))]


def test_a_3d_model_another_footprint_links_stays_even_when_the_footprint_goes(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"))
    _footprint(layout, "LM324N", "${CUSTOM_3DMODEL_DIR}/LM324N.step")
    _footprint(layout, "SPARE", "${CUSTOM_3DMODEL_DIR}/LM324N.step")  # no part links this footprint
    _model(layout, "LM324N.step")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "Library file"]
    assert [(k.kind, k.name, k.users) for k in plan.kept] == [("model", "LM324N.step", ("the footprint SPARE",))]
    assert plan.model == ""
    result = apply_delete(plan, backup_root=tmp_path / "bk")
    assert result.ok and (layout.models_dir / "LM324N.step").is_file()


def test_a_footprint_no_part_links_counts_as_a_user_of_its_model_until_it_goes_too(layout):
    library = _library(layout, LIB, _part("A", "FP-A"), _part("B", "FP-B"))
    _footprint(layout, "FP-A", "${CUSTOM_3DMODEL_DIR}/M.step")
    _footprint(layout, "FP-B", "${CUSTOM_3DMODEL_DIR}/M.step")
    _model(layout, "M.step")

    plan = _plan(layout, library, "A")

    # FP-A goes (only A links it); the model stays because FP-B, linked by B, names it
    assert [row.what for row in plan.rows] == ["Symbol", "Footprint"]
    assert [(k.kind, k.name, k.users) for k in plan.kept] == [("model", "M.step", ("B",))]


def test_a_stock_kicad_footprint_is_never_in_the_rows(layout, tmp_path):
    library = _library(
        layout, LIB, atomic_part("LM324N", replace={"Footprint": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"}), _part("LM358N")
    )
    _footprint(layout, "SOIC-8_3.9x4.9mm_P1.27mm")  # a same-named file of Custom is not what the part links

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol"] and plan.kept == ()
    assert [op.kind for op in plan.ops] == ["symbol_lib"]


def test_a_link_with_path_characters_never_reaches_a_file_outside_the_footprint_folder(layout, tmp_path):
    outside = tmp_path / "outside.kicad_mod"
    outside.write_bytes(b"(footprint outside)")
    stray = layout.custom_dir / "stray.kicad_mod"
    stray.write_bytes(b"(footprint stray)")
    parts = [
        atomic_part("A", replace={"Footprint": f"{SHARED}:../../../outside"}),
        atomic_part("B", replace={"Footprint": f"{SHARED}:../../stray"}),
        atomic_part("C", replace={"Footprint": f"{SHARED}:sub/x"}),
        atomic_part("D", replace={"Footprint": "../../Custom:stray"}),
        _part("KEEP"),
    ]
    library = _library(layout, LIB, *parts)
    for name in "ABCD":
        plan = _plan(layout, library, name)
        assert [row.what for row in plan.rows] == ["Symbol"]
        assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert outside.read_bytes() == b"(footprint outside)" and stray.read_bytes() == b"(footprint stray)"


def test_a_model_path_that_leaves_the_model_folder_is_never_deleted(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"))
    victim = layout.custom_dir / "victim.step"
    victim.write_bytes(STEP)
    _footprint(
        layout,
        "LM324N",
        "${CUSTOM_3DMODEL_DIR}/../victim.step",
        "${CUSTOM_3DMODEL_DIR}/..\\victim.step",
        "${CUSTOM_3DMODEL_DIR}/..",
        "${KIPRJMOD}/victim.step",
        "../victim.step",
    )

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "Library file"]
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert victim.read_bytes() == STEP


# -- when a library cannot be read the footprint and the model stay (UI-SPEC section 4b) ------------------------


def _unread_entry(layout: RepoLayout, text: str) -> str:
    return f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod stays: {text} could not be read, so a part in it may use it."


def test_a_damaged_library_keeps_the_footprint_and_the_model_and_names_the_library(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"))
    (layout.symbols_dir / "Atomic_Damaged.kicad_sym").write_bytes(BROKEN_LIBRARY)
    _with_files(layout, "LM324N")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Library file"]
    # the footprint stays because a part in the damaged library may use it; the model, because that footprint names it
    assert [(k.kind, k.users, k.unread) for k in plan.kept] == [
        ("footprint", (), ("Atomic_Damaged",)),
        ("model", ("the footprint LM324N",), ("Atomic_Damaged",)),
    ]
    assert kept_text(plan.kept[0], layout.repo_root) == _unread_entry(layout, "Atomic_Damaged")
    result = apply_delete(plan, backup_root=tmp_path / "bk")
    assert result.ok and (layout.models_dir / "LM324N.step").is_file()
    assert (layout.footprints_dir / f"{SHARED}.pretty" / "LM324N.kicad_mod").is_file()


def test_a_library_over_the_size_cap_keeps_both_files(layout, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"))
    big = _library(layout, "Atomic_Big", _part("P1"), _part("P2"), _part("P3"))
    _with_files(layout, "LM324N")
    monkeypatch.setattr(usage, "MAX_KICAD_TEXT_BYTES", 1500)
    assert big.stat().st_size > 1500

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Library file"]
    assert all(item.unread == ("Atomic_Big",) for item in plan.kept) and len(plan.kept) == 2


def test_a_folder_of_custom_that_cannot_be_listed_is_shown_as_given(layout, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"))
    (layout.symbols_dir / "old").mkdir()
    _with_files(layout, "LM324N")
    real = os.scandir

    def scandir(path="."):
        if Path(path) == layout.symbols_dir / "old":
            raise PermissionError(13, "denied")
        return real(path)

    monkeypatch.setattr(usage.os, "scandir", scandir)

    plan = _plan(layout, library, "LM324N")

    assert [item.unread for item in plan.kept] == [("the folder Symbols/old",)] * 2
    assert kept_text(plan.kept[0], layout.repo_root) == _unread_entry(layout, "the folder Symbols/old")


def test_the_symbols_folder_that_cannot_be_listed_right_before_the_write_stops_the_delete(layout, tmp_path, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    before = _snapshot(layout)
    real = os.scandir

    def scandir(path="."):
        if Path(path) == layout.symbols_dir:
            raise PermissionError(13, "denied")
        return real(path)

    monkeypatch.setattr(usage.os, "scandir", scandir)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    monkeypatch.undo()  # the snapshot walks the folders with the same call
    assert not result.ok
    assert [i.code for i in result.issues] == ["delete.in_use_now"]
    assert result.issues[0].text == (
        "the Symbols folder could not be read, so LM324N.kicad_mod may still be in use. "
        "Nothing was changed. Rescan the libraries, then try again."
    )
    assert _snapshot(layout) == before
    assert not (tmp_path / "bk").exists()  # asked again before the backup folder is made


def test_a_footprint_that_cannot_be_read_stays_with_its_model(layout):
    library = _library(layout, LIB, _part("LM324N"))
    fp = _footprint(layout, "LM324N", "${CUSTOM_3DMODEL_DIR}/LM324N.step")
    _model(layout, "LM324N.step")
    fp.write_bytes(b"(footprint \"LM324N\" (version")

    plan = _plan(layout, library, "LM324N")

    assert [row.what for row in plan.rows] == ["Symbol", "Library file"]
    assert [(k.kind, k.unread) for k in plan.kept] == [("footprint", ("the footprint LM324N",))]


# -- a user added after the question (T-22-15) -------------------------------------------------------------------


def test_a_file_that_gained_a_user_since_the_question_is_refused_and_nothing_is_changed(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    _library(layout, "Atomic_New", atomic_part("NEWCOMER", replace={"Footprint": f"{SHARED}:LM324N"}))
    before = _snapshot(layout)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert result.issues[0].severity is Severity.WARNING
    assert result.issues[0].text == "Another part now uses LM324N.kicad_mod. Nothing was changed. Rescan the libraries, then try again."
    assert _snapshot(layout) == before
    assert not (tmp_path / "bk").exists()


def test_a_model_that_gained_a_user_since_the_question_is_refused(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    _footprint(layout, "NEWFP", "${CUSTOM_3DMODEL_DIR}/LM324N.step")
    before = _snapshot(layout)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok and result.issues[0].code == "delete.in_use_now"
    assert result.issues[0].text == "Another part now uses LM324N.step. Nothing was changed. Rescan the libraries, then try again."
    assert _snapshot(layout) == before and not (tmp_path / "bk").exists()


@pytest.mark.parametrize("what", ["library", "footprint", "model"])
def test_a_file_that_changed_since_the_question_stops_the_delete(layout, tmp_path, what):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    target = {
        "library": library,
        "footprint": layout.footprints_dir / f"{SHARED}.pretty" / "LM324N.kicad_mod",
        "model": layout.models_dir / "LM324N.step",
    }[what]
    target.write_bytes(target.read_bytes() + b"\n")
    before = _snapshot(layout)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok and result.issues[0].code == "delete.stale"
    assert result.issues[0].text == (
        f"{target.name} changed since you were asked. Nothing was changed. Rescan the libraries, then try again."
    )
    assert _snapshot(layout) == before and not (tmp_path / "bk").exists()


# -- a failure at every step puts every file back ----------------------------------------------------------------


def _flaky_writes(monkeypatch, fail_on: int) -> dict:
    real = fsutil.atomic_write_bytes
    state = {"calls": 0, "failed": False}

    def flaky(path, data, **kwargs):
        if not state["failed"]:
            state["calls"] += 1
            if state["calls"] == fail_on:
                state["failed"] = True
                return Issue(Severity.ERROR, "fs.write_failed", "injected")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", flaky)
    return state


def _flaky_deletes(monkeypatch, fail_on: int) -> dict:
    real = applier._unlink_with_retry
    state = {"calls": 0, "failed": False}

    def flaky(path):
        state["calls"] += 1
        if state["calls"] == fail_on:
            state["failed"] = True
            return Issue(Severity.ERROR, "install.delete_failed", f"{path.name} could not be deleted (injected)")
        return real(path)

    monkeypatch.setattr(applier, "_unlink_with_retry", flaky)
    return state


@pytest.mark.parametrize("step", ["write", "delete-1", "delete-2"])
def test_a_failure_at_any_step_puts_every_file_back_and_says_so(layout, tmp_path, monkeypatch, step):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    before = _snapshot(layout)
    state = _flaky_writes(monkeypatch, 1) if step == "write" else _flaky_deletes(monkeypatch, int(step[-1]))

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert state["failed"] and not result.ok
    reason = "injected" if step == "write" else "LM324N."
    assert result.issues[0].code == "delete.failed" and reason in result.issues[0].text
    assert result.issues[0].text.endswith(
        "Nothing was changed. Close any program that has these files open, then try Delete Part again."
    )
    assert result.removed == () and result.written == ()
    assert _snapshot(layout) == before
    # the backup folder holds the three originals
    assert sorted(path.name for path in result.backup_dir.iterdir()) == [
        f"{LIB}.kicad_sym_backup_1",
        "LM324N.kicad_mod_backup_1",
        "LM324N.step_backup_1",
    ]


def test_a_failure_while_writing_the_only_part_away_puts_back_the_library_file(layout, tmp_path, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    before = _snapshot(layout)
    _flaky_deletes(monkeypatch, 3)  # the library file is the last delete

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok and _snapshot(layout) == before


def test_a_locked_file_is_reported_in_plain_words_and_everything_is_put_back(layout, tmp_path, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    before = _snapshot(layout)
    monkeypatch.setattr(applier, "DELETE_RETRY_DELAYS", (0.0,))
    real = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.name == "LM324N.step":
            raise PermissionError(13, "in use")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert result.issues[0].text.startswith("LM324N could not be deleted: LM324N.step is in use and could not be deleted")
    assert _snapshot(layout) == before


def test_the_written_library_is_parsed_again_and_content_of_another_program_is_kept(layout, tmp_path, monkeypatch):
    """Changed in 22-28: a library that does not hold what was written was saved by another program, so the undo leaves it."""
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    before = _snapshot(layout)
    original = library.read_bytes()
    real = fsutil.atomic_write_bytes
    saved = original[:-3]

    def then_saved(path, data, **kwargs):
        problem = real(path, data, **kwargs)
        if Path(path) == library and library.read_bytes() != saved:
            library.write_bytes(saved)  # KiCad saves the library right after the app wrote it
        return problem

    monkeypatch.setattr(fsutil, "atomic_write_bytes", then_saved)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok and result.issues[0].code == "delete.not_restored"
    assert any("does not hold what was planned" in issue.text for issue in result.issues)
    assert result.issues[0].text == (
        f"LM324N could not be deleted. Another program changed {LIB}.kicad_sym meanwhile, so that version was kept; "
        f"every other file is back as it was. Check {LIB} before you go on. The original files are in {result.backup_dir}."
    )
    after = _snapshot(layout)
    assert library.read_bytes() == saved
    assert {key for key in {*before, *after} if before.get(key) != after.get(key)} == {
        key for key in before if str(key).endswith(f"{LIB}.kicad_sym")
    }
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == original


# -- links and junctions ------------------------------------------------------------------------------------------


def test_a_library_reached_through_a_junction_is_refused_and_the_target_is_untouched(layout, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    original = atomic_lib((_part("LM324N"), _part("LM358N")))
    (outside / f"{LIB}.kicad_sym").write_bytes(original)
    _link_dir(layout.symbols_dir / "linked", outside)

    refusal = plan_delete(layout, f"Symbols/linked/{LIB}.kicad_sym", "LM324N", git=no_git())

    assert isinstance(refusal, Issue) and refusal.code == "delete.link"
    assert refusal.text == f"{LIB}.kicad_sym is reached through a link, so it cannot be deleted from here. Nothing was changed. Replace the link with the real file, then try again."
    assert (outside / f"{LIB}.kicad_sym").read_bytes() == original


def test_a_footprint_folder_that_is_a_junction_is_refused(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"))
    real_pretty = tmp_path / "real.pretty"
    real_pretty.mkdir()
    (real_pretty / "LM324N.kicad_mod").write_bytes(vendor_footprint("LM324N"))
    (layout.footprints_dir / f"{SHARED}.pretty").rmdir()
    _link_dir(layout.footprints_dir / f"{SHARED}.pretty", real_pretty)

    refusal = _refusal(layout, library, "LM324N")

    assert refusal.code == "delete.link"
    assert (real_pretty / "LM324N.kicad_mod").is_file()


# -- libraries in subfolders of Custom ----------------------------------------------------------------------------


def test_a_part_in_a_subfolder_library_is_deleted_from_that_file_and_never_from_a_same_named_one(layout, tmp_path):
    top = _library(layout, LIB, _part("LM358N", "SHARED-FP"), _part("OTHER"))
    nested = _library(layout, LIB, _part("LM358N", "SHARED-FP"), _part("LATER"), folder=layout.symbols_dir / "old")
    _footprint(layout, "SHARED-FP")
    top_before, nested_before = top.read_bytes(), nested.read_bytes()

    plan = plan_delete(layout, "Symbols/old/" + nested.name, "LM358N", git=no_git())

    assert not isinstance(plan, Issue), plan
    assert plan.rel_path == f"Symbols/old/{LIB}.kicad_sym" and plan.library_path == nested
    # the same-named part in the top-level file is a user of the footprint, so it stays
    assert [(k.kind, k.users) for k in plan.kept] == [("footprint", (f"LM358N",))]
    result = apply_delete(plan, backup_root=tmp_path / "bk")
    assert result.ok, result.issues
    assert top.read_bytes() == top_before
    assert nested.read_bytes() == atomic_lib((_part("LATER"),))
    assert nested_before != nested.read_bytes()
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == nested_before


def test_the_top_level_part_is_deleted_from_the_top_level_file_and_the_nested_twin_is_left(layout, tmp_path):
    top = _library(layout, LIB, _part("LM358N"), _part("OTHER"))
    nested = _library(layout, LIB, _part("LM358N"), folder=layout.symbols_dir / "old")
    _with_files(layout, "LM358N")
    nested_before = nested.read_bytes()

    plan = _plan(layout, top, "LM358N")

    assert [(k.kind) for k in plan.kept] == ["footprint", "model"]  # the nested twin links them
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert top.read_bytes() == atomic_lib((_part("OTHER"),))
    assert nested.read_bytes() == nested_before


def test_a_nested_part_with_files_nobody_else_uses_deletes_them_too(layout, tmp_path):
    nested = _library(layout, LIB, _part("LM358N"), _part("LATER"), folder=layout.symbols_dir / "old")
    _with_files(layout, "LM358N")

    plan = _plan(layout, nested, "LM358N")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "3D model"]
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert not (layout.models_dir / "LM358N.step").exists()


# -- committed or not -------------------------------------------------------------------------------------------


def test_a_part_that_is_in_the_last_commit_is_committed(layout):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    git, _ = recording_git({"rev-parse": (0, str(layout.custom_dir)), "cat-file": (0, library.read_text(encoding="utf-8"))})

    plan = plan_delete(layout, _rel(layout, library), "LM324N", git=git)

    assert not isinstance(plan, Issue) and plan.uncommitted is False


def test_a_part_that_changed_since_the_last_commit_is_not_committed(layout):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    old = atomic_lib((_part("LM324N", replace={"Description": "older text"}), _part("LM358N"))).decode("utf-8")
    git, _ = recording_git({"rev-parse": (0, str(layout.custom_dir)), "cat-file": (0, old)})

    plan = plan_delete(layout, _rel(layout, library), "LM324N", git=git)

    assert not isinstance(plan, Issue) and plan.uncommitted is True


@pytest.mark.parametrize("answers", [{"rev-parse": (128, "")}, {"rev-parse": (0, "elsewhere")}, {"rev-parse": (0, "{custom}"), "cat-file": (128, "")}])
def test_a_part_git_cannot_find_in_a_repository_of_custom_is_not_committed(layout, answers):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    answers = {k: (code, out.replace("{custom}", str(layout.custom_dir))) for k, (code, out) in answers.items()}
    git, _ = recording_git(answers)

    plan = plan_delete(layout, _rel(layout, library), "LM324N", git=git)

    assert not isinstance(plan, Issue) and plan.uncommitted is True


def test_without_git_everything_works_and_the_part_is_not_committed(layout, tmp_path, monkeypatch):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    monkeypatch.setattr(delete_part.gitops, "find_git", lambda root, **kw: Issue(Severity.WARNING, "git.not_found", "git was not found"))

    plan = plan_delete(layout, _rel(layout, library), "LM324N")

    assert not isinstance(plan, Issue) and plan.uncommitted is True
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok


# -- the sentences and the commit plan ---------------------------------------------------------------------------


def test_the_failure_sentence_is_the_one_of_the_contract(layout):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    plan = _plan(layout, library, "LM324N")

    assert delete_failed_text(plan, "LM324N.step is in use") == (
        "LM324N could not be deleted: LM324N.step is in use. Nothing was changed. "
        "Close any program that has these files open, then try Delete Part again."
    )


def test_the_status_texts_say_how_many_parts_are_left_or_that_the_library_went(layout):
    two = _plan(layout, _library(layout, LIB, _part("A"), _part("B")), "A")
    three = _plan(layout, _library(layout, "Atomic_Three", _part("A"), _part("B"), _part("C")), "A")
    one = _plan(layout, _library(layout, "Atomic_One", _part("Z")), "Z")

    assert library_status_text(two) == f"{LIB} now holds 1 part."
    assert library_status_text(three) == "Atomic_Three now holds 2 parts."
    assert library_status_text(one) == (
        "Atomic_One was deleted because this was its last part. "
        "Press Generate Tables to remove it from the library lists of your KiCad project."
    )


def test_more_than_three_kept_users_are_capped(layout):
    item = KeptFile("footprint", "SOIC-8", Path("x"), ("A", "B", "C", "D", "E"))

    assert kept_text(item, layout.repo_root) == "The footprint SOIC-8 stays: A, B, C and 2 more also use it."


def test_the_commit_message_names_what_went_and_marks_a_deleted_library(layout, tmp_path):
    library = _library(layout, LIB, _part("LM358N"), _part("LM324N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")

    assert delete_message(plan) == (
        f"Remove LM324N from {LIB}\n\nSymbol: LM324N\nFootprint: {SHARED}:LM324N\n3D model: LM324N.step"
    )
    last = _plan(layout, _library(layout, "Atomic_One", _part("Z")), "Z")
    assert delete_message(last) == "Remove Z from Atomic_One\n\nSymbol: Z\nLibrary: Atomic_One (deleted)"
    kept = _plan(layout, _library(layout, "Atomic_Kept", _part("P", "SHARED"), _part("Q", "SHARED")), "P")
    assert delete_message(kept) == "Remove P from Atomic_Kept\n\nSymbol: P"


def test_the_commit_plan_holds_the_changed_library_and_the_deleted_files(layout, tmp_path):
    library = _library(layout, LIB, _part("LM358N"), _part("LM324N"))
    _with_files(layout, "LM324N")
    result = apply_delete(_plan(layout, library, "LM324N"), backup_root=tmp_path / "bk")

    cplan = delete_commit_plan(result)

    assert cplan.message.startswith("Remove LM324N from ") and cplan.custom_rel == "Custom" and cplan.pending is False
    assert [(f.rel, f.deleted, f.kind) for f in cplan.files] == [
        ("3DModels/LM324N.step", True, "model"),
        (f"Footprints/{SHARED}.pretty/LM324N.kicad_mod", True, "footprint"),
        (f"Symbols/{LIB}.kicad_sym", False, "symbol_lib"),
    ]
    library_entry = cplan.files[-1]
    assert library_entry.expected_sha256 == fsutil_sha(library.read_bytes()) and library_entry.base_sha256 is not None
    assert all(f.expected_sha256 == "" for f in cplan.files if f.deleted)


def test_the_commit_plan_of_a_last_part_marks_the_library_file_deleted(layout, tmp_path):
    library = _library(layout, LIB, _part("LM324N"))
    _with_files(layout, "LM324N")
    result = apply_delete(_plan(layout, library, "LM324N"), backup_root=tmp_path / "bk")

    cplan = delete_commit_plan(result)

    assert {f.rel: f.deleted for f in cplan.files}[f"Symbols/{LIB}.kicad_sym"] is True
    assert cplan.message.endswith(f"Library: {LIB} (deleted)")


def fsutil_sha(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def test_a_delete_plan_is_a_frozen_value(layout):
    plan = _plan(layout, _library(layout, LIB, _part("A"), _part("B")), "A")

    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.part = "B"  # type: ignore[misc]


# -- a 3D model another footprint names in another path form stays (22-REVIEW WR-03) -------------------------------


@pytest.mark.parametrize(
    "path_text",
    ["$(CUSTOM_3DMODEL_DIR)/PART1.step", "${CUSTOM_3DMODEL_DIR}/./PART1.step", "${MY_MODELS}/PART1.step", "D:/models/PART1.step"],
)
def test_a_model_another_footprint_names_in_another_path_form_stays_and_names_the_part(layout, tmp_path, path_text):
    library = _library(layout, LIB, _part("PART1"), _part("PART2"))
    _with_files(layout, "PART1")
    _footprint(layout, "PART2", path_text)

    plan = _plan(layout, library, "PART1")

    assert [row.what for row in plan.rows] == ["Symbol", "Footprint"]
    assert [kept_text(item, layout.repo_root) for item in plan.kept] == ["The 3D model PART1.step stays: PART2 also uses it."]
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert (layout.models_dir / "PART1.step").read_bytes() == STEP


@pytest.mark.parametrize("path_text", ["${KICAD9_3DMODEL_DIR}/Package.3dshapes/PART1.step", "${WE_3DMODEL_DIR}/PART1.step"])
def test_a_model_of_the_same_name_in_a_folder_of_kicad_or_the_catalog_does_not_keep_the_file(layout, tmp_path, path_text):
    library = _library(layout, LIB, _part("PART1"), _part("PART2"))
    _with_files(layout, "PART1")
    _footprint(layout, "PART2", path_text)

    plan = _plan(layout, library, "PART1")

    assert plan.kept == () and plan.models == ("PART1.step",)
    assert apply_delete(plan, backup_root=tmp_path / "bk").ok
    assert not (layout.models_dir / "PART1.step").exists()


# -- "nothing was changed" is said only when every file is back (22-REVIEW WR-02) ---------------------------------


@pytest.mark.parametrize("first_problem", ["locked", "changed meanwhile"])
def test_a_failure_that_cannot_put_a_file_back_names_the_backup_and_does_not_say_nothing_was_changed(
    layout, tmp_path, monkeypatch, first_problem
):
    library = _library(layout, LIB, _part("LM324N"), _part("LM358N"))
    _with_files(layout, "LM324N")
    plan = _plan(layout, library, "LM324N")
    original = library.read_bytes()
    real_write, writes = fsutil.atomic_write_bytes, []

    def write(path, data, **kwargs):
        writes.append(Path(path).name)
        if len(writes) == 2:  # the library file is locked when it has to be put back
            return Issue(Severity.ERROR, "fs.write_failed", "the file is in use")
        if first_problem == "changed meanwhile":
            footprint = layout.footprints_dir / f"{SHARED}.pretty" / "LM324N.kicad_mod"
            footprint.write_bytes(footprint.read_bytes() + b"\n")
        return real_write(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", write)
    if first_problem == "locked":
        _flaky_deletes(monkeypatch, 1)

    result = apply_delete(plan, backup_root=tmp_path / "bk")

    assert not result.ok and library.read_bytes() != original
    lead = result.issues[0]
    assert (lead.severity, lead.code) == (Severity.ERROR, "delete.not_restored")
    assert lead.text == (
        f"LM324N could not be deleted, and some files could not be put back. Check {LIB} before you go on. "
        f"The original files are in {result.backup_dir}."
    )
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == original
    # the lines after it name the file that is not back; none of them claims that nothing was changed
    assert any(f"{LIB}.kicad_sym could not be restored" in issue.text for issue in result.issues[1:])
    assert not any("Nothing was changed" in issue.text for issue in result.issues)
