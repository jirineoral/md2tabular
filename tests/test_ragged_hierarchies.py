"""HideMemberIf -> hidden level column + hideMembers: hideBlankMembers (AW EE has NoName and OnlyChildWithParentName)."""
import copy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402

AW = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                  "AWDW2019Multidimensional-EE")
pytestmark = pytest.mark.skipif(not os.path.isdir(AW), reason="AW sample not downloaded")


@pytest.fixture(scope="module")
def ir():
    return parse_md.parse_project(AW)


def build(ir):
    return gen_tmdl.Generator(copy.deepcopy(ir)).build()


def table(gen, name):
    return gen.tables[name]


def hierarchy(t, name):
    return next(h for h in t.hierarchies if h.name == name)


def test_level_attribute_named_in_a_kpi_is_left_manual(ir):
    ir2 = copy.deepcopy(ir)
    ir2["cubes"][0]["kpis"] = list(ir2["cubes"][0].get("kpis") or []) + [
        {"id": "K", "name": "K", "value": "[Sales Territory].[Sales Territory Region].CurrentMember.Name"}]
    gen = gen_tmdl.Generator(ir2).build()
    assert hierarchy(table(gen, "Sales Territory"), "Sales Territory").hide_members is None


def test_parent_name_level_gets_a_blanked_level_column(ir):
    gen = build(ir)
    t = table(gen, "Sales Territory")
    h = hierarchy(t, "Sales Territory")
    assert h.hide_members == "hideBlankMembers"
    cols = [c for _, c in h.levels]
    assert cols[0] == "Sales Territory Group"
    assert cols[1] == "Sales Territory - Country Level"
    expr = t.source.select[t.columns[cols[1]].sql]
    assert expr.startswith("CASE WHEN") and "[SalesTerritoryGroup]" in expr and "THEN NULL" in expr
    # the region is compared with the country's own name, not with the blanked country level
    region = t.source.select[t.columns[cols[2]].sql]
    assert "Country Level" not in region and "[SalesTerritoryCountry]" in region
    # the attribute column keeps its values and stays the attribute hierarchy
    assert t.source.select[t.columns["Sales Territory Country"].sql] == "t0.[SalesTerritoryCountry]"
    assert t.columns[cols[1]].hidden


def test_no_name_level_is_nullif_empty_and_sorted_like_the_attribute(ir):
    gen = build(ir)
    t = table(gen, "Customer")
    h = hierarchy(t, "Customer Geography")
    lc = t.columns[[c for _, c in h.levels][1]]
    assert t.source.select[lc.sql].startswith("NULLIF(")
    attr = t.columns["State-Province"]
    if attr.sort_by:
        assert lc.sort_by, "a sorted attribute needs a sorted level column"
        sort_expr = t.source.outer[t.columns[lc.sort_by].sql]
        assert sort_expr.startswith("MIN(") and f"PARTITION BY q.[{lc.sql}]" in sort_expr
        assert (t.name, lc.name, lc.sort_by) in gen.pending_sort_checks


def test_report_says_review_with_the_only_child_difference(ir):
    gen = build(ir)
    rows = [i for i in gen.report.items if i["feature"] == "HideMemberIf"]
    assert len(rows) == 6
    review = {r["object"] for r in rows if r["status"] == "review"}
    assert review == {"Customer.Customer Geography.State-Province", "Sales Territory.Sales Territory.Country",
                      "Sales Territory.Sales Territory.Region"}
    # the AW EE script names [Geography].[State-Province] and [Promotion].[Promotion]: navigation stays on attributes
    manual = [r for r in rows if r["status"] == "manual"]
    assert len(manual) == 3 and all("MDX script or a KPI names" in r["detail"] for r in manual)
    only_child = [r for r in rows if r["status"] == "review" and "OnlyChild" in r["detail"]]
    assert only_child and all("only child" in r["detail"] for r in only_child)
    assert all("every level" in r["detail"] for r in rows if r["status"] == "review")


def test_hierarchy_named_in_the_mdx_script_is_left_manual(ir):
    ir2 = copy.deepcopy(ir)
    ir2["cubes"][0]["mdx_script"] = (ir2["cubes"][0].get("mdx_script") or "") + \
        "\nCREATE MEMBER CURRENTCUBE.[Measures].[X] AS [Sales Territory].[Sales Territory].CurrentMember.Name;"
    gen = gen_tmdl.Generator(ir2).build()
    h = hierarchy(table(gen, "Sales Territory"), "Sales Territory")
    assert h.hide_members is None
    assert [c for _, c in h.levels][1] == "Sales Territory Country"
    rows = [i for i in gen.report.items if i["feature"] == "HideMemberIf" and "Sales Territory." in i["object"]]
    assert rows and all(r["status"] == "manual" and "MDX script or a KPI names" in r["detail"] for r in rows)


def test_tmdl_writes_hide_members(ir, tmp_path):
    import write_tmdl
    gen = build(ir)
    write_tmdl.write(gen, str(tmp_path), "x")
    text = (tmp_path / "tables" / "Sales Territory.tmdl").read_text(encoding="utf-8")
    assert "hideMembers: hideBlankMembers" in text
