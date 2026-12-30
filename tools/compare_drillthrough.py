"""Compare the detail rows of a converted model with DRILLTHROUGH on the cube, action by action.

  python tools/compare_drillthrough.py <convert output folder> --md SERVER --md-db DB --tab SERVER --tab-db DB
         [--cell "<MDX member or tuple> => <DAX filter>"]... [--only ACTION] [--maxrows 2000000]

The report of the conversion names the columns; the deployed Tabular model must have the detail rows expressions
(written by the converter, or by hand from the proposal in the report). Every action is run on the total and on each --cell. Compared are the number of rows
and, for every column both sides return, the values; when all columns agree, also whole rows. The order does not count. Exit code 1 when anything differs or fails."""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "md2tab")]
import gap_check  # noqa: E402
from drillthrough import MANY_TO_MANY  # noqa: E402
from tom import query, ref  # noqa: E402


def drillthrough(cube, source, returned, where, maxrows):
    """The MDX of one cell; `source` is the measure as [group].[measure], the cell needs [Measures].[measure]."""
    measure = source[source.index("].[") + 2:]
    names = ", ".join(s if not s.startswith("[$") else f"NAME({s})" for s in returned)
    return (f"DRILLTHROUGH MAXROWS {maxrows} SELECT {{[Measures].{measure}}} ON 0 FROM {ref(cube)}"
            + (f" WHERE ({where})" if where else "") + f" RETURN {names}")


def detail_rows(measure, flt):
    inner = f"DETAILROWS({ref(measure)})"
    return "EVALUATE " + (f"CALCULATETABLE({inner}, {flt})" if flt else inner)


def value(v):
    """Numbers to 4 decimals (a money column is a double on one side), an empty text is no value. NAME() makes a text of a
    number, so a text that is written like a number is one; "007" is not."""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)) or isinstance(v, str) and re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", v):
        return round(float(v), 4) + 0.0
    return v if v not in ("", None) else None


def differences(names, md, tab, limit=3):
    """[(column, number of values only in MD, only in Tabular, examples)] of two lists of rows in the same column order"""
    out = []
    for i, n in enumerate(names):
        a, b = (collections.Counter(value(r[i]) for r in rows) for rows in (md, tab))
        if a != b:
            out.append((n, sum((a - b).values()), sum((b - a).values()),
                        [*list((a - b))[:limit], "|", *list((b - a))[:limit]]))
    return out


def pairs_differ(md, tab):
    """Number of MD rows without an equal Tabular row: equal columns may still belong to other rows."""
    a, b = (collections.Counter(tuple(value(v) for v in r) for r in rows) for rows in (md, tab))
    return sum((a - b).values())


def expressions(model, f, action):
    """[(measure to run, [column names left out on purpose])], one measure for every different detail rows expression."""
    out, seen = [], set()
    for t in model.values():
        for n, m in t["measures"].items():
            if n not in f["measures"]:
                continue
            o = m if m.detail_rows is not None else t["table"]
            if o.annotations.get(gap_check.DRILL, action).lower() != action.lower():
                continue            # the measure returns the rows of another action
            if o.detail_rows in seen:
                continue
            seen.add(o.detail_rows)
            names = [c["name"] for c in f["columns"]]
            out.append((n, set(gap_check.reasons(o.annotations.get(gap_check.DRILL_OMITTED), names))))
    return out


