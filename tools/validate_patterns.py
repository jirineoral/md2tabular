"""Number-level validation of the mdx_map patterns on Adventure Works Enterprise.

compare.py slices by one attribute at a time; navigation patterns (Parent, PrevMember, Level) need the whole
level chain of a user hierarchy, KPIs need KPIValue/KPIGoal/KPIStatus, named sets need member lists. This
script runs the same question on the original cube (MDX) and on the converted model (DAX or MDX on Tabular)
and compares cell by cell.

  python tools/validate_patterns.py --md localhost:<mdPort> --md-db <MdDb> --tab localhost:<tabPort>
                                    --tab-db <TabDb> [--out out/aw-ee3/pattern-validation.md]
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tom  # noqa: E402

CUBE = "[Adventure Works]"

# Root causes found by investigating each difference (2026-10-21/22); they are not caused by the mapped pattern.
EXPLAINED = [
    ("Ratio to Parent Product @ Product Categories level 3", "grain: product names repeat under several keys "
     "(SCD history); MD keeps one member per key, Tabular groups by name"),
    ("Top 25 Selling Products", "grain: duplicated product names are merged in Tabular, so their sales add up and "
     "the top 25 changes"),
    ("Amount (ByAccount, unary operators) @ Accounts level 1", "MDX script assigns the text \"NA\" to "
     "(Statistical Accounts, Amount) (cell assignment, class C, not converted)"),
    ("KPI Channel Revenue", "goal [Sales Amount Quota] is changed by the SCOPE/FREEZE quota allocation in MD "
     "(class C, not converted)"),
    ("Growth in Customer Base @ Fiscal", "default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels "
     "Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's "
     "previous fiscal member; the positional option matches exactly (checks marked 'positional option')"),
    ("KPI Growth in Customer Base", "default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels "
     "Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's "
     "previous fiscal member; the positional option matches exactly (checks marked 'positional option')"),
    ("expression PrevMember fiscal @", "default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels "
     "Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's "
     "previous fiscal member; the positional option matches exactly (checks marked 'positional option')"),
    ("expression ParallelPeriod year @", "default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels "
     "Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's "
     "previous fiscal member; the positional option matches exactly (checks marked 'positional option')"),
    ("KPI Return on Assets", "goal returns the text 'Not Budgeted' in MD; the converted goal returns BLANK() so the "
     "measure stays numeric (by design: clean Power BI behaviour)"),
]


def explain(check):
    return next((why for k, why in EXPLAINED if check.startswith(k) or k in check), None)


def num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isinf(f) or math.isnan(f):
        return str(f)
    return f


def same(a, b, rel=1e-6):
    a, b = num(a), num(b)
    if a in (None, 0.0) and b in (None, 0.0):
        return True
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= rel * max(1.0, abs(a), abs(b))
    return a == b


def key(row, n):
    return tuple(str(x).strip() for x in row[:n])


def compare_rows(name, md_rows, tab_rows, nkeys, labels):
    md = {key(r, nkeys): r[nkeys:] for r in md_rows}
    tb = {key(r, nkeys): r[nkeys:] for r in tab_rows}
    keys = sorted(set(md) | set(tb))
    bad = []
    for k in keys:
        mv = md.get(k, [None] * len(labels))
        tv = tb.get(k, [None] * len(labels))
        for i, lab in enumerate(labels):
            if not same(mv[i], tv[i]):
                bad.append((k, lab, mv[i], tv[i]))
    return {"check": name, "cells": len(keys) * len(labels), "mismatches": len(bad), "examples": bad[:5]}


def mdx_by_levels(server, db, hier, levels, measures, where=None, cube=CUBE):
    """Rows: captions of each level (top to bottom; the flattened rowset has one caption column per level)
    + measure values, for members of the last level."""
    q = (f"SELECT {{{', '.join(measures)}}} ON 0, NON EMPTY {hier}.[{levels[-1]}].MEMBERS ON 1 "
         f"FROM {cube}" + (f" WHERE {where}" if where else ""))
    _, rows = tom.query(server, db, q)
    return rows


def dax_by_columns(server, db, columns, measures, filters=None):
    cols = ", ".join(columns)
    ms = ", ".join(f'"m{i}", {m}' for i, m in enumerate(measures))
    body = f"SUMMARIZECOLUMNS({cols}, {', '.join(filters) + ', ' if filters else ''}{ms})"
    _, rows = tom.query(server, db, f"EVALUATE {body}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--md-db", required=True)
    ap.add_argument("--tab", required=True)
    ap.add_argument("--tab-db", required=True)
    ap.add_argument("--out", default=os.path.join(HERE, "..", "out", "aw-ee3", "pattern-validation.md"))
    a = ap.parse_args()
    res = []

    def run(name, fn):
        try:
            r = fn()
        except Exception as ex:  # report and continue
            r = {"check": name, "error": str(ex).splitlines()[0][:300]}
        r["check"] = name
        res.append(r)
        print(json.dumps(r, default=str)[:400])

    pc = ["Category", "Subcategory", "Product"]
    pcols = ["'Product'[Category]", "'Product'[Subcategory]", "'Product'[Product]"]
    for m in ("Internet Ratio to Parent Product", "Reseller Ratio to Parent Product", "Ratio to Parent Product"):
        for depth in (1, 2, 3):
            run(f"{m} @ Product Categories level {depth}", lambda m=m, d=depth: compare_rows(
                m, mdx_by_levels(a.md, a.md_db, "[Product].[Product Categories]", pc[:d], [f"[Measures].{tom.ref(m)}"]),
                dax_by_columns(a.tab, a.tab_db, pcols[:d], [tom.ref(m)]), d, [m]))

    # CurrentMember from a slicer / WHERE member (design decision: slicers must count), by calendar year
    for m in ("Internet Ratio to Parent Product", "Ratio to Parent Product"):
        for cat_key, cat in ((1, "Bikes"), (3, "Clothing")):
            run(f"{m} with Category {cat} in WHERE / slicer", lambda m=m, k=cat_key, c=cat: compare_rows(
                m, mdx_by_levels(a.md, a.md_db, "[Date].[Calendar]", ["Calendar Year"], [f"[Measures].{tom.ref(m)}"],
                                 where=f"[Product].[Category].&[{k}]"),
                dax_by_columns(a.tab, a.tab_db, ["'Date'[Calendar Year]"], [tom.ref(m)],
                               filters=[f"TREATAS({{\"{c}\"}}, 'Product'[Category])"]), 1, [m]))

    fy = ["Fiscal Year", "Fiscal Semester", "Fiscal Quarter", "Month"]
    fcols = ["'Date'[Fiscal Year]", "'Date'[Fiscal Semester]", "'Date'[Fiscal Quarter]", "'Date'[Month Name]"]
    for depth in (1, 2, 3, 4):
        run(f"Growth in Customer Base @ Fiscal level {depth}", lambda d=depth: compare_rows(
            "Growth in Customer Base",
            mdx_by_levels(a.md, a.md_db, "[Date].[Fiscal]", fy[:d], ["[Measures].[Growth in Customer Base]"]),
            dax_by_columns(a.tab, a.tab_db, fcols[:d], ["[Growth in Customer Base]"]), d,
            ["Growth in Customer Base"]))
    run("Expense to Revenue Ratio @ Fiscal Year", lambda: compare_rows(
        "Expense to Revenue Ratio",
        mdx_by_levels(a.md, a.md_db, "[Date].[Fiscal]", fy[:1], ["[Measures].[Expense to Revenue Ratio]"]),
        dax_by_columns(a.tab, a.tab_db, fcols[:1], ["[Expense to Revenue Ratio]"]), 1, ["ratio"]))

    # KPIs: MDX on both engines (Tabular answers KPIValue/KPIGoal/KPIStatus for its KPIs)
    kpis = {"Net Income": "Net Income", "Operating Profit": "Operating Profit",
            "Operating Expenses": "Operating Expenses", "Financial Gross Margin": "Financial Gross Margin",
            "Return on Assets": "Return on Assets", "Channel Revenue": "Reseller Sales Amount",
            "Product Gross Profit Margin": "Gross Profit Margin", "Expense to Revenue Ratio": "Expense to Revenue Ratio",
            "Growth in Customer Base": "Growth in Customer Base", "Financial Variance": "Financial Variance"}
    for md_k, tab_k in kpis.items():
        for d in (1, 3):
            def kpi_check(md_k=md_k, tab_k=tab_k, d=d):
                parts = ["Value", "Goal", "Status"]
                mm = [f'KPI{p}("{md_k}")' for p in parts]
                tm = [f'KPI{p}("{tab_k}")' for p in parts]
                md_rows = mdx_by_levels(a.md, a.md_db, "[Date].[Fiscal]", fy[:d], mm)
                rows = mdx_by_levels(a.tab, a.tab_db, "[Date].[Fiscal]", fy[:d], tm, cube="[Model]")
                return compare_rows(md_k, md_rows, rows, d, parts)
            run(f"KPI {md_k} @ Fiscal level {d}", kpi_check)

    # ad-hoc expressions: MDX calculated member on the cube vs. its mdx_map translation as a query measure
    sys.path.insert(0, os.path.join(HERE, "..", "md2tab"))
    import mdx_map
    spec = json.load(open(os.path.join(HERE, "..", "tests", "fixtures", "aw-ee-spec.json"), encoding="utf-8"))
    exprs = {
        "ParallelPeriod year": "([Measures].[Sales Amount], ParallelPeriod([Date].[Fiscal].[Fiscal Year], 1, "
                               "[Date].[Fiscal].CurrentMember))",
        "PrevMember fiscal": "([Date].[Fiscal].CurrentMember.PrevMember, [Measures].[Sales Amount])",
        "Lag 3 calendar": "([Date].[Calendar].CurrentMember.Lag(3), [Measures].[Internet Sales Amount])",
        "YTD calendar": "Aggregate(YTD([Date].[Calendar].CurrentMember), [Measures].[Internet Sales Amount])",
        "fiscal year-to-date": "Aggregate(PeriodsToDate([Date].[Fiscal].[Fiscal Year], "
                               "[Date].[Fiscal].CurrentMember), [Measures].[Internet Sales Amount])",
    }
    cal = ["Calendar Year", "Calendar Semester", "Calendar Quarter", "Month"]
    ccols = ["'Date'[Calendar Year]", "'Date'[Calendar Semester]", "'Date'[Calendar Quarter]", "'Date'[Month Name]"]
    # default = DAX time intelligence (design decision, calendar year); positional = opt-in --time-shift positional
    variants = [(name, mx, "dateadd") for name, mx in exprs.items() if name != "fiscal year-to-date"] +         [(f"{name} (positional option)", mx, "positional") for name, mx in exprs.items()]
    for name, mx, mode in variants:
        fiscal = "Fiscal" in mx
        hl, hc, hier = (fy, fcols, "[Date].[Fiscal]") if fiscal else (cal, ccols, "[Date].[Calendar]")
        for d in (1, 3, 4):
            def expr_check(name=name, mx=mx, d=d, hl=hl, hc=hc, hier=hier, mode=mode):
                tr = mdx_map.Translator(dict(spec, time_shift=mode))
                dax = tr.translate(mx)
                # position columns the model does not have yet (no cube object needed them): query-scoped
                _, have = tom.query(a.tab, a.tab_db, "SELECT [ExplicitName] FROM $SYSTEM.TMSCHEMA_COLUMNS")
                have = {str(r[0]) for r in have}
                defs = "".join(f"COLUMN {mdx_map.dq(t)}[{c}] = {x}\n"
                               for (t, c), x in tr.positions.items() if c not in have)
                q_md = (f"WITH MEMBER [Measures].[_x] AS {mx} SELECT {{[Measures].[_x]}} ON 0, NON EMPTY "
                        f"{hier}.[{hl[d - 1]}].MEMBERS ON 1 FROM {CUBE}")
                _, md_rows = tom.query(a.md, a.md_db, q_md)
                cols = ", ".join(hc[:d])
                q_tab = (f"DEFINE\n{defs}MEASURE 'Date'[_x] = {dax}\n"
                         f"EVALUATE SUMMARIZECOLUMNS({cols}, \"x\", [_x])")
                _, tab_rows = tom.query(a.tab, a.tab_db, q_tab)
                return compare_rows(name, md_rows, tab_rows, d, [name])
            run(f"expression {name} @ level {d}", expr_check)

    # ByAccount + unary operators: [Amount] at every level of the parent-child Accounts hierarchy (Actual)
    for d in range(1, 6):
        def acc_check(d=d):
            levels = [f"Account Level {i:02d}" for i in range(1, d + 1)]
            md_rows = mdx_by_levels(a.md, a.md_db, "[Account].[Accounts]", levels, ["[Measures].[Amount]"],
                                    where="([Scenario].[Scenario].&[1], [Date].[Fiscal].[Fiscal Year].&[2012])")
            tab_rows = dax_by_columns(a.tab, a.tab_db, [f"'Account'[{lv}]" for lv in levels], ["[Amount]"],
                                      filters=["TREATAS({1}, 'Scenario'[ScenarioKey])",
                                               "TREATAS({\"FY 2012\"}, 'Date'[Fiscal Year])"])
            md_keys = {key(r, d) for r in md_rows}  # naturalized levels repeat leaves below their depth
            return compare_rows("Amount", md_rows, [r for r in tab_rows if key(r, d) in md_keys], d, ["Amount"])
        run(f"Amount (ByAccount, unary operators) @ Accounts level {d}, FY 2012", acc_check)

    # calculation items (calculated members on Scenario)
    for item in ("Budget Variance", "Budget Variance %"):
        run(f"calc item {item} @ Fiscal Year", lambda item=item: compare_rows(
            item,
            mdx_by_levels(a.md, a.md_db, "[Date].[Fiscal]", fy[:1], ["[Measures].[Amount]"],
                          where=f"[Scenario].[Scenario].[{item}]"),
            dax_by_columns(a.tab, a.tab_db, fcols[:1], ["[Amount]"],
                           filters=[f"TREATAS({{\"{item}\"}}, 'Scenario Calculations'[Scenario Calculation])"]),
            1, [item]))

    # named sets -> flag columns / flag measures: compare member lists
    def set_members_md(name, level):
        _, rows = tom.query(a.md, a.md_db, f"SELECT {{[Measures].DefaultMember}} ON 0, [{name}] ON 1 FROM {CUBE}")
        return sorted({str(r[0]).strip() for r in rows})

    flag_cols = {"New Product Models FY 2011": ("Product", "Model Name"),
                 "New Product Models FY 2012": ("Product", "Model Name"),
                 "New Product Models FY 2013": ("Product", "Model Name"),
                 "Long Lead Products": ("Product", "Model Name"),
                 "High Discount Promotions": ("Promotion", "Promotion")}
    for s, (t, c) in flag_cols.items():
        def chk(s=s, t=t, c=c):
            md = set_members_md(s, c)
            _, rows = tom.query(a.tab, a.tab_db, f"EVALUATE CALCULATETABLE(VALUES('{t}'[{c}]), '{t}'[{s}] = TRUE())")
            tb = sorted({str(r[0]).strip() for r in rows})
            return {"cells": len(set(md) | set(tb)), "mismatches": len(set(md) ^ set(tb)),
                    "examples": sorted(set(md) ^ set(tb))[:5]}
        run(f"named set {s} (flag column)", chk)
    flag_meas = {"Top 25 Selling Products": ("Product", "Product"), "Top 50 Customers": ("Customer", "Customer"),
                 "Negative Margin Products": ("Product", "Subcategory")}
    for s, (t, c) in flag_meas.items():
        def chk(s=s, t=t, c=c):
            md = set_members_md(s, c)
            _, rows = tom.query(a.tab, a.tab_db,
                                f"EVALUATE FILTER(SUMMARIZECOLUMNS('{t}'[{c}], \"f\", [{s}]), [f] = 1)")
            tb = sorted({str(r[0]).strip() for r in rows})
            return {"cells": len(set(md) | set(tb)), "mismatches": len(set(md) ^ set(tb)),
                    "examples": sorted(set(md) ^ set(tb))[:5]}
        run(f"named set {s} (flag measure)", chk)

    ok = sum(1 for r in res if r.get("mismatches") == 0)
    L = ["# Pattern validation - AW Enterprise, MD cube vs converted Tabular (mdx patterns, default options)", "",
         f"- MD `{a.md}` / `{a.md_db}`, Tabular `{a.tab}` / `{a.tab_db}`, same SQL data.",
         f"- Checks: {len(res)}; exact match: {ok}; with differences: "
         f"{sum(1 for r in res if r.get('mismatches'))}; errors: {sum(1 for r in res if 'error' in r)}", "",
         "Options: CurrentMember = grouped or one value in a slicer/WHERE (default `--current-member slicer`); time "
         "navigation = DAX time intelligence (default `--time-shift dateadd`, calendar year, no fiscal year end). "
         "Checks marked 'positional option' run the same expression with `--time-shift positional`.", "",
         "Where AW differs because of the data: AdventureWorksDW2022 `DimDate` labels Jan-Jun 2011 as fiscal year "
         "2010 (FY 2010 has 546 days, FY 2011 550). The cube navigates fiscal members by position, DAX time "
         "intelligence by dates, so measures that navigate the Fiscal hierarchy (Growth in Customer Base, "
         "PrevMember/ParallelPeriod on Fiscal) differ around FY 2010-2011. Calendar-year navigation matches exactly. "
         "The positional option matches the cube everywhere.", "",
         "| check | cells | mismatches | explained by | example (key, column, MD, Tabular) / error |",
         "|---|---|---|---|---|"]
    for r in res:
        ex = r.get("error") or (r.get("examples") or [""])[0]
        why = explain(r["check"]) if r.get("mismatches") else ""
        r["explained_by"] = why
        L.append(f"| {r['check']} | {r.get('cells', '')} | {r.get('mismatches', '')} | {why or ''} | "
                 f"{str(ex).replace('|', '/')[:160]} |")
    unexplained = [r["check"] for r in res if r.get("mismatches") and not r.get("explained_by")]
    L.insert(4, f"- Differences without an explanation: {len(unexplained)}" +
             (": " + ", ".join(unexplained) if unexplained else ""))
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    js = os.path.join(HERE, "..", "out", os.path.basename(a.out).replace(".md", ".json"))
    os.makedirs(os.path.dirname(js), exist_ok=True)
    with open(js, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=str)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
