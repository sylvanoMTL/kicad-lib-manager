"""Who uses a footprint or a 3D model, read from the disk (Phase 22 plan 05; D-02, D-10, D-11, D-14, T-22-55).

Every test builds a scratch Custom/ under tmp_path and never starts git. The rule these tests hold: anything that cannot
be read in full counts as a possible user of every file, so no file is deleted, overwritten or committed away on a guess.
"""

import builtins
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from customfixtures import atomic_lib, atomic_part
from installfixtures import vendor_footprint

from kicad_lib_manager import kicad_files
from kicad_lib_manager.catalog import manifest
from kicad_lib_manager.importer import usage
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.usage import FileUsers, LinkScan, PartRef
from kicad_lib_manager.models import Issue

SHARED = "Atomic_Footprints"
MODEL_PATH = "${CUSTOM_3DMODEL_DIR}/SOIC-8.step"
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


def _part(name: str, footprint: str = "SOIC-8", **kwargs):
    replace = {**kwargs.pop("replace", {}), "Footprint": f"{SHARED}:{footprint}"}
    return atomic_part(name, replace=replace, **kwargs)


def _library(layout: RepoLayout, stem: str, *parts) -> Path:
    path = layout.symbols_dir / f"{stem}.kicad_sym"
    path.write_bytes(atomic_lib(tuple(parts)))
    return path


def _footprint(layout: RepoLayout, name: str, *models: str) -> Path:
    path = layout.footprints_dir / f"{SHARED}.pretty" / f"{name}.kicad_mod"
    path.write_bytes(vendor_footprint(name, models=tuple(models)))
    return path


def _model(layout: RepoLayout, name: str = "SOIC-8.step") -> Path:
    path = layout.models_dir / name
    path.write_bytes(b"ISO-10303-21;\n")
    return path


# -- symbols_linking ---------------------------------------------------------------------------------------


def test_symbols_linking_finds_own_and_inherited_links_and_ignores_letter_case(layout):
    _library(
        layout,
        "Atomic_Amplifier",
        _part("LM358N"),
        atomic_part("LM358N-CHILD", drop=("Footprint",), extends="LM358N"),
        _part("OTHER", "SOT-23"),
    )
    _library(layout, "Atomic_Regulator", _part("LM324N", replace={"Footprint": "atomic_footprints:soic-8"}))

    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")

    assert scan == LinkScan(
        (
            PartRef("Atomic_Amplifier", "LM358N"),
            PartRef("Atomic_Amplifier", "LM358N-CHILD"),
            PartRef("Atomic_Regulator", "LM324N"),
        ),
        (),
    )
    assert usage.symbols_linking(layout, f"{SHARED}:NOT-THERE") == LinkScan()


def test_symbols_linking_leaves_out_skip_and_reads_overrides_instead_of_the_disk(layout):
    path = _library(layout, "Atomic_Amplifier", _part("LM358N"), _part("LM324N"))

    only_other = usage.symbols_linking(layout, f"{SHARED}:SOIC-8", skip=("Atomic_Amplifier", "LM358N"))
    assert [ref.part for ref in only_other.found] == ["LM324N"]

    nobody = usage.symbols_linking(layout, f"{SHARED}:SOIC-8", overrides={path: atomic_lib((_part("LM324N", "SOT-23"),))})
    assert nobody.found == ()
    gone = usage.symbols_linking(layout, f"{SHARED}:SOIC-8", overrides={path: None})
    assert gone == LinkScan()
    added = layout.symbols_dir / "Atomic_New.kicad_sym"
    new = usage.symbols_linking(layout, f"{SHARED}:SOIC-8", overrides={added: atomic_lib((_part("NEW-1"),))})
    assert {ref.part for ref in new.found} == {"LM358N", "LM324N", "NEW-1"}
    assert not added.exists()  # nothing was written


def test_a_symbol_library_in_the_folder_that_is_a_folder_itself_is_not_a_library(layout):
    (layout.symbols_dir / "Atomic_Folder.kicad_sym").mkdir()
    _library(layout, "Atomic_Amplifier", _part("LM358N"))

    assert usage.symbols_linking(layout, f"{SHARED}:SOIC-8").unread == ()


