"""Number-level validation of the MDX script conversion (md2tab/mdx_scope.py, mdx_map.py) on the synthetic demo cube.

Same question on the original cube (MDX) and on the converted model (DAX), cell by cell: every converted measure
(stored and calculated) x every version and calculated version member x every Period View member (calculation
item) x groupings at, above and below the granularity of each assignment (year ... day, region/store,
category/product, month x product, grand total). Every differing cell is classified by a rule with the reason; cells
no rule explains are listed one by one.

  python tools/validate_scope.py --md localhost:<mdPort> --md-db scope-demo-md --tab localhost:<tabPort>
                                 --tab-db scope-demo-tabular [--out docs/validation-scope-demo.md]
"""
import argparse
import calendar
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tom  # noqa: E402
from validate_patterns import key, num, same  # noqa: E402

CUBE = "[Retail Planning]"
VERSIONS = {1: "Actual", 2: "Forecast", 3: "Budget"}
CALC_VERSIONS = ["Actual vs Budget", "Actual vs Budget %"]
VIEWS = {1: "Current", 2: "Prior Year", 3: "YTD", 4: "Prior Year YTD", 5: "Var PY", 6: "Var PY %"}
# grouping: (MDX row set, DAX columns, number of caption columns)
GROUPINGS = {
    "grand total": ("{[Store].[Geography].[All]}", [], 0),
    "year": ("[Date].[Calendar].[Year].Members", ["'Date'[Year]"], 1),
    "quarter": ("[Date].[Calendar].[Quarter].Members", ["'Date'[Year]", "'Date'[Quarter]"], 2),
    "month": ("[Date].[Calendar].[Month].Members", ["'Date'[Year]", "'Date'[Quarter]", "'Date'[Month]"], 3),
    "day": ("[Date].[Calendar].[Date].Members", ["'Date'[Year]", "'Date'[Quarter]", "'Date'[Month]", "'Date'[Date]"], 4),
    "region": ("[Store].[Geography].[Region].Members", ["'Store'[Region]"], 1),
    "store": ("[Store].[Geography].[Store].Members", ["'Store'[Region]", "'Store'[Store]"], 2),
    "category": ("[Product].[Products].[Category].Members", ["'Product'[Category]"], 1),
    "product": ("[Product].[Products].[Product].Members", ["'Product'[Category]", "'Product'[Product]"], 2),
    "month x product": ("[Date].[Calendar].[Month].Members * [Product].[Products].[Product].Members",
                        ["'Date'[Year]", "'Date'[Quarter]", "'Date'[Month]", "'Product'[Category]",
                         "'Product'[Product]"], 5),
    "year x region": ("[Date].[Calendar].[Year].Members * [Store].[Geography].[Region].Members",
                      ["'Date'[Year]", "'Store'[Region]"], 2),
}
GRAND = "grand total"
DATE_GROUPS = {"year": 1, "quarter": 2, "month": 3, "day": 4, "month x product": 3, "year x region": 1}
NAV = re.compile(r"\.(PrevMember|NextMember|Lag|Lead|FirstChild|LastChild)\b|ParallelPeriod|PeriodsToDate|"
                 r"LastPeriods|Cousin|OpeningPeriod|ClosingPeriod|Ancestor\s*\(|\b[YQM]TD\s*\(|"
                 r"\[Date\]\.[^,()]*\.Parent\b", re.I)
PTD_VIEWS = ("YTD", "Prior Year YTD")

# Cell rules: (name, reason). Verified per cell; the conditions are in classify().
REASONS = {
    "label": "the MDX member returns a text label next to numbers; the DAX measure returns BLANK() by design "
             "(by design: clean Power BI behaviour)",
    "ptd_all": "no date in context: MDX PeriodsToDate at the All member is empty, DATESYTD returns the last year's "
               "period-to-date",
    "ptd_end": "period-to-date that ends at a month end or in the last month/quarter of a year: the DATESYTD filter "
               "covers that whole month/year, so DAX takes the value assigned at that granularity (month: SC10/SC11, "
               "year: SC15) where MD aggregates the lower cells",
    "time_calc": "calculated measure that navigates time itself, evaluated under a period-to-date item: MD evaluates "
                 "it per member of the period; returned as BLANK() and reported as a task",
    "zero": "x/0: MD returns NaN or infinity, DAX DIVIDE returns BLANK (the IsEmpty guard does not catch zero)",
    "flag": "calculated measure that reads no measure (a member flag): MD keeps its formula under the variance "
            "items, DAX applies the variance to it",
    "noise": "division by a difference that is zero up to floating-point rounding (|value| > 1e12 in both engines, or in one of them "
             "while the other divides by exactly zero; sign and size depend on the rounding)",
    "text_error": "text measure in arithmetic (variance item / calculated version member): MD returns an error "
                  "cell, DAX returns BLANK()",
}


