"""Replace Part below the window, without git (Phase 22, plan 09, PART-01; D-09 to D-11, T-22-20, T-22-22, T-22-61).

Every test builds a scratch Custom/ under tmp_path, installs one part through the importer's own planner and applier,
and then plans a corrected package for the same part. Git is replaced by a stand-in that answers "not a repository".
What these tests hold: for every combination of old and new footprint and 3D model the plan says exactly what is
written, kept and removed; a file another part uses is never changed (the new one is written beside it); a file
is deleted or overwritten in place only when no part uses it, asked again right before the first write; any failure
puts every file back, byte for byte; a plain import works as it did.
"""

import dataclasses
import os
from contextlib import ExitStack
from pathlib import Path

import pytest
from collectionfixtures import recording_git
from customfixtures import digest_tree
from installfixtures import ATOMIC_PROPS, extends_pair, target_lib, vendor_footprint, vendor_symbol_lib
from zipfixtures import STEP_BYTES, footprint_library_for, make_zip, write_custom_layout

from kicad_lib_manager import fsutil, kicad_files
from kicad_lib_manager.importer import applier, usage
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.commit_plan import build_commit_plan, default_message
from kicad_lib_manager.importer.delete_part import base_of_text
from kicad_lib_manager.importer.detect import detect_candidate
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.package import open_package
from kicad_lib_manager.importer.plan import InstallOptions, KeptFile, Resolution, ToolContext
from kicad_lib_manager.importer.planner import build_plan
from kicad_lib_manager.importer.replace import Difference, ReplaceInfo, ReplacePlan, build_replace_plan
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.sexpr import apply_edits

REPO_ROOT = Path(__file__).resolve().parent.parent
LIB = "Atomic_Analog"
SHARED = footprint_library_for(LIB)
V6 = 20211014
PART = "PART"
DESCRIBED = {"Description": ATOMIC_PROPS["Description"]}
NEW_STEP = STEP_BYTES.replace(b"test", b"newer")
OTHER_STEP = STEP_BYTES.replace(b"test", b"other")
LINK = f"{SHARED}:FP"


@pytest.fixture(autouse=True)
def _fresh_cache():
    usage._cache.clear()
    yield
    usage._cache.clear()


def no_git():
    """A git that says Custom is not a repository: the installed part counts as not committed."""
    git, _ = recording_git({"rev-parse": (128, "")})
    return git


class Scene:
    """A scratch Custom/ with the target library Atomic_Analog, and the packages opened for it."""

    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        write_custom_layout(tmp_path, [LIB], [SHARED])
        self.layout = RepoLayout.for_repo(tmp_path)
        self.library = self.layout.symbols_dir / f"{LIB}.kicad_sym"
        self.library.write_bytes(target_lib(V6, ("EXISTING_A",)))
        self.pretty = self.layout.footprints_dir / f"{SHARED}.pretty"
        self.models = self.layout.models_dir
        self._stack = ExitStack()
        self._count = 0

    def close(self) -> None:
        self._stack.close()

    # -- packages --------------------------------------------------------------------------------------------

    def members_candidate(self, members):
        self._count += 1
        folder = self.tmp / f"src{self._count}"
        folder.mkdir()
        package = self._stack.enter_context(open_package(make_zip(folder / f"pkg{self._count}.zip", members), REPO_ROOT))
        candidate, _ = detect_candidate(package)
        assert candidate is not None
        return candidate

    def candidate(self, *, units=1, fp="FP", pads=("1", "2"), model=STEP_BYTES, mpn=None, symbol=PART, props=None, **symbol_args):
        fields = {**DESCRIBED, **({"MPN": mpn} if mpn else {}), **(props or {})}
        members = [
            ("part.kicad_sym", vendor_symbol_lib(symbol, props=fields, units=units, **symbol_args)),
            (f"{fp}.kicad_mod", vendor_footprint(fp, pads=pads)),
        ]
        if model is not None:
            members.append(("part.step", model))
        return self.members_candidate(members)

    # -- the installed state -----------------------------------------------------------------------------------

    def install(self, mpn_now=None, **kwargs):
        """Install a package for PART into Atomic_Analog the way an import does.

        mpn_now names the MPN the installed part holds afterwards: the files keep the names of the MPN they were
        installed under (a replace refuses a package with another MPN, plan 22-11), the part's own fields are
        corrected by hand, as the owner does in KiCad.
        """
        plan = build_plan(self.candidate(**kwargs), InstallOptions(library=LIB), self.layout, ToolContext())
        assert not plan.blocked, plan.issues
        assert apply_plan(plan, backup_root=self.tmp / "bk0").ok
        if mpn_now is not None:
            self.set_fields(MPN=mpn_now, Value=mpn_now)
        return plan

    def set_fields(self, name=PART, **values):
        """Set the value of fields the installed part already has, the way a hand edit in KiCad does."""
        loaded = kicad_files.parse_bytes(self.library.read_bytes(), self.library.name)
        node = kicad_files.find_symbol(loaded.root, name).node
        edits = [kicad_files.set_property_edit(kicad_files.find_property(node, key), value) for key, value in values.items()]
        self.library.write_bytes(fsutil.encode_source(apply_edits(loaded.source.text, edits), loaded.source.bom))

    def clone(self, name, *, library=LIB, footprint=None, source=PART, source_library=LIB):
        """Add a part to a library as a copy of an installed one (it shares the footprint unless footprint says another)."""
        origin = self.layout.symbols_dir / f"{source_library}.kicad_sym"
        loaded = kicad_files.parse_bytes(origin.read_bytes(), origin.name)
        block = kicad_files.block_text(loaded.source.text, kicad_files.find_symbol(loaded.root, source).node)
        block = block.replace(f'"{source}', f'"{name}')
        if footprint is not None:
            block = block.replace(LINK, f"{SHARED}:{footprint}")
        path = self.layout.symbols_dir / f"{library}.kicad_sym"
        if not path.exists():
            path.write_bytes(target_lib(V6, ()))
        target = kicad_files.parse_bytes(path.read_bytes(), path.name)
        text = target.source.text
        cut = text.rstrip().rfind(")")
        eol = target.source.eol
        text = text[:cut] + "  " + block.replace("\r\n", "\n").replace("\n", eol) + eol + text[cut:]
        path.write_bytes(fsutil.encode_source(text, target.source.bom))
        return path

    def put_footprint(self, name, *models, pads=("1", "2")):
        path = self.pretty / f"{name}.kicad_mod"
        path.write_bytes(vendor_footprint(name, pads=pads, models=tuple(f"${{CUSTOM_3DMODEL_DIR}}/{m}" for m in models)))
        return path

    def put_model(self, name, data=STEP_BYTES):
        path = self.models / name
        path.write_bytes(data)
        return path

    # -- the replace ---------------------------------------------------------------------------------------------

    def replace(self, git=None, options=None, keep=None, **kwargs) -> ReplacePlan:
        candidate = self.candidate(**kwargs)
        return build_replace_plan(
            candidate, options or InstallOptions(library=LIB), self.layout, ToolContext(), git=git or no_git(), keep=keep
        )

    def fields(self, name=PART) -> dict[str, str]:
        """The fields of an installed part as the library on disk holds them (own fields only)."""
        loaded = kicad_files.parse_bytes(self.library.read_bytes(), self.library.name)
        return {p.name: p.value for p in kicad_files.list_properties(kicad_files.find_symbol(loaded.root, name).node)}

    def apply(self, rp: ReplacePlan, name="bk"):
        return apply_plan(rp.plan, backup_root=self.tmp / name)

    def snapshot(self):
        return digest_tree(self.layout.custom_dir)

    def part_block(self, name=PART, library=LIB) -> str:
        path = self.layout.symbols_dir / f"{library}.kicad_sym"
        loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
        return kicad_files.block_text(loaded.source.text, kicad_files.find_symbol(loaded.root, name).node)

    def footprint_link_of(self, name=PART, library=LIB) -> str:
        path = self.layout.symbols_dir / f"{library}.kicad_sym"
        loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
        return kicad_files.find_property(kicad_files.find_symbol(loaded.root, name).node, "Footprint").value

    def part_names(self, library=LIB) -> list[str]:
        path = self.layout.symbols_dir / f"{library}.kicad_sym"
        loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
        return [ref.name for ref in kicad_files.find_symbols(loaded.root)]


