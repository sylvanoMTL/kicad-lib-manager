"""The tracer of plan 17-28 (D-38): a library of KiCad's add-on list installed the KiCad way into an isolated folder."""

import hashlib
import inspect
import json
from types import SimpleNamespace

import pcmfixtures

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
