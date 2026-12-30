"""Synthetic SSAS Multidimensional demo for MDX script patterns (SCOPE assignments, FREEZE, utility dimension).

Fully synthetic, neutral fictional retail domain (stores, products, plan versions). Builds:
  1. a local SQL Server database with generated data   (--sql)
  2. an MD project folder (ASSL source files)           (--project)
The project is then deployed with tools/deploy_md.py and converted with md2tab like the Adventure Works samples.

  python tools/synthetic/build_scope_demo.py --sql --project [--server "(localdb)\\MSSQLLocalDB"]
         [--database MD2TabScopeDemo] [--out samples/scope-demo/RetailPlanning] [--script <file.mdx>]
"""
import argparse
import json
import datetime
import os
import random
import sys
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT_OUT = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
DEFAULT_SCRIPT = os.path.join(ROOT, "samples", "scope-demo", "script.mdx")

REGIONS = {1: "North", 2: "South", 0: "Unassigned"}
STORES = {1: ("Store 01", 1), 2: ("Store 02", 1), 3: ("Store 03", 2), 4: ("Store 04", 2), 5: ("Store 05", 2),
          -1: ("Unassigned", 0)}
CATEGORIES = {1: "Tools", 2: "Garden", 3: "Paint"}
PRODUCTS = {1: ("Hammer", 1), 2: ("Drill", 1), 3: ("Hose", 2), 4: ("Rake", 2), 5: ("Primer", 3), 6: ("Gloss", 3)}
VERSIONS = {1: "Actual", 2: "Forecast", 3: "Budget"}
VIEWS = {1: "Current", 2: "Prior Year", 3: "YTD", 4: "Prior Year YTD", 5: "Var PY", 6: "Var PY %"}
FIRST, LAST = datetime.date(2024, 1, 1), datetime.date(2025, 12, 31)
ACTUAL_UNTIL = datetime.date(2025, 6, 30)     # actuals exist up to here; forecast covers 2025 H2
FORECAST_FROM = datetime.date(2025, 4, 1)     # forecast overlaps actuals by one quarter


# ---------------------------------------------------------------- SQL


def sql_tables():
    return [
        "CREATE TABLE dbo.DimDate (DateKey int PRIMARY KEY, FullDate date NOT NULL, DateName nvarchar(20) NOT NULL, "
        "MonthKey int NOT NULL, MonthName nvarchar(20) NOT NULL, QuarterKey int NOT NULL, QuarterName nvarchar(20) "
        "NOT NULL, YearKey int NOT NULL, YearName nvarchar(10) NOT NULL)",
        "CREATE TABLE dbo.DimStore (StoreKey int PRIMARY KEY, StoreName nvarchar(30) NOT NULL, RegionKey int NOT NULL, "
        "RegionName nvarchar(30) NOT NULL)",
        "CREATE TABLE dbo.DimProduct (ProductKey int PRIMARY KEY, ProductName nvarchar(30) NOT NULL, "
        "CategoryKey int NOT NULL, CategoryName nvarchar(30) NOT NULL)",
        "CREATE TABLE dbo.DimVersion (VersionKey int PRIMARY KEY, VersionName nvarchar(20) NOT NULL)",
        "CREATE TABLE dbo.DimPeriodView (ViewKey int PRIMARY KEY, ViewName nvarchar(30) NOT NULL)",
        "CREATE TABLE dbo.FactSales (DateKey int NOT NULL, StoreKey int NOT NULL, ProductKey int NOT NULL, "
        "VersionKey int NOT NULL, ViewKey int NOT NULL, SalesAmount float NOT NULL, Quantity float NOT NULL, "
        "CostAmount float NOT NULL)",
        "CREATE TABLE dbo.FactUnitCost (DateKey int NOT NULL, ProductKey int NOT NULL, UnitCost float NOT NULL)",
    ]


def dates():
    d = FIRST
    while d <= LAST:
        yield d
        d += datetime.timedelta(days=1)


def key(d):
    return d.year * 10000 + d.month * 100 + d.day


def date_rows():
    for d in dates():
        q = (d.month - 1) // 3 + 1
        yield (key(d), d, d.isoformat(), d.year * 100 + d.month, d.strftime("%Y-%m"), d.year * 10 + q,
               f"{d.year} Q{q}", d.year, str(d.year))


