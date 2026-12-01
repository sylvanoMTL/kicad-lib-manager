---
phase: quick-261201-iqn
plan: 01
subsystem: startup
tags: [icon, taskbar, pyside6, windows]
requires: []
provides:
  - scripts/make_app_icon.py (builds app_icon.png and app_icon.ico from a picture)
  - kicad_lib_manager/resources/app_icon.ico and app_icon.png (committed)
  - kicad_lib_manager/app_icon.py (load_app_icon, apply_app_icon, set_app_user_model_id)
affects: [kicad_lib_manager/startup.py, CLAUDE.md]
tech-stack:
  added: []
  patterns: [ICONDIR parsed with struct and PNG entries decoded with QImage, so Qt's ico plugin is not needed]
key-files:
  created:
    - scripts/make_app_icon.py
    - kicad_lib_manager/app_icon.py
    - kicad_lib_manager/resources/app_icon.ico
    - kicad_lib_manager/resources/app_icon.png
    - tests/test_app_icon.py
  modified:
    - kicad_lib_manager/startup.py
    - CLAUDE.md
key-decisions:
  - "AppUserModelID is KiCadExtLibManager.App, set in startup.run before the QApplication"
  - "Icon decoded from the .ico's PNG entries with struct, no dependency on Qt's ico image plugin"
status: complete
commits: 3
plan_head_before: 0ccffd6b9b252d3e9d1587bfa94a6c48e73655b5
plan_head_after: 66b4c22333fd837ce2b029b0f9558d0a13a6ddf1
actuals:
  tokens: 40000
  tasks: 3
  commits: 3
metrics:
  completed: 2026-12-01
---

# Phase quick-261201-iqn Plan 01: App icon, window and taskbar Summary

The app now has the owner's icon on every window and, on Windows, on the taskbar: a build script makes the 7-size .ico and the 256 px PNG from the owner's picture, a small helper loads them from the package folder, and startup.run sets the AppUserModelID and the window icon before the first window.

## Commits

- cdcb5ba feat(icon): build the app icon files from the owner's picture (script, both icon files, script and asset tests)
- 221b3db feat(startup): give every window and the Windows taskbar the app icon (app_icon.py, startup wiring, loader/shell32/startup tests)
- 66b4c22 docs(icon): name the app icon and its build script in CLAUDE.md

## Real run of the script

```
python scripts/make_app_icon.py "<owner PNG>"
wrote app_icon.png: 67567 bytes
wrote app_icon.ico: 105240 bytes
```

## The generated picture

The source is 1254x1254 RGBA with no text keys. The viewed app_icon.png (256x256) shows the stacked drawers with chip and arrow, cropped to the drawing with about 4% margin, centred, nothing cut off. The corners are fully transparent (asserted by the committed-asset test; the Read viewer draws it on a light background). Nothing odd found in the source. The committed files carry no tEXt, iTXt, zTXt or eXIf chunk, and git sees both as binary (`i/-text`).

## AppUserModelID

`KiCadExtLibManager.App` is set by `set_app_user_model_id()` in `startup.run`, after `parse_args` and before `QApplication.instance() or QApplication(...)`. It calls shell32 only on win32; any failure is ignored silently. `apply_app_icon(app)` follows right after the QApplication and before `start_window`.

## Owner check for later

Start the app normally (not from a pinned Python shortcut) and look at the title bars of the main window, the Library Catalog and the User Guide, and at the taskbar button. Windows may need the app restarted, or the old pinned button unpinned, before the taskbar shows the new icon.

## Tests

tests/test_app_icon.py: 27 tests (script on a synthetic picture, committed-asset structure, loader with six broken-file cases, fake shell32 cases, startup.run wiring). Quick suite: 5921 passed, 3 skipped (symlink privilege and real-config skips), 0 failed, 100 s. `git status` of kicad_lib_manager/resources was clean after the suite.

## Deviations from Plan

None - plan executed exactly as written. (A stray `python -` in one shell command waited on stdin until killed; no effect on the repository.)

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files exist (script, helper, both icons, tests); commits cdcb5ba, 221b3db, 66b4c22 are on main; startup.py and CLAUDE.md keep CRLF endings; the pre-publish scan was clean before every commit.
