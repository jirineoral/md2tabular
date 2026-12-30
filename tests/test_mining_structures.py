"""Data mining structures (.dmm) are reported as skipped, and a repository folder is searched deeper than two levels.

Found on a public repository: a repository with an OLAP project and a
separate data mining project. Run over the mining project the converter said only "Project has no cube" and never
mentioned the four structures; run over the repository folder it silently picked the mining project because the OLAP
project sat three levels down. The files here are miniatures written for this test."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402

DMM = """<MiningStructure xmlns="http://schemas.microsoft.com/analysisservices/2003/engine">
  <ID>Risk</ID><Name>Risk Prediction</Name>
  <MiningModels>
    <MiningModel><ID>m1</ID><Name>Trees</Name><Algorithm>Microsoft_Decision_Trees</Algorithm></MiningModel>
    <MiningModel><ID>m2</ID><Name>Clusters</Name><Algorithm>Microsoft_Clustering</Algorithm></MiningModel>
  </MiningModels>
</MiningStructure>"""


def mining_project(folder, listed=True):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Risk.dmm").write_text(DMM, encoding="utf-8")
    (folder / "Broken.dmm").write_text("<MiningStructure>", encoding="utf-8")
    items = "<FullPath>Risk.dmm</FullPath><FullPath>Broken.dmm</FullPath>" if listed else ""
    (folder / "P.dwproj").write_text(f"<Project><Items>{items}</Items></Project>", encoding="utf-8")
    return folder


def test_mining_structures_are_parsed_and_reported_as_skipped(tmp_path):
    ir = parse_md.parse_project(str(mining_project(tmp_path / "Mining")))
    names = sorted(m["name"] for m in ir["mining_structures"])
    assert names == ["Broken", "Risk Prediction"]
    gen = gen_tmdl.Generator(ir, {}) if hasattr(gen_tmdl, "Generator") else None
    assert gen is not None
    gen.build()
    items = [i for i in gen.report.items if i["feature"] == "data mining structure"]
    assert {i["status"] for i in items} == {"skipped"}
    risk = next(i for i in items if i["object"] == "Risk Prediction")
    assert "2 model(s)" in risk["detail"] and "Microsoft_Decision_Trees" in risk["detail"]
    assert "not readable" in next(i for i in items if i["object"] == "Broken")["detail"]


def test_project_without_mining_has_no_key(tmp_path):
    (tmp_path / "x.dsv").write_text("<x/>")
    assert "mining_structures" not in parse_md.parse_project(str(tmp_path))


def test_project_listing_only_mining_files_is_not_filtered_to_nothing(tmp_path):
    ir = parse_md.parse_project(str(mining_project(tmp_path / "Mining", listed=True)))
    assert len(ir["mining_structures"]) == 2


def test_repository_folder_is_searched_below_two_levels(tmp_path):
    deep = tmp_path / "OLAP" / "Sol" / "Proj"
    deep.mkdir(parents=True)
    (deep / "Proj.dwproj").write_text("<Project/>")
    assert parse_md.resolve_project_folder(str(tmp_path)) == str(deep)


def test_two_projects_at_different_depths_are_both_listed(tmp_path):
    for rel in ("Mining/Proj", "OLAP/Sol/Proj"):
        d = tmp_path / rel
        d.mkdir(parents=True)
        (d / "P.dwproj").write_text("<Project/>")
    with pytest.raises(ValueError, match="2 Multidimensional projects"):
        parse_md.resolve_project_folder(str(tmp_path))


def test_backup_folders_are_not_candidates(tmp_path):
    for rel in ("SSAS/Proj", "SSAS/backups/old/Proj"):
        d = tmp_path / rel
        d.mkdir(parents=True)
        (d / "P.dwproj").write_text("<Project/>")
    assert parse_md.resolve_project_folder(str(tmp_path)) == str(tmp_path / "SSAS" / "Proj")


def two_cube_ir():
    def cube(name):
        return {"name": name, "id": name, "dimensions": [], "measure_groups": [], "measures": [], "calculations": [],
                "kpis": [], "perspectives": [], "actions": [], "translations": [], "roles": []}
    return {"project_folder": "P", "project_file": None, "database": None, "data_sources": [], "dsvs": [],
            "dimensions": {}, "cubes": [cube("A"), cube("B"), cube("C")], "roles": []}


def test_cubes_that_are_not_converted_are_reported():
    ir = two_cube_ir()
    gen = gen_tmdl.Generator(ir, cube_name="B")
    gen.report_other_cubes()
    items = [i for i in gen.report.items if i["feature"] == "cube"]
    assert sorted(i["object"] for i in items) == ["A", "C"]
    assert all(i["status"] == "skipped" and "'B' only" in i["detail"] for i in items)


def test_unknown_cube_name_is_an_error_not_the_first_cube():
    with pytest.raises(gen_tmdl.CubeNotFound, match="cube 'Z' not found; the project has: A, B, C"):
        gen_tmdl.Generator(two_cube_ir(), cube_name="Z")


def test_cube_name_is_case_insensitive():
    assert gen_tmdl.Generator(two_cube_ir(), cube_name="b").cube["name"] == "B"


def test_cli_unknown_cube_is_a_message_not_a_traceback(tmp_path):
    import subprocess
    (tmp_path / "x.dsv").write_text("<x/>")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "cli.py"), "convert", str(tmp_path),
                        "--out", str(tmp_path / "o"), "--cube", "Nope"], capture_output=True, text=True)
    assert r.returncode != 0 and "Traceback" not in r.stderr and "not found" in r.stderr


def test_depth_with_trailing_slash_and_mixed_separators(tmp_path):
    deep = tmp_path / "a" / "b" / "c" / "d" / "e" / "f" / "g"   # 7 levels: beyond the limit
    deep.mkdir(parents=True)
    (deep / "P.dwproj").write_text("<Project/>")
    with pytest.raises(ValueError, match="no Multidimensional project"):
        parse_md.resolve_project_folder(str(tmp_path) + os.sep)
    ok = tmp_path / "x" / "y"
    ok.mkdir(parents=True)
    (ok / "Q.dwproj").write_text("<Project/>")
    assert parse_md.resolve_project_folder(str(tmp_path).replace("\\", "/")) == str(ok)


def test_mining_structures_do_not_change_the_fingerprint(tmp_path):
    import ir_fingerprint
    ir = parse_md.parse_project(str(mining_project(tmp_path / "M")))
    bare = {k: v for k, v in ir.items() if k != "mining_structures"}
    assert ir_fingerprint.of_ir(ir) == ir_fingerprint.of_ir(bare)
