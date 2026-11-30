"""KiCad's settings and add-on folder, and its record of installed add-ons (Phase 17, plan 17-28; D-42, D-43, D-49)."""

import json
import os
import stat
from dataclasses import replace
from pathlib import Path

import pcmfixtures
import pytest

from kicad_lib_manager import userdirs
from kicad_lib_manager.catalog import addons, kicad_pcm, validate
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


def test_kicad_view_counts_the_libraries_of_installed_library_packages(tmp_path):
    """D-40: the Details page counts what KiCad installed in its add-on folder (symbol libraries, footprint libraries)."""
    plugin = _entry("com.github.acme.plugin")
    plugin["package"]["type"] = "plugin"
    setup = _setup(
        tmp_path, installed=[_entry("com.github.acme.demo-lib"), _entry("com.github.acme.many"), _entry("com.github.acme.gone"), plugin],
    )
    pcmfixtures.place_folders(setup.third_party, "com.github.acme.demo-lib", pcmfixtures.library_files("com.github.acme.demo-lib"))
    many = pcmfixtures.library_files("com.github.acme.many", symbols=("Alpha", "Beta"), footprints=("F1", "F2", "F3"))
    pcmfixtures.place_folders(setup.third_party, "com.github.acme.many", many)
    pcmfixtures.place_folders(setup.third_party, "com.github.acme.plugin", {"plugins/main.py": b"print()"})
    view = kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup))
    assert dict(view.libraries) == {"com.github.acme.demo-lib": (1, 1), "com.github.acme.many": (2, 3)}
    # a package whose folders are gone, and one that is no library, are not counted
    assert kicad_pcm.kicad_view(setup, Issue(Severity.ERROR, "kicad.installed_unknown", "x")).libraries == {}


# -- KiCad's rules for choosing a version (plan 17-32; D-47) --------------------------------------------------

KICAD10 = (10, 0, 0)
SHA = "ab" * 32
FIXTURE = Path(__file__).parent / "fixtures" / "addons" / "packages.json"


def _versions(*items):
    """parse_versions of items, each a (version, status, kicad_version) tuple or a dict of fields."""
    raw = [
        item if isinstance(item, dict) else {"version": item[0], "status": item[1], "kicad_version": item[2]}
        for item in items
    ]
    parsed = kicad_pcm.parse_versions(raw)
    assert len(parsed) == len(raw)
    return parsed


def test_version_key():
    assert kicad_pcm.version_key("1.2.3") == (0, 1, 2, 3)
    assert kicad_pcm.version_key("10.0") == (0, 10, 0, 0)
    assert kicad_pcm.version_key("1.x.3") == (0, 1, 0, 3)  # a part that is not a number is 0
    assert kicad_pcm.version_key("2") == (0, 2, 0, 0)
    assert kicad_pcm.version_key("1.0", 2) > kicad_pcm.version_key("99.0", 1)  # a later epoch beats any version of an earlier one
    assert kicad_pcm.version_key("1.10") > kicad_pcm.version_key("1.9")  # numbers, not text


def test_compatibility():
    def fits(platform="windows", **fields):
        (version,) = _versions({"version": "1", "status": "stable", **fields})
        return kicad_pcm.compatible(version, KICAD10, platform)

    assert fits(kicad_version="10.0") and fits(kicad_version="6.0") and fits(kicad_version="9.99")
    assert not fits(kicad_version="10.0.3")  # the patch is known to be 0
    assert not fits(kicad_version="11.0") and not fits(kicad_version="10.1")
    assert not fits(kicad_version="6.0", kicad_version_max="9.99")
    assert fits(kicad_version="6.0", kicad_version_max="10")  # a missing part of the maximum counts as 999
    assert fits(kicad_version="6.0", kicad_version_max="10.0")
    assert not fits(kicad_version="6.0", kicad_version_max="9")
    assert not fits(kicad_version="6.0", platforms=["linux"])
    assert fits(kicad_version="6.0", platforms=["linux", "windows"]) and fits(kicad_version="6.0", platforms=[])
    assert fits(kicad_version="6.0", platforms=["Windows"])  # letter case is ignored


