"""KiCad's settings and add-on folder, and its record of installed add-ons (Phase 17, plan 17-28; D-42, D-43, D-49)."""

import json
import os
import stat
from pathlib import Path

import pcmfixtures
import pytest

from kicad_lib_manager import userdirs
from kicad_lib_manager.catalog import kicad_pcm
from kicad_lib_manager.catalog.kicad_pcm import documents_folder as real_documents_folder
from kicad_lib_manager.models import Issue, Severity

# -- the newest KiCad and the add-on folder ------------------------------------------------------


def test_newest_settings_folder_only(tmp_path):
    base = tmp_path / "kicad"
    pcmfixtures.make_kicad_config(base, "9.0", third_party=tmp_path / "tp9")
    pcmfixtures.make_kicad_config(base, "10.0", third_party=tmp_path / "tp10")
    setup = kicad_pcm.locate(config_base=base)
    assert not isinstance(setup, Issue)
    assert setup.version == (10, 0)
    assert setup.config_dir == base / "10.0"
    assert setup.var_name == "KICAD10_3RD_PARTY"
    assert setup.third_party == tmp_path / "tp10"


def test_no_settings_folder_is_an_issue(tmp_path):
    issue = kicad_pcm.locate(config_base=tmp_path / "nothing")
    assert isinstance(issue, Issue) and issue.code == "kicad.not_found"


def test_add_on_folder_order(tmp_path):
    base = tmp_path / "kicad"
    documents = tmp_path / "docs"
    file_dir, other, env_dir = tmp_path / "from_file", tmp_path / "from_nine", tmp_path / "from_env"
    environ = {"KICAD10_3RD_PARTY": str(env_dir), "KICAD_DOCUMENTS_HOME": str(documents)}

    def locate(*, environ):
        return kicad_pcm.locate(config_base=base, environ=environ)

    # the exact name in kicad_common.json wins over everything
    pcmfixtures.make_kicad_config(base, "10.0", third_party=file_dir)
    setup = locate(environ=environ)
    assert (setup.third_party, setup.third_party_from) == (file_dir, "settings")

    # only another version's variable there: it is used
    common = base / "10.0" / "kicad_common.json"
    common.write_text('{"environment": {"vars": {"KICAD9_3RD_PARTY": "%s"}}}' % str(other).replace("\\", "/"), encoding="utf-8")
    setup = locate(environ=environ)
    assert (setup.third_party, setup.third_party_from) == (other, "settings-other-version")

    # neither in the file: the environment's exact variable
    common.write_text('{"environment": {"vars": null}}', encoding="utf-8")
    setup = locate(environ=environ)
    assert (setup.third_party, setup.third_party_from) == (env_dir, "environment")

    # none: the default below Documents
    setup = locate(environ={"KICAD_DOCUMENTS_HOME": str(documents)})
    assert (setup.third_party, setup.third_party_from) == (documents / "KiCad" / "10.0" / "3rdparty", "default")


def test_a_value_that_is_not_absolute_is_skipped(tmp_path):
    base = tmp_path / "kicad"
    folder = pcmfixtures.make_kicad_config(base, "10.0")
    (folder / "kicad_common.json").write_text(
        '{"environment": {"vars": {"KICAD10_3RD_PARTY": "relative/folder", "KICAD9_3RD_PARTY": "${SOMETHING}/x"}}}',
        encoding="utf-8",
    )
    setup = kicad_pcm.locate(config_base=base, environ={"KICAD_DOCUMENTS_HOME": str(tmp_path / "docs")})
    assert setup.third_party_from == "default"


