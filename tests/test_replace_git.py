"""Replace Part on real git (Phase 22, plan 09, PART-01; D-09 to D-11, D-16): replace a part, then commit the replace.

Every test builds a real git repository, so each is marked slow. The collection is the one the owner's hand test
made (gitfixtures.make_new_collection): LM358N_NOPB and LM324N share a library file, each with its own footprint
and 3D model. LM324N is then given a footprint and a 3D model under other names (the owner's wrong first import),
and a corrected package for it is imported over it.
"""

from datetime import date
from pathlib import Path

import pytest
from customfixtures import ATOMIC_FOOTPRINTS, atomic_lib, atomic_part
from gitfixtures import AMPLIFIER_LIBRARY, GIT, make_new_collection, plan_of, requires_git
from installfixtures import ATOMIC_PROPS, vendor_footprint, vendor_symbol_lib
from zipfixtures import STEP_BYTES, make_zip

from kicad_lib_manager import kicad_files
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.commit_plan import build_commit_plan, default_message
from kicad_lib_manager.importer.detect import detect_candidate
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.package import open_package
from kicad_lib_manager.importer.plan import InstallOptions, ToolContext
from kicad_lib_manager.importer.replace import build_replace_plan

pytestmark = [pytest.mark.slow, requires_git]

REPO_ROOT = Path(__file__).resolve().parent.parent
LIBRARY_REL = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
OLD_FOOTPRINT_REL = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/LM324N.kicad_mod"
NEW_FOOTPRINT_REL = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/SOIC-14.kicad_mod"
OLD_MODEL_REL = "3DModels/LM324N_old.step"
NEW_MODEL_REL = "3DModels/LM324N.step"
FIRST_PART_RELS = (
    LIBRARY_REL,
    f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/LM324N.kicad_mod",
    OLD_MODEL_REL,
    "Symbols/Atomic_Regulator_Linear.kicad_sym",
    f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/MCP1703T-1202E_CB.kicad_mod",
    "3DModels/MCP1703T-1202E_CB.step",
)
NEW_STEP = STEP_BYTES.replace(b"test", b"corrected")


def _ctx() -> GitContext:
    return GitContext(Path(GIT))


def _wrong_first_import(repos, *, commit: bool = True) -> None:
    """Give LM324N the 3D model LM324N_old.step (its footprint links it) and, when asked, commit every part."""
    custom = repos.custom
    (custom / "3DModels" / "LM324N.step").rename(custom / OLD_MODEL_REL)
    (custom / OLD_FOOTPRINT_REL).write_bytes(vendor_footprint("LM324N", models=("${CUSTOM_3DMODEL_DIR}/LM324N_old.step",)))
    if commit:
        outcome = commit_step.run_commit(plan_of(repos, list(FIRST_PART_RELS)), "Add the other parts", False, git=_ctx())
        assert outcome.committed and not outcome.failed, outcome.issues


def _corrected_package(tmp_path):
    """A package for LM324N: one more pin than the installed part, another footprint name, another 3D model."""
    members = [
        ("LM324N.kicad_sym", vendor_symbol_lib("LM324N", version=20251024, units=2, props=ATOMIC_PROPS)),
        ("SOIC-14.kicad_mod", vendor_footprint("SOIC-14", pads=("1", "2", "3", "4"))),
        ("LM324N.step", NEW_STEP),
    ]
    folder = tmp_path / "downloads"
    folder.mkdir()
    return open_package(make_zip(folder / "LM324N.zip", members), REPO_ROOT)


