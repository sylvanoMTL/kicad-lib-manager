"""No delete and no replace takes a file away from a part, over many small random collections (plan 22-27, T-22-67).

Each collection is made from a seed: a few parts in several libraries (one of them in a subfolder) that share
footprints and 3D models, some built on another part (`extends`), footprints in two footprint libraries and in a nested
one, and 3D models named in every path form KiCad reads, with variables of the user's own among them. Files of the same
name also lie outside Custom (KiCad's folder, a catalog library, the user's disk).

The judge of these tests does not use the app's own rule (importer.usage). It knows what every variable is set to and
follows each link the way KiCad does, to a file on the disk. After every step:

- every part that remains has every file it had before, with the same content;
- the replaced part has its footprint and every 3D model that footprint names.

No git, no network and no window.
"""

import os
import random
import re
from collections import Counter
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path

import pytest
from collectionfixtures import recording_git
from customfixtures import atomic_lib, atomic_part
from installfixtures import vendor_footprint, vendor_symbol_lib
from zipfixtures import STEP_BYTES, make_zip

from kicad_lib_manager import kicad_files
from kicad_lib_manager.importer import usage
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.delete_part import apply_delete, plan_delete
from kicad_lib_manager.importer.detect import detect_candidate
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.package import open_package
from kicad_lib_manager.importer.plan import InstallOptions, Resolution, ToolContext
from kicad_lib_manager.importer.replace import build_replace_plan
from kicad_lib_manager.models import Issue

REPO_ROOT = Path(__file__).resolve().parent.parent
SHARED = "Atomic_Footprints"
OLD = "Old_Footprints"
MODELS = ("M0.step", "M1.STEP", "M2.wrl", "sub/M0.step")
FOOTPRINTS = ("F0", "F1", "F2", "F3", "F4", "F5", "F6")
CANONICAL = "${CUSTOM_3DMODEL_DIR}/"

# Every form names the same file of Custom/3DModels; {d} is its folder below 3DModels with a slash, {n} its name
CUSTOM_FORMS = (
    "${CUSTOM_3DMODEL_DIR}/{d}{n}",
    "$(CUSTOM_3DMODEL_DIR)/{d}{n}",
    "%CUSTOM_3DMODEL_DIR%/{d}{n}",
    "$CUSTOM_3DMODEL_DIR/{d}{n}",
    "${CUSTOM_3DMODEL_DIR}/./{d}{n}",
    "${CUSTOM_3DMODEL_DIR}/none/../{d}{n}",
    "${CUSTOM_3DMODEL_DIR}/../3DModels/{d}{n}",
    "${CUSTOM_3DMODEL_DIR}\\{d}{n}",
    "${KICAD_LIB_GITHUB}/Custom/3DModels/{d}{n}",
    "$(KICAD_LIB_GITHUB)/ThirdParty/../Custom/3DModels/{d}{n}",
    "${MY_MODELS}/{d}{n}",
    "$(MY_CUSTOM)/3DModels/{d}{n}",
    "${KIPRJMOD}/../collection/Custom/3DModels/{d}{n}",
    "${WE_3DMODEL_DIR}/../../../Custom/3DModels/{d}{n}",
    "{absolute}/{d}{n}",
)
# The same file name somewhere else: these footprints do not use Custom's file
OUTSIDE_FORMS = (
    "${KICAD9_3DMODEL_DIR}/Package.3dshapes/{n}",
    "${WE_3DMODEL_DIR}/{n}",
    "${CUSTOM_3DMODEL_DIR}/missing/{n}",
)
_VARIABLE_RE = re.compile(r"\$\{(\w+)\}|\$\((\w+)\)|%(\w+)%|\$(\w+)")


@pytest.fixture(autouse=True)
def _fresh_cache():
    usage._cache.clear()
    yield
    usage._cache.clear()


def no_git():
    git, _ = recording_git({"rev-parse": (128, "")})
    return git


def _swap_case(rng: random.Random, text: str) -> str:
    return rng.choice((text, text, text.lower(), text.upper()))


@lru_cache(maxsize=4096)
def _models_in(data: bytes) -> tuple[str, ...]:
    loaded = kicad_files.parse_bytes(data, "footprint")
    return tuple(model.path for model in kicad_files.find_models(kicad_files.footprint_name(loaded.root).node))


