---
phase: 20-python-3-14-minimum
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - kicad_lib_manager.py
  - kicad_lib_manager/_pyversion.py
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/fsutil.py
  - kicad_lib_manager/importer/package.py
  - kicad_lib_manager/models.py
  - pyproject.toml
  - scripts/catalog/wurth_to_catalog.py
  - scripts/split/build_tool_repo.py
  - scripts/split/cutover_collection.py
  - tests/conftest.py
  - tests/gitfixtures.py
  - tests/test_annotations_resolve.py
  - tests/test_python_minimum.py
  - tests/test_manifests.py
findings:
  critical: 0
  warning: 1
  info: 2
  total: 3
status: issues_found
---

# Phase 20: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 15
**Status:** issues_found

## Summary

I reviewed the diff since `14f909c` for all 15 files, with the full file read for context. I also ran
`tests/test_python_minimum.py`, `tests/test_annotations_resolve.py` and `tests/test_manifests.py` serially (53 passed)
and ran the pre-publish scan on the tree (clean). The structural fallow block was not provided.

I checked the phase's special points one by one.

- **Version guard on old Pythons.** `kicad_lib_manager/_pyversion.py` and `kicad_lib_manager.py` use only `sys` and a
  lazy `ctypes` import. They have no f-strings, annotations or keyword-only parameters, and they are pure ASCII.
  `kicad_lib_manager/__init__.py` is a zero-byte file, so importing `_pyversion` runs nothing else. A subprocess
  test pins that no other app or PySide6 module loads. The `require()` call comes before the deferred
  `from kicad_lib_manager.startup import run`, and the entry test pins that order. `show_box` is looked up at call
  time, so the conftest guard really intercepts it. I found no defect here.
- **Annotation gate.** `annotationlib.get_annotations(..., format=Format.VALUE)` does raise on unbound names. The
  throwaway-module meta-test proves it for a plain class attribute, a method, a property, a static method, a class
  method, a nested class, a dataclass field, a function, a module variable, a name under `TYPE_CHECKING` and
  `os.NoSuchThing` (an `AttributeError`). On the real package the gate examines 4152 objects across 112 modules,
  against a floor of 2000, and a separate test fails on any module that does not import. One coverage hole is
  described in WR-01.
- **`rmtree(onexc=...)`.** All six callbacks (`collection._force_remove`, `fsutil._clear_read_only`,
  `gitfixtures._force_remove`, the two script `_force_remove` functions, `build_tool_repo.force_remove`, and the
  `clear` function in `test_atomic_uat.py`) ignore their third argument. The switch from the `exc_info` tuple to the
  exception instance therefore changes nothing. No file still uses `onerror` or `version_info` outside the guard.
  The `sys` imports were removed only where `sys` is no longer used (`collection.py`, `cutover_collection.py`,
  `test_atomic_uat.py`), and I found no leftover `sys.` reference.
- **`Severity(StrEnum)`.** I compared the old `(str, Enum)` class with the new one over `str`, `format`, f-strings
  with and without a spec, `%s`, `%r`, `json.dumps` of a value and of a key, `hash`, `.value`, `.name`, string
  methods and `str.__str__`. Everything is byte-identical. Only `repr` differs, and only by the class name in a test
  stand-in (`Old` against `Severity`); the real repr is unchanged.
- **Line endings.** Every edited file is still fully CRLF. The pre-publish scan reports nothing.

No blocker was found. One warning and two info items follow.

## Warnings

### WR-01: The annotation gate skips callables wrapped by `functools.lru_cache`

**File:** `tests/test_annotations_resolve.py:46-58` (the `_members` helper) and `:65` (the `pending` seed)
**Issue:** The gate reads the annotations of an object only when `inspect.isfunction(obj)` or `inspect.isclass(obj)`
is true. A function wrapped by `functools.lru_cache` is neither (it is an `_lru_cache_wrapper`), so it is silently
left out. The package has one such object, `scan_cache._code_signature` (decorated with
`@functools.lru_cache(maxsize=None)`), whose `-> str` annotation is never read. If that annotation, or the
annotation of any later cached function, named an unbound class, the gate would pass and the G-13-1-a bug class
would come back only at the point where something reads the hint. The same applies to a method wrapped the same way
inside a class. The module docstring says the gate reads "every module, class, function, method", so this is a
hole in a stated guarantee, not just a nicety. I confirmed that the wrapped function carries annotations
(`{'return': str}`), so reading it through `__wrapped__` works.
**Fix:** Unwrap before the type test, in both places that decide what to collect:
```python
def _unwrapped(value):
    # functools.lru_cache / wraps keep the original under __wrapped__; the wrapper has no annotations of its own
    return inspect.unwrap(value) if hasattr(value, "__wrapped__") else value
```
Apply it to the seed list (`vars(module).values()`) and to the values in `_members`, then keep the existing
`__module__` filter. Add a case with a cached function and an unbound name to `BAD_SOURCE` so the meta-test covers it.

## Info

### IN-01: The old-syntax check does not flag three Python 3.9-era constructs

**File:** `tests/test_python_minimum.py:238-263` (`_old_syntax_problems`)
**Issue:** The check parses with `feature_version=(3, 7)` and adds its own node checks. I fed it constructs that
Python 3.6 to 3.8 cannot read, and it reports nothing for three of them: a parenthesised `with (a as f, b as g):`,
a starred expression in a `return` (`return 1, *a`), and an arbitrary decorator expression (`@a[0]`). All three need
Python 3.9 or newer, while the phase brief and the guard's own docstring promise a file that old Pythons can parse.
Today the guard files use none of them, so nothing is broken, but a future edit of the entry file could add one
and the test would still pass. It does catch t-strings, `type` statements, `except*`, type parameters, `match`,
positional-only parameters, unparenthesised multi-`except` and f-strings.
**Fix:** Either state in the test docstring that the check is best effort and lists what it covers, or add a small
node check for `ast.With` items that start on a parenthesised line and for `ast.Starred` inside `ast.Return`.
A second `ast.parse` with `feature_version=(3, 6)` does not help (it behaves the same), so node checks are the only route.

### IN-02: The test pins the project version to a literal

**File:** `tests/test_python_minimum.py:376`
**Issue:** `assert project["version"] == "3.0.0"` makes this test fail on the next legitimate version bump, which
has nothing to do with the Python minimum this test is about. Nothing else in the repository reads the version, so
the literal guards no consistency between two places.
**Fix:** Assert only that the version is a non-empty PEP 440 style string, for example
`assert re.fullmatch(r"\d+\.\d+\.\d+", project["version"])`.

---

_Reviewed: 2026-12-05_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_

## Disposition (2026-12-05)

| Finding | Outcome | Commit |
|---------|---------|--------|
| WR-01 | Fixed: the gate unwraps decorator wrappers through `__wrapped__` (`_candidate`), so `scan_cache._code_signature` is now read (4153 objects examined, none failing); the meta-test holds a cached function (`MissingK`) and a cached method (`MissingL`). | 06550c9 |
| IN-01 | Fixed: the old-syntax check flags a `with` of several items, a starred return and a decorator expression; three new snippets in `test_old_syntax_check_catches_new_syntax`. | 06550c9 |
| IN-02 | Fixed: the pyproject test checks the version's form (`\d+\.\d+\.\d+`) instead of the literal. | 06550c9 |

Quick suite after the fixes: 6416 passed, 4 skipped.