def test_a_missing_folder_has_no_users_and_no_unread_entry(tmp_path):
    layout = RepoLayout.for_repo(tmp_path / "empty")

    assert usage.symbols_linking(layout, f"{SHARED}:SOIC-8") == LinkScan()
    assert usage.footprints_linking_model(layout, "SOIC-8.step") == LinkScan()


def test_symbols_linking_names_every_library_it_could_not_read_also_one_that_does_not_mention_the_link(layout, monkeypatch):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    (layout.symbols_dir / "Atomic_Damaged.kicad_sym").write_bytes(BROKEN_LIBRARY)
    big = _library(layout, "Atomic_Big", _part("BIG-1", "SOT-23"))
    monkeypatch.setattr(usage, "MAX_KICAD_TEXT_BYTES", big.stat().st_size - 1)
    (layout.symbols_dir / "Atomic_Damaged.kicad_sym").write_bytes(BROKEN_LIBRARY)

    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")

    assert scan.unread == ("Atomic_Amplifier", "Atomic_Big", "Atomic_Damaged")  # the first is over the lowered cap too
    assert scan.found == ()


def test_symbols_linking_node_cap_and_unreadable_file(layout, monkeypatch):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    _library(layout, "Atomic_Locked", _part("LOCKED-1", "SOT-23"))
    monkeypatch.setattr(usage, "MAX_KICAD_TEXT_NODES", 10)
    assert usage.symbols_linking(layout, f"{SHARED}:SOIC-8").unread == ("Atomic_Amplifier", "Atomic_Locked")
    monkeypatch.undo()
    usage._cache.clear()

    real_open = builtins.open

    def refuse(path, *args, **kwargs):
        if str(path).endswith("Atomic_Locked.kicad_sym"):
            raise PermissionError(13, "Permission denied")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", refuse)
    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")
    assert scan.unread == ("Atomic_Locked",)
    assert [ref.part for ref in scan.found] == ["LM358N"]


def _refuse_listing(monkeypatch, folder: Path) -> None:
    real = os.scandir

    def scandir(path="."):
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(folder)):
            raise PermissionError(13, "Permission denied")
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)


def test_a_symbols_folder_that_cannot_be_listed_is_one_unread_entry(layout, monkeypatch):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    _refuse_listing(monkeypatch, layout.symbols_dir)

    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")

    assert scan == LinkScan((), ("the Symbols folder",))


# -- footprints_linking_model --------------------------------------------------------------------------------


def test_footprints_linking_model_compares_without_letter_case_and_names_unreadable_files(layout):
    _footprint(layout, "SOIC-8", MODEL_PATH)
    _footprint(layout, "SOIC-8-UPPER", "${custom_3dmodel_dir}/soic-8.STEP")
    _footprint(layout, "OTHER", "${CUSTOM_3DMODEL_DIR}/OTHER.step")
    _footprint(layout, "NO-MODEL")
    (layout.footprints_dir / f"{SHARED}.pretty" / "BROKEN.kicad_mod").write_bytes(b"(footprint")

    scan = usage.footprints_linking_model(layout, "SOIC-8.step")

    assert scan.found == (PartRef(SHARED, "SOIC-8"), PartRef(SHARED, "SOIC-8-UPPER"))
    assert scan.unread == ("the footprint BROKEN",)


def test_a_footprint_folder_that_cannot_be_listed_is_one_unread_entry(layout, monkeypatch):
    _footprint(layout, "SOIC-8", MODEL_PATH)
    _refuse_listing(monkeypatch, layout.footprints_dir / f"{SHARED}.pretty")

    scan = usage.footprints_linking_model(layout, "SOIC-8.step")

    assert scan == LinkScan((), (f"the footprint library {SHARED}",))


# -- users_after ------------------------------------------------------------------------------------------