def test_preferred_version():
    def pick(versions, platform="windows"):
        return kicad_pcm.preferred_version(versions, KICAD10, platform)

    stable_first = _versions(("2.0", "testing", "6.0"), ("1.0", "stable", "6.0"), ("0.9", "stable", "6.0"))
    assert pick(stable_first).version == "1.0"  # stable beats a newer testing version
    assert kicad_pcm.version_label(pick(stable_first)) == ""
    newest_stable = _versions(("1.0", "stable", "6.0"), ("1.2", "stable", "6.0"), ("1.1", "stable", "6.0"))
    assert pick(newest_stable).version == "1.2"  # the list's order does not matter
    testing = pick(_versions(("1.0", "development", "6.0"), ("1.1", "testing", "6.0")))
    assert testing.version == "1.1" and kicad_pcm.version_label(testing) == "testing version"
    development = pick(_versions(("1.0", "development", "6.0")))
    assert kicad_pcm.version_label(development) == "development version"
    assert pick(_versions(("1.0", "deprecated", "6.0"), ("0.5", "deprecated", "6.0"))) is None  # never a deprecated one
    assert pick(_versions(("2.0", "deprecated", "6.0"), ("1.0", "testing", "6.0"))).version == "1.0"
    assert pick(()) is None
    assert pick(_versions(("2.0", "stable", "11.0"), ("1.0", "stable", "6.0"))).version == "1.0"  # incompatible ones are skipped
    assert pick(_versions({"version": "1", "status": "stable", "kicad_version": "6.0", "platforms": ["linux"]})) is None
    epoch = _versions(("9.0", "stable", "6.0"), {"version": "1.0", "status": "stable", "kicad_version": "6.0", "version_epoch": 1})
    assert pick(epoch).version == "1.0"


def test_update_version():
    def update(status, current, versions, **extra):
        return kicad_pcm.update_version(status, current, versions, KICAD10, "windows", **extra)

    versions = _versions(("1.0", "stable", "6.0"), ("1.1", "stable", "6.0"), ("1.2", "testing", "6.0"))
    assert update("stable", "1.0", versions).version == "1.1"  # not the testing 1.2
    assert update("stable", "1.1", versions) is None
    assert update("testing", "1.0", versions).version == "1.2"  # a testing install is offered the newest testing or stable
    assert update("testing", "1.2", versions) is None
    stable_newer = _versions(("1.0", "testing", "6.0"), ("1.1", "stable", "6.0"))
    assert update("testing", "1.0", stable_newer).version == "1.1"
    assert update("development", "1.0", _versions(("1.0", "development", "6.0"), ("1.1", "testing", "6.0"))).version == "1.1"
    assert update("stable", "1.0", _versions(("1.0", "stable", "6.0"), ("1.1", "deprecated", "6.0"))) is None
    assert update("stable", "1.0", _versions(("1.0", "stable", "6.0"), ("1.1", "stable", "11.0"))) is None  # needs a newer KiCad
    other_system = {"version": "1.1", "status": "stable", "kicad_version": "6.0", "platforms": ["linux"]}
    assert update("stable", "1.0", _versions(("1.0", "stable", "6.0"), other_system)) is None
    # the installed version was not found anywhere: nothing is known, so no update
    assert update(None, "7.7", versions) is None
    assert update("unheard-of", "1.0", versions) is None
    # the installed epoch counts: version 1.1 of epoch 1 is not older than 1.2 of epoch 0
    later = _versions({"version": "1.2", "status": "stable", "kicad_version": "6.0"})
    assert update("stable", "1.1", later, epoch=1) is None and update("stable", "1.1", later).version == "1.2"


def test_the_records_versions_are_searched_before_the_lists():
    in_record = _versions(("1.0", "testing", "6.0"))
    in_list = _versions(("1.0", "stable", "6.0"), ("1.1", "stable", "6.0"))
    assert kicad_pcm.find_version("1.0", in_record, in_list).status == "testing"
    assert kicad_pcm.find_version("1.0", (), in_list).status == "stable"
    assert kicad_pcm.find_version("0.1", in_record, in_list) is None


