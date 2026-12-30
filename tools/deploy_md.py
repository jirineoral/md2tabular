"""Deploy an SSAS Multidimensional project folder (ASSL source files, no SSDT build) to an MD server via XMLA,
repoint the data source and process it.

Usage: python deploy_md.py <md_project_folder> --as localhost:55013 --db-name "AW MD EE"
         [--sql-server "(localdb)\\MSSQLLocalDB"] [--sql-db AdventureWorksDW2022] [--no-process]
"""
import argparse
import copy
import re
import glob
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "md2tab"))
import parse_md  # noqa: E402
import tom  # noqa: E402

NS = "http://schemas.microsoft.com/analysisservices/2003/engine"
READ_ONLY = {"CreatedTimestamp", "LastSchemaUpdate", "LastProcessed", "State", "CurrentStorageMode",
             "ProcessingState", "AttributeHierarchyProcessingState", "ConnectionStringSecurity",
             "ImpersonationInfoSecurity", "EstimatedSize", "Annotations", "LastUpdate", "EstimatedRows",
             "EstimatedCount", "AggregationDesignID_", "Version"}
# not read-only, but dropped for the test engine: a notification binding to a table the DSV does not have (seen on a
# public cube, 2026-12) makes every query on that dimension fail
DROP_FOR_TEST = {"ProactiveCaching"}


def local(tag):
    return tag.split("}")[-1]


def strip(el):
    for c in list(el):
        if local(c.tag) in READ_ONLY | DROP_FOR_TEST:
            el.remove(c)
        else:
            strip(c)
    for k in list(el.attrib):
        if "design-time-name" in k:
            del el.attrib[k]
    return el


def child(el, name):
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def sub(parent, name):
    e = ET.SubElement(parent, f"{{{NS}}}{name}")
    return e


def project_files(folder, ext):
    """Files of one kind that belong to the project: the .dwproj lists them, per-machine copies stay out
    (same rule as parse_md, which reads the model)."""
    found = sorted(glob.glob(os.path.join(glob.escape(folder), f"*.{ext}")))
    projs = glob.glob(os.path.join(glob.escape(folder), "*.dwproj"))
    listed = parse_md.project_items(projs[0]) if len(projs) == 1 else None
    return found if listed is None else [f for f in found if os.path.basename(f).lower() in listed]


def project_folder(path):
    """The folder with the project files: accepts a solution folder or a .dwproj like convert does, and refuses
    a project without a .cube file instead of creating a database that has no cube."""
    folder = parse_md.resolve_project_folder(path)
    if not project_files(folder, "cube"):
        raise ValueError(f"no .cube file in the project folder {folder}")
    return folder