class World:
    """One random collection and the judge that knows what its variables are set to."""

    def __init__(self, tmp_path: Path, rng: random.Random):
        self.rng = rng
        self.tmp = tmp_path
        self.root = tmp_path / "collection"
        self.layout = RepoLayout.for_repo(self.root)
        self.variables = {
            "CUSTOM_3DMODEL_DIR": self.layout.models_dir,
            "KICAD_LIB_GITHUB": self.root,
            "MY_MODELS": self.layout.models_dir,
            "MY_CUSTOM": self.layout.custom_dir,
            "KIPRJMOD": tmp_path / "project",
            "KICAD9_3DMODEL_DIR": tmp_path / "kicad" / "3dmodels",
            "WE_3DMODEL_DIR": self.root / "ThirdParty" / "WurthElektronik" / "3dmodels",
        }
        self.pretties = (
            self.layout.footprints_dir / f"{SHARED}.pretty",
            self.layout.footprints_dir / f"{OLD}.pretty",
            self.layout.custom_dir / "Nested" / "Mine.pretty",
        )
        for folder in (self.layout.symbols_dir / "more", *self.pretties, self.layout.models_dir / "sub"):
            folder.mkdir(parents=True)
        for name in MODELS:
            (self.layout.models_dir / name).write_bytes(STEP_BYTES + name.encode())
        # Every 3D model is shared by about two footprints, the first in the app's own form so that it can be deleted at
        # all; most footprints have one part. A rule that misses one user then takes a file away in many collections.
        self.links: list[str] = []
        for index, name in enumerate(FOOTPRINTS):
            pretty = rng.choice((self.pretties[0], self.pretties[0], self.pretties[0], self.pretties[0], *self.pretties[1:]))
            self.put_footprint(pretty, name, MODELS[index % len(MODELS)], plain=index < len(MODELS) or rng.random() < 0.4)
        self._unlinked = rng.sample(self.links, len(self.links))
        self.libraries = (
            self.layout.symbols_dir / "Atomic_Analog.kicad_sym",
            self.layout.symbols_dir / "Atomic_Transistor_FET.kicad_sym",
            self.layout.symbols_dir / "more" / "Atomic_Analog.kicad_sym",
        )
        for index, path in enumerate(self.libraries):
            self.put_library(path, index)

    def model_text(self, model: str | None = None, *, plain: bool = False) -> str:
        """A path that names a model of Custom in one of the forms, or a file of that name elsewhere."""
        rng = self.rng
        folder, slash, name = (model or rng.choice(MODELS)).rpartition("/")
        form = CUSTOM_FORMS[0] if plain else rng.choice((*CUSTOM_FORMS, *CUSTOM_FORMS, *OUTSIDE_FORMS))
        shown = name if plain or rng.random() < 0.8 else _swap_case(rng, name)
        return form.replace("{absolute}", self.layout.models_dir.as_posix()).replace("{d}", folder + slash).replace("{n}", shown)

    def put_footprint(self, pretty: Path, name: str, model: str, *, plain: bool) -> None:
        texts = [self.model_text(model, plain=plain)]
        if self.rng.random() < 0.15:
            texts.append(self.model_text())
        (pretty / f"{name}.kicad_mod").write_bytes(vendor_footprint(name, models=tuple(texts)))
        self.links.append(f"{pretty.name[: -len('.pretty')]}:{name}")

    def next_link(self) -> str:
        """A footprint no part links yet while there is one, else any: most footprints get one part, some get several."""
        return self._unlinked.pop() if self._unlinked and self.rng.random() < 0.85 else self.rng.choice(self.links)

    def put_library(self, path: Path, index: int) -> None:
        rng = self.rng
        parts = []
        for number in range(rng.randint(2, 3)):
            name = f"P{index}{number}"
            link = self.next_link()
            parts.append(atomic_part(name, replace={"Footprint": link if rng.random() < 0.7 else _swap_case(rng, link)}))
            if rng.random() < 0.15:
                drop = ("Footprint",) if rng.random() < 0.6 else ()
                parts.append(atomic_part(f"{name}X", replace={"Footprint": rng.choice(self.links)}, drop=drop, extends=name))
        path.write_bytes(atomic_lib(tuple(parts)))

    # -- the judge ------------------------------------------------------------------------------------------------

    def _files_below(self) -> dict[str, Path]:
        found = (path for path in self.tmp.rglob("*") if path.is_file())
        return {os.path.normpath(path).casefold(): path for path in found}

    def model_file(self, text: str) -> str:
        """Where KiCad looks for a model path, with the variables as this collection's user set them."""
        expanded = _VARIABLE_RE.sub(lambda m: str(self.variables[next(g for g in m.groups() if g)]), text.replace("\\", "/"))
        return os.path.normpath(expanded).casefold()

    def parts(self) -> dict[tuple[Path, str], dict[Path, bytes]]:
        """(library file, part) -> the files on the disk the part uses: its footprint and the models the footprint names."""
        files = self._files_below()
        pretties = {path.name[: -len(".pretty")].casefold(): path for path in self.pretties}
        found: dict[tuple[Path, str], dict[Path, bytes]] = {}
        for library in self.libraries:
            if not library.exists():
                continue
            loaded = kicad_files.parse_bytes(library.read_bytes(), library.name)
            symbols = {ref.name: ref for ref in kicad_files.find_symbols(loaded.root)}
            for name, ref in symbols.items():
                current = ref
                prop = kicad_files.find_property(current.node, "Footprint")
                while prop is None and kicad_files.extends_name(current.node) is not None:
                    current = symbols[kicad_files.extends_name(current.node)]
                    prop = kicad_files.find_property(current.node, "Footprint")
                stem, _, footprint = prop.value.partition(":")
                folder = pretties.get(stem.casefold())
                path = files.get(os.path.normpath(folder / f"{footprint}.kicad_mod").casefold()) if folder else None
                used = {path} if path is not None else set()
                if path is not None:
                    used.update(files[key] for key in map(self.model_file, self.models_of(path)) if key in files)
                found[(library, name)] = {item: item.read_bytes() for item in used}
        return found

    @staticmethod
    def models_of(footprint: Path) -> tuple[str, ...]:
        return _models_in(footprint.read_bytes())

    def check_the_others(self, before, gone: tuple[Path, str], what: str) -> None:
        after = self.parts()
        assert set(before) - set(after) <= {gone}, what
        for key, files in before.items():
            if key == gone:
                continue
            lost = {path.name for path, data in files.items() if after[key].get(path) != data}
            assert not lost, f"{what}: {key[1]} of {key[0].name} lost {sorted(lost)}"


