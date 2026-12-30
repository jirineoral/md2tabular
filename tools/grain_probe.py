"""A measure group at month grain in a model whose date column is the key of the date dimension: does a time shift
survive the REMOVEFILTERS of the granularity guard? The demo cube (synthetic/build_scope_demo.py) gets a table
FactPlan (month x product) and a date key of type date without a ValueColumn; MD and the converted model are compared.

  python tools/grain_probe.py [--prefix grain] [--skip-sql] [--code <md2tab folder of another version>] [--tab-only]
Needs LocalDB and both private engines (tools/start_as.ps1), like freeze_probe.py. Drops and rebuilds the
LocalDB database MD2TabGrain.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "synthetic"))
import build_scope_demo as demo  # noqa: E402
from freeze_probe import run, same  # noqa: E402
from tom import port  # noqa: E402

DB = "MD2TabGrain"
PY = "ParallelPeriod([Date].[Calendar].[Year], 1, [Date].[Calendar].CurrentMember)"
CALCS = {"PY": f"([Measures].[Plan], {PY})",
         "Prev": "([Measures].[Plan], [Date].[Calendar].CurrentMember.PrevMember)",
         "YTD": "Sum(YTD([Date].[Calendar].CurrentMember), [Measures].[Plan])",
         "Parent": "([Measures].[Plan], [Date].[Calendar].CurrentMember.Parent)",
         "ParentPY": f"([Measures].[Parent], {PY})",
         "Sales PY": f"([Measures].[Quantity], {PY})"}
# beside a weekday and a day of the month (not every attribute of the date table is above or below a month) and a hierarchy without the year
MORE = {"Fix": "([Measures].[Quantity], [Date].[Month].&[202503])", "FixPY": f"([Measures].[Fix], {PY})",
        "FixY": "([Measures].[Quantity], [Date].[Year].&[2024])", "FixYPY": f"([Measures].[FixY], {PY})",
        "Par": "([Measures].[Quantity], [Date].[Calendar].CurrentMember.Parent)", "ParPY": f"([Measures].[Par], {PY})",
        "QM": "([Measures].[Quantity], [Date].[Quarter Month].CurrentMember.Parent)"}
# name -> (the date attribute has a name column, IgnoreUnrelatedDimensions of the plan, shape)
VARIANTS = {"key-named": (True, True, ""), "key-only": (False, True, ""), "key-blank": (True, False, ""),
            "weekday": (True, True, "weekday"), "roles": (True, True, "roles")}


def calcs(shape):
    """roles: the dimension is there twice (--role-playing copy), the plan and the calculations use [Ship Date]"""
    return {**CALCS, **MORE} if shape == "weekday" else \
        {n: x.replace("[Date].[Cal", "[Ship Date].[Cal") for n, x in CALCS.items()} if shape == "roles" else CALCS


GROUPS = (("total", "{[Date].[Calendar].[All]}", ()),
          ("year", "[Date].[Year].[Year].Members", ("Year",)),
          ("quarter", "[Date].[Quarter].[Quarter].Members", ("Quarter",)),
          ("month", "[Date].[Month].[Month].Members", ("Month",)),
          ("year x month", "[Date].[Year].[Year].Members * [Date].[Month].[Month].Members", ("Year", "Month")),
          ("date", "[Date].[Date].[Date].Members", ("Date",)))


def build_sql(server):
    import pyodbc
    demo.build_sql(server, DB, force=True)
    con = pyodbc.connect(f"Driver={{ODBC Driver 18 for SQL Server}};Server={server};Trusted_Connection=yes;"
                         f"TrustServerCertificate=yes;Database={DB}", autocommit=True)
    con.execute("ALTER TABLE dbo.FactSales ADD FullDate date NULL")
    con.execute("UPDATE f SET FullDate = d.FullDate FROM dbo.FactSales f JOIN dbo.DimDate d ON d.DateKey = f.DateKey")
    con.execute("ALTER TABLE dbo.DimDate ADD Weekday int NULL")
    con.execute("ALTER TABLE dbo.DimDate ADD MonthDay int NULL")
    con.execute("UPDATE dbo.DimDate SET Weekday = DATEDIFF(day, '20240101', FullDate) % 7 + 1, MonthDay = DAY(FullDate)")
    con.execute("CREATE TABLE dbo.FactPlan (MonthKey int NOT NULL, ProductKey int NOT NULL, PlanAmount float NOT NULL)")
    con.execute("INSERT dbo.FactPlan SELECT DISTINCT d.MonthKey, p.ProductKey, (d.MonthKey % 1000) * 10 + p.ProductKey "
                "FROM dbo.DimDate d CROSS JOIN dbo.DimProduct p")
    con.close()


def project(out, named, ignore, shape):
    """The demo project with a date-typed key, and the plan at month grain."""
    demo.TABLES["dbo_FactSales"][1].append(("FullDate", "xs:dateTime"))
    demo.TABLES["dbo_FactPlan"] = ("FactPlan", [("MonthKey", "xs:int"), ("ProductKey", "xs:int"),
                                                ("PlanAmount", "xs:double")])
    demo.PKS["dbo_DimDate"] = "FullDate"
    demo.FKS[:] = [k for k in demo.FKS if k[2] != "dbo_DimDate"]
    if shape == "weekday":
        demo.TABLES["dbo_DimDate"][1].extend([("Weekday", "xs:int"), ("MonthDay", "xs:int")])
    os.makedirs(out, exist_ok=True)
    script = os.path.join(out, "..", "script.mdx")
    with open(script, "w", encoding="utf-8") as f:
        f.write("CALCULATE;\n" + "".join(f"CREATE MEMBER CURRENTCUBE.[Measures].[{n}] AS {x};\n"
                                         for n, x in calcs(shape).items()))
    demo.build_project(out, script, r"(localdb)\MSSQLLocalDB", DB)
    t = "dbo_DimDate"
    key = demo.attribute("Date", t, "FullDate", "DateName" if named else None, "Key", "Date",
                         ["Month", "Weekday", "MonthDay"] if shape == "weekday" else ["Month"])
    if shape == "weekday":
        key += demo.attribute("Weekday", t, "Weekday") + demo.attribute("MonthDay", t, "MonthDay")
    old = demo.attribute("Date", t, "DateKey", "DateName", "Key", "Date", ["Month"], name_value="FullDate")
    replace(os.path.join(out, "Date.dim"), old, key.replace(demo.col(t, "FullDate"), demo.col(t, "FullDate", "Date")))
    if shape == "weekday":
        x = demo.x
        replace(os.path.join(out, "Date.dim"), "<Hierarchies>", f"<Hierarchies><Hierarchy>{x('ID', 'Quarter Month')}"
                f"{x('Name', 'Quarter Month')}<Levels>" + "".join(
                    f"<Level>{x('ID', lv)}{x('Name', lv)}{x('SourceAttributeID', lv)}</Level>" for lv in ("Quarter", "Month"))
                + "</Levels></Hierarchy>")
    cube = os.path.join(out, "Retail Planning.cube")
    f = "dbo_FactSales"
    day_grain = demo.mg_dim("Date", "Date", f, "FullDate").replace(demo.col(f, "FullDate"), demo.col(f, "FullDate", "Date"))
    if shape == "roles":
        day_grain += day_grain.replace(">Date</CubeDimensionID>", ">Ship</CubeDimensionID>")
        one = "<Dimension>" + demo.x("ID", "Date") + demo.x("Name", "Date") + demo.x("DimensionID", "Date") + "</Dimension>"
        replace(cube, one, one.replace("<Name>Date<", "<Name>Order Date<") +
                one.replace("<ID>Date<", "<ID>Ship<").replace("<Name>Date<", "<Name>Ship Date<"))
    replace(cube, demo.mg_dim("Date", "Date", f, "DateKey"), day_grain)
    f, x = "dbo_FactPlan", demo.x
    with open(cube, encoding="utf-8") as h:
        text = h.read()
    start = text.index(f"<MeasureGroup>{x('ID', 'Unit Cost')}")
    end = text.index("</MeasureGroup>", start) + len("</MeasureGroup>")
    plan = (f"<MeasureGroup>{x('ID', 'Plan')}{x('Name', 'Plan')}<Measures>" + demo.measure("Plan", f, "PlanAmount") +
            f"</Measures><StorageMode>Molap</StorageMode><IgnoreUnrelatedDimensions>{str(ignore).lower()}"
            "</IgnoreUnrelatedDimensions><Dimensions>" + demo.mg_dim("Ship" if shape == "roles" else "Date", "Month", f, "MonthKey") +
            demo.mg_dim("Product", "Product", f, "ProductKey") + "</Dimensions></MeasureGroup>")
    replace(cube, text[start:end], plan)
    parts = os.path.join(out, "Retail Planning.partitions")
    with open(parts, encoding="utf-8") as h:
        text = h.read()
    with open(parts, "w", encoding="utf-8") as h:
        h.write(text.replace("Unit Cost", "Plan").replace("dbo_FactUnitCost", f))


def replace(path, old, new):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.count(old) != 1:
        raise SystemExit(f"{path}: {text.count(old)} times {old[:80]}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


def compare(name, prefix, tab_prefix, shape):
    import tom
    from validate_patterns import num
    measures = ["Plan", "Quantity", *calcs(shape)]
    table = "Ship Date" if shape == "roles" else "Date"
    n, rows_seen, bad = len(measures), 0, {}
    for g, rows, cols in GROUPS:
        mds = ", ".join(f"[Measures].[{m}]" for m in measures)
        _, a = tom.query(port("as-md"), f"{prefix}-{name}-md", f"SELECT {{{mds}}} ON 0, {rows.replace('[Date].', f'[{table}].', 1 if g == 'date' else -1)} ON 1 FROM [Retail Planning]")
        dax = ", ".join(f'"m{i}", [{m}]' for i, m in enumerate(measures))
        by = "".join(f"'{table}'[{c}], " for c in cols)
        _, b = tom.query(port("as"), f"{tab_prefix}-{name}-tab", f"EVALUATE SUMMARIZECOLUMNS({by}{dax})")
        k = len(cols)

        def text(v):
            return v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else str(v)[:10] if g != "date" else day(v)
        md = {tuple(text(v) for v in r[-n - k:-n]): [num(v) for v in r[-n:]] for r in a}
        tab = {tuple(text(v) for v in r[:k]): [num(v) for v in r[-n:]] for r in b}
        for key in sorted(set(md) | set(tab)):
            x, y = md.get(key, [None] * n), tab.get(key, [None] * n)
            rows_seen += 1
            for i, m in enumerate(measures):
                if not same(x[i], y[i]):
                    bad.setdefault((m, g), []).append((" / ".join(key), x[i], y[i]))
    print(f"== {name}: {rows_seen} rows, {sum(map(len, bad.values()))} cells differ")
    for (m, g), cells in bad.items():
        print(f"   {m} by {g}: {len(cells)} differ, e.g. {cells[len(cells) // 2]} (member, MD, Tabular)")


def day(v):
    """A date caption ("2024-01-31", "1/31/2024 12:00:00 AM") as ISO text."""
    s = str(v).split(" ")[0]
    if "/" not in s:
        return s
    m, d, y = s.split("/")
    return f"{y}-{int(m):02}-{int(d):02}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="grain")
    ap.add_argument("--tab-prefix")
    ap.add_argument("--only")
    ap.add_argument("--skip-sql", action="store_true")
    ap.add_argument("--tab-only", action="store_true")
    ap.add_argument("--code", default=os.path.join(ROOT, "md2tab"))
    ap.add_argument("--one", help=argparse.SUPPRESS)      # project() changes the tables of the demo: one per process
    a = ap.parse_args()
    if a.one:
        return project(a.one, *VARIANTS[a.only])
    tab_prefix = a.tab_prefix or a.prefix
    if not a.skip_sql:
        build_sql(r"(localdb)\MSSQLLocalDB")
    for name in a.only.split(",") if a.only else VARIANTS:
        out = os.path.join(ROOT, "out", "grain-probe", name)
        proj, conv = os.path.join(out, "project"), os.path.join(out, f"model-{tab_prefix}")
        run(os.path.abspath(__file__), "--only", name, "--one", proj)
        if not a.tab_only:
            run(os.path.join(HERE, "deploy_md.py"), proj, "--as", port("as-md"), "--db-name", f"{a.prefix}-{name}-md",
                "--sql-db", DB)
        run(os.path.join(a.code, "cli.py"), "convert", proj, "--out", conv, "--database", DB, "--name",
            f"{tab_prefix}-{name}-tab", *(("--role-playing", "copy") if VARIANTS[name][2] == "roles" else ()))
        run(os.path.join(HERE, "deploy.py"), os.path.join(conv, "tmdl"), "--as", port("as"), "--db-name",
            f"{tab_prefix}-{name}-tab", "--sql-db", DB)
        compare(name, a.prefix, tab_prefix, VARIANTS[name][2])


if __name__ == "__main__":
    main()
