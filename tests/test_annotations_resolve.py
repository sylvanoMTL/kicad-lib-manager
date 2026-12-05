"""Import and undefined-name gate over every module of the package (gap G-13-1-a).

Python 3.14 defers annotation evaluation (PEP 649/749), so an annotation naming a name that is never
bound (a missing import, an import kept under TYPE_CHECKING, a typo) never fails at import, only when
something reads it. This gate reads every annotation of every module, class, function, method,
property accessor and dataclass with annotationlib's VALUE format, which raises on such a name
(NameError, or AttributeError for module.Missing). The forward-reference and string formats never
raise and must not be used here. A reference to a class defined later in the same module is legal on
3.14 and is not flagged.

eval_str stays False on purpose: a module with `from __future__ import annotations`
(importer/migration/symbols.py, on purpose) keeps its hints as strings, which is not this bug class.
"""

import annotationlib
import importlib
import inspect
import pkgutil
import sys
from annotationlib import Format

import kicad_lib_manager

MIN_OBJECTS = 2000


def _module_names() -> list[str]:
    prefix = kicad_lib_manager.__name__ + "."
    names = [kicad_lib_manager.__name__]
    names += sorted(info.name for info in pkgutil.walk_packages(kicad_lib_manager.__path__, prefix=prefix))
    return names


def _import_all() -> tuple[list, list[str]]:
    """Import every module of the package, returning (modules, one failure line per broken module)."""
    modules = []
    failures = []
    for name in _module_names():
        try:
            modules.append(importlib.import_module(name))
        except Exception as exc:  # the message names every broken module at once
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
    return modules, failures


def _candidate(value):
    """The function or class to read for one namespace value, through decorator wrappers (functools.lru_cache, wraps);
    None when it is neither."""
    if callable(value) and hasattr(value, "__wrapped__"):
        try:
            value = inspect.unwrap(value)
        except ValueError:  # a wrapper chain that loops
            return None
    return value if inspect.isfunction(value) or inspect.isclass(value) else None


def _members(owner) -> list:
    """The functions and classes held by one class body: plain, static/class methods, property accessors, nested
    classes, decorated (cached or wrapped) functions."""
    found = []
    for value in vars(owner).values():
        if isinstance(value, (staticmethod, classmethod)):
            value = value.__func__
        if isinstance(value, property):
            found.extend(part for part in (value.fget, value.fset, value.fdel) if part is not None)
        elif (candidate := _candidate(value)) is not None:
            found.append(candidate)
    return found


def _read_annotations(module, failures: list[str]) -> int:
    """Read the annotations of the module and everything it defines with the VALUE format, which raises on a name
    that is never bound (NameError, or AttributeError for module.Missing); append one line per failure; return the
    count examined."""
    seen: set[int] = set()
    examined = 0
    pending = [module] + [obj for obj in map(_candidate, vars(module).values()) if obj is not None]
    while pending:
        obj = pending.pop()
        if id(obj) in seen or (not inspect.ismodule(obj) and getattr(obj, "__module__", None) != module.__name__):
            continue
        seen.add(id(obj))
        examined += 1
        try:
            annotationlib.get_annotations(obj, format=Format.VALUE)
        except Exception as exc:  # NameError for a missing name, AttributeError for module.Missing, anything else is a failure too
            label = "<module>" if inspect.ismodule(obj) else getattr(obj, "__qualname__", obj)
            failures.append(f"{module.__name__}.{label}: {type(exc).__name__}: {exc}")
        if inspect.isclass(obj):
            pending.extend(_members(obj))
    return examined


def _gate_problems(modules, minimum: int = MIN_OBJECTS) -> list[str]:
    """Every failure line over the modules, plus one line when the walk examined fewer than `minimum` objects."""
    failures: list[str] = []
    examined = sum(_read_annotations(module, failures) for module in modules)
    if examined < minimum:
        failures.append(f"only {examined} annotated objects examined; the module walk is broken")
    return failures


def _load(tmp_path, monkeypatch, name: str, source: str):
    """Write a throwaway module into tmp_path and import it; the module object stays valid after it leaves sys.modules."""
    (tmp_path / f"{name}.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    try:
        return importlib.import_module(name)  # imports fine on 3.14: that is exactly the hidden bug
    finally:
        sys.modules.pop(name, None)


# One unbound name per object, in every kind of object a package holds. It imports without error on 3.14.
BAD_SOURCE = '''
import functools
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import PurePath


class Holder:
    attr: MissingF = None

    def method_a(self, x: MissingA):
        return x

    def method_b(self) -> MissingB:
        return None

    @property
    def prop(self) -> MissingC:
        return None

    @staticmethod
    def static(x: MissingD):
        return x

    @classmethod
    def klass(cls, x: MissingE):
        return x

    class Inner:
        def inner_method(self, x: MissingG):
            return x

    def only_under_type_checking(self, p: PurePath):
        return p

    def attribute_error(self, t: os.NoSuchThing):
        return t

    @functools.lru_cache(maxsize=None)
    def cached_method(self, x: MissingL):
        return x


@dataclass
class Data:
    field: MissingH


def function(x: MissingI):
    return x


@functools.lru_cache(maxsize=None)
def cached(x: MissingK) -> str:
    return str(x)


modvar: MissingJ = 1
'''


def test_gate_catches_unbound_names(tmp_path, monkeypatch):
    module = _load(tmp_path, monkeypatch, "p20_bad_annotations", BAD_SOURCE)
    failures: list[str] = []
    _read_annotations(module, failures)
    text = "\n".join(failures)
    for token in (
        "MissingA",
        "MissingB",
        "MissingC",
        "MissingD",
        "MissingE",
        "MissingF",
        "MissingG",
        "MissingH",
        "MissingI",
        "MissingJ",
        "MissingK",
        "MissingL",
        "PurePath",
        "NoSuchThing",
    ):
        assert token in text, f"{token} not reported:\n{text}"
    attribute_lines = [line for line in failures if "NoSuchThing" in line]
    assert attribute_lines and all("AttributeError" in line for line in attribute_lines), text
    module_lines = [line for line in failures if "MissingJ" in line]
    assert module_lines and all("p20_bad_annotations.<module>" in line for line in module_lines), text


def test_every_module_imports():
    _, failures = _import_all()
    assert failures == [], "modules that fail to import:\n" + "\n".join(failures)


def test_every_annotation_resolves():
    modules, _ = _import_all()
    problems = _gate_problems(modules)
    assert problems == [], "annotations naming a name that is never bound (they fail when read):\n" + "\n".join(
        problems
    )


# A reference to the class itself, or to a class defined later in the module, is legal on 3.14.
GOOD_SOURCE = '''
class A:
    def same(self, other: A) -> A:
        return other

    def later(self, b: B) -> B:
        return b


class B:
    pass
'''


def test_gate_accepts_forward_and_self_references(tmp_path, monkeypatch):
    module = _load(tmp_path, monkeypatch, "p20_good_annotations", GOOD_SOURCE)
    failures: list[str] = []
    examined = _read_annotations(module, failures)
    assert failures == [], "\n".join(failures)
    assert examined >= 4


def test_gate_refuses_an_empty_walk():
    assert _gate_problems([]) == ["only 0 annotated objects examined; the module walk is broken"]
