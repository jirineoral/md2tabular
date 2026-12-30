"""Synthetic SSAS Multidimensional project for role-playing dimensions and reference dimensions through a degenerate
dimension (the shape of the public LA Crime cube, written from scratch with neutral names: orders, tags, a calendar).

Cube `Role Copy`:
  * measure group `Orders` (fact): degenerate dimension `Orders`, regular `Status`, `Region`, the calendar twice
    (`Date Ordered`, `Date Shipped`), many-to-many `Tag` through `Order Tags`. It does NOT use `Channel`.
  * measure group `Order Tags` (bridge): regular `Orders` and `Tag`; reference dimensions through the degenerate
    dimension `Orders`: `Status`, `Region`, `Channel` (only the bridge reaches it), and the calendar twice more as
    `Orders - Date Ordered`, `Orders - Date Shipped` (cube dimensions that only the bridge has).

Used by the tests (`write_project` into a temporary folder) and, with `--sql --project`, to build a small database in
LocalDB and the project folder for tools/deploy_md.py (numbers MD vs Tabular on the local engines).

  python tools/synthetic/build_role_copy_demo.py --sql --project [--server "(localdb)\\MSSQLLocalDB"]
         [--database MD2TabRoleCopy] [--out out/role-copy-demo/project]
"""
import argparse
import os
import sys
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

NS_DECL = ('xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"')
DSV_NS = ('xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:msdata="urn:schemas-microsoft-com:xml-msdata" '
          'xmlns:msprop="urn:schemas-microsoft-com:xml-msprop"')
DS_ID = DSV_ID = "Role Copy DW"
CUBE = "Role Copy"

# SQL type -> DSV XSD type
TABLES = {
    "dbo_FactOrders": ("FactOrders", [("OrderID", "xs:long"), ("StatusKey", "xs:int"), ("RegionKey", "xs:int"),
                                      ("ChannelKey", "xs:int"), ("AltChannelKey", "xs:int"),
                                      ("OrderDateKey", "xs:int"), ("ShipDateKey", "xs:int"),
                                      ("Amount", "xs:double")]),
    "dbo_FactOrderTags": ("FactOrderTags", [("OrderID", "xs:long"), ("TagKey", "xs:int")]),
    "dbo_DimStatus": ("DimStatus", [("StatusKey", "xs:int"), ("StatusName", "xs:string")]),
    "dbo_DimRegion": ("DimRegion", [("RegionKey", "xs:int"), ("RegionName", "xs:string")]),
    "dbo_DimChannel": ("DimChannel", [("ChannelKey", "xs:int"), ("ChannelName", "xs:string")]),
    "dbo_DimTag": ("DimTag", [("TagKey", "xs:int"), ("TagName", "xs:string")]),
    "dbo_DimCalendar": ("DimCalendar", [("DateKey", "xs:int"), ("YearNo", "xs:int")]),
}

STATUS = {1: "Open", 2: "Closed"}
REGION = {1: "North", 2: "South"}
CHANNEL = {1: "Web", 2: "Shop"}
TAG = {1: "Gift", 2: "Rush", 3: "Fragile", 4: "Bulk"}
CALENDAR = {1: 2020, 2: 2020, 3: 2021, 4: 2021, 5: 2022, 6: 2022}


