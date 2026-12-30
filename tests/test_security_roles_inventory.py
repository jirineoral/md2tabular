"""Role inventory (tools/security_roles_inventory.py) and the role fixes found while building it.

Only the repo's own synthetic scope-demo project and hand-written XML are used; nothing from third-party cubes."""
import os
import re
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402
import security_roles_inventory as inv  # noqa: E402

DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
needs_demo = pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")
NS = 'xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"'


def role(rid, name, members=()):
    ms = "".join(f"<Member><Name>{m}</Name></Member>" for m in members)
    return f'<Role {NS}><ID>{rid}</ID><Name>{name}</Name><Members>{ms}</Members></Role>'


def attr_perm(attr, allowed=None, denied=None, default=None, vt=None):
    x = f"<AttributePermission><AttributeID>{attr}</AttributeID>"
    for tag, val in (("AllowedSet", allowed), ("DeniedSet", denied), ("DefaultMember", default),
                     ("VisualTotals", vt)):
        if val is not None:
            x += f"<{tag}>{val}</{tag}>"
    return x + "</AttributePermission>"


def dim_perm(rid, *aps, read="Allowed"):
    return (f"<DimensionPermission><ID>d{rid}</ID><RoleID>{rid}</RoleID><Read>{read}</Read>"
            f"<AttributePermissions>{''.join(aps)}</AttributePermissions></DimensionPermission>")


def make_project(tmp_path):
    """A project of its own: every construct the inventory knows, spread over .role, .database, .cube, .dim."""
    d = tmp_path / "P"
    d.mkdir()
    (d / "A.role").write_text(role("rA", "Static", ["DOMAIN\\x"]), encoding="utf-8")
    (d / "B.role").write_text(role("rB", "Dynamic"), encoding="utf-8")
    (d / "C.role").write_text(role("rC", "Cells"), encoding="utf-8")
    (d / "D.role").write_text(role("rD", "Admin"), encoding="utf-8")
    (d / "P.database").write_text(
        f'<Database {NS}><ID>P</ID><Name>P</Name><Roles>{role("rE", "Inline").replace(f" {NS}", "")}</Roles>'
        "<DatabasePermissions>"
        "<DatabasePermission><ID>1</ID><RoleID>rD</RoleID><Administer>true</Administer><Read>Allowed</Read>"
        "</DatabasePermission>"
        "<DatabasePermission><ID>2</ID><RoleID>rA</RoleID><Read>Allowed</Read></DatabasePermission>"
        "</DatabasePermissions></Database>", encoding="utf-8")
    (d / "C.cube").write_text(
        f"<Cube {NS}><ID>C</ID><Name>Sales</Name><CubePermissions>"
        "<CubePermission><ID>c1</ID><RoleID>rC</RoleID><Read>Allowed</Read><CellPermissions>"
        "<CellPermission><Access>Read</Access><Expression>[Measures].CurrentMember IS [Measures].[X]"
        "</Expression></CellPermission>"
        "<CellPermission><Access>ReadContingent</Access><Expression>NOT (UserName() = 'a')</Expression>"
        "</CellPermission></CellPermissions></CubePermission>"
        "<CubePermission><ID>c2</ID><RoleID>rA</RoleID><Read>Allowed</Read><DimensionPermissions>"
        "<DimensionPermission><CubeDimensionID>Store</CubeDimensionID><Read>Allowed</Read>"
        "<AttributePermissions>"
        + attr_perm("Region", allowed="{[Store].[Region].&amp;[1], [Store].[Region].&amp;[2]}", vt="1")
        + "</AttributePermissions></DimensionPermission></DimensionPermissions></CubePermission>"
        "</CubePermissions></Cube>", encoding="utf-8")
    (d / "S.dim").write_text(
        f"<Dimension {NS}><ID>S</ID><Name>Store</Name><DimensionPermissions>"
        + dim_perm("rB", attr_perm("Region", allowed="NonEmpty([Store].[Region].Members, "
                                                      "StrToMember('[U].[U].[' + UserName() + ']'))"))
        + dim_perm("rA", attr_perm("Region", allowed="{[Store].[Region].&amp;[1]}",
                                   denied="{[Store].[Region].&amp;[2]}"),
                   attr_perm("Store", default="[Store].[Store].&amp;[7]"))
        + dim_perm("rC", attr_perm("Region", allowed="SecurityLib.AllowedSet()"), read="None")
        + "</DimensionPermissions></Dimension>", encoding="utf-8")
    return str(d)


def kinds(role_):
    return [c["kind"] for c in role_["constructs"]]