def build_database(folder, db_name, sql_server, sql_db):
    ET.register_namespace("", NS)
    dbf = glob.glob(os.path.join(glob.escape(folder), "*.database"))
    db_permissions = []
    if dbf:
        db = strip(ET.parse(dbf[0]).getroot())
        dps = child(db, "DatabasePermissions")
        db_permissions = list(dps) if dps is not None else []
        for c in list(db):
            if local(c.tag) in ("Dimensions", "Cubes", "DataSources", "DataSourceViews", "Roles",
                                "Assemblies", "MiningStructures", "DatabasePermissions"):
                db.remove(c)
    else:
        db = ET.Element(f"{{{NS}}}Database")
    for tag, val in (("ID", db_name), ("Name", db_name)):
        e = child(db, tag)
        if e is None:
            e = sub(db, tag)
        e.text = val
    ds_parent = sub(db, "DataSources")
    for f in project_files(folder, "ds"):
        ds = strip(ET.parse(f).getroot())
        child(ds, "ConnectionString").text = (
            f"Provider=MSOLEDBSQL;Data Source={sql_server};Initial Catalog={sql_db};"
            "Integrated Security=SSPI;Use Encryption for Data=false")
        managed = child(ds, "ManagedProvider")   # the connection string above is OLE DB; .NET SqlClient refuses Provider=
        if managed is not None:
            ds.remove(managed)
        imp = child(ds, "ImpersonationInfo")
        if imp is not None:
            for c in list(imp):
                imp.remove(c)
            sub(imp, "ImpersonationMode").text = "ImpersonateServiceAccount"
        ds_parent.append(ds)
    dsv_parent = sub(db, "DataSourceViews")
    raw_dsvs = []
    for i, f in enumerate(project_files(folder, "dsv")):
        # DSV embeds an XSD whose QName references rely on xmlns=""; keep it byte-for-byte.
        raw = open(f, encoding="utf-8-sig").read()
        raw = re.sub(r"<\?xml[^>]*\?>", "", raw)
        raw = re.sub(r"<(CreatedTimestamp|LastSchemaUpdate|Annotations)>.*?</\1>", "", raw, flags=re.S)
        marker = sub(dsv_parent, "DataSourceView")
        marker.text = f"@@DSV{i}@@"
        raw_dsvs.append(raw.strip())
    db.set("_raw_dsvs", "\x1f".join(raw_dsvs))
    dim_parent = sub(db, "Dimensions")
    for f in project_files(folder, "dim"):
        dim_parent.append(strip(ET.parse(f).getroot()))
    cube_parent = sub(db, "Cubes")
    for f in project_files(folder, "cube"):
        cube = strip(ET.parse(f).getroot())
        pf = f[:-5] + ".partitions"
        if os.path.exists(pf):
            pcube = strip(ET.parse(pf).getroot())
            mgs = {child(g, "ID").text: g for g in child(cube, "MeasureGroups")}
            pmgs = child(pcube, "MeasureGroups")
            for pg in (list(pmgs) if pmgs is not None else []):
                g = mgs.get(child(pg, "ID").text)
                if g is None:
                    continue
                for part in ("Partitions", "AggregationDesigns"):
                    pe = child(pg, part)
                    if pe is not None:
                        old = child(g, part)
                        if old is not None:
                            g.remove(old)
                        g.append(copy.deepcopy(pe))
        cube_parent.append(cube)
    roles = glob.glob(os.path.join(glob.escape(folder), "*.role"))
    if roles:
        rp = sub(db, "Roles")
        for f in roles:
            r = strip(ET.parse(f).getroot())
            mem = child(r, "Members")
            if mem is not None:
                r.remove(mem)  # environment-specific accounts
            rp.append(r)
        # a role without its database permission cannot connect; keep the permissions of the roles deployed here
        ids = {child(r, "ID").text for r in rp}
        keep = [p for p in db_permissions if child(p, "RoleID") is not None and child(p, "RoleID").text in ids]
        if keep:
            dp = sub(db, "DatabasePermissions")
            for p in keep:
                dp.append(p)
    # element order matters for ASSL deserialization: collections after scalar properties is accepted
    return db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--as", dest="server", required=True)
    ap.add_argument("--db-name", required=True)
    ap.add_argument("--sql-server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--sql-db", default="AdventureWorksDW2022")
    ap.add_argument("--no-process", action="store_true")
    ap.add_argument("--dump", help="write the XMLA to this file")
    a = ap.parse_args()
    try:
        folder = project_folder(a.project)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    db = build_database(folder, a.db_name, a.sql_server, a.sql_db)
    raw_dsvs = db.attrib.pop("_raw_dsvs").split("\x1f")
    body = ET.tostring(db, encoding="unicode")
    for i, raw in enumerate(raw_dsvs):
        body = re.sub(r"<DataSourceView>@@DSV%d@@</DataSourceView>" % i, lambda m, r=raw: r, body)
    xmla = f'<Create AllowOverwrite="true" xmlns="{NS}"><ObjectDefinition>' + body + "</ObjectDefinition></Create>"
    if a.dump:
        open(a.dump, "w", encoding="utf-8").write(xmla)
    tom.load()
    from Microsoft.AnalysisServices import Server
    srv = Server()
    srv.Connect(f"Data Source={a.server}")
    ok = True
    try:
        res = srv.Execute(xmla)
        msgs = [str(m.Description) for r in res for m in r.Messages]
        if msgs:
            ok = False
            print("CREATE MESSAGES:")
            for m in msgs[:30]:
                print(" ", m[:800])
        else:
            print("created", a.db_name)
        if ok and not a.no_process:
            proc = (f'<Process xmlns="{NS}"><Object><DatabaseID>{a.db_name}</DatabaseID></Object>'
                    "<Type>ProcessFull</Type></Process>")
            res = srv.Execute(proc)
            msgs = [str(m.Description) for r in res for m in r.Messages]
            errs = [m for m in msgs if "error" in m.lower() or "fail" in m.lower()]
            if errs:
                ok = False
                print("PROCESS MESSAGES:")
                for m in errs[:30]:
                    print(" ", m[:800])
            else:
                print("processed", a.db_name, f"({len(msgs)} info messages)")
    finally:
        srv.Disconnect()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
