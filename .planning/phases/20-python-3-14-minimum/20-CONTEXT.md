# Phase 20: Python 3.14 Minimum - Context

**Gathered:** 2026-12-04
**Status:** Ready for planning

<domain>
## Phase Boundary

Python 3.14 becomes the one declared minimum of the tool repo: `pyproject.toml` declares it with the dependencies and the dev group, the README, CLAUDE.md, PROJECT.md and the User Guide say 3.14, and a test fails when they disagree. The Python 3.10 grammar check goes, and the undefined-name check that the G-13-1-a NameError created stays, rewritten for 3.14. Starting the app from source on an older Python shows a clear message naming the required version instead of a traceback. The code drops its 3.10-3.13 branches.

Not in this phase: the Windows installer and its bundled Python (Phase 21), any new feature.

</domain>

<decisions>
## Implementation Decisions

### The message on an older Python (PY-03, owner 2026-12-04)
- **D-01:** A start on a Python older than 3.14 prints one plain line to the console (stderr) that names the required version and the running one, for example `KiCad Library Manager needs Python 3.14 or newer; this is Python 3.12.4. Install Python 3.14 from python.org and start it again.` (planner may polish the wording, plain language, no traceback), shows the same sentence in a small Windows message box so a start without a console (double-click, `pythonw`) shows it too, and exits with a non-zero code (1). On other systems only the console line. The box uses the Windows API through `ctypes` (no PySide6 needed, it may be missing or too new for the old Python); any failure to show the box is ignored.
- **D-02:** The check runs in the entry point `kicad_lib_manager.py` before the package is imported, so the entry file itself must parse and run on old Pythons (no syntax newer than what those Pythons read; keep the check module tiny and free of package imports). Tests cover the check by faking the version (no second interpreter needed): message text, exit code, the box called on win32 and skipped elsewhere, a box failure ignored, 3.14 passing through. Tests never open a real message box.

### The undefined-name check (PY-02, owner 2026-12-04)
- **D-03:** Rewrite `tests/test_annotations_resolve.py` for 3.14 with the standard library's `annotationlib` (e.g. `annotationlib.get_annotations(obj, format=annotationlib.Format.VALUE)` or an equivalent that raises on an unbound name), keeping the import check of every module and the count guard; no new tool or dependency (no ruff). Drop the Python 3.10 grammar assertion. The test must still fail on a G-13-1-a kind of bug: a test (or a meta-test on a throwaway module) proves that an annotation naming an unbound class is caught.

### Python 3.10-3.13 branches (owner 2026-12-04)
- **D-04:** Remove every branch and workaround kept for Python older than 3.14 in the package, the scripts and the tests: the `sys.version_info >= (3, 12)` branches (collection.py, fsutil.py, scripts/catalog/wurth_to_catalog.py, scripts/split/*.py, tests/gitfixtures.py, tests/test_atomic_uat.py), the 3.10 StrEnum workaround in models.py (use `enum.StrEnum`, keeping every string and format output byte-for-byte the same), the `tomllib` importorskip / 3.10 notes in the tests and tests/README.md, and comments that justify code by 3.10-3.13 (e.g. tests/test_sexpr.py). Behaviour on 3.14 stays exactly the same.
- **D-05:** The User Guide's requirement line (`Python 3.10 or newer`, help_dialog.py ~100), README, CLAUDE.md and `.planning/PROJECT.md` (Constraints "Python 3.10+", the Context and Key Decisions lines about 3.10+ and `env-py311`) say Python 3.14. The `env-py311` venv of the main checkout no longer exists (checked 2026-12-04); PROJECT.md says so instead of "kept".

### pyproject.toml (PY-01)
- **D-06:** `pyproject.toml` gains a `[project]` table: name, version, description, `requires-python = ">=3.14"`, `dependencies` (PySide6 pinned as in requirements.txt) and a dev group (`[dependency-groups] dev` or `[project.optional-dependencies] dev`, planner's choice) holding the pytest pins of requirements-dev.txt. The existing `[tool.pytest.ini_options]` stays as it is. `requirements.txt` and `requirements-dev.txt` stay (README, CI and the hooks install from them); a test checks that the pins in pyproject and the requirements files agree, and that `requires-python`, the README and CLAUDE.md name the same minimum.

### Claude's Discretion
- The exact message wording within D-01's rules, the module that holds the version check (e.g. a tiny `kicad_lib_manager/_pyversion.py` imported without the package `__init__` side effects, or inline in the entry script), and the agreement test's location.
- Whether `[dependency-groups]` (PEP 735) or `[project.optional-dependencies]` carries the dev pins.
- The local `.claude/CLAUDE.md` (untracked) "Python 3.10+" constraint line may be updated in passing; it is not a deliverable.

### Reviewed Todos (not folded)
- `2026-12-04-set-path-variable-without-asking` and `2026-12-04-remove-library-clears-path-variable` matched by keyword only; they are catalog / path-variable features, not Python-version work. They stay pending.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and requirements
- `.planning/ROADMAP.md` § Phase 20: goal, success criteria 1-4, research flags and notes.
- `.planning/REQUIREMENTS.md`: PY-01, PY-02, PY-03.
- `.planning/research/PITFALLS.md` § Pitfall 31 (the lost annotation guard, docs that contradict pyproject) and the "Python 3.14 minimum" checklist line near the end.

### The bug the name check exists for
- `tests/test_annotations_resolve.py` (its docstring tells the G-13-1-a story) and `.planning/PROJECT.md` Key Decisions row about G-13-1-a.

### Docs that state the minimum
- `README.md` (line ~8), `CLAUDE.md` (Python Environment), `.planning/PROJECT.md` (Constraints, Context), `kicad_lib_manager/widgets/help_dialog.py` (~100), `tests/README.md` (~207).

### CI and installs
- `.github/workflows/ci.yml` (setup-python 3.14, installs requirements-dev.txt), `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/test_annotations_resolve.py`: imports every module (`pkgutil.walk_packages`), reads every annotation, has a MIN_OBJECTS count guard; the rewrite keeps that shape.
- `kicad_lib_manager.py`: a thin entry (`from kicad_lib_manager.startup import run`); the version check goes before that import.
- `app_icon.py` already calls a Windows API through `ctypes` guarded by `sys.platform == "win32"` (pattern for the message box).

### Established Patterns
- CRLF files (main_window.py, CLAUDE.md, help_dialog.py, models.py, library_scanner.py, kicad_files.py, widgets/library_table.py, most tests/test_main_window*.py) are edited with the Edit tool only.
- Docs tests pin CLAUDE.md and help phrases (tests/test_docs_split.py, tests/test_help_dialog.py).
- Tests never open a real modal box (the `dialogs` fixture and the conftest guards); a Windows message box called through ctypes must be patched the same way.

### Integration Points
- The version check sits before `startup.run`; nothing else in the app changes behaviour.

</code_context>

<specifics>
## Specific Ideas

- The owner's main use after Phase 21 is the installer, which bundles its own Python; the old-Python message mainly serves people who run the app from source.

</specifics>

<deferred>
## Deferred Ideas

None raised in this discussion.

</deferred>

---

*Phase: 20-python-3-14-minimum*
*Context gathered: 2026-12-04*