def test_install_reasons(tmp_path):
    setup = replace(_setup(tmp_path, installed=[]), platform="windows")
    installed = kicad_pcm.read_installed(setup)

    def reason(*versions, setup=setup, installed=installed):
        return kicad_pcm.install_reason(_versions(*versions), setup, installed)

    good = {
        "version": "1.0", "status": "stable", "kicad_version": "6.0",
        "download_url": "https://example.org/a.zip", "download_sha256": SHA,
    }
    assert reason(good) == ""
    assert kicad_pcm.install_reason((), setup, installed) == (
        "KiCad's add-on list names no version of this library, so there is nothing to install."
    )
    assert reason({**good, "status": "deprecated"}) == kicad_pcm.NO_VERSION_TEXT
    assert reason({**good, "kicad_version": "11.0"}) == "Every version of this library needs a newer KiCad than 10.0."
    assert reason({**good, "kicad_version_max": "9"}) == "No version of this library works with KiCad 10.0."
    assert reason({**good, "platforms": ["linux"]}) == "No version of this library is made for this system."
    unsafe = "KiCad's add-on list gives no safe download address for this library, so it cannot be installed."
    assert reason({**good, "download_url": "http://example.org/a.zip"}) == unsafe
    assert reason({**good, "download_url": "https://127.0.0.1/a.zip"}) == unsafe
    assert reason({**good, "download_url": "https://user@example.org/a.zip"}) == unsafe
    assert reason({**good, "download_url": ""}) == unsafe
    no_check = (
        "KiCad's add-on list gives no check value (SHA-256) for this library's download, so the app cannot be sure "
        "the file is the right one and does not install it."
    )
    assert reason({**good, "download_sha256": ""}) == no_check
    assert reason({**good, "download_sha256": "12345"}) == no_check  # a check value that is not 64 hex characters is none
    # KiCad's own problems are the reason, in their own words
    missing = kicad_pcm.locate(config_base=tmp_path / "nothing")
    assert isinstance(missing, Issue)
    assert reason(good, setup=missing) == missing.text
    unreadable = Issue(Severity.ERROR, "kicad.installed_unknown", kicad_pcm.UNKNOWN_LAYOUT_TEXT)
    assert reason(good, installed=unreadable) == kicad_pcm.UNKNOWN_LAYOUT_TEXT


def test_fixture_libraries_resolve_on_kicad_10(tmp_path):
    listings = addons.parse_packages(FIXTURE.read_bytes())
    assert not isinstance(listings, Issue)
    setup = replace(_setup(tmp_path, installed=[]), platform="windows")
    view = kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup), listings)
    assert set(view.offers) == {item.identifier for item in listings}
    with_versions = [item for item in listings if item.versions]
    assert len(with_versions) == 10
    for item in with_versions:
        offer = view.offers[item.identifier]
        assert offer.reason == "" and offer.version is not None, item.identifier
    for item in listings:
        if not item.versions:
            assert view.offers[item.identifier].reason == kicad_pcm.NO_VERSION_TEXT
    assert view.offers["com.github.4ms.4ms-kicad-lib"].version.version == "1.1.0"
    assert view.updates == {}


def test_the_view_gives_every_listing_the_reason_of_a_kicad_problem(tmp_path):
    listings = addons.parse_packages(FIXTURE.read_bytes())
    missing = kicad_pcm.locate(config_base=tmp_path / "nothing")
    view = kicad_pcm.kicad_view(missing, Issue(Severity.ERROR, "x", "y"), listings)
    assert view.setup is None and view.issue is missing and dict(view.installed) == {} and dict(view.updates) == {}
    assert {offer.reason for offer in view.offers.values()} == {missing.text}
    setup = _setup(tmp_path, installed=[])
    broken = Issue(Severity.ERROR, "kicad.installed_unknown", kicad_pcm.UNKNOWN_LAYOUT_TEXT)
    view = kicad_pcm.kicad_view(setup, broken, listings)
    assert view.issue is broken and {offer.reason for offer in view.offers.values()} == {kicad_pcm.UNKNOWN_LAYOUT_TEXT}
    assert dict(view.updates) == {}


