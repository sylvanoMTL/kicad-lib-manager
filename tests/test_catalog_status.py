"""Row statuses and the update check of the library catalog (Phase 17 plan 10; CAT-01, CAT-07, D-02, D-05, D-06, D-12, D-19, D-31, D-32).

Quick tests on synthetic collections. The update check runs through a starter that answers ls-remote per
address, so no process starts and no network is touched.
"""

import json
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pcmfixtures
import pytest
from catalogfixtures import SAMPLE_CURATED, WURTH, make_third_party, use_sample_curated
from collectionfixtures import make_collection

from kicad_lib_manager.catalog import addons, curated, kicad_pcm, licences, manifest, status
from kicad_lib_manager.catalog.gitnet import NetGit
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.library_scanner import scan_all
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.procs import StreamOutcome

SHA = "a" * 40
OTHER = "d" * 40
NOW = datetime(2026, 11, 27, 12, 0, 0)
SPARKFUN = SAMPLE_CURATED  # D-44: SparkFun is no longer curated; the tests keep its old entry as their curated sample
THIRD = replace(SPARKFUN, id="ThirdOne", name="Third One", url="https://github.com/x/third.git")


@pytest.fixture(autouse=True)
def _sample_curated(monkeypatch):
    use_sample_curated(monkeypatch)


def _entry(id, *, url=None, branch="main", commit=SHA, spdx="MIT", vars=None):
    return CatalogEntry(
        id=id,
        url=url or f"https://github.com/acme/{id.lower()}.git",
        branch=branch,
        commit=commit,
        vars=vars or {},
        licence_spdx=spdx,
        added_on="2026-11-01",
    )


def _collection(tmp_path, *folders):
    root = make_collection(tmp_path / "col")
    for id in folders:
        make_third_party(root, id, {"a.kicad_sym": "(kicad_symbol_lib)"})
    return root


def _by_id(rows):
    return {row.id: row for row in rows}


# -- row_statuses --------------------------------------------------------------------------


def test_rows_for_every_case(tmp_path):
    root = _collection(tmp_path, "SparkFun", "demo", "Stray")  # ThirdOne has an entry but no folder
    (root / "ThirdParty" / ".staging" / "Half.ab12cd34").mkdir(parents=True)
    (root / "ThirdParty" / ".hidden").mkdir()
    spark = _entry("SparkFun", url=SPARKFUN.url, spdx="CC-BY-4.0")
    mf = Manifest((spark, _entry("demo", url="https://github.com/acme/demo-lib.git"), _entry("ThirdOne", url=THIRD.url)))

    rows = status.row_statuses(root, mf, curated=(SPARKFUN, WURTH, THIRD))
    by_id = _by_id(rows)

    assert set(by_id) == {"SparkFun", "WurthElektronik", "ThirdOne", "demo", "Stray"}  # no .staging, no dot folder
    assert by_id["WurthElektronik"].state is status.State.NOT_INSTALLED and by_id["WurthElektronik"].entry is None
    assert by_id["SparkFun"].state is status.State.INSTALLED and by_id["SparkFun"].entry == spark
    assert by_id["SparkFun"].curated is SPARKFUN and by_id["SparkFun"].name == "SparkFun"
    assert by_id["demo"].state is status.State.INSTALLED and by_id["demo"].name == "acme/demo-lib"
    assert by_id["demo"].curated is None
    assert by_id["ThirdOne"].state is status.State.FOLDER_MISSING and by_id["ThirdOne"].name == "Third One"
    assert by_id["Stray"].state is status.State.NOT_IN_CATALOG and by_id["Stray"].name == "Stray"
    assert by_id["Stray"].entry is None and by_id["Stray"].folder == root / "ThirdParty" / "Stray"


def test_unlisted_folder_of_a_curated_id_is_the_curated_row(tmp_path):
    root = _collection(tmp_path, "sparkfun")  # letter case differs, as on Windows
    rows = status.row_statuses(root, Manifest(), curated=(SPARKFUN, WURTH))
    by_id = _by_id(rows)
    assert len(rows) == 2 and by_id["SparkFun"].state is status.State.NOT_IN_CATALOG
    assert by_id["SparkFun"].folder.name == "sparkfun"


def test_licence_and_size_columns(tmp_path):
    root = _collection(tmp_path, "SparkFun", "demo")
    mf = Manifest((_entry("SparkFun", url=SPARKFUN.url, spdx="CC-BY-4.0"), _entry("demo", spdx="GPL-3.0")))
    by_id = _by_id(status.row_statuses(root, mf, curated=(SPARKFUN, WURTH)))
    assert (by_id["SparkFun"].licence_label, by_id["SparkFun"].size_mb) == ("CC BY 4.0", SPARKFUN.size_mb)
    assert by_id["SparkFun"].size_text == status.size_text(SPARKFUN.size_mb)
    assert by_id["WurthElektronik"].licence_label == "Proprietary"
    assert by_id["WurthElektronik"].licence_class is licences.LicenceClass.PROPRIETARY
    assert (by_id["demo"].licence_label, by_id["demo"].licence_class) == ("GPL 3.0", licences.LicenceClass.SHARE_ALIKE)
    assert (by_id["demo"].size_mb, by_id["demo"].size_text) == (None, "Unknown")


