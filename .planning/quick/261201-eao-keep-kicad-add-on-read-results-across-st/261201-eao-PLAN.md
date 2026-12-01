---
phase: quick-261201-eao
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/scan_cache.py
  - kicad_lib_manager/settings.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/help_dialog.py
  - CLAUDE.md
  - tests/test_scan_addons.py
  - tests/test_main_window_addons.py
autonomous: true
requirements: [CAT-10]

estimate:
  tokens: 130000
  raw_tokens: 130000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "From the second app start on, an add-on package whose symbols/ and footprints/ folders are unchanged is reused from the kept read on disk: the first add-on read of the start makes 0 symbol reads, 0 footprint reads and 0 full parses, and the KiCad add-ons group shows exactly what an uncached read shows (packages, names, link statuses, every issue line in order)"
    - "After a reload from disk, a package whose files changed is the only one read again, and the result still equals an uncached read"
    - "The kept read is one file per add-on folder, addons-<hash>.json in the scan_cache folder beside settings.ini (the saved scans' folder, so --scratch-root / KICAD_LIBMGR_SCRATCH_ROOT moves it exactly like the saved scan); nothing is written inside KiCad's add-on folder, KiCad's config or the collection"
    - "A missing, corrupt, truncated, unreadable, wrong-format, wrong-code-signature, other-folder, oversized or malformed kept read is ignored without a dialog, a log line or an exception: the read is a full read and the file is written again"
    - "After every read the file on disk holds the in-memory store: it is written atomically (temp file + replace) whenever a read changed the store, a read that reused every package and dropped none leaves the identical file as it is, and a failed write is silent and done again at the next read"
    - "The package fingerprint stays stat-only: _is_link_stat, _addon_folder_entries and _addon_fingerprint are unchanged"
    - "CLAUDE.md's Saved scan bullet and the User Guide's saved-scan paragraph say that deleting the kept files is always safe"
  artifacts:
    - path: kicad_lib_manager/library_scanner.py
      provides: "AddonReadCache.load_once, restore (strict, all or nothing), unsaved, mark_saved; the package facts to and from JSON types"
      contains: "def restore"
    - path: kicad_lib_manager/scan_cache.py
      provides: "ADDON_FORMAT, save_addon_store and load_addon_store: format, code signature, add-on folder key, size cap, atomic write, silent failure"
      contains: "def load_addon_store"
    - path: kicad_lib_manager/settings.py
      provides: "scan_cache_folder() and addon_read_store_file(folder, third_party) -> scan_cache/addons-<hash16>.json"
      contains: "def addon_read_store_file"
    - path: kicad_lib_manager/main_window.py
      provides: "_start_addon_read captures the scan_cache folder on the GUI thread; its task loads the kept read once per add-on folder before scan_addons and saves it after"
      contains: "save_addon_store("
    - path: tests/test_main_window_addons.py
      provides: "second start reads no add-on file; a corrupt kept read is ignored and rewritten; a package changed between starts is the only one read"
    - path: tests/test_scan_addons.py
      provides: "reload equals uncached after every change with only changed packages read; 2,000-file folder after reload; every bad-file variant; write only when changed and retry after a failed write; scratch-root path; concurrent saves; load_once"
  key_links:
    - from: kicad_lib_manager/main_window.py
      to: kicad_lib_manager/scan_cache.py
      via: "the add-on read task calls cache.load_once(... scan_cache.load_addon_store ...) before scan_addons and scan_cache.save_addon_store after it"
      pattern: "save_addon_store\\("
    - from: kicad_lib_manager/scan_cache.py
      to: kicad_lib_manager/library_scanner.py
      via: "load_addon_store hands the packages list to AddonReadCache.restore; save_addon_store writes AddonReadCache.unsaved and calls mark_saved"
      pattern: "\\.restore\\(|\\.unsaved\\("
    - from: kicad_lib_manager/main_window.py
      to: kicad_lib_manager/settings.py
      via: "scan_cache_folder() captured before the task starts; addon_read_store_file(folder, setup.third_party) inside the task"
      pattern: "scan_cache_folder\\(\\)"
---

<objective>
Keep the results of the KiCad add-on folder read across app starts (owner request 2026-12-01, follow-up to quick
261130-to4). 261130-to4 made the read fast and added `library_scanner.AddonReadCache` (per-package raw facts with a
stat-only fingerprint), but the store lives only in the main window's memory: the first read after every start reads
all 11,910 add-on footprint files again, about 5 s with warm files and about 2 minutes after a PC restart (the owner
saw about 90 s of "Refreshing the KiCad add-ons list in the main window..." on the first start after a reboot).

