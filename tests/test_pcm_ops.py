"""The tracer of plan 17-28 (D-38): a library of KiCad's add-on list installed the KiCad way into an isolated folder."""

import hashlib
import inspect
import json
import os
import shutil
import time
from dataclasses import replace
from types import SimpleNamespace

import pcmfixtures
import pytest

from kicad_lib_manager import kicad_process
from kicad_lib_manager.catalog import addons, kicad_pcm, pcm_ops, status, validate
from kicad_lib_manager.catalog.manifest import Manifest
from kicad_lib_manager.models import Issue, Severity

IDENTIFIER = "com.github.acme.demo-lib"
FOLDER = "com_github_acme_demo-lib"
STAMP = 1792608291
PLENTY = lambda path: SimpleNamespace(total=10**13, used=0, free=10**13)  # noqa: E731


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _world(tmp_path):
    config = pcmfixtures.make_kicad_config(
        tmp_path / "kicad", "10.0", third_party=tmp_path / "3rdparty", installed=[], pcm={}
    )
    (config / "sym-lib-table").write_text("(sym_lib_table\n)\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n)\n", encoding="utf-8")
    sha, size, install_size = pcmfixtures.make_pcm_zip(tmp_path / "pkg.zip", IDENTIFIER)
    package = pcmfixtures.make_package(IDENTIFIER, sha256=sha, size=size, install_size=install_size)
    return config, package


def test_tracer_install_the_kicad_way(tmp_path):
    config, package = _world(tmp_path)
    watched = [config / name for name in ("sym-lib-table", "fp-lib-table", "kicad_common.json", "kicad.json")]
    before = [_sha(path) for path in watched]
    assert all(before)

    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    assert not isinstance(setup, Issue)
    assert setup.version == (10, 0)
    assert setup.third_party == tmp_path / "3rdparty"
    installed = kicad_pcm.read_installed(setup)
    assert not isinstance(installed, Issue) and installed.packages == ()

    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert plan.refusals == ()
    fetch = pcmfixtures.fake_fetch(tmp_path / "pkg.zip")
    staged = pcm_ops.stage_install(plan, fetch=fetch)
    assert not isinstance(staged, Issue)
    assert staged.symbol_names == ("Demo",) and staged.footprint_names == ("Demo",)
    assert staged.left_out == ("metadata.json",)  # named on the preview's Left out row, never unpacked

    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.SUCCESS, "catalog.kicad_added")]

    third = tmp_path / "3rdparty"
    assert (third / "symbols" / FOLDER / "Demo.kicad_sym").is_file()
    assert (third / "footprints" / FOLDER / "Demo.pretty" / "R_0603.kicad_mod").is_file()
    assert (third / "3dmodels" / FOLDER / "R_0603.step").is_file()
    assert (third / "resources" / FOLDER / "icon.png").is_file()
    assert not list(third.rglob("metadata.json"))
    assert not (third / ".lib-manager-staging").exists()  # the empty staging folder is dropped (finding 8)

    raw = (config / "installed_packages.json").read_bytes()
    data = json.loads(raw)
    (entry,) = data["packages"]
    assert sorted(entry) == ["current_version", "install_timestamp", "package", "pinned", "repository_id", "repository_name"]
    assert entry["install_timestamp"] == STAMP and isinstance(entry["install_timestamp"], int)
    assert entry["pinned"] is False
    assert entry["repository_id"] == "46f88614eade3439"
    assert entry["repository_name"] == "KiCad official repository"
    assert entry["package"] == kicad_pcm.kicad_package(package)
    assert "$schema" not in entry["package"]
    expected = json.dumps(data, indent=4, ensure_ascii=False, sort_keys=True) + "\n"
    assert raw.decode("utf-8") == expected.replace("\n", "\r\n")

    # D-46: KiCad's own settings and tables keep their bytes
    assert [_sha(path) for path in watched] == before

    # the catalog status reads it back as Installed, then as folder missing
    packages_file = json.dumps({"packages": [package]}).encode("utf-8")
    listings = addons.parse_packages(packages_file)
    assert not isinstance(listings, Issue)

    def rows():
        again = kicad_pcm.read_installed(setup)
        view = kicad_pcm.kicad_view(setup, again)
        return status.row_statuses(tmp_path / "collection", Manifest(()), curated=(), listings=listings, kicad=view)

    (row,) = [r for r in rows() if r.id == IDENTIFIER]
    assert row.state is status.State.INSTALLED
    assert row.kicad.version == "1.0.0"
    for kind in kicad_pcm.LIBRARY_KINDS:
        folder = third / kind / FOLDER
        if folder.exists():
            for item in sorted(folder.rglob("*"), reverse=True):
                item.unlink() if item.is_file() else item.rmdir()
            folder.rmdir()
    (row,) = [r for r in rows() if r.id == IDENTIFIER]
    assert row.state is status.State.FOLDER_MISSING


def test_unknown_kicad_state_refuses_every_write(tmp_path, monkeypatch):
    config, package = _world(tmp_path)
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    installed = kicad_pcm.read_installed(setup)

    def boom(args, **kwargs):
        raise OSError("no tasklist")

    # Neither reader works: the snapshot gives nothing and the process list cannot start (A13)
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", lambda: None)
    monkeypatch.setattr(kicad_process.subprocess, "run", boom)
    assert kicad_process.kicad_running_strict() is None
    assert kicad_process.kicad_running() == []
    assert inspect.signature(pcm_ops.plan_install).parameters["running"].default is kicad_process.kicad_running_strict
    assert inspect.signature(pcm_ops.apply_install).parameters["running"].default is kicad_process.kicad_running_strict

    plan = pcm_ops.plan_install(setup, package, installed, running=kicad_process.kicad_running_strict, free_space=PLENTY)
    assert [(i.code, i.text) for i in plan.refusals] == [("catalog.kicad_unknown", pcm_ops.KICAD_UNKNOWN_TEXT)]

    ready = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    staged = pcm_ops.stage_install(ready, fetch=pcmfixtures.fake_fetch(tmp_path / "pkg.zip"))
    assert not isinstance(staged, Issue)
    record_before = (config / "installed_packages.json").read_bytes()
    issues = pcm_ops.apply_install(staged, running=lambda: None, backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.kicad_unknown")]
    third = tmp_path / "3rdparty"
    assert not any((third / kind).exists() for kind in kicad_pcm.LIBRARY_KINDS)
    assert (config / "installed_packages.json").read_bytes() == record_before
    assert staged.tree.is_dir()


def test_running_kicad_refuses_a_plan_and_an_apply(tmp_path):
    config, package = _world(tmp_path)
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    installed = kicad_pcm.read_installed(setup)
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: ["kicad"], free_space=PLENTY)
    assert [i.code for i in plan.refusals] == ["catalog.kicad_running"]
    assert plan.kicad_open == ("kicad",)  # the names stay in the plan (the log names them)
    assert plan.refusals[0].text == pcm_ops.KICAD_RUNNING_TEXT and "(kicad" not in plan.refusals[0].text  # finding 10b


# -- plan 17-33: the full install path (D-43, D-46, D-47) ----------------------

LOW = pcmfixtures.free_space(100 * 1024 * 1024)  # 100 MB free: below the 500 MB margin
WATCHED = ("sym-lib-table", "fp-lib-table", "kicad_common.json", "kicad.json")


def _snapshot(folder):
    """Every path below folder with the bytes of its files: what a refused or undone step must leave as it was."""
    if not folder.exists():
        return {}
    return {
        p.relative_to(folder).as_posix(): (p.read_bytes() if p.is_file() else None)
        for p in sorted(folder.rglob("*"))
    }


