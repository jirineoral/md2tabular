"""Does an MD engine give allowed minus denied when AllowedSet and DeniedSet sit on one attribute?
Learn does not describe the combination, so it is measured with a throwaway role on an existing MD test database.

Usage: python tools/role_set_probe.py --db aw-ee5-md --dimension Product --attribute Category
           --cube "Adventure Works" --hierarchy "[Product].[Category]" --allowed Bikes,Clothing --denied Clothing,Accessories
"""
import argparse
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tom  # noqa: E402

NS = "http://schemas.microsoft.com/analysisservices/2003/engine"
ROLE = f"MD2TabSetProbe{os.getpid()}"   # a new role per run: overwriting one invalidates its permissions


def run(srv, parent, body):
    xmla = (f'<Create AllowOverwrite="true" xmlns="{NS}"><ParentObject>{parent}</ParentObject>'
            f"<ObjectDefinition>{body}</ObjectDefinition></Create>")
    msgs = [str(m.Description) for r in srv.Execute(xmla) for m in r.Messages]
    if msgs:
        raise SystemExit("\n".join(msgs[:5]))


def main():
    ap = argparse.ArgumentParser()
    for n in ("db", "dimension", "attribute", "cube", "hierarchy", "allowed", "denied"):
        ap.add_argument("--" + n, required=True)
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", "as-md", "port.txt"), encoding="utf-8-sig") as f:
        server = "localhost:" + f.read().strip()

    def members(csv):
        return "{" + ", ".join(f"{a.hierarchy}.[{m}]" for m in csv.split(",")) + "}"

    tom.load()
    from Microsoft.AnalysisServices import Server
    srv = Server()
    srv.Connect(f"Data Source={server}")
    try:
        db = srv.Databases.FindByName(a.db)
        dim = next(d for d in db.Dimensions if d.Name == a.dimension)
        attr = next(x for x in dim.Attributes if x.Name == a.attribute)
        cube = next(c for c in db.Cubes if c.Name == a.cube)
        base = f"<DatabaseID>{a.db}</DatabaseID>"
        run(srv, base, f"<Role><ID>{ROLE}</ID><Name>{ROLE}</Name></Role>")
        run(srv, base, f"<DatabasePermission><ID>{ROLE}P</ID><Name>{ROLE}P</Name><RoleID>{ROLE}</RoleID>"
                       "<Read>Allowed</Read></DatabasePermission>")
        run(srv, base + f"<DimensionID>{dim.ID}</DimensionID>",
            f"<DimensionPermission><ID>{ROLE}D</ID><Name>{ROLE}D</Name><RoleID>{ROLE}</RoleID><Read>Allowed</Read>"
            f"<AttributePermissions><AttributePermission><AttributeID>{attr.ID}</AttributeID>"
            f"<AllowedSet>{members(a.allowed)}</AllowedSet><DeniedSet>{members(a.denied)}</DeniedSet>"
            "</AttributePermission></AttributePermissions></DimensionPermission>")
        run(srv, base + f"<CubeID>{cube.ID}</CubeID>",
            f"<CubePermission><ID>{ROLE}C</ID><Name>{ROLE}C</Name><RoleID>{ROLE}</RoleID><Read>Allowed</Read>"
            "</CubePermission>")
    finally:
        srv.Disconnect()
    q = f"SELECT {{[Measures].DefaultMember}} ON 0, {a.hierarchy}.Members ON 1 FROM [{a.cube}]"
    print("admin:", [r[-2] for r in tom.query(server, a.db, q)[1]])
    print("role :", [r[-2] for r in tom.query(server, f"{a.db};Roles={ROLE}", q)[1]])
    print("allowed", a.allowed, "| denied", a.denied)


if __name__ == "__main__":
    main()