def test_every_role_and_construct_is_listed(tmp_path):
    res = inv.inventory(make_project(tmp_path))
    by = {r["name"]: r for r in res["roles"]}
    assert sorted(by) == ["Admin", "Cells", "Dynamic", "Inline", "Static"]   # .role files and inline <Roles>
    assert by["Static"]["members"] == ["DOMAIN\\x"]
    assert "Database Administer" in kinds(by["Admin"])
    assert "CellPermission Read: static" in kinds(by["Cells"])
    assert "CellPermission ReadContingent: dynamic (UserName)" in kinds(by["Cells"])
    assert "Dimension Read=None" in kinds(by["Cells"])
    assert "AllowedSet: stored procedure" in kinds(by["Cells"])
    assert "AllowedSet: dynamic (UserName)" in kinds(by["Dynamic"])
    static = kinds(by["Static"])
    assert "AllowedSet: static member list" in static and "VisualTotals=true" in static
    assert "AllowedSet and DeniedSet together (static member list / static member list)" in static
    assert "DefaultMember" in static and "VisualTotals=false" in static
    assert by["Static"]["cubes"] == ["Sales"]
    assert by["Inline"]["constructs"] == []


def test_set_classification():
    assert inv.classify_set("{[D].[A].&[1], [D].[A].[Bikes]}") == "static member list"
    assert inv.classify_set("[D].[A].&[1]") == "static member list"
    assert inv.classify_set("{[D].[A].&[x,y]}") == "static member list"      # comma inside brackets
    assert inv.classify_set("Filter([D].[A].Members, [D].[A].CurrentMember.Name = 'x')") == "MDX expression"
    assert inv.classify_set("StrToSet('{[D].[A].&[1]}')") == "MDX expression (StrToSet)"
    assert inv.classify_set("Generate(x, LinkMember(a, b)) + UserName()") == "dynamic (UserName)"
    assert inv.classify_set("Lib.Fn()") == "stored procedure"
    assert inv.classify_set("[D].[A].Lag(1)") == "MDX expression"
    assert inv.classify_set("") is None


@needs_demo
def test_roles_are_not_double_counted_on_a_real_project():
    res = inv.inventory(DEMO)
    assert res["roles"] == []


def test_main_prints_the_role_count(tmp_path, capsys):
    path = make_project(tmp_path)
    assert inv.main(["--project", path]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "Roles: 5"


# ---- converter: an attribute listed without sets restricts nothing


def demo_with_role(tmp_path, attr_xml, cube_read=None):
    dst = tmp_path / "demo"
    shutil.copytree(DEMO, dst)
    if cube_read is not None:
        c = dst / "Retail Planning.cube"
        t = c.read_text(encoding="utf-8-sig")
        c.write_text(t.replace("<MeasureGroups>", "<CubePermissions><CubePermission><ID>p</ID><RoleID>r1</RoleID>"
                               f"<Read>{cube_read}</Read></CubePermission></CubePermissions><MeasureGroups>", 1),
                     encoding="utf-8")
    (dst / "R.role").write_text(role("r1", "R1"), encoding="utf-8")
    p = dst / "Store.dim"
    t = p.read_text(encoding="utf-8")
    t = t.replace("</Dimension>", "<DimensionPermissions>" + dim_perm("r1", *attr_xml) + "</DimensionPermissions></Dimension>")
    p.write_text(t, encoding="utf-8")
    ir = parse_md.parse_project(str(dst))
    return gen_tmdl.Generator(ir).build()


@needs_demo
def test_attribute_permission_without_sets_is_not_a_closed_table(tmp_path):
    gen = demo_with_role(tmp_path, [attr_perm("Region")])
    (r,) = gen.roles
    assert not r["filters"] and not r.get("incomplete")
    assert not [i for i in gen.report.items if i["area"] == "security" and i["status"] == "placeholder"]


@needs_demo
def test_role_default_member_is_reported_as_a_gap(tmp_path):
    gen = demo_with_role(tmp_path, [attr_perm("Region", allowed="{[Store].[Region].&amp;[1]}",
                                              default="[Store].[Region].&amp;[1]")])
    (r,) = gen.roles
    assert r["incomplete"]
    items = [i for i in gen.report.items if i["feature"] == "DefaultMember in role"]
    assert len(items) == 1 and items[0]["status"] == "manual" and items[0]["automation"] == "C"


@needs_demo
@pytest.mark.parametrize("cube_read, reported", [(None, True), ("None", True), ("Allowed", False)])
def test_role_without_read_on_the_cube_is_reported(tmp_path, cube_read, reported):
    """MD: a role with no Read on the cube gets "the cube does not exist"; the generated role would read it all."""
    gen = demo_with_role(tmp_path, [attr_perm("Region")], cube_read)
    hit = [i for i in gen.report.items if i["feature"] == "role has no read access to this cube in the original"]
    assert bool(hit) == reported
    (r,) = gen.roles
    assert r.get("permission", "read") == ("none" if reported else "read")
    if hit:
        assert hit[0]["status"] == "review" and hit[0]["automation"] == "C"


@needs_demo
def test_role_without_cube_read_is_written_with_model_permission_none(tmp_path):
    import write_tmdl
    gen = demo_with_role(tmp_path, [attr_perm("Region")])
    out = tmp_path / "tmdl"
    write_tmdl.write(gen, str(out), "m")
    assert "modelPermission: none" in (out / "roles" / "R1.tmdl").read_text(encoding="utf-8")
