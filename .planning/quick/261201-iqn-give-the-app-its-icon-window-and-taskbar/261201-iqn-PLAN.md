---
phase: quick-261201-iqn
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - scripts/make_app_icon.py
  - kicad_lib_manager/resources/app_icon.png
  - kicad_lib_manager/resources/app_icon.ico
  - kicad_lib_manager/app_icon.py
  - kicad_lib_manager/startup.py
  - tests/test_app_icon.py
  - CLAUDE.md
autonomous: true
requirements: [QUICK-261201-iqn]

estimate:
  tokens: 100000
  raw_tokens: 100000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "Every window of the app (first-run, main window, dialogs, Library Catalog, User Guide) carries the owner's icon: after startup.run() the QApplication window icon holds exactly the sizes 16, 24, 32, 48, 64, 128 and 256 px, and a new top-level QWidget reports the same sizes"
    - "On Windows the taskbar shows the app's icon instead of Python's: startup.run() calls set_app_user_model_id() (shell32.SetCurrentProcessExplicitAppUserModelID with KiCadExtLibManager.App) before the QApplication is created and before any window; on any other platform it calls nothing"
    - "A missing, unreadable or corrupt icon file, or a failing or absent shell32 call, never stops the start: no exception, no log line, Qt's default icon stays"
    - "The icon is loaded from the package folder (kicad_lib_manager/resources) whatever the working directory, by parsing the .ico with struct and decoding its PNG entries, so Qt's ico image plugin is not needed"
    - "kicad_lib_manager/resources/app_icon.ico holds exactly 7 PNG-compressed 32-bit RGBA entries 16, 24, 32, 48, 64, 128, 256 (256 stored as 0); app_icon.png is 256x256 with transparent corners and the same bytes as the .ico's 256 entry; neither file carries text metadata of the source picture"
    - "scripts/make_app_icon.py rebuilds both files from a picture: alpha below 8 cleared to fully transparent, cropped to the visible pixels, about 4% padding, square and centred, every size smoothly scaled from the one large square; --out-dir option (default kicad_lib_manager/resources); the same picture gives identical bytes"
    - "CLAUDE.md names kicad_lib_manager/resources/ and scripts/make_app_icon.py in Repository Structure"
  artifacts:
    - path: scripts/make_app_icon.py
      provides: "main(argv) with PICTURE and --out-dir; clear_noise, content_box, square_master, png_bytes, ico_bytes; SIZES, NOISE_ALPHA, PADDING, DEFAULT_OUT_DIR"
      contains: "def ico_bytes"
    - path: kicad_lib_manager/resources/app_icon.ico
      provides: "the 7-size icon built from the owner's picture"
    - path: kicad_lib_manager/resources/app_icon.png
      provides: "the 256x256 icon picture"
    - path: kicad_lib_manager/app_icon.py
      provides: "APP_USER_MODEL_ID, icon_path(), load_app_icon() -> QIcon | None, apply_app_icon(app) -> bool, set_app_user_model_id(platform=None) -> bool"
      contains: "def apply_app_icon"
    - path: kicad_lib_manager/startup.py
      provides: "run() sets the AppUserModelID before the QApplication and the window icon before start_window"
      contains: "apply_app_icon(app)"
    - path: tests/test_app_icon.py
      provides: "script tests on a synthetic picture, committed-asset structure tests, loader, fail-safe and AppUserModelID tests, startup.run wiring tests"
  key_links:
    - from: kicad_lib_manager/startup.py
      to: kicad_lib_manager/app_icon.py
      via: "run() calls set_app_user_model_id() before QApplication.instance() or QApplication(...), then apply_app_icon(app) before start_window(argv, os.environ)"
      pattern: "apply_app_icon\\(app\\)"
    - from: kicad_lib_manager/app_icon.py
      to: kicad_lib_manager/resources/app_icon.ico
      via: "icon_path() = Path(__file__).resolve().parent / resources / app_icon.ico; ICONDIR parsed with struct; each PNG entry decoded with QImage.fromData and added with QIcon.addPixmap"
      pattern: "\"resources\""
    - from: scripts/make_app_icon.py
      to: kicad_lib_manager/resources/app_icon.ico
      via: "DEFAULT_OUT_DIR; ico_bytes() writes the ICONDIR container of the PNG entries"
      pattern: "DEFAULT_OUT_DIR"