def test_users_after_for_a_deleted_footprint_an_overwritten_library_and_a_shared_model(layout):
    library = _library(layout, "Atomic_Amplifier", _part("LM358N"), _part("LM324N"))
    footprint = _footprint(layout, "SOIC-8", MODEL_PATH)
    other = _footprint(layout, "SOT-23", MODEL_PATH)
    model = _model(layout)
    _library(layout, "Atomic_Regulator", _part("MCP1", "SOT-23"))

    now = usage.users_after(layout, [footprint, other, model], None)

    assert now[footprint] == FileUsers(("LM358N", "LM324N"), ())
    assert now[other] == FileUsers(("MCP1",), ())
    assert now[model] == FileUsers(("LM358N", "LM324N", "MCP1"), ())

    # the library is rewritten without LM324N and the regulator library is deleted: one user is left of the footprint
    after = usage.users_after(
        layout,
        [footprint, other, model],
        {library: atomic_lib((_part("LM358N"),)), layout.symbols_dir / "Atomic_Regulator.kicad_sym": None},
    )
    assert after[footprint].parts == ("LM358N",)
    assert after[other] == FileUsers()
    assert after[other].in_use is False
    assert after[model].parts == ("LM358N", "the footprint SOT-23")  # a footprint no part links still uses its model

    # the footprint is deleted as well: the model has no user left
    gone = usage.users_after(layout, [model], {library: None, footprint: None, other: None})
    assert gone[model] == FileUsers()


def test_the_part_being_replaced_is_no_user_and_its_only_footprint_is_no_user_of_the_model(layout):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    footprint = _footprint(layout, "SOIC-8", MODEL_PATH)
    model = _model(layout)

    result = usage.users_after(layout, [footprint, model], None, skip=("Atomic_Amplifier", "LM358N"))

    assert result[footprint] == FileUsers()
    assert result[model] == FileUsers()


def test_a_footprint_without_parts_is_a_user_of_its_model(layout):
    _footprint(layout, "LONELY", MODEL_PATH)
    model = _model(layout)

    result = usage.users_after(layout, [model], None)

    assert result[model] == FileUsers(("the footprint LONELY",), ())
    assert result[model].in_use


def test_two_parts_of_one_name_in_two_libraries_are_both_named(layout):
    _library(layout, "Atomic_A", _part("LM358N"))
    _library(layout, "Atomic_B", _part("LM358N"))
    footprint = _footprint(layout, "SOIC-8")

    result = usage.users_after(layout, [footprint], None)

    assert result[footprint].parts == ("LM358N (Atomic_A)", "LM358N (Atomic_B)")


def test_a_path_that_is_neither_a_footprint_nor_a_model_has_no_users(layout):
    _library(layout, "Atomic_A", _part("LM358N"))
    readme = layout.custom_dir / "README.md"
    outside = layout.repo_root / "x.step"
    hostile = layout.models_dir.parent / "3DModels-other" / "SOIC-8.step"

    result = usage.users_after(layout, [readme, outside, hostile], None)

    assert set(result.values()) == {FileUsers()}


def _only_user_unreadable(layout: RepoLayout, case: str, monkeypatch) -> tuple[Path, Path]:
    """A scratch Custom/ whose only user of SOIC-8 and of its 3D model cannot be read, in the way case says."""
    footprint = _footprint(layout, "SOIC-8", MODEL_PATH)
    model = _model(layout)
    if case == "only-footprint-damaged":
        footprint.write_bytes(b"(footprint")
        return footprint, model
    library = _library(layout, "Atomic_Amplifier", _part("LM358N"))
    if case == "bytes":
        monkeypatch.setattr(usage, "MAX_KICAD_TEXT_BYTES", library.stat().st_size - 1)
    elif case == "nodes":
        monkeypatch.setattr(usage, "MAX_KICAD_TEXT_NODES", 10)
    elif case == "damaged":
        library.write_bytes(BROKEN_LIBRARY)
    elif case == "folder":
        _refuse_listing(monkeypatch, layout.symbols_dir)
    return footprint, model


@pytest.mark.parametrize("case", ["bytes", "nodes", "damaged", "folder"])
def test_the_only_user_cannot_be_read(layout, monkeypatch, case):
    footprint, model = _only_user_unreadable(layout, case, monkeypatch)

    result = usage.users_after(layout, [footprint, model], None)

    for path in (footprint, model):
        assert result[path].in_use, case
        assert result[path].unread, case
    assert result[footprint].parts == ()  # no readable part links the footprint; the model is used by it
    # the model is used by the footprint, unless the footprint itself is over the lowered node cap (then it is unread)
    assert result[model].parts in (("the footprint SOIC-8",), ())