def test_rows_sorted_by_name_and_stable(tmp_path):
    root = _collection(tmp_path, "SparkFun", "zeta", "Alpha", "Stray")
    mf = Manifest((_entry("SparkFun", url=SPARKFUN.url), _entry("zeta"), _entry("Alpha")))
    plain = status.row_statuses(root, mf, curated=(SPARKFUN, WURTH))
    names = [row.name for row in plain]
    assert names == sorted(names, key=str.casefold)

    updates = {"zeta": status.UpdateState("zeta", status.Check.AVAILABLE, OTHER, NOW)}
    with_update = status.row_statuses(root, mf, curated=(SPARKFUN, WURTH), updates=updates)
    assert [row.id for row in with_update] == [row.id for row in plain]
    assert _by_id(with_update)["zeta"].state is status.State.UPDATE_AVAILABLE


def test_unreadable_manifest_makes_every_row_unknown(tmp_path):
    root = _collection(tmp_path, "SparkFun", "Stray")
    broken = Issue(Severity.ERROR, "catalog.unreadable", "The library list could not be read.")
    rows = status.row_statuses(root, broken, curated=(SPARKFUN, WURTH))
    assert {row.id for row in rows} == {"SparkFun", "WurthElektronik", "Stray"}
    assert {row.state for row in rows} == {status.State.UNKNOWN}


def test_empty_collection_rows(tmp_path):
    root = make_collection(tmp_path / "col")  # no catalog.json and no ThirdParty folder
    rows = status.row_statuses(root, manifest.load(root))
    assert [row.name for row in rows] == sorted((c.name for c in curated.CURATED), key=str.casefold)
    assert {row.id for row in rows} == {c.id for c in curated.CURATED}
    assert {row.state for row in rows} == {status.State.NOT_INSTALLED}

    (root / "ThirdParty").mkdir()
    again = status.row_statuses(root, manifest.load(root))
    assert {row.id for row in again} == {c.id for c in curated.CURATED}


def test_half_made_staging_folder_never_becomes_a_row(tmp_path):
    root = _collection(tmp_path, "SparkFun")
    half = root / "ThirdParty" / ".staging" / "Demo.0badc0de"
    half.mkdir(parents=True)
    (half / "partial.pack").write_text("x", encoding="utf-8")
    mf = Manifest((_entry("SparkFun", url=SPARKFUN.url),))
    ids = {row.id for row in status.row_statuses(root, mf, curated=(SPARKFUN, WURTH))}
    assert ids == {"SparkFun", "WurthElektronik"}

    # after the interruption is cleaned up the rows are rebuilt from disk and show the true state
    (half / "partial.pack").unlink()
    half.rmdir()
    again = _by_id(status.row_statuses(root, mf, curated=(SPARKFUN, WURTH)))
    assert again["SparkFun"].state is status.State.INSTALLED


@pytest.mark.parametrize(
    ("check", "remote", "expected"),
    [
        (status.Check.AVAILABLE, OTHER, status.State.UPDATE_AVAILABLE),
        (status.Check.AVAILABLE, SHA, status.State.INSTALLED),  # the remote equals the recorded commit
        (status.Check.CURRENT, SHA, status.State.INSTALLED),
        (status.Check.UNKNOWN, None, status.State.INSTALLED),
        (status.Check.BRANCH_GONE, None, status.State.INSTALLED),
        (status.Check.NOT_CHECKED, None, status.State.INSTALLED),
    ],
)
def test_update_available_only_when_remote_differs(tmp_path, check, remote, expected):
    root = _collection(tmp_path, "demo")
    mf = Manifest((_entry("demo"),))
    updates = {"demo": status.UpdateState("demo", check, remote, NOW)}
    row = _by_id(status.row_statuses(root, mf, curated=(), updates=updates))["demo"]
    assert row.state is expected and row.update == updates["demo"]


def test_update_state_of_a_missing_folder_does_not_change_it(tmp_path):
    root = _collection(tmp_path)
    mf = Manifest((_entry("demo"),))
    updates = {"demo": status.UpdateState("demo", status.Check.AVAILABLE, OTHER, NOW)}
    row = _by_id(status.row_statuses(root, mf, curated=(), updates=updates))["demo"]
    assert row.state is status.State.FOLDER_MISSING


