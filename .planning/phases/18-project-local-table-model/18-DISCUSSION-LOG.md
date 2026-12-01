# Phase 18: Project-Local Table Model - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-01
**Phase:** 18-project-local-table-model
**Areas discussed:** Your existing global rows, Picking the project, What a project list holds, Telling the user

---

## Your existing global rows

| Option | Description | Selected |
|--------|-------------|----------|
| Leave them, warn | Never touch the global lists again; old projects keep working; warn on shadowing | ✓ |
| Offer a one-time clean-up | Previewed removal of the app's own global rows, with backup | |
| Keep global as a choice | Generate may still write global lists with a warning | |

| Option | Description | Selected |
|--------|-------------|----------|
| Refuse Generate, allow Restore | Global folder refused for Generate; Restore Backup still works; dropped from recents | ✓ |
| Refuse both | No write at all there | |
| Hide it entirely | Browse refuses the folder | |

## Picking the project

| Option | Description | Selected |
|--------|-------------|----------|
| Pick the .kicad_pro file | File picker on *.kicad_pro; row shows project name and folder | ✓ |
| Pick a folder, as today | Folder picker; row names the .kicad_pro found | |

| Option | Description | Selected |
|--------|-------------|----------|
| Refuse (no .kicad_pro) | Nothing written | ✓ |
| Warn, then write | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Refuse while it's open | Same rule as the catalog's KiCad-way writes | ✓ |
| Warn, then write | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Last project used | Empty with "Pick a KiCad project" when none; 10 recent projects | ✓ |
| Always empty | | |

## What a project list holds

| Option | Description | Selected |
|--------|-------------|----------|
| Read back from that project | New project: only Atomic_ ticked | ✓ |
| Keep the current ticks | | |
| Read back; new project = all ticked | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Footprints follow symbols | Existing rule, plus a split warning | ✓ |
| Strict pairs both ways | | |

| Option | Description | Selected |
|--------|-------------|----------|
| ${KICAD_LIB_GITHUB}/... as today | | ✓ |
| Absolute paths | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Row removed | Log names it; backup first | ✓ |
| Row kept, switched off | | |

## Telling the user

| Option | Description | Selected |
|--------|-------------|----------|
| In the Generate result | One amber line per Generate, silent with no clash | ✓ |
| Generate result + Destination row | | |
| Only when the paths differ | | |

| Option (multi-select) | Description | Selected |
|--------|-------------|----------|
| Destination row | Muted line or tooltip | ✓ |
| Generate result | Success line names the project | ✓ |
| User Guide section | "Project library lists" | ✓ |

## Claude's Discretion

- One shared project check for all three table writes (Generate, Install Part's table row, migration Generate); several .kicad_pro in one folder; exact wording; recents display; PCM_ rows not written into project lists.

## Deferred Ideas

- One-time clean-up of the app's old global rows (owner chose to leave them).
- Copying libraries into a project, client bundles, revisions (Reddit thread): later milestone.
- Todo 2026-11-27-path-variable-question-dialog: kept separate (owner).
