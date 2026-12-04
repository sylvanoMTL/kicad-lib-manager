---
title: Option to set a library's path variable right after Add, without the question
created: 2026-12-04
source: owner, during the Phase 19 picture check
area: app
---

Owner wish: adding a library from GitHub (for example Würth Elektronik) should link its paths in a
more automated way; the user just adds the library.

Today, after Add This Library or Reinstall, the app asks with the Now / After dialog and writes only
on `Change Variables`, because KiCad's path variables apply to every KiCad project.

Proposal: a setting (off by default, or asked once) to write the library's variable right after a
successful Add or Reinstall, with the usual backup and KiCad-open check, and a log line naming the
variable, its old and its new value. The question stays for folder switches and for a variable that
already points somewhere else. Decide in discussion whether it is a setting, a tick on the Add preview
(`Set its path variable in KiCad`), or the default.