@pytest.fixture
def scene(tmp_path):
    made = Scene(tmp_path)
    yield made
    made.close()


def ops_of(plan, kind):
    return [op for op in plan.ops if op.kind == kind]


def written(plan) -> set[str]:
    return {op.path.name for op in plan.ops if op.kind in ("model", "footprint")}


def removed_names(rp: ReplacePlan) -> list[str]:
    return [path.name for path in rp.info.removed]


def kept_of(rp: ReplacePlan) -> dict[str, KeptFile]:
    return {item.name: item for item in rp.info.kept}


# -- the tracer slice: the shape of a replace plan ---------------------------------------------------------------


def test_a_part_that_is_not_installed_gives_the_plain_import_plan(scene):
    candidate = scene.candidate()
    options = InstallOptions(library=LIB)
    plain = build_plan(candidate, options, scene.layout, ToolContext())

    rp = build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git())

    assert rp.plan == plain and not rp.plan.is_replace
    assert rp.info == ReplaceInfo(PART, LIB)
    assert rp.plan.installed_symbols == ()


def test_the_plan_is_built_once_without_the_decision_and_again_with_it(scene):
    scene.install()
    calls = []

    def counting(candidate, options, layout, tools=ToolContext(), **kwargs):
        calls.append(dict(options.resolutions))
        return build_plan(candidate, options, layout, tools, **kwargs)

    candidate = scene.candidate(units=2, fp="FP2", model=NEW_STEP)
    rp = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), build=counting, git=no_git())

    assert calls[0] == {}
    assert calls[1] and calls[1] != calls[0]
    assert rp.plan.is_replace and not rp.plan.blocked


def test_an_installed_part_with_the_same_package_has_nothing_to_replace(scene):
    scene.install()

    rp = scene.replace()

    assert rp.plan.is_noop and rp.info.removed == () and rp.info.kept == ()
    assert rp.plan.installed_symbols == (PART,)


# -- the footprint, one row per combination -----------------------------------------------------------------------


def test_the_same_footprint_name_with_other_content_and_no_other_user_is_overwritten_in_place(scene):
    scene.install()
    old_footprint = (scene.pretty / "FP.kicad_mod").read_bytes()
    old_model = (scene.models / "PART.step").read_bytes()

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)
    plan = rp.plan

    assert not plan.blocked, plan.issues
    footprint, model = ops_of(plan, "footprint")[0], ops_of(plan, "model")[0]
    assert footprint.path.name == "FP.kicad_mod" and footprint.base_sha256 is not None
    assert model.path.name == "PART.step" and model.base_sha256 is not None
    assert ops_of(plan, "delete") == [] and rp.info.removed == () and rp.info.kept == ()
    assert set(plan.sole_use) == {footprint.path, model.path}
    assert plan.footprint_link == LINK and plan.replace_skip == (LIB, PART)

    result = scene.apply(rp)

    assert result.ok, result.issues
    assert (scene.pretty / "FP.kicad_mod").read_bytes() != old_footprint
    assert (scene.models / "PART.step").read_bytes() == NEW_STEP != old_model
    assert scene.part_names() == ["EXISTING_A", PART] and scene.footprint_link_of() == LINK
    assert sorted(path.name for path in scene.pretty.iterdir()) == ["FP.kicad_mod"]


def test_the_same_footprint_name_another_part_uses_stays_byte_for_byte_and_the_new_one_is_written_beside_it(scene):
    scene.install()
    scene.clone("Q")
    old_footprint = (scene.pretty / "FP.kicad_mod").read_bytes()
    old_model = (scene.models / "PART.step").read_bytes()

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)
    plan = rp.plan

    assert not plan.blocked, plan.issues
    assert written(plan) == {"FP_PART.kicad_mod", "PART_2.step"}
    assert all(op.base_sha256 is None for op in plan.ops if op.kind in ("model", "footprint"))
    assert plan.footprint_link == f"{SHARED}:FP_PART" and plan.model_file == "PART_2.step"
    assert plan.sole_use == () and rp.info.removed == ()
    kept = kept_of(rp)
    assert set(kept) == {"FP", "PART.step"}
    assert kept["FP"] == KeptFile("footprint", "FP", scene.pretty / "FP.kicad_mod", ("Q",), new_name="FP_PART")
    assert kept["PART.step"] == KeptFile("model", "PART.step", scene.models / "PART.step", ("Q",), new_name="PART_2.step")

    result = scene.apply(rp)

    assert result.ok, result.issues
    assert (scene.pretty / "FP.kicad_mod").read_bytes() == old_footprint
    assert (scene.models / "PART.step").read_bytes() == old_model
    assert (scene.models / "PART_2.step").read_bytes() == NEW_STEP
    assert scene.footprint_link_of() == f"{SHARED}:FP_PART" and scene.footprint_link_of("Q") == LINK
    new_footprint = kicad_files.parse_bytes((scene.pretty / "FP_PART.kicad_mod").read_bytes(), "fp")
    assert [m.path for m in kicad_files.find_models(kicad_files.footprint_name(new_footprint.root).node)] == [
        "${CUSTOM_3DMODEL_DIR}/PART_2.step"
    ]