def test_documents_folder(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    # KICAD_DOCUMENTS_HOME wins whatever the platform
    for platform in ("win32", "darwin", "linux"):
        assert real_documents_folder(environ={"KICAD_DOCUMENTS_HOME": str(tmp_path / "set")}, platform=platform) == tmp_path / "set"
    # Windows asks the system's known Documents folder, and falls back to the home folder's Documents
    monkeypatch.setattr(kicad_pcm, "_known_documents_folder", lambda: tmp_path / "redirected")
    assert real_documents_folder(environ={}, platform="win32") == tmp_path / "redirected"
    monkeypatch.setattr(kicad_pcm, "_known_documents_folder", lambda: None)
    assert real_documents_folder(environ={}, platform="win32") == home / "Documents"
    # macOS is ~/Documents; elsewhere XDG_DATA_HOME, else ~/.local/share (KiCad's rule)
    assert real_documents_folder(environ={}, platform="darwin") == home / "Documents"
    assert real_documents_folder(environ={"XDG_DATA_HOME": str(tmp_path / "xdg")}, platform="linux") == tmp_path / "xdg"
    assert real_documents_folder(environ={}, platform="linux") == home / ".local" / "share"


def test_scratch_isolates_the_add_on_folder(tmp_path):
    scratch = tmp_path / "scratch"
    outside = tmp_path / "real_addons"
    inside = scratch / "chosen"
    config = scratch / "kicad"
    userdirs.set_scratch_root(scratch)
    pcmfixtures.make_kicad_config(config, "10.0")
    common = config / "10.0" / "kicad_common.json"

    setup = kicad_pcm.locate(environ={"KICAD_DOCUMENTS_HOME": str(tmp_path / "real_docs")})
    assert setup.third_party == scratch / "documents" / "KiCad" / "10.0" / "3rdparty"
    assert setup.third_party_from == "default"

    # a configured folder outside the scratch folder is ignored, in the file and in the environment
    common.write_text('{"environment": {"vars": {"KICAD10_3RD_PARTY": "%s"}}}' % str(outside).replace("\\", "/"), encoding="utf-8")
    setup = kicad_pcm.locate(environ={"KICAD10_3RD_PARTY": str(outside)})
    assert setup.third_party == scratch / "documents" / "KiCad" / "10.0" / "3rdparty"

    # one inside is honoured (the rehearsal sets one in the scratch kicad_common.json)
    common.write_text('{"environment": {"vars": {"KICAD10_3RD_PARTY": "%s"}}}' % str(inside).replace("\\", "/"), encoding="utf-8")
    setup = kicad_pcm.locate()
    assert (setup.third_party, setup.third_party_from) == (inside, "settings")
    common.write_text('{"environment": {"vars": null}}', encoding="utf-8")
    setup = kicad_pcm.locate(environ={"KICAD10_3RD_PARTY": str(inside)})
    assert (setup.third_party, setup.third_party_from) == (inside, "environment")


# -- KiCad's add-on settings ---------------------------------------------------------------------


def test_pcm_settings(tmp_path):
    base = tmp_path / "kicad"
    environ = {"KICAD_DOCUMENTS_HOME": str(tmp_path / "docs")}
    # no kicad.json at all: KiCad's defaults
    pcmfixtures.make_kicad_config(base, "10.0")
    setup = kicad_pcm.locate(config_base=base, environ=environ)
    assert (setup.lib_auto_add, setup.lib_auto_remove, setup.lib_prefix) == (True, True, "PCM_")
    assert setup.repository_name == kicad_pcm.OFFICIAL_NAME

    # a pcm section without the keys keeps the defaults
    pcmfixtures.make_kicad_config(base, "10.0", pcm={})
    setup = kicad_pcm.locate(config_base=base, environ=environ)
    assert (setup.lib_auto_add, setup.lib_auto_remove, setup.lib_prefix) == (True, True, "PCM_")

    pcmfixtures.make_kicad_config(base, "10.0", pcm={"lib_auto_add": False, "lib_prefix": "X_"})
    setup = kicad_pcm.locate(config_base=base, environ=environ)
    assert (setup.lib_auto_add, setup.lib_auto_remove, setup.lib_prefix) == (False, True, "X_")

    # the official repository's name, from a [name, url] pair or from an object
    pair = {"repositories": [["Mine", "https://example.org/r.json"], ["Official, renamed", kicad_pcm.OFFICIAL_URL]]}
    pcmfixtures.make_kicad_config(base, "10.0", pcm=pair)
    assert kicad_pcm.locate(config_base=base, environ=environ).repository_name == "Official, renamed"
    objects = {"repositories": [{"name": "Official, as object", "url": kicad_pcm.OFFICIAL_URL}]}
    pcmfixtures.make_kicad_config(base, "10.0", pcm=objects)
    assert kicad_pcm.locate(config_base=base, environ=environ).repository_name == "Official, as object"

    assert kicad_pcm.repository_id(kicad_pcm.OFFICIAL_URL) == "46f88614eade3439"
    assert kicad_pcm.locate(config_base=base, environ=environ).repository_id == "46f88614eade3439"


def test_an_unreadable_kicad_json_means_the_defaults(tmp_path):
    base = tmp_path / "kicad"
    folder = pcmfixtures.make_kicad_config(base, "10.0")
    (folder / "kicad.json").write_text("{not json", encoding="utf-8")
    setup = kicad_pcm.locate(config_base=base, environ={"KICAD_DOCUMENTS_HOME": str(tmp_path / "docs")})
    assert not isinstance(setup, Issue)
    assert (setup.lib_auto_add, setup.lib_auto_remove, setup.lib_prefix) == (True, True, "PCM_")


# -- the suite's own isolation -------------------------------------------------------------------


def test_tests_never_see_the_real_documents():
    documents = kicad_pcm.documents_folder()
    profile = Path(os.environ["USERPROFILE"])
    assert documents is not None and profile in documents.parents
    assert "KICAD_DOCUMENTS_HOME" not in os.environ
    assert not [name for name in os.environ if name.startswith("KICAD") and name.endswith("_3RD_PARTY")]


# -- KiCad's record of installed add-ons ---------------------------------------------------------

SYNTHETIC_ENTRY = {
    "current_version": "1.0.0",
    "install_timestamp": 1792608291,
    "package": {
        "name": "Demo Library",
        "description": "A demo library",
        "description_full": "A demo library for the tests",
        "identifier": "com.github.acme.demo-lib",
        "type": "library",
        "author": {"name": "Zo\u00eb Example", "contact": {"web": "https://example.org/zoe"}},
        "license": "CC-BY-4.0",
        "resources": {"Github": "https://github.com/acme/demo-lib"},
        "versions": [
            {"version": "1.0.0", "status": "stable", "kicad_version": "6.0", "download_size": 10, "install_size": 20},
        ],
    },
    "pinned": False,
    "repository_id": "46f88614eade3439",
    "repository_name": "KiCad official repository",
}


def _entry(identifier, **changes):
    entry = json.loads(json.dumps(SYNTHETIC_ENTRY))
    entry["package"]["identifier"] = identifier
    entry.update(changes)
    return entry


def _setup(tmp_path, installed=None, eol="\r\n"):
    base = tmp_path / "kicad"
    pcmfixtures.make_kicad_config(base, "10.0", third_party=tmp_path / "3rdparty", installed=installed, eol=eol)
    setup = kicad_pcm.locate(config_base=base)
    assert not isinstance(setup, Issue)
    return setup


def _package():
    return pcmfixtures.make_package("com.github.acme.demo-lib", sha256="0" * 64, size=10, install_size=20)


def test_kicad_package_drops_extra_keys_and_keeps_the_optional_ones_that_are_there():
    raw = _package()
    raw["category"] = "Other"
    raw["versions"][0]["something"] = 1
    package = kicad_pcm.kicad_package(raw)
    assert "$schema" not in package and "category" not in package
    assert "something" not in package["versions"][0]
    assert "maintainer" not in package and "tags" not in package and "keep_on_update" not in package
    raw["maintainer"] = {"name": "M", "contact": {}}
    raw["tags"] = ["a"]
    raw["keep_on_update"] = ["x"]
    package = kicad_pcm.kicad_package(raw)
    assert package["maintainer"] == raw["maintainer"] and package["tags"] == ["a"] and package["keep_on_update"] == ["x"]


@pytest.mark.parametrize(
    ("where", "key"),
    [("package", key) for key in (
        "name", "description", "description_full", "identifier", "type", "author", "license", "resources", "versions",
    )]
    + [("author", "name"), ("author", "contact")]
    + [("version", key) for key in ("version", "status", "kicad_version")],
)
def test_kicad_package_refuses_a_missing_required_key(where, key):
    raw = _package()
    target = raw if where == "package" else raw["author"] if where == "author" else raw["versions"][0]
    del target[key]
    issue = kicad_pcm.kicad_package(raw)
    assert isinstance(issue, Issue) and issue.code == "kicad.package_incomplete"
    assert key in issue.text


def test_round_trip_is_byte_exact(tmp_path):
    entries = [_entry("com.github.Zed.lib"), _entry("com.github.adam.lib"), _entry("com.github.acme.demo-lib")]
    setup = _setup(tmp_path, installed=entries)
    path = setup.config_dir / "installed_packages.json"
    original = path.read_bytes()
    assert b"\r\n" in original and "Zo\u00eb".encode("utf-8") in original

    installed = kicad_pcm.read_installed(setup)
    assert [p.identifier for p in installed.packages] == ["com.github.Zed.lib", "com.github.acme.demo-lib", "com.github.adam.lib"]
    # code-point order: an upper-case letter sorts before a lower-case one
    assert kicad_pcm.render(installed, installed.data["packages"]).encode("utf-8") == original

    without = [e for e in installed.data["packages"] if e["package"]["identifier"] != "com.github.adam.lib"]
    assert kicad_pcm.write_installed(installed, without) is None
    again = kicad_pcm.read_installed(setup)
    assert [p.identifier for p in again.packages] == ["com.github.Zed.lib", "com.github.acme.demo-lib"]
    assert kicad_pcm.write_installed(again, [*again.data["packages"], _entry("com.github.adam.lib")]) is None
    assert path.read_bytes() == original


def test_an_lf_file_stays_lf_and_a_bom_is_kept(tmp_path):
    setup = _setup(tmp_path, installed=[_entry("com.github.acme.demo-lib")], eol="\n")
    path = setup.config_dir / "installed_packages.json"
    original = path.read_bytes()
    assert b"\r" not in original
    installed = kicad_pcm.read_installed(setup)
    assert kicad_pcm.write_installed(installed, installed.data["packages"]) is None
    assert path.read_bytes() == original

    path.write_bytes(b"\xef\xbb\xbf" + original)
    installed = kicad_pcm.read_installed(setup)
    assert kicad_pcm.write_installed(installed, installed.data["packages"]) is None
    assert path.read_bytes() == b"\xef\xbb\xbf" + original


def test_a_missing_file_is_an_empty_list_written_in_the_platform_s_line_ending(tmp_path):
    setup = _setup(tmp_path, installed=None)
    installed = kicad_pcm.read_installed(setup)
    assert not isinstance(installed, Issue) and installed.packages == () and installed.source is None
    assert kicad_pcm.backup_installed(installed, backup_root=tmp_path / "backups", version=setup.version) is None
    assert kicad_pcm.write_installed(installed, [_entry("com.github.acme.demo-lib")]) is None
    raw = (setup.config_dir / "installed_packages.json").read_bytes()
    assert raw.endswith(b"\n") and json.loads(raw)["packages"][0]["package"]["identifier"] == "com.github.acme.demo-lib"


@pytest.mark.parametrize(
    "text",
    [
        '{"version": 1}',
        '{"packages": {"a": 1}}',
        '{"packages": [{"package": {"name": "x"}, "current_version": "1"}]}',
        '{"packages": [{"package": {"identifier": "a.b"}}]}',
        '{"packages": ["text"]}',
        "[]",
        "{not json",
    ],
)
def test_unknown_layout_refuses_writes(tmp_path, text):
    setup = _setup(tmp_path, installed=None)
    (setup.config_dir / "installed_packages.json").write_text(text, encoding="utf-8")
    issue = kicad_pcm.read_installed(setup)
    assert isinstance(issue, Issue) and issue.code == "kicad.installed_unknown"
    assert issue.text == "KiCad's list of installed add-ons has a layout this app does not know, so the app does not change it."


def test_backup_before_write(tmp_path):
    setup = _setup(tmp_path, installed=[_entry("com.github.acme.demo-lib")])
    installed = kicad_pcm.read_installed(setup)
    backups = tmp_path / "backups"
    first = kicad_pcm.backup_installed(installed, backup_root=backups, version=setup.version)
    assert first == backups / "installed_packages" / "10.0" / "installed_packages.json_backup_1"
    assert first.read_bytes() == installed.path.read_bytes()
    for _ in range(11):
        kicad_pcm.backup_installed(installed, backup_root=backups, version=setup.version)
    kept = sorted(p.name for p in (backups / "installed_packages" / "10.0").iterdir())
    assert len(kept) == 10 and kept[0] != "installed_packages.json_backup_1"


def test_write_leaves_the_new_text_and_no_temp_file(tmp_path):
    setup = _setup(tmp_path, installed=[_entry("com.github.acme.demo-lib")])
    installed = kicad_pcm.read_installed(setup)
    assert kicad_pcm.write_installed(installed, [*installed.data["packages"], _entry("com.github.other.lib")]) is None
    assert len(json.loads((setup.config_dir / "installed_packages.json").read_bytes())["packages"]) == 2
    assert sorted(p.name for p in setup.config_dir.glob("*.tmp")) == []
    assert not [p for p in setup.config_dir.iterdir() if p.name.startswith(".installed_packages")]


def test_a_failed_write_keeps_the_old_file(tmp_path):
    setup = _setup(tmp_path, installed=[_entry("com.github.acme.demo-lib")])
    installed = kicad_pcm.read_installed(setup)
    path = setup.config_dir / "installed_packages.json"
    before = path.read_bytes()
    os.chmod(path, stat.S_IREAD)
    try:
        issue = kicad_pcm.write_installed(installed, [*installed.data["packages"], _entry("com.github.other.lib")])
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert isinstance(issue, Issue)
    assert path.read_bytes() == before


def test_record_entry_has_the_six_keys_of_kicad(tmp_path):
    setup = _setup(tmp_path, installed=[], )
    entry = kicad_pcm.record_entry(_package(), "1.0.0", setup, now=1792608291)
    assert sorted(entry) == ["current_version", "install_timestamp", "package", "pinned", "repository_id", "repository_name"]
    assert entry["pinned"] is False and entry["install_timestamp"] == 1792608291
    broken = _package()
    del broken["license"]
    assert isinstance(kicad_pcm.record_entry(broken, "1.0.0", setup, now=1), Issue)


def test_kicad_view_marks_present_and_official(tmp_path):
    other = _entry("com.example.elsewhere.lib", repository_id="0123456789abcdef", repository_name="Somebody's")
    setup = _setup(tmp_path, installed=[_entry("com.github.acme.demo-lib"), other])
    (setup.third_party / "symbols" / "com_github_acme_demo-lib").mkdir(parents=True)
    view = kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup))
    assert view.issue is None and set(view.installed) == {"com.github.acme.demo-lib", "com.example.elsewhere.lib"}
    mine, theirs = view.installed["com.github.acme.demo-lib"], view.installed["com.example.elsewhere.lib"]
    assert (mine.official, mine.present) == (True, True)
    assert (theirs.official, theirs.present) == (False, False)
    refused = kicad_pcm.kicad_view(setup, Issue(Severity.ERROR, "kicad.installed_unknown", "x"))
    assert refused.issue is not None and dict(refused.installed) == {}