def _versions_world(tmp_path, *, versions=None, pcm=None, installed=(), files=None, package_type="library", zip_name="pkg.zip"):
    """KiCad 10.0 settings with both global tables, an add-on folder and a package whose versions name the zip.

    A version whose download_sha256 is "ZIP" gets the check value and sizes of the zip written here.
    """
    config = pcmfixtures.make_kicad_config(
        tmp_path / "kicad", "10.0", third_party=tmp_path / "3rdparty", installed=list(installed), pcm={} if pcm is None else pcm
    )
    (config / "sym-lib-table").write_text("(sym_lib_table\n)\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n)\n", encoding="utf-8")
    sha, size, install_size = pcmfixtures.make_pcm_zip(
        tmp_path / zip_name, IDENTIFIER, files if files is not None else pcmfixtures.library_files(IDENTIFIER)
    )
    if versions is None:
        versions = [pcmfixtures.version_entry("1.0", sha256=sha, size=size, install_size=install_size)]
    else:
        versions = [
            dict(v, download_sha256=sha, download_size=size, install_size=install_size) if v.get("download_sha256") == "ZIP" else v
            for v in versions
        ]
    package = pcmfixtures.make_package(IDENTIFIER, versions=versions, package_type=package_type)
    return config, package


def _locate(tmp_path):
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    assert not isinstance(setup, Issue)
    return setup, kicad_pcm.read_installed(setup)


def _staged(tmp_path, setup, package, installed, zip_name="pkg.zip", **stage):
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert plan.refusals == ()
    staged = pcm_ops.stage_install(plan, fetch=pcmfixtures.fake_fetch(tmp_path / zip_name), **stage)
    assert not isinstance(staged, Issue)
    return staged


def test_install_end_to_end_with_kicads_version(tmp_path):
    other = "cd" * 32
    config, package = _versions_world(
        tmp_path,
        versions=[
            pcmfixtures.version_entry("1.0", sha256="ZIP", kicad_version="6.0"),
            pcmfixtures.version_entry(
                "2.0", sha256=other, size=10, install_size=10, status="testing", url="https://example.org/demo-2.zip"
            ),
        ],
    )
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert plan.refusals == ()
    assert (plan.version, plan.version_status) == ("1.0", "stable")
    fetch = pcmfixtures.fake_fetch(tmp_path / "pkg.zip")
    staged = pcm_ops.stage_install(plan, fetch=fetch)
    assert not isinstance(staged, Issue)
    assert [call["url"] for call in fetch.calls] == ["https://example.org/demo.zip"]
    assert staged.symbol_names == ("Demo",)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.code for i in issues] == ["catalog.kicad_added"]
    (entry,) = json.loads((config / "installed_packages.json").read_bytes())["packages"]
    assert entry["current_version"] == "1.0"
    assert (tmp_path / "3rdparty" / "resources" / FOLDER / "version.txt").read_text() == "1.0"


def _refusal_case(tmp_path, case):
    """(config, setup, installed, package, running, free_space, (code, text or None)) for one refusal."""
    kwargs = {}
    installed_entries = ()
    if case == "recorded":
        _, probe = _versions_world(tmp_path / "probe")
        installed_entries = (pcmfixtures.installed_entry(probe, "1.0"),)
    if case == "no_version":
        kwargs["versions"] = [pcmfixtures.version_entry("1.0", sha256="ZIP", kicad_version="11.0")]
    if case == "no_check":
        kwargs["versions"] = [pcmfixtures.version_entry("1.0", sha256="", size=10, install_size=10)]
    if case == "plugin":
        kwargs["package_type"] = "plugin"
    config, package = _versions_world(tmp_path, installed=installed_entries, **kwargs)
    if case == "record":
        (config / "installed_packages.json").write_text("{}", encoding="utf-8")
    if case == "folder":
        (tmp_path / "3rdparty" / "footprints" / "COM_GITHUB_ACME_DEMO-LIB").mkdir(parents=True)
    if case == "setup":
        setup = kicad_pcm.locate(config_base=tmp_path / "nothing")
        assert isinstance(setup, Issue)
        installed = setup
    else:
        setup, installed = _locate(tmp_path)
    running = {"running": lambda: ["kicad", "pcbnew"], "unknown": lambda: None}.get(case, lambda: [])
    free = LOW if case == "space" else PLENTY
    expected = {
        "running": ("catalog.kicad_running", pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad, pcbnew")),
        "unknown": ("catalog.kicad_unknown", pcm_ops.KICAD_UNKNOWN_TEXT),
        "setup": ("kicad.not_found", None),
        "record": ("kicad.installed_unknown", kicad_pcm.UNKNOWN_LAYOUT_TEXT),
        "no_version": ("catalog.kicad_not_installable", kicad_pcm.NEEDS_KICAD_TEXT.format(version="10.0")),
        "no_check": ("catalog.kicad_no_check", kicad_pcm.NO_CHECK_TEXT),
        "plugin": (
            "catalog.kicad_not_library",
            "This package is not a library, so the catalog leaves it to KiCad's Plugin and Content Manager.",
        ),
        "recorded": ("catalog.kicad_installed", "Demo Library is already installed in KiCad."),
        "folder": ("catalog.kicad_folder_exists", None),
        "space": ("catalog.no_space", None),
    }[case]
    return config, setup, installed, package, running, free, expected


REFUSALS = ("running", "unknown", "setup", "record", "no_version", "no_check", "plugin", "recorded", "folder", "space")


@pytest.mark.parametrize("case", REFUSALS)
def test_install_refusals(tmp_path, case):
    config, setup, installed, package, running, free, (code, text) = _refusal_case(tmp_path, case)
    third = tmp_path / "3rdparty"
    folder_before = _snapshot(third)
    record_before = _sha(config / "installed_packages.json")
    plan = pcm_ops.plan_install(setup, package, installed, running=running, free_space=free)
    assert [i.code for i in plan.refusals] == [code]
    assert all(i.severity is Severity.ERROR for i in plan.refusals)
    if text is not None:
        assert plan.refusals[0].text == text
    if case == "folder":
        assert plan.refusals[0].text.startswith(
            "KiCad's add-on folder already has a folder for Demo Library, but KiCad has no record of it. "
            "Open KiCad's Plugin and Content Manager first, or delete the folder "
        )
        assert "COM_GITHUB_ACME_DEMO-LIB" in plan.refusals[0].text
    if case == "space":
        assert plan.refusals[0].text.startswith("There is not enough free space on ")
        assert "Demo Library" in plan.refusals[0].text and "safety margin of 500 MB" in plan.refusals[0].text
    fetch = pcmfixtures.fake_fetch(tmp_path / "pkg.zip")
    assert pcm_ops.stage_install(plan, fetch=fetch) == plan.refusals[0]
    assert fetch.calls == []
    assert _snapshot(third) == folder_before
    assert _sha(config / "installed_packages.json") == record_before


def test_kicad_started_after_the_preview(tmp_path):
    config, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    staged = _staged(tmp_path, setup, package, installed)
    third = tmp_path / "3rdparty"
    record_before = _sha(config / "installed_packages.json")
    running = pcm_ops.apply_install(staged, running=lambda: ["kicad"], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code, i.text) for i in running] == [
        (Severity.ERROR, "catalog.kicad_running", pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad"))
    ]
    unknown = pcm_ops.apply_install(staged, running=lambda: None, backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in unknown] == [(Severity.ERROR, "catalog.kicad_unknown")]
    for kind in kicad_pcm.KINDS:
        assert not (third / kind / FOLDER).exists()
    assert _sha(config / "installed_packages.json") == record_before
    assert staged.tree.is_dir() and all((staged.tree / kind).is_dir() for kind in staged.kinds)
    assert not (tmp_path / "backups").exists()


def _fail_write(monkeypatch):
    failure = Issue(Severity.ERROR, "fs.write_failed", "Could not write the record: the disk is full")
    monkeypatch.setattr(kicad_pcm, "write_installed", lambda installed, entries: failure)
    return failure


def _fail_move(monkeypatch, number):
    """Make the number-th folder move fail (counted from 1), as if another program held a file."""
    real = pcm_ops._try_move
    calls = []

    def flaky(source, target):
        calls.append((source, target))
        if len(calls) == number:
            return PermissionError(13, "The file is in use")
        return real(source, target)

    monkeypatch.setattr(pcm_ops, "_try_move", flaky)
    return calls


@pytest.mark.parametrize("failure", ["record", "move"])
def test_rollback_when_the_record_write_fails(tmp_path, monkeypatch, failure):
    config, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    staged = _staged(tmp_path, setup, package, installed)
    tree_before = _snapshot(staged.tree)
    record_before = (config / "installed_packages.json").read_bytes()
    if failure == "record":
        written = _fail_write(monkeypatch)
    else:
        _fail_move(monkeypatch, 2)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    if failure == "record":
        assert issues == [written]
    else:
        assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.move_failed")]
    third = tmp_path / "3rdparty"
    for kind in kicad_pcm.KINDS:
        assert not (third / kind / FOLDER).exists(), kind
    assert _snapshot(staged.tree) == tree_before
    assert (config / "installed_packages.json").read_bytes() == record_before
    assert [p for p in (tmp_path / "backups").rglob("*") if p.is_file()]


def test_tables_are_never_written(tmp_path):
    config, package = _versions_world(tmp_path, pcm={"lib_auto_add": True, "lib_prefix": "PCM_"})
    watched = [config / name for name in WATCHED]
    before = [_sha(path) for path in watched]
    assert all(before)
    setup, installed = _locate(tmp_path)
    staged = _staged(tmp_path, setup, package, installed)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.code for i in issues] == ["catalog.kicad_added"]
    assert [_sha(path) for path in watched] == before