---

<objective>
Give the app its own icon (owner request; the owner made the picture). The source is the owner's PNG, a 1024-ish px
RGBA picture outside the repository. Its path is given to the executor in the orchestrator prompt only. In every
tracked file, in this plan and in the SUMMARY it is written `<owner PNG>`, never as a real path.

1. A small committed script, scripts/make_app_icon.py (PySide6 only, no new dependency), builds the icon assets once
   from the picture: kicad_lib_manager/resources/app_icon.png (256x256) and kicad_lib_manager/resources/app_icon.ico
   (16, 24, 32, 48, 64, 128, 256, PNG-compressed entries in an ICONDIR container written with struct). The generated
   files are committed.
2. A helper module, kicad_lib_manager/app_icon.py, loads the icon from the package folder and sets it on the
   QApplication, so every window carries it. On Windows it also sets an explicit AppUserModelID so the taskbar shows
   the app's icon instead of Python's. startup.run() calls both before the first window.
3. Offline tests in tests/test_app_icon.py (no network, no real KiCad).
4. CLAUDE.md names the resources folder and the script.

Task order follows the orchestrator's split, with the build script and assets first because the helper's tests load
the real committed icon. This is a horizontal split with no tracer task: the slice is small and the Qt calls it needs
were checked in the project env while planning (see Interfaces).

Purpose: the title bars and the Windows taskbar show the app's own icon instead of Qt's and Python's defaults.
Output: the script, the two committed icon files, the helper, the startup wiring, one new test module and one
CLAUDE.md line plus a mention in the scripts bullet.
</objective>

<execution_context>
@.claude/gsd-core/workflows/execute-plan.md
@.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@kicad_lib_manager/startup.py

Read only these ranges (Grep for the names first):
- kicad_lib_manager/catalog/kicad_pcm.py `_known_documents_folder` (about lines 481-508): how the package already uses
  ctypes on Windows (import inside the function, `ctypes.windll.shell32`, narrow fallback).
- tests/test_skip_budget.py lines 1-20: how a test loads a scripts/ module by path (`importlib.util.spec_from_file_location`,
  `from runfixtures import REPO_ROOT`).
- scripts/check_skip_budget.py lines 1-20: the root-script header (shebang, module docstring with Usage).

## Project rules for the executor (from the orchestrator; follow them exactly)

- CRLF files: kicad_lib_manager/startup.py, kicad_lib_manager/main_window.py, CLAUDE.md, kicad_lib_manager/widgets/help_dialog.py,
  kicad_lib_manager/models.py, kicad_lib_manager/library_scanner.py, kicad_lib_manager/kicad_files.py,
  kicad_lib_manager/widgets/library_table.py, and tests/test_main_window*.py except tests/test_main_window_addons.py. Edit them
  with the Edit tool only, never `sed -i` and never a whole-file Write. Run `file <path>` on any existing file before
  editing it and keep its line endings. This plan edits only startup.py and CLAUDE.md of that list. New files
  (scripts/make_app_icon.py, kicad_lib_manager/app_icon.py, tests/test_app_icon.py) use LF.
- Interpreter: `env/Scripts/python.exe` (never MSYS2 python).
- Before every commit run `./env/Scripts/python.exe scripts/prepublish_scan.py --tree --path <each file of the commit> --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"`.
  No workstation path (a drive-letter path into the user profile or into the clone folders) in any tracked file,
  this plan's text and the SUMMARY included. If the scan flags anything, including a chance match inside a generated
  binary, stop and report it. Never bypass the scan.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No Claude-Session line, no `--no-verify`,
  never rewrite history. Sequential executor on main.
- Quick gate at the end: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (about 95 s; run it in
  the foreground from Git Bash at the repository root).

## Interfaces (to create; checked in the project env, PySide6 6.12, while planning)

Checked facts that the executor can rely on:
- QImage works with no QGuiApplication: loading and saving PNG to a QBuffer, `copy`, `scaled` with SmoothTransformation,
  and `bits()` / `constBits()` as memoryviews (`bits()` is writable).
- `QImage.copy(QRect)` with a rectangle that reaches outside the picture fills the outside with zero bytes, which is
  fully transparent in Format_RGBA8888.
