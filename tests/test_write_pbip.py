"""PBIP wrapper: the layout Power BI Desktop opens (pbip -> report -> byPath semantic model with TMDL)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import write_pbip  # noqa: E402


def make_tmdl(d):
    (d / "tables").mkdir(parents=True)
    (d / "database.tmdl").write_text("database x\n\tcompatibilityLevel: 1600\n", encoding="utf-8")
    (d / "model.tmdl").write_text("model Model\n", encoding="utf-8")


def test_layout_and_references(tmp_path):
    make_tmdl(tmp_path / "tmdl")
    pbip = write_pbip.write(str(tmp_path / "tmdl"), str(tmp_path), "AW: Sales/EE")
    assert os.path.basename(pbip) == "AW_ Sales_EE.pbip"
    p = json.loads(open(pbip, encoding="utf-8").read())
    rp = p["artifacts"][0]["report"]["path"]
    assert rp == "AW_ Sales_EE.Report"
    pbir = json.loads((tmp_path / rp / "definition.pbir").read_text(encoding="utf-8"))
    sm = pbir["datasetReference"]["byPath"]["path"]
    assert sm == "../AW_ Sales_EE.SemanticModel"
    sm_dir = tmp_path / "AW_ Sales_EE.SemanticModel"
    assert (sm_dir / "definition" / "model.tmdl").exists()
    assert (sm_dir / "definition.pbism").exists()
    pages = json.loads((tmp_path / rp / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))
    for page in pages["pageOrder"]:
        assert (tmp_path / rp / "definition" / "pages" / page / "page.json").exists()
    assert "cache.abf" in (tmp_path / ".gitignore").read_text(encoding="utf-8")


def test_rewrite_replaces_the_old_semantic_model(tmp_path):
    make_tmdl(tmp_path / "tmdl")
    write_pbip.write(str(tmp_path / "tmdl"), str(tmp_path), "M")
    (tmp_path / "M.SemanticModel" / "definition" / "stale.tmdl").write_text("x", encoding="utf-8")
    write_pbip.write(str(tmp_path / "tmdl"), str(tmp_path), "M")
    assert not (tmp_path / "M.SemanticModel" / "definition" / "stale.tmdl").exists()


def test_logical_ids_are_stable(tmp_path):
    make_tmdl(tmp_path / "tmdl")
    write_pbip.write(str(tmp_path / "tmdl"), str(tmp_path), "M")
    a = (tmp_path / "M.Report" / ".platform").read_text(encoding="utf-8")
    write_pbip.write(str(tmp_path / "tmdl"), str(tmp_path), "M")
    assert a == (tmp_path / "M.Report" / ".platform").read_text(encoding="utf-8")
