"""Reference dimensions reached through a degenerate (fact) dimension, and an MDX reference to a database dimension ID.

Found on the public LA Crime cube: a bridge measure group had nine
reference dimensions whose intermediate dimension is the degenerate dimension of the fact. The generator returned
without a word (no relationship, no report item), and a KPI that names `[Dim Date]` (the database dimension behind four
cube dimensions, none of them called that) was reported as a bare "unknown dimension".

The cases use a miniature project written here (orders, tags, status, region, a calendar played twice); nothing is
copied from the cube."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import apply_mdx_map  # noqa: E402
import gen_tmdl  # noqa: E402
import mdx_map  # noqa: E402
import parse_md  # noqa: E402

NS = ('xmlns="http://schemas.microsoft.com/analysisservices/2003/engine" '
      'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
      'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:msprop="urn:schemas-microsoft-com:xml-msprop" '
      'xmlns:msdata="urn:schemas-microsoft-com:xml-msdata"')

TABLES = {
    "dbo_Orders": [("OrderID", "xs:long"), ("StatusKey", "xs:int"), ("RegionKey", "xs:int"),
                   ("OrderDateKey", "xs:int"), ("ShipDateKey", "xs:int"), ("Amount", "xs:decimal")],
    "dbo_OrderTags": [("OrderID", "xs:long"), ("TagKey", "xs:int")],
    "dbo_Status": [("StatusKey", "xs:int"), ("StatusName", "xs:string")],
    "dbo_Region": [("RegionKey", "xs:int"), ("RegionName", "xs:string")],
    "dbo_Tag": [("TagKey", "xs:int"), ("TagName", "xs:string")],
    "dbo_Calendar": [("DateKey", "xs:int"), ("Year", "xs:int")],
}


def dsv():
    out = []
    for t, cols in TABLES.items():
        els = "".join(f'<xs:element name="{c}" msprop:DbColumnName="{c}" type="{ty}"/>' for c, ty in cols)
        out.append(f'<xs:element name="{t}" msprop:DbTableName="{t[4:]}" msprop:DbSchemaName="dbo" '
                   f'msprop:TableType="Table"><xs:complexType><xs:sequence>{els}</xs:sequence></xs:complexType>'
                   "</xs:element>")
    return (f"<DataSourceView {NS}><ID>V</ID><Name>V</Name><DataSourceID>S</DataSourceID><Schema>"
            '<xs:schema id="V"><xs:element name="V"><xs:complexType><xs:choice>' + "".join(out) +
            "</xs:choice></xs:complexType></xs:element></xs:schema></Schema></DataSourceView>")


def col(table, column, dtype="Integer"):
    return (f'<DataType>{dtype}</DataType><Source xsi:type="ColumnBinding"><TableID>{table}</TableID>'
            f"<ColumnID>{column}</ColumnID></Source>")


def attribute(aid, table, column, usage=None, name_col=None, hidden=False, dtype="Integer", rels=()):
    r = "".join(f"<AttributeRelationship><AttributeID>{x}</AttributeID></AttributeRelationship>" for x in rels)
    return (f"<Attribute><ID>{aid}</ID><Name>{aid}</Name>" + (f"<Usage>{usage}</Usage>" if usage else "") +
            f"<KeyColumns><KeyColumn>{col(table, column, dtype)}</KeyColumn></KeyColumns>" +
            (f'<NameColumn>{col(table, name_col, "WChar")}</NameColumn>' if name_col else "") +
            (f"<AttributeRelationships>{r}</AttributeRelationships>" if r else "") +
            ("<AttributeHierarchyVisible>false</AttributeHierarchyVisible>" if hidden else "") + "</Attribute>")


def dim(did, attrs):
    return (f"<Dimension {NS}><ID>{did}</ID><Name>{did}</Name><Source xsi:type=\"DataSourceViewBinding\">"
            f"<DataSourceViewID>V</DataSourceViewID></Source><Attributes>{''.join(attrs)}</Attributes></Dimension>")


def usage(kind, cube_dim, attr, table=None, column=None, extra=""):
    keys = f"<KeyColumns><KeyColumn>{col(table, column)}</KeyColumn></KeyColumns>" if table else ""
    return (f'<Dimension xsi:type="{kind}MeasureGroupDimension"><CubeDimensionID>{cube_dim}</CubeDimensionID>'
            f"<Attributes><Attribute><AttributeID>{attr}</AttributeID>{keys}<Type>Granularity</Type></Attribute>"
            f"</Attributes>{extra}</Dimension>")


def reference(cube_dim, attr, via, via_attr):
    return usage("Reference", cube_dim, attr, extra=f"<IntermediateCubeDimensionID>{via}</IntermediateCubeDimensionID>"
                 f"<IntermediateGranularityAttributeID>{via_attr}</IntermediateGranularityAttributeID>"
                 "<Materialization>Regular</Materialization>")


def cube(bridge_to_orders=True, goal=None):
    cube_dims = [("Orders", "Orders"), ("Status", "Status"), ("Region", "Region"), ("Tag", "Tag"),
                 ("Date Ordered", "Calendar"), ("Date Shipped", "Calendar")]
    cd = "".join(f"<Dimension><ID>{i}</ID><Name>{i}</Name><DimensionID>{d}</DimensionID></Dimension>"
                 for i, d in cube_dims)
    orders = (usage("Degenerate", "Orders", "OrderID", "dbo_Orders", "OrderID") +
              usage("Regular", "Status", "StatusKey", "dbo_Orders", "StatusKey") +
              usage("Regular", "Region", "RegionKey", "dbo_Orders", "RegionKey") +
              usage("Regular", "Date Ordered", "DateKey", "dbo_Orders", "OrderDateKey") +
              usage("Regular", "Date Shipped", "DateKey", "dbo_Orders", "ShipDateKey") +
              '<Dimension xsi:type="ManyToManyMeasureGroupDimension"><CubeDimensionID>Tag</CubeDimensionID>'
              "<MeasureGroupID>OrderTags</MeasureGroupID></Dimension>")
    tags = ((usage("Regular", "Orders", "OrderID", "dbo_OrderTags", "OrderID") if bridge_to_orders else "") +
            usage("Regular", "Tag", "TagKey", "dbo_OrderTags", "TagKey") +
            reference("Status", "StatusKey", "Orders", "StatusKey") +
            reference("Region", "RegionKey", "Orders", "RegionKey") +
            reference("Date Shipped", "DateKey", "Orders", "ShipDateKey"))
    mg = lambda i, measures, dims: (  # noqa: E731
        f"<MeasureGroup><ID>{i}</ID><Name>{i}</Name><Measures>{measures}</Measures><Dimensions>{dims}</Dimensions>"
        "</MeasureGroup>")
    amount = (f"<Measure><ID>Amount</ID><Name>Amount</Name><Source>{col('dbo_Orders', 'Amount', 'Double')}</Source>"
              "</Measure>")
    rows = lambda t, n: (f"<Measure><ID>{n}</ID><Name>{n}</Name><AggregateFunction>Count</AggregateFunction>"  # noqa: E731
                         f'<Source><DataType>Integer</DataType><Source xsi:type="RowBinding"><TableID>{t}</TableID>'
                         "</Source></Source></Measure>")
    kpi = ""
    if goal:
        kpi = ("<Kpis><Kpi><ID>K</ID><Name>Growth</Name><Value>[Measures].[Amount]</Value>"
               f"<Goal>{goal}</Goal><Status>1</Status></Kpi></Kpis>")
    return (f"<Cube {NS}><ID>C</ID><Name>C</Name><Dimensions>{cd}</Dimensions><MeasureGroups>" +
            mg("Orders", amount + rows("dbo_Orders", "Order Count"), orders) +
            mg("OrderTags", rows("dbo_OrderTags", "Tag Rows"), tags) +
            f"</MeasureGroups><MdxScripts><MdxScript><Commands><Command><Text>CALCULATE;</Text></Command></Commands>"
            f"</MdxScript></MdxScripts>{kpi}</Cube>")


def write_project(folder, name_on_status_key=False, **kw):
    ds = (f'<DataSource {NS} xsi:type="RelationalDataSource"><ID>S</ID><Name>S</Name><ConnectionString>'
          "Provider=MSOLEDBSQL;Data Source=localhost;Initial Catalog=Mini;Integrated Security=SSPI</ConnectionString>"
          "<ImpersonationInfo><ImpersonationMode>ImpersonateServiceAccount</ImpersonationMode></ImpersonationInfo>"
          "</DataSource>")
    files = {
        "S.ds": ds, "V.dsv": dsv(),
        "Orders.dim": dim("Orders", [
            attribute("OrderID", "dbo_Orders", "OrderID", "Key", dtype="BigInt",
                      rels=("StatusKey", "RegionKey", "OrderDateKey", "ShipDateKey")),
            attribute("StatusKey", "dbo_Orders", "StatusKey", hidden=True, name_col="Amount" if name_on_status_key else None),
            attribute("RegionKey", "dbo_Orders", "RegionKey", hidden=True),
            attribute("OrderDateKey", "dbo_Orders", "OrderDateKey", hidden=True),
            attribute("ShipDateKey", "dbo_Orders", "ShipDateKey", hidden=True)]),
        "Status.dim": dim("Status", [attribute("StatusKey", "dbo_Status", "StatusKey", "Key", "StatusName")]),
        "Region.dim": dim("Region", [attribute("RegionKey", "dbo_Region", "RegionKey", "Key", "RegionName")]),
        "Tag.dim": dim("Tag", [attribute("TagKey", "dbo_Tag", "TagKey", "Key", "TagName")]),
        "Calendar.dim": dim("Calendar", [attribute("DateKey", "dbo_Calendar", "DateKey", "Key"),
                                         attribute("Year", "dbo_Calendar", "Year")]),
        "C.cube": cube(**kw),
    }
    for n, body in files.items():
        (folder / n).write_text(body, encoding="utf-8")


def build(tmp_path, **kw):
    write_project(tmp_path, **kw)
    gen = gen_tmdl.Generator(parse_md.parse_project(str(tmp_path))).build()
    return gen


def items(gen, feature):
    return [i for i in gen.report.items if i["feature"] == feature]


def rels(gen):
    """(from table, to table) of every relationship; the column names carry generator suffixes."""
    return [(r.from_table, r.to_table) for r in gen.relationships]


def test_reference_through_the_fact_dimension_is_reported_and_reachable(tmp_path):
    gen = build(tmp_path)
    got = items(gen, "reference dimension via fact dimension")
    assert len(got) == 1 and got[0]["status"] == "converted"
    detail = got[0]["detail"]
    assert "3 reference dimensions" in detail and "'Status'" in detail and "'Region'" in detail
    assert "'Date Shipped'" in detail
    # the relationships the fact has anyway carry them; the bridge reaches the fact
    r = rels(gen)
    assert ("Orders", "Status") in r and ("Orders", "Region") in r and ("OrderTags", "Orders") in r
    # no relationship is added twice
    assert r.count(("Orders", "Status")) == 1 and r.count(("Orders", "Region")) == 1
    # Date Shipped shares the calendar table with Date Ordered: said in the item
    assert "share one table with other roles" in detail and "USERELATIONSHIP" in detail


def test_bridge_without_a_path_to_the_fact_is_reported_not_silent(tmp_path):
    gen = build(tmp_path, bridge_to_orders=False)
    got = items(gen, "reference dimension via fact dimension")
    assert len(got) == 1 and got[0]["status"] == "skipped"
    assert "cannot be sliced" in got[0]["detail"] and "has no relationship to 'Orders'" in got[0]["detail"]


def test_reference_item_does_not_depend_on_the_order_of_measure_groups(tmp_path):
    write_project(tmp_path)
    ir = parse_md.parse_project(str(tmp_path))
    ir["cubes"][0]["measure_groups"].reverse()
    gen = gen_tmdl.Generator(ir).build()
    got = items(gen, "reference dimension via fact dimension")
    assert len(got) == 1 and got[0]["status"] == "converted"
    assert ("Orders", "Region") in rels(gen)


def test_database_dimension_id_is_named_in_the_reason(tmp_path):
    gen = build(tmp_path)
    spec = mdx_map.spec_from_generator(gen)
    assert spec["dim_ids"] == {"calendar": ["Date Ordered", "Date Shipped"]}
    tr = mdx_map.Translator(spec)
    with pytest.raises(mdx_map.Unsupported) as e:
        tr.dim("Calendar")
    msg = e.value.reason
    assert "database dimension behind the cube dimensions [Date Ordered], [Date Shipped]" in msg
    assert "does not resolve it" in msg
    # a name that is no dimension at all keeps the plain reason
    with pytest.raises(mdx_map.Unsupported, match=r"^unknown dimension \[Nothing\]$"):
        mdx_map.Translator(spec).dim("Nothing")


def test_manual_kpi_carries_the_mapping_reason(tmp_path):
    goal = ("([Measures].[Amount], ParallelPeriod([Calendar].[Year].[Year], 1, "
            "[Calendar].[Year].CurrentMember))")
    gen = build(tmp_path, goal=goal)
    apply_mdx_map.apply(gen)
    kpi = [i for i in gen.report.items if i["feature"] == "KPI" and i["status"] == "manual"]
    assert len(kpi) == 1
    assert "Mapping layer:" in kpi[0]["detail"]
    assert "database dimension behind the cube dimensions" in kpi[0]["detail"]


def test_name_column_on_the_intermediate_attribute_does_not_make_a_second_relationship(tmp_path):
    gen = build(tmp_path, name_on_status_key=True)
    pairs = rels(gen)
    assert pairs.count(("Orders", "Status")) == 1, "the join uses the key column, not the name column"
    rel = next(r for r in gen.relationships if (r.from_table, r.to_table) == ("Orders", "Status"))
    assert rel.active
    got = items(gen, "reference dimension via fact dimension")
    assert "'Status' share one table" not in got[0]["detail"]
