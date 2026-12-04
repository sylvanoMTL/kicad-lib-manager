---
phase: 20-python-3-14-minimum
plan: 02
subsystem: testing
tags: [annotationlib, pep-649, undefined-name-gate, pytest, python-3.14]

requires:
  - phase: 20-01
    provides: "kicad_lib_manager/_pyversion.py, which the package walk imports like any module"
provides:
  - "tests/test_annotations_resolve.py: the 3.14 undefined-name gate (annotationlib Format.VALUE, module objects included, every Exception reported)"
  - "meta-tests on throwaway modules: one unbound name per object kind is reported; forward and self references pass; an empty walk fails"
affects: [20-03, 20-04, 20-05]

actuals:
  tokens: 2600
  tasks: 2
  commits: 2
plan_head_before: 3bd8d2f47596ddc3809fed3411dc8c9f4d675e0a
plan_head_after: 711af037cc0e942064c587a7f87de275f0cfe1c3

tech-stack:
  added: []
  patterns:
    - "Read annotations with annotationlib.get_annotations(obj, format=Format.VALUE): it raises on a name that is never bound, which the forward-reference and string formats never do"
    - "A throwaway module written to tmp_path and imported through _load (syspath_prepend, sys.modules popped in a finally) proves a gate catches the bug class"

key-files:
  created: []
  modified:
    - tests/test_annotations_resolve.py

key-decisions:
  - "eval_str stays False, so the deliberate string hints of importer/migration/symbols.py (from __future__ import annotations, untouched) are not evaluated"
  - "MIN_OBJECTS stays 2000 as a guard against a broken walk, not a ratchet; the real package examines 4153 objects now that module objects are counted"

requirements-completed: [PY-02]

coverage:
  - id: D1
    description: "Every annotation of every module of the package (module, classes, functions, methods, static/class methods, property accessors, nested classes, dataclasses with their generated __init__) is read with annotationlib Format.VALUE; the real package has zero failures"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_annotations_resolve.py#test_every_annotation_resolves"
        status: pass
      - kind: unit
        ref: "tests/test_annotations_resolve.py#test_every_module_imports"
        status: pass
    human_judgment: false
  - id: D2
    description: "A throwaway module that imports on 3.14 but hides one unbound name in each object kind (and a TYPE_CHECKING-only import and os.NoSuchThing) fails the gate, each name in a line naming the object and the exception type"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_annotations_resolve.py#test_gate_catches_unbound_names"
        status: pass
    human_judgment: false
  - id: D3
    description: "Forward and self references stay legal; an empty or truncated walk is a failure; the 3.10 grammar test is gone"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_annotations_resolve.py#test_gate_accepts_forward_and_self_references"
        status: pass
      - kind: unit
        ref: "tests/test_annotations_resolve.py#test_gate_refuses_an_empty_walk"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-12-04
status: complete
---

# Phase 20 Plan 02: Annotation Gate for Python 3.14 Summary

**The undefined-name gate now reads every annotation with annotationlib's raising VALUE format (modules included), proven on a throwaway module with an unbound name in every object kind; the Python 3.10 grammar check is gone.**

## Performance

- **Duration:** about 15 min
- **Completed:** 2026-12-04T20:36:13Z
- **Tasks:** 2 (tracer, then auto)
- **Files modified:** 1

## Accomplishments

- `_read_annotations` seeds the module object together with its functions and classes, reads with `annotationlib.get_annotations(obj, format=Format.VALUE)` and catches `Exception`, so a `NameError` and an `AttributeError` (`os.NoSuchThing`) are both reported as `module.label: ExceptionType: message`, the module object as `<module>`.
- `BAD_SOURCE` meta-test: 19 objects examined, 13 failure lines, one for each of the twelve tokens (the dataclass reports both `Data` and `Data.__init__`). Lines:
  `function: NameError MissingI`, `Data` and `Data.__init__`: `MissingH`, `Holder`: `MissingF`, `Holder.attribute_error: AttributeError: module 'os' has no attribute 'NoSuchThing'`, `Holder.only_under_type_checking: NameError PurePath`, `Holder.Inner.inner_method: MissingG`, `Holder.klass: MissingE`, `Holder.static: MissingD`, `Holder.prop: MissingC`, `Holder.method_b: MissingB`, `Holder.method_a: MissingA`, `<module>: MissingJ`.