This plan writes the store to disk beside the saved collection scan (one file per add-on folder, in the settings
folder's `scan_cache` folder, so `--scratch-root` / `KICAD_LIBMGR_SCRATCH_ROOT` applies exactly as for the saved
scan), loads it inside the existing add-on read task at the first read of each add-on folder, and writes it back after
a read that changed it. It carries the saved scan's guards: `scan_cache._code_signature()` (covers library_scanner.py,
kicad_files.py, sexpr.py and everything else reachable from the scanner), a format version, the 64 MiB size cap, an
atomic write through `fsutil.atomic_write_text`, and silent fallback to a full read for any bad file. The results stay
exactly those of an uncached read: every reuse is still checked against a fresh stat-only fingerprint, and the link
and 3D model checks still run from the facts at every read.

Purpose: from the second start on, the KiCad add-ons group appears in well under a second, also after a reboot.
Output: `AddonReadCache.load_once/restore/unsaved/mark_saved`, `scan_cache.save_addon_store/load_addon_store`,
`settings.scan_cache_folder/addon_read_store_file`, the main window wiring, tests in two existing test modules, two
short doc additions, measured times in the SUMMARY.
</objective>

<execution_context>
@.claude/gsd-core/workflows/execute-plan.md
@.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@CLAUDE.md
@.planning/quick/261130-to4-fast-read-of-kicad-s-add-on-folder/261130-to4-SUMMARY.md
@kicad_lib_manager/scan_cache.py
@kicad_lib_manager/settings.py

Read only these ranges of the large files (Grep for the names first):
- kicad_lib_manager/library_scanner.py: the block from the `# ── KiCad's add-on folder (D-41)` divider down to
  `def _addon_group` (the facts dataclasses, `AddonReadCache`, `_ADDON_ABSENT`, `_is_link_stat`,
  `_addon_folder_entries`, `_addon_fingerprint`, `_read_addon_package`, `scan_addons`).
- kicad_lib_manager/main_window.py: the `from .settings import (` block near the top, the `_addon_read` /
  `_addon_cache` attributes in `__init__`, and `_start_addon_read` / `_stop_addon_read` / `_on_addons_read` /
  `_on_addons_failed`.
- kicad_lib_manager/fsutil.py: `atomic_write_bytes` and `atomic_write_text` only.
- tests/test_scan_addons.py: helpers `write`, `symbol_text`, `footprint_text`, `package`, `Reads`, `base`, `later`,
  `scan_with`, `scan_without`, the change functions and `CHANGES`, `big_folder`.
- tests/test_main_window_addons.py: the module top (`_isolated_settings`, `make_kicad`, `put_package`, `make_window`,
  `group_of`, `walk`, `log_text`), `row_of`, `snapshot`, and the `LibraryReads` class with the three tests after it.
- kicad_lib_manager/widgets/help_dialog.py: the paragraph starting `<p>Every scan is saved.`

Facts found at planning time (HEAD 725c13f):
- `scan_cache._code_signature()` is `functools.lru_cache`d and looked up by module global at call time, so tests can
  `monkeypatch.setattr(scan_cache, "_code_signature", ...)`; it returns "" when the code cannot be read, and the saved
  scan then neither loads nor counts as fresh. `scan_cache.MAX_CACHE_BYTES` is 64 MiB and is also monkeypatched by
  tests. `_repo_key(path)` is `os.path.normcase(str(Path(path).resolve()))`.
- `fsutil.atomic_write_text(path, text)` encodes UTF-8 and calls `atomic_write_bytes`: refuses a folder target, writes
  a same-folder temp `.<name>.<pid>.<uuid8>.tmp` (unique per writer, so two concurrent saves never share a temp),
  fsyncs, then `os.replace` with short retries; it returns an `Issue` on failure and never raises for I/O.
  scan_cache calls it as `fsutil.atomic_write_text`, so a test can wrap `fsutil.atomic_write_text` to count writes.
- `settings.scan_cache_file(repo_root)` is `Path(get_settings().fileName()).parent / "scan_cache" / "<sha256[:16]>.json"`
  of the normcased resolved folder. `settings.use_scratch_settings(folder)` points every QSettings at
  `<folder>/settings`, so anything derived from `get_settings().fileName()` follows the scratch switch (D-35).
- In `_start_addon_read`, values the task needs are captured before `def work()` (`collection_fp`, `kicad_fp_dir`,
  `cache`); `kicad_pcm.locate()` runs inside the task, so `setup.third_party` is known only there. Capture the
  scan_cache folder on the GUI thread too: a task that outlives a test must never ask QSettings for a path that the
  next test has already moved.