def compare(item, measure, omitted, md, tab, cell, maxrows):
    """(True when equal, text)"""
    f, (where, flt) = item["drillthrough"], cell
    # the MDX cell needs a measure: the first among the columns, else the measure that is run (same name in the cube)
    cell_measure = next((c["source"] for c in f["columns"] if c["source"] and not c["source"].startswith("[$")),
                        f"[{f['measure_group'].replace(']', ']]')}].{ref(measure)}")
    cols, rows = query(*tab, detail_rows(measure, flt))
    have = {c.strip("[]").lower(): i for i, c in enumerate(cols)}
    missing = [c["name"] for c in f["columns"] if c["name"].lower() not in have and c["name"] not in omitted]
    if missing:
        return False, "columns of the action that the detail rows do not return: " + ", ".join(missing)
    shared = [c for c in f["columns"] if c["source"] and c["name"].lower() in have]
    if not shared:
        return False, "the detail rows have none of the columns of the action"
    _, original = query(*md, drillthrough(f["cube"], cell_measure, [c["source"] for c in shared], where, maxrows))
    mine = [[r[have[c["name"].lower()]] for c in shared] for r in rows]
    diff = differences([c["name"] for c in shared], original, mine)
    apart = 0 if diff else pairs_differ(original, mine)
    text = f"rows MD {len(original)} Tabular {len(mine)}, {len(shared)} columns, {len(diff)} differ" + (
        f", {apart} rows have no equal row" if apart else "") + (f", left out: {', '.join(sorted(omitted))}" if omitted else "")
    if len(original) >= maxrows:
        return False, text + " (MAXROWS reached)"
    left = [c for c in f["columns"] if c["source"] and c.get("problem") == MANY_TO_MANY]
    if left:        # MD may repeat a fact row for every member of such a column: said, the rows cannot be compared
        names = ", ".join(c["name"] for c in left)
        try:
            _, full = query(*md, drillthrough(f["cube"], cell_measure, [c["source"] for c in (*shared, *left)], where, maxrows))
            if len(full) != len(original):
                text += f"\n      WARNING: with {names} MD returns {len(full)} rows, without {len(original)}"
        except Exception as ex:
            text += f"\n      WARNING: MD with {names} failed: {str(ex).splitlines()[0][:200]}"
    return not diff and not apart and len(original) == len(mine), text + "".join(
        f"\n      {n}: {a} values only in MD, {b} only in Tabular, e.g. {e}" for n, a, b, e in diff)


def cells(args):
    out = [("", "")]
    for c in args or []:
        a, sep, b = c.partition("=>")
        if not sep or not a.strip() or not b.strip():
            raise SystemExit(f"--cell needs '<MDX member> => <DAX filter>': {c}")
        out.append((a.strip(), b.strip()))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    for x in ("--md", "--md-db", "--tab", "--tab-db"):
        ap.add_argument(x, required=True)
    ap.add_argument("--cell", action="append")
    ap.add_argument("--only")
    ap.add_argument("--maxrows", type=int, default=2_000_000)
    a = ap.parse_args(argv)
    todo = cells(a.cell)
    with open(os.path.join(a.out, "conversion-report.json"), encoding="utf-8") as f:
        every = [i for i in json.load(f)["items"] if i.get("drillthrough")]
    items = [i for i in every if a.only in (None, i["object"])]
    reported, compared = {i["object"].lower() for i in every}, 0
    model, bad = gap_check.read_model(os.path.join(a.out, "tmdl")), 0
    for i in items:
        f = i["drillthrough"]
        runs = [] if f["problem"] else expressions(model, f, i["object"])
        others = sorted({o.annotations[gap_check.DRILL] for t in model.values()
                         for o in (t["table"], *t["measures"].values()) if gap_check.DRILL in o.annotations
                         and (o.name in f["measures"] or o.kind == "table" and o.name == f["table"])})
        taken = [o for o in others if o.lower() in reported and o.lower() != i["object"].lower()]
        if not runs and taken and not f["problem"] and not f["default"]:
            print(f"SKIP {i['object']}: its measures return the rows of {', '.join(taken)}")
            continue
        if not runs:
            why = f["problem"] or (f"its measures return the rows of {', '.join(others)}" if others
                                   else "none of its measures is in the model")
            print(f"DIFF {i['object']}: cannot be compared: {why}")
            bad += 1
        for (measure, omitted), cell in ((r, c) for r in runs for c in todo):
            try:
                ok, text = compare(i, measure, omitted, (a.md, a.md_db), (a.tab, a.tab_db), cell, a.maxrows)
            except Exception as ex:     # a refused statement is a result of its own
                ok, text = False, str(ex).splitlines()[0][:300]
            bad += not ok
            compared += 1
            print(f"{'OK  ' if ok else 'DIFF'} {i['object']} [{measure}] @ {cell[0] or 'total'}: {text}", flush=True)
    if not items:
        print("no drillthrough action with details in the report")
    elif not compared:
        print("no comparison was run")
    return 1 if bad or not compared else 0


if __name__ == "__main__":
    sys.exit(main())