- Text metadata of a loaded PNG (QImage text keys) survives `copy`, `convertToFormat` and `scaled`, and the PNG writer
  writes it back as tEXt chunks. A QImage built from raw bytes (`QImage(data, w, h, bytesPerLine, Format_RGBA8888).copy()`)
  has no text keys.
- The PNG writer gives colour type 6 (RGBA), bit depth 8, for a 32-bit format, also for a fully opaque picture, and
  writes the same bytes for the same pixels.
- `QIcon.addPixmap` with several sizes makes `availableSizes()` list every size, and `QGuiApplication.setWindowIcon`
  keeps them.

scripts/make_app_icon.py (new, LF):
- `SIZES = (16, 24, 32, 48, 64, 128, 256)`, `NOISE_ALPHA = 8`, `PADDING = 0.04`, `PNG_SIZE = 256`
- `DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "kicad_lib_manager" / "resources"` (from the script's
  location, never the working directory)
- `class IconError(Exception)`, `clear_noise(image: QImage) -> QImage`, `content_box(image: QImage) -> QRect | None`,
  `square_master(image: QImage, box: QRect) -> QImage`, `png_bytes(image: QImage) -> bytes`,
  `ico_bytes(entries: list[tuple[int, bytes]]) -> bytes`, `main(argv: list[str] | None = None) -> int`

kicad_lib_manager/app_icon.py (new, LF):
- `APP_USER_MODEL_ID = "KiCadExtLibManager.App"`
- `icon_path() -> Path`: `Path(__file__).resolve().parent / "resources" / "app_icon.ico"`
- `load_app_icon() -> QIcon | None`: call it after the QApplication exists
- `apply_app_icon(app: QGuiApplication) -> bool`: True when the icon was set
- `set_app_user_model_id(platform: str | None = None) -> bool`: None reads sys.platform at call time, the same pattern
  as `catalog/kicad_pcm.documents_folder`
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: build script, generated icon files and their tests</name>
  <files>scripts/make_app_icon.py, kicad_lib_manager/resources/app_icon.png, kicad_lib_manager/resources/app_icon.ico, tests/test_app_icon.py</files>
  <precondition>The orchestrator prompt names `<owner PNG>`, and that file exists and loads as a non-null QImage. Halt and report if it does not.</precondition>
  <behavior>
    - A synthetic 200x120 RGBA picture (tmp_path) with an opaque red 100x60 block at x 90..189, y 30..89, noise pixels of alpha 5, 7 and 3 in three corners, and a planted text key `Comment` = `planted-metadata-marker`, run through `main([picture, "--out-dir", out])`, returns 0 and writes exactly app_icon.png and app_icon.ico into `out`, and nothing else
    - The 256 PNG is 256x256 with alpha 0 in all four corners and an opaque red centre. The bounding box of its pixels with alpha 128 or more is centred: left and right margins differ by 2 px at most, top and bottom too, and the left margin is between 7 and 13 px (about 4% padding). With the noise kept, the content would be far off centre
    - `clear_noise` on a 3x1 picture with alphas 7, 8, 255 gives alphas 0, 8, 255, and the cleared pixel is 0,0,0,0
    - The .ico parsed with struct in the test (written independently of the script) has reserved 0, type 1, count 7. The width and height bytes are 16, 24, 32, 48, 64, 128, 0, with planes 1, bit count 32 and colour count 0. Every entry lies inside the file, the entries follow each other without gaps, and each starts with the PNG signature. Its IHDR gives the entry's size (256 for 0), bit depth 8 and colour type 6. The 256 entry's bytes equal app_icon.png's bytes
    - No output holds the planted marker, and no PNG of the outputs has a tEXt, iTXt, zTXt or eXIf chunk (walk the PNG chunks by their length fields, not a raw byte search)
    - Two runs on the same picture into two folders give identical bytes
    - A missing picture, a file of non-PNG bytes, and a fully transparent picture (every alpha below 8) each return 1 with one reason line on stderr. No output folder or file is created
    - `DEFAULT_OUT_DIR` equals REPO_ROOT / kicad_lib_manager / resources
    - The committed kicad_lib_manager/resources/app_icon.ico and app_icon.png pass the same structure checks (7 sizes, PNG entries, IHDR sizes, colour type 6, no text chunks, 256 entry equals the PNG), and app_icon.png is 256x256 with transparent corners
  </behavior>
  <action>