- `_gate_problems(modules, minimum=MIN_OBJECTS)` returns the failure lines plus `only N annotated objects examined; the module walk is broken` for a short walk; `test_every_annotation_resolves` asserts it returns `[]`.
- On the real package the gate examined 4153 objects with zero failures (MIN_OBJECTS stays 2000).
- Deleted: `test_every_module_parses_as_python_3_10`, the `ast` import, `REPO_ROOT`, `PACKAGE_DIR`, `LAUNCHER` and the `pathlib` import; the docstring is rewritten for the 3.14 bug class (ASCII).

## Task Commits

1. **Task 1: tracer, VALUE-format reader and the BAD_SOURCE meta-test** - `b3dc05f` (test)
2. **Task 2: drop the 3.10 grammar test, forward-reference and empty-walk tests** - `711af03` (test)

**Plan metadata:** the docs commit that carries this file (docs: complete plan)

RED evidence for Task 1: on the old reader `test_gate_catches_unbound_names` failed because the `AttributeError` for `os.NoSuchThing` escaped `_read_annotations` (the old reader catches only `NameError` and never reads the module object); it passed after the reader was rewritten. Tracer feedback gate: the plan's `<verify>` carries only `<automated>`, so the test file was re-run end to end after the commit (4 passed), then expansion continued.

## Files Created/Modified

- `tests/test_annotations_resolve.py` - the rewritten gate and its meta-tests; stays CRLF (220 of 220 lines), edited only through the Edit tool.

## Decisions Made

- `kicad_lib_manager/importer/migration/symbols.py` keeps its deliberate `from __future__ import annotations` (FootprintsOutcome stays unimported by the layering rule); `eval_str` stays at its default so those string hints are not evaluated. The file is untouched.
- No tool or dependency was added (annotationlib is stdlib).

## Deviations from Plan

None - plan executed exactly as written.

Note on the TDD shape: both tasks are test-file-only, so each task is one `test(20-02)` commit that holds its test and the reader/gate code it exercises; RED for Task 1 was observed before the reader was changed (above), Task 2 added `_gate_problems` and its tests in the same step.

## Issues Encountered

None.

## Verification

- `tests/test_annotations_resolve.py tests/test_importer_layering.py` with `-n 0`: 19 passed.
- Quick gate `pytest -x -q --tb=short`: 6406 passed, 4 skipped (the 3 symlink-privilege skips of this Windows account and the real-KiCad-config corpus skip), 43 corpus tests deselected, 107.8 s.
- Acceptance greps of both tasks: all at their expected counts (VALUE read 1, `inspect.get_annotations` 0, `except Exception as exc` 2, FORWARDREF/STRING formats 0, `feature_version` 0, `import ast` 0, skip markers 0, `MIN_OBJECTS = 2000` kept, the future import in `symbols.py` kept, CRLF kept).
- `scripts/prepublish_scan.py --tree` on the changed file before each commit: clean.

## User Setup Required

None - no external service configuration required.

## Known Stubs

None.

## Next Phase Readiness

Ready for 20-03. The gate no longer guards 3.10 grammar, so any later plan that adds Python 3.14-only syntax cannot be flagged by this file.

## Self-Check: PASSED

- `tests/test_annotations_resolve.py` found; commits `b3dc05f` and `711af03` are ancestors of HEAD; the plan's two test commands pass.

---
*Phase: 20-python-3-14-minimum*
*Completed: 2026-12-04*
