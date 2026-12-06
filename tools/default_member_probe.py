"""What does a value assignment on a default member of a utility dimension change? Measured on copies of the synthetic
scope-demo cube, each with one statement appended to its MDX script, against the unchanged cube. mdx_scope.plan refuses
these assignments because every measure shows those cells; this checks that claim on the MD engine.

Usage: python tools/default_member_probe.py [--keep]   (needs tools/start_as.ps1 -Mode multidimensional and LocalDB)
Writes out/default-member-probe/results.json and prints the cells that differ from the unchanged cube.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tom  # noqa: E402

CUBE = "[Retail Planning]"
PV = "[Period View].[Period View]"
SQL_DB = "MD2TabScopeDemo"
OUT = os.path.join(ROOT, "out", "default-member-probe")
ALTER = f"ALTER CUBE CURRENTCUBE UPDATE DIMENSION {PV}, DEFAULT_MEMBER = {PV}.&[2];\n"
VARIANTS = {
    "base": "",
    "all-measures": f"SCOPE({PV}.&[1]);\n    THIS = 7;\nEND SCOPE;\n",
    "one-measure": f"SCOPE([Measures].[Quantity], {PV}.&[1]);\n    THIS = 7;\nEND SCOPE;\n",
    "control-non-default": f"SCOPE([Measures].[Quantity], {PV}.&[2]);\n    THIS = 7;\nEND SCOPE;\n",
    "alter-only": ALTER,
    "alter-new-default": ALTER + f"SCOPE([Measures].[Quantity], {PV}.&[2]);\n    THIS = 7;\nEND SCOPE;\n",
    "alter-data-member": ALTER + f"SCOPE([Measures].[Quantity], {PV}.&[1]);\n    THIS = 7;\nEND SCOPE;\n",
}
MEASURES = "{[Measures].[Quantity], [Measures].[Sales Amount], [Measures].[Cost Amount]}"
QUERIES = {
    "no period view named": f"SELECT {MEASURES} ON 0 FROM {CUBE}",
    "years, no period view named": f"SELECT {MEASURES} ON 0, [Date].[Calendar].[Year].Members ON 1 FROM {CUBE}",
    "period view members": f"SELECT {MEASURES} ON 0, {PV}.[Period View].Members ON 1 FROM {CUBE}",
    "period view x years": f"SELECT {MEASURES} ON 0, {PV}.[Period View].Members * [Date].[Calendar].[Year].Members "
                           f"ON 1 FROM {CUBE}",
}


def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode:
        raise SystemExit(f"{args[0]} failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r.stdout


def cells(server, db):
    out = {}
    for name, q in QUERIES.items():
        cols, rows = tom.query(server, db, q)
        n = len(cols) - 3
        for row in rows:
            for c, v in zip(cols[n:], row[n:]):
                label = " / ".join(str(x) for x in row[:n] if x is not None)
                out[f"{name} | {label} | {c}"] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="keep the test databases on the engine")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", "as-md", "port.txt"), encoding="utf-8-sig") as f:
        server = "localhost:" + f.read().strip()
    with open(os.path.join(ROOT, "samples", "scope-demo", "script.mdx"), encoding="utf-8") as f:
        script = f.read()
    os.makedirs(OUT, exist_ok=True)
    results, mapping = {}, {}
    for name, extra in VARIANTS.items():
        path = os.path.join(OUT, name)
        os.makedirs(path, exist_ok=True)
        sp = os.path.join(path, "script.mdx")
        with open(sp, "w", encoding="utf-8") as f:
            f.write(script.rstrip() + "\n\n" + extra)
        proj, conv, db = os.path.join(path, "project"), os.path.join(path, "convert"), f"scope-defmember-{name}"
        run("tools/synthetic/build_scope_demo.py", "--project", "--out", proj, "--script", sp, "--database", SQL_DB)
        run("tools/deploy_md.py", proj, "--as", server, "--db-name", db, "--sql-db", SQL_DB)
        results[name] = cells(server, db)
        for step in (("md2tab/cli.py", "convert", proj, "--out", conv, "--database", SQL_DB, "--name", db),
                     ("md2tab/check_sql.py", conv, "--database", SQL_DB),
                     ("md2tab/cli.py", "convert", proj, "--out", conv, "--database", SQL_DB, "--name", db)):
            run(*step)
        mapping[name] = extra
        print("done", name, flush=True)
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    base = results["base"]
    for name, got in results.items():
        diff = {k: (base.get(k), v) for k, v in got.items() if base.get(k) != v}
        print(f"\n== {name}: {len(diff)} of {len(got)} cells differ from the unchanged cube")
        for k, (b, v) in list(diff.items())[:14]:
            print(f"   {k}: {b} -> {v}")
    if not a.keep:
        tom.load()
        from Microsoft.AnalysisServices import Server
        srv = Server()
        srv.Connect(f"Data Source={server}")
        try:
            for name in VARIANTS:
                db = srv.Databases.FindByName(f"scope-defmember-{name}")
                if db is not None:
                    db.Drop()
        finally:
            srv.Disconnect()


if __name__ == "__main__":
    main()