def test_the_renamed_footprint_takes_the_next_free_number_when_its_name_is_taken(scene):
    scene.install()
    scene.clone("Q")
    taken = scene.put_footprint("FP_PART", pads=("1",))

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    assert not rp.plan.blocked, rp.plan.issues
    assert "FP_PART_2.kicad_mod" in written(rp.plan) and kept_of(rp)["FP"].new_name == "FP_PART_2"
    before = taken.read_bytes()
    assert scene.apply(rp).ok and taken.read_bytes() == before


def test_the_same_footprint_with_the_same_content_is_reused_and_nothing_is_written(scene):
    scene.install()

    rp = scene.replace(units=2)  # only the symbol differs

    assert not rp.plan.blocked, rp.plan.issues
    assert [op.kind for op in rp.plan.ops] == ["symbol_lib"]
    assert rp.info.removed == () and rp.info.kept == () and rp.plan.sole_use == ()
    assert any(issue.code == "install.footprint_reused" for issue in rp.plan.issues)
    assert scene.apply(rp).ok and scene.footprint_link_of() == LINK


def test_another_footprint_name_removes_the_old_footprint_when_no_part_uses_it(scene):
    scene.install()

    rp = scene.replace(fp="FP2", pads=("1", "2", "3"), model=NEW_STEP)
    plan = rp.plan

    assert not plan.blocked, plan.issues
    assert removed_names(rp) == ["FP.kicad_mod"] and rp.info.kept == ()
    deletes = ops_of(plan, "delete")
    assert [op.path.name for op in deletes] == ["FP.kicad_mod"] and deletes[0].base_sha256 is not None
    assert (scene.pretty / "FP.kicad_mod") in plan.sole_use
    assert plan.footprint_link == f"{SHARED}:FP2"
    old = (scene.pretty / "FP.kicad_mod").read_bytes()

    result = scene.apply(rp)

    assert result.ok, result.issues
    assert not (scene.pretty / "FP.kicad_mod").exists() and (scene.pretty / "FP2.kicad_mod").is_file()
    assert result.removed == (scene.pretty / "FP.kicad_mod",)
    saved = {path.name: path.read_bytes() for path in result.backup_dir.iterdir()}
    assert saved["FP.kicad_mod_backup_1"] == old


def test_another_footprint_name_keeps_the_old_footprint_another_part_uses(scene):
    scene.install()
    scene.clone("Q")
    old = (scene.pretty / "FP.kicad_mod").read_bytes()

    rp = scene.replace(fp="FP2", pads=("1", "2", "3"), model=NEW_STEP)

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.removed == () and ops_of(rp.plan, "delete") == []
    assert kept_of(rp)["FP"] == KeptFile("footprint", "FP", scene.pretty / "FP.kicad_mod", ("Q",), new_name="FP2")
    assert scene.apply(rp).ok
    assert (scene.pretty / "FP.kicad_mod").read_bytes() == old and (scene.pretty / "FP2.kicad_mod").is_file()
    assert scene.footprint_link_of() == f"{SHARED}:FP2" and scene.footprint_link_of("Q") == LINK


# -- the 3D model ------------------------------------------------------------------------------------------------