RED first: create tests/test_app_icon.py (new, LF, module docstring naming quick 261201-iqn). Load the script by path the
way tests/test_skip_budget.py does (`spec_from_file_location("make_app_icon", REPO_ROOT / "scripts" / "make_app_icon.py")`).
Write test-local helpers that parse an ICONDIR and its ICONDIRENTRY records with struct (little-endian, 6-byte header,
16-byte entries) and walk PNG chunks (8-byte signature, then length, type, data and CRC per chunk; IHDR gives width,
height, bit depth and colour type). Write the tests of the behavior block. Build the synthetic picture with QImage
Format_RGBA8888: fill it transparent, paint the block and the noise pixels with setPixelColor, call setText, and save it
as PNG into tmp_path. Every script call in a test passes `--out-dir` under tmp_path. Never call main without
`--out-dir` in a test: that would overwrite the committed files. Run the tests and see them fail (the script is
missing).

GREEN: create scripts/make_app_icon.py (new, LF). Give it the root-script header: `#!/usr/bin/env python3`, a module
docstring with `Usage: python scripts/make_app_icon.py PICTURE [--out-dir FOLDER]` and the steps below, and
`if __name__ == "__main__": sys.exit(main())`. Import from PySide6.QtCore and PySide6.QtGui only (QImage, QBuffer,
QByteArray, QIODevice, QRect, Qt). Create no QGuiApplication: QImage needs none.
- Load: `QImage(str(picture))`. A null image raises IconError ("cannot read <name> as a picture").
- clear_noise: convert to Format_RGBA8888 (byte order R, G, B, A on every platform). Copy the bytes row by row,
  honouring bytesPerLine. Set all four bytes of every pixel whose alpha is below NOISE_ALPHA to 0. Build a fresh
  QImage from that bytearray (`QImage(data, w, h, bytesPerLine, Format_RGBA8888).copy()`), so no text key of the
  source picture (author, software, a path) reaches the outputs.
- content_box: the bounding QRect of pixels with alpha above 0 after cleaning, or None when there are none. In that
  case main reports "the picture has no visible pixels" through IconError.
- square_master: `pad = max(1, round(PADDING * max(w, h)))` and `side = max(w, h) + 2 * pad`. The square's top-left is
  `box.left() - (side - w) // 2`, `box.top() - (side - h) // 2`. Take `image.copy(QRect(left, top, side, side))`: the
  part outside the picture comes out transparent. Convert it to Format_ARGB32_Premultiplied, so smooth scaling leaves
  no dark fringe on soft edges.
- For each size in SIZES: `master.scaled(size, size, IgnoreAspectRatio, SmoothTransformation)`, each from the master,
  never one scaled picture from another. Convert to Format_ARGB32, then png_bytes. png_bytes saves "PNG" into a
  QBuffer over a QByteArray; a failed save raises IconError.
- ico_bytes: ICONDIR `<HHH` (0, 1, count), then one `<BBBBHHII` entry per image: width % 256, height % 256 (so 256 is
  stored as 0), colour count 0, reserved 0, planes 1, bit count 32, data length, and data offset (6 + 16 * count + the
  lengths before it). Then the PNG data in the same order, smallest size first. Do not use QImageWriter's ico plugin.
