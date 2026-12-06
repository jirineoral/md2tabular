"""Direct MDX vs DAX check of the class B conversions on Packt Sales, per hierarchy level.

compare.py walks single attributes, so time navigation and .Parent are rarely exercised on the levels they
are written for. This script queries both engines on the levels of the hierarchy each measure navigates.

Usage: python tools/validate_classb.py --md-db packt-sales-md --tab-db packt-sales-tabular --out <file.json>
"""
import argparse
import json
import math
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tom  # noqa: E402

TIME_MEASURES = ["Sales Amount YTD", "SamePeriodPreviousYearSales", "SamePeriodPreviousYearGrowth"]
TIME_LEVELS = [("Calendar Year", "Calendar Year"), ("Calendar Semester", "Calendar Semester"),
               ("Calendar Quarter", "Calendar Quarter"), ("Month", "Month Name"), ("Date", "Date")]
GEO_LEVELS = [("Country", ["Country"]), ("State Province", ["Country", "State Province"]),
              ("City", ["Country", "State Province", "City"]),
              ("Customer", ["Country", "State Province", "City", "Customer in City"])]


def port(folder):
    with open(os.path.join(ROOT, "data", folder, "port.txt"), encoding="utf-8-sig") as f:
        return "localhost:" + f.read().strip()


def num(v):
    if v is None or v == "":
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return v
    return None if math.isnan(v) else v


def same(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= 1e-9 + 1e-6 * max(abs(a), abs(b))


def diff(md, tab, label, measures):
    """md, tab: {key: [values]}. Returns one result row per measure."""
    out = []
    for i, m in enumerate(measures):
        keys = sorted(set(md) | set(tab), key=str)
        nonblank = sum(1 for k in keys if (md.get(k) or [None] * len(measures))[i] is not None)
        bad = []
        for k in keys:
            a = (md.get(k) or [None] * len(measures))[i]
            b = (tab.get(k) or [None] * len(measures))[i]
            if not same(a, b):
                bad.append([k, a, b])
        out.append({"check": label, "measure": m, "members": len(keys), "md_nonblank": nonblank,
                    "mismatches": len(bad), "examples": bad[:8]})
    return out


def time_checks(mds, mdb, tabs, tdb):
    res = []
    for lvl, col in TIME_LEVELS:
        cols = ", ".join(f"Measures.[{m}]" for m in TIME_MEASURES)
        _, rows = tom.query(mds, mdb, f"SELECT {{{cols}}} ON 0, "
                                      f"[Date Order].[Calendar].[{lvl}].Members ON 1 FROM [Sales]")
        n = len(TIME_MEASURES)
        md = {}
        for r in rows:   # members sharing a caption (an empty twin of a semester) are summed, as in compare.py
            old = md.get(r[-n - 1], [None] * n)
            md[r[-n - 1]] = [a if b is None else b if a is None else a + b
                             for a, b in zip(old, [num(x) for x in r[-n:]])]
        pairs = ", ".join(f'"m{i}", [{m}]' for i, m in enumerate(TIME_MEASURES))
        _, rows = tom.query(tabs, tdb, f"EVALUATE SUMMARIZECOLUMNS('Date'[{col}], {pairs})")
        tab = {str(r[0]): [num(x) for x in r[1:]] for r in rows}
        res += diff(md, tab, f"Calendar / {lvl}", TIME_MEASURES)
    return res


def geo_checks(mds, mdb, tabs, tdb):
    res = []
    m = "RatioOverParent"
    for lvl, path in GEO_LEVELS:
        depth = len(path)
        q = ("WITH MEMBER Measures.P AS Generate(Tail(Ascendants(Customer.[Customer Geography].CurrentMember), "
             f"{depth + 1}), Customer.[Customer Geography].CurrentMember.Name, '|') "
             f"SELECT {{Measures.P, Measures.{m}}} ON 0, "
             f"NonEmpty(Customer.[Customer Geography].[{lvl}].Members, Measures.[Sales Amount]) ON 1 FROM [Sales]")
        _, rows = tom.query(mds, mdb, q)
        md = {}
        for r in rows:
            parts = [p for p in str(r[-2]).split("|")]
            md["|".join(reversed(parts[:depth]))] = [num(r[-1])]
        cols = ", ".join(f"'Customer'[{c}]" for c in path)
        _, rows = tom.query(tabs, tdb, f'EVALUATE SUMMARIZECOLUMNS({cols}, "m", [{m}])')
        tab = {"|".join(str(x) for x in r[:depth]): [num(r[depth])] for r in rows}
        res += diff(md, tab, f"Customer Geography / {lvl}", [m])
    return res


def set_checks(mds, mdb, tabs, tdb):
    """The static set by member key, so a wrong SCD version of the right caption does not pass; the flag by caption,
    also with the sort column a report adds and inside a filter."""
    def md_names(expr, frm="[Sales]"):
        q = f"SELECT {{Measures.[Sales Amount]}} ON 0, {expr} ON 1 FROM {frm}"
        return sorted({str(r[-2]) for r in tom.query(mds, mdb, q)[1]})

    def flagged(cols, flt=None):
        t = f'SUMMARIZECOLUMNS({cols}, "f", [Best10ProductsDynamic])'
        t = f"CALCULATETABLE({t}, {flt})" if flt else t
        return sorted({str(r[0]) for r in tom.query(tabs, tdb, f"EVALUATE FILTER({t}, [f] = 1)")[1]})

    q = ("WITH MEMBER Measures.K AS Product.Product.CurrentMember.Properties('KEY') "
         "SELECT {Measures.K} ON 0, Best10Products ON 1 FROM [Sales]")
    md_static = sorted(str(r[-1]) for r in tom.query(mds, mdb, q)[1])
    _, rows = tom.query(tabs, tdb, 'EVALUATE SELECTCOLUMNS(Best10Products, "k", Best10Products[ID_Product])')
    static = sorted(str(r[0]) for r in rows)
    names = md_names("Best10ProductsDynamic")
    sub = "(SELECT {[Date Order].[Calendar].[Calendar Year].[CY 2003]} ON 0 FROM [Sales])"
    res = [{"check": "named set by key", "measure": "Best10Products", "md": md_static, "tabular": static,
            "mismatches": len(set(md_static) ^ set(static)) + abs(len(md_static) - len(static))}]
    for label, a, b in (
            ("flag", names, flagged("'Product'[Product]")),
            ("flag with the sort column of a report", names, flagged("'Product'[Product], 'Product'[Product Sort]")),
            ("flag inside CY 2003", md_names("Best10ProductsDynamic", sub),
             flagged("'Product'[Product]", "'Date'[Calendar Year] = \"CY 2003\""))):
        res.append({"check": label, "measure": "Best10ProductsDynamic", "md": a, "tabular": b,
                    "mismatches": len(set(a) ^ set(b))})
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md-db", default="packt-sales-md")
    ap.add_argument("--tab-db", default="packt-sales-tabular")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    mds, tabs = port("as-md"), port("as")
    res = time_checks(mds, a.md_db, tabs, a.tab_db) + geo_checks(mds, a.md_db, tabs, a.tab_db) \
        + set_checks(mds, a.md_db, tabs, a.tab_db)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    for r in res:
        print(r["check"], "|", r["measure"], "| members", r.get("members", "-"), "| md nonblank",
              r.get("md_nonblank", "-"), "| mismatches", r["mismatches"], "|", str(r.get("examples", ""))[:260])


if __name__ == "__main__":
    main()
