"""The reverse of the Pin step (D-12, UI-SPEC Amendment 2): the tick read and the Unpin mode of
sync_kicad_chooser, on synthetic trees.

Nothing here touches the owner's real KiCad config or the real app-data backup folder: every call
passes config_base and backup_root.
"""

import json

import pytest

from kicad_lib_manager import kicad_setup
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import Severity


# -- fixtures (own copies; never import from another test module) ----------------


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "my repo"
    path.mkdir()
    return path


@pytest.fixture
def cfg(tmp_path):
    base = tmp_path / "kicad_cfg"
    base.mkdir()
    return base


@pytest.fixture
def backups(tmp_path):
    return tmp_path / "backups"


@pytest.fixture
def dest(tmp_path):
    return tmp_path / "dest"


def _dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _write_json(cfg, version, name, obj):
    folder = cfg / version
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(_dump(obj).encode("utf-8"))
    return path


def _write_common(cfg, version, obj):
    return _write_json(cfg, version, "kicad_common.json", obj)


def _write_eeschema(cfg, version, obj):
    return _write_json(cfg, version, "eeschema.json", obj)


def _write_tables(dest, sym_entries, fp_entries):
    dest.mkdir(parents=True, exist_ok=True)

    def _lines(entries):
        return "\n".join(
            f'  (lib (name "{n}")(type "KiCad")(uri "u")(options "")(descr ""))'
            for n in entries
        )

    (dest / "sym-lib-table").write_text(
        f"(sym_lib_table\n{_lines(sym_entries)}\n)\n", encoding="utf-8"
    )
    (dest / "fp-lib-table").write_text(
        f"(fp_lib_table\n{_lines(fp_entries)}\n)\n", encoding="utf-8"
    )


def _recorder(answer=True):
    calls = []

    def confirm(changes):
        calls.append(list(changes))
        return answer

    confirm.calls = calls
    return confirm


def _by_code(issues, code):
    return [i for i in issues if i.code == code]


def _owner_lib_tree():
    return {
        "column_widths": {"Description": 445, "Item": 225, "MANUFACTURER": 339},
        "columns": ["Item", "Description", "MANUFACTURER"],
    }


def _session(sym=(), fp=()):
    return {
        "pinned_design_block_libs": [],
        "pinned_fp_libs": list(fp),
        "pinned_symbol_libs": list(sym),
        "remember_open_files": False,
    }


def _common(repo, sym=(), fp=(), **extra):
    obj = {
        "session": _session(sym, fp),
        "environment": {"vars": {"KICAD_LIB_GITHUB": str(repo).replace("\\", "/")}},
    }
    obj.update(extra)
    return obj


# -- Task 1: the plan, the tick read, the Unpin write ------------------------------


def test_plan_unpins_keeps_hand_pins_in_order():
    session = {
        "pinned_symbol_libs": ["power", "Atomic_Connector", "Device", "Atomic_Diode"],
        "pinned_fp_libs": ["Atomic_Footprints", "Resistor_SMD"],
    }
    assert kicad_setup.plan_unpins(session) == (["power", "Device"], ["Resistor_SMD"])
    assert kicad_setup.plan_unpins({}) == ([], [])
    assert kicad_setup.plan_unpins(
        {"pinned_symbol_libs": "Atomic_X", "pinned_fp_libs": None}
    ) == ([], [])
    kept = kicad_setup.plan_unpins({"pinned_symbol_libs": ["a", 7, "Atomic_B", None]})
    assert kept == (["a", 7, None], [])


