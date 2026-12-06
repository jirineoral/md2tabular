"""Project folder resolution: solution folders, .dwproj paths and clear errors instead of IndexError."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import parse_md  # noqa: E402

AW = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise")
AW_PROJECT = os.path.join(AW, "AWDW2019Multidimensional-EE")
needs_aw = pytest.mark.skipif(not os.path.isdir(AW_PROJECT), reason="AW sample not downloaded")


def test_project_folder_is_returned_as_is(tmp_path):
    (tmp_path / "x.dsv").write_text("<x/>")
    assert parse_md.resolve_project_folder(str(tmp_path)) == str(tmp_path)


def test_solution_folder_with_one_project_resolves_to_it(tmp_path):
    proj = tmp_path / "Proj"
    proj.mkdir()
    (proj / "Proj.dwproj").write_text("<Project/>")
    (tmp_path / "Proj.sln").write_text("")
    assert parse_md.resolve_project_folder(str(tmp_path)) == str(proj)


def test_sln_file_resolves_to_the_project_below(tmp_path):
    proj = tmp_path / "Proj"
    proj.mkdir()
    (proj / "Proj.dwproj").write_text("<Project/>")
    sln = tmp_path / "Proj.sln"
    sln.write_text("")
    assert parse_md.resolve_project_folder(str(sln)) == str(proj)


def test_folder_with_brackets_is_found(tmp_path):
    d = tmp_path / "Cube [v2]"
    d.mkdir()
    (d / "x.dsv").write_text("<x/>")
    assert parse_md.resolve_project_folder(str(d)) == str(d)


def test_dwproj_file_resolves_to_its_folder(tmp_path):
    f = tmp_path / "Proj.dwproj"
    f.write_text("<Project/>")
    assert parse_md.resolve_project_folder(str(f)) == str(tmp_path)


def test_two_projects_below_is_an_error_listing_both(tmp_path):
    for n in ("A", "B"):
        (tmp_path / n).mkdir()
        (tmp_path / n / f"{n}.dwproj").write_text("<Project/>")
    with pytest.raises(ValueError, match="2 Multidimensional projects"):
        parse_md.resolve_project_folder(str(tmp_path))


def test_empty_folder_is_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="no Multidimensional project"):
        parse_md.resolve_project_folder(str(tmp_path))


def test_cli_reports_a_clear_error_not_a_traceback(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "cli.py"), "convert", str(tmp_path),
                        "--out", str(tmp_path / "out")], capture_output=True, text=True)
    assert r.returncode == 2
    assert "no Multidimensional project" in r.stderr
    assert "Traceback" not in r.stderr


@needs_aw
def test_aw_solution_folder_parses_like_the_project_folder():
    a = parse_md.parse_project(AW)
    b = parse_md.parse_project(AW_PROJECT)
    assert a == b
    assert a["dsvs"] and a["cubes"]


@needs_aw
def test_outputs_carry_no_absolute_paths(tmp_path):
    """TMDL, reports and md.ir.json name the project folder only, never the local path to it."""
    out = tmp_path / "out"
    for cmd in ("convert", "analyze"):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "cli.py"), cmd, AW, "--out", str(out)]
                           + (["--no-validate"] if cmd == "convert" else []), capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    needles = [ROOT, ROOT.replace("\\", "/"), ROOT.replace("\\", "\\\\"), os.path.dirname(AW_PROJECT)]
    files = [p for p in out.rglob("*") if p.is_file()]
    assert any(p.suffix == ".tmdl" for p in files)
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        for n in needles:
            assert n not in text, f"{p.name} contains {n}"
    assert "AWDW2019Multidimensional-EE" in (out / "conversion-report.md").read_text(encoding="utf-8")