def test_model_warnings_do_not_change_state(tmp_path):
    root = make_collection(tmp_path / "col")
    make_third_party(
        root,
        "Lib",
        {
            "a.kicad_sym": '(kicad_symbol_lib (symbol "S" (property "Reference" "U")))\n',
            "fp.pretty/A.kicad_mod": '(footprint "A"\n  (model "${LIBVAR}/missing.step")\n)\n',
        },
    )
    scan = scan_all(root, kicad_fp_dir=tmp_path / "nokicad" / "footprints", model_vars={"Lib": {"LIBVAR": ""}})
    assert any(issue.code == "scan.model_missing" for issue in scan.issues)

    rows = status.row_statuses(root, Manifest((_entry("Lib", vars={"LIBVAR": ""}),)), curated=())
    assert _by_id(rows)["Lib"].state is status.State.INSTALLED


@pytest.mark.parametrize(
    ("mb", "text"),
    [(None, "Unknown"), (0, "0 MB"), (999, "999 MB"), (1000, "1.0 GB"), (2674, "2.7 GB"), (12000, "12.0 GB")],
)
def test_size_text(mb, text):
    assert status.size_text(mb) == text


# -- check_updates -------------------------------------------------------------------------


def _remote(answers, calls=None, after_first=None):
    """A NetGit whose ls-remote answers by address: a sha, "missing", "unreachable" or "timeout"."""

    def starter(argv, *, env=None, stop=None, timeout=None, on_line=None, capture_stdout=False):
        url = argv[argv.index("--") + 1]
        if calls is not None:
            calls.append(url)
        if after_first is not None and calls is not None and len(calls) == 1:
            after_first()
        answer = answers[url]
        if answer == "missing":
            return StreamOutcome(2, b"", (), False, False)
        if answer == "unreachable":
            return StreamOutcome(128, b"", ("fatal: unable to access",), False, False)
        if answer == "timeout":
            return StreamOutcome(None, b"", (), False, True)
        ref = argv[-1]
        return StreamOutcome(0, f"{answer}\t{ref}\n".encode(), (), False, False)

    return NetGit(exe=Path("git-under-test"), starter=starter)


def _installed(tmp_path, entries):
    root = make_collection(tmp_path / "col")
    for entry in entries:
        make_third_party(root, entry.id, {"a.kicad_sym": "(kicad_symbol_lib)"})
    mf = Manifest(tuple(entries))
    assert manifest.save(root, mf) is None
    return root, mf


def _four(tmp_path):
    entries = [
        _entry("one", url="https://github.com/a/one.git"),
        _entry("two", url="https://github.com/a/two.git"),
        _entry("three", url="https://github.com/a/three.git"),
        _entry("four", url="https://github.com/a/four.git"),
    ]
    root, mf = _installed(tmp_path, entries)
    answers = {
        "https://github.com/a/one.git": SHA,
        "https://github.com/a/two.git": OTHER,
        "https://github.com/a/three.git": "missing",
        "https://github.com/a/four.git": "unreachable",
    }
    return root, mf, answers


def test_check_updates_states(tmp_path):
    root, mf, answers = _four(tmp_path)
    seen = []

    states = status.check_updates(root, mf, _remote(answers), on_one=lambda id, state: seen.append(id), now=lambda: NOW)

    assert {id: s.check for id, s in states.items()} == {
        "one": status.Check.CURRENT,
        "two": status.Check.AVAILABLE,
        "three": status.Check.BRANCH_GONE,
        "four": status.Check.UNKNOWN,
    }
    assert states["two"].remote_sha == OTHER and states["one"].remote_sha == SHA
    assert states["three"].remote_sha is None and states["four"].remote_sha is None
    assert {s.checked_at for s in states.values()} == {NOW}
    assert all(s.id == id for id, s in states.items()) and sorted(seen) == sorted(states)


def test_check_stops_after_a_timeout(tmp_path):
    root, mf, answers = _four(tmp_path)
    answers["https://github.com/a/four.git"] = "timeout"
    calls = []
    first = sorted(mf.libraries, key=lambda e: e.id.casefold())[0]
    answers[first.url] = "timeout"

    states = status.check_updates(root, mf, _remote(answers, calls), now=lambda: NOW)

    assert calls == [first.url]  # no further ls-remote runs
    assert {s.check for s in states.values()} == {status.Check.UNKNOWN} and len(states) == 4


def test_check_honours_cancel(tmp_path):
    root, mf, answers = _four(tmp_path)
    stop = threading.Event()
    stop.set()
    calls = []
    states = status.check_updates(root, mf, _remote(answers, calls), cancel=stop, now=lambda: NOW)
    assert calls == [] and {s.check for s in states.values()} == {status.Check.NOT_CHECKED}

    stop = threading.Event()
    calls = []
    states = status.check_updates(root, mf, _remote(answers, calls, after_first=stop.set), cancel=stop, now=lambda: NOW)
    assert len(calls) == 1
    checked = [s for s in states.values() if s.check is not status.Check.NOT_CHECKED]
    assert len(checked) == 1


