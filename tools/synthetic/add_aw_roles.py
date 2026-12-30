"""Copy the AdventureWorks EE project and add synthetic test roles (own names, own constructs) to the copy.

The roles exist only to compare numbers under a role on the Multidimensional and the Tabular engine
(tools/compare_role.py). The copy is meant for out/, never for samples/.

Usage: python tools/synthetic/add_aw_roles.py <AWDW2019Multidimensional-EE project folder> <destination folder>
"""
import os
import shutil
import sys

CAT = "[Product].[Category]"
TERR = "[Sales Territory].[Sales Territory Country]"

# role -> (dimension file, cube dimension id, attribute id, allowed set, denied set, VisualTotals, where the permission sits)
ROLES = {
    "Cmp Allowed": ("Product", "Product Category Name", f"{{{CAT}.[Bikes], {CAT}.[Clothing]}}", None, "1", "dimension"),
    "Cmp Denied": ("Product", "Product Category Name", None, f"{{{CAT}.[Accessories]}}", "1", "dimension"),
    "Cmp Both": ("Product", "Product Category Name", f"{{{CAT}.[Bikes], {CAT}.[Clothing]}}",
                 f"{{{CAT}.[Clothing]}}", "1", "dimension"),
    "Cmp Cube Level": ("Sales Territory", "Sales Territory Country", f"{{{TERR}.[United States]}}", None, "1", "cube"),
    "Cmp No Visual Totals": ("Product", "Product Category Name", f"{{{CAT}.[Bikes], {CAT}.[Clothing]}}", None, "0",
                             "dimension"),
}
NS = "http://schemas.microsoft.com/analysisservices/2003/engine"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attribute_permission(attr, allowed, denied, vt):
    x = f"<AttributePermission><AttributeID>{attr}</AttributeID>"
    if allowed:
        x += f"<AllowedSet>{esc(allowed)}</AllowedSet>"
    if denied:
        x += f"<DeniedSet>{esc(denied)}</DeniedSet>"
    return x + f"<VisualTotals>{vt}</VisualTotals></AttributePermission>"


def insert_before(path, marker, block):
    with open(path, encoding="utf-8-sig") as f:
        t = f.read()
    i = t.index(marker)
    with open(path, "w", encoding="utf-8") as f:
        f.write(t[:i] + block + t[i:])


def main(src, dst):
    shutil.copytree(src, dst)
    dim_perms, cube_perms = {}, []
    for name, (dim, attr, allowed, denied, vt, where) in ROLES.items():
        with open(os.path.join(dst, f"{name}.role"), "w", encoding="utf-8") as f:
            f.write(f'<Role xmlns="{NS}"><ID>{name}</ID><Name>{name}</Name></Role>')
        ap = attribute_permission(attr, allowed, denied, vt)
        if where == "dimension":
            dim_perms.setdefault(dim, []).append(
                f"<DimensionPermission><ID>{name}</ID><Name>{name}</Name><RoleID>{name}</RoleID><Read>Allowed</Read>"
                f"<AttributePermissions>{ap}</AttributePermissions></DimensionPermission>")
            cube_perms.append(f"<CubePermission><ID>{name}</ID><Name>{name}</Name><RoleID>{name}</RoleID>"
                              "<Read>Allowed</Read></CubePermission>")
        else:
            cube_perms.append(
                f"<CubePermission><ID>{name}</ID><Name>{name}</Name><RoleID>{name}</RoleID><Read>Allowed</Read>"
                f"<DimensionPermissions><DimensionPermission><CubeDimensionID>Dim {dim}</CubeDimensionID>"
                f"<Read>Allowed</Read><AttributePermissions>{ap}</AttributePermissions></DimensionPermission>"
                "</DimensionPermissions></CubePermission>")
    for dim, perms in dim_perms.items():
        insert_before(os.path.join(dst, f"{dim}.dim"), "\n  <Attributes>",   # the top-level one, not a diagram shape's
                      "<DimensionPermissions>" + "".join(perms) + "</DimensionPermissions>")
    cube = os.path.join(dst, "Adventure Works.cube")
    insert_before(cube, "<Perspectives>", "<CubePermissions>" + "".join(cube_perms) + "</CubePermissions>")
    proj = os.path.join(dst, next(f for f in os.listdir(dst) if f.endswith(".dwproj")))
    items = "".join(f"<ProjectItem><Name>{n}.role</Name><FullPath>{n}.role</FullPath></ProjectItem>" for n in ROLES)
    with open(proj, encoding="utf-8-sig") as f:
        t = f.read()
    marker = "<ProjectItem>"          # the project lists its files; a role the project does not list is not loaded
    i = t.index(marker)
    with open(proj, "w", encoding="utf-8") as f:
        f.write(t[:i] + items + t[i:])
    db = next(f for f in os.listdir(dst) if f.endswith(".database"))
    insert_before(os.path.join(dst, db), "</Database>", "<DatabasePermissions>" + "".join(
        f"<DatabasePermission><ID>{n}</ID><Name>{n}</Name><RoleID>{n}</RoleID><Read>Allowed</Read>"
        "</DatabasePermission>" for n in ROLES) + "</DatabasePermissions>")


if __name__ == "__main__":
    main(*sys.argv[1:3])