@pytest.mark.parametrize(
    "auto_add, tail",
    [
        (True, "KiCad adds its libraries to its library lists the next time it starts."),
        (False, "Your KiCad setting leaves add-on libraries out of its library lists, so add them there yourself."),
    ],
)
def test_success_text_follows_lib_auto_add(tmp_path, auto_add, tail):
    _, package = _versions_world(tmp_path, pcm={"lib_auto_add": auto_add})
    setup, installed = _locate(tmp_path)
    assert setup.lib_auto_add is auto_add
    staged = _staged(tmp_path, setup, package, installed)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code, i.text) for i in issues] == [
        (Severity.SUCCESS, "catalog.kicad_added", f"Added Demo Library 1.0 to KiCad's add-on folder. {tail}")
    ]


# -- plan 17-33: update the safe way (D-49) ------------------------------------

RENAMED = "Official (renamed)"  # a repository name of the old entry that the update keeps


def _addon_snapshot(third):
    """The add-on folder without the app's staging folder."""
    return {key: value for key, value in _snapshot(third).items() if not key.startswith(kicad_pcm.STAGING_FOLDER)}


def _update_world(
    tmp_path,
    *,
    old=("Demo",),
    new=("Demo",),
    pcm=None,
    pinned=False,
    repository_id=pcmfixtures.OFFICIAL_ID,
    repository_name=RENAMED,
    keep_package=None,
    keep_new=None,
    newest="1.1",
    record=True,
):
    """Demo Library 1.0 installed (record and folders); KiCad's list offers newest, whose zip is new.zip."""
    third = tmp_path / "3rdparty"
    tmp_path.mkdir(parents=True, exist_ok=True)
    old_files = pcmfixtures.library_files(IDENTIFIER, old, ("Demo",), marker="1.0")
    new_files = pcmfixtures.library_files(IDENTIFIER, new, ("Demo",), marker=newest)
    sha, size, install_size = pcmfixtures.make_pcm_zip(tmp_path / "new.zip", IDENTIFIER, new_files)
    versions = [pcmfixtures.version_entry("1.0", sha256="ab" * 32, size=10, install_size=10)]
    if newest != "1.0":
        extra = {"keep_on_update": keep_new} if keep_new else {}
        versions.append(pcmfixtures.version_entry(newest, sha256=sha, size=size, install_size=install_size, **extra))
    package = pcmfixtures.make_package(IDENTIFIER, versions=versions, keep_on_update=keep_package)
    entries = []
    if record:
        entries.append(
            pcmfixtures.installed_entry(
                package, "1.0", pinned=pinned, repository_id=repository_id, repository_name=repository_name, timestamp=STAMP
            )
        )
    config = pcmfixtures.make_kicad_config(
        tmp_path / "kicad", "10.0", third_party=third, installed=entries, pcm={} if pcm is None else pcm
    )
    (config / "sym-lib-table").write_text("(sym_lib_table\n)\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n)\n", encoding="utf-8")
    if record:
        pcmfixtures.place_folders(third, IDENTIFIER, old_files)
    return config, package, new_files


def _planned_update(tmp_path, package, running=lambda: []):
    setup, installed = _locate(tmp_path)
    return pcm_ops.plan_update(setup, package, installed, running=running, free_space=PLENTY)


def _staged_update(tmp_path, package):
    plan = _planned_update(tmp_path, package)
    assert plan.refusals == ()
    staged = pcm_ops.stage_update(plan, fetch=pcmfixtures.fake_fetch(tmp_path / "new.zip"))
    assert not isinstance(staged, Issue)
    return plan, staged


def test_update_end_to_end(tmp_path):
    config, package, new_files = _update_world(tmp_path)
    plan, staged = _staged_update(tmp_path, package)
    assert plan.install.version == "1.1" and plan.installed.version == "1.0"
    assert (plan.identifier, plan.folder_id, plan.name) == (IDENTIFIER, FOLDER, "Demo Library")
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP + 60)
    assert [(i.severity, i.code) for i in issues] == [(Severity.SUCCESS, "catalog.kicad_updated")]
    third = tmp_path / "3rdparty"
    expected = tmp_path / "expected"
    pcmfixtures.place_folders(expected, IDENTIFIER, new_files)
    for kind in kicad_pcm.LIBRARY_KINDS:
        assert _snapshot(third / kind / FOLDER) == _snapshot(expected / kind / FOLDER), kind
    (entry,) = json.loads((config / "installed_packages.json").read_bytes())["packages"]
    assert entry["current_version"] == "1.1"
    assert entry["pinned"] is False
    assert entry["repository_id"] == pcmfixtures.OFFICIAL_ID
    assert entry["repository_name"] == RENAMED
    assert entry["install_timestamp"] == STAMP + 60
    assert [p for p in (tmp_path / "backups").rglob("*") if p.is_file()]
    assert not (third / kicad_pcm.STAGING_FOLDER).exists()  # emptied, so dropped (finding 8)