def _delete_everything(world: World, seen: Counter) -> None:
    """Delete the parts one after the other in a random order; the parts others are built on go when their turn comes again."""
    for step in range(40):
        before = world.parts()
        if not before:
            break
        library, name = world.rng.choice(sorted(before, key=str))
        rel = library.relative_to(world.layout.custom_dir).as_posix()
        plan = plan_delete(world.layout, rel, name, git=no_git())
        if isinstance(plan, Issue):
            assert plan.code == "delete.base", plan
            seen["refused"] += 1
            continue
        result = apply_delete(plan, backup_root=world.tmp.parent / "bk" / world.tmp.name)
        assert result.ok, result.issues
        world.check_the_others(before, (library, name), f"deleting {name}")
        seen["deleted"] += 1
        seen["files gone"] += len(result.removed)
        seen["files kept"] += len(plan.kept)


def _replace_some(world: World, seen: Counter, stack: ExitStack) -> None:
    """Replace parts of the two top libraries with random packages; a conflict with another part's file is skipped or renamed."""
    rng = world.rng
    for step in range(4):
        before = world.parts()
        own = sorted((key for key in before if key[0].parent == world.layout.symbols_dir), key=str)
        library, name = rng.choice(own)
        footprint = rng.choice((*FOOTPRINTS, f"N{step}"))
        models = [path.relative_to(world.layout.models_dir).as_posix() for path in before[(library, name)] if path.suffix != ".kicad_mod"]
        if models and rng.random() < 0.4:
            # the user drew a corrected footprint by hand, with the 3D model the part has, and keeps it with Skip
            footprint = f"C{step}"
            world.put_footprint(world.pretties[0], footprint, rng.choice(sorted(models)), plain=True)
        texts = (world.model_text(plain=True),) if rng.random() < 0.3 else ()
        members = [
            ("part.kicad_sym", vendor_symbol_lib(name, props={"MPN": name, "Description": "A corrected part"}, units=rng.choice((1, 2)))),
            ("FP.kicad_mod", vendor_footprint("FP", pads=("1", "2", "3"), models=texts)),
        ]
        if not texts or rng.random() < 0.5:
            members.append(("part.step", STEP_BYTES + str(step).encode()))
        folder = world.tmp.parent / "src" / world.tmp.name
        folder.mkdir(parents=True, exist_ok=True)
        package = stack.enter_context(open_package(make_zip(folder / f"pkg{step}.zip", members), REPO_ROOT))
        candidate, _ = detect_candidate(package)
        options = InstallOptions(library=library.stem, footprint_names={"FP": footprint}, manufacturer="Global Connector Technology", datasheet="https://example.com/x.pdf")
        made = build_replace_plan(candidate, options, world.layout, ToolContext(), git=no_git())
        choices: dict[str, Resolution] = {}
        for _ in range(3):
            still_open = made.plan.unresolved_conflicts
            if not still_open:
                break
            choices.update({conflict.key: Resolution(rng.choice(("skip", "skip", "rename"))) for conflict in still_open})
            options = InstallOptions(**{**_fields(options), "resolutions": choices})
            made = build_replace_plan(candidate, options, world.layout, ToolContext(), git=no_git())
        if made.plan.blocked:
            seen["refused"] += 1
            continue
        result = apply_plan(made.plan, backup_root=world.tmp.parent / "bk" / world.tmp.name)
        assert result.ok, result.issues
        what = f"replacing {name} with the footprint {made.plan.footprint_link}"
        world.check_the_others(before, (library, name), what)
        mine = world.parts()[(library, name)]
        footprints = [path for path in mine if path.suffix == ".kicad_mod"]
        assert len(footprints) == 1 and f"{footprints[0].parent.stem}:{footprints[0].stem}" == made.plan.footprint_link, what
        named = {world.model_file(text) for text in world.models_of(footprints[0])}
        assert named == {os.path.normpath(path).casefold() for path in mine if path != footprints[0]}, what
        seen["replaced"] += 1
        seen["footprint kept"] += made.plan.model_file is None
        seen["files gone"] += len(result.removed)
        seen["files kept"] += len(made.info.kept)