def orders():
    """(OrderID, StatusKey, RegionKey, ChannelKey, AltChannelKey, OrderDateKey, ShipDateKey, Amount): the ordered and
    the shipped date differ for most orders, so every calendar role gives its own numbers."""
    out = []
    for i in range(1, 13):
        ordered = (i - 1) // 2 + 1
        shipped = min(6, ordered + i % 3)
        out.append((i, 1 + i % 2, 1 + (i // 2) % 2, 1 + (i // 3) % 2, 2 - (i // 3) % 2, ordered, shipped, i * 10.0))
    return out


def order_tags():
    out = []
    for i in range(1, 13):
        tags = {i % 4 + 1}
        if i % 2 == 0:
            tags.add((i + 1) % 4 + 1)
        if i % 3 == 0:
            tags.add((i + 2) % 4 + 1)
        out += [(i, t) for t in sorted(tags)]
    return out


# ---------------------------------------------------------------- SQL

def build_sql(server, database, force=False):
    import pyodbc
    cs = f"Driver={{ODBC Driver 18 for SQL Server}};Server={server};Trusted_Connection=yes;TrustServerCertificate=yes"
    con = pyodbc.connect(cs + ";Database=master", autocommit=True)
    if con.execute("SELECT DB_ID(?)", database).fetchone()[0] is not None and not force:
        sys.exit(f"database {database} exists on {server}; pass --force to drop and rebuild it")
    con.execute(f"IF DB_ID('{database}') IS NOT NULL BEGIN ALTER DATABASE [{database}] SET SINGLE_USER WITH "
                f"ROLLBACK IMMEDIATE; DROP DATABASE [{database}] END")
    con.execute(f"CREATE DATABASE [{database}]")
    con.close()
    con = pyodbc.connect(cs + f";Database={database}", autocommit=False)
    cur = con.cursor()
    cur.execute("CREATE TABLE dbo.FactOrders (OrderID bigint NOT NULL, StatusKey int NOT NULL, RegionKey int NOT NULL, "
                "ChannelKey int NOT NULL, AltChannelKey int NOT NULL, OrderDateKey int NOT NULL, "
                "ShipDateKey int NOT NULL, Amount float NOT NULL)")
    cur.execute("CREATE TABLE dbo.FactOrderTags (OrderID bigint NOT NULL, TagKey int NOT NULL)")
    for t, key, name in (("DimStatus", "StatusKey", "StatusName"), ("DimRegion", "RegionKey", "RegionName"),
                         ("DimChannel", "ChannelKey", "ChannelName"), ("DimTag", "TagKey", "TagName")):
        cur.execute(f"CREATE TABLE dbo.{t} ({key} int PRIMARY KEY, {name} nvarchar(30) NOT NULL)")
    cur.execute("CREATE TABLE dbo.DimCalendar (DateKey int PRIMARY KEY, YearNo int NOT NULL)")
    cur.executemany("INSERT dbo.FactOrders VALUES (?,?,?,?,?,?,?,?)", orders())
    cur.executemany("INSERT dbo.FactOrderTags VALUES (?,?)", order_tags())
    for t, rows in (("DimStatus", STATUS), ("DimRegion", REGION), ("DimChannel", CHANNEL), ("DimTag", TAG)):
        cur.executemany(f"INSERT dbo.{t} VALUES (?,?)", list(rows.items()))
    cur.executemany("INSERT dbo.DimCalendar VALUES (?,?)", list(CALENDAR.items()))
    con.commit()
    con.close()
    print("database", database, "built on", server)


# ---------------------------------------------------------------- ASSL


def x(tag, value):
    return f"<{tag}>{escape(str(value))}</{tag}>"


def element(c, ty):
    head = f'<xs:element name="{c}" msprop:DbColumnName="{c}" msprop:FriendlyName="{c}"'
    if ty != "xs:string":
        return head + f' type="{ty}"/>'
    return (head + '><xs:simpleType><xs:restriction base="xs:string"><xs:maxLength value="30"/></xs:restriction>'
            "</xs:simpleType></xs:element>")


def dsv_xml():
    out = []
    for tid, (dbt, cols) in TABLES.items():
        els = "".join(element(c, ty) for c, ty in cols)
        out.append(f'<xs:element name="{tid}" msprop:FriendlyName="{dbt}" msprop:DbSchemaName="dbo" '
                   f'msprop:DbTableName="{dbt}" msprop:TableType="Table"><xs:complexType><xs:sequence>{els}'
                   "</xs:sequence></xs:complexType></xs:element>")
    return (f'<DataSourceView {NS_DECL}>{x("ID", DSV_ID)}{x("Name", DSV_ID)}{x("DataSourceID", DS_ID)}<Schema>'
            f'<xs:schema id="RoleCopy" xmlns="" {DSV_NS}><xs:element name="RoleCopy" msdata:IsDataSet="true" '
            'msdata:UseCurrentLocale="true"><xs:complexType><xs:choice minOccurs="0" maxOccurs="unbounded">'
            + "".join(out) + "</xs:choice></xs:complexType></xs:element></xs:schema></Schema></DataSourceView>")


def ds_xml(server, database):
    return (f'<DataSource {NS_DECL} xsi:type="RelationalDataSource">{x("ID", DS_ID)}{x("Name", DS_ID)}'
            f"<ConnectionString>Provider=MSOLEDBSQL;Data Source={server};Initial Catalog={database};"
            "Integrated Security=SSPI</ConnectionString><ImpersonationInfo><ImpersonationMode>"
            "ImpersonateServiceAccount</ImpersonationMode></ImpersonationInfo><Timeout>PT0S</Timeout></DataSource>")


def col(table, column, dtype="Integer"):
    return (f'<DataType>{dtype}</DataType><Source xsi:type="ColumnBinding"><TableID>{table}</TableID>'
            f"<ColumnID>{column}</ColumnID></Source>")


def attribute(aid, table, column, usage=None, name_col=None, hidden=False, dtype="Integer", rels=()):
    r = "".join(f"<AttributeRelationship><AttributeID>{a}</AttributeID></AttributeRelationship>" for a in rels)
    return (f"<Attribute><ID>{aid}</ID><Name>{aid}</Name>" + (f"<Usage>{usage}</Usage>" if usage else "") +
            f"<KeyColumns><KeyColumn>{col(table, column, dtype)}</KeyColumn></KeyColumns>" +
            (f'<NameColumn>{col(table, name_col, "WChar")}</NameColumn>' if name_col else "") +
            (f"<AttributeRelationships>{r}</AttributeRelationships>" if r else "") +
            ("<AttributeHierarchyVisible>false</AttributeHierarchyVisible>" if hidden else "") +
            "<OrderBy>Key</OrderBy></Attribute>")


def dim(did, attrs):
    return (f'<Dimension {NS_DECL}>{x("ID", did)}{x("Name", did)}<Type>Regular</Type>'
            f'<Source xsi:type="DataSourceViewBinding"><DataSourceViewID>{DSV_ID}</DataSourceViewID></Source>'
            f"<ErrorConfiguration><KeyNotFound>ReportAndStop</KeyNotFound><KeyDuplicate>IgnoreError</KeyDuplicate>"
            f"<NullKeyNotAllowed>ReportAndStop</NullKeyNotAllowed></ErrorConfiguration>"
            f"<Attributes>{''.join(attrs)}</Attributes></Dimension>")


def usage(kind, cube_dim, attr, table=None, column=None, extra=""):
    dtype = "BigInt" if column == "OrderID" else "Integer"
    keys = f"<KeyColumns><KeyColumn>{col(table, column, dtype)}</KeyColumn></KeyColumns>" if table else ""
    return (f'<Dimension xsi:type="{kind}MeasureGroupDimension"><CubeDimensionID>{cube_dim}</CubeDimensionID>'
            f"<Attributes><Attribute><AttributeID>{attr}</AttributeID>{keys}<Type>Granularity</Type></Attribute>"
            f"</Attributes>{extra}</Dimension>")


def reference(cube_dim, attr, via, via_attr):
    return usage("Reference", cube_dim, attr,
                 extra=f"<IntermediateCubeDimensionID>{via}</IntermediateCubeDimensionID>"
                       f"<IntermediateGranularityAttributeID>{via_attr}</IntermediateGranularityAttributeID>"
                       "<Materialization>Regular</Materialization>")


def rows(table, name):
    return (f"<Measure><ID>{name}</ID><Name>{name}</Name><AggregateFunction>Count</AggregateFunction>"
            f'<Source><DataType>Integer</DataType><Source xsi:type="RowBinding"><TableID>{table}</TableID>'
            "</Source></Source></Measure>")


def cube_xml(alt_channel=False, **_):
    """alt_channel: the fact also uses the database dimension Channel, through another cube dimension and column;
    the bridge reaches it through the degenerate dimension on `ChannelKey`."""
    cube_dims = [("Orders", "Orders"), ("Status", "Status"), ("Region", "Region"), ("Channel", "Channel"),
                 ("Tag", "Tag"), ("Date Ordered", "Calendar"), ("Date Shipped", "Calendar"),
                 ("Orders - Date Ordered", "Calendar"), ("Orders - Date Shipped", "Calendar")]
    if alt_channel:
        cube_dims.append(("Channel Alt", "Channel"))
    cd = "".join(f"<Dimension><ID>{i}</ID><Name>{i}</Name><DimensionID>{d}</DimensionID></Dimension>"
                 for i, d in cube_dims)
    f, tg = "dbo_FactOrders", "dbo_FactOrderTags"
    orders_mg = (usage("Degenerate", "Orders", "OrderID", f, "OrderID") +
                 usage("Regular", "Status", "StatusKey", f, "StatusKey") +
                 usage("Regular", "Region", "RegionKey", f, "RegionKey") +
                 (usage("Regular", "Channel Alt", "ChannelKey", f, "AltChannelKey") if alt_channel else "") +
                 usage("Regular", "Date Ordered", "DateKey", f, "OrderDateKey") +
                 usage("Regular", "Date Shipped", "DateKey", f, "ShipDateKey") +
                 '<Dimension xsi:type="ManyToManyMeasureGroupDimension"><CubeDimensionID>Tag</CubeDimensionID>'
                 "<MeasureGroupID>Order Tags</MeasureGroupID></Dimension>")
    tags_mg = (usage("Regular", "Orders", "OrderID", tg, "OrderID") + usage("Regular", "Tag", "TagKey", tg, "TagKey") +
               reference("Status", "StatusKey", "Orders", "StatusKey") +
               reference("Region", "RegionKey", "Orders", "RegionKey") +
               reference("Channel", "ChannelKey", "Orders", "ChannelKey") +
               reference("Orders - Date Ordered", "DateKey", "Orders", "OrderDateKey") +
               reference("Orders - Date Shipped", "DateKey", "Orders", "ShipDateKey"))

    def mg(i, measures, dims):
        return (f"<MeasureGroup><ID>{i}</ID><Name>{i}</Name><Measures>{measures}</Measures>"
                f"<StorageMode>Molap</StorageMode><Dimensions>{dims}</Dimensions></MeasureGroup>")
    amount = (f"<Measure><ID>Amount</ID><Name>Amount</Name><AggregateFunction>Sum</AggregateFunction><Source>"
              f"{col(f, 'Amount', 'Double')}</Source></Measure>")
    return (f"<Cube {NS_DECL}>{x('ID', CUBE)}{x('Name', CUBE)}<Dimensions>{cd}</Dimensions><MeasureGroups>"
            + mg("Orders", amount + rows(f, "Order Count"), orders_mg)
            + mg("Order Tags", rows(tg, "Tag Rows"), tags_mg)
            + f"</MeasureGroups><Source><DataSourceViewID>{DSV_ID}</DataSourceViewID></Source>"
            "<MdxScripts><MdxScript><ID>MdxScript</ID><Name>MdxScript</Name><Commands><Command><Text>CALCULATE;"
            "</Text></Command></Commands></MdxScript></MdxScripts></Cube>")


def partitions_xml():
    def part(mg, table):
        return (f"<MeasureGroup>{x('ID', mg)}<Partitions><Partition>{x('ID', mg)}{x('Name', mg)}"
                f'<Source xsi:type="DsvTableBinding"><DataSourceViewID>{DSV_ID}</DataSourceViewID>'
                f"<TableID>{table}</TableID></Source><StorageMode>Molap</StorageMode></Partition></Partitions>"
                "</MeasureGroup>")
    return (f"<Cube {NS_DECL}>{x('ID', CUBE)}<MeasureGroups>" + part("Orders", "dbo_FactOrders")
            + part("Order Tags", "dbo_FactOrderTags") + "</MeasureGroups></Cube>")


def write_project(folder, server=r"(localdb)\MSSQLLocalDB", database="MD2TabRoleCopy", **kw):
    """Write the ASSL files of the project into `folder` (an existing directory)."""
    folder = str(folder)
    files = {
        f"{DS_ID}.ds": ds_xml(server, database), f"{DSV_ID}.dsv": dsv_xml(),
        "Orders.dim": dim("Orders", [
            attribute("OrderID", "dbo_FactOrders", "OrderID", "Key", dtype="BigInt",
                      rels=("StatusKey", "RegionKey", "ChannelKey", "OrderDateKey", "ShipDateKey")),
            attribute("StatusKey", "dbo_FactOrders", "StatusKey", hidden=True),
            attribute("RegionKey", "dbo_FactOrders", "RegionKey", hidden=True),
            attribute("ChannelKey", "dbo_FactOrders", "ChannelKey", hidden=True),
            attribute("OrderDateKey", "dbo_FactOrders", "OrderDateKey", hidden=True),
            attribute("ShipDateKey", "dbo_FactOrders", "ShipDateKey", hidden=True)]),
        "Status.dim": dim("Status", [attribute("StatusKey", "dbo_DimStatus", "StatusKey", "Key", "StatusName")]),
        "Region.dim": dim("Region", [attribute("RegionKey", "dbo_DimRegion", "RegionKey", "Key", "RegionName")]),
        "Channel.dim": dim("Channel", [attribute("ChannelKey", "dbo_DimChannel", "ChannelKey", "Key", "ChannelName")]),
        "Tag.dim": dim("Tag", [attribute("TagKey", "dbo_DimTag", "TagKey", "Key", "TagName")]),
        "Calendar.dim": dim("Calendar", [attribute("DateKey", "dbo_DimCalendar", "DateKey", "Key"),
                                         attribute("Year", "dbo_DimCalendar", "YearNo")]),
        f"{CUBE}.cube": cube_xml(**kw), f"{CUBE}.partitions": partitions_xml(),
        f"{CUBE}.database": f'<Database {NS_DECL}>{x("ID", CUBE)}{x("Name", CUBE)}</Database>',
    }
    for n, body in files.items():
        with open(os.path.join(folder, n), "w", encoding="utf-8") as fh:
            fh.write(body)
    return folder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sql", action="store_true")
    ap.add_argument("--project", action="store_true")
    ap.add_argument("--server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--database", default="MD2TabRoleCopy")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "role-copy-demo", "project"))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.sql:
        build_sql(a.server, a.database, a.force)
    if a.project:
        os.makedirs(a.out, exist_ok=True)
        write_project(a.out, a.server, a.database)
        print("project written to", a.out)


if __name__ == "__main__":
    main()