@pytest.mark.parametrize(
    "new, added, removed, counts",
    [
        (("Demo", "New"), ("PCM_New",), ("PCM_Old",), "1 library added, 1 removed"),
        (("Demo", "New", "Extra"), ("PCM_Extra", "PCM_New"), ("PCM_Old",), "2 libraries added, 1 removed"),
        (("Demo", "Old"), (), (), "0 libraries added, 0 removed"),
    ],
)
def test_update_lists_libraries_added_and_removed(tmp_path, new, added, removed, counts):
    _, package, _ = _update_world(tmp_path, old=("Demo", "Old"), new=new)
    plan, staged = _staged_update(tmp_path, package)
    assert (plan.old_symbols, plan.old_footprints) == (("Demo", "Old"), ("Demo",))
    changes = pcm_ops.update_changes(plan, staged)
    assert (changes.added_symbols, changes.removed_symbols) == (added, removed)
    assert (changes.added_footprints, changes.removed_footprints) == ((), ())
    assert (changes.added, changes.removed) == (added, removed)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.text for i in issues] == [
        f"Updated Demo Library to 1.1: {counts}. KiCad sees the new version the next time it starts."
    ]


KEEPS_FILES = (
    "This library asks KiCad to keep some of your files when it updates, which the app does not do. "
    "Update it with KiCad's Plugin and Content Manager."
)
UPDATE_REFUSALS = {
    "not_recorded": (
        {"record": False},
        "catalog.kicad_not_installed",
        "Demo Library is not installed in KiCad, so there is nothing to update.",
    ),
    "pinned": (
        {"pinned": True},
        "catalog.kicad_pinned",
        "Demo Library is pinned in KiCad, so the app does not update it. "
        "Unpin it in KiCad's Plugin and Content Manager to update it here.",
    ),
    "other_repository": (
        {"repository_id": "0123456789abcdef", "repository_name": "Acme add-ons"},
        "catalog.kicad_other_repository",
        "Demo Library was installed from Acme add-ons. Update it with KiCad's Plugin and Content Manager.",
    ),
    "current": ({"newest": "1.0"}, "catalog.kicad_current", None),
    "keep_package": ({"keep_package": ["^symbols/"]}, "catalog.kicad_keeps_files", KEEPS_FILES),
    "keep_version": ({"keep_new": ["^footprints/"]}, "catalog.kicad_keeps_files", KEEPS_FILES),
    "running": ({}, "catalog.kicad_running", pcm_ops.KICAD_RUNNING_TEXT.format(names="eeschema")),
    "unknown": ({}, "catalog.kicad_unknown", pcm_ops.KICAD_UNKNOWN_TEXT),
}


@pytest.mark.parametrize("case", list(UPDATE_REFUSALS))
def test_update_refusals(tmp_path, case):
    world, code, text = UPDATE_REFUSALS[case]
    config, package, _ = _update_world(tmp_path, **world)
    running = {"running": lambda: ["eeschema"], "unknown": lambda: None}.get(case, lambda: [])
    third = tmp_path / "3rdparty"
    folders_before, record_before = _snapshot(third), _sha(config / "installed_packages.json")
    plan = _planned_update(tmp_path, package, running=running)
    assert [i.code for i in plan.refusals] == [code]
    if text is not None:
        assert plan.refusals[0].text == text
    fetch = pcmfixtures.fake_fetch(tmp_path / "new.zip")
    assert pcm_ops.stage_update(plan, fetch=fetch) == plan.refusals[0]
    assert fetch.calls == []
    assert _snapshot(third) == folders_before
    assert _sha(config / "installed_packages.json") == record_before


@pytest.mark.parametrize("names, code", [(["kicad"], "catalog.kicad_running"), (None, "catalog.kicad_unknown")])
def test_update_refused_when_kicad_runs_at_apply(tmp_path, names, code):
    config, package, _ = _update_world(tmp_path)
    plan, staged = _staged_update(tmp_path, package)
    third = tmp_path / "3rdparty"
    folders_before, record_before = _addon_snapshot(third), _sha(config / "installed_packages.json")
    tree_before = _snapshot(staged.tree)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: names, backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, code)]
    assert _addon_snapshot(third) == folders_before
    assert _sha(config / "installed_packages.json") == record_before
    assert _snapshot(staged.tree) == tree_before
    assert not (tmp_path / "backups").exists()


@pytest.mark.parametrize("failure", ["move", "record"])
def test_update_rollback(tmp_path, monkeypatch, failure):
    config, package, _ = _update_world(tmp_path, old=("Demo", "Old"), new=("Demo", "New"))
    plan, staged = _staged_update(tmp_path, package)
    third = tmp_path / "3rdparty"
    folders_before = _addon_snapshot(third)
    record_before = (config / "installed_packages.json").read_bytes()
    tree_before = _snapshot(staged.tree)
    if failure == "record":
        written = _fail_write(monkeypatch)
    else:
        real = pcm_ops._try_move

        def flaky(source, target):
            if source == staged.tree / "footprints":  # the second kind moved in
                return PermissionError(13, "The file is in use")
            return real(source, target)

        monkeypatch.setattr(pcm_ops, "_try_move", flaky)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    if failure == "record":
        assert issues == [written]
    else:
        assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.move_failed")]
    assert _addon_snapshot(third) == folders_before  # 1.0 exactly in place (D-49)
    assert (config / "installed_packages.json").read_bytes() == record_before
    assert staged.folder.parent == third / kicad_pcm.STAGING_FOLDER
    assert _snapshot(staged.tree) == tree_before  # the staged 1.1 is kept for discard
    assert [p.name for p in staged.folder.iterdir()] == ["tree"]


def test_update_never_deletes_first(tmp_path, monkeypatch):
    _, package, _ = _update_world(tmp_path)
    plan, staged = _staged_update(tmp_path, package)
    third = tmp_path / "3rdparty"
    events = []
    real_move, real_remove, real_write = pcm_ops._try_move, pcm_ops._remove, kicad_pcm.write_installed

    def move(source, target):
        if target.parent == staged.folder and target.name.startswith("old-"):
            events.append(("aside", target.name))
        elif source.parent == staged.tree:
            events.append(("in", source.name))
        else:
            events.append(("other", str(target)))
        return real_move(source, target)

    def remove(folder, inside):
        events.append(("delete", folder))
        return real_remove(folder, inside)

    def write(installed, entries):
        events.append(("write", len(entries)))
        return real_write(installed, entries)

    monkeypatch.setattr(pcm_ops, "_try_move", move)
    monkeypatch.setattr(pcm_ops, "_remove", remove)
    monkeypatch.setattr(kicad_pcm, "write_installed", write)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.code for i in issues] == ["catalog.kicad_updated"]
    kinds = [event[0] for event in events]
    assert kinds == ["aside"] * 4 + ["in"] * 4 + ["write", "delete"]
    assert sorted(name for kind, name in events if kind == "aside") == [f"old-{k}" for k in sorted(kicad_pcm.LIBRARY_KINDS)]
    assert events[-1] == ("delete", staged.folder)
    assert not staged.folder.exists()
    assert (third / "resources" / FOLDER / "version.txt").read_text() == "1.1"


# -- plan 17-33: remove, reinstall, discard, staging cleanup, the clash maps ----

NEIGHBOUR = "com.github.acme.other-lib"
NEIGHBOUR_FOLDER = "com_github_acme_other-lib"