def test_the_only_footprint_that_links_a_model_is_damaged(layout, monkeypatch):
    footprint, model = _only_user_unreadable(layout, "only-footprint-damaged", monkeypatch)

    result = usage.users_after(layout, [model], None)

    assert result[model] == FileUsers((), ("the footprint SOIC-8",))
    assert result[model].in_use


def test_users_after_reports_every_unread_entry_for_every_file_asked_about(layout):
    (layout.symbols_dir / "Atomic_Damaged.kicad_sym").write_bytes(BROKEN_LIBRARY)
    (layout.symbols_dir / "Atomic_Damaged_Too.kicad_sym").write_bytes(BROKEN_LIBRARY)
    footprint = _footprint(layout, "SOIC-8")
    model = _model(layout)
    (layout.footprints_dir / f"{SHARED}.pretty" / "BROKEN.kicad_mod").write_bytes(b"(footprint")

    result = usage.users_after(layout, [footprint, model], None)

    assert result[footprint].unread == ("Atomic_Damaged", "Atomic_Damaged_Too")
    assert result[model].unread == ("Atomic_Damaged", "Atomic_Damaged_Too", "the footprint BROKEN")


# -- caching, names and sentences ----------------------------------------------------------------------------


def test_a_file_is_parsed_once_as_long_as_its_bytes_stay_the_same(layout, monkeypatch):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    calls = []
    real = kicad_files.parse_bytes

    def counting(data, name, **kwargs):
        calls.append(name)
        return real(data, name, **kwargs)

    monkeypatch.setattr(kicad_files, "parse_bytes", counting)

    first = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")
    second = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")
    assert first == second
    assert len(calls) == 1

    _library(layout, "Atomic_Amplifier", _part("LM358N"), _part("LM324N"))  # other bytes: parsed again
    assert len(usage.symbols_linking(layout, f"{SHARED}:SOIC-8").found) == 2
    assert len(calls) == 2


def test_the_cache_is_bounded(layout, monkeypatch):
    monkeypatch.setattr(usage, "_CACHE_SIZE", 3)
    for number in range(8):
        _library(layout, f"Atomic_L{number}", _part(f"P{number}"))

    usage.symbols_linking(layout, f"{SHARED}:SOIC-8")

    assert len(usage._cache) <= 3


def test_names_with_control_characters_are_cleaned(layout):
    _library(layout, "Atomic_A", _part("LM358N\nEVIL"))
    footprint = _footprint(layout, "SOIC-8")

    result = usage.users_after(layout, [footprint], None)

    assert "\n" not in result[footprint].parts[0]


def test_the_refusal_texts():
    one = FileUsers(("LM358N",), ())
    two = FileUsers(("LM358N", "LM324N"), ())
    three = FileUsers(("A", "B", "C"), ())
    four = FileUsers(("A", "B", "C", "D"), ())
    library = FileUsers((), ("Atomic_Regulator_Linear",))
    folder = FileUsers((), ("the Symbols folder", "Atomic_Broken"))

    assert usage.still_used_text("SOIC-8.kicad_mod", one) == "SOIC-8.kicad_mod was deleted, but LM358N still uses it."
    assert usage.still_used_text("SOIC-8.kicad_mod", two) == "SOIC-8.kicad_mod was deleted, but LM358N and LM324N still use it."
    assert usage.still_used_text("x.step", three) == "x.step was deleted, but A, B and C still use it."
    assert usage.still_used_text("x.step", four) == "x.step was deleted, but A, B, C and 1 more still use it."
    assert usage.still_used_text("SOIC-8.kicad_mod", library) == (
        "SOIC-8.kicad_mod was deleted, but Atomic_Regulator_Linear could not be read, so a part in it may still use it. "
        "Repair Atomic_Regulator_Linear or untick this row."
    )
    assert usage.still_used_text("SOIC-8.kicad_mod", folder).startswith(
        "SOIC-8.kicad_mod was deleted, but the Symbols folder and Atomic_Broken could not be read, so a part in them may still use it."
    )

    assert usage.now_used_text("SOIC-8.kicad_mod", one) == (
        "Another part now uses SOIC-8.kicad_mod. Nothing was changed. Rescan the libraries, then try again."
    )
    assert usage.now_used_text("SOIC-8.kicad_mod", library) == (
        "Atomic_Regulator_Linear could not be read, so SOIC-8.kicad_mod may still be in use. "
        "Nothing was changed. Rescan the libraries, then try again."
    )
    assert FileUsers().in_use is False
    assert FileUsers(("x",), ()).in_use and FileUsers((), ("y",)).in_use


