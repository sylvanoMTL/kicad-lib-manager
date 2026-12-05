# Phase 21: Windows Installer and Release - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-05
**Phase:** 21-windows-installer-and-release
**Areas discussed:** App name in Windows, New-version notice, Git missing at start, Clean-machine test

---

## App name in Windows

| Option | Description | Selected |
|--------|-------------|----------|
| KiCad Library Manager | Short and plain; window title follows | ✓ |
| KiCad External Lib Manager | Keep today's window title everywhere | |
| KiCad Lib Manager | Matches the repository name | |

**User's choice:** KiCad Library Manager (recommended)

---

## New-version notice

| Option | Description | Selected |
|--------|-------------|----------|
| Log line + Help menu item | Background check at each start, silent offline, Help item opens the release page | ✓ |
| Log line only | One line at start | |
| One dialog per new version | Open Release Page / Not Now, once per version | |
| About box only | Nothing at start | |

**User's choice:** Log line + Help menu item (recommended)

---

## Git missing at start

| Option | Description | Selected |
|--------|-------------|----------|
| Warning line + disabled buttons | One amber log line with the download page; Git buttons keep their tooltips | ✓ |
| One dialog at start | Dialog at each start without Git | |
| Line in the window | Permanent amber line in the Library collection box | |

**User's choice:** Warning line + disabled buttons (recommended)

---

## Clean-machine test

| Option | Description | Selected |
|--------|-------------|----------|
| New Windows user on this PC | Fresh profile, no Python or settings; Git-missing checked in CI | ✓ |
| Another PC | Second computer without Git or Python | |
| VirtualBox VM | Windows VM, needs an install image | |
| Automated build only | No hand test | |

**User's choice:** New Windows user on this PC (recommended)

---

## Claude's Discretion

- Desktop shortcut checkbox (off by default) and a start-after-install tick (on by default).
- Version single source, build stamp, frozen saved-scan signature, `--selftest`, spec layout, build script, release workflow layout.
- About content (version, tool repository, MIT and LGPL notices).
- Update-check version comparison and offline testing.

## Deferred Ideas

None. The two path-variable todos matched by keyword only and stay pending.