def test_a_model_only_the_removed_footprint_linked_is_removed_too(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    assert (scene.models / "OLDMPN.step").is_file()

    rp = scene.replace(fp="FP2", model=NEW_STEP)  # the MPN is PART now, so the model is PART.step

    assert not rp.plan.blocked, rp.plan.issues
    assert removed_names(rp) == ["FP.kicad_mod", "OLDMPN.step"] and rp.info.kept == ()
    assert [op.path.name for op in ops_of(rp.plan, "delete")] == ["FP.kicad_mod", "OLDMPN.step"]
    result = scene.apply(rp)
    assert result.ok, result.issues
    assert sorted(path.name for path in scene.models.iterdir()) == ["PART.step"]
    assert sorted(path.name for path in scene.pretty.iterdir()) == ["FP2.kicad_mod"]


def test_a_model_another_footprint_links_is_kept_and_named(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    scene.clone("Q")

    rp = scene.replace(fp="FP2", model=NEW_STEP)

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.removed == ()
    assert kept_of(rp)["OLDMPN.step"] == KeptFile("model", "OLDMPN.step", scene.models / "OLDMPN.step", ("Q",), new_name="PART.step")
    assert scene.apply(rp).ok
    assert (scene.models / "OLDMPN.step").read_bytes() == STEP_BYTES and (scene.models / "PART.step").read_bytes() == NEW_STEP


def test_a_model_with_the_same_name_and_the_same_content_is_reused(scene):
    scene.install()

    rp = scene.replace(units=2, pads=("1", "2", "3"))  # the footprint differs, the model is the same file

    assert not rp.plan.blocked, rp.plan.issues
    assert ops_of(rp.plan, "model") == [] and rp.plan.model_file == "PART.step"
    assert rp.plan.sole_use == (scene.pretty / "FP.kicad_mod",)
    assert scene.apply(rp).ok


# -- KiCad's own footprint ---------------------------------------------------------------------------------------


def test_the_package_switching_to_kicads_own_footprint_removes_the_old_custom_footprint_and_model(scene, tmp_path):
    from customfixtures import OFFICIAL_FOOTPRINT, OFFICIAL_LIBRARY, write_fake_kicad

    scene.install()
    footprints, _ = write_fake_kicad(tmp_path / "kicad")
    tools = ToolContext(kicad_footprints_dir=footprints)
    options = InstallOptions(
        library=LIB, footprint_target="official", official_footprint=f"{OFFICIAL_LIBRARY}:{OFFICIAL_FOOTPRINT}"
    )

    rp = build_replace_plan(scene.candidate(units=2), options, scene.layout, tools, git=no_git())

    assert not rp.plan.blocked, rp.plan.issues
    assert removed_names(rp) == ["FP.kicad_mod", "PART.step"] and rp.info.kept == ()
    assert rp.plan.footprint_link == f"{OFFICIAL_LIBRARY}:{OFFICIAL_FOOTPRINT}"
    assert scene.apply(rp).ok
    assert list(scene.pretty.iterdir()) == [] and list(scene.models.iterdir()) == []
    assert scene.footprint_link_of() == f"{OFFICIAL_LIBRARY}:{OFFICIAL_FOOTPRINT}"


def test_the_switch_to_kicads_own_footprint_keeps_the_old_files_another_part_uses(scene, tmp_path):
    from customfixtures import OFFICIAL_FOOTPRINT, OFFICIAL_LIBRARY, write_fake_kicad

    scene.install()
    scene.clone("Q")
    footprints, _ = write_fake_kicad(tmp_path / "kicad")
    options = InstallOptions(
        library=LIB, footprint_target="official", official_footprint=f"{OFFICIAL_LIBRARY}:{OFFICIAL_FOOTPRINT}"
    )

    rp = build_replace_plan(scene.candidate(units=2), options, scene.layout, ToolContext(kicad_footprints_dir=footprints), git=no_git())

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.removed == () and set(kept_of(rp)) == {"FP", "PART.step"}
    assert all(item.new_name == "" for item in rp.info.kept)
    assert scene.apply(rp).ok and (scene.pretty / "FP.kicad_mod").is_file()


# -- an item that is another part's stays an ordinary conflict -----------------------------------------------------


def test_a_new_footprint_name_that_clashes_with_another_parts_footprint_stays_an_open_conflict(scene):
    scene.install()
    scene.clone("Q", footprint="FP2")
    other = scene.put_footprint("FP2", pads=("1",))
    before = scene.snapshot()

    rp = scene.replace(fp="FP2", pads=("1", "2", "3"), model=NEW_STEP)
    plan = rp.plan

    assert plan.blocked
    open_keys = [c.key for c in plan.unresolved_conflicts]
    assert open_keys == [f"footprint:{SHARED}:fp2"]
    assert rp.info.removed == () and rp.info.kept == () and plan.sole_use == () and ops_of(plan, "delete") == []
    assert plan.is_replace
    assert not apply_plan(plan, backup_root=scene.tmp / "bk").ok
    assert scene.snapshot() == before and other.read_bytes() == vendor_footprint("FP2", pads=("1",))


def test_the_caller_can_settle_the_conflict_that_is_another_parts(scene):
    scene.install()
    scene.clone("Q", footprint="FP2")
    scene.put_footprint("FP2", pads=("1",))
    options = InstallOptions(library=LIB, resolutions={f"footprint:{SHARED}:fp2": Resolution("rename")})

    rp = scene.replace(options=options, fp="FP2", pads=("1", "2", "3"), model=NEW_STEP)

    assert not rp.plan.blocked, rp.plan.issues
    assert removed_names(rp) == ["FP.kicad_mod"]
    assert written(rp.plan) >= {"FP2_PART.kicad_mod"}


# -- derived parts -------------------------------------------------------------------------------------------------


def _derived_scene(scene):
    candidate = scene.members_candidate(
        [
            ("pair.kicad_sym", extends_pair("PARENT_X", "CHILD_Y", props=ATOMIC_PROPS)),
            ("FP.kicad_mod", vendor_footprint("FP")),
            ("part.step", STEP_BYTES),
        ]
    )
    options = InstallOptions(library=LIB, symbol="CHILD_Y")
    plan = build_plan(candidate, options, scene.layout, ToolContext())
    assert not plan.blocked, plan.issues
    assert apply_plan(plan, backup_root=scene.tmp / "bk0").ok
    return options


def test_a_derived_part_replaced_by_a_normal_one_and_its_parent_stays(scene):
    options = _derived_scene(scene)
    parent_before = scene.part_block("PARENT_X")

    candidate = scene.members_candidate(
        [
            ("part.kicad_sym", vendor_symbol_lib("CHILD_Y", props={**DESCRIBED, **ATOMIC_PROPS}, units=2)),
            ("FP.kicad_mod", vendor_footprint("FP")),
            ("part.step", STEP_BYTES),
        ]
    )
    rp = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), git=no_git())

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.part == "CHILD_Y" and rp.plan.is_replace
    result = scene.apply(rp)
    assert result.ok, result.issues
    assert scene.part_block("PARENT_X") == parent_before
    assert kicad_files.extends_name(
        kicad_files.find_symbol(kicad_files.parse_bytes((scene.library).read_bytes(), "l").root, "CHILD_Y").node
    ) is None
    assert scene.part_names() == ["EXISTING_A", "PARENT_X", "CHILD_Y"]
    assert options.symbol == "CHILD_Y"


def test_a_derived_part_corrected_while_its_parent_stays_is_replaced_and_the_parent_is_not_touched(scene):
    _derived_scene(scene)
    parent_before = scene.part_block("PARENT_X")
    pair = extends_pair("PARENT_X", "CHILD_Y", props=ATOMIC_PROPS)
    marker = b'(symbol "CHILD_Y" (extends "PARENT_X")\r\n'
    assert marker in pair
    pair = pair.replace(marker, marker + b'    (property "Colour" "red" (id 9) (at 0 0 0))\r\n')
    candidate = scene.members_candidate(
        [("pair.kicad_sym", pair), ("FP.kicad_mod", vendor_footprint("FP")), ("part.step", STEP_BYTES)]
    )

    rp = build_replace_plan(candidate, InstallOptions(library=LIB, symbol="CHILD_Y"), scene.layout, ToolContext(), git=no_git())

    assert rp.info.part == "CHILD_Y" and rp.plan.is_replace
    assert not rp.plan.blocked, rp.plan.issues
    assert [c.key for c in rp.plan.conflicts] == [f"symbol:{LIB}:CHILD_Y"]
    assert scene.apply(rp).ok
    assert scene.part_block("PARENT_X") == parent_before
    child = kicad_files.find_symbol(kicad_files.parse_bytes(scene.library.read_bytes(), "l").root, "CHILD_Y")
    assert kicad_files.extends_name(child.node) == "PARENT_X"
    assert kicad_files.find_property(child.node, "Colour").value == "red"


def test_a_part_other_parts_are_built_on_cannot_be_replaced_on_its_own(scene):
    scene.install()
    path = scene.library
    loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
    text = loaded.source.text
    cut = text.rstrip().rfind(")")
    derived = f'  (symbol "DERIVED" (extends "{PART}")\n    (property "Value" "DERIVED" (id 1) (at 0 0 0))\n  )\n'
    path.write_bytes(fsutil.encode_source(text[:cut] + derived.replace("\n", loaded.source.eol) + text[cut:], loaded.source.bom))
    before = scene.snapshot()

    rp = scene.replace(units=2)

    assert rp.plan.blocked and rp.plan.ops == ()
    refusal = [i for i in rp.plan.issues if i.code == "replace.base"]
    assert len(refusal) == 1 and refusal[0].severity is Severity.ERROR
    assert refusal[0].text == base_of_text(PART, ("DERIVED",), "replaced")
    assert "so it cannot be replaced on its own" in refusal[0].text
    assert not scene.apply(rp).ok and scene.snapshot() == before


# -- the last question: a user that appeared since the plan was built -----------------------------------------------


def _other_library_part(scene, footprint="FP", library="Atomic_Other"):
    return scene.clone("Q", library=library, footprint=footprint)