- `AddonReadCache` keys entries by `(str(third_party), folder_id)`; `scan_addons` calls `put` only when the
  fingerprint is not None and `retain(third_party, folder_ids)` after the reads. A package fingerprint is a 2-tuple
  (symbols part, footprints part); each part is `_ADDON_ABSENT` (`("absent",)`) or a sorted tuple of
  `("d", name)` and `("f", name, size, mtime_ns, born)` where born is `st_birthtime_ns` (int), `st_birthtime` (float)
  or None.
- tests/test_scan_cache.py pins the set of `_scan_code_files` (around line 430); tests/test_layering.py allows
  scan_cache to import only models, fsutil, library_scanner and collection (and stay Qt-free). Importing
  `AddonReadCache` from library_scanner keeps both as they are.
- Line endings: CRLF in kicad_lib_manager/library_scanner.py, main_window.py, scan_cache.py, settings.py,
  widgets/help_dialog.py and CLAUDE.md (edit with the Edit tool only, never `sed -i`); LF in tests/test_scan_addons.py
  and tests/test_main_window_addons.py.
- The collection's saved scan runs one full scan at the next start after this change, because its code signature
  covers scan_cache.py and library_scanner.py; the kept add-on read is invalidated the same way by any later change to
  the scanner code (one full add-on read after such an app update).
</context>

<tasks>

<task type="tracer" tdd="true">
  <name>Task 1 (tracer): keep the add-on read on disk and use it at the next start</name>
  <files>kicad_lib_manager/library_scanner.py, kicad_lib_manager/scan_cache.py, kicad_lib_manager/settings.py, kicad_lib_manager/main_window.py, tests/test_main_window_addons.py</files>
  <behavior>
    - Second start reads no add-on file: `make_kicad` + `put_package`; `before = snapshot(third)`; the first `make_window()` and `wait_read`; the kept file `settings.addon_read_store_file(settings.scan_cache_folder(), third)` exists, its parent equals `settings.scan_cache_file(make_window.repo).parent`, the settings folder (`Path(settings.get_settings().fileName()).parent`) is among its resolved parents, and none of `third`, the repo and `<APPDATA>/kicad` is. Record the group rows of both trees (`(item.text(0), item.text(3))` over `walk(group)`), close the first window, install `LibraryReads(monkeypatch, third)`, start a second `make_window()` and `wait_read`: counts `(0, 0, 0)`, `second._addon_cache is not first._addon_cache`, the same rows, `snapshot(third) == before`.
    - Corrupt kept read: first start, close, write `{ this is not json` over the kept file; inside `qtbot.captureExceptions()` the second start shows `Demo Library` / `PCM_Demo` with counts `(1, 1, 0)`, no exception, `Reading KiCad's add-on folder failed` not in `log_text(second)`; afterwards `scan_cache.load_addon_store(store, third, AddonReadCache())` is True (written again).
    - A package changed between starts is the only one read: two packages (`put_package(third)`, `put_package(third, "com_github_acme_second")`), first start, close, rewrite the second package's footprint with a longer text (new size), second start: counts `(1, 1, 0)` and the group lists `com_github_acme_second` and `Demo Library`.
    - Every existing test in tests/test_main_window_addons.py passes unchanged (`held` / `broken` fakes of `scan_addons` take `**kwargs`).
  </behavior>
  <action>
Write the three window tests at the end of tests/test_main_window_addons.py (LF) first, reusing the module's helpers, and see them fail. Then implement:

kicad_lib_manager/settings.py (CRLF; Edit tool only), in the `# ── Scan cache` section: add `scan_cache_folder() -> Path` (the folder of the saved scans beside settings.ini, `Path(get_settings().fileName()).parent / "scan_cache"`) and make `scan_cache_file` use it (same path as today). Add `addon_read_store_file(folder: Path, third_party: Path) -> Path` with a one-line docstring: a pure function (no QSettings) returning `folder / f"addons-{key}.json"` where key is the first 16 hex characters of the sha256 of `os.path.normcase(str(Path(third_party).resolve()))`, the same key rule as `scan_cache_file`. One file per add-on folder, never inside KiCad's folders.