def test_check_writes_nothing(tmp_path):
    root, mf, answers = _four(tmp_path)
    record = root / "catalog.json"
    before, mtime = record.read_bytes(), record.stat().st_mtime_ns
    tree = {p: p.stat().st_mtime_ns for p in (root / "ThirdParty").rglob("*")}

    first = status.check_updates(root, mf, _remote(answers), now=lambda: NOW)
    second = status.check_updates(root, mf, _remote(answers), now=lambda: NOW)

    assert first == second  # idempotent: two checks give the same states
    assert (record.read_bytes(), record.stat().st_mtime_ns) == (before, mtime)
    assert {p: p.stat().st_mtime_ns for p in (root / "ThirdParty").rglob("*")} == tree
    assert not (root / "ThirdParty" / ".staging").exists()


def test_check_skips_entries_without_folder(tmp_path):
    root, mf, answers = _four(tmp_path)
    (root / "ThirdParty" / "two" / "a.kicad_sym").unlink()
    (root / "ThirdParty" / "two" / ".git").rmdir()
    (root / "ThirdParty" / "two").rmdir()
    calls = []

    states = status.check_updates(root, mf, _remote(answers, calls), now=lambda: NOW)

    assert set(states) == {"one", "three", "four"}
    assert "https://github.com/a/two.git" not in calls


def test_check_uses_each_entry_branch(tmp_path):
    entry = _entry("dev", url="https://github.com/a/dev.git", branch="develop")
    root, mf = _installed(tmp_path, [entry])
    refs = []

    def starter(argv, **kwargs):
        refs.append(argv[-1])
        return StreamOutcome(0, f"{SHA}\t{argv[-1]}\n".encode(), (), False, False)

    states = status.check_updates(root, mf, NetGit(exe=Path("git-under-test"), starter=starter), now=lambda: NOW)
    assert refs == ["refs/heads/develop"] and states["dev"].check is status.Check.CURRENT


# -- the summary line ----------------------------------------------------------------------


def test_update_count(tmp_path):
    root, mf, answers = _four(tmp_path)
    states = status.check_updates(root, mf, _remote(answers), now=lambda: NOW)
    assert status.update_count(states, mf) == 1
    assert status.update_count({}, mf) == 0
    ghost = {"nope": status.UpdateState("nope", status.Check.AVAILABLE, OTHER, NOW)}
    assert status.update_count(ghost, mf) == 0  # an id that is not in the catalog is not counted


@pytest.mark.parametrize(
    ("names", "line"),
    [
        ([], None),
        (["SparkFun"], "1 catalog library has an update: SparkFun"),
        (["SparkFun", "Espressif"], "2 catalog libraries have updates: SparkFun, Espressif"),
        (["A", "B", "C", "D"], "4 catalog libraries have updates: A, B, C, D"),
        (["A", "B", "C", "D", "E"], "5 catalog libraries have updates: A, B, C, D and 1 more"),
        (["A", "B", "C", "D", "E", "F", "G"], "7 catalog libraries have updates: A, B, C, D and 3 more"),
    ],
)
def test_updates_line_forms(names, line):
    assert status.updates_line(names) == line


# -- the libraries of KiCad's add-on list (plan 17-25, D-33; KiCad-way rows since plan 17-34, D-38) -------------------------------------------

ADDON_FIXTURE = Path(__file__).parent / "fixtures" / "addons" / "packages.json"
LISTINGS = addons.parse_packages(ADDON_FIXTURE.read_bytes())
FOUR_MS_ID = "com.github.4ms.4ms-kicad-lib"
FOUR_MS_URL = "https://github.com/4ms/4ms-kicad-lib.git"
SPARKFUN_ID = "com.github.sparkfun.SparkFun-KiCad-Libraries"
CB_ID = "com.github.circuitbreakersrobotics.CB-KiCAD-Libraries"


def test_listing_rows(tmp_path):
    """Without KiCad's view every listing is a KiCad-way row keyed by its identifier that waits for KiCad's settings (D-38)."""
    root = _collection(tmp_path)
    shown_curated = (SPARKFUN, WURTH)
    rows = status.row_statuses(root, Manifest(()), curated=shown_curated, listings=LISTINGS)
    by_id = _by_id(rows)
    # SparkFun is listed once, as the curated row
    assert [row.name for row in rows].count("SparkFun KiCad Libraries") == 0
    assert by_id["SparkFun"].origin == "curated" and by_id["SparkFun"].listing is None
    assert by_id["SparkFun"].description == SPARKFUN.description
    four = by_id[FOUR_MS_ID]
    assert four.name == "4ms Kicad Libraries" and four.origin == "addon" and four.state is status.State.NOT_INSTALLED
    assert four.licence_label == "Unlicense" and four.size_mb == 222 and four.size_text == "222 MB"
    assert four.listing is not None and four.entry is None and four.curated is None and four.kicad is None and four.offer is None
    assert four.addable is False and four.reason == status.READING_KICAD_TEXT == "Reading KiCad's settings..."
    alternate = by_id["com.github.dawidcislo.alternate-kicad-library"]
    assert alternate.name == "Alternate Kicad Library" and alternate.licence_label == "CC BY-SA"
    assert alternate.licence_class is licences.LicenceClass.SHARE_ALIKE
    # the owner-repo ids of the plan 17-25 rows are gone: every listing is keyed by KiCad's identifier
    assert "4ms-4ms-kicad-lib" not in by_id and "DawidCislo-Alternate-KiCad-Library" not in by_id
    assert all(
        row.state is status.State.NOT_INSTALLED and not row.addable and row.reason == status.READING_KICAD_TEXT
        for row in rows if row.origin == "addon"
    )
    # a listing with no size has an unknown one
    assert by_id[CB_ID].size_text == "Unknown"
    # every listing has a row, the plugin and the theme have none
    assert len(rows) == len(shown_curated) + sum(1 for item in LISTINGS if item.identifier != SPARKFUN_ID)
    assert [row.name.casefold() for row in rows] == sorted(row.name.casefold() for row in rows)


