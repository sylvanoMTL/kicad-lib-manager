"""Scratch Custom folders and Delete Part plans for the window tests (Phase 22, plan 18).

Every function builds under a folder the test owns. Git is a stand-in that never starts a process: "not a repository"
(the part counts as not committed) or a scripted answer that says the last commit holds the library as it is.
"""

from pathlib import Path

from collectionfixtures import recording_git
from customfixtures import atomic_lib, atomic_part
from installfixtures import vendor_footprint

from kicad_lib_manager.importer.delete_part import DeletePlan, plan_delete
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.models import Issue

SHARED = "Atomic_Footprints"
LIB = "Atomic_Amplifier_Operational"
STEP = b"ISO-10303-21;\nHEADER;\nENDSEC;\n"


def make_layout(root: Path) -> RepoLayout:
    layout = RepoLayout.for_repo(Path(root) / "collection")
    for folder in (layout.symbols_dir, layout.footprints_dir / f"{SHARED}.pretty", layout.models_dir):
        folder.mkdir(parents=True, exist_ok=True)
    return layout


def part(name: str, footprint: str | None = None, **kwargs):
    """An atomic part whose Footprint field is Atomic_Footprints:<footprint> (its own name by default)."""
    replace = {**kwargs.pop("replace", {}), "Footprint": f"{SHARED}:{footprint or name}"}
    return atomic_part(name, replace=replace, **kwargs)


def write_library(layout: RepoLayout, stem: str, *parts, folder: Path | None = None) -> Path:
    folder = folder if folder is not None else layout.symbols_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stem}.kicad_sym"
    path.write_bytes(atomic_lib(tuple(parts)))
    return path


def write_files(layout: RepoLayout, name: str) -> None:
    """The footprint and the 3D model of one part, named after it."""
    footprint = layout.footprints_dir / f"{SHARED}.pretty" / f"{name}.kicad_mod"
    footprint.write_bytes(vendor_footprint(name, models=(f"${{CUSTOM_3DMODEL_DIR}}/{name}.step",)))
    (layout.models_dir / f"{name}.step").write_bytes(STEP)


def rel(layout: RepoLayout, path: Path) -> str:
    return path.relative_to(layout.custom_dir).as_posix()


def not_a_repository():
    git, _ = recording_git({"rev-parse": (128, "")})
    return git


def committed_git(layout: RepoLayout, library: Path):
    """A git whose last commit holds the library file as it is now: every part of it counts as committed."""
    git, _ = recording_git({"rev-parse": (0, str(layout.custom_dir)), "cat-file": (0, library.read_text(encoding="utf-8"))})
    return git


def plan_of(layout: RepoLayout, library: Path, name: str, *, git=None) -> DeletePlan:
    found = plan_delete(layout, rel(layout, library), name, git=git or not_a_repository())
    assert not isinstance(found, Issue), found
    return found


def synthetic_plan(
    part: str = "LM324N",
    library: str = LIB,
    *,
    rows=None,
    kept=(),
    last_part: bool = False,
    uncommitted: bool = False,
    footprint: str = "",
    models=(),
) -> DeletePlan:
    """A DeletePlan built by hand (no disk): what the question reads, so any name or count can be shown."""
    from kicad_lib_manager.importer.delete_part import DeleteRow

    layout = RepoLayout.for_repo(Path("Collection"))
    lib_path = layout.symbols_dir / f"{library}.kicad_sym"
    shown = f"Custom/Symbols/{library}.kicad_sym"
    if rows is None:
        rows = [DeleteRow("Symbol", f"{part} in {shown}", lib_path)]
        if last_part:
            rows.append(DeleteRow("Library file", f"{shown} (it will be empty, so it is deleted too)", lib_path))
    return DeletePlan(
        layout=layout, library=library, rel_path=f"Symbols/{library}.kicad_sym", part=part, ops=(), rows=tuple(rows),
        kept=tuple(kept), last_part=last_part, remaining=0 if last_part else 1, uncommitted=uncommitted,
        footprint=footprint, model=models[0] if models else "", library_path=lib_path, models=tuple(models),
    )
