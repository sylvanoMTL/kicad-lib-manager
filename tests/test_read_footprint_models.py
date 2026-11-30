"""The light model-path reader of a footprint file (quick task 261130-to4).

kicad_files.read_footprint_models must give exactly what load + footprint_name + find_models give, and run the
full parse only for a file its light pass cannot prove well-formed. Nothing here times anything: the speed is
proven by counting full parses.
"""

from pathlib import Path

import pytest
from catalogfixtures import FOOTPRINT_TEXT
from installfixtures import vendor_footprint
from stockfixtures import stock_footprint
from ulfixtures import ul_footprint
from vendorfixtures import samacsys_footprint, snapeda_footprint

from kicad_lib_manager import kicad_files
from kicad_lib_manager.kicad_files import FootprintModels
from kicad_lib_manager.library_scanner import scan_addons
from kicad_lib_manager.models import Issue, Severity

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sexpr"
FOLDER = "com_github_acme_demo-lib"


def reference(path: Path):
    """What the full parse gives: the Issue of load, else the name and the direct model paths."""
    loaded = kicad_files.load(path)
    if isinstance(loaded, Issue):
        return loaded
    name = kicad_files.footprint_name(loaded.root)
    if name is None:
        return FootprintModels(None, ())
    return FootprintModels(name.name, tuple(m.path for m in kicad_files.find_models(name.node)))


def addon_footprint(*models: str) -> bytes:
    body = "".join(f'  (model "{path}"\n    (offset (xyz 0 0 0))\n  )\n' for path in models)
    return f'(footprint "R_0603"\n  (version 20240108)\n  (layer "F.Cu")\n{body})\n'.encode()


def counted_parses(monkeypatch) -> list[int]:
    calls: list[int] = []
    real = kicad_files.parse

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(kicad_files, "parse", counting)
    return calls


# Well-formed single-footprint files: decided by the light pass, never parsed in full
SYNTHETIC = {
    **{f"fixture_{p.name}": p.read_bytes() for p in sorted(FIXTURE_DIR.glob("*.kicad_mod"))},
    "catalog_text": FOOTPRINT_TEXT.encode(),
    "stock": stock_footprint("R_0603", ("1", "2"), descr="d", tags="t"),
    "ultra_librarian": ul_footprint(),
    "snapeda": snapeda_footprint(),
    "snapeda_model": snapeda_footprint(model="${KIPRJMOD}/x.step"),
    "samacsys": samacsys_footprint(),
    "vendor_two_models": vendor_footprint("FP", models=("a/one.step", "${KICAD9_3RD_PARTY}/3dmodels/x/two.step")),
    "vendor_embedded": vendor_footprint("FP", embedded=True),
    "vendor_lf": vendor_footprint("FP", model="m.step", eol="\n"),
    "vendor_crlf": vendor_footprint("FP", model="m.step", eol="\r\n"),
    "vendor_property_value": vendor_footprint("FP", value_form="property", model="m.step"),
    "addon_kicad9": addon_footprint("${KICAD9_3RD_PARTY}/3dmodels/x/R.step"),
    "addon_kicad10": addon_footprint("${KICAD10_3RD_PARTY}/3dmodels/x/R.step"),
    "addon_embed": addon_footprint("kicad-embed://x.step"),
    "addon_kicad8_dir": addon_footprint("${KICAD8_3DMODEL_DIR}/x.step"),
    "addon_absolute": addon_footprint("C:/models/x.step"),
    "addon_none": addon_footprint(),
}

EDGE = {
    "escaped_quote": b'(footprint "F" (model "a\\"b.step" (offset (xyz 0 0 0))))',
    "escaped_backslash_before_close": b'(footprint "F" (model "dir\\\\" (offset (xyz 0 0 0))))',
    "raw_newline_and_escape": b'(footprint "F" (model "a\nb\\nc.step"))',
    "multiline_model_block": b'(footprint "F"\n  (model\n    "x.step"\n    (offset (xyz 0 0 0))\n  )\n)',
    "model_in_string": b'(footprint "F" (descr "text (model \\"fake.step\\") more") (model "real.step"))',
    "parens_in_string": b'(footprint "F" (descr ")))((") (model "r.step"))',
    "model_in_pad": b'(footprint "F" (pad "1" smd rect (model "nested.step")) (model "direct.step"))',
    "model_in_group": b'(footprint "F" (group "g" (model "nested.step")))',
    "unquoted_atom_path": b"(footprint F (model ${KIPRJMOD}/x.step (offset (xyz 0 0 0))))",
    "no_space_before_string": b'(footprint "F" (model"x.step"))',
    "empty_model": b'(footprint "F" (model) (model (offset (xyz 0 0 0))))',
    "models_and_model3d": b'(footprint "F" (models "x") (model3d "y") (modelx "z"))',
    "property_model": b'(footprint "F" (property "model" "x"))',
    "legacy_module": b"(module Name (layer F.Cu) (model a.wrl))",
    "name_is_list": b'(footprint (name "x") (model "m.step"))',
    "footprint_only": b"(footprint)",
    "symbol_file": b'(kicad_symbol_lib (version 1) (model "x.step"))',
    "bom": b'\xef\xbb\xbf(footprint "F" (model "x.step"))',
    "crlf": b'(footprint "F"\r\n  (model "x.step"\r\n  )\r\n)\r\n',
    "empty": b"",
    "only_whitespace": b" \r\n\t ",
    "many_escapes": b'(footprint "F" (model "' + b'\\"' * 5000 + b'x.step"))',
    "quoted_head": b'("footprint" "F" (model "x.step"))',
    "second_model_atom": b'(footprint "F" (model a.step) (model "b.step") (model))',
    "tab_separators": b'(footprint\t"F"\t(model\t"x.step"))',
    "head_next_to_quote": b'(footprint"F"(model"x.step"))',
}