def test_listing_rows_can_be_added_only_by_kicads_offer(tmp_path):
    """With KiCad's view, addable and reason come from view.offers only; the listing's own addable is not read (D-38)."""
    root = _collection(tmp_path)
    view = _kicad(tmp_path)
    by_id = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view))
    for item in LISTINGS:
        row = by_id[item.identifier]
        offer = view.offers[item.identifier]
        assert row.offer == offer and (row.addable, row.reason) == (offer.reason == "", offer.reason), item.identifier
    # a listing's own addable is never read: flipped to False, the rows still follow the offers only
    flipped = tuple(replace(item, addable=False, reason="not read") for item in LISTINGS)
    again = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=flipped, kicad=view))
    for item in flipped:
        offer = view.offers[item.identifier]
        assert (again[item.identifier].addable, again[item.identifier].reason) == (offer.reason == "", offer.reason)
    # a view read before the listings has no offer for them: they wait for the next read
    stale = _kicad(tmp_path / "stale", listings=())
    row = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=stale))[FOUR_MS_ID]
    assert row.state is status.State.NOT_INSTALLED and not row.addable and row.reason == status.READING_KICAD_TEXT


def test_a_recorded_library_never_takes_a_listing(tmp_path):
    """A catalog.json entry of a listed library is a second copy, with or without KiCad's view (D-44); no merge."""
    root = _collection(tmp_path, "4ms-4ms-kicad-lib", "fork")
    by_url = _entry("4ms-4ms-kicad-lib", url=FOUR_MS_URL)
    by_id = replace(_entry("fork", url="https://github.com/someone/fork.git"), addon_id=FOUR_MS_ID)
    for mf in (Manifest((by_url,)), Manifest((by_id,))):
        rows = _by_id(status.row_statuses(root, mf, curated=(SPARKFUN,), listings=LISTINGS))
        entry = mf.libraries[0]
        assert rows[entry.id].state is status.State.SECOND_COPY and rows[entry.id].entry == entry
        assert rows[entry.id].addable is False
        four = rows[FOUR_MS_ID]  # the listing keeps its own row
        assert four.entry is None and four.state is status.State.NOT_INSTALLED and four.reason == status.READING_KICAD_TEXT
    # the recorded name wins over KiCad's on the second copy
    named = replace(by_url, name="My 4ms")
    assert _by_id(status.row_statuses(root, Manifest((named,)), curated=(SPARKFUN,), listings=LISTINGS))["4ms-4ms-kicad-lib"].name == "My 4ms"


def test_listing_folder_without_an_entry_is_a_stray_folder(tmp_path):
    """A ThirdParty folder named like a listing's old owner-repo id is a stray folder; the listing's row is apart."""
    root = _collection(tmp_path, "4ms-4ms-kicad-lib", "Stray")
    rows = _by_id(status.row_statuses(root, Manifest(()), curated=(SPARKFUN,), listings=LISTINGS))
    row = rows["4ms-4ms-kicad-lib"]
    assert row.state is status.State.NOT_IN_CATALOG and row.origin == "folder" and row.listing is None
    assert rows[FOUR_MS_ID].state is status.State.NOT_INSTALLED and rows[FOUR_MS_ID].listing is not None
    assert rows["Stray"].origin == "folder" and rows["Stray"].listing is None
    assert _by_id(status.row_statuses(root, Manifest(()), curated=(), listings=()))["Stray"].origin == "folder"


def test_origins_without_listings(tmp_path):
    root = _collection(tmp_path, "demo")
    rows = _by_id(status.row_statuses(root, Manifest((_entry("demo", url="https://github.com/acme/demo-lib.git"),)), curated=(SPARKFUN,)))
    assert rows["demo"].origin == "url" and rows["SparkFun"].origin == "curated"
    assert rows["demo"].description == "" and rows["demo"].addable


# -- KiCad's own record and version rules (plan 17-32; D-38, D-40, D-44, D-47) ---------------------------------

FOUR_MS_KEY = "4ms/4ms-kicad-lib"