def test_a_part_in_another_library_that_begins_to_use_a_footprint_overwritten_in_place_stops_the_replace(scene):
    scene.install()
    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)
    assert rp.plan.sole_use and (scene.pretty / "FP.kicad_mod") in rp.plan.sole_use
    _other_library_part(scene)
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok
    assert result.issues[0].text == "Another part now uses FP.kicad_mod. Nothing was changed. Rescan the libraries, then try again."
    assert result.issues[0].severity is Severity.WARNING and result.backup_dir is None
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


def test_a_part_in_another_library_that_begins_to_use_a_model_overwritten_in_place_stops_the_replace(scene):
    scene.install()
    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)
    scene.put_footprint("FPX", "PART.step")
    scene.clone("Q", library="Atomic_Other", footprint="FPX")
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok
    assert result.issues[0].text == "Another part now uses PART.step. Nothing was changed. Rescan the libraries, then try again."
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


def test_a_part_in_another_library_that_begins_to_use_a_file_to_be_deleted_stops_the_replace(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    rp = scene.replace(fp="FP2", model=NEW_STEP)
    assert removed_names(rp) == ["FP.kicad_mod", "OLDMPN.step"]
    _other_library_part(scene)
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok
    assert result.issues[0].text == "Another part now uses FP.kicad_mod. Nothing was changed. Rescan the libraries, then try again."
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


def test_a_model_to_be_deleted_that_gains_a_user_stops_the_replace(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    rp = scene.replace(fp="FP2", model=NEW_STEP)
    scene.put_footprint("FPX", "OLDMPN.step")
    scene.clone("Q", library="Atomic_Other", footprint="FPX")
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok
    assert result.issues[0].text == "Another part now uses OLDMPN.step. Nothing was changed. Rescan the libraries, then try again."
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


def test_a_library_that_becomes_unreadable_after_the_plan_stops_the_replace_in_plain_words(scene):
    scene.install()
    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)
    (scene.layout.symbols_dir / "Atomic_Broken.kicad_sym").write_bytes(b"(kicad_symbol_lib (version")
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok
    assert result.issues[0].text == (
        "Atomic_Broken could not be read, so FP.kicad_mod may still be in use. Nothing was changed. "
        "Rescan the libraries, then try again."
    )
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


def test_a_plain_import_asks_no_such_question(scene, monkeypatch):
    plan = build_plan(scene.candidate(), InstallOptions(library=LIB), scene.layout, ToolContext())
    assert plan.sole_use == () and not plan.is_replace
    asked = []
    monkeypatch.setattr(usage, "users_after", lambda *a, **k: asked.append(1) or {})

    assert apply_plan(plan, backup_root=scene.tmp / "bk").ok and asked == []


# -- what cannot be read, and letter case: the new files are written beside the old ones -------------------------------


def _beside(rp: ReplacePlan):
    assert not rp.plan.blocked, rp.plan.issues
    assert rp.plan.sole_use == () and ops_of(rp.plan, "delete") == [] and rp.info.removed == ()
    assert all(op.base_sha256 is None for op in rp.plan.ops if op.kind in ("model", "footprint"))
    assert written(rp.plan) == {"FP_PART.kicad_mod", "PART_2.step"}


def test_a_damaged_library_keeps_the_old_files_and_writes_the_new_ones_beside_them(scene):
    scene.install()
    (scene.layout.symbols_dir / "Atomic_Damaged.kicad_sym").write_bytes(b"(kicad_symbol_lib (version")
    before = scene.snapshot()

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    _beside(rp)
    kept = kept_of(rp)
    assert kept["FP"].users == () and "Atomic_Damaged" in kept["FP"].unread
    assert scene.apply(rp).ok
    assert {k: v for k, v in before.items() if k.endswith(("FP.kicad_mod", "PART.step"))}.items() <= scene.snapshot().items()


def test_a_library_over_the_cap_keeps_the_old_files_and_writes_the_new_ones_beside_them(scene, monkeypatch):
    scene.install()
    for number in range(8):
        scene.clone(f"Q{number}", library="Atomic_Big", footprint="FP9")
    big = scene.layout.symbols_dir / "Atomic_Big.kicad_sym"
    assert big.stat().st_size > scene.library.stat().st_size
    monkeypatch.setattr(usage, "MAX_KICAD_TEXT_BYTES", scene.library.stat().st_size + 1)

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    _beside(rp)
    assert kept_of(rp)["FP"].unread == ("Atomic_Big",) and kept_of(rp)["FP"].users == ()


def test_a_user_that_differs_only_in_letter_case_counts_and_the_new_files_are_written_beside(scene):
    scene.install()
    scene.clone("Q", library="Atomic_Other", footprint="fp")

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    _beside(rp)
    assert kept_of(rp)["FP"].users == ("Q",)


def test_a_library_in_a_subfolder_with_the_same_stem_is_a_user_and_its_part_is_never_replaced(scene):
    scene.install()
    nested = scene.layout.symbols_dir / "old"
    nested.mkdir()
    (nested / f"{LIB}.kicad_sym").write_bytes(scene.library.read_bytes())
    nested_before = (nested / f"{LIB}.kicad_sym").read_bytes()

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    _beside(rp)
    assert kept_of(rp)["FP"].users == (PART,) and kept_of(rp)["PART.step"].users == (PART,)
    assert scene.apply(rp).ok
    assert (nested / f"{LIB}.kicad_sym").read_bytes() == nested_before


# -- backups, undo, byte for byte ------------------------------------------------------------------------------------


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


@pytest.mark.parametrize("step", ["write-1", "write-2", "write-3", "delete-1", "delete-2"])
def test_a_failure_at_every_write_and_delete_puts_every_file_back_byte_for_byte(scene, monkeypatch, step):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    rp = scene.replace(fp="FP2", pads=("1", "2", "3"), model=NEW_STEP, units=2)
    assert len([op for op in rp.plan.ops if op.kind != "delete"]) == 3 and len(ops_of(rp.plan, "delete")) == 2
    before = scene.snapshot()
    kind, number = step.split("-")
    state = _flaky_writes(monkeypatch, int(number)) if kind == "write" else _flaky_deletes(monkeypatch, int(number))

    result = scene.apply(rp)

    assert state["failed"] and not result.ok
    assert result.removed == () and result.touched == ()
    assert scene.snapshot() == before
    assert any(issue.code == "install.rolled_back" and "every change was undone" in issue.text for issue in result.issues)
    saved = sorted(path.name for path in result.backup_dir.iterdir())
    assert saved == sorted([f"{LIB}.kicad_sym_backup_1", "FP.kicad_mod_backup_1", "OLDMPN.step_backup_1"])


def test_a_locked_old_file_is_reported_and_everything_is_put_back(scene, monkeypatch):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    rp = scene.replace(fp="FP2", model=NEW_STEP)
    before = scene.snapshot()
    monkeypatch.setattr(applier, "DELETE_RETRY_DELAYS", (0.0,))
    real = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.name == "OLDMPN.step":
            raise PermissionError(13, "in use")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)

    result = scene.apply(rp)

    assert not result.ok and scene.snapshot() == before
    assert any("OLDMPN.step is in use and could not be deleted" in issue.text for issue in result.issues)