def test_replace_a_wrong_part_and_commit_it(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    _wrong_first_import(repos)
    custom = repos.custom
    layout = RepoLayout.for_repo(root)
    originals = {rel: (custom / rel).read_bytes() for rel in (LIBRARY_REL, OLD_FOOTPRINT_REL, OLD_MODEL_REL)}
    first_part = kicad_files.block_text(
        kicad_files.parse_bytes(originals[LIBRARY_REL], "l").source.text,
        kicad_files.find_symbol(kicad_files.parse_bytes(originals[LIBRARY_REL], "l").root, "LM358N_NOPB").node,
    )

    with _corrected_package(tmp_path) as package:
        candidate, _ = detect_candidate(package)
        rp = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), layout, ToolContext(), git=_ctx())
        plan = rp.plan

        assert not plan.blocked, plan.issues
        assert not plan.is_noop and plan.is_replace
        assert rp.info.part == "LM324N" and rp.info.uncommitted is False and rp.info.kept == ()
        assert [path.name for path in rp.info.removed] == ["LM324N.kicad_mod", "LM324N_old.step"]
        assert plan.footprint_link == f"{ATOMIC_FOOTPRINTS}:SOIC-14" and plan.model_file == "LM324N.step"

        result = apply_plan(plan, backup_root=tmp_path / "backups")
        assert result.ok, result.issues
        cplan = build_commit_plan(result, plan, vendor_label="Ultra Librarian", today=date(2026, 12, 7))

    # one LM324N in the library, with the new block; the other part byte for byte as before
    loaded = kicad_files.parse_bytes((custom / LIBRARY_REL).read_bytes(), "library")
    names = [ref.name for ref in kicad_files.find_symbols(loaded.root)]
    assert names == ["LM358N_NOPB", "LM324N"]
    new_block = kicad_files.block_text(loaded.source.text, kicad_files.find_symbol(loaded.root, "LM324N").node)
    assert f"{ATOMIC_FOOTPRINTS}:SOIC-14" in new_block and "Texas Instruments" in new_block
    assert kicad_files.block_text(loaded.source.text, kicad_files.find_symbol(loaded.root, "LM358N_NOPB").node) == first_part
    # the new footprint and 3D model are there, the old ones are gone, and the old files are in the backup
    assert (custom / NEW_FOOTPRINT_REL).is_file() and (custom / NEW_MODEL_REL).read_bytes() == NEW_STEP
    assert not (custom / OLD_FOOTPRINT_REL).exists() and not (custom / OLD_MODEL_REL).exists()
    saved = {path.name: path.read_bytes() for path in result.backup_dir.iterdir()}
    assert saved == {
        f"{AMPLIFIER_LIBRARY}.kicad_sym_backup_1": originals[LIBRARY_REL],
        "LM324N.kicad_mod_backup_1": originals[OLD_FOOTPRINT_REL],
        "LM324N_old.step_backup_1": originals[OLD_MODEL_REL],
    }

    assert default_message(cplan) == (
        "Replace LM324N in Atomic_Amplifier_Operational\n"
        "\n"
        "Symbol: LM324N\n"
        f"Footprint: {ATOMIC_FOOTPRINTS}:SOIC-14\n"
        "3D model: LM324N.step\n"
        "Removed: LM324N.kicad_mod, LM324N_old.step\n"
        "\n"
        "Import-Vendor: Ultra Librarian\n"
        "Import-Package: LM324N.zip\n"
        "Import-Date: 2026-12-07"
    )
    assert {f.rel: f.deleted for f in cplan.files} == {
        LIBRARY_REL: False,
        NEW_FOOTPRINT_REL: False,
        NEW_MODEL_REL: False,
        OLD_FOOTPRINT_REL: True,
        OLD_MODEL_REL: True,
    }
    probe = commit_step.probe_commit(cplan, git=_ctx())
    assert probe.state == "ready", (probe.state, probe.reason, probe.issues)
    outcome = commit_step.run_commit(cplan, default_message(cplan), False, expected_branch=probe.branch, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues
    # the commit holds exactly those changes
    changes = repos.git(custom, "show", "--name-status", "--no-renames", "--format=", "HEAD").split("\n")
    assert sorted(line for line in changes if line) == sorted(
        [
            f"M\t{LIBRARY_REL}",
            f"A\t{NEW_FOOTPRINT_REL}",
            f"A\t{NEW_MODEL_REL}",
            f"D\t{OLD_FOOTPRINT_REL}",
            f"D\t{OLD_MODEL_REL}",
        ]
    )
    assert repos.git(custom, "log", "-1", "--format=%s").strip() == "Replace LM324N in Atomic_Amplifier_Operational"
    left = {line[3:] for line in repos.git(custom, "status", "--porcelain", "--untracked-files=all").splitlines()}
    assert left == {".gitignore", "README.md", "Symbols/.gitkeep", "3DModels/.gitkeep", f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/.gitkeep"}


def test_an_installed_part_that_was_never_committed_says_so(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    _wrong_first_import(repos, commit=False)
    layout = RepoLayout.for_repo(root)

    with _corrected_package(tmp_path) as package:
        candidate, _ = detect_candidate(package)
        rp = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), layout, ToolContext(), git=_ctx())

        assert not rp.plan.blocked, rp.plan.issues
        assert rp.info.uncommitted is True


def test_the_first_part_of_the_library_is_not_replaced_by_a_package_for_another_part(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    layout = RepoLayout.for_repo(root)
    members = [
        ("LM324N.kicad_sym", vendor_symbol_lib("LM2904", version=20251024, props=ATOMIC_PROPS)),
        ("LM2904.kicad_mod", vendor_footprint("LM2904")),
        ("LM2904.step", STEP_BYTES),
    ]
    folder = tmp_path / "downloads"
    folder.mkdir()
    atomic = atomic_lib((atomic_part("LM358N_NOPB"),))

    with open_package(make_zip(folder / "LM2904.zip", members), REPO_ROOT) as package:
        candidate, _ = detect_candidate(package)
        rp = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), layout, ToolContext(), git=_ctx())

    # a new part: the plain import plan, nothing to replace, nothing to remove
    assert not rp.plan.is_replace and rp.plan.installed_symbols == () and rp.info.removed == ()
    assert atomic and rp.info.part == "LM2904"
