"""Which measures an MDX script changes on MD, against what the converter says about them.

  python tools/script_writes_probe.py [--only 3,17] [--out <file>] [--workers 3] [--prefix P]

The scripts are the cases of tests/test_script_writes.py (SCOPEs, assignments outside SCOPE, ranges, IF, cell calculations,
properties), on the synthetic demo cube with two calculated measures: [Four] = [Quantity] * 2, [Five] = [Cost Amount] + 1.
Each one is deployed to MD, converted and deployed to Tabular; the four measures are compared at the total and by region, store,
product, year, quarter and version. Per measure:

  HOLE      Tabular shows another number than MD and the measure has no mark (no status, `converted` or `pattern`)
  needless  MD shows the same numbers as without the script, but the measure is refused or marked `review`
  ok        the rest: equal numbers without a mark, or a mark on a measure the script does change

Needs LocalDB with MD2TabScopeDemo and both private engines (tools/start_as.ps1, MD2TAB_DATA_ROOT). Exit code 1 with a HOLE."""
import argparse
import collections
import concurrent.futures
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "tests")]
MEASURES = ["Quantity", "Cost Amount", "Four", "Five"]
MEMBERS = ("CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS [Measures].[Quantity] * 2;\n"
           "CREATE MEMBER CURRENTCUBE.[Measures].[Five] AS [Measures].[Cost Amount] + 1;\n")
ONE = "[Version].[Version].&[1]"
GROUPS = [("total", "[Store].[Geography].[(All)].Members", None, ONE), ("region", "[Store].[Region].[Region].Members", "'Store'[Region]", ONE),
          ("store", "[Store].[Store].[Store].Members", "'Store'[Store]", ONE), ("product", "[Product].[Product].[Product].Members", "'Product'[Product]", ONE),
          ("year", "[Date].[Calendar].[Year].Members", "'Date'[Year]", ONE), ("quarter", "[Date].[Calendar].[Quarter].Members", "'Date'[Quarter]", ONE),
          ("version", "[Version].[Version].[Version].Members", "'Version'[Version]", None)]


def scripts():
    """The scripts of the tests, in the order of the file, each once."""
    import pytest  # noqa: F401
    import test_script_writes as t
    out = []
    lists = [t.RANGES, t.FUNCTIONS, t.NAMELESS, t.NAMELESS_SCOPES, t.OTHERS, t.NO_WRITES,
             [f"({x}, {t.Y}) = 5;\n" for x in t.STORED]]
    for name, fn in vars(t).items():
        marks = [m for m in getattr(fn, "pytestmark", []) if m.name == "parametrize"]
        if not name.startswith("test_") or len(marks) != 1:
            continue
        args, values = marks[0].args[:2]
        first = args.split(",")[0].strip() if isinstance(args, str) else args[0]
        got = [v[0] if isinstance(v, tuple) else v for v in values]
        if first == "script":
            lists.append(got)
        elif first == "target" and name != "test_the_members_of_measures_are_the_stored_ones":
            lists += [[f"({v}, {t.Y}) = 5;\n" for v in got], [t.assign(v, "5") for v in got]]
        elif first == "inner":
            lists.append([f"SCOPE({t.VERSION}.&[2]);\nSCOPE({v});\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\n" for v in got])
    for s in (s for one in lists for s in one):
        if s and s not in out:
            out.append(s)
    return out


def values(db, port, q, n):
    import tom
    from validate_patterns import num
    _, rows = tom.query(port, db, q)
    return {" / ".join(map(str, r[-n - 1:-n])): [num(v) for v in r[-n:]] for r in rows}


def md_cells(db):
    from tom import port, ref
    on0 = ", ".join(f"[Measures].{ref(m)}" for m in MEASURES)
    return {g: values(db, port("as-md"), f"SELECT {{{on0}}} ON 0, {rows} ON 1 FROM [Retail Planning]" + (f" WHERE ({where})" if where else ""), 4)
            for g, rows, _, where in GROUPS}


def tab_cells(db):
    from tom import port, ref
    out = {}
    for g, _, col, where in GROUPS:
        flt = "TREATAS({1}, 'Version'[VersionKey])" if where else None
        cols = ", ".join(f'"m{i}", ' + (ref(m) if col else f"CALCULATE({ref(m)}, {flt})") for i, m in enumerate(MEASURES))
        q = f"EVALUATE SUMMARIZECOLUMNS({', '.join(x for x in (col, flt, cols) if x)})" if col else f"EVALUATE ROW({cols})"
        out[g] = values(db, port("as"), q, 4)
    return out


