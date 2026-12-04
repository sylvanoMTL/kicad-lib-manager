# Phase 20: Python 3.14 Minimum - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-04
**Phase:** 20-python-3-14-minimum
**Areas discussed:** the message on an older Python, the undefined-name check, the 3.10-3.13 branches

---

## The message on an older Python

| Option | Description | Selected |
|--------|-------------|----------|
| Text + Windows box | One console line and a small Windows message box, so a start without a console shows it too | ✓ |
| Console text only | One console line and exit code 1 | |

## The undefined-name check

| Option | Description | Selected |
|--------|-------------|----------|
| Rewrite our own test | The existing test reads every annotation with 3.14's annotationlib; no new tool | ✓ |
| Add the ruff linter | ruff F821 in the dev requirements and CI | |

## Python 3.10-3.13 branches

| Option | Description | Selected |
|--------|-------------|----------|
| Remove them all | Keep only the 3.14 path; docs say 3.14; a test checks pyproject, README and CLAUDE.md agree | ✓ |
| Only the declared minimum | Declare 3.14 and update the docs, leave the old branches | |

## Claude's Discretion

- Message wording, where the version check lives, the agreement test's location, the dev-group form in pyproject.

## Deferred Ideas

None. The `env-py311` venv named by research no longer exists (checked), so nothing is deleted.
