"""KiCad's settings and add-on folder, and its record of installed add-ons (Phase 17, plan 17-28; D-42, D-43, D-49)."""

import os
from pathlib import Path

import pcmfixtures

from kicad_lib_manager import userdirs
from kicad_lib_manager.catalog import kicad_pcm
from kicad_lib_manager.catalog.kicad_pcm import documents_folder as real_documents_folder
from kicad_lib_manager.models import Issue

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