def _record(
    identifier,
    current,
    *,
    versions=None,
    pinned=False,
    repository_id=None,
    package_type="library",
    name=None,
    license="MIT",
    install_size=1_500_000,
):
    """An entry of KiCad's installed_packages.json (the six keys of KiCad) for a package that is not in any file."""
    if versions is None:
        versions = [{"version": current, "status": "stable", "kicad_version": "6.0", "install_size": install_size}]
    return {
        "current_version": current,
        "install_timestamp": 1792608291,
        "package": {
            "identifier": identifier,
            "name": name or identifier,
            "type": package_type,
            "license": license,
            "versions": versions,
        },
        "pinned": pinned,
        "repository_id": repository_id or kicad_pcm.repository_id(kicad_pcm.OFFICIAL_URL),
        "repository_name": "KiCad official repository",
    }


def _kicad(tmp_path, records=(), *, folders=(), listings=LISTINGS, version="10.0"):
    """KiCad's settings and add-on folder in tmp_path: the view of the records, with a folder for every identifier in folders."""
    third = tmp_path / "3rdparty"
    pcmfixtures.make_kicad_config(tmp_path / "kicad", version, third_party=third, installed=list(records), pcm={})
    for identifier in folders:
        (third / "symbols" / kicad_pcm.folder_id(identifier)).mkdir(parents=True, exist_ok=True)
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    assert not isinstance(setup, Issue)
    return kicad_pcm.kicad_view(setup, kicad_pcm.read_installed(setup), listings)


def test_every_fixture_listing_carries_what_the_kicad_way_needs():
    assert len(LISTINGS) == 11
    for item in LISTINGS:
        assert json.loads(item.package_json)["identifier"] == item.identifier
        assert isinstance(item.versions, tuple) and isinstance(item.repo_keys, tuple)
    sparkfun = next(item for item in LISTINGS if item.identifier == SPARKFUN_ID)
    assert "sparkfun/sparkfun-kicad-libraries" in sparkfun.repo_keys
    assert [v.version for v in sparkfun.versions] == ["10.0.0"] and sparkfun.versions[0].status == "stable"
    assert next(item for item in LISTINGS if item.identifier == CB_ID).versions == ()


def test_tracer_rows_from_kicads_record(tmp_path):
    root = _collection(tmp_path)
    view = _kicad(tmp_path, [_record(SPARKFUN_ID, "9.0.0")], folders=[SPARKFUN_ID])
    assert view.issue is None and view.setup.version == (10, 0)

    rows = status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view)
    by_id = _by_id(rows)

    spark = by_id[SPARKFUN_ID]  # installed at an older stable version: the list has a newer one
    assert spark.state is status.State.UPDATE_AVAILABLE and spark.origin == "addon"
    assert spark.kicad.version == "9.0.0" and spark.offer.version.version == "10.0.0"
    assert spark.entry is None and spark.curated is None and spark.listing.identifier == SPARKFUN_ID
    assert spark.folder == tmp_path / "3rdparty"

    four = by_id["com.github.4ms.4ms-kicad-lib"]  # not installed, installable
    assert four.state is status.State.NOT_INSTALLED and four.addable is True and four.reason == ""
    assert four.offer.version.version == "1.1.0" and four.kicad is None

    cb = by_id[CB_ID]  # no version in the list
    assert cb.state is status.State.NOT_INSTALLED and cb.addable is False
    assert cb.reason == kicad_pcm.NO_VERSION_TEXT and cb.offer.version is None

    # every listing is keyed by KiCad's identifier, and the curated library keeps its own row
    assert {item.identifier for item in LISTINGS} <= set(by_id)
    assert by_id["WurthElektronik"].origin == "curated"
    assert len({row.id.casefold() for row in rows}) == len(rows)


def test_without_a_view_the_listing_rows_wait_for_kicad(tmp_path):
    root = _collection(tmp_path)
    rows = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS))
    assert SPARKFUN_ID in rows and "sparkfun-SparkFun-KiCad-Libraries" not in rows
    spark = rows[SPARKFUN_ID]
    assert spark.state is status.State.NOT_INSTALLED and not spark.addable and spark.reason == status.READING_KICAD_TEXT
    assert all(row.offer is None and row.kicad is None for row in rows.values())


def test_installed_in_kicad_rows(tmp_path):
    root = _collection(tmp_path)
    records = [
        _record("com.example.elsewhere.lib", "2.0", name="Elsewhere Parts", repository_id="0123456789abcdef", license="CC-BY-4.0", install_size=2_400_001),
        _record("com.example.gone.lib", "1.0", name="Gone From The List"),  # official, but the list no longer has it
        _record("com.example.some.plugin", "1.0", package_type="plugin"),
        _record("com.example.some.theme", "1.0", package_type="colortheme", repository_id="0123456789abcdef"),
        _record("com.example.some.other", "1.0", package_type="template"),
    ]
    view = _kicad(tmp_path, records)
    rows = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view))

    assert {"com.example.some.plugin", "com.example.some.theme", "com.example.some.other"}.isdisjoint(rows)  # no row (D-40)
    for identifier, name in (("com.example.elsewhere.lib", "Elsewhere Parts"), ("com.example.gone.lib", "Gone From The List")):
        row = rows[identifier]
        assert row.state is status.State.INSTALLED_IN_KICAD and row.name == name and row.origin == "kicad"
        assert row.kicad.identifier == identifier and row.entry is None and row.curated is None and row.listing is None
        assert row.addable is False and row.folder == tmp_path / "3rdparty"
    elsewhere = rows["com.example.elsewhere.lib"]
    assert elsewhere.licence_label == "CC BY 4.0" and elsewhere.size_mb == 3 and elsewhere.size_text == "3 MB"
    assert rows["com.example.gone.lib"].licence_label == "MIT"


