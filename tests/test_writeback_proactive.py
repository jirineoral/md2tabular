"""Writeback partitions and proactive caching must show up as gaps, never be converted silently.

Found on a public cube with three writeback partitions: each was bound to a
table of its own (DbTableName), the generator read it as one more partition of the fact table and doubled the facts.
The cases here use the repo's own synthetic scope-demo project and hand-written XML."""
import copy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402

DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
needs_demo = pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")

PARTITIONS = """<Cube xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <ID>C</ID><Name>C</Name>
  <MeasureGroups><MeasureGroup><ID>MG</ID><Name>MG</Name>
    <Partitions>
      <Partition><ID>Data</ID><Name>Data</Name>
        <Source xsi:type="TableBinding"><DataSourceViewID>v</DataSourceViewID><TableID>dbo_F</TableID></Source>
        <StorageMode>Molap</StorageMode></Partition>
      <Partition><ID>WB</ID><Name>WB</Name>
        <Source xsi:type="TableBinding"><DataSourceID>s</DataSourceID><DbTableName>F_WB</DbTableName></Source>
        <StorageMode>Molap</StorageMode><Type>Writeback</Type>
        <ProactiveCaching><Enabled>true</Enabled></ProactiveCaching></Partition>
      <Partition><ID>Off</ID><Name>Off</Name>
        <Source xsi:type="TableBinding"><DataSourceViewID>v</DataSourceViewID><TableID>dbo_F</TableID></Source>
        <ProactiveCaching><Enabled>false</Enabled></ProactiveCaching></Partition>
    </Partitions>
  </MeasureGroup></MeasureGroups>
</Cube>"""


def test_partition_type_table_and_proactive_flag_are_parsed(tmp_path):
    f = tmp_path / "C.partitions"
    f.write_text(PARTITIONS, encoding="utf-8")
    cube = {"measure_groups": [{"id": "MG", "partitions": [], "aggregation_designs": 0}]}
    parse_md.parse_partitions(str(f), cube)
    data, wb, off = cube["measure_groups"][0]["partitions"]
    assert (data["type"], wb["type"], off["type"]) == ("Data", "Writeback", "Data")
    assert wb["db_table"] == "F_WB" and data["db_table"] is None
    assert [data["proactive_caching"], wb["proactive_caching"], off["proactive_caching"]] == [False, True, False]


@pytest.fixture(scope="module")
def ir():
    return parse_md.parse_project(DEMO)


def part(name, **kw):
    return {"id": name, "name": name, "source_kind": "TableBinding", "table": None, "query": None,
            "storage_mode": "Molap", "slice": None, "type": "Data", "db_table": None,
            "proactive_caching": False, **kw}


def rows(gen, feature):
    return [i for i in gen.report.items if i["feature"] == feature]


@needs_demo
def test_writeback_partition_is_dropped_from_the_fact_and_reported(ir):
    ir2 = copy.deepcopy(ir)
    g = ir2["cubes"][0]["measure_groups"][0]
    g["partitions"] = [part("Data"), part("Data WB", type="Writeback", db_table="F_WB")]
    gen = gen_tmdl.Generator(ir2).build()
    fact = gen.mg_table[g["id"]]
    assert [n for n, _ in fact.source.partitions] == ["Data"], "writeback partition must not become a fact partition"
    wb = rows(gen, "Writeback")
    assert len(wb) == 1 and wb[0]["status"] == "manual" and "Data WB" in wb[0]["detail"]
    assert gen.cube["measure_groups"][0]["writeback_partitions"][0]["name"] == "Data WB"
    assert [p["name"] for p in g["partitions"]] == ["Data", "Data WB"], "the input IR is not changed"
    assert "writeback_partitions" not in g


@needs_demo
def test_only_writeback_partition_leaves_one_default_partition(ir):
    ir2 = copy.deepcopy(ir)
    g = ir2["cubes"][0]["measure_groups"][0]
    g["partitions"] = [part("WB", type="Writeback", db_table="F_WB")]
    gen = gen_tmdl.Generator(ir2).build()
    assert not gen.mg_table[g["id"]].source.partitions
    assert len(rows(gen, "Writeback")) == 1


@needs_demo
def test_proactive_caching_on_partition_and_dimension_is_a_gap(ir):
    ir2 = copy.deepcopy(ir)
    g = ir2["cubes"][0]["measure_groups"][0]
    g["partitions"] = [part("On", proactive_caching=True), part("Off")]
    dim_id = next(iter(ir2["dimensions"]))
    ir2["dimensions"][dim_id]["proactive_caching"] = True
    gen = gen_tmdl.Generator(ir2).build()
    pc = rows(gen, "ProactiveCaching")
    assert sorted(r["area"] for r in pc) == ["dimension", "measure group"]
    assert all(r["status"] == "manual" for r in pc)
    assert "'On'" in next(r for r in pc if r["area"] == "measure group")["detail"]


@needs_demo
def test_no_gap_rows_without_the_features(ir):
    gen = gen_tmdl.Generator(copy.deepcopy(ir)).build()
    assert not rows(gen, "Writeback") and not rows(gen, "ProactiveCaching")


CUBE_XML = """<Cube xmlns="http://schemas.microsoft.com/analysisservices/2003/engine">
  <ID>C</ID><Name>C</Name>
  <ProactiveCaching><Enabled>true</Enabled></ProactiveCaching>
  <MeasureGroups>
    <MeasureGroup><ID>On</ID><Name>On</Name><ProactiveCaching><Enabled>true</Enabled></ProactiveCaching></MeasureGroup>
    <MeasureGroup><ID>Off</ID><Name>Off</Name><ProactiveCaching><Enabled>false</Enabled></ProactiveCaching></MeasureGroup>
    <MeasureGroup><ID>None</ID><Name>None</Name></MeasureGroup>
  </MeasureGroups>
</Cube>"""


def test_proactive_caching_is_read_on_cube_and_measure_group(tmp_path):
    f = tmp_path / "C.cube"
    f.write_text(CUBE_XML, encoding="utf-8")
    cube = parse_md.parse_cube(str(f))
    assert cube["proactive_caching"] is True
    assert [g["proactive_caching"] for g in cube["measure_groups"]] == [True, False, False]


@needs_demo
def test_proactive_caching_on_cube_and_measure_group_is_a_gap(ir):
    ir2 = copy.deepcopy(ir)
    ir2["cubes"][0]["proactive_caching"] = True
    ir2["cubes"][0]["measure_groups"][0]["proactive_caching"] = True
    gen = gen_tmdl.Generator(ir2).build()
    areas = sorted(r["area"] for r in rows(gen, "ProactiveCaching"))
    assert areas == ["cube", "measure group"]
    assert all(r["status"] == "manual" for r in rows(gen, "ProactiveCaching"))
