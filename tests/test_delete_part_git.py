"""Delete Part on real git (Phase 22, plan 07, PART-02; D-14 to D-16): delete a part, then commit the deletion.

Every test builds a real git repository, so each is marked slow. The collection is the one the owner's hand test
made (gitfixtures.make_new_collection): LM358N_NOPB and LM324N share a library file, each with its own footprint
and 3D model.
"""

from datetime import date
from pathlib import Path

import pytest
from customfixtures import ATOMIC_FOOTPRINTS, atomic_lib, atomic_part
from gitfixtures import AMPLIFIER_LIBRARY, GIT, make_new_collection, plan_of, requires_git

from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.delete_part import apply_delete, delete_commit_plan, plan_delete
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.models import Issue

pytestmark = [pytest.mark.slow, requires_git]

LIBRARY_REL = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
FOOTPRINT_REL = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/LM324N.kicad_mod"
MODEL_REL = "3DModels/LM324N.step"
REGULATOR_RELS = (
    "Symbols/Atomic_Regulator_Linear.kicad_sym",
    f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/MCP1703T-1202E_CB.kicad_mod",
    "3DModels/MCP1703T-1202E_CB.step",
)


def _ctx() -> GitContext:
    return GitContext(Path(GIT))


def _commit_everything(repos) -> None:
    """Commit LM324N and the regulator part too, so every part of the collection is committed."""
    rels = [LIBRARY_REL, FOOTPRINT_REL, MODEL_REL, *REGULATOR_RELS]
    outcome = commit_step.run_commit(plan_of(repos, rels), "Add the other parts", False, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues


def test_delete_part_and_commit_it(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    _commit_everything(repos)
    custom = repos.custom
    layout = RepoLayout.for_repo(root)
    originals = {rel: (custom / rel).read_bytes() for rel in (LIBRARY_REL, FOOTPRINT_REL, MODEL_REL)}

    plan = plan_delete(layout, LIBRARY_REL, "LM324N", git=_ctx())

    assert not isinstance(plan, Issue), plan
    assert [row.what for row in plan.rows] == ["Symbol", "Footprint", "3D model"]
    assert plan.uncommitted is False
    assert plan.kept == () and not plan.last_part and plan.remaining == 1
    assert plan.footprint == f"{ATOMIC_FOOTPRINTS}:LM324N" and plan.model == "LM324N.step"

    result = apply_delete(plan, backup_root=tmp_path / "backups")

    assert result.ok, result.issues
    assert not (custom / FOOTPRINT_REL).exists() and not (custom / MODEL_REL).exists()
    # the library holds LM358N_NOPB exactly as it did before LM324N was added
    only_first = atomic_lib((atomic_part("LM358N_NOPB", replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:LM358N_NOPB"}),))
    assert (custom / LIBRARY_REL).read_bytes() == only_first
    # the backup folder holds the three originals, byte for byte
    saved = {path.name: path.read_bytes() for path in result.backup_dir.iterdir()}
    assert saved == {
        f"{AMPLIFIER_LIBRARY}.kicad_sym_backup_1": originals[LIBRARY_REL],
        "LM324N.kicad_mod_backup_1": originals[FOOTPRINT_REL],
        "LM324N.step_backup_1": originals[MODEL_REL],
    }

    cplan = delete_commit_plan(result, today=date(2026, 12, 7))

    assert cplan.message == (
        "Remove LM324N from Atomic_Amplifier_Operational\n\n"
        "Symbol: LM324N\n"
        f"Footprint: {ATOMIC_FOOTPRINTS}:LM324N\n"
        "3D model: LM324N.step"
    )
    assert {f.rel: f.deleted for f in cplan.files} == {LIBRARY_REL: False, FOOTPRINT_REL: True, MODEL_REL: True}
    probe = commit_step.probe_commit(cplan, git=_ctx())
    assert probe.state == "ready", (probe.state, probe.reason, probe.issues)
    outcome = commit_step.run_commit(cplan, cplan.message, False, expected_branch=probe.branch, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues
    changes = repos.git(custom, "show", "--name-status", "--format=", "HEAD").split("\n")
    assert sorted(line for line in changes if line) == sorted(
        [f"M\t{LIBRARY_REL}", f"D\t{FOOTPRINT_REL}", f"D\t{MODEL_REL}"]
    )
    assert repos.git(custom, "log", "-1", "--format=%s").strip() == "Remove LM324N from Atomic_Amplifier_Operational"
    # only the skeleton files of a new collection stay uncommitted; nothing of the delete is left over
    left = {line[3:] for line in repos.git(custom, "status", "--porcelain", "--untracked-files=all").splitlines()}
    assert left == {".gitignore", "README.md", "Symbols/.gitkeep", "3DModels/.gitkeep", f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/.gitkeep"}


def test_a_part_renamed_after_its_commit_can_be_deleted_and_committed(tmp_path):
    """22-REVIEW-2 WR-05: the last commit holds it under its old name, so the library file belongs in the commit."""
    repos, root = make_new_collection(tmp_path / "scene")
    _commit_everything(repos)
    library = repos.custom / LIBRARY_REL
    library.write_bytes(library.read_bytes().replace(b'"LM324N', b'"LM324_RENAMED').replace(b":LM324_RENAMED", b":LM324N"))
    plan = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, "LM324_RENAMED", git=_ctx())
    assert not isinstance(plan, Issue), plan
    result = apply_delete(plan, backup_root=tmp_path / "backups")
    assert result.ok, result.issues

    outcome = commit_step.run_commit(delete_commit_plan(result), "Remove it", False, git=_ctx())

    assert outcome.committed and not outcome.failed, outcome.issues
    changed = repos.git(repos.custom, "show", "--name-status", "--no-renames", "--format=", "HEAD").split()
    assert changed[::2] == ["D", "D", "M"] and set(changed[1::2]) == {LIBRARY_REL, FOOTPRINT_REL, MODEL_REL}


def test_delete_an_uncommitted_part(tmp_path):
    # LM324N was imported after the first commit and never committed: only the backup keeps it
    repos, root = make_new_collection(tmp_path / "scene")
    layout = RepoLayout.for_repo(root)

    plan = plan_delete(layout, LIBRARY_REL, "LM324N", git=_ctx())

    assert not isinstance(plan, Issue), plan
    assert plan.uncommitted is True
    # the committed part next to it is not uncommitted
    first = plan_delete(layout, LIBRARY_REL, "LM358N_NOPB", git=_ctx())
    assert not isinstance(first, Issue), first
    assert first.uncommitted is False