def fact_rows(rng):
    """Daily sales per store/product/version; sparse so that empty cells exist."""
    price = {p: 5 + 3 * p for p in PRODUCTS}
    for d in dates():
        for s in STORES:
            for p in PRODUCTS:
                if s == -1 and p % 2:          # the unassigned store only has a few products
                    continue
                if rng.random() < 0.55:
                    continue
                qty = rng.randint(1, 9)
                cost = round(qty * price[p] * 0.6, 2)
                if d <= ACTUAL_UNTIL:
                    yield (key(d), s, p, 1, 1, round(qty * price[p], 2), qty, cost)
                if d >= FORECAST_FROM and rng.random() < 0.8:
                    q2 = qty + rng.randint(-1, 2)
                    yield (key(d), s, p, 2, 1, round(max(q2, 0) * price[p], 2), max(q2, 0), 0.0)
                if rng.random() < 0.9:
                    q3 = qty + 1
                    yield (key(d), s, p, 3, 1, round(q3 * price[p] * 1.05, 2), q3, 0.0)


def cost_rows(rng):
    for d in dates():
        if d.day != 1:
            continue
        for p in PRODUCTS:
            if d.year == 2025 and d.month == 3 and p == 4:
                continue                       # one month without a cost: assignment yields empty there
            yield (key(d), p, round((5 + 3 * p) * rng.uniform(0.5, 0.7), 2))


def build_sql(server, database, force=False):
    import pyodbc
    rng = random.Random(20261022)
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
    cur.fast_executemany = True
    for t in sql_tables():
        cur.execute(t)
    cur.executemany("INSERT dbo.DimDate VALUES (?,?,?,?,?,?,?,?,?)", list(date_rows()))
    cur.executemany("INSERT dbo.DimStore VALUES (?,?,?,?)",
                    [(k, n, r, REGIONS[r]) for k, (n, r) in STORES.items()])
    cur.executemany("INSERT dbo.DimProduct VALUES (?,?,?,?)",
                    [(k, n, c, CATEGORIES[c]) for k, (n, c) in PRODUCTS.items()])
    cur.executemany("INSERT dbo.DimVersion VALUES (?,?)", list(VERSIONS.items()))
    cur.executemany("INSERT dbo.DimPeriodView VALUES (?,?)", list(VIEWS.items()))
    facts = list(fact_rows(rng))
    cur.executemany("INSERT dbo.FactSales VALUES (?,?,?,?,?,?,?,?)", facts)
    cur.executemany("INSERT dbo.FactUnitCost VALUES (?,?,?)", list(cost_rows(rng)))
    con.commit()
    con.close()
    print(f"{database}: {len(facts)} sales rows")


# ---------------------------------------------------------------- ASSL project

NS_DECL = ('xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"')
DSV_ID = "Retail Planning DW"
DS_ID = "Retail Planning DW"

# table -> [(column, xs type, nullable)]
TABLES = {
    "dbo_DimDate": ("DimDate", [("DateKey", "xs:int"), ("FullDate", "xs:dateTime"), ("DateName", "xs:string"),
                                ("MonthKey", "xs:int"), ("MonthName", "xs:string"), ("QuarterKey", "xs:int"),
                                ("QuarterName", "xs:string"), ("YearKey", "xs:int"), ("YearName", "xs:string")]),
    "dbo_DimStore": ("DimStore", [("StoreKey", "xs:int"), ("StoreName", "xs:string"), ("RegionKey", "xs:int"),
                                  ("RegionName", "xs:string")]),
    "dbo_DimProduct": ("DimProduct", [("ProductKey", "xs:int"), ("ProductName", "xs:string"),
                                      ("CategoryKey", "xs:int"), ("CategoryName", "xs:string")]),
    "dbo_DimVersion": ("DimVersion", [("VersionKey", "xs:int"), ("VersionName", "xs:string")]),
    "dbo_DimPeriodView": ("DimPeriodView", [("ViewKey", "xs:int"), ("ViewName", "xs:string")]),
    "dbo_FactSales": ("FactSales", [("DateKey", "xs:int"), ("StoreKey", "xs:int"), ("ProductKey", "xs:int"),
                                    ("VersionKey", "xs:int"), ("ViewKey", "xs:int"), ("SalesAmount", "xs:double"),
                                    ("Quantity", "xs:double"), ("CostAmount", "xs:double")]),
    "dbo_FactUnitCost": ("FactUnitCost", [("DateKey", "xs:int"), ("ProductKey", "xs:int"),
                                          ("UnitCost", "xs:double")]),
}
PKS = {"dbo_DimDate": "DateKey", "dbo_DimStore": "StoreKey", "dbo_DimProduct": "ProductKey",
       "dbo_DimVersion": "VersionKey", "dbo_DimPeriodView": "ViewKey"}