# -- libraries and footprints in subfolders of Custom (a scan of the collection lists them) --------------------------


def _nested_library(layout: RepoLayout, rel: str, *parts) -> Path:
    path = layout.custom_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(atomic_lib(tuple(parts)))
    return path


def _nested_footprint(layout: RepoLayout, rel: str, name: str, *models: str) -> Path:
    path = layout.custom_dir / rel / f"{name}.kicad_mod"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(vendor_footprint(name, models=tuple(models)))
    return path


def _link_folder(link: Path, target: Path) -> bool:
    """Make link a link (a junction on Windows, which needs no privilege) to the folder target; False when the platform refuses."""
    try:
        if sys.platform == "win32":
            run = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False)
            return run.returncode == 0
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return False


@pytest.mark.parametrize("rel", ["Symbols/old/Atomic_Old.kicad_sym", "Other/deep/er/Atomic_Elsewhere.kicad_sym"])
def test_a_nested_symbol_library_that_links_the_footprint_is_a_user(layout, rel):
    _nested_library(layout, rel, _part("LM358N"))
    footprint = _footprint(layout, "SOIC-8")

    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")
    result = usage.users_after(layout, [footprint], None)

    assert scan.found == (PartRef(Path(rel).stem, "LM358N"),)
    assert result[footprint] == FileUsers(("LM358N",), ())
    assert result[footprint].in_use


@pytest.mark.parametrize("pretty", ["Footprints/old/Atomic_Footprints.pretty", "Other/Mine.pretty"])
def test_a_nested_pretty_footprint_that_names_the_model_is_a_user(layout, pretty):
    _nested_footprint(layout, pretty, "LONELY", MODEL_PATH)
    model = _model(layout)

    scan = usage.footprints_linking_model(layout, "SOIC-8.step")
    result = usage.users_after(layout, [model], None)

    assert scan.found == (PartRef(Path(pretty).stem, "LONELY"),)
    assert result[model] == FileUsers(("the footprint LONELY",), ())


def test_a_part_in_a_nested_library_that_links_a_nested_footprint_that_names_the_model_is_named(layout):
    _nested_footprint(layout, "Other/Mine.pretty", "SOIC-8", MODEL_PATH)
    _nested_library(
        layout, "Symbols/old/Atomic_Old.kicad_sym", atomic_part("OLD-1", replace={"Footprint": "Mine:SOIC-8"})
    )
    model = _model(layout)

    assert usage.users_after(layout, [model], None)[model] == FileUsers(("OLD-1",), ())


def test_a_nested_footprint_file_is_found_by_its_link_and_a_loose_kicad_mod_outside_a_pretty_folder_is_not_read(layout):
    nested = _nested_footprint(layout, "Footprints/old/Atomic_Footprints.pretty", "SOIC-8")
    loose = layout.custom_dir / "Other" / "stray.kicad_mod"
    loose.parent.mkdir()
    loose.write_bytes(b"(footprint")
    _library(layout, "Atomic_A", _part("LM358N"))

    result = usage.users_after(layout, [nested], None)

    assert result[nested] == FileUsers(("LM358N",), ())
    assert usage.footprints_linking_model(layout, "SOIC-8.step").unread == ()


def test_a_nested_folder_that_cannot_be_listed_is_one_unread_entry(layout, monkeypatch):
    nested = _nested_library(layout, "Symbols/old/Atomic_Old.kicad_sym", _part("OLD-1", "SOT-23"))
    _nested_library(layout, "Other/Atomic_Other.kicad_sym", _part("OTHER-1", "SOT-23"))
    footprint = _footprint(layout, "SOIC-8")
    _refuse_listing(monkeypatch, nested.parent)

    result = usage.users_after(layout, [footprint], None)

    assert result[footprint] == FileUsers((), ("the folder Symbols/old",))
    assert result[footprint].in_use