def test_updates_follow_the_record_and_the_list(tmp_path):
    def record(identifier, current, status="stable", **changes):
        entry = _entry(identifier, current_version=current, **changes)
        entry["package"]["versions"] = [{"version": current, "status": status, "kicad_version": "6.0"}]
        return entry

    def listing(identifier, *versions):
        package = pcmfixtures.make_package(identifier, sha256=SHA, size=1, install_size=1)
        package["versions"] = [
            {"version": v, "status": s, "kicad_version": "6.0", "download_url": "https://example.org/a.zip", "download_sha256": SHA}
            for v, s in versions
        ]
        (found,) = addons.parse_packages(json.dumps({"packages": [package]}).encode("utf-8"))
        return found

    names = ["com.example.a", "com.example.b", "com.example.pinned", "com.example.elsewhere", "com.example.unknown", "com.example.testing"]
    listings = [
        listing(names[0], ("1.0", "stable"), ("1.1", "stable")),
        listing(names[1], ("1.0", "stable")),
        listing(names[2], ("1.0", "stable"), ("1.1", "stable")),
        listing(names[3], ("1.0", "stable"), ("1.1", "stable")),
        listing(names[4], ("2.0", "stable")),
        listing(names[5], ("1.0", "stable"), ("1.1", "stable")),
    ]
    records = [
        record(names[0], "1.0"),
        record(names[1], "1.0"),
        record(names[2], "1.0", pinned=True),
        record(names[3], "1.0", repository_id="0123456789abcdef"),
        record(names[4], "7.7"),  # the record's own versions hold 7.7 too, but the list does not: see below
        record(names[5], "1.0", status="testing"),  # the record knows it as a testing version; the list says stable
    ]
    records[4]["package"]["versions"] = [{"version": "8.8", "status": "stable", "kicad_version": "6.0"}]  # not 7.7
    setup = _setup(tmp_path, installed=records)
    view = kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup), listings)
    # names[4] is installed at 7.7, which is in neither the record's versions nor the list's: unknown, no update
    # names[5] is a testing install by the record (the list calls 1.0 stable): its update is 1.1
    assert {key: value.version for key, value in view.updates.items()} == {names[0]: "1.1", names[5]: "1.1"}
    assert view.installed[names[2]].pinned and names[2] not in view.updates
    assert not view.installed[names[3]].official and names[3] not in view.updates


# -- plan 17-33: KiCad's names of a package (D-39) and their clashes (CAT-08, D-20)

NAMES_ID = "com.github.acme.demo-lib"
NAMES_FOLDER = "com_github_acme_demo-lib"


def _row(name: str, uri: str) -> str:
    return f'  (lib (name "{name}")(type "KiCad")(uri "{uri}")(options "")(descr "Added by Plugin and Content Manager"))\n'


def _names_setup(tmp_path, *, pcm=None, sym_rows=(), fp_rows=()):
    config = pcmfixtures.make_kicad_config(tmp_path / "kicad", "10.0", third_party=tmp_path / "3rdparty", pcm=pcm)
    (config / "sym-lib-table").write_text("(sym_lib_table\n  (version 7)\n" + "".join(sym_rows) + ")\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n  (version 7)\n" + "".join(fp_rows) + ")\n", encoding="utf-8")
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    assert not isinstance(setup, Issue)
    return setup


def test_names_preview(tmp_path):
    third = tmp_path / "3rdparty"
    pcmfixtures.place_folders(third, NAMES_ID, pcmfixtures.library_files(NAMES_ID, ("Demo", "amp"), ("Demo",)))
    assert kicad_pcm.library_names(third, NAMES_FOLDER) == (("amp", "Demo"), ("Demo",))
    assert kicad_pcm.library_names(third, "com_github_acme_nothing") == ((), ())

    setup = _names_setup(
        tmp_path,
        pcm={"lib_prefix": "PCM_", "lib_auto_add": False},
        sym_rows=(_row("PCM_Demo", "${KICAD10_3RD_PARTY}/symbols/com_github_other/Demo.kicad_sym"),),
        fp_rows=(_row("PCM_amp", "${KICAD10_3RD_PARTY}/footprints/com_github_other/amp.pretty"),),
    )
    assert kicad_pcm.taken_names(setup) == frozenset({"PCM_Demo", "PCM_amp"})
    preview = kicad_pcm.names_preview(setup, ("Demo", "amp"), ("Demo",))
    assert preview.prefix == "PCM_"
    assert (preview.symbols, preview.footprints) == (("PCM_amp", "PCM_Demo"), ("PCM_Demo",))
    # PCM_Demo is a symbol row already (KiCad adds a number); PCM_amp is a footprint row, not a symbol one
    assert preview.taken == ("PCM_Demo",)
    assert preview.auto_add is False
    assert preview.collisions == ()

    # a row that already points into this package's own folder is the package's own row, not a taken name
    own_row = _names_setup(
        tmp_path / "own",
        sym_rows=(_row("PCM_Demo", f"${{KICAD10_3RD_PARTY}}/symbols/{NAMES_FOLDER}/Demo.kicad_sym"),),
    )
    assert kicad_pcm.names_preview(own_row, ("Demo",), (), folder=NAMES_FOLDER).taken == ()
    assert kicad_pcm.names_preview(own_row, ("Demo",), ()).taken == ("PCM_Demo",)
    assert kicad_pcm.names_preview(own_row, ("Demo",), ()).auto_add is True


