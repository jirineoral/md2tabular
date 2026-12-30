"""Copy an MD project and add synthetic roles with database-level rights (own names, no data restrictions).

The roles exist to check, on the Multidimensional and the Tabular engine, that what the converter writes for
`Administer` and `Process` on the database (modelPermission administrator / readRefresh / refresh / read) behaves like
the original: who may query, who may process. Used with tools/probe_db_permissions.py. The copy is meant for out/.

  Probe Admin         DatabasePermission Administer=true, Read=Allowed
  Probe Read Refresh  DatabasePermission Process=true, Read=Allowed; CubePermission Read=Allowed
  Probe Read          DatabasePermission Read=Allowed;               CubePermission Read=Allowed
(the project's own process-only role needs no copy)

Usage: python tools/synthetic/add_db_permission_roles.py <project folder with .cube and .database> <destination>
"""
import os
import shutil
import sys

NS = "http://schemas.microsoft.com/analysisservices/2003/engine"
# role -> (database permission flags, cube read)
ROLES = {
    "Probe Admin": ("<Administer>true</Administer><Read>Allowed</Read>", False),
    "Probe Read Refresh": ("<Process>true</Process><Read>Allowed</Read>", True),
    "Probe Read": ("<Read>Allowed</Read>", True),
}


def insert_before(path, marker, block):
    with open(path, encoding="utf-8-sig") as f:
        t = f.read()
    i = t.index(marker)
    with open(path, "w", encoding="utf-8") as f:
        f.write(t[:i] + block + t[i:])


def main(src, dst):
    shutil.copytree(src, dst)
    names = list(os.listdir(dst))
    cube = os.path.join(dst, next(n for n in names if n.endswith(".cube")))
    db = os.path.join(dst, next(n for n in names if n.endswith(".database")))
    proj = os.path.join(dst, next(n for n in names if n.endswith(".dwproj")))
    cube_perms = []
    for name, (flags, cube_read) in ROLES.items():
        with open(os.path.join(dst, f"{name}.role"), "w", encoding="utf-8") as f:
            f.write(f'<Role xmlns="{NS}"><ID>{name}</ID><Name>{name}</Name></Role>')
        insert_before(db, "</DatabasePermissions>",
                      f"<DatabasePermission><ID>{name}</ID><Name>{name}</Name><RoleID>{name}</RoleID>{flags}"
                      "</DatabasePermission>")
        if cube_read:
            cube_perms.append(f"<CubePermission><ID>{name}</ID><Name>{name}</Name><RoleID>{name}</RoleID>"
                              "<Read>Allowed</Read></CubePermission>")
    insert_before(cube, "<Perspectives>", "<CubePermissions>" + "".join(cube_perms) + "</CubePermissions>")
    with open(proj, encoding="utf-8-sig") as f:
        t = f.read()
    items = "".join(f"<ProjectItem><Name>{n}.role</Name><FullPath>{n}.role</FullPath></ProjectItem>" for n in ROLES)
    i = t.index("<ProjectItem>", t.index("<Roles>"))   # the project lists its files; an unlisted role is not loaded
    with open(proj, "w", encoding="utf-8") as f:
        f.write(t[:i] + items + t[i:])


if __name__ == "__main__":
    main(*sys.argv[1:3])