def _make_link(target, link):
    """A symbolic link where the platform allows it, else a directory junction (Windows)."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    import _winapi

    _winapi.CreateJunction(str(target), str(link))


def _remove_world(tmp_path, *, pcm=None, package_type="library", repository_id=pcmfixtures.OFFICIAL_ID, folders=True):
    """Demo Library 1.0 and a neighbour package recorded and unpacked in the add-on folder."""
    third = tmp_path / "3rdparty"
    package = pcmfixtures.make_package(
        IDENTIFIER, versions=[pcmfixtures.version_entry("1.0", sha256="ab" * 32)], package_type=package_type
    )
    neighbour = pcmfixtures.make_package(
        NEIGHBOUR, name="Other Library", versions=[pcmfixtures.version_entry("2.0", sha256="ab" * 32)]
    )
    entries = [
        pcmfixtures.installed_entry(package, "1.0", repository_id=repository_id, repository_name="Acme add-ons" if repository_id != pcmfixtures.OFFICIAL_ID else "KiCad official repository"),
        pcmfixtures.installed_entry(neighbour, "2.0"),
    ]
    config = pcmfixtures.make_kicad_config(tmp_path / "kicad", "10.0", third_party=third, installed=entries, pcm={} if pcm is None else pcm)
    (config / "sym-lib-table").write_text("(sym_lib_table\n)\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n)\n", encoding="utf-8")
    if folders:
        pcmfixtures.place_folders(third, IDENTIFIER, pcmfixtures.library_files(IDENTIFIER))
    pcmfixtures.place_folders(third, NEIGHBOUR, pcmfixtures.library_files(NEIGHBOUR, ("Other",), ("Other",)))
    return config


@pytest.mark.parametrize(
    "auto_remove, tail",
    [
        (True, "KiCad drops its libraries from its library lists the next time it starts."),
        (False, "Your KiCad setting keeps their rows in its library lists, so remove them there yourself."),
    ],
)
def test_remove_end_to_end(tmp_path, auto_remove, tail):
    config = _remove_world(tmp_path, pcm={"lib_auto_remove": auto_remove})
    third = tmp_path / "3rdparty"
    neighbour_before = {kind: _snapshot(third / kind / NEIGHBOUR_FOLDER) for kind in kicad_pcm.LIBRARY_KINDS}
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    assert plan.refusals == ()
    assert (plan.identifier, plan.folder_id, plan.name, plan.version) == (IDENTIFIER, FOLDER, "Demo Library", "1.0")
    assert plan.folders == tuple(third / kind / FOLDER for kind in ("footprints", "3dmodels", "symbols", "resources"))
    assert (plan.symbol_names, plan.footprint_names) == (("PCM_Demo",), ("PCM_Demo",))
    assert plan.size_bytes == sum(p.stat().st_size for folder in plan.folders for p in folder.rglob("*") if p.is_file())
    assert plan.auto_remove is auto_remove
    issues = pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups")
    assert [(i.severity, i.code, i.text) for i in issues] == [
        (Severity.SUCCESS, "catalog.kicad_removed", f"Removed Demo Library from KiCad's add-on folder. {tail}")
    ]
    for kind in kicad_pcm.KINDS:
        assert not (third / kind / FOLDER).exists(), kind
    assert {kind: _snapshot(third / kind / NEIGHBOUR_FOLDER) for kind in kicad_pcm.LIBRARY_KINDS} == neighbour_before
    data = json.loads((config / "installed_packages.json").read_bytes())
    assert [entry["package"]["identifier"] for entry in data["packages"]] == [NEIGHBOUR]
    assert [p for p in (tmp_path / "backups").rglob("*") if p.is_file()]
    assert not (third / kicad_pcm.STAGING_FOLDER).exists()  # emptied, so dropped (finding 8)


REMOVE_REFUSALS = {
    "not_recorded": ({}, "com.github.acme.missing", "catalog.kicad_not_installed"),
    "plugin": ({"package_type": "plugin"}, IDENTIFIER, "catalog.kicad_not_library"),
    "other_repository": ({"repository_id": "0123456789abcdef"}, IDENTIFIER, "catalog.kicad_other_repository"),
    "running": ({}, IDENTIFIER, "catalog.kicad_running"),
    "unknown": ({}, IDENTIFIER, "catalog.kicad_unknown"),
}


@pytest.mark.parametrize("case", list(REMOVE_REFUSALS))
def test_remove_refusals(tmp_path, case):
    world, identifier, code = REMOVE_REFUSALS[case]
    config = _remove_world(tmp_path, **world)
    third = tmp_path / "3rdparty"
    before, record_before = _snapshot(third), _sha(config / "installed_packages.json")
    running = {"running": lambda: ["pcbnew"], "unknown": lambda: None}.get(case, lambda: [])
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, identifier, installed, running=running)
    assert [i.code for i in plan.refusals] == [code]
    if case == "not_recorded":
        assert plan.refusals[0].text == "com.github.acme.missing is not installed in KiCad, so there is nothing to remove."
    if case == "other_repository":
        assert plan.refusals[0].text == (
            "Demo Library was installed from Acme add-ons. Remove it with KiCad's Plugin and Content Manager."
        )
    assert pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups") == [plan.refusals[0]]
    assert _snapshot(third) == before
    assert _sha(config / "installed_packages.json") == record_before


@pytest.mark.parametrize("names, code", [(["kicad"], "catalog.kicad_running"), (None, "catalog.kicad_unknown")])
def test_remove_refused_when_kicad_runs_at_apply(tmp_path, names, code):
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    before, record_before = _snapshot(third), _sha(config / "installed_packages.json")
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    assert plan.refusals == ()
    issues = pcm_ops.apply_remove(plan, running=lambda: names, backup_root=tmp_path / "backups")
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, code)]
    assert _snapshot(third) == before  # nothing set aside
    assert _sha(config / "installed_packages.json") == record_before


def test_remove_never_follows_a_link(tmp_path):
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_text("not KiCad's", encoding="utf-8")
    shutil.rmtree(third / "3dmodels" / FOLDER)
    _make_link(elsewhere, third / "3dmodels" / FOLDER)
    record_before = _sha(config / "installed_packages.json")
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    assert [i.code for i in plan.refusals] == ["catalog.kicad_link"]
    assert third / "3dmodels" / FOLDER not in plan.folders
    assert pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups") == [plan.refusals[0]]
    assert (elsewhere / "keep.txt").read_text(encoding="utf-8") == "not KiCad's"
    assert os.path.lexists(third / "3dmodels" / FOLDER)
    assert (third / "symbols" / FOLDER).is_dir()
    assert _sha(config / "installed_packages.json") == record_before


def test_remove_restores_on_failure(tmp_path, monkeypatch):
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    before = _addon_snapshot(third)
    record_before = (config / "installed_packages.json").read_bytes()
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    written = _fail_write(monkeypatch)
    issues = pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups")
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.kicad_remove_failed"), (written.severity, written.code)]
    assert issues[0].text.startswith("Could not remove Demo Library: ")
    assert issues[0].text.endswith("KiCad's record of it was kept.")
    assert _addon_snapshot(third) == before
    assert (config / "installed_packages.json").read_bytes() == record_before


def test_remove_restores_when_a_folder_cannot_be_set_aside(tmp_path, monkeypatch):
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    before = _addon_snapshot(third)
    record_before = (config / "installed_packages.json").read_bytes()
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    _fail_move(monkeypatch, 3)
    issues = pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups")
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.kicad_remove_failed")]
    assert issues[0].text.endswith("KiCad's record of it was kept.")
    assert _addon_snapshot(third) == before
    assert (config / "installed_packages.json").read_bytes() == record_before


def _reinstall_world(tmp_path, *, folders=False):
    """Demo Library recorded at 1.0 (pinned, renamed repository) with its folders gone; the list offers 1.0 and 1.1."""
    third = tmp_path / "3rdparty"
    tmp_path.mkdir(parents=True, exist_ok=True)
    sha, size, install_size = pcmfixtures.make_pcm_zip(
        tmp_path / "new.zip", IDENTIFIER, pcmfixtures.library_files(IDENTIFIER, marker="1.1")
    )
    package = pcmfixtures.make_package(
        IDENTIFIER,
        versions=[
            pcmfixtures.version_entry("1.0", sha256="ab" * 32, size=10, install_size=10),
            pcmfixtures.version_entry("1.1", sha256=sha, size=size, install_size=install_size),
        ],
    )
    entry = pcmfixtures.installed_entry(package, "1.0", pinned=True, repository_name=RENAMED, timestamp=STAMP)
    config = pcmfixtures.make_kicad_config(tmp_path / "kicad", "10.0", third_party=third, installed=[entry], pcm={})
    if folders:
        pcmfixtures.place_folders(third, IDENTIFIER, pcmfixtures.library_files(IDENTIFIER))
    return config, package


def test_reinstall(tmp_path):
    config, package = _reinstall_world(tmp_path)
    setup, installed = _locate(tmp_path)
    plain = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert [i.code for i in plain.refusals] == ["catalog.kicad_installed"]
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY, reinstall=True)
    assert plan.refusals == () and plan.reinstall and plan.version == "1.1"
    staged = pcm_ops.stage_install(plan, fetch=pcmfixtures.fake_fetch(tmp_path / "new.zip"))
    assert not isinstance(staged, Issue)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP + 9)
    assert [(i.severity, i.code, i.text) for i in issues] == [
        (
            Severity.SUCCESS,
            "catalog.kicad_reinstalled",
            "Reinstalled Demo Library 1.1 in KiCad's add-on folder. "
            "KiCad adds its libraries to its library lists the next time it starts.",
        )
    ]
    (entry,) = json.loads((config / "installed_packages.json").read_bytes())["packages"]
    assert entry["current_version"] == "1.1" and entry["install_timestamp"] == STAMP + 9
    assert entry["pinned"] is True
    assert (entry["repository_id"], entry["repository_name"]) == (pcmfixtures.OFFICIAL_ID, RENAMED)
    assert (tmp_path / "3rdparty" / "resources" / FOLDER / "version.txt").read_text() == "1.1"


def test_reinstall_is_refused_while_a_folder_is_there(tmp_path):
    _, package = _reinstall_world(tmp_path, folders=True)
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY, reinstall=True)
    assert [(i.code, i.text) for i in plan.refusals] == [
        ("catalog.kicad_present", "The folders of Demo Library are still in KiCad's add-on folder, so there is nothing to reinstall.")
    ]


def test_discard_and_clean(tmp_path, monkeypatch):
    _, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    staging = tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER
    staged = _staged(tmp_path, setup, package, installed)
    outside = tmp_path / "outside" / staged.folder.name
    outside.mkdir(parents=True)
    refused = pcm_ops.discard(replace(staged, folder=outside))
    assert refused is not None and refused.code == "fs.remove_outside"
    assert outside.is_dir()
    assert pcm_ops.discard(staged) is None
    assert not staged.folder.exists() and not staging.exists()  # emptied, so dropped (finding 8)

    # the staged 1.1 left by a rolled-back update (test_update_rollback) is discarded the same way
    world = tmp_path / "update"
    _, update_package, _ = _update_world(world)
    plan, update_staged = _staged_update(world, update_package)
    _fail_write(monkeypatch)
    assert [i.code for i in pcm_ops.apply_update(update_staged, plan, running=lambda: [], backup_root=world / "backups")] == ["fs.write_failed"]
    assert update_staged.tree.is_dir()
    assert pcm_ops.discard(update_staged) is None
    assert not update_staged.folder.exists()

    # leftovers older than an hour go, a younger one stays
    old, young = staging / "old.0000", staging / "young.0000"
    for folder in (old, young):
        (folder / "tree").mkdir(parents=True)
    hours_ago = time.time() - 2 * 3600
    os.utime(old, (hours_ago, hours_ago))
    assert pcm_ops.clean_staging(tmp_path / "3rdparty") == []
    assert not old.exists() and young.is_dir()
    assert pcm_ops.clean_staging(tmp_path / "3rdparty", older_than_s=0.0, now=lambda: time.time() + 10) == []
    assert not young.exists()
    assert pcm_ops.clean_staging(tmp_path / "nowhere") == []


def test_stage_install_cleans_old_leftovers_first(tmp_path):
    _, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    leftover = tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER / "com_github_acme_demo-lib.dead"
    (leftover / "tree").mkdir(parents=True)
    hours_ago = time.time() - 2 * 3600
    os.utime(leftover, (hours_ago, hours_ago))
    staged = _staged(tmp_path, setup, package, installed)
    assert not leftover.exists() and staged.folder.is_dir()


def test_stage_install_passes_the_clash_maps(tmp_path):
    _, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    plain = _staged(tmp_path, setup, package, installed)
    assert plain.names.collisions == ()
    assert (plain.names.symbols, plain.names.footprints) == (("PCM_Demo",), ("PCM_Demo",))
    pcm_ops.discard(plain)
    staged = _staged(
        tmp_path, setup, package, installed, stock_sym={"PCM_Demo"}, own={"PCM_Demo": "your Custom libraries"}
    )
    assert staged.names.collisions == (
        validate.Collision("PCM_Demo", validate.KIND_SYMBOL, validate.CLASHES_STOCK),
        validate.Collision("PCM_Demo", validate.KIND_FOOTPRINT, "your Custom libraries"),
    )
    assert (staged.symbol_names, staged.footprint_names) == (("Demo",), ("Demo",))  # nothing renamed
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.code for i in issues] == ["catalog.kicad_added"]
    assert (tmp_path / "3rdparty" / "symbols" / FOLDER / "Demo.kicad_sym").is_file()


def test_no_table_is_written_by_update_reinstall_or_remove(tmp_path):
    config, package, _ = _update_world(tmp_path, pcm={"lib_auto_add": True, "lib_auto_remove": True})
    watched = [config / name for name in WATCHED]
    (config / "kicad.json").write_text('{"pcm": {"lib_auto_add": true}}\n', encoding="utf-8")
    before = [_sha(path) for path in watched]
    assert all(before)
    plan, staged = _staged_update(tmp_path, package)
    assert [i.code for i in pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "b")] == ["catalog.kicad_updated"]
    setup, installed = _locate(tmp_path)
    removal = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    assert [i.code for i in pcm_ops.apply_remove(removal, running=lambda: [], backup_root=tmp_path / "b")] == ["catalog.kicad_removed"]
    assert [_sha(path) for path in watched] == before

    world = tmp_path / "reinstall"
    config, package = _reinstall_world(world)
    (config / "sym-lib-table").write_text("(sym_lib_table\n)\n", encoding="utf-8")
    (config / "fp-lib-table").write_text("(fp_lib_table\n)\n", encoding="utf-8")
    (config / "kicad.json").write_text('{"pcm": {"lib_auto_add": true}}\n', encoding="utf-8")
    watched = [config / name for name in WATCHED]
    before = [_sha(path) for path in watched]
    setup, installed = _locate(world)
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY, reinstall=True)
    staged = pcm_ops.stage_install(plan, fetch=pcmfixtures.fake_fetch(world / "new.zip"))
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=world / "b", now=lambda: STAMP)
    assert [i.code for i in issues] == ["catalog.kicad_reinstalled"]
    assert [_sha(path) for path in watched] == before


# -- plan 17-39: the empty staging folder (finding 8, D-43) and the KiCad-open refusal (finding 10b) ------------


def _staging(base):
    return base / "3rdparty" / kicad_pcm.STAGING_FOLDER


def test_staging_folder_is_dropped_when_empty(tmp_path):
    # an install, an update, a remove and a discard leave no empty staging folder behind
    work = tmp_path / "install"
    _, package = _versions_world(work)
    setup, installed = _locate(work)
    staged = _staged(work, setup, package, installed)
    assert _staging(work).is_dir()
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=work / "backups")
    assert [i.severity for i in issues] == [Severity.SUCCESS] and not _staging(work).exists()

    work = tmp_path / "update"
    _, update_package, _ = _update_world(work)
    plan, staged = _staged_update(work, update_package)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=work / "backups")
    assert issues[0].severity is Severity.SUCCESS and not _staging(work).exists()

    work = tmp_path / "remove"
    _remove_world(work)
    setup, installed = _locate(work)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    issues = pcm_ops.apply_remove(plan, running=lambda: [], backup_root=work / "backups")
    assert issues[0].severity is Severity.SUCCESS and not _staging(work).exists()

    work = tmp_path / "discard"
    _, package = _versions_world(work)
    setup, installed = _locate(work)
    staged = _staged(work, setup, package, installed)
    assert pcm_ops.discard(staged) is None and not _staging(work).exists()

    # a download that failed, and one that was stopped
    for name, code in (("failed", "catalog.download_offline"), ("stopped", "catalog.download_stopped")):
        work = tmp_path / name
        _, package = _versions_world(work)
        setup, installed = _locate(work)
        plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
        issue = Issue(Severity.ERROR, code, "The download did not finish.")
        assert pcm_ops.stage_install(plan, fetch=lambda url, dest, **kw: issue) is issue
        assert not _staging(work).exists(), name

    # clean_staging drops it once its old leftover is gone; a younger leftover of another app copy keeps it
    work = tmp_path / "clean"
    staging = _staging(work)
    old = staging / "old.0000"
    (old / "tree").mkdir(parents=True)
    hours_ago = time.time() - 2 * 3600
    os.utime(old, (hours_ago, hours_ago))
    assert pcm_ops.clean_staging(work / "3rdparty") == [] and not staging.exists()
    young = staging / "young.0000"
    (young / "tree" / "symbols").mkdir(parents=True)
    assert pcm_ops.clean_staging(work / "3rdparty") == []
    pcm_ops.drop_empty_staging(work / "3rdparty")
    assert young.is_dir() and (young / "tree" / "symbols").is_dir()

    # a link or junction named like the staging folder is never followed and never removed
    work = tmp_path / "junction"
    target = work / "elsewhere"
    target.mkdir(parents=True)
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    (work / "3rdparty").mkdir()
    _make_link(target, _staging(work))
    pcm_ops.drop_empty_staging(work / "3rdparty")
    assert pcm_ops.clean_staging(work / "3rdparty") == []
    assert os.path.lexists(_staging(work)) and (target / "keep.txt").read_text(encoding="utf-8") == "keep"
    (target / "keep.txt").unlink()  # even an empty folder behind the link stays
    pcm_ops.drop_empty_staging(work / "3rdparty")
    assert os.path.lexists(_staging(work)) and target.is_dir()
    pcm_ops.drop_empty_staging(tmp_path / "nowhere")  # no add-on folder: nothing happens


def test_kicad_open_refusal_names_no_process():
    assert pcm_ops.KICAD_RUNNING_TEXT == (
        "KiCad is open. Close KiCad, then try again: it keeps its own list of installed add-ons and would undo this change."
    )
    issue, names = pcm_ops._kicad_state(lambda: ["kicad", "pcbnew"])
    assert issue.code == "catalog.kicad_running" and issue.text == pcm_ops.KICAD_RUNNING_TEXT and "(" not in issue.text
    assert names == ("kicad", "pcbnew")  # the names stay for the callers that log them


# -- WR-02: a package with no library content is refused before any write ----------

EMPTY_PACKAGE = {"metadata.json": json.dumps({"identifier": IDENTIFIER}).encode("utf-8")}


def test_install_of_a_package_with_no_library_content_is_refused(tmp_path):
    config, package = _versions_world(tmp_path, files=EMPTY_PACKAGE)
    setup, installed = _locate(tmp_path)
    record_before = (config / "installed_packages.json").read_bytes()
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert plan.refusals == ()
    staged = pcm_ops.stage_install(plan, fetch=pcmfixtures.fake_fetch(tmp_path / "pkg.zip"))
    assert isinstance(staged, Issue) and staged.code == "catalog.zip_no_library"
    third = tmp_path / "3rdparty"
    assert not any((third / kind).exists() for kind in kicad_pcm.KINDS)
    assert not (third / kicad_pcm.STAGING_FOLDER).exists()
    assert (config / "installed_packages.json").read_bytes() == record_before


@pytest.mark.parametrize("kinds", [(), ("resources",)])
def test_apply_install_refuses_a_staged_download_with_no_library_folder(tmp_path, kinds):
    """The second layer: a Staged with no library kind never writes KiCad's record."""
    config, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    staged = replace(_staged(tmp_path, setup, package, installed), kinds=kinds)
    record_before = (config / "installed_packages.json").read_bytes()
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.zip_no_library")]
    third = tmp_path / "3rdparty"
    assert not any((third / kind / FOLDER).exists() for kind in kicad_pcm.KINDS)
    assert (config / "installed_packages.json").read_bytes() == record_before
    assert staged.tree.is_dir()  # a refused apply keeps the staged download for discard


