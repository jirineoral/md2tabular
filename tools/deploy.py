"""Deploy a generated TMDL folder to an AS Tabular server, point it at a SQL source and process it.

Usage: python deploy.py <tmdl_dir> --as localhost:53445 --db-name "AW MD2Tab EE"
         [--sql-server "(localdb)\\MSSQLLocalDB"] [--sql-db AdventureWorksDW2022] [--no-process]
Prints processing errors per table (if any).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tom  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tmdl_dir")
    ap.add_argument("--as", dest="server", required=True)
    ap.add_argument("--db-name", required=True)
    ap.add_argument("--sql-server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--sql-db", default="AdventureWorksDW2022")
    ap.add_argument("--no-process", action="store_true")
    a = ap.parse_args()

    tom.load()
    from Microsoft.AnalysisServices.Tabular import (Server, JsonScripter, TmdlSerializer, ProviderDataSource,
                                                    ImpersonationMode)
    db = TmdlSerializer.DeserializeDatabaseFromFolder(a.tmdl_dir)
    db.Name = a.db_name
    db.ID = a.db_name
    for ds in db.Model.DataSources:
        if isinstance(ds, ProviderDataSource):
            ds.ConnectionString = (f"Provider=MSOLEDBSQL;Data Source={a.sql_server};Initial Catalog={a.sql_db};"
                                   "Integrated Security=SSPI;Persist Security Info=false;Use Encryption for Data=false")
            ds.ImpersonationMode = ImpersonationMode.ImpersonateServiceAccount
    for e in db.Model.Expressions:
        if e.Name == "Server":
            e.Expression = f'"{a.sql_server}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'
        if e.Name == "Database":
            e.Expression = f'"{a.sql_db}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'

    srv = Server()
    srv.Connect(f"Data Source={a.server}")
    ok = True
    try:
        res = srv.Execute(JsonScripter.ScriptCreateOrReplace(db))
        errs = [str(m.Description) for r in res for m in r.Messages]
        if errs:
            print("DEPLOY MESSAGES:")
            for x in errs:
                print(" ", x[:1000])
            ok = False
        else:
            print("deployed", a.db_name)
        if ok and not a.no_process:
            refresh = json.dumps({"refresh": {"type": "full", "objects": [{"database": a.db_name}]}})
            res = srv.Execute(refresh)
            errs = [str(m.Description) for r in res for m in r.Messages]
            if errs:
                ok = False
                print("PROCESS MESSAGES:")
                for x in errs:
                    print(" ", x[:1500])
            else:
                print("processed", a.db_name)
    finally:
        srv.Disconnect()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