def test_a_file_that_changed_after_the_plan_stops_the_replace_before_anything_is_written(scene):
    scene.install()
    rp = scene.replace(fp="FP2", model=NEW_STEP)
    (scene.pretty / "FP.kicad_mod").write_bytes(vendor_footprint("FP", pads=("1", "2", "3", "4")))
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok and result.issues[0].code == "install.stale_plan"
    assert scene.snapshot() == before and not (scene.tmp / "bk").exists()


# -- the commit that follows ----------------------------------------------------------------------------------------------


def test_the_replace_is_committed_with_the_contract_message(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    rp = scene.replace(fp="FP2", model=NEW_STEP)
    result = scene.apply(rp)
    assert result.ok, result.issues
    cplan = build_commit_plan(result, rp.plan, vendor_label="Ultra Librarian", today=__import__("datetime").date(2026, 12, 7))

    assert cplan.replaced and cplan.removed == ("FP.kicad_mod", "OLDMPN.step")
    assert {f.rel: f.deleted for f in cplan.files} == {
        f"Symbols/{LIB}.kicad_sym": False,
        f"Footprints/{SHARED}.pretty/FP.kicad_mod": True,
        f"Footprints/{SHARED}.pretty/FP2.kicad_mod": False,
        "3DModels/OLDMPN.step": True,
        "3DModels/PART.step": False,
    }
    message = default_message(cplan)
    assert message.splitlines()[0] == f"Replace {PART} in {LIB}"
    assert f"3D model: PART.step\nRemoved: FP.kicad_mod, OLDMPN.step\n\nImport-Vendor: Ultra Librarian" in message


# -- the default import is not changed ------------------------------------------------------------------------------------


def test_a_plain_import_over_an_existing_part_keeps_its_own_decisions(scene):
    scene.install()
    candidate = scene.candidate(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    plain = build_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext())

    assert plain.blocked and len(plain.unresolved_conflicts) == 3
    assert plain.installed_symbols == (PART,) and not plain.is_replace and plain.sole_use == ()
    assert {c.kind for c in plain.unresolved_conflicts} == {"symbol", "footprint", "model"}


def test_every_item_of_a_replace_is_settled_so_the_window_has_no_conflict_left_to_show(scene):
    scene.install()

    rp = scene.replace(units=2, pads=("1", "2", "3"), model=NEW_STEP)

    assert rp.plan.unresolved_conflicts == ()
    assert {(c.kind, c.resolution.action) for c in rp.plan.conflicts} == {
        ("symbol", "overwrite"), ("footprint", "overwrite"), ("model", "overwrite")
    }
    assert os.fspath(scene.library) and dataclasses.is_dataclass(rp)


# -- more of what must never happen -------------------------------------------------------------------------------------


def test_a_model_name_that_is_another_parts_file_stays_an_open_conflict(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    other = scene.put_model("PART.step", OTHER_STEP)  # another part's model, named like the one this package would write
    scene.put_footprint("FPQ", "PART.step")
    scene.clone("Q", footprint="FPQ")
    before = scene.snapshot()

    rp = scene.replace(fp="FP2", model=NEW_STEP)

    assert rp.plan.blocked
    assert [c.key for c in rp.plan.unresolved_conflicts] == ["model:part.step"]
    assert rp.info.removed == () and rp.plan.sole_use == () and ops_of(rp.plan, "delete") == []
    assert not apply_plan(rp.plan, backup_root=scene.tmp / "bk").ok
    assert scene.snapshot() == before and other.read_bytes() == OTHER_STEP


def test_an_old_footprint_that_cannot_be_read_stays_and_so_do_the_models_it_names(scene):
    scene.install()
    damaged = scene.pretty / "FP.kicad_mod"
    damaged.write_bytes(b'(footprint "FP" (version')
    before = scene.snapshot()

    rp = scene.replace(fp="FP2")

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.removed == () and ops_of(rp.plan, "delete") == []
    assert kept_of(rp)["FP"].unread == ("the footprint FP",) and "PART.step" not in kept_of(rp)
    assert scene.apply(rp).ok
    assert damaged.read_bytes() == b'(footprint "FP" (version' and (scene.models / "PART.step").is_file()
    assert scene.snapshot() != before


def test_a_replace_that_has_been_applied_leaves_nothing_to_replace_the_second_time(scene):
    scene.install(mpn="OLDMPN", mpn_now=PART)
    first = scene.replace(fp="FP2", model=NEW_STEP, units=2)
    assert scene.apply(first).ok

    again = scene.replace(fp="FP2", model=NEW_STEP, units=2)

    assert again.plan.is_noop, again.plan.issues
    assert again.info.removed == () and again.info.kept == ()


def test_a_footprint_the_part_does_not_link_in_custom_is_left_alone(scene):
    scene.install()
    # the part links one of KiCad's own footprints now, so no old Custom footprint belongs to it
    path = scene.library
    text = path.read_bytes().decode("utf-8").replace(LINK, "Package_TO_SOT_SMD:SOT-23-5")
    path.write_bytes(text.encode("utf-8"))
    stray = scene.pretty / "FP.kicad_mod"
    before = stray.read_bytes()

    rp = scene.replace(fp="FP2", units=2)

    assert not rp.plan.blocked, rp.plan.issues
    assert rp.info.removed == () and ops_of(rp.plan, "delete") == []
    assert scene.apply(rp).ok and stray.read_bytes() == before


def test_a_library_that_holds_the_part_twice_cannot_be_replaced_from_here(scene):
    scene.install()
    scene.clone(PART)  # a second block with the same name
    before = scene.snapshot()

    rp = scene.replace(units=2)

    assert rp.plan.blocked and rp.plan.ops == ()
    refusal = [i for i in rp.plan.issues if i.code == "replace.repeated"]
    assert [i.text for i in refusal] == [
        f"{LIB} holds {PART} more than once, so it cannot be replaced from here. Repair the library, then try again."
    ]
    assert not scene.apply(rp).ok and scene.snapshot() == before


# -- Phase 22, plan 11: what differs, Keep mine and the refusals ---------------------------------------------------------


def rows(rp: ReplacePlan) -> dict[str, Difference]:
    return {row.item: row for row in rp.info.differences}


def test_kept_description_survives_the_replace(scene):
    scene.install()
    scene.set_fields(Description="Corrected by hand")

    rp = scene.replace(units=2, pads=("1", "2", "3"), keep={"description": True})

    row = rows(rp)["Description"]
    assert (row.installed, row.new, row.key, row.keepable, row.kept) == ("Corrected by hand", ATOMIC_PROPS["Description"], "description", True, True)
    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok
    written = scene.fields()
    assert written["Description"] == "Corrected by hand"
    assert written["MPN"] == PART and written["Datasheet"] == "https://www.ti.com/lit/gpn/part"
    assert len([d for d in rows(rp).values() if d.item == "Pins"]) == 1  # the package's pins came in
    assert "P3" in scene.part_block()  # the drawing is the package's


def test_a_differing_field_is_not_kept_unless_ticked(scene):
    scene.install()
    scene.set_fields(Description="Corrected by hand")

    rp = scene.replace(units=2, pads=("1", "2", "3"))

    assert rows(rp)["Description"].kept is False
    assert scene.apply(rp).ok and scene.fields()["Description"] == ATOMIC_PROPS["Description"]


def test_a_kept_blank_description_is_written_blank(scene):
    scene.install()
    scene.set_fields(Description="")

    rp = scene.replace(units=2, keep={"description": True})

    assert rows(rp)["Description"].installed == "none"
    assert not rp.plan.blocked or any(i.code.startswith("install.atomic") for i in rp.plan.issues)
    # the atomic rule asks for a description, so a blank kept one is judged and said, never written quietly
    assert any(i.code == "install.atomic.description" for i in rp.plan.issues)


def test_keywords_are_kept_the_same_way(scene):
    scene.install()
    scene.set_fields(ki_keywords="my own words")

    rp = scene.replace(units=2, keep={"keywords": True})

    row = rows(rp)["Keywords"]
    assert row.installed == "my own words" and row.key == "keywords" and row.kept
    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok and scene.fields()["ki_keywords"] == "my own words"


def test_a_named_field_the_package_has_no_value_for_starts_kept(scene):
    scene.install()
    scene.set_fields(Datasheet="https://www.ti.com/lit/ds/by_hand.pdf")

    rp = scene.replace(units=2, datasheet="~")

    row = rows(rp)["Datasheet"]
    assert (row.installed, row.new, row.kept, row.keepable) == ("https://www.ti.com/lit/ds/by_hand.pdf", "none", True, True)
    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok and scene.fields()["Datasheet"] == "https://www.ti.com/lit/ds/by_hand.pdf"


def test_untick_a_default_kept_field_gives_the_plain_import_of_the_package(scene):
    scene.install()
    scene.set_fields(Datasheet="https://www.ti.com/lit/ds/by_hand.pdf")
    candidate = scene.candidate(units=2, datasheet="~")
    options = InstallOptions(library=LIB)

    plain = build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git(), keep={"datasheet": False})
    kept = build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git())

    assert rows(plain)["Datasheet"].kept is False and rows(kept)["Datasheet"].kept is True
    # the package alone has no datasheet, which the atomic rule refuses; keeping the installed one is what repairs it
    assert "install.atomic.datasheet" in [i.code for i in plain.plan.issues] and plain.plan.blocked
    assert not kept.plan.blocked, kept.plan.issues