def test_tick_read_needs_every_atomic_library_pinned(cfg, dest, repo):
    _write_tables(dest, ["Atomic_Connector", "Atomic_Diode"], ["Atomic_Footprints"])
    all_sym = ["power", "Atomic_Connector", "Device", "Atomic_Diode", "Atomic_Old"]

    _write_common(cfg, "10.0", _common(repo, all_sym, ["Resistor_SMD", "Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is True

    _write_common(cfg, "10.0", _common(repo, ["Atomic_Connector"], ["Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_common(cfg, "10.0", _common(repo, all_sym, ["Resistor_SMD"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_common(cfg, "10.0", _common(repo))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_tables(dest, ["Device"], [])
    _write_common(cfg, "10.0", _common(repo, all_sym, ["Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False


def test_unpin_writes_only_the_atomic_removals(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    common_path = _write_common(cfg, "10.0", _common(
        repo, ["power", "Atomic_Connector", "Device"], ["Atomic_Footprints", "Resistor_SMD"],
        other_key={"keep": [1, 2]},
    ))
    ee_path = _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    ee_before = ee_path.read_bytes()
    before = json.loads(common_path.read_text(encoding="utf-8"))
    confirm = _recorder(True)

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=confirm, unpin=True,
    )

    (seen,) = confirm.calls
    assert [(c.file, c.label, c.old, c.new) for c in seen] == [
        ("common", "Pinned symbol libraries", "power, Atomic_Connector, Device", "power, Device"),
        ("common", "Pinned footprint libraries", "Atomic_Footprints, Resistor_SMD", "Resistor_SMD"),
    ]
    after = json.loads(common_path.read_text(encoding="utf-8"))
    assert after["session"]["pinned_symbol_libs"] == ["power", "Device"]
    assert after["session"]["pinned_fp_libs"] == ["Resistor_SMD"]
    before["session"]["pinned_symbol_libs"] = ["power", "Device"]
    before["session"]["pinned_fp_libs"] = ["Resistor_SMD"]
    assert after == before
    assert ee_path.read_bytes() == ee_before
    assert len(list((backups / "kicad_common" / "10.0").iterdir())) == 1
    assert not (backups / "eeschema").exists()
    assert len(_by_code(issues, "chooser.backed_up")) == 1
    (written,) = _by_code(issues, "chooser.written")
    assert written.severity is Severity.SUCCESS
    assert written.text == "Updated KiCad's settings file (restart KiCad to apply)"
    assert _by_code(issues, "chooser.tables_read") == []
    assert _by_code(issues, "chooser.no_tables") == []
    assert not any("schematic editor" in i.text for i in issues)


def test_unpin_declined_or_nothing_to_unpin_writes_nothing(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    common_path = _write_common(cfg, "10.0", _common(
        repo, ["power", "Atomic_Connector"], ["Atomic_Footprints"],
    ))
    ee_path = _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    before = common_path.read_bytes()
    ee_before = ee_path.read_bytes()

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=_recorder(False), unpin=True,
    )
    (declined,) = _by_code(issues, "chooser.unpin_declined")
    assert declined.severity is Severity.INFO
    assert declined.text == "The Atomic_ libraries were not unpinned in KiCad (change declined)"
    assert common_path.read_bytes() == before
    assert ee_path.read_bytes() == ee_before
    assert not backups.exists()

    common_path = _write_common(cfg, "10.0", _common(repo, ["power"], ["Resistor_SMD"]))
    before = common_path.read_bytes()
    confirm = _recorder(True)
    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=confirm, unpin=True,
    )
    (ok,) = _by_code(issues, "chooser.unpin_ok")
    assert ok.severity is Severity.INFO
    assert ok.text == "The Atomic_ libraries are not pinned in KiCad; nothing to change"
    assert confirm.calls == []
    assert common_path.read_bytes() == before
    assert not backups.exists()


# -- Task 2: every gate of the Pin step, in Unpin's words --------------------------


def _snapshot(*roots):
    seen = {}
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                seen[str(path)] = path.read_bytes()
    return seen


def test_tick_read_is_false_when_settings_cannot_be_used(repo, cfg, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    pinned = _common(repo, ["Atomic_Connector"], ["Atomic_Footprints"])

    # no version folder under the config base
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False
    # no kicad_common.json in the version folder
    (cfg / "10.0").mkdir()
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False
    # invalid JSON, a JSON list, a session that is no object
    (cfg / "10.0" / "kicad_common.json").write_text("{ not json", encoding="utf-8")
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False
    (cfg / "10.0" / "kicad_common.json").write_text("[1, 2]\n", encoding="utf-8")
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False
    _write_common(cfg, "10.0", {**pinned, "session": "text"})
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False
    # a project folder that is not there
    _write_common(cfg, "10.0", pinned)
    assert kicad_setup.atomic_libraries_pinned(dest / "missing", config_base=cfg) is False
    # PD-1: the write gates never apply to a read
    (repo / ".git").write_text("gitdir: elsewhere\n")
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is True


def test_tick_read_writes_nothing(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    _write_common(cfg, "10.0", _common(repo, ["Atomic_Connector"], ["Atomic_Footprints"]))
    _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    before = _snapshot(cfg, dest.parent)

    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is True

    assert _snapshot(cfg, dest.parent) == before
    assert not backups.exists()


def test_unpin_refusals_say_not_unpinned(repo, cfg, backups, dest, tmp_path):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    pinned = _common(repo, ["power", "Atomic_Connector"], ["Atomic_Footprints"])

    def run(confirm):
        return kicad_setup.sync_kicad_chooser(
            repo, dest, config_base=cfg, backup_root=backups,
            running=lambda: [], confirm=confirm, unpin=True,
        )

    # no version folder under the config base
    (issue,) = run(_recorder())
    assert issue.code == "chooser.dir_not_found" and issue.severity is Severity.WARNING
    assert issue.text == (
        "KiCad's settings were not found, so the Atomic libraries were not unpinned in KiCad. "
        "Start KiCad once, close it, then try again."
    )

    # a version folder without kicad_common.json
    (cfg / "10.0").mkdir()
    (issue,) = run(_recorder())
    assert issue.code == "chooser.not_found" and issue.severity is Severity.WARNING
    assert issue.text == (
        "KiCad's settings file was not found, so the Atomic libraries were not unpinned in KiCad. "
        "Start KiCad 10.0 once, close it, then try again."
    )

    # invalid JSON and a JSON list
    for content in ("{ not json", "[1, 2]\n"):
        (cfg / "10.0" / "kicad_common.json").write_text(content, encoding="utf-8")
        (issue,) = run(_recorder())
        assert issue.severity is Severity.ERROR
        assert issue.text.endswith(", so the Atomic libraries were not unpinned in KiCad.")
        assert "were not pinned" not in issue.text and "path variables" not in issue.text

    # a git worktree and another checkout: refused before asking, nothing written
    common_path = _write_common(cfg, "10.0", pinned)
    before = common_path.read_bytes()
    (repo / ".git").write_text("gitdir: elsewhere\n")
    confirm = _recorder()
    (issue,) = _by_code(run(confirm), "chooser.worktree_refused")
    assert issue.severity is Severity.WARNING
    assert issue.text.startswith("Not unpinning the Atomic_ libraries in KiCad: the library folder")
    assert confirm.calls == [] and common_path.read_bytes() == before
    (repo / ".git").unlink()

    other = str(tmp_path / "other checkout").replace("\\", "/")
    common_path = _write_common(cfg, "10.0", {
        **pinned, "environment": {"vars": {"KICAD_LIB_GITHUB": other}},
    })
    before = common_path.read_bytes()
    confirm = _recorder()
    (issue,) = _by_code(run(confirm), "chooser.other_checkout_refused")
    assert issue.severity is Severity.WARNING
    assert issue.text.startswith("Not unpinning the Atomic_ libraries in KiCad: this app is working on")
    assert confirm.calls == [] and common_path.read_bytes() == before

    # no confirmation step
    _write_common(cfg, "10.0", pinned)
    (issue,) = _by_code(run(None), "chooser.confirm_required")
    assert issue.severity is Severity.WARNING
    assert issue.text == "Not unpinning the Atomic_ libraries in KiCad: no confirmation step was provided"
    assert not backups.exists()


def test_unpin_retry_running_and_reread(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    base = _common(repo, ["power", "Atomic_Connector"], ["Atomic_Footprints"])
    common_path = _write_common(cfg, "10.0", base)
    before = common_path.read_bytes()

    def run(confirm, running=lambda: []):
        return kicad_setup.sync_kicad_chooser(
            repo, dest, config_base=cfg, backup_root=backups,
            running=running, confirm=confirm, unpin=True,
        )

    # Retry writes nothing
    issues = run(lambda changes: ConfirmAnswer.RETRY)
    (retry,) = _by_code(issues, "chooser.retry")
    assert retry.severity is Severity.INFO
    assert common_path.read_bytes() == before and not backups.exists()

    # KiCad open, Change anyway
    issues = run(lambda changes: ConfirmAnswer.WRITE, running=lambda: ["kicad"])
    (warn,) = _by_code(issues, "chooser.kicad_running")
    assert warn.severity is Severity.WARNING
    assert warn.text == (
        "KiCad is open (kicad); it may pin them again when it exits. "
        "If it does, close KiCad and unpin the Atomic_ libraries again."
    )
    assert json.loads(common_path.read_text(encoding="utf-8"))["session"]["pinned_symbol_libs"] == ["power"]

    # a hand pin added while the question was open stays, after a second question
    common_path = _write_common(cfg, "10.0", base)
    asked = []

    def add_hand_pin(changes):
        asked.append(len(asked))
        if len(asked) == 1:
            data = json.loads(common_path.read_text(encoding="utf-8"))
            data["session"]["pinned_symbol_libs"].append("Logic")
            common_path.write_text(_dump(data), encoding="utf-8")
        return True

    run(add_hand_pin)
    assert len(asked) == 2
    data = json.loads(common_path.read_text(encoding="utf-8"))
    assert data["session"]["pinned_symbol_libs"] == ["power", "Logic"]

    # a file that changes at every question stops after three of them, with nothing written
    common_path = _write_common(cfg, "10.0", base)
    import shutil
    shutil.rmtree(backups)
    calls = []

    def keep_changing(changes):
        calls.append(1)
        data = json.loads(common_path.read_text(encoding="utf-8"))
        data["session"]["pinned_symbol_libs"].append(f"Hand{len(calls)}")
        common_path.write_text(_dump(data), encoding="utf-8")
        return True

    issues = run(keep_changing)
    assert len(calls) == 3
    (stuck,) = _by_code(issues, "chooser.keeps_changing")
    assert stuck.severity is Severity.WARNING
    assert not backups.exists()

    # a worktree created while the question was open refuses after the re-read
    common_path = _write_common(cfg, "10.0", base)

    def make_worktree(changes):
        (repo / ".git").write_text("gitdir: elsewhere\n")
        return True

    before = common_path.read_bytes()
    issues = run(make_worktree)
    (refused,) = _by_code(issues, "chooser.worktree_refused")
    assert refused.text.startswith("Not unpinning the Atomic_ libraries in KiCad: the library folder")
    assert common_path.read_bytes() == before and not backups.exists()


def test_pin_texts_are_unchanged(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])

    def run(confirm, running=lambda: []):
        return kicad_setup.sync_kicad_chooser(
            repo, dest, config_base=cfg, backup_root=backups, running=running, confirm=confirm,
        )

    (issue,) = run(_recorder())
    assert issue.code == "chooser.dir_not_found"
    assert issue.text == (
        "Could not find KiCad config directory; the Atomic_ libraries were not pinned in KiCad"
    )

    (cfg / "10.0").mkdir()
    (issue,) = run(_recorder())
    assert issue.code == "chooser.not_found"
    assert issue.text == (
        "KiCad's settings file was not found (start and close KiCad 10.0 once, then try again)"
    )

    _write_common(cfg, "10.0", _common(repo))
    _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    (declined,) = _by_code(run(_recorder(False)), "chooser.declined")
    assert declined.text == "The Atomic_ libraries were not pinned in KiCad (change declined)"

    issues = run(_recorder(True), running=lambda: ["kicad"])
    (warn,) = _by_code(issues, "chooser.kicad_running")
    assert warn.text == (
        "KiCad is open (kicad); it may undo the pins and columns when it exits. "
        "If it does, close KiCad and pin the Atomic_ libraries again."
    )

    (ok,) = _by_code(run(_recorder(True)), "chooser.ok")
    assert ok.text == "The Atomic_ libraries are already pinned in KiCad; nothing to change"

    (repo / ".git").write_text("gitdir: elsewhere\n")
    _write_common(cfg, "10.0", _common(repo))
    (refused,) = _by_code(run(_recorder()), "chooser.worktree_refused")
    assert refused.text.startswith("Not pinning the Atomic_ libraries in KiCad: the library folder")


# -- review fixes WR-01, WR-05, IN-04: one plain wording, each step names itself ---------------

_WORKTREE_TAIL = (
    " is a second working copy of the library. Open the main copy of the library instead "
    "(Settings > Library Folder > Open Library Collection...)."
)


@pytest.mark.parametrize("unpin", [False, True])
def test_worktree_refusal_uses_the_plain_working_copy_words(repo, cfg, backups, dest, unpin):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    pins = (["Atomic_Connector"], ["Atomic_Footprints"]) if unpin else ([], [])
    _write_common(cfg, "10.0", _common(repo, *pins))
    _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    (repo / ".git").write_text("gitdir: elsewhere\n")
    repo_str = str(repo).replace("\\", "/")
    start = "Not unpinning the Atomic_ libraries in KiCad" if unpin else "Not pinning the Atomic_ libraries in KiCad"

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=_recorder(), unpin=unpin,
    )

    (refused,) = _by_code(issues, "chooser.worktree_refused")
    assert refused.text == f"{start}: the library folder {repo_str}{_WORKTREE_TAIL}"
    assert "worktree" not in refused.text.replace(repo_str, "").lower()


def test_unpin_wrong_checkout_refusal_gives_no_generate_advice(repo, cfg, backups, dest, tmp_path):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    other = str(tmp_path / "other checkout").replace("\\", "/")
    other_vars = {"environment": {"vars": {"KICAD_LIB_GITHUB": other}}}
    _write_common(cfg, "10.0", {**_common(repo, ["Atomic_Connector"], ["Atomic_Footprints"]), **other_vars})
    repo_str = str(repo).replace("\\", "/")

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=_recorder(), unpin=True,
    )

    (refused,) = _by_code(issues, "chooser.other_checkout_refused")
    assert refused.text == (
        f"Not unpinning the Atomic_ libraries in KiCad: this app is working on {repo_str}, but KiCad "
        f"reads its libraries from {other} (KICAD_LIB_GITHUB). Switch with "
        f"Settings > Library Folder > Use KiCad's Folder, then try again."
    )
    assert "Generate Tables" not in refused.text

    # the Pin text keeps its Generate Tables advice
    _write_common(cfg, "10.0", {**_common(repo), **other_vars})
    pin = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=_recorder(),
    )
    (pin_refused,) = _by_code(pin, "chooser.other_checkout_refused")
    assert "or press Generate Tables to point KiCad at this folder" in pin_refused.text


@pytest.mark.parametrize("unpin", [False, True])
def test_keeps_changing_names_the_step_that_ran(repo, cfg, backups, dest, unpin):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    pins = (["Atomic_Connector"], ["Atomic_Footprints"]) if unpin else ([], [])
    common_path = _write_common(cfg, "10.0", _common(repo, *pins))
    _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    calls = []

    def keep_changing(changes):
        calls.append(1)
        data = json.loads(common_path.read_text(encoding="utf-8"))
        data["session"]["pinned_symbol_libs"].append(f"Hand{len(calls)}")
        common_path.write_text(_dump(data), encoding="utf-8")
        return True

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=keep_changing, unpin=unpin,
    )

    assert len(calls) == 3
    (stuck,) = _by_code(issues, "chooser.keeps_changing")
    action = "Unpin Atomic Libraries in KiCad" if unpin else "Pin Atomic Libraries in KiCad"
    assert stuck.text == (
        "KiCad's settings kept changing while you were asked; nothing was written. "
        f"Try {action} again."
    )