kicad_lib_manager/library_scanner.py (CRLF; Edit tool only), in the D-41 section. Do not change `_is_link_stat`, `_addon_folder_entries` or `_addon_fingerprint`: the fingerprint stays stat-only.
- Two private functions: `_addon_facts_json(folder_id, facts) -> list` and `_addon_facts_from_json(item) -> tuple[str, _AddonPackageFacts]`. Shape of one package: `[folder_id, [symbols_part, footprints_part], symbols, pretties, models]`; a fingerprint part is `["absent"]` for `_ADDON_ABSENT`, else a list of `["d", name]` and `["f", name, size, mtime_ns, born]`; symbols are `[rel_path, stem, [[library, footprint], ...], holds_symbol]`; pretties `[rel_path, stem, holds_footprint]`; models `[rel, unreadable_or_null, [path, ...]]`. The decoder raises ValueError or TypeError on anything unexpected and rebuilds the exact tuples and dataclasses the read builds, so a decoded `_AddonPackageFacts` compares equal to the one read from the files. It is strict because the file is untrusted: every list has exactly its length; texts are `str`; flags are `bool`; size and mtime_ns are `int` and not `bool` (`type(x) is int`), size not negative; born is `int` (not bool), `float` or None; the fingerprint is never null; folder_id is a non-empty text with no `/` or `\` that does not start with a dot; a symbol rel_path starts with `symbols/<folder_id>/`, a pretty rel_path and a model rel start with `footprints/<folder_id>/`; a model with an unreadable text has no paths and its text starts with `[<rel>] `.
- `AddonReadCache` gains, all guarded by its existing lock: a per-folder change count (`put` adds one; `retain` adds one when it drops an entry) and a per-folder saved count; `unsaved(third_party) -> tuple[int, list] | None` returns None when the folder's saved count equals its change count, else `(change count, the folder's packages as JSON types sorted by folder id)` (take the entries under the lock, encode outside it: the facts are immutable); `mark_saved(third_party, count)` sets the saved count to exactly that count (a slower older save that lands last then makes the next read write again); `restore(third_party, packages) -> bool` decodes every package first, outside the lock, and on any error or a duplicate folder id returns False and takes nothing (all or nothing); otherwise it adds the folder ids the store does not hold yet and, when the store held none of that folder before, sets the folder's saved count to its change count (memory and file now agree); `load_once(third_party, load)` runs `load()` the first time it is called for that add-on folder in the store's life, under a second lock so that a read arriving meanwhile waits for the load and then reuses it. One-line docstrings. Replace the class docstring's parenthesised in-memory note with one that says the store is also kept on disk between starts by scan_cache.

kicad_lib_manager/scan_cache.py (CRLF; Edit tool only): a new section `# ── KiCad's add-on folder read ──` (same divider style) with `ADDON_FORMAT = 1`, `save_addon_store(store_file: Path, third_party: Path, cache: AddonReadCache) -> bool` and `load_addon_store(store_file: Path, third_party: Path, cache: AddonReadCache) -> bool`, each with a one-line docstring; import `AddonReadCache` in the existing `from .library_scanner import` line; add one sentence about the kept add-on read to the module docstring. Neither function ever raises, logs or returns an Issue.
- save: `cache.unsaved(third_party)`; None returns True and touches nothing. Else build `{"format": ADDON_FORMAT, "code": _code_signature(), "addon_folder": _repo_key(third_party), "packages": [...]}`; an empty code returns False and writes nothing; `json.dumps` with compact separators and the default `ensure_ascii` (pure ASCII, so every name round-trips, lone surrogates included); text longer than `MAX_CACHE_BYTES` returns False and writes nothing; create the parent folder; `fsutil.atomic_write_text`; on success `cache.mark_saved(third_party, count)` and True; any `OSError`, `TypeError`, `ValueError` or an Issue from the writer returns False.
- load: stat the file first (missing or over `MAX_CACHE_BYTES` returns False before reading); read it as UTF-8; `json.loads` with a `parse_constant` that raises ValueError (refuses NaN and Infinity); the payload must be a dict whose `format` is the int `ADDON_FORMAT`, whose `code` equals a non-empty `_code_signature()`, whose `addon_folder` equals `_repo_key(third_party)` and whose `packages` is a list; then return `cache.restore(third_party, packages)`. Catch `OSError`, `ValueError` (UnicodeDecodeError included), `TypeError`, `KeyError`, `AttributeError`, `IndexError` and `RecursionError` and return False.

kicad_lib_manager/main_window.py (CRLF; Edit tool only): add `scan_cache_folder` and `addon_read_store_file` to the `from .settings import (` block. In `_start_addon_read`, next to `cache = self._addon_cache`, capture `store_folder = scan_cache_folder()` on the GUI thread. In `work`, after `known_fp` is computed: `store = addon_read_store_file(store_folder, setup.third_party)`; `cache.load_once(setup.third_party, lambda: scan_cache.load_addon_store(store, setup.third_party, cache))`; then the existing `scan_addons(...)` call into a local; then `scan_cache.save_addon_store(store, setup.third_party, cache)`; return the scan. The outcome of load and save is never logged (a bad file is a full read, at most nothing in the log). Rewrite the comment above `self._addon_cache = AddonReadCache()` (it still says the store is kept in memory and never saved): the add-on folder's packages, reused between reads and between starts while their folders are unchanged; kept beside the saved scans. Change nothing else (sequence numbers, `then` steps, the failure line).

Run the verify commands; then the pre-publish scan of the touched files and commit as `perf(addons): keep the read of KiCad's add-on folder across app starts` (`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` as the last trailer, no Claude-Session line, no `--no-verify`).
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_main_window_addons.py tests/test_scan_addons.py tests/test_scan_cache.py tests/test_layering.py tests/test_isolation.py -q</automated>
    <automated>grep -c '^def save_addon_store' kicad_lib_manager/scan_cache.py # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -c '^def load_addon_store' kicad_lib_manager/scan_cache.py # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -c '^def addon_read_store_file' kicad_lib_manager/settings.py # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -c '^def scan_cache_folder' kicad_lib_manager/settings.py # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -v '^ *#' kicad_lib_manager/main_window.py | grep -c 'scan_cache.save_addon_store(' # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -v '^ *#' kicad_lib_manager/main_window.py | grep -c 'cache.load_once(' # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -c 'memory only, never saved' kicad_lib_manager/main_window.py # [HEAD=1 EXPECT==0 @725c13f]</automated>
    <automated>grep -c '(memory only)' kicad_lib_manager/library_scanner.py # [HEAD=1 EXPECT==0 @725c13f]</automated>
    <automated>./env/Scripts/python.exe -c "import ast,subprocess;src=lambda t:{n.name:ast.dump(n) for n in ast.parse(t).body if isinstance(n,ast.FunctionDef) and n.name in ('_is_link_stat','_addon_folder_entries','_addon_fingerprint')};old=src(subprocess.run(['git','show','725c13f:kicad_lib_manager/library_scanner.py'],capture_output=True,text=True,encoding='utf-8').stdout);new=src(open('kicad_lib_manager/library_scanner.py',encoding='utf-8').read());print(int(old==new and len(new)==3))" # fingerprint functions unchanged [HEAD=1 EXPECT==1 @725c13f GUARD MUTATION: any edit to the body of _addon_folder_entries, e.g. an open() of a file in the walk, prints 0]</automated>
  </verify>
  <done>A second window started on the same settings reads no add-on library file and shows the same group; a corrupt kept file gives a full read with no exception and no log line and is written again; a package changed between starts is the only one read; the kept file lies in the scan_cache folder beside settings.ini and nowhere near KiCad's folders or the collection; the fingerprint functions are unchanged; every existing add-on, saved-scan, layering and isolation test passes; committed after a clean pre-publish scan.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: prove the reload, the bad files and the write rule at module level</name>
  <files>tests/test_scan_addons.py, kicad_lib_manager/library_scanner.py, kicad_lib_manager/scan_cache.py</files>
  <behavior>
    All in tests/test_scan_addons.py (LF), with `third = tmp_path / "third"` and the kept file at `tmp_path / "state" / "addons.json"` (never inside third), reusing `base`, `Reads`, `scan_with`, `scan_without`, `CHANGES`, `big_folder`, `later`:
    - Round trip: cache A primed by `scan_with`, `save_addon_store` True, a fresh cache B `load_addon_store` True; `B.get(third, id) == A.get(third, id)` for every folder id (fingerprint with birth time included); with `Reads`, `scan_with(third, B) == scan_without(third)` and counts `(0, 0, 0)`.
    - Reload after every change (parametrized over `CHANGES`): prime A, save, apply the change, load into B; `scan_with(third, B, **after) == scan_without(third, **after)`; with a path-recording variant of `Reads` (wrap `kicad_files.read_source` and `library_scanner._symbol_file_facts`), every path read lies inside the symbols/ or footprints/ folder of the packages the change touched, and their count equals those packages' files: `FOLDER` for footprint_resized and symbol_link_changed; `OTHER` for footprint_same_size_later_time, footprint_added and empty_pretty_added; both for footprint_removed; `com_github_acme_third` for package_added; nothing for every other change (package_deleted included).
    - 2,000-file folder after reload: `big_folder(third)`, prime, save, fresh cache loaded: `(0, 0, 0)` and equal to uncached; then one `small` footprint resized: `(1, 10, 0)` and equal to uncached.
    - Bad kept files (parametrized), each starting from a good saved file: `load_addon_store` returns False without raising, B holds no entry, `scan_with(third, B)` equals the uncached result with the full read counts (2 symbol reads, every footprint read), then `save_addon_store(B)` is True and a fresh cache loads it (True). Variants: file missing; empty file; `{ this is not json`; the first half of the good bytes; bytes that are not UTF-8; `[]`; format + 1; format as the text `"1"`; code replaced by 64 zeros; `addon_folder` of another folder; `MAX_CACHE_BYTES` monkeypatched to one byte less than the file; 100,000 nested `[` with their `]`; `NaN` as a birth time; and, edited in the decoded good payload, a footprint size as text, `True` as a size, a negative size, `1` as holds_symbol, a symbol entry with an extra element, a package list missing its models, a null fingerprint, a fingerprint part that is neither `["absent"]` nor entries, a symbol rel_path in another package's folder, a folder id with a slash, a folder id starting with a dot, a duplicate folder id, a model with both an unreadable text and paths, and one bad package after a good one (nothing of the good one is taken).
    - Empty code signature: with `scan_cache._code_signature` monkeypatched to return `""`, load is False and save is False with no write attempted.
    - Write rule, counting calls through a wrapper on `fsutil.atomic_write_text`: first save writes (1); unchanged `scan_with` then save: True and still 1; `edit_footprint`, scan, save: 2; a fresh cache loaded from the file, scan, save: still 2; `delete_package`, scan, save: 3; with the wrapper returning an Issue after an edit: save False, no exception; with the real writer back and nothing changed: the next save writes again. After every save that returned True, a fresh cache loaded from the file gives `unsaved(third)` None after its own restore and holds the same entries as the saving cache.
    - Scratch root and naming: after `settings.use_scratch_settings(tmp_path / "scratch")`, `settings.scan_cache_folder()` lies under `tmp_path / "scratch" / "settings"` and equals `settings.scan_cache_file(tmp_path / "repo").parent`; `addon_read_store_file(folder, third).name` matches `addons-[0-9a-f]{16}\.json`; another folder gives another name; `third / "sub" / ".."` gives the same name as `third`.
    - Concurrency: two threads each make a change-and-save on caches sharing one kept file at once; neither raises and the file then loads (True). `load_once` called from two threads with a loader held on a `threading.Event`: the loader runs once and the second call has not returned while the loader is held (checked with `join(timeout=0.2)` then `is_alive()`), then both end.
  </behavior>
  <action>
Write these tests in tests/test_scan_addons.py (LF) and run them. Import `scan_cache`, `settings` and `fsutil` from kicad_lib_manager at the top. For the payload edits, load the good file with `json.loads`, edit the decoded structure and write it back with `json.dumps`; the NaN variant replaces one birth-time number in the text with `NaN`. When a module-level test fails, fix the cause in kicad_lib_manager/library_scanner.py or kicad_lib_manager/scan_cache.py (CRLF; Edit tool only) inside Task 1's design, never by loosening a test; the bad-file rule is "ignored, full read, written again" for every variant. No timing assertions: speed is proven by read counts.

Run the verify commands; then the pre-publish scan and commit as `test(addons): the kept add-on folder read after a reload, with bad files and the write rule` (same trailer rules).
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_scan_addons.py tests/test_main_window_addons.py tests/test_scan_cache.py -q</automated>
    <automated>grep -c 'load_addon_store(' tests/test_scan_addons.py # [HEAD=0 EXPECT>=4 @725c13f]</automated>
    <automated>grep -c 'use_scratch_settings(' tests/test_scan_addons.py # [HEAD=0 EXPECT>=1 @725c13f]</automated>
  </verify>
  <done>A reload equals an uncached read after every change and reads only the changed packages; the 2,000-file folder reads nothing after a reload; every bad-file variant is ignored silently, read in full and written again; the file is written only when a read changed the store and a failed write is retried; the kept file follows the scratch switch; concurrent saves and the single load are safe; committed after a clean pre-publish scan.</done>
</task>

<task type="auto">
  <name>Task 3: say deleting is safe, measure on a copy of the real add-on folder, run the suite</name>
  <files>CLAUDE.md, kicad_lib_manager/widgets/help_dialog.py</files>
  <action>
Docs (both CRLF; Edit tool only, short additions only):
- CLAUDE.md, at the end of the `**Saved scan**` bullet, add one sentence: The same folder keeps what the last read of KiCad's add-on folder found (`addons-<hash>.json`, one file per add-on folder, never inside KiCad's folders), so a start reads only the add-on packages whose files changed; deleting it is safe too: the next start reads the add-on folder in full.
- kicad_lib_manager/widgets/help_dialog.py, inside the paragraph that starts `<p>Every scan is saved.`, before its closing `</p>`, add: What the last read of KiCad's add-on folder found is saved too, so at the next start the <b>KiCad add-ons</b> group reads again only the add-ons whose files changed. Deleting the saved files is always safe: the next start then reads everything again. (Plain language: no file names, no jargon.)