# Files the light pass cannot decide: exactly one full parse, the reference result
FALLBACK = {
    "two_top_level_lists": b'(footprint "F" (model "a.step")) (footprint "G" (model "b.step"))',
    "atom_before_list": b'junk (footprint "F" (model "a.step"))',
    "atom_after_list": b'(footprint "F" (model "a.step")) junk',
    "deeper_than_the_cap": b'(footprint "F" ' + b"(a " * 100 + b")" * 100 + b' (model "x.step"))',
    "unterminated_string": b'(footprint "F" (model "x.step))',
    "unbalanced_close": b'(footprint "F" (model "x.step")))',
    "unclosed_open": b'(footprint "F" (model "x.step")',
}


def check(tmp_path: Path, data: bytes):
    path = tmp_path / "x.kicad_mod"
    path.write_bytes(data)
    return path, reference(path)


@pytest.mark.parametrize("data", SYNTHETIC.values(), ids=SYNTHETIC.keys())
def test_synthetic_fixtures_equal_the_full_parse_without_one(tmp_path, monkeypatch, data):
    path, expected = check(tmp_path, data)
    calls = counted_parses(monkeypatch)
    assert kicad_files.read_footprint_models(path) == expected
    assert calls == []


@pytest.mark.parametrize("data", EDGE.values(), ids=EDGE.keys())
def test_edge_cases_equal_the_full_parse(tmp_path, monkeypatch, data):
    path, expected = check(tmp_path, data)
    calls = counted_parses(monkeypatch)
    assert kicad_files.read_footprint_models(path) == expected
    assert calls == []


@pytest.mark.parametrize("data", FALLBACK.values(), ids=FALLBACK.keys())
def test_undecidable_files_fall_back_to_one_full_parse(tmp_path, monkeypatch, data):
    path, expected = check(tmp_path, data)
    calls = counted_parses(monkeypatch)
    assert kicad_files.read_footprint_models(path) == expected
    assert len(calls) == 1


@pytest.mark.parametrize("name", ["unterminated_string", "unbalanced_close", "unclosed_open"])
def test_a_malformed_file_gives_the_identical_issue(tmp_path, name):
    path, expected = check(tmp_path, FALLBACK[name])
    assert isinstance(expected, Issue) and expected.code.startswith("sexpr.")
    assert kicad_files.read_footprint_models(path) == expected


def test_a_file_that_is_not_utf8_gives_the_identical_issue_without_a_parse(tmp_path, monkeypatch):
    path, expected = check(tmp_path, b'(footprint "F\xff" (model "x.step"))')
    assert isinstance(expected, Issue) and expected.code == "fs.bad_encoding"
    calls = counted_parses(monkeypatch)
    assert kicad_files.read_footprint_models(path) == expected
    assert calls == []


def test_a_missing_file_gives_the_identical_issue(tmp_path):
    path = tmp_path / "gone.kicad_mod"
    assert kicad_files.read_footprint_models(path) == kicad_files.load(path)


def test_the_reader_reads_the_file_once(tmp_path, monkeypatch):
    path, _ = check(tmp_path, FALLBACK["unterminated_string"])
    reads: list[Path] = []
    real = kicad_files.read_source
    monkeypatch.setattr(kicad_files, "read_source", lambda p: (reads.append(p), real(p))[1])
    kicad_files.read_footprint_models(path)
    assert len(reads) == 1


def test_an_unterminated_string_full_of_escaped_quotes_stays_linear(tmp_path):
    # A quadratic string scan would retry at every later quote and run for minutes (the suite's timeout)
    data = b'(footprint "x" (model "' + b'a\\"' * 200_000 + b"))"
    path, expected = check(tmp_path, data)
    assert isinstance(expected, Issue) and expected.code == "sexpr.unterminated"
    assert kicad_files.read_footprint_models(path) == expected


def test_a_lone_final_backslash_is_an_unterminated_string(tmp_path):
    path, expected = check(tmp_path, b'(footprint "F" (model "x\\')
    assert isinstance(expected, Issue)
    assert kicad_files.read_footprint_models(path) == expected


def test_scan_addons_runs_no_full_parse_and_gives_the_same_scan(tmp_path, monkeypatch):
    base = tmp_path / "third"
    pretty = base / "footprints" / FOLDER / "Demo.pretty"
    pretty.mkdir(parents=True)
    (pretty / "R_0603.kicad_mod").write_bytes(addon_footprint(
        f"${{KICAD9_3RD_PARTY}}/3dmodels/{FOLDER}/R_0603.step",
        "${KICAD10_3RD_PARTY}/3dmodels/nowhere/R.step",
        "C:/models/x.step",
        "kicad-embed://x.step",
    ))
    calls = counted_parses(monkeypatch)
    scan = scan_addons(base, prefix="PCM_")
    assert calls == []
    assert sorted(issue.code for issue in scan.issues) == ["scan.model_absolute", "scan.model_missing", "scan.model_missing"]


def test_a_broken_footprint_still_gives_the_exact_unreadable_line(tmp_path):
    base = tmp_path / "third"
    pretty = base / "footprints" / FOLDER / "Demo.pretty"
    pretty.mkdir(parents=True)
    broken = pretty / "X.kicad_mod"
    broken.write_text('(footprint "X" (unclosed', encoding="utf-8")
    scan = scan_addons(base, prefix="PCM_")
    rel = f"footprints/{FOLDER}/Demo.pretty/X.kicad_mod"
    assert scan.issues == [Issue(Severity.WARNING, "scan.unreadable", f"[{rel}] {kicad_files.load(broken).text}")]
