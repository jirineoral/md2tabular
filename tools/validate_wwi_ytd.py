"""Compare the YTD measures of the WWI cube (`YTD(CurrentMember)` and `YTD(ParallelPeriod(..., 1, CurrentMember))`)
on two databases: MDX on a multidimensional one, DAX on a Tabular one. compare.py slices by one attribute and shows a
failed MD cell as empty; this runs the whole Calendar level chain (All, year, half, quarter, month, every date, the
Unknown member), the months by a second dimension and a month chosen by a slicer, and counts MD cells in error apart.

Usage: python tools/validate_wwi_ytd.py --md-db wwi-md --tab-db wwi-tabular --out out/wwi/validation-ytd.json
"""
import argparse
import collections
import json
import math
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tom  # noqa: E402
from tom import port  # noqa: E402

CUBE = "Wide World Importers"
LEVELS = ["Year", "Half Of Year", "Quarter", "Month", "Date"]
# fact -> (date role in MD, base measures with the names of their YTD and previous YTD measure, second attribute:
#          (MD dimension, attribute, Tabular table))
FACTS = {
    "Sale": ("Invoice Date", {
        "Sales Total Excluding Tax": ("Sales Total Excluding Tax Invoice YTD",
                                      "Sales Total Excluding Tax Previous Invoice YTD"),
        "Sales Total Including Tax": ("Sales Total Including Tax Invoice YTD",
                                      "Sales Total Including Tax Previous Invoice YTD"),
        "Sales Quantity": ("Sales Quantity Total Invoice YTD", "Sales Quantity Total Previous Invoice YTD")},
        ("Stock Item", "Color", "Stock Item")),
    "Order": ("Order Date", {
        "Order Quantity": ("Order Quantity Order Date YTD", "Order Quantity Order Date Previous YTD"),
        "Order Total Excluding Tax": ("Order Total Excluding Tax Order Date YTD",
                                      "Order Total Excluding Tax Order Date Previous YTD"),
        "Order Total Including Tax": ("Order Total Including Tax Order Date YTD",
                                      "Order Total Including Tax Order Date Previous YTD")},
        ("Stock Item", "Color", "Stock Item")),
    "Transaction": ("Transaction Date", {
        "Transaction Total Excluding Tax": ("Transaction Total Excluding Tax Date YTD",
                                            "Transaction Total Excluding Tax Previous Date YTD"),
        "Transaction Total Including Tax": ("Transaction Total Including Tax Date YTD",
                                            "Transaction Total Including Tax Date Previous YTD")},
        ("Customer", "Buying Group", "Customer")),
    "Purchase": ("Transaction Date", {
        "Ordered Purchase Outers": ("Ordered Purchase Outers Date YTD", "Ordered Purchase Outers Date Previous YTD"),
        "Ordered Purchase Quantity": ("Ordered Purchase Quantity Date YTD",
                                      "Ordered Purchase Quantity Date Previous YTD")},
        ("Stock Item", "Color", "Stock Item")),
}


def caption(v):
    """Caption as both engines show it: dates as yyyy-mm-dd, the Tabular blank row as the MD Unknown member."""
    if v is None or v == "":
        return "Unknown"
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4}) ", str(v))
    return f"{m[3]}-{int(m[1]):02}-{int(m[2]):02}" if m else str(v)


def close(a, b):
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-6)


def rows(raw, keys):
    return {tuple(caption(x) for x in r[:keys]): r[keys:] for r in raw}


def compare_rows(md, states, tab, names):
    """Per measure: cells with a value on both sides that agree, both empty, different, MD in error."""
    out = {}
    for i, n in enumerate(names):
        c, diffs = collections.Counter(), []
        for k in sorted(set(md) | set(tab)):
            a, b = md.get(k, [None] * len(names))[i], tab.get(k, [None] * len(names))[i]
            if states.get(k, [("empty", None)] * len(names))[i][0] == "error":
                c["md_error"] += 1
                c["md_error_tab_value"] += b is not None
            elif close(a, b):
                c["same" if a is not None else "both_empty"] += 1
            else:
                c["diff"] += 1
                diffs.append([" / ".join(k) or "All", a, b])
        out[n] = dict(c, diffs=diffs)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md-db", required=True)
    ap.add_argument("--tab-db", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    md, tab = port("as-md"), port("as")
    result = collections.defaultdict(dict)
    sample = {}

    def run(slice_name, names, keys, mdx_axis, dax, where=""):
        axis0 = "{" + ", ".join(f"[Measures].{tom.ref(n)}" for n in names) + "}"
        q = f"SELECT {axis0} ON 0" + (f", {mdx_axis} ON 1" if mdx_axis else "") + f" FROM [{CUBE}] {where}"
        _, m = tom.query(md, a.md_db, q)
        st = tom.query_cells(md, a.md_db, q)
        n = len(names)
        m = [[*r[:len(r) - n][-keys:], *r[len(r) - n:]] if keys else r for r in m]
        states = {tuple(caption(x) for x in r[:keys]): st[i * n:(i + 1) * n] for i, r in enumerate(m)}
        _, t = tom.query(tab, a.tab_db, dax)
        md_rows, tab_rows = rows(m, keys), rows(t, keys)
        if len(md_rows) != len(m) or len(tab_rows) != len(t):
            raise SystemExit(f"{slice_name}: row captions are not unique")
        for name, r in compare_rows(md_rows, states, tab_rows, names).items():
            result[name][slice_name] = r
        for i, name in enumerate(names):
            for k in ((), ("2015",), ("2015", "H1", "Q1", "March"), ("2015", "H1", "Q1", "March", "2015-03-15")):
                if k in md_rows and slice_name in ("All", "Year", "Month", "Date"):
                    sample.setdefault(name, {})[" / ".join(k) or "All"] = [md_rows[k][i], tab_rows.get(k, [None] * n)[i]]

    for role, bases, (dim, attr, table) in FACTS.values():
        names = [n for pair in bases.values() for n in pair]
        ms = ", ".join(f'"m{i}", {tom.ref(n)}' for i, n in enumerate(names))
        run("All", names, 0, "", f"EVALUATE ROW({ms})")
        for depth, level in enumerate(LEVELS, 1):
            cols = ", ".join(f"'Date'[{c}]" for c in LEVELS[:depth])
            run(level, names, depth, f"[{role}].[Calendar].[{level}].MEMBERS",
                f"EVALUATE SUMMARIZECOLUMNS({cols}, {ms})")
        cols = ", ".join(f"'Date'[{c}]" for c in LEVELS[:4])
        run(f"Month x {attr}", names, 5,
            f"[{role}].[Calendar].[Month].MEMBERS * [{dim}].[{attr}].[{attr}].MEMBERS",
            f"EVALUATE SUMMARIZECOLUMNS({cols}, '{table}'[{attr}], {ms})")
        run("slicer month 2015-03", names, 0, "", f"EVALUATE CALCULATETABLE(ROW({ms}), 'Date'[Month Key] = 201503)",
            f"WHERE [{role}].[Calendar].[Month].&[201503]")
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"md_db": a.md_db, "tab_db": a.tab_db, "measures": result, "sample": sample}, f,
                  ensure_ascii=False, indent=1, default=str)
    total = collections.Counter()
    for name, slices in result.items():
        c = collections.Counter()
        for r in slices.values():
            c.update({k: v for k, v in r.items() if k != "diffs"})
        total.update(c)
        where = {s: r["diff"] for s, r in slices.items() if r.get("diff")}
        print(f"{name}: {dict(c)}" + (f"; differences {where}" if where else ""))
    print("total", dict(total))


if __name__ == "__main__":
    main()