def test_every_other_named_field_starts_not_kept(scene):
    scene.install()
    scene.set_fields(Description="mine", Manufacturer="Analog Devices", Datasheet="https://www.analog.com/x.pdf")

    rp = scene.replace(units=2)

    assert [(r.item, r.kept) for r in rp.info.differences if r.keepable] == [
        ("Datasheet", False), ("Description", False), ("Manufacturer", False),
    ]


def test_the_differences_come_in_the_order_of_the_table_and_only_what_differs(scene):
    scene.install()
    scene.set_fields(Description="mine")

    rp = scene.replace(units=2, fp="FP2", model=NEW_STEP, pads=("1", "2", "3"))

    assert [r.item for r in rp.info.differences] == ["Pins", "Footprint", "3D model", "Description", "Keywords"]
    pins, footprint, model, *_ = rp.info.differences
    assert (pins.installed, pins.new) == ("2 pins", "4 pins") and pins.keepable is False and pins.key == ""
    assert (footprint.installed, footprint.new) == (LINK, f"{SHARED}:FP2") and not footprint.keepable
    assert (model.installed, model.new) == ("PART.step", "PART.step (changed)") and not model.keepable


def test_pins_with_equal_counts_say_how_many_differ_and_list_them(scene):
    scene.install()

    rp = scene.replace(pins=(("1", "3"),), units=1)  # the second pin is numbered 3 now

    pins = rows(rp)["Pins"]
    assert (pins.installed, pins.new) == ("2 pins", "2 pins differ")
    assert "pin 2: P2  ->  pin 2: none" in pins.detail and "pin 3: none  ->  pin 3: P3" in pins.detail


def test_a_missing_3d_model_reads_none(scene):
    scene.install()

    rp = scene.replace(model=None)

    assert rows(rp)["3D model"].new == "none" and rows(rp)["3D model"].installed == "PART.step"


def test_a_key_without_a_row_is_ignored_and_mpn_and_value_raise(scene):
    scene.install()
    scene.set_fields(Description="mine")
    candidate = scene.candidate(units=2)
    options = InstallOptions(library=LIB)

    plan = build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git(), keep={"field:Gone": True, "datasheet": True})
    plain = build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git())

    assert plan.plan.ops == plain.plan.ops
    for key in ("mpn", "value", "field:MPN", "field:Value", "field:Footprint", "field:Reference", "field:ki_keywords"):
        with pytest.raises(ValueError):
            build_replace_plan(candidate, options, scene.layout, ToolContext(), git=no_git(), keep={key: True})


def test_an_installed_blank_mpn_is_not_a_different_mpn(scene):
    scene.install()
    scene.set_fields(MPN="")

    rp = scene.replace(units=2)

    assert not rp.info.mpn_differs and not rp.plan.blocked, rp.plan.issues
    assert "MPN" not in rows(rp)


def test_another_mpn_refuses_the_replace_and_writes_nothing(scene):
    scene.install()
    scene.set_fields(MPN="OTHER-1", Value="OTHER-1")
    before = scene.snapshot()

    rp = scene.replace(units=2)

    assert rp.info.mpn_differs and rp.plan.blocked and rp.plan.ops == ()
    assert [i.code for i in rp.plan.issues if i.severity is Severity.ERROR] == ["replace.mpn"]
    assert "MPN" not in rows(rp)
    assert not scene.apply(rp).ok and scene.snapshot() == before


def test_an_identical_package_has_nothing_to_replace(scene):
    scene.install()

    rp = scene.replace()

    assert rp.info.identical and rp.info.differences == () and not rp.info.details_only
    assert rp.plan.is_noop


