"""WWI measures built on StrToMember(Format(Now(), "yyyy")): the data ends in 2016, so with today's date both engines
are empty and compare.py passes them without proving anything. This runs each measure at the grand total with the year
fixed to one that has data, in MDX and in DAX.

Usage: python tools/validate_wwi_now.py --year 2016 --out out/wwi/validation-now.json
"""
import argparse
import glob
import json
import math
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tom  # noqa: E402

NOW_YEAR = re.compile(r'FORMAT\s*\(\s*(?:DATEADD\s*\(\s*"y"\s*,\s*-1\s*,\s*NOW\s*\(\s*\)\s*\)|NOW\s*\(\s*\))\s*,\s*"yyyy"\s*\)',
                      re.I)
MEASURE = re.compile(r"^\tmeasure ('(?:[^']|'')+'|\S+) = (?:```\n(.*?)\n\s*```|(.*?))\n(.*?)(?=^\tmeasure |^\tcolumn |\Z)",
                     re.S | re.M)


def port(folder):
    with open(os.path.join(ROOT, "data", folder, "port.txt"), encoding="utf-8-sig") as f:
        return "localhost:" + f.read().strip()


def measures():
    """[(name, dax, mdx)] of the TMDL measures that use TODAY()."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "out", "wwi", "tmdl", "tables", "*.tmdl"))):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for m in MEASURE.finditer(text):
            dax = (m.group(2) or m.group(3) or "").strip()
            mdx = re.search(r"annotation MD_MDX = (.*)", m.group(4))
            if "TODAY()" in dax and mdx:
                out.append((m.group(1).strip("'"), dax, mdx.group(1).strip()))
    return out


def fix_dax(text, year):
    return re.sub(r"YEAR\(\(?TODAY\(\)(?: - 1\))?\)", str(year), text)


def close(a, b):
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2016)
    ap.add_argument("--md-db", default="wwi-md")
    ap.add_argument("--tab-db", default="wwi-tabular")
    ap.add_argument("--cube", default="Wide World Importers")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    md, tab = port("as-md"), port("as")
    res = []
    for name, dax, mdx in measures():
        fixed = NOW_YEAR.sub(f'"{a.year}"', mdx)
        row = {"measure": name, "mdx": fixed}
        if re.search(r"\bNOW\s*\(", fixed, re.I):
            row["status"] = "not fixed: other use of Now()"
            res.append(row)
            continue
        try:
            _, r = tom.query(md, a.md_db, f"WITH MEMBER Measures.X AS {fixed} SELECT {{Measures.X}} ON 0 FROM [{a.cube}]")
            row["md"] = r[0][-1] if r else None
            _, r = tom.query(tab, a.tab_db, f'EVALUATE ROW("x", {fix_dax(dax, a.year)})')
            row["tabular"] = r[0][0] if r else None
            row["status"] = "same" if close(row["md"], row["tabular"]) else "DIFF"
        except Exception as e:  # engine errors are results here
            row["status"] = "error: " + str(e)[:300]
        res.append(row)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    for r in res:
        print(r["status"][:120], "|", r["measure"], "|", r.get("md"), "|", r.get("tabular"))
    print(len(res), "measures")


if __name__ == "__main__":
    main()