def test_a_listed_identifier_installed_from_another_repository_is_read_only(tmp_path):
    root = _collection(tmp_path)
    view = _kicad(tmp_path, [_record(FOUR_MS_ID, "1.0", name="Somebody's 4ms", repository_id="0123456789abcdef")])
    rows = status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view)
    (row,) = [r for r in rows if r.id == FOUR_MS_ID]
    assert row.state is status.State.INSTALLED_IN_KICAD and row.name == "Somebody's 4ms" and row.listing is None
    assert len({r.id.casefold() for r in rows}) == len(rows)


def test_pinned_is_installed_without_update(tmp_path):
    root = _collection(tmp_path)
    view = _kicad(tmp_path, [_record(SPARKFUN_ID, "9.0.0", pinned=True)], folders=[SPARKFUN_ID])
    assert SPARKFUN_ID not in view.updates and view.installed[SPARKFUN_ID].pinned
    row = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view))[SPARKFUN_ID]
    assert row.state is status.State.INSTALLED and row.kicad.pinned is True
    assert row.offer.version.version == "10.0.0"  # the plain offer: nothing says the newer version will be put in place


def test_a_recorded_listing_with_its_folders_gone_is_folder_missing(tmp_path):
    root = _collection(tmp_path)
    view = _kicad(tmp_path, [_record(SPARKFUN_ID, "10.0.0")])  # no folder made
    row = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=view))[SPARKFUN_ID]
    assert row.state is status.State.FOLDER_MISSING and row.kicad.present is False and row.offer.reason == ""
    current = _kicad(tmp_path / "again", [_record(SPARKFUN_ID, "10.0.0")], folders=[SPARKFUN_ID])
    row = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=current))[SPARKFUN_ID]
    assert row.state is status.State.INSTALLED


def test_second_copy(tmp_path):
    root = _collection(tmp_path, "by-id", "by-address")  # the third entry has no folder
    mf = Manifest(
        (
            replace(_entry("by-id", url="https://github.com/someone/fork.git"), addon_id=FOUR_MS_ID),
            _entry("by-address", url="https://github.com/sparkfun/SparkFun-KiCad-Libraries.git"),
            replace(_entry("folder-gone", url="https://github.com/x/y.git"), addon_id="com.github.dawidcislo.alternate-kicad-library"),
        )
    )
    rows = status.row_statuses(root, mf, curated=(WURTH,), listings=LISTINGS, kicad=_kicad(tmp_path))
    by_id = _by_id(rows)

    four = next(item for item in LISTINGS if item.identifier == FOUR_MS_ID)
    sparkfun = next(item for item in LISTINGS if item.identifier == SPARKFUN_ID)
    for id, listing in (("by-id", four), ("by-address", sparkfun)):
        row = by_id[id]
        assert row.state is status.State.SECOND_COPY, id
        assert row.entry is not None and row.origin == "url" and row.listing == listing
        assert row.addable is False and row.kicad is None
    gone = by_id["folder-gone"]
    assert gone.state is status.State.SECOND_COPY and gone.entry is not None  # a folder that is gone is still a second copy

    # the listing keeps its own row, keyed by KiCad's identifier, and is not merged into the clone
    assert by_id[FOUR_MS_ID].state is status.State.NOT_INSTALLED and by_id[FOUR_MS_ID].entry is None
    assert by_id[SPARKFUN_ID].state is status.State.NOT_INSTALLED and by_id[SPARKFUN_ID].entry is None
    assert len({row.id.casefold() for row in rows}) == len(rows)


def test_a_folder_missing_clone_of_a_listed_library_is_a_second_copy(tmp_path):
    root = _collection(tmp_path)  # no ThirdParty folder at all
    gone = replace(_entry("old-clone", url="https://github.com/dawidcislo/alternate-kicad-library.git"))
    rows = _by_id(status.row_statuses(root, Manifest((gone,)), curated=(WURTH,), listings=LISTINGS, kicad=_kicad(tmp_path)))
    assert rows["old-clone"].state is status.State.SECOND_COPY and rows["old-clone"].entry == gone


