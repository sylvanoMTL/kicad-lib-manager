---
title: Remove This Library offers to delete the library's path variable from KiCad
created: 2026-12-04
source: owner, during the Phase 19 picture check
area: app
---

Today a catalog Remove never unsets a path variable (D-21): after removing Würth Elektronik,
`WE_3DMODEL_DIR` stays in KiCad's settings and points at a folder that no longer exists.

Owner wish: when a library is removed, the links it needed are removed too.

Proposal: after a Remove of a `ThirdParty` library that recorded a variable, offer the same Now / After
dialog (`Change KiCad path variables?`) with the library's variable going from its folder to `not set`.
`Keep Current Variables` stays the default; nothing is written without `Change Variables`; the
kicad_common.json backup and the KiCad-open question work as for every other path-variable write.
Only a variable whose value still points into the removed folder is offered (a variable the user
pointed elsewhere is left alone). Libraries of KiCad's add-on list have no variable and are not concerned.