FKS = [("dbo_FactSales", "DateKey", "dbo_DimDate"), ("dbo_FactSales", "StoreKey", "dbo_DimStore"),
       ("dbo_FactSales", "ProductKey", "dbo_DimProduct"), ("dbo_FactSales", "VersionKey", "dbo_DimVersion"),
       ("dbo_FactSales", "ViewKey", "dbo_DimPeriodView"), ("dbo_FactUnitCost", "DateKey", "dbo_DimDate"),
       ("dbo_FactUnitCost", "ProductKey", "dbo_DimProduct")]


def x(tag, value):
    return f"<{tag}>{escape(str(value))}</{tag}>"


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n' + text)


def ds_xml(server, database):
    return (f'<DataSource {NS_DECL} xsi:type="RelationalDataSource">{x("ID", DS_ID)}{x("Name", DS_ID)}'
            + x("ConnectionString", f"Provider=MSOLEDBSQL;Data Source={server};Initial Catalog={database};"
                                    "Integrated Security=SSPI")
            + "<ImpersonationInfo><ImpersonationMode>ImpersonateServiceAccount</ImpersonationMode>"
              "</ImpersonationInfo><Timeout>PT0S</Timeout></DataSource>")


def dsv_xml():
    els = []
    for tid, (dbname, cols) in TABLES.items():
        ce = []
        for c, t in cols:
            if t == "xs:string":
                ce.append(f'<xs:element name="{c}" msprop:DbColumnName="{c}" msprop:FriendlyName="{c}">'
                          '<xs:simpleType><xs:restriction base="xs:string"><xs:maxLength value="30" />'
                          '</xs:restriction></xs:simpleType></xs:element>')
            else:
                ce.append(f'<xs:element name="{c}" msprop:DbColumnName="{c}" msprop:FriendlyName="{c}" type="{t}" />')
        els.append(f'<xs:element name="{tid}" msprop:FriendlyName="{dbname}" msprop:DbSchemaName="dbo" '
                   f'msprop:DbTableName="{dbname}" msprop:TableType="Table"><xs:complexType><xs:sequence>'
                   + "".join(ce) + "</xs:sequence></xs:complexType></xs:element>")
    uniq = "".join(f'<xs:unique name="{t}_Constraint1" msdata:ConstraintName="Constraint1" msdata:PrimaryKey="true">'
                   f'<xs:selector xpath=".//{t}" /><xs:field xpath="{c}" /></xs:unique>' for t, c in PKS.items())
    refs = "".join(f'<xs:keyref name="FK_{c}_{p}_{k}" refer="{p}_Constraint1"><xs:selector xpath=".//{c}" />'
                   f'<xs:field xpath="{k}" /></xs:keyref>' for c, k, p in FKS)
    return (f'<DataSourceView {NS_DECL}>{x("ID", DSV_ID)}{x("Name", DSV_ID)}{x("DataSourceID", DS_ID)}<Schema>'
            '<xs:schema id="Retail_x0020_Planning" xmlns="" xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            'xmlns:msdata="urn:schemas-microsoft-com:xml-msdata" xmlns:msprop="urn:schemas-microsoft-com:xml-msprop">'
            '<xs:element name="Retail_x0020_Planning" msdata:IsDataSet="true" msdata:UseCurrentLocale="true">'
            '<xs:complexType><xs:choice minOccurs="0" maxOccurs="unbounded">' + "".join(els) +
            "</xs:choice></xs:complexType>" + uniq + refs + "</xs:element></xs:schema>"
            '<Retail_x0020_Planning xmlns="" /></Schema></DataSourceView>')


def col(table, column, dtype="Integer"):
    size = "<DataSize>30</DataSize>" if dtype == "WChar" else ""
    return (f"<DataType>{dtype}</DataType>{size}<Source xsi:type=\"ColumnBinding\"><TableID>{table}</TableID>"
            f"<ColumnID>{column}</ColumnID></Source>")


def attribute(aid, table, key, name=None, usage=None, atype=None, related=(), order_by="Key", aggregatable=True,
              default=None, name_value=None):
    out = f"<Attribute>{x('ID', aid)}{x('Name', aid)}"
    if usage:
        out += x("Usage", usage)
    if atype:
        out += x("Type", atype)
    out += f"<KeyColumns><KeyColumn>{col(table, key)}</KeyColumn></KeyColumns>"
    if name:
        out += f"<NameColumn>{col(table, name, 'WChar')}</NameColumn>"
    if name_value:
        out += f"<ValueColumn>{col(table, name_value, 'Date')}</ValueColumn>"
    if related:
        out += "<AttributeRelationships>" + "".join(
            f"<AttributeRelationship><AttributeID>{r}</AttributeID><RelationshipType>Rigid</RelationshipType>"
            f"<Name>{r}</Name></AttributeRelationship>" for r in related) + "</AttributeRelationships>"
    out += x("OrderBy", order_by)
    if not aggregatable:
        out += "<IsAggregatable>false</IsAggregatable>"
    if default:
        out += x("DefaultMember", default)
    return out + "</Attribute>"


