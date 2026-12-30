"""Does a role with database rights behave the same on a Multidimensional and a Tabular engine?

For each role, on each engine, connected with `Roles=<role>` (the local test engines run under the administrator, who
may do that): may it query, may it process? The converter writes Administer as modelPermission administrator,
Process (with Read on the cube) as readRefresh, Process without Read as refresh, and a plain Read as read; this prints
the matrix so that the mapping can be compared with what the original MD role can do.

Usage (databases deployed from a project made with tools/synthetic/add_db_permission_roles.py):
  python tools/probe_db_permissions.py --md localhost:51073 --md-db probe-md --tab localhost:51070 --tab-db probe-tabular
      --cube "Analysis Services Tutorial" --table "Sales Territory" --dimension "Sales Territory"
      --role Role --role "Probe Admin" --role "Probe Read Refresh" --role "Probe Read" [--json out.json]

"Query" runs `SELECT FROM [cube]` (MD) and `EVALUATE ROW("n", COUNTROWS(<table>))` (Tabular). "Process" refreshes one
table (Tabular, TOM) or processes one dimension (MD, AMO). A failure is shown with the engine's first message line.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tom  # noqa: E402


def first_line(e):
    return " ".join(str(e).split("\n")[0].split())[:160]


def can_query(server, database, role, text):
    try:
        tom.query(server, f"{database};Roles={role}", text)
        return "yes", None
    except Exception as e:  # noqa: BLE001 - the engine's refusal is the result
        return "no", first_line(e)


def execute(server_cls, server, database, role, command):
    """Sends one command (TMSL or ASSL) as the role. A process-only role cannot read metadata, so no object model is
    loaded: the command names the objects. Returns ("yes", None) or ("no", first message of the engine)."""
    srv = server_cls()
    try:
        srv.Connect(f"Data Source={server};Roles={role}")   # no catalog: a role without Read cannot open one
        results = srv.Execute(command)
        for r in results:
            for m in r.Messages:
                if "Error" in type(m).__name__:
                    return "no", first_line(m.Description)
        return "yes", None
    except Exception as e:  # noqa: BLE001
        return "no", first_line(e)
    finally:
        try:
            srv.Disconnect()
        except Exception:  # noqa: BLE001
            pass


def can_process_tabular(server, database, role, table):
    from Microsoft.AnalysisServices.Tabular import Server
    tmsl = json.dumps({"refresh": {"type": "full", "objects": [{"database": database, "table": table}]}})
    return execute(Server, server, database, role, tmsl)


def can_process_md(server, database, role, dimension):
    from Microsoft.AnalysisServices import Server
    xmla = ('<Process xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"><Object>'
            f"<DatabaseID>{database}</DatabaseID><DimensionID>{dimension}</DimensionID></Object>"
            "<Type>ProcessUpdate</Type></Process>")
    return execute(Server, server, database, role, xmla)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("--md", "--md-db", "--tab", "--tab-db", "--cube", "--table", "--dimension"):
        ap.add_argument(a, required=True)
    ap.add_argument("--role", action="append", required=True)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    tom.load()
    rows = []
    for role in a.role:
        row = {"role": role}
        row["md query"] = can_query(a.md, a.md_db, role, f"SELECT FROM [{a.cube}]")
        row["tab query"] = can_query(a.tab, a.tab_db, role, f'EVALUATE ROW("n", COUNTROWS(\'{a.table}\'))')
        row["md process"] = can_process_md(a.md, a.md_db, role, a.dimension)
        row["tab process"] = can_process_tabular(a.tab, a.tab_db, role, a.table)
        rows.append(row)
    print(f"{'role':24}{'MD query':10}{'Tab query':11}{'MD process':12}{'Tab process':12}")
    for r in rows:
        print(f"{r['role']:24}{r['md query'][0]:10}{r['tab query'][0]:11}{r['md process'][0]:12}{r['tab process'][0]:12}")
    for r in rows:
        for k in ("md query", "tab query", "md process", "tab process"):
            if r[k][1]:
                print(f"  {r['role']} / {k}: {r[k][1]}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