def test_a_nested_pretty_folder_that_cannot_be_listed_is_unread_and_named_by_its_path(layout, monkeypatch):
    _nested_footprint(layout, "Other/Mine.pretty", "X", MODEL_PATH)
    model = _model(layout)
    _refuse_listing(monkeypatch, layout.custom_dir / "Other" / "Mine.pretty")

    assert usage.users_after(layout, [model], None)[model] == FileUsers((), ("the folder Other/Mine.pretty",))


def test_a_nested_library_with_the_stem_and_part_of_the_skip_is_still_a_user(layout):
    direct = _library(layout, "Atomic_Amplifier", _part("LM358N"))
    nested = _nested_library(layout, "Symbols/old/Atomic_Amplifier.kicad_sym", _part("LM358N"))
    footprint = _footprint(layout, "SOIC-8")

    by_stem = usage.users_after(layout, [footprint], None, skip=("Atomic_Amplifier", "LM358N"))
    assert by_stem[footprint].parts == ("LM358N",)  # the direct one is the skip, the nested one is a user
    assert usage.symbols_linking(layout, f"{SHARED}:SOIC-8", skip=("Atomic_Amplifier", "LM358N")).found == (
        PartRef("Symbols/old/Atomic_Amplifier.kicad_sym", "LM358N"),
    )

    by_path = usage.symbols_linking(layout, f"{SHARED}:SOIC-8", skip=("Symbols/old/Atomic_Amplifier.kicad_sym", "LM358N"))
    assert by_path.found == (PartRef("Symbols/Atomic_Amplifier.kicad_sym", "LM358N"),)

    only_nested = usage.users_after(layout, [footprint], {direct: None}, skip=("Atomic_Amplifier", "LM358N"))
    assert only_nested[footprint].parts == ("LM358N",)  # a stem is the direct file only: it never skips the nested one
    assert nested.exists()


def test_two_libraries_with_one_stem_are_named_by_their_paths(layout):
    _library(layout, "Atomic_Amplifier", _part("LM358N"))
    _nested_library(layout, "Symbols/old/Atomic_Amplifier.kicad_sym", _part("LM324N"))
    (layout.symbols_dir / "old" / "Atomic_Amplifier.kicad_sym").write_bytes(BROKEN_LIBRARY)

    scan = usage.symbols_linking(layout, f"{SHARED}:SOIC-8")

    assert scan.found == (PartRef("Symbols/Atomic_Amplifier.kicad_sym", "LM358N"),)
    assert scan.unread == ("Symbols/old/Atomic_Amplifier.kicad_sym",)


def test_overrides_apply_to_nested_paths(layout):
    nested = _nested_library(layout, "Other/Atomic_Other.kicad_sym", _part("OTHER-1"))
    footprint = _footprint(layout, "SOIC-8")

    gone = usage.users_after(layout, [footprint], {nested: None})
    moved = usage.users_after(layout, [footprint], {nested: atomic_lib((_part("OTHER-1", "SOT-23"),))})
    added = layout.custom_dir / "Elsewhere" / "Atomic_New.kicad_sym"
    new = usage.users_after(layout, [footprint], {added: atomic_lib((_part("NEW-1"),))})
    damaged = usage.users_after(layout, [footprint], {nested: BROKEN_LIBRARY})

    assert gone[footprint] == FileUsers()
    assert moved[footprint] == FileUsers()
    assert set(new[footprint].parts) == {"OTHER-1", "NEW-1"}
    assert damaged[footprint] == FileUsers((), ("Atomic_Other",))
    assert not added.exists()


def test_a_nested_footprint_override_changes_what_names_the_model(layout):
    nested = _nested_footprint(layout, "Other/Mine.pretty", "X", MODEL_PATH)
    model = _model(layout)

    assert usage.users_after(layout, [model], {nested: None})[model] == FileUsers()
    assert usage.users_after(layout, [model], {nested: b"(footprint"})[model].unread == ("the footprint X",)


