"""The pictures of the User Guide, their numbered tables and the code that makes them (Phase 22, plan 22-24).

The pictures are drawn by scripts/guide/capture_pictures.py from the real windows of scripts/guide/surfaces.py. These tests keep
the pieces true to each other without drawing a picture again: fonts and styles differ between machines, so they compare
names, counts, labels and sizes, never pixels. The text rules (no folder, name or address of a real PC) are checked on the
committed files and on the rules themselves; the capture runs the same rules on every text of a window while it draws.
"""

import ast
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from kicad_lib_manager.widgets import pic_browser
from kicad_lib_manager.widgets.help_dialog import HELP_PAGES, HelpDialog

ROOT = Path(__file__).resolve().parents[1]
GUIDE_SCRIPTS = ROOT / "scripts" / "guide"
GUIDE_DIR = ROOT / "kicad_lib_manager" / "resources" / "guide"
MAX_GUIDE_BYTES = 3_000_000
IMG = re.compile(r'<img src="(?P<name>[a-z0-9_-]+\.pic)" width="(?P<width>\d+)"')
ROW = re.compile(r'<tr><td width="26"[^>]*>.*?</td><td width="28%"><b>(?P<name>.*?)</b></td>', re.S)


def _load(name: str):
    """A module of scripts/guide by file name, without running surfaces.py (it moves the whole process into a scratch folder)."""
    spec = importlib.util.spec_from_file_location(f"guide_{name}", GUIDE_SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _every_spec() -> list[dict]:
    return json.loads((GUIDE_SCRIPTS / "pictures.json").read_text(encoding="utf-8"))["pictures"]


def _spec() -> list[dict]:
    """The pictures of the guide (the README's own pictures are drawn by the same command but are not kept in the guide)."""
    return [picture for picture in _every_spec() if picture.get("guide", True)]


def _surface_ids() -> set[str]:
    """The keys of SURFACES in surfaces.py, read from the source: importing the module would isolate this process."""
    tree = ast.parse((GUIDE_SCRIPTS / "surfaces.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SURFACES" for t in node.targets):
            return {key.value for key in node.value.keys}
    raise AssertionError("surfaces.py has no SURFACES")


def _page_of(picture: str) -> list[str]:
    return [key for key, page in HELP_PAGES.items() if f'src="{picture}"' in page]


def _table_names(page: str, picture: str) -> list[str]:
    """The control names of the table under a picture, in order (the rows up to the next picture or the end of its table)."""
    start = page.index(f'src="{picture}"')
    end = page.index("</table>", start)
    return [re.sub(r"<[^>]+>", "", m.group("name")).replace("&amp;", "&") for m in ROW.finditer(page[start:end])]


# ── the spec, the files and the pages agree ────────────────────────────────────────────────────


def test_every_picture_of_the_spec_has_a_surface_a_label_for_each_control_and_a_unique_name():
    pictures = _every_spec()
    assert len(pictures) >= 20
    names = [picture["name"] for picture in pictures]
    assert len(names) == len(set(names))
    surfaces = _surface_ids()
    for picture in pictures:
        assert re.fullmatch(pic_browser.PICTURE_NAME, picture["name"]), picture["name"]
        assert picture["surface"] in surfaces, picture["name"]
        assert picture["controls"] or not picture.get("guide", True), picture["name"]  # a guide picture numbers something
        assert len(picture["labels"]) == len(picture["controls"]), picture["name"]
        assert len(set(picture["controls"])) == len(picture["controls"]), picture["name"]


def test_every_picture_of_the_spec_exists_reads_and_has_no_stray_file_beside_it(qapp):
    names = {picture["name"] for picture in _spec()}
    assert {path.name for path in GUIDE_DIR.iterdir()} == names  # no unused file in the guide folder
    for name in sorted(names):
        picture = pic_browser.load_picture(name)
        assert picture is not None, name
        assert not picture.boundingRect().isEmpty(), name
        image = pic_browser.render_picture(picture, 100, 1.0)
        assert image is not None and any(bytes(image.constBits())), name


def test_every_picture_is_used_on_exactly_one_page_and_every_page_picture_is_in_the_spec():
    names = {picture["name"] for picture in _spec()}
    for name in names:
        assert len(_page_of(name)) == 1, f"{name} is on {_page_of(name)}"
        assert sum(page.count(f'src="{name}"') for page in HELP_PAGES.values()) == 1, name
    on_pages = {m.group("name") for page in HELP_PAGES.values() for m in IMG.finditer(page)}
    assert on_pages == names


def test_the_table_under_each_picture_has_a_row_for_each_numbered_control_named_as_the_spec_says():
    for picture in _spec():
        (key,) = _page_of(picture["name"])
        assert _table_names(HELP_PAGES[key], picture["name"]) == picture["labels"], picture["name"]


def test_a_page_never_asks_for_a_picture_wider_than_the_picture_is(qapp):
    for key, page in HELP_PAGES.items():
        for match in IMG.finditer(page):
            picture = pic_browser.load_picture(match.group("name"))
            assert int(match.group("width")) <= picture.boundingRect().width(), (key, match.group("name"))


def test_the_pictures_together_stay_below_three_megabytes():
    total = sum(path.stat().st_size for path in GUIDE_DIR.glob("*.pic"))
    assert 0 < total < MAX_GUIDE_BYTES


# ── the guide shows them without a sideways scroll bar and loads nothing else ─────────────────────


def test_no_page_with_a_picture_scrolls_sideways_at_the_first_size_of_the_guide(qtbot):
    keys = sorted({key for picture in _spec() for key in _page_of(picture["name"])})
    assert keys
    for key in keys:
        dialog = HelpDialog(topic=key)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.wait(250)  # the pane fits its pictures again 120 ms after a resize
        assert dialog._browser.horizontalScrollBar().maximum() == 0, key
        assert dialog._browser.picture_widths(), key  # the pictures of the page are drawn at a width


def test_the_browser_loads_a_picture_of_the_guide_folder_by_its_plain_name_and_nothing_else(qapp, tmp_path):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QImage

    name = _spec()[0]["name"]
    browser = pic_browser.PictureBrowser()
    image_resource = pic_browser.QTextDocument.ResourceType.ImageResource.value
    assert isinstance(browser.loadResource(image_resource, QUrl(name)), QImage)
    secret = tmp_path / "other.pic"
    secret.write_bytes((GUIDE_DIR / name).read_bytes())
    for bad in (
        f"../{name}", f"images/{name}", f"file:///{secret.as_posix()}", f"https://example.com/{name}", f"{name}?x=1",
        f"{name}#top", "..\\other.pic", "unknown.pic", "main-window-top.png", name.upper(), "",
    ):
        assert browser.loadResource(image_resource, QUrl(bad)) is None, bad
    assert browser.loadResource(pic_browser.QTextDocument.ResourceType.HtmlResource.value, QUrl(name)) is None


def test_a_picture_name_that_is_not_plain_is_not_loaded(qapp, tmp_path):
    assert pic_browser.load_picture("../x.pic") is None
    assert pic_browser.load_picture("a/b.pic") is None
    assert pic_browser.load_picture("a b.pic") is None
    assert pic_browser.load_picture("missing.pic") is None
    broken = tmp_path / "broken.pic"
    broken.write_bytes(b"not a recording")
    assert pic_browser.load_picture("broken.pic", tmp_path) is None


# ── nothing of a real PC is in a picture ────────────────────────────────────────────────────────


def test_the_text_rules_refuse_a_real_folder_a_home_folder_an_address_and_this_account():
    privacy = _load("privacy")
    drive, at, users = "C:", "@", "Us" + "ers"  # the texts are built from parts: the pre-publish scan reads this file too
    for text in (
        drive + "\\Users\\someone\\Documents", "D:" + "/Git_Repo" + "_Clones/library", "/c" + f"/{users}/someone/work",
        "%USER" + "PROFILE%\\x", drive + "\\Temp\\guide-pictures-abc", "alex" + at + "gmail.com",
        "someone" + at + "corp.example.net.evil.io",
    ):
        assert privacy.refused(text), text
    for name in privacy._OWN:
        assert privacy.refused(f"Library of {name}"), name


def test_the_text_rules_allow_the_made_up_samples():
    privacy = _load("privacy")
    sample = _load("sample")
    for text in (
        sample.SHOWN_COLLECTION, sample.SHOWN_PROJECT, sample.SHOWN_REMOTE, sample.PERSON, sample.PERSON_EMAIL, "LM324N",
        "https://github.com/example/example-parts", "Atomic_Amplifier_Operational", "KiCad > Preferences > Configure Paths",
    ):
        assert privacy.refused(text) is None, text


def test_no_recording_of_the_guide_holds_a_text_the_rules_refuse():
    privacy = _load("privacy")
    for path in sorted(GUIDE_DIR.glob("*.pic")):
        assert privacy.scan_bytes(path.read_bytes()) is None, path.name


def test_the_rules_see_a_forbidden_text_inside_a_recording(qapp, tmp_path):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPicture

    privacy = _load("privacy")
    picture = QPicture()
    painter = QPainter(picture)
    painter.drawText(10, 10, "C:" + "\\Users\\someone\\secret")
    picture.setBoundingRect(QRect(0, 0, 100, 20))
    painter.end()
    target = tmp_path / "leak.pic"
    assert picture.save(str(target))
    assert privacy.scan_bytes(target.read_bytes()) is not None


# ── the capture command ─────────────────────────────────────────────────────────────────────


def _run_capture(tmp_path, surfaces_source: str, picture: dict, *extra: str):
    """Run the capture engine in a child on the offscreen platform with a spec and a surfaces module of its own."""
    (tmp_path / "surfaces_under_test.py").write_text(surfaces_source, encoding="utf-8")
    (tmp_path / "pictures.json").write_text(json.dumps({"pictures": [picture]}), encoding="utf-8")
    user = tmp_path / "user"
    folders = {}
    for name in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME"):
        folders[name] = user / name
        folders[name].mkdir(parents=True, exist_ok=True)
    env = {name: str(path) for name, path in folders.items()}
    env.update(PATH=__import__("os").environ["PATH"], SYSTEMROOT=__import__("os").environ.get("SYSTEMROOT", ""))
    done = subprocess.run(
        [
            sys.executable, str(GUIDE_SCRIPTS / "capture_pictures.py"), "--platform", "offscreen", "--font", "Segoe UI",
            "--spec", str(tmp_path / "pictures.json"), "--surfaces", f"{tmp_path / 'surfaces_under_test.py'}:SURFACES",
            "--out", str(tmp_path / "out"), "--readme-out", str(tmp_path / "readme"), *extra,
        ],
        env=env, capture_output=True, text=True, timeout=120, cwd=str(ROOT), check=False,
    )
    return done, folders


_OK_SURFACE = '''
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

def build():
    window = QWidget()
    window.setObjectName("sampleWindow")
    layout = QVBoxLayout(window)
    button = QPushButton("Rescan")
    button.setObjectName("rescanButton")
    layout.addWidget(button)
    return window

SURFACES = {"sample": build}
'''
_PICTURE = {"name": "sample.pic", "surface": "sample", "group": ["rescanButton"], "controls": ["rescanButton"], "labels": ["Rescan"]}


def test_the_capture_command_makes_a_picture_and_leaves_the_user_folders_empty(tmp_path):
    done, folders = _run_capture(tmp_path, _OK_SURFACE, _PICTURE)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out" / "sample.pic").stat().st_size > 0
    for name, folder in folders.items():
        assert list(folder.iterdir()) == [], f"{name} was written to"


def test_the_capture_stops_when_a_label_is_not_a_text_of_the_window(tmp_path):
    done, _ = _run_capture(tmp_path, _OK_SURFACE, {**_PICTURE, "labels": ["Rescan all"]})
    assert done.returncode == 3
    assert "is no text of the window" in done.stderr


def test_the_capture_stops_with_the_text_it_refuses(tmp_path):
    source = _OK_SURFACE.replace('QPushButton("Rescan")', 'QPushButton("C:" + "\\\\Users\\\\someone")')
    done, _ = _run_capture(tmp_path, source, {**_PICTURE, "labels": ["x"]})
    assert done.returncode == 3
    assert "a text of the picture is refused (a drive path of this PC)" in done.stderr
    assert not (tmp_path / "out" / "sample.pic").exists()


@pytest.mark.parametrize(
    "call",
    ["QMessageBox.information(None, 't', 'x')", "QMessageBox().exec()", "QFileDialog.getOpenFileName()"],
)
def test_a_surface_that_opens_a_window_of_its_own_stops_the_capture(tmp_path, call):
    source = _OK_SURFACE.replace("from PySide6.QtWidgets import", "from PySide6.QtWidgets import QFileDialog, QMessageBox,").replace(
        "    layout.addWidget(button)\n", f"    layout.addWidget(button)\n    {call}\n"
    )
    done, _ = _run_capture(tmp_path, source, _PICTURE)
    assert done.returncode == 3
    assert "may not open a window of its own" in done.stderr


def test_a_surface_with_a_second_visible_window_stops_the_capture(tmp_path):
    source = _OK_SURFACE.replace(
        "    return window\n",
        "    other = QWidget()\n    other.setWindowTitle('Popup')\n    other.show()\n    global _keep\n    _keep = other\n    return window\n",
    )
    done, _ = _run_capture(tmp_path, source, _PICTURE)
    assert done.returncode == 3
    assert "a surface may be one window only" in done.stderr


def test_the_default_paths_of_the_capture_command_are_the_ones_of_the_guide():
    engine = _load("capture_pictures")
    assert engine.DEFAULT_OUT == GUIDE_DIR
    assert engine.DEFAULT_SPEC == GUIDE_SCRIPTS / "pictures.json"
    assert engine.DEFAULT_README_OUT == ROOT / "docs" / "images"


def test_surfaces_isolate_the_process_before_the_app_is_imported():
    source = (GUIDE_SCRIPTS / "surfaces.py").read_text(encoding="utf-8")
    top_level = [node for node in ast.parse(source).body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any((getattr(n, "module", "") or "").startswith("kicad_lib_manager") for n in top_level)
    assert source.index("_isolate_environment()\n") < source.index("def prepare(")
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "KICAD_CONFIG_HOME", "APPDATA", "USERPROFILE"):
        assert name in source


# ── the README's pictures ────────────────────────────────────────────────────────────────────


def test_the_readme_shows_its_pictures_with_an_alt_text_and_docs_images_holds_no_other_file():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    made = {picture["readme"] for picture in _every_spec() if picture.get("readme")}
    assert len(made) >= 2
    assert {path.name for path in (ROOT / "docs" / "images").iterdir()} == made
    for name in made:
        found = re.search(r"!\[([^\]]{20,})\]\(docs/images/" + re.escape(name) + r"\)", readme)
        assert found is not None, f"README.md shows no {name} with an alt text of at least 20 characters"
        assert (ROOT / "docs" / "images" / name).stat().st_size > 10_000


def test_the_readme_pictures_hold_no_numbered_circle_and_are_not_kept_in_the_guide_folder():
    for picture in _every_spec():
        if picture.get("readme"):
            assert picture.get("guide") is False and picture["controls"] == [], picture["name"]
            assert not (GUIDE_DIR / picture["name"]).exists()


# ── plan 22-26: the made-up package, the unhinted text, the circle placement ─────────────────────


def test_the_made_up_package_is_a_zip_of_a_symbol_a_footprint_and_a_3d_model_the_importer_reads(tmp_path):
    from kicad_lib_manager.importer.package import open_package

    sample = _load("sample")
    zip_path = sample.write_vendor_package(tmp_path / "downloads")
    assert zip_path.name == sample.IMPORT_ZIP and zip_path.suffix == ".zip"
    with open_package(zip_path, tmp_path) as package:
        kinds = sorted(file.kind for file in package.files)
        assert not [issue for issue in package.issues if issue.severity.name == "ERROR"], package.issues
    assert "symbol" in " ".join(kinds) and "footprint" in " ".join(kinds) and "model" in " ".join(kinds), kinds


def test_the_made_up_package_names_a_well_known_part_and_nothing_of_a_vendor_download(tmp_path):
    sample = _load("sample")
    privacy = _load("privacy")
    text = sample.vendor_symbol_bytes().decode("ascii") + sample.vendor_footprint_bytes().decode("ascii")
    assert sample.IMPORT_PART in text and privacy.refused(text) is None
    assert sample.IMPORT_PART not in [part[1] for part in sample.PARTS]  # the part is new to the sample collection


def test_the_engine_makes_every_font_unhinted_so_a_recording_scales_linearly(qapp):
    from PySide6.QtGui import QFont

    engine = _load("capture_pictures")
    before = QFont(qapp.font())
    try:
        engine.unhinted_app_font(qapp)
        assert qapp.font().hintingPreference() == QFont.HintingPreference.PreferNoHinting
    finally:
        qapp.setFont(before)


def test_a_circle_can_be_asked_to_stand_right_of_its_control_and_a_stray_name_is_refused(tmp_path):
    engine = _load("capture_pictures")
    spec = tmp_path / "pictures.json"
    base = {"name": "x.pic", "surface": "s", "group": ["a"], "controls": ["a"], "labels": ["A"]}
    spec.write_text(json.dumps({"pictures": [{**base, "after": ["a"]}]}), encoding="utf-8")
    assert engine.load_specs(spec)[0].after == ("a",)
    spec.write_text(json.dumps({"pictures": [{**base, "after": ["b"]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="'after' names no numbered control"):
        engine.load_specs(spec)


def test_a_circle_asked_to_stand_right_goes_right_even_on_a_list_row(qapp):
    from PySide6.QtCore import QRect

    engine = _load("capture_pictures")
    row = QRect(30, 40, 200, 20)
    bounds = QRect(0, 0, 300, 100)
    (inside,) = engine.place_callouts([row], bounds, "x", kinds=["list"])
    (outside,) = engine.place_callouts([row], bounds, "x", kinds=["list"], after_first=[True])
    assert inside.x() < row.right() < outside.x()


def test_every_picture_that_asks_for_a_right_hand_circle_names_a_numbered_control():
    for picture in _every_spec():
        assert set(picture.get("after", [])) <= set(picture["controls"]), picture["name"]