def test_update_to_a_package_with_no_library_content_is_refused(tmp_path):
    config, package, _ = _update_world(tmp_path)
    pcmfixtures.make_pcm_zip(tmp_path / "new.zip", IDENTIFIER, EMPTY_PACKAGE)
    third = tmp_path / "3rdparty"
    folders_before, record_before = _addon_snapshot(third), (config / "installed_packages.json").read_bytes()
    plan = _planned_update(tmp_path, package)
    staged = pcm_ops.stage_update(plan, fetch=pcmfixtures.fake_fetch(tmp_path / "new.zip"))
    assert isinstance(staged, Issue) and staged.code == "catalog.zip_no_library"
    assert _addon_snapshot(third) == folders_before
    assert (config / "installed_packages.json").read_bytes() == record_before


@pytest.mark.parametrize("kinds", [(), ("resources",)])
def test_apply_update_never_removes_the_installed_libraries_for_an_empty_package(tmp_path, kinds):
    config, package, _ = _update_world(tmp_path)
    plan, staged = _staged_update(tmp_path, package)
    staged = replace(staged, kinds=kinds)
    third = tmp_path / "3rdparty"
    folders_before, record_before = _addon_snapshot(third), (config / "installed_packages.json").read_bytes()
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.zip_no_library")]
    assert _addon_snapshot(third) == folders_before  # 1.0 stays in place
    assert (config / "installed_packages.json").read_bytes() == record_before