- main: argparse with `picture` and `--out-dir` (default DEFAULT_OUT_DIR). Compute every byte string first. Only then
  create the output folder (parents, exist_ok) and write app_icon.png (exactly the 256 entry's bytes) and app_icon.ico
  with write_bytes. Print one line per file written with its size in bytes. IconError and OSError print one line
  `make_app_icon: <reason>` to stderr and return 1, so a failure writes nothing.

Run the tests until the script tests pass. Then generate the committed files:
`./env/Scripts/python.exe scripts/make_app_icon.py "<owner PNG>"` (the real path from the orchestrator prompt; do not
copy the picture into the repository). View kicad_lib_manager/resources/app_icon.png with the Read tool to check it
is the owner's picture, cropped, centred and not cut off. Note anything odd in the SUMMARY. Run the
committed-asset tests.

Commit kicad_lib_manager/resources/app_icon.png, kicad_lib_manager/resources/app_icon.ico, scripts/make_app_icon.py
and tests/test_app_icon.py as `feat(icon): build the app icon files from the owner's picture`, after a clean
pre-publish scan of those four files. Git must see the two icon files as binary (they hold NUL bytes in their first
bytes, and the repository has no text attribute for them): check with `git ls-files --eol` after the commit.
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_app_icon.py tests/test_skip_budget.py -q -p no:cacheprovider</automated>
    <automated>./env/Scripts/python.exe -c "import struct,pathlib; d=pathlib.Path('kicad_lib_manager/resources/app_icon.ico').read_bytes(); n=struct.unpack('<HHH',d[:6]); print(int(n==(0,1,7) and [d[6+16*k] for k in range(7)]==[16,24,32,48,64,128,0]))" # ICONDIR holds the 7 sizes, 256 stored as 0 [HEAD=absent EXPECT==1]</automated>
    <automated>./env/Scripts/python.exe -c "import pathlib; print(sum(c in pathlib.Path(p).read_bytes() for p in ('kicad_lib_manager/resources/app_icon.png','kicad_lib_manager/resources/app_icon.ico') for c in (b'tEXt',b'iTXt',b'zTXt',b'eXIf')))" # text chunks in the committed icons; a master copied from the loaded picture instead of built from raw bytes carries a source text key and prints 2 or more for a picture with metadata [HEAD=absent EXPECT==0]</automated>
    <automated>eol=$(git ls-files --eol kicad_lib_manager/resources) && printf '%s\n' "$eol" | grep -c 'i/-text' # binary icon files in the index, after the commit [HEAD=0 EXPECT==2]</automated>
    <automated>./env/Scripts/python.exe scripts/prepublish_scan.py --tree --path scripts/make_app_icon.py --path kicad_lib_manager/resources/app_icon.png --path kicad_lib_manager/resources/app_icon.ico --path tests/test_app_icon.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"</automated>
  </verify>
  <done>scripts/make_app_icon.py turns a picture into the two icon files as specified. The committed app_icon.ico holds the 7 PNG entries and app_icon.png is the 256 entry with transparent corners. Neither file carries text metadata. The script tests and the committed-asset tests pass. The picture was viewed and looks right. One commit made after a clean scan, with the icon files seen by git as binary.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: icon helper and startup wiring (window icon and Windows taskbar)</name>
  <files>kicad_lib_manager/app_icon.py, kicad_lib_manager/startup.py, tests/test_app_icon.py</files>
  <behavior>
    - `icon_path()` is kicad_lib_manager/resources/app_icon.ico beside the module, and the file exists. After `monkeypatch.chdir(tmp_path)`, `load_app_icon()` still returns an icon
    - After `apply_app_icon(qapp)` returns True, `qapp.windowIcon()` is not null and its availableSizes are exactly the squares 16, 24, 32, 48, 64, 128 and 256. A new top-level QWidget's `windowIcon()` has the same sizes, which is what "every window carries it" means for Qt
    - With `icon_path` monkeypatched to a missing file, a folder, a file of garbage bytes, a real ico cut to its first 40 bytes, an ICONDIR whose entry points past the end, and an ico whose entries are zeros instead of PNG data: `load_app_icon()` returns None, `apply_app_icon(qapp)` returns False without raising, and the window icon's null state and sizes are what they were before
    - With `ctypes.windll` monkeypatched (raising=False) to a fake whose shell32 records the calls: `set_app_user_model_id(platform="win32")` returns True and records exactly `["KiCadExtLibManager.App"]`. With "linux" and "darwin" it returns False and records nothing. A fake that raises OSError, a fake with no shell32 attribute, and a fake that returns a non-zero HRESULT each give False without raising
    - `startup.run(["prog"])` with `startup.set_app_user_model_id`, `startup.apply_app_icon` and `startup.start_window` replaced by recorders (start_window returns 0) returns 0. It calls them in the order app id, icon, start_window, and apply_app_icon receives `QApplication.instance()`
    - `startup.run(["prog"])` with only the app id and start_window replaced (start_window returns 0) leaves the 7-size icon on the QApplication
    - Every test that can set the window icon uses a fixture that saves `qapp.windowIcon()` before the test and calls `qapp.setWindowIcon(saved)` after it (the QApplication is shared by every test of the worker)
  </behavior>
  <action>
RED first: add the tests of the behavior block to tests/test_app_icon.py (LF), including the window-icon restore fixture
(for example `keep_window_icon(qapp)`). The fake shell32 is a small class with a `SetCurrentProcessExplicitAppUserModelID`
method that appends its argument to a list and returns 0 (or raises, or returns 1 for the failure cases). Install it
with `monkeypatch.setattr(ctypes, "windll", SimpleNamespace(shell32=fake), raising=False)`, which also works where
ctypes has no windll. No test calls the real shell32. Run them and see them fail (the module is missing).

GREEN: create kicad_lib_manager/app_icon.py (new, LF, one-line module docstring: the app icon on every window and the
Windows taskbar, quick 261201-iqn). Imports: struct, sys, pathlib.Path, and from PySide6.QtGui QGuiApplication, QIcon,
QImage, QPixmap. Annotations must name only imported names (tests/test_annotations_resolve.py imports every module).
- load_app_icon: read `icon_path().read_bytes()`. Check the ICONDIR (reserved 0, type 1, count 1 to 64) and that every
  entry's offset and length lie inside the data. Decode each entry with `QImage.fromData(entry_bytes, "PNG")`, skip a
  null image, and add the rest with `icon.addPixmap(QPixmap.fromImage(image))`. Return None on OSError, struct.error
  or ValueError, or when no entry decoded. Never log, never raise: a missing or unreadable icon must not stop the
  start (orchestrator rule: no log, keep Qt's default). Parsing the PNG entries ourselves avoids Qt's ico image plugin,
  which a frozen build may not ship.
- apply_app_icon(app): `icon = load_app_icon()`. When it is not None, `app.setWindowIcon(icon)` and return True, else
  return False.
- set_app_user_model_id(platform=None): resolve platform from sys.platform when None. Return False at once unless it is
  "win32". Then, inside `try`: `import ctypes`, call
  `ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)` (a Python str goes as a wide
  string, so no argtypes are needed), and return True only when the result is 0. Any exception is ignored and returns
  False (orchestrator rule: any exception ignored).

Wire kicad_lib_manager/startup.py (CRLF: check `file` first, Edit tool only). Add
`from .app_icon import apply_app_icon, set_app_user_model_id` to the package imports. Import the module-level names,
so the tests can monkeypatch `startup.apply_app_icon` and `startup.set_app_user_model_id`. In `run()`:
- call `set_app_user_model_id()` after `_cli, rest = parse_args(argv)` and before the
  `app = QApplication.instance() or QApplication(...)` line, with a one-line comment: Windows wants the ID before any
  window, so the taskbar groups the app under its own icon and not Python's;
- call `apply_app_icon(app)` right after that line and before `outcome = start_window(argv, os.environ)`, so the
  first-run window, the fatal-start message box and the main window all carry the icon.
Change nothing else in startup.py.

Run the tests, then the verify commands. Commit kicad_lib_manager/app_icon.py, kicad_lib_manager/startup.py and
tests/test_app_icon.py as `feat(startup): give every window and the Windows taskbar the app icon`, after a clean
pre-publish scan of those three files.
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_app_icon.py tests/test_startup.py tests/test_scratch_root.py tests/test_layering.py tests/test_annotations_resolve.py tests/test_procs.py tests/test_gitops.py tests/test_first_run_dialog.py -q -p no:cacheprovider</automated>
    <automated>./env/Scripts/python.exe -c "t=open('kicad_lib_manager/startup.py',encoding='utf-8').read(); i=[t.find(s) for s in ('set_app_user_model_id()','QApplication.instance() or','apply_app_icon(app)','start_window(argv, os.environ)')]; print(int(min(i)>=0 and i==sorted(i)))" # call order in run() [HEAD=0 EXPECT==1]</automated>
    <automated>grep -v '^ *#' kicad_lib_manager/startup.py | grep -c 'from .app_icon import apply_app_icon, set_app_user_model_id' # [HEAD=0 EXPECT==1]</automated>
    <automated>grep -c '^APP_USER_MODEL_ID = "KiCadExtLibManager.App"' kicad_lib_manager/app_icon.py # [HEAD=absent EXPECT==1]</automated>
    <automated>grep -c '^def load_app_icon\|^def apply_app_icon\|^def set_app_user_model_id\|^def icon_path' kicad_lib_manager/app_icon.py # [HEAD=absent EXPECT==4]</automated>
    <automated>./env/Scripts/python.exe scripts/prepublish_scan.py --tree --path kicad_lib_manager/app_icon.py --path kicad_lib_manager/startup.py --path tests/test_app_icon.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"</automated>
  </verify>
  <done>startup.run sets the AppUserModelID (Windows only) before the QApplication and the 7-size window icon before the first window. A missing or broken icon file and a failing shell32 call are ignored silently. startup.py keeps its CRLF endings and changes only by the import and the two calls. Tests restore the shared window icon. One commit made after a clean scan.</done>
</task>

<task type="auto">
  <name>Task 3: CLAUDE.md line and the quick gate</name>
  <files>CLAUDE.md</files>
  <action>
CLAUDE.md is CRLF: check `file CLAUDE.md` first and use the Edit tool only. In `## Repository Structure` make two
changes and nothing else.

First, under the `kicad_lib_manager/` sub-bullets, right after the line that starts with two spaces and
`- `widgets/` —`, add one line with the same two-space indent. Its exact text after the indent is:

    - `resources/` — the app icon (`app_icon.ico`, `app_icon.png`), made by `scripts/make_app_icon.py` from the owner's picture and set on every window (and the Windows taskbar) by `app_icon.py`

Second, the `scripts/` bullet names `make_app_icon.py` after `check_skip_budget.py`. Its exact text becomes:

    - `scripts/` — `prepublish_scan.py`, `check_skip_budget.py`, `make_app_icon.py` (builds the app icon files from a picture), `split/` (the one-off repo split scripts)

Both lines use the em dash (—) like the lines around them.

Run the verify commands. The quick gate goes last, in the foreground from Git Bash at the repository root (about
95 s). A tests/test_githooks.py failure seen only under a PowerShell PATH is ignored. After the suite, the committed
icon files must be unchanged (no test wrote into kicad_lib_manager/resources). Then run the pre-publish scan of
CLAUDE.md and this plan's folder, and commit CLAUDE.md as
`docs(icon): name the app icon and its build script in CLAUDE.md` (same trailer rules).
  </action>
  <verify>
    <automated>grep -c 'make_app_icon.py' CLAUDE.md # [HEAD=0 EXPECT==2]</automated>
    <automated>grep -c '^  - `resources/` — the app icon' CLAUDE.md # [HEAD=0 EXPECT==1]</automated>
    <automated>./env/Scripts/python.exe -m pytest tests/test_docs_split.py -q -p no:cacheprovider</automated>
    <automated>./env/Scripts/python.exe -c "import pathlib; crlf=['kicad_lib_manager/startup.py','CLAUDE.md']; lf=['scripts/make_app_icon.py','kicad_lib_manager/app_icon.py','tests/test_app_icon.py']; r=lambda p: pathlib.Path(p).read_bytes(); bad=[p for p in crlf if b'\n' in r(p).replace(b'\r\n',b'')]+[p for p in lf if pathlib.Path(p).exists() and b'\r\n' in r(p)]; print(len(bad))" # files with wrong line endings [HEAD=0 EXPECT==0 GUARD MUTATION: rewriting startup.py with LF endings, by sed -i or a whole-file Write, prints 1]</automated>
    <automated>env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider</automated>
    <automated>st=$(git status --porcelain -- kicad_lib_manager/resources) && printf '%s' "$st" | grep -c . # icon files untouched by the suite [HEAD=0 EXPECT==0 GUARD MUTATION: a test calling main() without --out-dir rewrites the committed files and prints 1 or more when the bytes differ]</automated>
    <automated>./env/Scripts/python.exe scripts/prepublish_scan.py --tree --path CLAUDE.md --path .planning/quick/261201-iqn-give-the-app-its-icon-window-and-taskbar --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"</automated>
  </verify>
  <done>CLAUDE.md names kicad_lib_manager/resources/ and scripts/make_app_icon.py, with CRLF kept. The docs tests and the quick suite pass, and the committed icon files are unchanged after the suite. The scan of CLAUDE.md and the plan folder is clean. Three commits in all.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| owner's picture -> committed icon files | the source PNG may carry text metadata (author, software, a path) that must not reach a public repository |
| orchestrator prompt -> tracked text | the picture's real path lives only in the prompt and must not reach a tracked file, the plan or the SUMMARY |
| package resources -> app start | the icon file is read at every start; it may be missing, unreadable or damaged |
| app -> Windows shell | a shell32 call at start; it may be missing or fail |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-iqn-01 | Information Disclosure | scripts/make_app_icon.py output | medium | mitigate | clear_noise builds a fresh QImage from raw RGBA bytes, so no source text key reaches the outputs (checked while planning: copy, convertToFormat and scaled keep text keys and the PNG writer writes them). Task 1 tests a planted marker and walks the PNG chunks for tEXt, iTXt, zTXt and eXIf; a verify gate checks the committed files |
| T-iqn-02 | Information Disclosure | plan, SUMMARY, tracked files | medium | mitigate | The picture is written `<owner PNG>` everywhere; the real path comes only from the orchestrator prompt. The pre-publish scan with the deny-terms file runs on every committed file and on this plan's folder before each commit |
| T-iqn-03 | Denial of Service | app_icon.load_app_icon at start | medium | mitigate | OSError, struct.error and ValueError give None; the ICONDIR count and entry bounds are checked before slicing; null decodes are skipped; apply_app_icon keeps Qt's default; Task 2 tests a missing file, a folder, garbage, a truncated ico, an out-of-range entry and non-PNG entries |
| T-iqn-04 | Denial of Service | app_icon.set_app_user_model_id | low | mitigate | It runs only on win32, and any exception (no windll, no shell32, OSError) gives False; Task 2 tests each case with a fake shell32, so no test calls the real one |
| T-iqn-05 | Tampering | committed icon files | low | mitigate | Every test passes --out-dir under tmp_path; Task 3 checks `git status` of kicad_lib_manager/resources after the full suite; the script computes all bytes before it writes either file |
| T-iqn-06 | Tampering | line endings of the binaries and CRLF sources | low | mitigate | The repository has no text attribute and core.autocrlf is false; git sees the NUL-holding icon files as binary (`git ls-files --eol` gate); startup.py and CLAUDE.md are edited with the Edit tool only, with a line-ending gate |
| T-iqn-SC | Tampering | package installs | low | accept | This plan installs no package: PySide6 is already a dependency and struct and ctypes are stdlib |
</threat_model>

<verification>
- `./env/Scripts/python.exe -m pytest tests/test_app_icon.py tests/test_startup.py tests/test_scratch_root.py tests/test_layering.py tests/test_annotations_resolve.py tests/test_procs.py tests/test_gitops.py tests/test_first_run_dialog.py tests/test_docs_split.py tests/test_skip_budget.py -q -p no:cacheprovider` passes.
- `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (the quick suite, Git Bash, repository root) passes.
- The grep and python gates of the three tasks print their EXPECT values; the line-ending gate prints 0; `git status` of kicad_lib_manager/resources is clean after the suite.
- The pre-publish scan is clean before every commit; no workstation path and no real path of the owner's picture in any tracked file, this plan or the SUMMARY.
</verification>

<success_criteria>
- The title bar of every window shows the owner's icon, and on Windows the taskbar button shows it instead of Python's.
- The icon files are committed, built reproducibly by scripts/make_app_icon.py, with no metadata of the source picture.
- A missing or broken icon file or a failing shell32 call never stops or slows the start, and nothing is logged.
- CLAUDE.md names the resources folder and the script; the quick suite is green; three commits on main.
</success_criteria>

<output>
Create `.planning/quick/261201-iqn-give-the-app-its-icon-window-and-taskbar/261201-iqn-SUMMARY.md` when done. Include:
- The script's printed lines for the real run, with the picture written `<owner PNG>`, and the two file sizes.
- What the viewed app_icon.png showed (cropped, centred, nothing cut off), plus anything odd in the source (for example a large transparent border, or noise the cleaning removed).
- The AppUserModelID `KiCadExtLibManager.App` and where it is set (before the QApplication in startup.run).
- An owner check for later: start the app normally (not from a pinned Python shortcut) and look at the title bars of the main window, the Library Catalog and the User Guide, and at the taskbar button. Windows may need the app restarted, or the old pinned button unpinned, before the taskbar shows the new icon.
- The test count of tests/test_app_icon.py and the quick suite result.
</output>
