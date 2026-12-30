"""compare.py: what counts as unverified instead of fail, and what must stay a fail.

Found on a public cube: calculated measures that read quota measures
rewritten by an unconverted SCOPE were counted as failures although the conversion report marks them `review`
(dependency); and measures of a group with writeback differ by the cell writes MD adds. Neither excuse may hide a
real error: a fact read twice stays a fail."""
import copy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import compare  # noqa: E402
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402
import write_tmdl  # noqa: E402

BASE = {"Cost": "targeted by SCOPE/assignment (not converted)"}
DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
needs_demo = pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")


# ---- dependency_excuses

def test_direct_and_chained_readers_get_the_root_reason():
    because = {"Margin": ["Cost", "Price"], "Margin %": ["Margin", "Price"], "Other": ["Price"]}
    out = compare.dependency_excuses(because, BASE)
    assert set(out) == {"Margin", "Margin %"}
    assert out["Margin"].startswith("reads [Cost]") and BASE["Cost"] in out["Margin"]
    assert out["Margin %"].startswith("reads [Margin]") and out["Margin %"].count("reads [") == 1


def test_unrelated_and_base_measures_are_left_alone_and_cycles_end():
    assert compare.dependency_excuses({"Cost": ["Cost"], "X": ["Y"]}, BASE) == {}
    assert compare.dependency_excuses({"A": ["B"], "B": ["A"]}, BASE) == {}


def row(measure, status="fail", attr="Region", **kw):
    return {"dimension": "Territory", "attribute": attr, "measure": measure, "status": status, **kw}


def test_reader_is_unverified_only_where_the_measure_it_reads_does_not_pass():
    dep = ("reads [Cost]", ["Cost"])
    results = [row("Cost", "unverified", attr="Region"), row("Margin", attr="Region", _dep=dep),
               row("Cost", "pass", attr="Country"), row("Margin", attr="Country", _dep=dep)]
    compare.settle_gaps(results)
    by = {(r["attribute"], r["measure"]): r["status"] for r in results}
    assert by[("Region", "Margin")] == "unverified"
    assert by[("Country", "Margin")] == "fail", "Cost passes on Country, so Margin's difference is its own"
    assert all("_dep" not in r for r in results)


def test_reader_of_a_reader_follows_the_chain():
    results = [row("Cost", "unverified"), row("Margin", _dep=("r1", ["Cost"])),
               row("Margin %", _dep=("r2", ["Margin"]))]
    compare.settle_gaps(results)
    assert [r["status"] for r in results] == ["unverified"] * 3


def test_reader_whose_source_was_not_compared_stays_a_fail():
    results = [row("Margin", _dep=("r", ["Cost"]))]
    compare.settle_gaps(results)
    assert results[0]["status"] == "fail"


# ---- writeback

def cube(groups):
    return {"measure_groups": groups}


def test_writeback_group_measures_are_listed_only_for_groups_with_writeback_partitions():
    out = compare.writeback_excuses(cube([
        {"name": "Plan", "measures": [{"name": "Qty"}], "writeback_partitions": [{"name": "WB"}]},
        {"name": "Other", "measures": [{"name": "Count"}]},
        {"name": "Empty", "measures": [{"name": "Z"}], "writeback_partitions": []}]))
    assert set(out) == {"Qty"} and "writeback" in out["Qty"]


INFO = {"rows": 2, "abs_sum": 5.0}


def test_difference_within_the_size_of_the_writes_is_within():
    assert compare.writeback_check([("x", 472072.0, 472067.0)], INFO, "Sum") == "within"
    assert compare.writeback_check([("x", 472067.0, 472072.0)], INFO, "Sum") == "within"


def test_a_fact_read_twice_exceeds_the_writes():
    assert compare.writeback_check([("x", 472072.0, 944134.0)], INFO, "Sum") == "exceeds"


def test_empty_write_table_is_no_excuse():
    assert compare.writeback_check([("x", 10.0, 11.0)], {"rows": 0, "abs_sum": 0.0}, "Sum") == "exceeds"
    assert compare.writeback_check([("x", 10.0, 11.0)], {"rows": 3, "abs_sum": 0.0}, "Sum") == "exceeds"


def test_without_sql_numbers_a_whole_multiple_is_refused_and_a_small_difference_is_not():
    assert compare.writeback_check([("x", 100.0, 200.0)], None, "Sum") == "exceeds"
    assert compare.writeback_check([("x", 100.0, 300.0)], None, "Sum") == "exceeds"
    assert compare.writeback_check([("x", 472072.0, 472067.0)], None, "Sum") == "within"
    assert compare.writeback_check([("x", 100.0, 150.0)], None, "Sum") == "within"


def test_limit_is_only_trusted_for_sum_measures():
    # a Max measure can move by more than the sum of the writes; no bound, only the doubling test applies
    assert compare.writeback_check([("x", 100.0, 160.0)], INFO, "Max") == "within"
    assert compare.writeback_check([("x", 100.0, 200.0)], INFO, "Max") == "exceeds"


def test_settle_unverified_when_within_fail_when_exceeding():
    wb = "measure group has writeback (not converted): MD includes the cell writes"
    ok = [{"measure": "Qty", "status": "fail", "_wb_reason": wb, "_wb_check": "within"}]
    bad = [{"measure": "Qty", "status": "fail", "_wb_reason": wb, "_wb_check": "exceeds"}]
    compare.settle_gaps(ok)
    compare.settle_gaps(bad)
    assert ok[0]["status"] == "unverified"
    assert bad[0]["status"] == "fail" and "not excused" in bad[0]["reason"]


# ---- the annotation round trip, on real generator output

def test_parse_because_reads_json_and_the_old_comma_form():
    assert compare.parse_because('["A, B", "C"]') == ["A, B", "C"]
    assert compare.parse_because("A, C") == ["A", "C"]


@needs_demo
def test_names_with_a_comma_survive_the_tmdl_round_trip(tmp_path):
    ir = parse_md.parse_project(DEMO)
    old, new = "Cost Amount", "Cost, Amount"

    def rename(x):
        if isinstance(x, dict):
            return {k: rename(v) for k, v in x.items()}
        if isinstance(x, list):
            return [rename(v) for v in x]
        return x.replace(f"[{old}]", f"[{new}]") if isinstance(x, str) else x
    ir = copy.deepcopy(ir)
    for c in ir["cubes"]:
        c["mdx_script"] = rename(c["mdx_script"])
        for g in c["measure_groups"]:
            for m in g["measures"]:
                if m["name"] == old:
                    m["name"], m["id"] = new, new
    gen = gen_tmdl.Generator(ir).build()
    write_tmdl.write(gen, str(tmp_path), "demo", server="localhost", database="db")
    status, _, because = compare.read_tmdl_measures(str(tmp_path / "tables"))
    assert new in status, "the renamed measure is in the TMDL"
    assert because["Gross Margin"] == [new, "Sales Amount"]
