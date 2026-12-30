"""MD vs Tabular on Adventure Works: a measure read through a time shift or a period-to-date, with attributes of the date
dimension beside the hierarchy on rows (day name, day of month, a week, another calendar).

One script with every measure of MEASURES: deploy to MD, convert, deploy to Tabular, compare every measure on each attribute
of the date dimension alone and beside each level of the calendar.

  python tools/shift_probe.py [--prefix P] [--tab-prefix P] [--tab-only] [--compare-only] [--code <md2tab folder>]
                              [--time-shift positional] [--drop] [--measures m1,m2] [--group regex] [--slicer set or item]
                              [--show N] [--json file]
Needs LocalDB with AdventureWorksDW2022 and both private engines (tools/start_as.ps1, MD2TAB_DATA_ROOT)."""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import parent_child_probe as pc  # noqa: E402
from freeze_probe import run, same  # noqa: E402
from tom import port, query, ref  # noqa: E402

S = "[Measures].[Internet Sales Amount]"
CAL, FIS = "[Date].[Calendar].CurrentMember", "[Date].[Fiscal].CurrentMember"
BACK = f"ParallelPeriod([Date].[Calendar].[Calendar Year], 1, {CAL})"
MONDAY = "[Date].[Day Name].&[2]"
MEASURES = {
    "S Year": f"({S}, {BACK})",
    "S Quarter": f"({S}, ParallelPeriod([Date].[Calendar].[Calendar Quarter], 1, {CAL}))",
    "S Prev": f"({S}, {CAL}.PrevMember)",
    "S YTD": f"Sum(YTD({CAL}), {S})",
    "S QTD": f"Sum(QTD({CAL}), {S})",
    "S YTD Back": f"Sum(YTD({BACK}), {S})",
    "S Fiscal": f"({S}, ParallelPeriod([Date].[Fiscal].[Fiscal Year], 1, {FIS}))",
    "S Fiscal Prev": f"({S}, {FIS}.PrevMember)",
    "S Monday": f"({S}, {BACK}, {MONDAY})",
    "S Any Day": f"({S}, {BACK}, [Date].[Day Name].[All Periods])",
    "S Growth": f"{S} - ({S}, {BACK})",
    "S Nested": f"([Measures].[S YTD], {BACK})",
    "S Nested Year": f"([Measures].[S Year], {BACK})",
    "S Nested Prev": f"([Measures].[S Prev], {BACK})",
    # not additive: a distinct count, the last day with data, the average of the days; None = the measure itself, to compare with
    "Customer Count": None, "End of Day Rate": None, "Average Rate": None,
    "C Year": f"([Measures].[Customer Count], {BACK})", "C Prev": f"([Measures].[Customer Count], {CAL}.PrevMember)",
    "E Year": f"([Measures].[End of Day Rate], {BACK})", "E Prev": f"([Measures].[End of Day Rate], {CAL}.PrevMember)",
    "A Year": f"([Measures].[Average Rate], {BACK})", "A Prev": f"([Measures].[Average Rate], {CAL}.PrevMember)",
}
# named sets become flag columns, created members of a dimension the items of a calculation group: --slicer <name>
SETS = {"ZZ Weekend": "[Date].[Day Name].&[1], [Date].[Day Name].&[7]", "ZZ Spring": "[Date].[Month of Year].&[3], [Date].[Month of Year].&[4]",
        "ZZ Years": "[Date].[Calendar Year].&[2012], [Date].[Calendar Year].&[2013]"}
ITEMS = {"ZZ Back": f"([Measures].CurrentMember, {BACK})", "ZZ Prev": f"([Measures].CurrentMember, {CAL}.PrevMember)",
         "ZZ YTD": f"Aggregate(YTD({CAL}), [Measures].CurrentMember)"}
OTHER = {"ZZ YTD": {"Internet Sales Amount": "S YTD"}}     # in MD the item asks for itself: compared with the measure of the same formula
CURRENCY = "Euro"                                           # the rate of the default member is 1 on every day
ON = "[Promotion].[Promotion]"
SCRIPT = "".join(f"CREATE MEMBER CURRENTCUBE.[Measures].{ref(m)} AS {x};\n" for m, x in MEASURES.items() if x) + \
    "".join(f"CREATE SET CURRENTCUBE.[{n}] AS {{{x}}};\n" for n, x in SETS.items()) + \
    "".join(f"CREATE MEMBER CURRENTCUBE.{ON}.[{n}] AS {x.replace('CurrentMember, ', f'CurrentMember, {ON}.[All Promotions], ', 1) if x[0] == '(' else x};\n"
            for n, x in ITEMS.items())
LEVELS = ("Calendar Year", "Calendar Semester", "Calendar Quarter", "Month Name", "Date")
FISCAL = ("Fiscal Year", "Fiscal Semester", "Fiscal Quarter")
BESIDE = ("Day Name", "Day of Week", "Day of Month", "Day of Year", "Month of Year", "Calendar Quarter of Year",
          "Calendar Semester of Year", "Calendar Week", "Calendar Week of Year", "Fiscal Week", "Fiscal Week of Year",
          "Fiscal Quarter of Year", "Fiscal Semester of Year")
NAME = "shift"


def groupings():
    """Tuples of attributes of [Date]."""
    out = [(), *((a,) for a in LEVELS + FISCAL + BESIDE)]
    out += [(x, y) for x in LEVELS[:4] for y in BESIDE + FISCAL]
    out += [(x, y) for x in FISCAL for y in BESIDE] + [("Date", "Day Name"), ("Month Name", "Day Name", "Day of Month")]
    return out