def model_status(folder):
    """{measure: MD2TAB_Status or None} of the TMDL."""
    out = {}
    for p in glob.glob(os.path.join(folder, "tmdl", "**", "*.tmdl"), recursive=True):
        with open(p, encoding="utf-8") as f:
            text = f.read()
        for name, body in re.findall(r"^\tmeasure ('[^']+'|\w+) =(.*?)(?=^\t\w|\Z)", text, re.M | re.S):
            m = re.search(r"annotation MD2TAB_Status = (\w+)", body)
            out[name.strip("'")] = m.group(1) if m else None
    return out


def changed(a, b, i):
    """Cells where the two results differ for measure i; the All member of MD has another caption than the DAX row."""
    from freeze_probe import same
    n = 0
    for g in a:
        x, y = (list(a[g].values()), list(b[g].values())) if g == "total" else (a[g], b[g])
        keys = range(max(len(x), len(y))) if g == "total" else set(x) | set(y)
        n += sum(not same((x[k] if g == "total" else x.get(k, [None] * 4))[i], (y[k] if g == "total" else y.get(k, [None] * 4))[i]) for k in keys)
    return n


def work(slot, jobs, prefix):
    import freeze_probe as f
    name = f"sw{slot}"
    out, base = [], None
    for number, script in [(0, "")] + jobs:
        f.VARIANTS[name] = MEMBERS + script
        r = {"n": number, "script": script}
        try:
            built = f.build(name, prefix)
            if "md_error" in built:
                r["md"] = "refused: " + " ".join(re.sub(r"^.*?(?:MESSAGES|failed):?", "", built["md_error"], flags=re.S).split())[-160:]
            else:
                md = md_cells(f"{prefix}-{name}-md")
        except Exception as e:  # the script deploys, but MD cannot evaluate it
            r["md"] = "query failed: " + " ".join(str(e).split())[:160]
        if base is None:
            base = md
            continue
        if "md" not in r:
            if "tab_error" in built:
                r["tab_error"] = built["tab_error"][-300:]
            else:
                tab, status = tab_cells(f"{prefix}-{name}-tab"), model_status(os.path.join(ROOT, "out", "freeze-probe", name, "model"))
                r["measures"] = {m: {"status": status.get(m), "written": changed(md, base, i), "differ": changed(md, tab, i)} for i, m in enumerate(MEASURES)}
        out.append(r)
        print(f"{number}: {r.get('md') or r.get('tab_error') or r['measures']}", flush=True)
    return out


def verdict(m):
    marked = m["status"] not in (None, "converted", "pattern")
    return "HOLE" if m["differ"] and not marked else "needless" if marked and not m["written"] else "ok"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "script-writes.txt"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--prefix", default="writes")
    a = ap.parse_args()
    jobs = list(enumerate(scripts(), 1))
    if a.only:
        jobs = [j for j in jobs if str(j[0]) in a.only.split(",")]
    with concurrent.futures.ProcessPoolExecutor(a.workers) as ex:
        parts = list(ex.map(work, range(a.workers), [jobs[i::a.workers] for i in range(a.workers)], [a.prefix] * a.workers))
    rows, total = sorted((r for p in parts for r in p), key=lambda r: r["n"]), collections.Counter()
    lines = []
    for r in rows:
        text = " ".join(r["script"].split())
        if "measures" not in r:
            total["MD does not run the script" if "md" in r else "TABULAR ERROR"] += 1
            lines.append(f"{r['n']}. {text}\n   " + (f"MD {r['md']}" if "md" in r else f"TABULAR ERROR {r['tab_error']}"))
            continue
        found = {m: verdict(x) for m, x in r["measures"].items()}
        total["scripts compared"] += 1
        total.update(found.values())
        lines.append(f"{r['n']}. {text}\n   " + "; ".join(
            f"[{m}] MD changes {x['written']}, {x['differ']} differ, {x['status'] or 'no mark'}: {found[m]}" for m, x in r["measures"].items()))
    head = f"{len(rows)} scripts: " + ", ".join(f"{k} {n}" for k, n in total.items())
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(head + "\n\n" + "\n".join(lines) + "\n")
    with open(os.path.splitext(a.out)[0] + ".json", "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1, ensure_ascii=False)
    print(head)
    return 1 if total["HOLE"] or total["TABULAR ERROR"] else 0


if __name__ == "__main__":
    sys.exit(main())