def test_the_git_folder_is_left_out_like_the_scan_leaves_it_out(layout):
    git = layout.custom_dir / ".git" / "modules"
    git.mkdir(parents=True)
    (git / "stray.kicad_sym").write_bytes(BROKEN_LIBRARY)
    _library(layout, "Atomic_A", _part("LM358N"))

    assert usage.symbols_linking(layout, f"{SHARED}:SOIC-8") == LinkScan((PartRef("Atomic_A", "LM358N"),), ())


def test_a_folder_that_is_a_link_is_never_followed_and_counts_as_unread(layout, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Atomic_Out.kicad_sym").write_bytes(atomic_lib((_part("OUT-1"),)))
    linked = layout.symbols_dir / "linked"
    if not _link_folder(linked, outside):
        pytest.skip("this OS refuses to make a link here")
    footprint = _footprint(layout, "SOIC-8")

    result = usage.users_after(layout, [footprint], None)

    assert result[footprint] == FileUsers((), ("the folder Symbols/linked",))  # not followed, so OUT-1 is not named; the doubt is
    assert result[footprint].in_use


def test_a_folder_reached_twice_ends_the_walk_and_counts_as_unread(layout, monkeypatch):
    _nested_library(layout, "Symbols/old/Atomic_Old.kicad_sym", _part("OLD-1", "SOT-23"))
    _nested_library(layout, "Other/Atomic_Other.kicad_sym", _part("OTHER-1", "SOT-23"))
    footprint = _footprint(layout, "SOIC-8")
    real = usage._folder_id
    monkeypatch.setattr(
        usage, "_folder_id", lambda folder: (1, 1) if folder.name in ("old", "Other") else real(folder)
    )

    result = usage.users_after(layout, [footprint], None)

    assert result[footprint].in_use
    assert len(result[footprint].unread) == 1 and result[footprint].unread[0].startswith("the folder ")


def test_holds_links_names_the_paths_the_index_reads():
    assert usage.holds_links("Symbols/Atomic_A.kicad_sym")
    assert usage.holds_links("Other/x/Y.KICAD_SYM")
    assert usage.holds_links("Footprints/Atomic_Footprints.pretty/X.kicad_mod")
    assert usage.holds_links("Other/Mine.pretty/X.kicad_mod")
    assert not usage.holds_links("Other/stray.kicad_mod")
    assert not usage.holds_links("3DModels/X.step")
    assert not usage.holds_links("README.md")


# -- every way a footprint can name a 3D model of Custom: doubt keeps the file (22-REVIEW WR-03) -------------------


def _is_user(layout, path_text: str, model: str = "PART1.step") -> bool:
    _library(layout, "Atomic_B", _part("B-1", "B"))
    _footprint(layout, "B", path_text)
    target = layout.models_dir / model
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"ISO-10303-21;\n")
    found = usage.users_after(layout, [target], None)[target]
    assert found.unread == ()
    assert (found.parts == ("B-1",)) == found.in_use
    assert bool(usage.footprints_linking_model(layout, model).found) == found.in_use
    return found.in_use


@pytest.mark.parametrize(
    "path_text",
    [
        "${CUSTOM_3DMODEL_DIR}/PART1.step",
        "$(CUSTOM_3DMODEL_DIR)/PART1.step",
        "%CUSTOM_3DMODEL_DIR%/PART1.step",
        "$CUSTOM_3DMODEL_DIR/PART1.step",
        "${CUSTOM_3DMODEL_DIR}/./PART1.step",
        "${CUSTOM_3DMODEL_DIR}//PART1.step",
        "${CUSTOM_3DMODEL_DIR}\\PART1.step",
        "${CUSTOM_3DMODEL_DIR}/sub/../PART1.step",
        "${CUSTOM_3DMODEL_DIR}/../3DModels/PART1.step",
        "${CUSTOM_3DMODEL_DIR}/../../Custom/3DModels/PART1.step",
        "${custom_3dmodel_dir}/part1.STEP",
        " ${CUSTOM_3DMODEL_DIR}/PART1.step ",
        "${CUSTOM_3DMODEL_DIR}/PART1.step.",  # Windows drops the dot at the end of a name
        "${CUSTOM_3DMODEL_DIR}/${PART}.step",  # a variable in the name can be any name
        "${KICAD_LIB_GITHUB}/Custom/3DModels/PART1.step",
        "$(KICAD_LIB_GITHUB)/Custom/./3DModels/PART1.step",
        "${KICAD_LIB_GITHUB}/../somewhere/Custom/3DModels/PART1.step",
        "${MY_MODELS}/PART1.step",
        "${MY_MODELS}/deep/er/PART1.step",
        "${KICAD_LIBRARY_OF_MINE}/PART1.step",
        "${KIPRJMOD}/../Custom/3DModels/PART1.step",
        "${KICAD9_3DMODEL_DIR}/../../mine/PART1.step",  # climbs out of KiCad's folder
        "${WE_3DMODEL_DIR}/../../../Custom/3DModels/PART1.step",
        "D:/old computer/Custom/3DModels/PART1.step",
        "D:\\somewhere\\PART1.step",
        "//server/share/PART1.step",
        "/opt/models/PART1.step",
        "PART1.step",
        "./PART1.step",
        "../3DModels/PART1.step",
        ":MYALIAS:PART1.step",  # the search path names of older KiCad versions
        "MYALIAS:PART1.step",
    ],
)
def test_a_model_path_that_may_name_the_file_counts_as_a_user(layout, path_text):
    assert _is_user(layout, path_text)