def test_a_package_that_differs_only_in_the_drawing_has_details_only(scene):
    scene.install()
    candidate = scene.candidate()
    # the vendor changes the length of the pins: no listed item differs
    members = [
        ("part.kicad_sym", vendor_symbol_lib(PART, props=DESCRIBED).replace(b"(length 2.54)", b"(length 3.81)")),
        ("FP.kicad_mod", vendor_footprint("FP", pads=("1", "2"))),
        ("part.step", STEP_BYTES),
    ]
    candidate = scene.members_candidate(members)

    rp = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), git=no_git())

    assert rp.info.differences == () and rp.info.details_only and not rp.info.identical
    assert not rp.plan.is_noop


def test_a_part_other_parts_are_built_on_is_refused_with_their_names(scene):
    scene.library.write_bytes(extends_pair("PART", "CHILD_Y", version=V6, props=ATOMIC_PROPS))

    rp = scene.replace(symbol="PART", units=1)

    assert rp.plan.blocked and rp.plan.ops == ()
    assert rp.info.base_of == ("CHILD_Y",)
    assert [i.text for i in rp.plan.issues if i.code == "replace.base"] == [base_of_text("PART", ("CHILD_Y",), "replaced")]


# -- the replaced part is a user of what it links afterwards (22-REVIEW CR-02) ------------------------------------


def _keep_fixed(scene, **kwargs) -> ReplacePlan:
    """Replace PART with the footprint name FIXED typed and Skip chosen, so the existing FIXED is kept."""
    options = InstallOptions(
        library=LIB, footprint_names={"FP": "FIXED"}, resolutions={f"footprint:{SHARED}:fixed": Resolution("skip")}
    )
    rp = scene.replace(options=options, **kwargs)
    assert not rp.plan.blocked, rp.plan.issues
    assert rp.plan.footprint_link == f"{SHARED}:FIXED" and rp.plan.model_file is None
    return rp


@pytest.mark.parametrize("old_mpn", ["OLDNAME", PART])
def test_the_3d_model_of_a_kept_footprint_stays_when_the_replaced_part_links_that_footprint(scene, old_mpn):
    scene.install(mpn=old_mpn, mpn_now=PART)
    model = scene.models / f"{old_mpn}.step"
    assert model.read_bytes() == STEP_BYTES
    scene.put_footprint("FIXED", f"{old_mpn}.step", pads=("1", "2", "3"))

    rp = _keep_fixed(scene, units=2, model=NEW_STEP)

    assert removed_names(rp) == ["FP.kicad_mod"]
    assert rp.info.kept == ()  # the model is still this part's own: it neither goes nor stays for another part
    assert [row for row in rp.info.differences if row.item == "3D model"] == []
    result = scene.apply(rp)
    assert result.ok, result.issues
    assert model.read_bytes() == STEP_BYTES
    assert scene.footprint_link_of() == f"{SHARED}:FIXED"


def test_the_3d_model_row_names_the_model_of_a_kept_footprint(scene):
    scene.install(mpn="OLDNAME", mpn_now=PART)
    scene.put_model("FIXED.step", OTHER_STEP)
    scene.put_footprint("FIXED", "FIXED.step", pads=("1", "2", "3"))

    rp = _keep_fixed(scene, units=2, model=NEW_STEP)

    assert removed_names(rp) == ["FP.kicad_mod", "OLDNAME.step"]
    row = next(row for row in rp.info.differences if row.item == "3D model")
    assert (row.installed, row.new) == ("OLDNAME.step", "FIXED.step")
    assert scene.apply(rp).ok and (scene.models / "FIXED.step").read_bytes() == OTHER_STEP


def test_a_model_the_kept_footprint_and_another_part_use_names_the_other_part_only(scene):
    scene.install(mpn="OLDNAME", mpn_now=PART)
    scene.put_footprint("FIXED", "OLDNAME.step", pads=("1", "2", "3"))
    scene.clone("Q")

    rp = _keep_fixed(scene, units=2, model=NEW_STEP)

    assert rp.info.removed == ()
    assert kept_of(rp)["OLDNAME.step"].users == ("Q",) and kept_of(rp)["FP"].users == ("Q",)


def test_a_kept_footprint_that_begins_to_use_the_model_to_be_deleted_stops_the_replace(scene):
    """The last question uses the rule of the plan: the replaced part counts as a user of what is deleted."""
    scene.install(mpn="OLDNAME", mpn_now=PART)
    scene.put_model("FIXED.step", OTHER_STEP)
    scene.put_footprint("FIXED", "FIXED.step", pads=("1", "2", "3"))
    rp = _keep_fixed(scene, units=2, model=NEW_STEP)
    assert removed_names(rp) == ["FP.kicad_mod", "OLDNAME.step"]
    scene.put_footprint("FIXED", "OLDNAME.step", pads=("1", "2", "3"))  # edited in KiCad while the window was open
    before = scene.snapshot()

    result = scene.apply(rp, name="never")

    assert not result.ok and [i.code for i in result.issues] == ["replace.in_use_now"]
    assert scene.snapshot() == before and not (scene.tmp / "never").exists()


def test_the_install_is_undone_when_a_3d_model_of_the_kept_footprint_is_gone_afterwards(scene, monkeypatch):
    """The check after the write covers the models of a kept footprint too, not only one the package brought."""
    scene.install(mpn="OLDNAME", mpn_now=PART)
    scene.put_model("FIXED.step", OTHER_STEP)
    scene.put_footprint("FIXED", "FIXED.step", pads=("1", "2", "3"))
    rp = _keep_fixed(scene, units=2, model=NEW_STEP)
    (scene.models / "FIXED.step").unlink()
    before = scene.snapshot()

    result = scene.apply(rp)

    assert not result.ok and result.issues[0].code == "verify.model_missing"
    assert "FIXED.step" in result.issues[0].text
    assert scene.snapshot() == before


def test_a_model_only_the_vendor_text_of_the_new_footprint_names_stays(scene):
    """A package without a 3D model of its own whose footprint names a file of 3DModels: the part uses that file afterwards."""
    scene.install(mpn="OLDNAME", mpn_now=PART)
    members = [
        ("part.kicad_sym", vendor_symbol_lib(PART, props=DESCRIBED, units=2)),
        ("FP2.kicad_mod", vendor_footprint("FP2", pads=("1", "2", "3"), models=("${CUSTOM_3DMODEL_DIR}/OLDNAME.step",))),
    ]

    rp = build_replace_plan(
        scene.members_candidate(members), InstallOptions(library=LIB), scene.layout, ToolContext(), git=no_git()
    )

    assert not rp.plan.blocked, rp.plan.issues
    assert removed_names(rp) == ["FP.kicad_mod"]
    assert scene.apply(rp).ok and (scene.models / "OLDNAME.step").is_file()
