"""Cells quoted in docs/utility-dimension-scope.md that tools/freeze_probe.py does not compare.

  python tools/utility_recheck.py calendar --prefix P   us-ytd and cs-ytd* (deployed by freeze_probe.py) on every
                                                        level of the calendar
  python tools/utility_recheck.py demo                  the stored measures of the demo (deployed by
                                                        run_scope_demo.ps1 as scope-demo-md / scope-demo-tabular)
"""
import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tom  # noqa: E402
import validate_scope as v  # noqa: E402
from freeze_probe import port, same  # noqa: E402
from validate_patterns import num  # noqa: E402


def calendar(prefix):
    for name, measure, view in (("us-ytd", "Quantity", (3, "YTD")), ("cs-ytd", "Dbl", None), ("cs-ytd-months", "Dbl", None),
                                ("cs-ytd-quarters", "Dbl", None), ("cs-ytd-store-ratio", "Dbl", None)):
        for level in ("Year", "Quarter", "Month", "Date"):
            where = "[Version].[Version].&[1]" + (f", [Period View].[Period View].&[{view[0]}]" if view else "")
            _, a = tom.query(port("as-md"), f"{prefix}-{name}-md", f"SELECT {{[Measures].{tom.ref(measure)}}} ON 0, "
                             f"[Date].[Calendar].[{level}].Members ON 1 FROM [Retail Planning] WHERE ({where})")
            flt = "TREATAS({1}, 'Version'[VersionKey])" + (
                f", TREATAS({{\"{view[1]}\"}}, 'Period View'[Period View])" if view else "")
            _, b = tom.query(port("as"), f"{prefix}-{name}-tab",
                             f"EVALUATE SUMMARIZECOLUMNS('Date'[{level}], {flt}, \"m\", {tom.ref(measure)})")
            md, tab = {str(r[-2]): num(r[-1]) for r in a}, {str(r[0]): num(r[-1]) for r in b}
            diff = [k for k in md if not same(md[k], tab.get(k))]
            first = f", first {diff[0]}: MD {md[diff[0]]} Tabular {tab.get(diff[0])}" if diff else ""
            print(f"{name} [{measure}] per {level}: {len(md)} cells, {len(diff)} differ{first}", flush=True)


def demo():
    md, tab = (port("as-md"), "scope-demo-md"), (port("as"), "scope-demo-tabular")
    ms = ["Sales Amount", "Quantity", "Cost Amount", "Unit Cost"]
    ctx = {k: set() for k in ("timed", "ytd_calc", "text", "no_refs", "label_blank")} | {"mdx": {}}
    total, reasons = collections.Counter(), collections.Counter()
    for vk, vname in v.VERSIONS.items():
        for pk, pname in v.VIEWS.items():
            for g, (rows, cols, n) in v.GROUPINGS.items():
                if g in ("day", "month x product"):
                    continue
                a = v.mdx_rows(*md, rows, ms, f"([Version].[Version].&[{vk}], [Period View].[Period View].&[{pk}])")
                if g == v.GRAND:
                    a = [r[-len(ms):] for r in a]
                b = v.dax_rows(*tab, cols, ms, [f"TREATAS({{{vk}}}, 'Version'[VersionKey])",
                                                f"TREATAS({{\"{pname}\"}}, 'Period View'[Period View])"])
                r = v.compare(g, a, b, n, ms, vname, pname, g, ctx)
                total.update(checks=1, cells=r["cells"], differ=r["mismatches"], unexplained=len(r["unexplained"]))
                reasons.update(r["reasons"])
        print(f"demo, stored measures, up to version {vname}: {dict(total)}, reasons {dict(reasons)}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["calendar", "demo"])
    ap.add_argument("--prefix", default="freeze-probe")
    args = ap.parse_args()
    calendar(args.prefix) if args.what == "calendar" else demo()