def test_taken_names_of_an_unreadable_table_is_empty(tmp_path):
    setup = _names_setup(tmp_path)
    (setup.config_dir / "sym-lib-table").write_bytes(b"(sym_lib_table\n  (lib (name \"x\"")
    (setup.config_dir / "fp-lib-table").unlink()
    assert kicad_pcm.taken_names(setup) == frozenset()


def test_names_preview_lists_clashes(tmp_path):
    setup = _names_setup(tmp_path, pcm={"lib_prefix": "PCM_"})
    symbols, footprints = ("Demo", "Mine", "Theirs"), ("Demo",)
    preview = kicad_pcm.names_preview(
        setup,
        symbols,
        footprints,
        stock_sym={"PCM_Demo"},
        stock_fp=frozenset(),
        own={"PCM_Mine": "your Custom libraries"},
        other_catalog={"PCM_Theirs": "Würth Elektronik"},
    )
    assert preview.collisions == (
        validate.Collision("PCM_Demo", validate.KIND_SYMBOL, "a KiCad library"),
        validate.Collision("PCM_Mine", validate.KIND_SYMBOL, "your Custom libraries"),
        validate.Collision("PCM_Theirs", validate.KIND_SYMBOL, "Würth Elektronik"),
    )
    assert (preview.symbols, preview.footprints) == (("PCM_Demo", "PCM_Mine", "PCM_Theirs"), ("PCM_Demo",))
    assert (symbols, footprints) == (("Demo", "Mine", "Theirs"), ("Demo",))

    plain = _names_setup(tmp_path / "plain", pcm={"lib_prefix": ""})
    bare = kicad_pcm.names_preview(plain, ("Demo",), ("Demo",), stock_sym={"Demo"})
    assert bare.collisions == (validate.Collision("Demo", validate.KIND_SYMBOL, validate.CLASHES_STOCK),)
    assert (bare.prefix, bare.symbols, bare.footprints) == ("", ("Demo",), ("Demo",))


def test_addon_updates_line():
    """D-49: the one log line of the startup check of KiCad's list; the first 4 names, then 'and {n} more'."""
    assert kicad_pcm.addon_updates_line([]) is None
    assert kicad_pcm.addon_updates_line(["SparkFun"]) == "1 library from KiCad's add-on list has an update: SparkFun"
    assert kicad_pcm.addon_updates_line(["A", "B"]) == "2 libraries from KiCad's add-on list have updates: A, B"
    assert kicad_pcm.addon_updates_line(["A", "B", "C", "D", "E"]) == (
        "5 libraries from KiCad's add-on list have updates: A, B, C, D and 1 more"
    )


def test_view_marks_an_unknown_installed_version(tmp_path):
    """Finding 10a (17-38): an installed version in neither KiCad's record nor KiCad's list has no known update state."""

    def record(identifier, current, versions):
        entry = _entry(identifier, current_version=current)
        entry["package"]["versions"] = [{"version": v, "status": "stable", "kicad_version": "6.0"} for v in versions]
        return entry

    def listing(identifier, *versions):
        package = pcmfixtures.make_package(identifier, sha256=SHA, size=1, install_size=1)
        package["versions"] = [
            {"version": v, "status": "stable", "kicad_version": "6.0", "download_url": "https://example.org/a.zip", "download_sha256": SHA}
            for v in versions
        ]
        (found,) = addons.parse_packages(json.dumps({"packages": [package]}).encode("utf-8"))
        return found

    known, unknown, pinned = "com.example.known", "com.example.unknown", "com.example.pinned"
    listings = [listing(known, "1.0", "1.1"), listing(unknown, "2.0"), listing(pinned, "1.0", "1.1")]
    records = [record(known, "1.0", ("1.0",)), record(unknown, "7.7", ("8.8",)), record(pinned, "0.1", ("0.2",))]
    records[2]["pinned"] = True
    setup = _setup(tmp_path, installed=records)
    view = kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup), listings)
    assert view.unknown_updates == frozenset({unknown}) and unknown not in view.updates
    assert set(view.updates) == {known}  # pinned: the app does not update it, so its state is not "unknown"
    assert kicad_pcm.KicadView(None, None, {}).unknown_updates == frozenset()
