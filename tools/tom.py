"""Thin pythonnet bridge to TOM (Microsoft.AnalysisServices.Tabular) for TMDL validation and deployment."""
import glob
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = os.path.join(_HERE, "lib", "microsoft.analysisservices.netcore.retail.amd64", "lib", "netcoreapp3.0")

_loaded = False


def load():
    global _loaded
    if _loaded:
        return
    from pythonnet import load as _pn_load
    _pn_load("coreclr")
    import clr  # noqa: E402
    sys.path.append(_LIB)
    for name in ("Microsoft.AnalysisServices.Core", "Microsoft.AnalysisServices",
                 "Microsoft.AnalysisServices.Tabular", "Microsoft.AnalysisServices.Tabular.Json"):
        clr.AddReference(os.path.join(_LIB, name + ".dll"))
    _loaded = True


_ADOMD = os.path.join(_HERE, "lib", "microsoft.analysisservices.adomdclient.netcore.retail.amd64", "lib",
                      "netcoreapp3.0", "Microsoft.AnalysisServices.AdomdClient.dll")


def query(server, database, text):
    """Run a DAX or MDX query; returns (column_names, rows)."""
    load()
    import clr
    clr.AddReference(_ADOMD)
    from Microsoft.AnalysisServices.AdomdClient import AdomdConnection, AdomdCommand
    cn = AdomdConnection(f"Data Source={server};Catalog={database}")
    cn.Open()
    try:
        cmd = AdomdCommand(text, cn)
        rdr = cmd.ExecuteReader()
        cols = [rdr.GetName(i) for i in range(rdr.FieldCount)]
        rows = []
        while rdr.Read():
            row = []
            for i in range(rdr.FieldCount):
                v = rdr.GetValue(i)
                row.append(None if v is None else (float(str(v)) if type(v).__name__ in ("Decimal",) else
                                                    v if isinstance(v, (int, float, str, bool)) else str(v)))
            rows.append(row)
        rdr.Close()
        return cols, rows
    finally:
        cn.Close()


def validate_tmdl(folder):
    """Deserialize a TMDL folder; returns (database, error_message)."""
    load()
    from Microsoft.AnalysisServices.Tabular import TmdlSerializer
    try:
        db = TmdlSerializer.DeserializeDatabaseFromFolder(folder)
        return db, None
    except Exception as ex:  # TmdlFormatException / TmdlSerializationException
        return None, str(ex)


def model_stats(db):
    m = db.Model
    return {
        "tables": m.Tables.Count,
        "columns": sum(t.Columns.Count for t in m.Tables),
        "measures": sum(t.Measures.Count for t in m.Tables),
        "hierarchies": sum(t.Hierarchies.Count for t in m.Tables),
        "relationships": m.Relationships.Count,
        "roles": m.Roles.Count,
        "perspectives": m.Perspectives.Count,
    }


def deploy(db, server="localhost", database_name=None):
    """Create or replace the database on an AS Tabular server via TMSL."""
    load()
    from Microsoft.AnalysisServices.Tabular import Server, JsonScripter
    if database_name:
        db.Name = database_name
        db.ID = database_name
    srv = Server()
    srv.Connect(f"Data Source={server}")
    try:
        tmsl = JsonScripter.ScriptCreateOrReplace(db)
        res = srv.Execute(tmsl)
        msgs = [str(m.Description) for r in res for m in r.Messages]
        return tmsl, msgs
    finally:
        srv.Disconnect()


if __name__ == "__main__":
    db, err = validate_tmdl(sys.argv[1])
    if err:
        print("INVALID:", err)
        sys.exit(1)
    print("VALID", model_stats(db))