# -- WR-03: Remove acts only on a valid identifier's folders inside KiCad's add-on folder -------


def _victim(tmp_path):
    """A folder outside KiCad's add-on folder that holds a library file and must survive."""
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "Keep.kicad_sym").write_text("(kicad_symbol_lib)\n", encoding="utf-8")
    return victim


def _bad_record_world(tmp_path, identifier):
    third = tmp_path / "3rdparty"
    package = pcmfixtures.make_package(identifier, versions=[pcmfixtures.version_entry("1.0", sha256="ab" * 32)])
    entry = pcmfixtures.installed_entry(package, "1.0")
    config = pcmfixtures.make_kicad_config(tmp_path / "kicad", "10.0", third_party=third, installed=[entry], pcm={})
    for kind in kicad_pcm.LIBRARY_KINDS:
        (third / kind).mkdir(parents=True, exist_ok=True)
    return config


@pytest.mark.parametrize("bad", ["absolute", "..", "../victim", "a/b", "a\\b", "C:victim", "-x"])
def test_remove_refuses_a_record_identifier_that_is_no_folder_name(tmp_path, bad):
    victim = _victim(tmp_path)
    identifier = str(victim) if bad == "absolute" else bad
    config = _bad_record_world(tmp_path, identifier)
    record_before = _sha(config / "installed_packages.json")
    setup, installed = _locate(tmp_path)
    assert identifier in [item.identifier for item in installed.packages]
    plan = pcm_ops.plan_remove(setup, identifier, installed, running=lambda: [])
    assert [i.code for i in plan.refusals] == ["catalog.bad_identifier"]
    assert "Plugin and Content Manager" in plan.refusals[0].text and "nothing was removed" in plan.refusals[0].text
    assert plan.folders == () and plan.size_bytes == 0 and plan.symbol_names == ()
    assert pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups") == [plan.refusals[0]]
    # a plan built by hand without the refusal is refused again at the apply
    forged = replace(plan, refusals=(), folders=(victim,))
    issues = pcm_ops.apply_remove(forged, running=lambda: [], backup_root=tmp_path / "backups")
    assert [i.code for i in issues] == ["catalog.bad_identifier"]
    assert (victim / "Keep.kicad_sym").is_file()
    assert _sha(config / "installed_packages.json") == record_before


