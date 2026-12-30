"""State of the MD cells of the tr-* variants of tools/freeze_probe.py: value, empty or error with its message.

  python tools/this_cells.py --prefix P [--only tr-this,tr-this-store]
tom.query (freeze_probe.py) reads a cell in error as empty; a client shows #Error there. Variants with
a utility dimension are read on its member 2 (Prior Year). The databases must exist.
"""
import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tom  # noqa: E402
from freeze_probe import EXTRA, MEASURES, UTILITY, VARIANTS  # noqa: E402
from tom import port  # noqa: E402

ROWS = "{[Store].[Geography].[All], [Store].[Geography].[Region].Members, [Store].[Geography].[Store].Members}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="freeze-probe")
    ap.add_argument("--only")
    a = ap.parse_args()
    for name in a.only.split(",") if a.only else [n for n in VARIANTS if n.startswith("tr-")]:
        for m in MEASURES + EXTRA.get(name, []):
            view = ", [Period View].[Period View].&[2]" if name in UTILITY else ""
            try:
                got = tom.query_cells(port("as-md"), f"{a.prefix}-{name}-md", f"SELECT {{[Measures].{tom.ref(m)}}} ON 0, {ROWS} "
                                      f"ON 1 FROM [Retail Planning] WHERE ([Version].[Version].&[1]{view})")
            except Exception as e:
                print(f"{name} [{m}]: query failed: {str(e).splitlines()[0][:200]}")
                continue
            states = dict(collections.Counter(s for s, _ in got))
            text = "; ".join(sorted({str(v) for s, v in got if s == "error"}))
            print(f"{name} [{m}]: total {got[0][0]}, {states}" + (f", {text}" if text else ""), flush=True)


if __name__ == "__main__":
    main()
