"""The app's own list of curated libraries, its candidates and its rejections (Phase 17 plans 04 and 18; CAT-09, CAT-10, D-22, D-28, D-33).

Only test_curated_is_wurth_only names the whole id set; every other test derives what it expects from CURATED,
CANDIDATES and REJECTED, and no test is parametrized over the (empty) CANDIDATES, so a change of the verified
list never turns a test into a skip. SparkFun left the list with D-44 (plan 17-29): the tests that still need a
curated library besides Wurth take catalogfixtures.SAMPLE_CURATED, the entry SparkFun had.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from catalogfixtures import SAMPLE_CURATED, WURTH, use_sample_curated
from collectionfixtures import make_collection

from kicad_lib_manager.catalog import addons, names, status
from kicad_lib_manager.catalog.manifest import Manifest
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.widgets import catalog_dialog as cd

from kicad_lib_manager.catalog import curated
from kicad_lib_manager.catalog.curated import CANDIDATES, CURATED, REJECTED, Candidate, CuratedEntry, curated_by_id
from kicad_lib_manager.catalog.licences import LicenceClass
from kicad_lib_manager.catalog.manifest import safe_var_folder, valid_var_name
from kicad_lib_manager.catalog.urls import RepoRef, parse_github_url, repo_key, valid_id

REQUIRED_IDS = {"WurthElektronik"}


FIXTURE = Path(__file__).parent / "fixtures" / "addons" / "packages.json"
ESPRESSIF = "https://github.com/espressif/kicad-libraries.git"


def test_curated_is_wurth_only():
    # D-22, D-33 and D-44: KiCad's add-on list brings 4ms, Alternate and SparkFun, so only Wurth is curated
    assert isinstance(CURATED, tuple) and len(CURATED) == 1
    assert {e.id for e in CURATED} == REQUIRED_IDS
    assert curated_by_id("SparkFun") is None
    assert CANDIDATES == ()
    assert [url for url, _ in REJECTED] == [ESPRESSIF]


def test_curated_entries_have_the_documented_type():
    assert all(isinstance(e, CuratedEntry) for e in CURATED)
    assert all(isinstance(c, Candidate) for c in CANDIDATES)


@pytest.mark.parametrize("entry", (*CURATED, SAMPLE_CURATED), ids=lambda e: e.id)
def test_every_curated_entry_and_the_sample_pass_the_catalog_rules(entry):
    assert valid_id(entry.id)
    assert entry.id.casefold() not in {"custom", "thirdparty", ".staging"}
    ref = parse_github_url(entry.url)
    assert isinstance(ref, RepoRef), entry.url
    assert entry.url == ref.https_url
    assert entry.name and entry.description.endswith(".")
    assert entry.size_mb > 0 and entry.install_mb >= entry.size_mb
    assert entry.symbol_libs > 0 and entry.footprint_libs > 0
    for name, folder in entry.vars.items():
        assert valid_var_name(name), name
        assert safe_var_folder(folder), (name, folder)
    assert isinstance(entry.licence, LicenceClass)


def test_curated_ids_and_repositories_are_unique():
    ids = [e.id.casefold() for e in CURATED]
    assert len(ids) == len(set(ids))
    keys = [repo_key(e.url) for e in CURATED]
    assert len(keys) == len(set(keys))


def test_wurth_elektronik_facts():
    entry = curated_by_id("WurthElektronik")
    assert entry.licence is LicenceClass.PROPRIETARY
    assert entry.proprietary is True
    assert entry.vars == {"WE_3DMODEL_DIR": "3dmodels"}
    assert entry.legacy_prefix == "WurthElektronik/KiCad-Library/"
    assert (entry.symbol_libs, entry.footprint_libs) == (402, 43)
    assert entry.install_mb >= 10000
    assert entry.branch == "master"
    assert repo_key(entry.url) == "wurthelektronik/kicad-library"


LICENCE_URLS = {
    "WurthElektronik": "https://github.com/WurthElektronik/KiCad-Library/blob/master/License_Terms_WE_KiCad_library.pdf",
}


def test_the_licence_addresses_were_checked_by_the_owner_on_2026_11_27():
    known = {e.id: e for e in (*CURATED, *CANDIDATES)}
    assert set(LICENCE_URLS) <= set(known)
    for id, url in LICENCE_URLS.items():
        assert known[id].licence_url == url, id


def test_a_library_without_a_licence_address_has_an_empty_one():
    # a missing address is "", never None: the licence page then opens the repository page instead
    for entry in (*CURATED, *CANDIDATES):
        assert isinstance(entry.licence_url, str)
    assert Candidate("x", "X", "https://github.com/x/x.git", "main", None, 1).licence_url == ""


@pytest.mark.parametrize("entry", (*CURATED, *CANDIDATES), ids=lambda e: e.id)
def test_a_licence_address_is_a_secure_page_of_the_librarys_own_repository(entry):
    if not entry.licence_url:
        return
    own = entry.url.removesuffix(".git").casefold()
    assert entry.licence_url.startswith("https://") and entry.licence_url.casefold().startswith(own)
    assert " " not in entry.licence_url


def test_only_wurth_elektronik_has_a_legacy_prefix():
    assert [e.id for e in CURATED if e.legacy_prefix is not None] == ["WurthElektronik"]


def test_a_curated_variable_is_never_a_kicad_or_pcm_variable():
    for entry in CURATED:
        for name in entry.vars:
            assert not name.startswith("KICAD") or name.startswith("KICAD_"), name
            assert valid_var_name(name)


def test_curated_by_id_is_case_insensitive_and_curated_only():
    assert curated_by_id("wurthelektronik") is curated_by_id("WurthElektronik")
    assert curated_by_id("WURTHELEKTRONIK").id == "WurthElektronik"
    assert curated_by_id("SparkFun") is None  # left the list with D-44
    assert curated_by_id("Nope") is None
    assert curated_by_id("") is None


def test_every_candidate_is_well_formed():
    # a loop, not a parametrization: CANDIDATES is empty after plan 17-18 and an empty parametrization is a skip
    for candidate in CANDIDATES:
        assert valid_id(candidate.id)
        assert isinstance(parse_github_url(candidate.url), RepoRef)
        assert candidate.research.strip()
        assert candidate.name and candidate.size_mb > 0 and candidate.branch
        for name, folder in candidate.vars.items():
            assert valid_var_name(name) and safe_var_folder(folder)


def test_the_candidate_type_still_builds():
    candidate = Candidate("x", "X", "https://github.com/x/x.git", "main", None, 1, research="r")
    assert candidate.vars == {} and candidate.licence_url == ""


def test_the_three_conditional_libraries_left_the_candidates_by_their_own_outcome():
    candidate_keys = {repo_key(c.url) for c in CANDIDATES}
    curated_keys = {repo_key(e.url) for e in CURATED}
    rejected_keys = {repo_key(url) for url, _ in REJECTED}
    # 4ms and Alternate come from KiCad's add-on list (D-33): neither curated, rejected nor a candidate
    for key in ("4ms/4ms-kicad-lib", "dawidcislo/alternate-kicad-library"):
        assert key not in candidate_keys | curated_keys | rejected_keys, key
    # Espressif failed the D-22 check and is recorded as rejected
    assert "espressif/kicad-libraries" in rejected_keys
    assert not candidate_keys


def test_a_candidate_is_never_listed_found_or_counted_as_curated():
    for candidate in CANDIDATES:
        assert curated_by_id(candidate.id) is None
    curated_ids = {e.id.casefold() for e in CURATED}
    assert not curated_ids & {c.id.casefold() for c in CANDIDATES}
    assert not {repo_key(e.url) for e in CURATED} & {repo_key(c.url) for c in CANDIDATES}


def test_curated_and_rejected_never_share_a_repository():
    rejected = {repo_key(url) for url, _reason in REJECTED}
    assert not {repo_key(e.url) for e in CURATED} & rejected
    assert not {repo_key(c.url) for c in CANDIDATES} & rejected


def test_rejected_entries_carry_a_url_and_a_reason():
    for url, reason in REJECTED:
        assert isinstance(parse_github_url(url), RepoRef)
        assert reason.strip()


def test_espressif_is_rejected_with_the_add_on_folder_reason():
    reasons = {repo_key(url): reason for url, reason in REJECTED}
    assert [url for url, _ in REJECTED] == [ESPRESSIF]
    reason = reasons["espressif/kicad-libraries"]
    assert "Plugin and Content Manager" in reason and "add-on folder" in reason
    assert "KICAD8_3RD_PARTY" in reason and "KICAD9_3RD_PARTY" in reason
    assert "not in KiCad's add-on list" in reason
    assert "web address" in reason  # it stays installable by its web address


def test_no_rejected_address_is_curated():
    curated_keys = {repo_key(e.url) for e in CURATED}
    assert not {repo_key(url) for url, _ in REJECTED} & curated_keys


def test_kicads_list_brings_4ms_and_alternate():
    result = addons.parse_packages(FIXTURE.read_bytes())
    assert isinstance(result, tuple)
    addable = {repo_key(x.url): x for x in result if x.addable}
    assert {"4ms/4ms-kicad-lib", "dawidcislo/alternate-kicad-library"} <= set(addable)
    curated_keys = {repo_key(e.url) for e in CURATED}
    assert not curated_keys & {"4ms/4ms-kicad-lib", "dawidcislo/alternate-kicad-library"}
    # KiCad's licence for Alternate is the one the catalog shows
    assert addable["dawidcislo/alternate-kicad-library"].licence == "CC-BY-SA"
    # SparkFun is listed too: with the sample as a curated entry the window shows it once (plan 17-25)
    assert repo_key(SAMPLE_CURATED.url) in addable


def test_sparkfun_comes_from_kicads_list():
    result = addons.parse_packages(FIXTURE.read_bytes())
    assert isinstance(result, tuple)
    found = [x for x in result if x.identifier == "com.github.sparkfun.SparkFun-KiCad-Libraries"]
    assert len(found) == 1 and found[0].addable
    curated_keys = {repo_key(e.url) for e in CURATED}
    assert repo_key(found[0].url) not in curated_keys and repo_key(found[0].page) not in curated_keys


def test_espressif_is_not_in_kicads_list():
    # backs the REJECTED reason "not in KiCad's add-on list"
    result = addons.parse_packages(FIXTURE.read_bytes())
    assert isinstance(result, tuple)
    seen = {repo_key(x.url) for x in result if x.url} | {repo_key(x.page) for x in result if x.page}
    assert repo_key(ESPRESSIF) not in seen


def test_the_module_documents_the_d22_rule_and_the_17_17_results():
    doc = curated.__doc__
    assert "D-22" in doc and "D-33" in doc and "D-44" in doc and "REJECTED" in doc
    assert "2026-11-27" in doc and "17-17" in doc and "17-18" in doc
    # the owner-run results of the two libraries that now come from KiCad's list
    assert "4ms" in doc and "325 MB" in doc and "25 / 29" in doc
    assert "Alternate" in doc and "39 / 63" in doc and "6,900" in doc and "CC-BY-SA" in doc


# -- the sample curated entry of the tests (D-44, plan 17-29) -------------------------------------


def _window(qtbot, tmp_path):
    root = make_collection(tmp_path / "col")
    services = replace(
        cd.CatalogServices(),
        net_status=lambda root: NetStatus(object(), (2, 50, 0), None, None),
        clean_staging=lambda root: [],
        current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 1,
    )
    dialog = cd.CatalogDialog(root, services=services, show_guide=lambda topic: None)
    qtbot.addWidget(dialog)
    qtbot.waitUntil(lambda: dialog._net_status is not None and dialog._vars_read, timeout=10000)
    return root, dialog


def _names(dialog):
    tree = dialog._tree
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


def test_use_sample_curated_reaches_every_reader(qtbot, tmp_path, monkeypatch):
    use_sample_curated(monkeypatch)
    assert curated.CURATED == (WURTH, SAMPLE_CURATED)
    assert curated.curated_by_id("SparkFun") is SAMPLE_CURATED
    assert names.display_name("sparkfun") == "SparkFun"
    assert names.source_names(Manifest(()))["SparkFun"] == "SparkFun"
    root, dialog = _window(qtbot, tmp_path)
    rows = {row.id: row for row in status.row_statuses(root, Manifest(()))}
    assert rows["SparkFun"].origin == "curated" and rows["SparkFun"].curated is SAMPLE_CURATED
    assert "SparkFun" in _names(dialog)

    # a list without the sample: none of the readers knows SparkFun
    use_sample_curated(monkeypatch, WURTH)
    assert curated.curated_by_id("SparkFun") is None
    assert names.display_name("sparkfun") == "sparkfun"
    assert "SparkFun" not in names.source_names(Manifest(()))
    assert "SparkFun" not in {row.id for row in status.row_statuses(root, Manifest(()))}
    root, dialog = _window(qtbot, tmp_path / "again")
    assert "SparkFun" not in _names(dialog)
    assert "Würth Elektronik" in _names(dialog)


def test_sample_is_the_old_entry():
    entry = SAMPLE_CURATED
    assert entry.id == "SparkFun" and entry.name == "SparkFun"
    assert entry.url == "https://github.com/sparkfun/SparkFun-KiCad-Libraries.git"
    assert entry.branch == "main" and entry.licence_spdx == "CC-BY-4.0" and entry.proprietary is False
    assert (entry.size_mb, entry.install_mb) == (69, 310)
    assert entry.vars == {"SPARKFUN_KICAD_LIBRARY": ""}
    assert (entry.symbol_libs, entry.footprint_libs) == (30, 21)
    assert entry.licence_url == "https://github.com/sparkfun/SparkFun-KiCad-Libraries#license"
    assert entry.licence is LicenceClass.OPEN and entry.legacy_prefix is None