def test_remove_refuses_a_kind_folder_that_leads_outside_the_add_on_folder(tmp_path):
    """A junction or link in place of <3rdparty>/symbols must not let Remove reach another folder."""
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    outside = tmp_path / "outside"
    (outside / FOLDER).mkdir(parents=True)
    (outside / FOLDER / "Keep.kicad_sym").write_text("(kicad_symbol_lib)\n", encoding="utf-8")
    shutil.rmtree(third / "symbols")
    _make_link(outside, third / "symbols")
    record_before = _sha(config / "installed_packages.json")
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    assert [i.code for i in plan.refusals] == ["catalog.kicad_outside"]
    assert all(folder.parent.name != "symbols" for folder in plan.folders)
    assert pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups") == [plan.refusals[0]]
    forged = replace(plan, refusals=())
    issues = pcm_ops.apply_remove(forged, running=lambda: [], backup_root=tmp_path / "backups")
    assert [i.code for i in issues] == ["catalog.kicad_outside"]
    assert (outside / FOLDER / "Keep.kicad_sym").is_file()
    assert (third / "footprints" / FOLDER).is_dir()  # nothing of the package was moved either
    assert _sha(config / "installed_packages.json") == record_before


def test_library_names_and_presence_never_read_outside_the_add_on_folder(tmp_path):
    victim = _victim(tmp_path)
    third = tmp_path / "3rdparty"
    (third / "symbols").mkdir(parents=True)
    assert kicad_pcm.library_names(third, str(victim)) == ((), ())
    assert kicad_pcm.library_names(third, "../victim") == ((), ())
    config = _bad_record_world(tmp_path, str(victim))
    setup, installed = _locate(tmp_path)
    (record,) = installed.packages
    assert record.present is False


# -- WR-04: a move that cannot be undone is reported, and the old version is never deleted for it -------


def _fail_undo(monkeypatch, stuck):
    """Fail every move whose source is stuck (the move back of an undo), as if a file there were locked."""
    real = pcm_ops._try_move

    def flaky(source, target):
        if source == stuck:
            return PermissionError(13, "The file is in use")
        return real(source, target)

    monkeypatch.setattr(pcm_ops, "_try_move", flaky)


def test_add_reports_a_folder_it_could_not_take_back(tmp_path, monkeypatch):
    config, package = _versions_world(tmp_path)
    setup, installed = _locate(tmp_path)
    staged = _staged(tmp_path, setup, package, installed)
    record_before = (config / "installed_packages.json").read_bytes()
    third = tmp_path / "3rdparty"
    stuck = third / "symbols" / FOLDER
    written = _fail_write(monkeypatch)
    _fail_undo(monkeypatch, stuck)
    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.undo_failed"), (written.severity, written.code)]
    text = issues[0].text
    assert text.startswith(written.text)  # the cause comes first
    assert stuck.as_posix() in text and "no record" in text
    assert stuck.is_dir()  # really left behind: the report is the only trace of it
    assert not (third / "footprints" / FOLDER).exists()  # every other move was undone
    assert (config / "installed_packages.json").read_bytes() == record_before


def test_update_reports_an_old_folder_it_could_not_put_back_and_keeps_it(tmp_path, monkeypatch):
    config, package, _ = _update_world(tmp_path)
    plan, staged = _staged_update(tmp_path, package)
    third = tmp_path / "3rdparty"
    record_before = (config / "installed_packages.json").read_bytes()
    kept = staged.folder / "old-symbols"
    real_move, real_write = pcm_ops._try_move, kicad_pcm.write_installed
    written = _fail_write(monkeypatch)
    _fail_undo(monkeypatch, kept)
    issues = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.ERROR, "catalog.undo_failed"), (written.severity, written.code)]
    text = issues[0].text
    assert text.startswith(written.text)
    assert (third / "symbols" / FOLDER).as_posix() in text and staged.folder.as_posix() in text
    assert (kept / "Demo.kicad_sym").is_file()
    assert (config / "installed_packages.json").read_bytes() == record_before
    # only the two stand-ins go (monkeypatch.undo would also undo the isolation fixtures)
    monkeypatch.setattr(pcm_ops, "_try_move", real_move)
    monkeypatch.setattr(kicad_pcm, "write_installed", real_write)
    # the kept copy outlives the cleanup of old leftovers and a Discard, and the download is not used again
    pcm_ops.clean_staging(third, older_than_s=0)
    assert (kept / "Demo.kicad_sym").is_file()
    issue = pcm_ops.discard(staged)
    assert isinstance(issue, Issue) and issue.code == "catalog.kicad_kept" and staged.folder.as_posix() in issue.text
    assert (kept / "Demo.kicad_sym").is_file()
    again = pcm_ops.apply_update(staged, plan, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [i.code for i in again] == ["catalog.kicad_kept"]
    assert (kept / "Demo.kicad_sym").is_file()
    assert (config / "installed_packages.json").read_bytes() == record_before


def test_remove_reports_a_folder_it_could_not_put_back_after_a_failed_set_aside(tmp_path, monkeypatch):
    config = _remove_world(tmp_path)
    third = tmp_path / "3rdparty"
    setup, installed = _locate(tmp_path)
    plan = pcm_ops.plan_remove(setup, IDENTIFIER, installed, running=lambda: [])
    real = pcm_ops._try_move
    calls = []

    def flaky(source, target):
        calls.append(source)
        if len(calls) == 3:
            return PermissionError(13, "The file is in use")  # the third set-aside fails
        if source.parent.name.startswith(FOLDER + ".removing"):
            return PermissionError(13, "The file is in use")  # and every move back
        return real(source, target)

    monkeypatch.setattr(pcm_ops, "_try_move", flaky)
    issues = pcm_ops.apply_remove(plan, running=lambda: [], backup_root=tmp_path / "backups")
    assert [i.code for i in issues] == ["catalog.kicad_remove_failed", "catalog.kicad_leftover"]
    assert "could not be put back" in issues[1].text
