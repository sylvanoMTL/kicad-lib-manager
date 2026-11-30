"""The tracer of plan 17-28 (D-38): a library of KiCad's add-on list installed the KiCad way into an isolated folder."""

import hashlib
import inspect
import json
from types import SimpleNamespace

import pcmfixtures
import pytest

from kicad_lib_manager import kicad_process
from kicad_lib_manager.catalog import addons, kicad_pcm, pcm_ops, status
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

    issues = pcm_ops.apply_install(staged, running=lambda: [], backup_root=tmp_path / "backups", now=lambda: STAMP)
    assert [(i.severity, i.code) for i in issues] == [(Severity.SUCCESS, "catalog.kicad_added")]

    third = tmp_path / "3rdparty"
    assert (third / "symbols" / FOLDER / "Demo.kicad_sym").is_file()
    assert (third / "footprints" / FOLDER / "Demo.pretty" / "R_0603.kicad_mod").is_file()
    assert (third / "3dmodels" / FOLDER / "R_0603.step").is_file()
    assert (third / "resources" / FOLDER / "icon.png").is_file()
    assert not list(third.rglob("metadata.json"))
    assert list((third / ".lib-manager-staging").iterdir()) == []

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
    assert plan.kicad_open == ("kicad",)
    assert "kicad" in plan.refusals[0].text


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
