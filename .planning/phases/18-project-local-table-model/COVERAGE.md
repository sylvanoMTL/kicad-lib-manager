# API Coverage — Windows Toolhelp32 (kernel32), plan 18-26

> Full coverage by default. Opt-outs are explicit, reasoned decisions.

The only programming interface Phase 18 adds is the local Windows Toolhelp32 snapshot, read through ctypes by the KiCad-open check (UI-SPEC amendment 3, A13). No network service, SDK or web API is integrated.

| capability | decision | reason |
|---|---|---|
| CreateToolhelp32Snapshot with TH32CS_SNAPPROCESS | INTEGRATE | |
| Process32FirstW / Process32NextW (image names in szExeFile) | INTEGRATE | |
| CloseHandle on the snapshot handle | INTEGRATE | |
| TH32CS_SNAPMODULE with Module32FirstW / Module32NextW | OPT-OUT | not needed: the KiCad-open check reads program image names only (A13) |
| TH32CS_SNAPTHREAD with Thread32First / Thread32Next | OPT-OUT | not needed: threads say nothing about whether KiCad runs |
| TH32CS_SNAPHEAPLIST with the Heap32 functions | OPT-OUT | not needed: heap data is unrelated to the check |
| Toolhelp32ReadProcessMemory | OPT-OUT | explicitly out of scope: A13 allows no per-process query |