@pytest.mark.parametrize(
    "path_text",
    [
        "${CUSTOM_3DMODEL_DIR}/PART10.step",
        "${CUSTOM_3DMODEL_DIR}/sub/PART1.step",
        "${CUSTOM_3DMODEL_DIR}/../Other/PART1.step",
        "${CUSTOM_3DMODEL_DIR}/${PART}.wrl",
        "${KICAD_LIB_GITHUB}/ThirdParty/acme/3dmodels/PART1.step",
        "${MY_MODELS}/PART1.wrl",
        "${KICAD9_3DMODEL_DIR}/Package_SO.3dshapes/PART1.step",
        "$(KICAD6_3DMODEL_DIR)/3dmodels/PART1.step",
        "${KISYS3DMOD}/PART1.step",
        "${KICAD10_3RD_PARTY}/3dmodels/com_acme/PART1.step",
        "${WE_3DMODEL_DIR}/PART1.step",
        "kicad-embed://PART1.step",
        "D:/old computer/PART1.step/other.step",
        "",
    ],
)
def test_a_model_path_that_names_another_file_is_no_user(layout, path_text):
    assert not _is_user(layout, path_text)


def test_a_model_in_a_subfolder_is_compared_with_its_folder_and_by_its_name_when_in_doubt(layout):
    assert _is_user(layout, "$(CUSTOM_3DMODEL_DIR)/Sub/./PART1.step", "sub/PART1.step")
    assert _is_user(layout, "${MY_SUB}/PART1.step", "sub/PART1.step")
    assert not _is_user(layout, "${CUSTOM_3DMODEL_DIR}/PART1.step", "sub/PART1.step")


def test_the_variables_of_the_installed_catalog_libraries_are_not_the_users(layout):
    entry = {
        "id": "acme", "url": "https://github.com/acme/lib.git", "branch": "main", "commit": "a" * 40,
        "installed": "2026-12-01", "vars": {"ACME_3DMODEL_DIR": "models"},
    }
    assert _is_user(layout, "${ACME_3DMODEL_DIR}/PART1.step")  # nothing is known about this variable
    record = layout.repo_root / "catalog.json"
    record.write_text(json.dumps({"format": 1, "libraries": [entry]}), encoding="utf-8")
    assert not isinstance(manifest.load(layout.repo_root), Issue), manifest.load(layout.repo_root)
    assert not _is_user(layout, "${ACME_3DMODEL_DIR}/PART1.step")
    record.write_text("{", encoding="utf-8")  # a record that cannot be read proves nothing
    assert _is_user(layout, "${ACME_3DMODEL_DIR}/PART1.step")


def test_the_link_text_of_a_model_path_is_never_looked_up_on_the_disk(layout, monkeypatch):
    """A path from a footprint file can name a share on the network: it is compared as text only."""
    asked = []
    for name in ("stat", "lstat", "listdir", "scandir"):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda path=".", *a, _real=real, **k: (asked.append(str(path)), _real(path, *a, **k))[1])
    assert _is_user(layout, "//server/share/PART1.step")
    assert not [path for path in asked if "server" in path]
