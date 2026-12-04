# Phase 19: Menu Regroup - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-04
**Phase:** 19-menu-regroup
**Areas discussed:** Library Catalog placement, KiCad Path Variables with nothing to change, variables covered

Carried in as locked owner decisions: the 2026-11-13 layout (ROADMAP Phase 19 notes) and the Settings menu of 2026-12-02 (Library Folder submenu, Set KiCad Footprint Path, the new KiCad Path Variables..., Pin Atomic Libraries in KiCad), which folds the todo 2026-11-27-path-variable-question-dialog.

---

## Library Catalog placement

| Option | Description | Selected |
|--------|-------------|----------|
| Libraries menu | With Rescan and the atomic tools: it adds, updates and removes libraries in the collection | ✓ |
| File menu | Right under Import Part...: both bring new parts or libraries in | |

**User's choice:** Libraries menu

---

## KiCad Path Variables... when nothing would change

| Option | Description | Selected |
|--------|-------------|----------|
| Table with a Close button | Same dialog, Now equal to After, `KiCad already uses these folders.`, only Close | ✓ |
| Short information box | One line `KiCad already uses the folders of this library collection.` with OK | |

**User's choice:** Table with a Close button

---

## Variables covered

| Option | Description | Selected |
|--------|-------------|----------|
| Collection + catalog libraries | KICAD_LIB_GITHUB, CUSTOM_3DMODEL_DIR and the variable of every library installed from the app's catalog | ✓ |
| Collection only | Only KICAD_LIB_GITHUB and CUSTOM_3DMODEL_DIR | |

**User's choice:** Collection + catalog libraries

---

## Claude's Discretion

- The dialog's widget structure, elide width and Mono font within the confirmed layout.
- One shared entry point for the on-demand item and the automatic offers.
- Menu object names and the menu-walking test helper.

## Deferred Ideas

None.