def mdx_rows(server, db, rows, measures, where):
    q = (f"SELECT {{{', '.join(f'[Measures].{tom.ref(m)}' for m in measures)}}} ON 0, NON EMPTY {rows} ON 1 "
         f"FROM {CUBE} WHERE {where}")
    _, r = tom.query(server, db, q)
    return r


def dax_rows(server, db, cols, measures, filters):
    ms = ", ".join(f'"m{i}", {tom.ref(m)}' for i, m in enumerate(measures))
    if cols:
        body = f"SUMMARIZECOLUMNS({', '.join(cols + filters)}, {ms})"
    else:
        body = "ROW(" + ", ".join(f'"m{i}", CALCULATE({tom.ref(m)}, {", ".join(filters)})' for i, m in enumerate(measures)) + ")"
    _, r = tom.query(server, db, f"EVALUATE {body}")
    return r


def model_measures(out_dir):
    """Converted measures to compare (stored and calculated; not the hidden step measures, not placeholders /
    blocked ones) with their original MDX; skipped ones with their status."""
    got, skipped, mdx = [], {}, {}
    tdir = os.path.join(out_dir, "tmdl", "tables")
    for fn in sorted(os.listdir(tdir)):
        cur = None
        for line in open(os.path.join(tdir, fn), encoding="utf-8"):
            mm = re.match(r"\tmeasure ('(?:[^']|'')+'|[^ =]+)", line)
            if mm:
                cur = mm.group(1).strip("'").replace("''", "'")
                if not re.search(r" (Base|Step \d+)$", cur):
                    got.append(cur)
            st = re.match(r"\t\tannotation MD2TAB_Status = (\S+)", line)
            if st and cur in got and st.group(1) in ("placeholder", "blocked"):
                got.remove(cur)
                skipped[cur] = st.group(1)
            md = re.match(r"\t\tannotation MD_MDX = (.+)$", line)
            if md and cur:
                mdx[cur] = md.group(1)
    return got, skipped, mdx


def time_calcs(mdx):
    """Calculated measures that navigate time, directly or through other calculated measures."""
    timed = {m for m, x in mdx.items() if NAV.search(x)}
    while True:
        more = {m for m, x in mdx.items() if m not in timed and
                any(f"[Measures].{tom.ref(t)}".lower() in x.lower() for t in timed)}
        if not more:
            return timed
        timed |= more


def period_end(gname, k):
    """The row's date coordinate ends a month (day level) or is the last month/quarter of a year."""
    d = DATE_GROUPS.get(gname)
    if not d or d == 1:
        return False
    last = k[d - 1]
    if d == 4:
        y, m, day = (int(x) for x in last.split("-"))
        return day == calendar.monthrange(y, m)[1]
    if d == 3:
        return last.endswith("-12")
    return last.endswith("Q4")


def classify(version, view, gname, k, measure, a, b, ctx):
    if isinstance(a, str) and a.lower() in ("nan", "inf", "-inf", "infinity", "-infinity") and b is None:
        return "zero"
    # num() gives "inf" and "nan" as text: the difference is exactly zero in one engine and a rounding error in the other
    huge = [isinstance(x, float) and abs(x) > 1e12 for x in (a, b)]
    if all(huge) or any(huge) and any(isinstance(x, str) and x.lower() in ("nan", "inf", "-inf") for x in (a, b)):
        return "noise"
    if measure in ctx["no_refs"] and view in ("Var PY", "Var PY %"):
        return "flag"
    if isinstance(a, str) and b is None and measure in ctx["label_blank"]:
        return "label"
    if measure in ctx["text"] and b is None and (view in ("Var PY", "Var PY %") or version in CALC_VERSIONS):
        return "text_error"
    ptd = view in PTD_VIEWS or measure in ctx["ytd_calc"]
    if view in PTD_VIEWS and measure in ctx["timed"] and b is None:
        return "time_calc"
    if ptd and gname in ("grand total", "region", "store", "category", "product") and b is not None and             (a is None or measure in ctx["mdx"]):  # a calculated measure runs its formula on the empty set
        return "ptd_all"
    if ptd and period_end(gname, k):
        return "ptd_end"
    return None