def _fields(options: InstallOptions) -> dict:
    return {name: getattr(options, name) for name in options.__dataclass_fields__}


def _run(tmp_path: Path, seeds: range) -> tuple[Counter, Counter]:
    deleted, replaced = Counter(), Counter()
    for seed in seeds:
        for kind in ("delete", "replace"):
            folder = tmp_path / f"{kind}{seed}"
            folder.mkdir()
            world = World(folder, random.Random(f"{kind}-{seed}"))
            try:
                if kind == "delete":
                    _delete_everything(world, deleted)
                else:
                    with ExitStack() as stack:
                        _replace_some(world, replaced, stack)
            except AssertionError as error:
                raise AssertionError(f"{kind} seed {seed}: {error}") from error
    return deleted, replaced


def test_the_judge_sees_a_file_that_was_taken(tmp_path):
    """The judge itself: a shared model that disappears is reported, and the forms really name the files of Custom."""
    world = World(tmp_path / "w", random.Random(1))
    for form in CUSTOM_FORMS:
        text = form.replace("{absolute}", world.layout.models_dir.as_posix()).replace("{d}", "sub/").replace("{n}", "M4.step")
        assert world.model_file(text) == os.path.normpath(world.layout.models_dir / "sub" / "M4.step").casefold(), form
    before = world.parts()
    key, path = next((key, path) for key, files in before.items() for path in files if path.parent.name == "3DModels")
    path.unlink()
    with pytest.raises(AssertionError, match="lost"):
        world.check_the_others(before, (path, "nobody"), "taking a model")
    assert key in before


@pytest.mark.parametrize("chunk", range(4))
def test_no_delete_and_no_replace_takes_a_file_away_from_a_part(tmp_path, chunk):
    deleted, replaced = _run(tmp_path, range(chunk * 8, chunk * 8 + 8))

    # the run did something: files went, files stayed for other parts, parts were replaced
    assert deleted["deleted"] > 20 and deleted["files gone"] > 20 and deleted["files kept"] > 10, deleted
    assert replaced["replaced"] > 8 and replaced["files gone"] > 2 and replaced["files kept"] > 2, replaced


@pytest.mark.slow
@pytest.mark.parametrize("chunk", range(8))
def test_no_delete_and_no_replace_takes_a_file_away_from_a_part_many_collections(tmp_path, chunk):
    deleted, replaced = _run(tmp_path, range(1000 + chunk * 20, 1020 + chunk * 20))

    assert deleted["deleted"] > 75 and deleted["files gone"] > 75, deleted
    assert replaced["replaced"] > 30 and replaced["files gone"] > 10 and replaced["footprint kept"] > 5, replaced