Measurement (read-only on the real add-on folder; nothing of it is committed): find the add-on folder KiCad 10 uses (`<Documents>/KiCad/10.0/3rdparty`, the folder `kicad_pcm.locate()` names). Copy its `symbols/` and `footprints/` byte for byte into a new folder in the session scratchpad; for `3dmodels/` recreate the folder tree there with zero-byte files of the same names (the read only lists that folder's names). Never write in the real folder, never construct QSettings in the measuring scripts, and keep the kept file inside the scratchpad (pass its path directly to `scan_cache.load_addon_store` / `save_addon_store`, never `settings.addon_read_store_file`). Write the measuring script to the scratchpad (not a heredoc); it inserts the repository root into `sys.path`, takes the copy and the kept-file path as arguments, creates a fresh `AddonReadCache`, and times `load_addon_store`, `scan_addons(copy, prefix="PCM_", cache=cache)` and `save_addon_store` separately, counts symbol and footprint reads with wrappers like the tests', then (outside the timed part) compares the result with an uncached `scan_addons(copy, prefix="PCM_")` and prints the times, counts and equality. Run with `env/Scripts/python.exe`, each start in its own process: first one uncached warm-up read of the fresh copy (just-written files read cold, see 261130-to4; report its time apart), then start 1 (no kept file), start 2 (kept file present, nothing changed), start 3 (after appending one newline to one footprint file of the smallest package of the copy), each twice. Record the kept file's size. Then delete the copy and the kept file and make sure no Python process of the measurement is left running.

Then run the verify commands (the quick suite last), the pre-publish scan including the plan folder, and commit as `docs(addons): deleting the kept add-on folder read is safe` (same trailer rules; no workstation path in any tracked file).
  </action>
  <verify>
    <automated>grep -c 'Deleting the saved files is always safe' kicad_lib_manager/widgets/help_dialog.py # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>grep -c 'addons-<hash>.json' CLAUDE.md # [HEAD=0 EXPECT==1 @725c13f]</automated>
    <automated>./env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -q</automated>
    <automated>./env/Scripts/python.exe -c "import pathlib; crlf=['kicad_lib_manager/library_scanner.py','kicad_lib_manager/main_window.py','kicad_lib_manager/scan_cache.py','kicad_lib_manager/settings.py','kicad_lib_manager/widgets/help_dialog.py','CLAUDE.md']; lf=['tests/test_scan_addons.py','tests/test_main_window_addons.py']; r=lambda p: pathlib.Path(p).read_bytes(); bad=[p for p in crlf if b'\n' in r(p).replace(b'\r\n',b'')]+[p for p in lf if b'\r\n' in r(p)]; print(len(bad))" # files with changed line endings [HEAD=0 EXPECT==0 @725c13f GUARD MUTATION: rewriting scan_cache.py with LF endings, e.g. by sed -i or a whole-file Write, prints 1]</automated>
    <automated>./env/Scripts/python.exe scripts/prepublish_scan.py --tree --path kicad_lib_manager/library_scanner.py --path kicad_lib_manager/scan_cache.py --path kicad_lib_manager/settings.py --path kicad_lib_manager/main_window.py --path kicad_lib_manager/widgets/help_dialog.py --path CLAUDE.md --path tests/test_scan_addons.py --path tests/test_main_window_addons.py --path .planning/quick/261201-eao-keep-kicad-add-on-read-results-across-st --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"</automated>
    <automated>./env/Scripts/python.exe -m pytest</automated>
  </verify>
  <done>CLAUDE.md and the User Guide say deleting the kept files is safe; the measured times of the three starts are recorded for the SUMMARY with placeholders instead of real paths; the scratch copy and its kept file are deleted and no measuring process runs; line endings are unchanged; the quick suite is green (a tests/test_githooks.py failure seen only under a PowerShell PATH is ignored); three commits made, each after a clean pre-publish scan.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| kept file on disk -> add-ons group | the file in the settings folder is read back at start; it may be corrupt, truncated, from another app version, or edited by someone else |
| background read tasks -> kept file | a cancelled add-on read keeps running beside the newest one, and the app may close during a write |
| app -> KiCad's folders and the collection | the app must not write anywhere but its own settings folder |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-eao-01 | Tampering | `scan_cache.load_addon_store`, `AddonReadCache.restore` | medium | mitigate | Format, non-empty code signature and add-on folder key must match; strict all-or-nothing decode of every field (exact lengths, exact types, no bool for int, rel paths inside the package's own folders, NaN refused); a restored package is reused only when a fresh stat fingerprint equals the stored one, and the link and 3D model checks are recomputed every read; Task 2 tests every bad variant |
| T-eao-02 | Denial of Service | loading a crafted kept file | medium | mitigate | Size checked with stat before reading (`MAX_CACHE_BYTES`, 64 MiB); `RecursionError` from deep nesting caught; decode is linear; a refused file only costs one full read; Task 2 covers oversized and 100,000-deep nesting |
| T-eao-03 | Tampering | interrupted or concurrent writes | low | mitigate | `fsutil.atomic_write_text` (unique temp file, fsync, `os.replace`); a leftover temp file is never read; `mark_saved` records the exact count written so a stale late write makes the next read write again; Task 2 runs two saves at once |
| T-eao-04 | Tampering | KiCad's add-on folder, KiCad's config, the collection | low | mitigate | The kept file path comes only from the settings folder's scan_cache folder (follows `--scratch-root`); Task 1 asserts the file is outside the add-on folder, the repo and KiCad's config and that the add-on folder is unchanged; tests never use real folders (autouse isolation); the measurement copies the real folder read-only and keeps its file in the scratchpad |
| T-eao-05 | Information Disclosure | kept file contents | low | accept | It holds only names, sizes, times, footprint links and model paths already on disk in KiCad's add-on folder, stored in the user's own settings folder; no secrets |
| T-eao-SC | Tampering | package installs | low | accept | This plan installs no package; nothing to verify |
</threat_model>