def compare(check, md, tb, n, measures, version, view, gname, ctx):
    M = {key(r, n): r[n:] for r in md}
    T = {key(r, n): r[n:] for r in tb}
    out = {"check": check, "cells": len(set(M) | set(T)) * len(measures), "mismatches": 0,
           "reasons": collections.Counter(), "unexplained": []}
    for k in sorted(set(M) | set(T)):
        for i, m in enumerate(measures):
            a = num((M.get(k) or [None] * len(measures))[i])
            b = num((T.get(k) or [None] * len(measures))[i])
            if same(a, b):
                continue
            out["mismatches"] += 1
            why = classify(version, view, gname, k, m, a, b, ctx)
            if why:
                out["reasons"][why] += 1
            else:
                out["unexplained"].append((k, m, a, b))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--md-db", default="scope-demo-md")
    ap.add_argument("--tab", required=True)
    ap.add_argument("--tab-db", default="scope-demo-tabular")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "docs", "validation-scope-demo.md"))
    ap.add_argument("--out-dir", default=os.path.join(HERE, "..", "out", "scope-demo"))
    a = ap.parse_args()
    measures, skipped, mdx = model_measures(a.out_dir)
    ctx = {"mdx": mdx, "timed": time_calcs(mdx),
           "ytd_calc": {m for m, x in mdx.items() if re.search(r"\b[YQM]TD\s*\(|PeriodsToDate", x, re.I)},
           "text": {m for m, x in mdx.items() if re.match(r"\s*CASE\b", x, re.I) and
                    not re.search(r"THEN\s+[-\d.(\[]", x, re.I)},
           "no_refs": {m for m, x in mdx.items() if not re.search(r"measures\s*\]?\s*\.", x, re.I)},
           "label_blank": {m for m, x in mdx.items() if re.search(r'"[^"]*"', x) and
                           not re.match(r"\s*CASE\b", x, re.I)}}
    runs = [(vname, pname, f"([Version].[Version].&[{vk}], [Period View].[Period View].&[{pk}])",
             [f"TREATAS({{{vk}}}, 'Version'[VersionKey])", f"TREATAS({{\"{pname}\"}}, 'Period View'[Period View])"])
            for vk, vname in VERSIONS.items() for pk, pname in VIEWS.items()]
    runs += [(item, "Current", f"([Version].[Version].[{item}], [Period View].[Period View].&[1])",
              [f"TREATAS({{\"{item}\"}}, 'Version Calculations'[Version Calculation])"]) for item in CALC_VERSIONS]
    res = []
    for vname, pname, where, filters in runs:
        for gname, (rows, cols, n) in GROUPINGS.items():
            check = f"{vname} / {pname} / {gname}"
            try:
                md = mdx_rows(a.md, a.md_db, rows, measures, where)
                if gname == GRAND:
                    md = [r[-len(measures):] for r in md]
                tb = dax_rows(a.tab, a.tab_db, cols, measures, filters)
                r = compare(check, md, tb, n, measures, vname, pname, gname, ctx)
            except Exception as ex:  # report and continue
                r = {"check": check, "error": str(ex).splitlines()[0][:300]}
            res.append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "unexplained"}, default=str)[:300])
    ok = sum(1 for r in res if r.get("mismatches") == 0)
    reasons = collections.Counter()
    for r in res:
        reasons.update(r.get("reasons") or {})
    unexplained = [(r["check"], u) for r in res for u in r.get("unexplained", [])]
    errors = [r for r in res if "error" in r]
    L = ["# MDX script validation - synthetic demo cube, MD vs converted Tabular", "",
         f"- MD `{a.md}` / `{a.md_db}`, Tabular `{a.tab}` / `{a.tab_db}`, same SQL data "
         "(`tools/synthetic/build_scope_demo.py`, fictional retail planning data).",
         "- Script: `samples/scope-demo/script.mdx`: calculated members, helper members, calculated version members, "
         "SCOPE assignments, FREEZE and a time utility dimension (cases SC10-SC22 in docs/mdx-dax-mapping-cases.md; "
         "statement order and dependencies in docs/analysis/scope-demo-mdx-mapping.md).",
         f"- Measures compared ({len(measures)}): {', '.join(measures)}",
         "- Not compared (not converted, reported as tasks): " +
         (", ".join(f"{k} ({v})" for k, v in sorted(skipped.items())) or "none"),
         f"- Checks: {len(res)} (version incl. calculated version members x Period View x grouping); exact match: "
         f"{ok}; errors: {len(errors)}",
         f"- Cells compared: {sum(r.get('cells', 0) for r in res)}; differing cells: "
         f"{sum(r.get('mismatches', 0) for r in res)}; explained: {sum(reasons.values())}; "
         f"**unexplained: {len(unexplained)}**", "",
         "## Differences by reason", "", "| reason | cells |", "|---|---|"]
    L += [f"| {REASONS[k]} | {v} |" for k, v in reasons.most_common()]
    L += ["", "## Unexplained cells", ""]
    if unexplained:
        by = collections.Counter((c.split(" / ")[0], c.split(" / ")[1], c.split(" / ")[2], m)
                                 for c, (k, m, x, y) in unexplained)
        L += ["| version | view | grouping | measure | cells |", "|---|---|---|---|---|"]
        L += [f"| {v} | {p} | {g} | {m} | {n} |" for (v, p, g, m), n in by.most_common(80)]
        L += ["", "First 200 cells:", ""]
        L += ["| check | key | measure | MD | Tabular |", "|---|---|---|---|---|"]
        L += [f"| {c} | {k} | {m} | {x} | {y} |" for c, (k, m, x, y) in unexplained[:200]]
    else:
        L.append("None.")
    if errors:
        L += ["", "## Query errors", ""] + [f"- {r['check']}: {r['error']}" for r in errors]
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("wrote", a.out, f"ok={ok} errors={len(errors)} unexplained={len(unexplained)}")


if __name__ == "__main__":
    main()
