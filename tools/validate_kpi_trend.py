"""KPI trends (or goals, statuses) of a converted project against the cube, on every level of a date hierarchy.
  python tools/validate_kpi_trend.py --md SERVER --md-db DB --tab SERVER --tab-db DB [--time-shift positional] [--part goal|status]
      [--kpi "Internet Revenue"] [--by Customer.City]
--by puts the members of an attribute beside the dates: a city has years without sales between years with them, the whole cube has not.
Members whose name occurs under more than one key are left out (Tabular groups by name).
The trend expressions come from the mapping of the project (Adventure Works Enterprise), as measures of the query. Deploy the model with
the same --time-shift: position columns it lacks are defined in the query, which is slow. Exit code 1 when a cell differs."""
import argparse
import collections
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "md2tab")]
import gen_tmdl  # noqa: E402
import mdx_map  # noqa: E402
import parse_md  # noqa: E402
import tom  # noqa: E402

LEVELS = {"Fiscal": ("Fiscal Year", "Fiscal Semester", "Fiscal Quarter", "Month"), "Calendar": ("Calendar Year", "Calendar Quarter")}


def same(a, b):
    return a == b or a is not None and b is not None and abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for x in ("--md", "--md-db", "--tab", "--tab-db"):
        ap.add_argument(x, required=True)
    ap.add_argument("--time-shift", default="dateadd")
    ap.add_argument("--part", choices=["trend", "goal", "status"], default="trend")
    ap.add_argument("--kpi", action="append", help="only this KPI (repeatable)")
    ap.add_argument("--by", help="<cube dimension>.<attribute> on rows beside the dates")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    project = next(os.path.dirname(p) for p in glob.glob(os.path.join(ROOT, "samples", "**", "*.dwproj"), recursive=True)
                   if "Enterprise" in p)
    gen = gen_tmdl.Generator(parse_md.parse_project(project), options={"mdx_patterns": False}).build()
    spec = mdx_map.spec_from_generator(gen, time_shift=a.time_shift)
    positions = {}
    kpis = [r for r in mdx_map.map_cube(spec, gen.cube, positions) if r["kind"] == "KPI" and (r.get("parts") or {}).get(a.part)
            and (not a.kpi or r["object"] in a.kpi)]
    if not kpis:
        sys.exit(f"no KPI with a translated {a.part}: {a.kpi or 'the whole cube'}")
    missing = sorted({k["name"] for k in gen.cube["kpis"] if k.get(a.part) and (not a.kpi or k["name"] in a.kpi)} - {r["object"] for r in kpis})
    print(f"{len(kpis)} x {a.part}, not translated: {missing}")
    have = {r[0] for r in tom.query(a.tab, a.tab_db, "SELECT [ExplicitName] FROM $SYSTEM.TMSCHEMA_COLUMNS")[1]}
    defs = "".join(f"COLUMN {mdx_map.dq(t)}[{c}] = {x}\n" for (t, c), x in positions.items() if c not in have)
    known = {r[0] for r in tom.query(a.tab, a.tab_db, "SELECT [Name] FROM $SYSTEM.TMSCHEMA_MEASURES")[1]}
    for i, r in enumerate(kpis):
        p = r["parts"]
        if "value_expr" in p and p["value_measure"] not in known:
            defs += f"MEASURE 'Date'{mdx_map.mref(p['value_measure'])} = {p['value_expr']}\n"
        if r.get("goal_measure") and r["goal_measure"] not in known:
            defs += f"MEASURE 'Date'{mdx_map.mref(r['goal_measure'])} = {p['goal']}\n"
        defs += f"MEASURE 'Date'[t{i}] = {p[a.part]}\n"
        if a.show and not i:
            print(p[a.part])
    by_set = by_col = ""
    if a.by:
        dim, attribute = a.by.split(".", 1)
        x = spec["dimensions"][dim]["attributes"][attribute]
        by_set, by_col = f"[{dim}].[{attribute}].[{attribute}].Members * ", mdx_map.dc(x["table"], x["column"]) + ", "
    bad = 0
    for hier, levels in LEVELS.items():
        for lv in levels:
            cols = [c for c in (spec["dimensions"]["Date"]["hierarchies"][hier]["levels"])]
            attr = {c["name"]: spec["dimensions"]["Date"]["attributes"][c["attribute"]]["column"] for c in cols}
            names = [c["name"] for c in cols][:[c["name"] for c in cols].index(lv) + 1]
            _, md = tom.query(a.md, a.md_db, "SELECT {" + ",".join(f'KPI{a.part.title()}("{r["object"]}")' for r in kpis) +
                              f"}} ON 0, {by_set}[Date].[{hier}].[{lv}].Members ON 1 FROM [Adventure Works]")
            _, tab = tom.query(a.tab, a.tab_db, f"DEFINE\n{defs}EVALUATE SUMMARIZECOLUMNS({by_col}" + ", ".join(
                f"'Date'[{attr[n]}]" for n in names) + ", " + ", ".join(f'"k{i}", [t{i}]' for i in range(len(kpis))) + ")")
            n = len(names) + bool(a.by)
            if a.by:
                seen = collections.Counter(tuple(map(str, r[:n])) for r in md)
                twice = {k[0] for k, c in seen.items() if c > 1}
                md = [r for r in md if str(r[0]) not in twice]
                if twice:
                    print(f"   {len(twice)} members left out, their names are not unique")
            t = {tuple(map(str, r[:n])): r[n:] for r in tab}
            for i, r in enumerate(kpis):
                diff = [(k, v[i], t.get(k, [None] * len(kpis))[i]) for k, v in ((tuple(map(str, x[:n])), x[n:]) for x in md)
                        if not same(v[i], t.get(k, [None] * len(kpis))[i])]
                bad += len(diff)
                if diff:
                    print(f"   {hier}.{lv} {r['object']}: {len(diff)} of {len(md)} differ, e.g. {diff[:3]}")
            print(f"== {hier}.{lv}: {len(md)} rows x {len(kpis)} x {a.part}")
    print("cells that differ:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