<verification>
- `./env/Scripts/python.exe -m pytest tests/test_main_window_addons.py tests/test_scan_addons.py tests/test_scan_cache.py tests/test_layering.py tests/test_isolation.py tests/test_help_dialog.py tests/test_docs_split.py -q` passes.
- `./env/Scripts/python.exe -m pytest` (the quick suite, Git Bash, repo root) passes; a tests/test_githooks.py failure seen only under a PowerShell PATH is ignored.
- The grep gates of the three tasks hold, the fingerprint-functions gate prints 1, the line-ending gate prints 0.
- The pre-publish scan of the touched files and the plan folder is clean before every commit; no workstation path in any tracked file.
</verification>

<success_criteria>
- From the second start on, the KiCad add-ons group is built without reading any unchanged package's files, with exactly the uncached result.
- A changed package is the only one read after a reload; a removed one is dropped from the file.
- Any bad kept file is ignored silently, read in full and written again; the file lives only beside the saved scans and follows the scratch switch.
- The fingerprint stays stat-only; the docs say deleting the kept files is safe; the quick suite is green.
</success_criteria>

<output>
Create `.planning/quick/261201-eao-keep-kicad-add-on-read-results-across-st/261201-eao-SUMMARY.md` when done. Include:
- A table "Real add-on folder timing" with placeholders instead of paths (`<Documents>/KiCad/10.0/3rdparty`, `<copy>`): the warm-up read of the fresh copy, start 1 (no kept file), start 2 (kept file, nothing changed) and start 3 (one footprint of the smallest package changed), each with load, read and save times, read counts and whether the result equalled the uncached read; the kept file's size; the 261130-to4 figures as before-values (5.1 s warm first read, 116-134 s cold first read of a fresh copy, owner's 90 s after a reboot).
- The read counts from the window and module tests (second start, reload after each change, 2,000-file folder).
- The write rule chosen inside the owner's "written back after every successful read": a read that changed the store writes it, a read that reused every package and dropped none leaves the identical file as it is, a failed write is retried at the next read; a file deleted while the app runs comes back at the next change or the next start.
- That the collection's saved scan runs one full scan at the next start (scan_cache's code signature covers scan_cache.py and library_scanner.py), and that the kept add-on read is invalidated the same way by any later scanner code change.
- That after a reboot the start still walks the add-on folders' directory entries (stat only, no file content), which is what remains of the cold read.
</output>
