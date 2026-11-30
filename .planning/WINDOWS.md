---
schema_version: 1
open_count: 0
waived_count: 0
fixed_count: 3
total_count: 3
last_updated: 2026-11-30T17:12:19.607Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 17 | stub | kicad_lib_manager/widgets/catalog_dialog.py | 382 | Add by URL... button has no action yet (plan 17-13 attaches the Add by URL page) | fixed |  | 2026-11-27T10:53:39.885Z | 2026-11-27T11:36:59.995Z |
| 2 | 17 | stub | kicad_lib_manager/widgets/catalog_dialog.py | 1247 | is_job_running and holds_download answer False until plan 17-13 adds the catalog jobs | fixed |  | 2026-11-27T10:53:40.541Z | 2026-11-27T11:37:00.639Z |
| 3 | 17 | stub | kicad_lib_manager/widgets/catalog_dialog.py | 2638 | Update This Library and Remove This Library show and enable for rows KiCad's record holds (17-35), but their clicks return early until plan 17-36 wires the KiCad-way update and remove flows | fixed |  | 2026-11-30T16:46:13.528Z | 2026-11-30T17:12:19.607Z |

````json
[
  {
    "id": 1,
    "kind": "stub",
    "phase": "17",
    "file": "kicad_lib_manager/widgets/catalog_dialog.py",
    "line": 382,
    "description": "Add by URL... button has no action yet (plan 17-13 attaches the Add by URL page)",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-27T10:53:39.885Z",
    "resolved_at": "2026-11-27T11:36:59.995Z",
    "milestone": "v3.0"
  },
  {
    "id": 2,
    "kind": "stub",
    "phase": "17",
    "file": "kicad_lib_manager/widgets/catalog_dialog.py",
    "line": 1247,
    "description": "is_job_running and holds_download answer False until plan 17-13 adds the catalog jobs",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-27T10:53:40.541Z",
    "resolved_at": "2026-11-27T11:37:00.639Z",
    "milestone": "v3.0"
  },
  {
    "id": 3,
    "kind": "stub",
    "phase": "17",
    "file": "kicad_lib_manager/widgets/catalog_dialog.py",
    "line": 2638,
    "description": "Update This Library and Remove This Library show and enable for rows KiCad's record holds (17-35), but their clicks return early until plan 17-36 wires the KiCad-way update and remove flows",
    "status": "fixed",
    "reason": "",
    "recorded_at": "2026-11-30T16:46:13.528Z",
    "resolved_at": "2026-11-30T17:12:19.607Z",
    "milestone": "v3.0"
  }
]
````