def slicer(name):
    """(MDX WHERE clause, DAX filter)"""
    if name in SETS:
        return f" WHERE [{name}]", f"TREATAS({{TRUE}}, 'Date'[{name}]), "
    if name in ITEMS:
        return f" WHERE ({ON}.[{name}])", f"TREATAS({{\"{name}\"}}, 'Promotion Calculations'[Promotion Calculation]), "
    if name == CURRENCY:
        return " WHERE ([Destination Currency].[Destination Currency].[EURO])", "TREATAS({\"EURO\"}, 'Destination Currency'[Destination Currency]), "
    return "", ""


def cells(prefix, tab_prefix, group, names, item, where="", flt=""):
    """{member: ([MD values], [Tabular values])}"""
    n, read = len(names), [OTHER.get(item, {}).get(m, m) for m in names]
    where = "" if item in OTHER else where
    on1 = ", " + " * ".join(f"[Date].[{a}].[{a}].Members" for a in group) + " ON 1" if group else ""
    _, a = query(port("as-md"), f"{prefix}-{NAME}-md",
                 f"SELECT {{{', '.join('[Measures].' + ref(m) for m in read)}}} ON 0{on1} FROM [Adventure Works]{where}")
    k, tab = len(group), {}
    for i, m in enumerate(names):       # one by one: together the slow ones are read for the rows of all the others too
        _, b = query(port("as"), f"{tab_prefix}-{NAME}-tab", f"EVALUATE SUMMARIZECOLUMNS("
                     + "".join(f"'Date'[{x}], " for x in group) + flt + f'"m", {ref(m)})' if group else
                     f'EVALUATE ROW("m", CALCULATE({", ".join([ref(m), *([flt[:-2]] if flt else [])])}))')
        for r in b:
            tab.setdefault(tuple(map(str, r[:k])), [None] * n)[i] = pc.number(r[-1])
    md = {tuple(map(str, r[:k])): [pc.number(v) for v in r[-n:]] for r in a}
    return {key: (md.get(key, [None] * n), tab.get(key, [None] * n)) for key in sorted(set(md) | set(tab))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="sh")
    ap.add_argument("--tab-prefix")
    ap.add_argument("--tab-only", action="store_true")
    ap.add_argument("--compare-only", action="store_true")
    ap.add_argument("--drop", action="store_true")
    ap.add_argument("--time-shift")
    ap.add_argument("--current-member")
    ap.add_argument("--show", type=int, default=1, help="examples per grouping and measure")
    ap.add_argument("--json")
    ap.add_argument("--measures", help="only these, comma-separated (the ones that read another shift are slow)")
    ap.add_argument("--slicer", choices=[*SETS, *ITEMS, CURRENCY])
    ap.add_argument("--group", help="only the groupings whose name matches this pattern")
    ap.add_argument("--code", default=os.path.join(ROOT, "md2tab"))
    a = ap.parse_args()
    tab_prefix = a.tab_prefix or a.prefix
    out = os.path.join(ROOT, "out", "shift-probe")
    proj, conv = os.path.join(out, "project"), os.path.join(out, f"model-{tab_prefix}")
    if not a.compare_only:
        pc.VARIANTS[NAME] = SCRIPT
        pc.write_project(NAME, proj)
        if not a.tab_only:
            run(os.path.join(HERE, "deploy_md.py"), proj, "--as", port("as-md"), "--db-name", f"{a.prefix}-{NAME}-md",
                "--sql-db", pc.SQL_DB)
        run(os.path.join(a.code, "cli.py"), "convert", proj, "--out", conv, "--database", pc.SQL_DB, "--name",
            f"{tab_prefix}-{NAME}-tab", *(("--time-shift", a.time_shift) if a.time_shift else ()),
            *(("--current-member", a.current_member) if a.current_member else ()))
        run(os.path.join(HERE, "deploy.py"), os.path.join(conv, "tmdl"), "--as", port("as"), "--db-name",
            f"{tab_prefix}-{NAME}-tab", "--sql-db", pc.SQL_DB)
    names = a.measures.split(",") if a.measures else list(MEASURES)
    totals, rows, dump = dict.fromkeys(names, 0), 0, {}
    for group in (g for g in groupings() if not a.group or re.search(a.group, " x ".join(g))):
        got = cells(a.prefix, tab_prefix, group, names, a.slicer, *slicer(a.slicer))
        rows += len(got)
        parts = []
        for i, m in enumerate(names):
            bad = [(k, x[i], y[i]) for k, (x, y) in got.items() if not same(x[i], y[i])]
            totals[m] += len(bad)
            if bad:
                dump[f"{' x '.join(group)} | {m}"] = bad
                parts.append(f"   {m}: {len(bad)} differ, e.g. {bad[:a.show]}")
        print(f"== {' x '.join(group) or 'total'}: {len(got)} rows, {len(parts)} measures differ", *parts, sep="\n", flush=True)
    print(f"ALL {rows} rows; rows that differ:", json.dumps(totals))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dump, f, indent=1)
    if a.drop:
        pc.drop(port("as"), f"{tab_prefix}-{NAME}-tab")
        pc.drop(port("as-md"), f"{a.prefix}-{NAME}-md")
    return 1 if any(totals.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