def dimension(did, dtype, attrs, hierarchies=(), all_member=None):
    own = x("AllMemberName", all_member) if all_member else ""
    hs = "".join(
        f"<Hierarchy>{x('ID', h)}{x('Name', h)}<Levels>" +
        "".join(f"<Level>{x('ID', lv)}{x('Name', lv)}{x('SourceAttributeID', lv)}</Level>" for lv in levels) +
        f"</Levels>{own}</Hierarchy>" for h, levels in hierarchies)
    return (f'<Dimension {NS_DECL}>{x("ID", did)}{x("Name", did)}{x("Type", dtype)}'
            f'<Source xsi:type="DataSourceViewBinding"><DataSourceViewID>{DSV_ID}</DataSourceViewID></Source>'
            "<ErrorConfiguration><KeyNotFound>ReportAndStop</KeyNotFound><KeyDuplicate>IgnoreError</KeyDuplicate>"
            "<NullKeyNotAllowed>ReportAndStop</NullKeyNotAllowed></ErrorConfiguration>"
            f"<Attributes>{''.join(attrs)}</Attributes>"
            + (x("AttributeAllMemberName", all_member) if all_member else "") + f"<Hierarchies>{hs}</Hierarchies></Dimension>")


def dims(all_store=None):
    t = "dbo_DimDate"
    yield "Date", dimension("Date", "Time", [
        attribute("Date", t, "DateKey", "DateName", "Key", "Date", ["Month"], name_value="FullDate"),
        attribute("Month", t, "MonthKey", "MonthName", None, "Months", ["Quarter"]),
        attribute("Quarter", t, "QuarterKey", "QuarterName", None, "Quarters", ["Year"]),
        attribute("Year", t, "YearKey", "YearName", None, "Years"),
    ], [("Calendar", ["Year", "Quarter", "Month", "Date"])])
    t = "dbo_DimStore"
    yield "Store", dimension("Store", "Regular", [
        attribute("Store", t, "StoreKey", "StoreName", "Key", None, ["Region"]),
        attribute("Region", t, "RegionKey", "RegionName"),
    ], [("Geography", ["Region", "Store"])], all_store)
    t = "dbo_DimProduct"
    yield "Product", dimension("Product", "Regular", [
        attribute("Product", t, "ProductKey", "ProductName", "Key", None, ["Category"]),
        attribute("Category", t, "CategoryKey", "CategoryName"),
    ], [("Products", ["Category", "Product"])])
    yield "Version", dimension("Version", "Regular", [
        attribute("Version", "dbo_DimVersion", "VersionKey", "VersionName", "Key", aggregatable=False,
                  default="[Version].[Version].&[1]")])
    yield "Period View", dimension("Period View", "Regular", [
        attribute("Period View", "dbo_DimPeriodView", "ViewKey", "ViewName", "Key", aggregatable=False,
                  default="[Period View].[Period View].&[1]")])


def measure(mid, table, column, agg="Sum", fmt="#,##0.00"):
    return (f"<Measure>{x('ID', mid)}{x('Name', mid)}{x('AggregateFunction', agg)}<Source><DataType>Double</DataType>"
            f"<Source xsi:type=\"ColumnBinding\"><TableID>{table}</TableID><ColumnID>{column}</ColumnID></Source>"
            f"</Source>{x('FormatString', fmt)}</Measure>")


def mg_dim(cube_dim, attr, table, column):
    return (f'<Dimension xsi:type="RegularMeasureGroupDimension"><CubeDimensionID>{cube_dim}</CubeDimensionID>'
            f"<Attributes><Attribute><AttributeID>{attr}</AttributeID><KeyColumns><KeyColumn>{col(table, column)}"
            "</KeyColumn></KeyColumns><Type>Granularity</Type></Attribute></Attributes></Dimension>")


def kpis_xml(kpis):
    """[{"name", "value", "goal", "status"}] (MDX) -> the <Kpis> of the cube; the demo itself has none."""
    return "<Kpis>" + "".join(
        f"<Kpi>{x('ID', k['name'])}{x('Name', k['name'])}" +
        "".join(x(tag, k[tag.lower()]) for tag in ("Value", "Goal", "Status") if k.get(tag.lower())) + "</Kpi>"
        for k in kpis) + "</Kpis>" if kpis else ""