def test_a_clone_that_is_not_a_listed_library_is_not_a_second_copy(tmp_path):
    root = _collection(tmp_path, "mine", "legacy")
    mine = _entry("mine", url="https://github.com/me/my-own-lib.git")
    legacy = replace(_entry("legacy", url="https://github.com/me/legacy-lib.git"), addon_id="org.example.no-longer-listed")
    rows = _by_id(status.row_statuses(root, Manifest((mine, legacy)), curated=(WURTH,), listings=LISTINGS, kicad=_kicad(tmp_path)))
    assert rows["mine"].state is status.State.INSTALLED and rows["mine"].origin == "url"
    assert rows["legacy"].state is status.State.INSTALLED and rows["legacy"].origin == "addon" and rows["legacy"].listing is None


def test_without_a_view_a_clone_of_a_listing_is_still_a_second_copy(tmp_path):
    root = _collection(tmp_path, "fork")
    fork = replace(_entry("fork", url="https://github.com/someone/fork.git"), addon_id=FOUR_MS_ID)
    rows = _by_id(status.row_statuses(root, Manifest((fork,)), curated=(WURTH,), listings=LISTINGS))
    assert rows["fork"].state is status.State.SECOND_COPY and rows["fork"].listing.identifier == FOUR_MS_ID
    assert all(row.state is not status.State.INSTALLED_IN_KICAD for row in rows.values())
    assert all(row.offer is None and row.kicad is None for row in rows.values())


def test_kicad_rows_do_not_depend_on_catalog_json(tmp_path):
    root = _collection(tmp_path, "Stray")
    view = _kicad(tmp_path, [_record(SPARKFUN_ID, "10.0.0")], folders=[SPARKFUN_ID])
    unreadable = Issue(Severity.ERROR, "catalog.unreadable", "x")
    rows = _by_id(status.row_statuses(root, unreadable, curated=(WURTH,), listings=LISTINGS, kicad=view))
    assert rows[SPARKFUN_ID].state is status.State.INSTALLED
    assert rows["com.github.4ms.4ms-kicad-lib"].state is status.State.NOT_INSTALLED
    assert rows["Stray"].state is status.State.UNKNOWN  # the git side still cannot be read


def test_kicad_way_rows_ignore_a_stray_folder_of_the_same_name(tmp_path):
    root = _collection(tmp_path, FOUR_MS_ID)
    rows = _by_id(status.row_statuses(root, Manifest(()), curated=(WURTH,), listings=LISTINGS, kicad=_kicad(tmp_path)))
    assert rows[FOUR_MS_ID].state is status.State.NOT_INSTALLED  # a folder of ThirdParty is not KiCad's install


def test_every_row_has_one_home(tmp_path):
    root = _collection(tmp_path, "SparkFun", "demo", "Stray", "by-id", "by-address")
    mf = Manifest(
        (
            _entry("SparkFun", url=SPARKFUN.url),
            _entry("demo", url="https://github.com/acme/demo-lib.git"),
            replace(_entry("by-id", url="https://github.com/someone/fork.git"), addon_id=FOUR_MS_ID),
            _entry("by-address", url="https://github.com/dawidcislo/alternate-kicad-library.git"),
        )
    )
    records = [
        _record(CB_ID, "1.0"),  # listed, no versions in the list: still its own row
        _record("com.github.4ms.4ms-kicad-lib", "1.0.0"),  # official, listed, current
        _record("com.github.perigoso.keyswitch-kicad-library", "1.0", pinned=True),
        _record("com.example.elsewhere.lib", "2.0", repository_id="0123456789abcdef"),
        _record("com.example.gone.lib", "1.0"),
        _record("com.example.some.plugin", "1.0", package_type="plugin"),
    ]
    view = _kicad(tmp_path, records, folders=[r["package"]["identifier"] for r in records])
    rows = status.row_statuses(root, mf, curated=(SPARKFUN, WURTH), listings=LISTINGS, kicad=view)

    assert len({row.id.casefold() for row in rows}) == len(rows)
    assert all(not (row.entry is not None and row.kicad is not None) for row in rows)
    states = {row.id: row.state for row in rows}
    assert states["SparkFun"] is status.State.INSTALLED  # the curated library, the git way
    assert states["by-id"] is status.State.SECOND_COPY and states["by-address"] is status.State.SECOND_COPY
    assert states["demo"] is status.State.INSTALLED and states["Stray"] is status.State.NOT_IN_CATALOG
    assert states["com.example.elsewhere.lib"] is status.State.INSTALLED_IN_KICAD
    assert states["com.example.gone.lib"] is status.State.INSTALLED_IN_KICAD
    assert states["com.github.perigoso.keyswitch-kicad-library"] is status.State.INSTALLED
    assert "com.example.some.plugin" not in states
    kicad_rows = [row for row in rows if row.kicad is not None]
    assert {row.state for row in kicad_rows} <= {status.State.INSTALLED, status.State.INSTALLED_IN_KICAD, status.State.UPDATE_AVAILABLE, status.State.FOLDER_MISSING}
    assert all(row.entry is None for row in kicad_rows)