def cube_xml(script, kpis=()):
    cdims = "".join(f"<Dimension>{x('ID', d)}{x('Name', d)}{x('DimensionID', d)}</Dimension>"
                    for d in ("Date", "Store", "Product", "Version", "Period View"))
    f = "dbo_FactSales"
    sales = (f"<MeasureGroup>{x('ID', 'Sales')}{x('Name', 'Sales')}<Measures>"
             + measure("Sales Amount", f, "SalesAmount") + measure("Quantity", f, "Quantity", fmt="#,##0")
             + measure("Cost Amount", f, "CostAmount") + "</Measures><StorageMode>Molap</StorageMode><Dimensions>"
             + mg_dim("Date", "Date", f, "DateKey") + mg_dim("Store", "Store", f, "StoreKey")
             + mg_dim("Product", "Product", f, "ProductKey") + mg_dim("Version", "Version", f, "VersionKey")
             + mg_dim("Period View", "Period View", f, "ViewKey") + "</Dimensions></MeasureGroup>")
    f = "dbo_FactUnitCost"
    cost = (f"<MeasureGroup>{x('ID', 'Unit Cost')}{x('Name', 'Unit Cost')}<Measures>"
            + measure("Unit Cost", f, "UnitCost", agg="Max") + "</Measures><StorageMode>Molap</StorageMode>"
            "<IgnoreUnrelatedDimensions>true</IgnoreUnrelatedDimensions><Dimensions>"
            + mg_dim("Date", "Date", f, "DateKey") + mg_dim("Product", "Product", f, "ProductKey")
            + "</Dimensions></MeasureGroup>")
    return (f'<Cube {NS_DECL}>{x("ID", "Retail Planning")}{x("Name", "Retail Planning")}'
            f"<DefaultMeasure>[Measures].[Sales Amount]</DefaultMeasure>"
            f"<Dimensions>{cdims}</Dimensions><MeasureGroups>{sales}{cost}</MeasureGroups>"
            f"<Source><DataSourceViewID>{DSV_ID}</DataSourceViewID></Source>"
            "<MdxScripts><MdxScript><ID>MdxScript</ID><Name>MdxScript</Name><Commands><Command>"
            f"{x('Text', script)}</Command></Commands></MdxScript></MdxScripts>{kpis_xml(kpis)}</Cube>")


def partitions_xml():
    def part(mg, table):
        return (f"<MeasureGroup>{x('ID', mg)}<Partitions><Partition>{x('ID', mg)}{x('Name', mg)}"
                f'<Source xsi:type="DsvTableBinding"><DataSourceViewID>{DSV_ID}</DataSourceViewID>'
                f"<TableID>{table}</TableID></Source><StorageMode>Molap</StorageMode></Partition></Partitions>"
                "</MeasureGroup>")
    return (f'<Cube {NS_DECL}>{x("ID", "Retail Planning")}<MeasureGroups>'
            + part("Sales", "dbo_FactSales") + part("Unit Cost", "dbo_FactUnitCost") + "</MeasureGroups></Cube>")


def build_project(out, script_path, server, database, kpis=(), all_store=None):
    os.makedirs(out, exist_ok=True)
    with open(script_path, encoding="utf-8") as f:
        script = f.read()
    write(os.path.join(out, "Retail Planning DW.ds"), ds_xml(server, database))
    write(os.path.join(out, "Retail Planning DW.dsv"), dsv_xml())
    for name, xml in dims(all_store):
        write(os.path.join(out, f"{name}.dim"), xml)
    write(os.path.join(out, "Retail Planning.cube"), cube_xml(script, kpis))
    write(os.path.join(out, "Retail Planning.partitions"), partitions_xml())
    write(os.path.join(out, "Retail Planning.database"),
          f'<Database {NS_DECL}>{x("ID", "Retail Planning")}{x("Name", "Retail Planning")}</Database>')
    print("project written to", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sql", action="store_true")
    ap.add_argument("--project", action="store_true")
    ap.add_argument("--force", action="store_true", help="drop and rebuild the --database if it exists")
    ap.add_argument("--server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--database", default="MD2TabScopeDemo")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--script", default=DEFAULT_SCRIPT)
    ap.add_argument("--kpis", help="JSON file with KPIs to add to the cube (kpis_xml)")
    ap.add_argument("--all-store", help="own name of the All member of Store (the demo itself has none)")
    a = ap.parse_args()
    if a.sql:
        build_sql(a.server, a.database, a.force)
    if a.project:
        kpis = ()
        if a.kpis:
            with open(a.kpis, encoding="utf-8") as f:
                kpis = json.load(f)
        build_project(a.out, a.script, a.server, a.database, kpis, a.all_store)


if __name__ == "__main__":
    main()
