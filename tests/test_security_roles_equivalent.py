"""Equivalent conversion of two role constructs the role inventory (tools/security_roles_inventory.py) found
possible in Tabular: Administer / Process on the database (rows 12) and a dynamic allowed set that looks the user up
in a bridge measure group (row 2).

Only the repo's own scope-demo project and hand-built models with invented names are used."""
import os
import shutil
import sys
from collections import defaultdict

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402
import write_tmdl  # noqa: E402

DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
needs_demo = pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")
NS = 'xmlns="http://schemas.microsoft.com/analysisservices/2003/engine"'


# ---------------------------------------------------------------- row 12: Administer / Process (scope-demo project)

def demo_with_database_permission(tmp_path, db_perm_xml, cube_read=None):
    dst = tmp_path / "demo"
    shutil.copytree(DEMO, dst)
    db = dst / "Retail Planning.database"
    t = db.read_text(encoding="utf-8-sig")
    db.write_text(t.replace("</Database>", f"<DatabasePermissions>{db_perm_xml}</DatabasePermissions></Database>"),
                  encoding="utf-8")
    if cube_read is not None:
        c = dst / "Retail Planning.cube"
        t = c.read_text(encoding="utf-8-sig")
        c.write_text(t.replace("<MeasureGroups>", "<CubePermissions><CubePermission><ID>p</ID><RoleID>r1</RoleID>"
                               f"<Read>{cube_read}</Read></CubePermission></CubePermissions><MeasureGroups>", 1),
                     encoding="utf-8")
    (dst / "R.role").write_text(f'<Role {NS}><ID>r1</ID><Name>R1</Name></Role>', encoding="utf-8")
    ir = parse_md.parse_project(str(dst))
    return gen_tmdl.Generator(ir).build()


def db_perm(**flags):
    return ("<DatabasePermission><ID>d1</ID><RoleID>r1</RoleID>"
            + "".join(f"<{k}>{v}</{k}>" for k, v in flags.items()) + "</DatabasePermission>")


def items(gen, feature):
    return [i for i in gen.report.items if i["area"] == "security" and i["feature"] == feature]


@needs_demo
@pytest.mark.parametrize("flags, cube_read, expected", [
    ({"Administer": "true", "Read": "Allowed"}, None, "administrator"),
    ({"Administer": "true"}, "Allowed", "administrator"),
    ({"Administer": "1"}, None, "administrator"),
    ({"Process": "true", "Read": "Allowed"}, None, "refresh"),            # process without Read on the cube
    ({"Process": "true", "Read": "Allowed"}, "None", "refresh"),
    ({"Process": "true", "Read": "Allowed"}, "Allowed", "readRefresh"),   # process and read the cube
    ({"Process": "false", "Read": "Allowed"}, "Allowed", "read"),
    ({"Administer": "false", "Read": "Allowed"}, "Allowed", "read"),
    ({"Administer": "0", "Process": "0"}, None, "none"),                  # nothing at all: reads nothing
    ({"Read": "Allowed"}, None, "none"),
])
def test_database_permission_becomes_the_matching_model_permission(tmp_path, flags, cube_read, expected):
    gen = demo_with_database_permission(tmp_path, db_perm(**flags), cube_read)
    (r,) = gen.roles
    assert r.get("permission", "read") == expected
    out = tmp_path / "tmdl"
    write_tmdl.write(gen, str(out), "m")
    assert f"modelPermission: {expected}" in (out / "roles" / "R1.tmdl").read_text(encoding="utf-8")


@needs_demo
def test_administer_is_reported_and_needs_no_filter(tmp_path):
    gen = demo_with_database_permission(tmp_path, db_perm(Administer="true"))
    (r,) = gen.roles
    assert not r["filters"] and not r.get("incomplete")
    (item,) = items(gen, "Administer on the database")
    assert item["status"] == "converted" and item["automation"] == "A"
    assert not items(gen, "role has no read access to this cube in the original")


@needs_demo
def test_administer_wins_over_restrictions_of_the_same_role(tmp_path):
    """MD: a database administrator is not restricted by dimension security; Tabular administrators are not either."""
    demo_with_database_permission(tmp_path, db_perm(Administer="true"))
    store = tmp_path / "demo" / "Store.dim"
    t = store.read_text(encoding="utf-8")
    ap = ("<AttributePermission><AttributeID>Region</AttributeID><AllowedSet>{[Store].[Region].&amp;[1]}</AllowedSet>"
          "</AttributePermission>")
    store.write_text(t.replace("</Dimension>", "<DimensionPermissions><DimensionPermission><ID>x</ID><RoleID>r1</RoleID>"
                               f"<Read>Allowed</Read><AttributePermissions>{ap}</AttributePermissions>"
                               "</DimensionPermission></DimensionPermissions></Dimension>"), encoding="utf-8")
    gen = gen_tmdl.Generator(parse_md.parse_project(str(tmp_path / "demo"))).build()
    (r,) = gen.roles
    assert r["permission"] == "administrator" and not r["filters"]


@needs_demo
def test_process_only_role_is_reported_and_still_reads_nothing(tmp_path):
    gen = demo_with_database_permission(tmp_path, db_perm(Process="true", Read="Allowed"))
    (item,) = items(gen, "Process on the database")
    assert item["status"] == "converted" and "refresh" in item["detail"] and "reads no data" in item["detail"]
    (note,) = items(gen, "role has no read access to this cube in the original")
    assert "modelPermission refresh" in note["detail"]


@needs_demo
def test_administer_key_is_only_in_the_ir_when_the_project_has_it(tmp_path):
    """Adding the key to every permission would change the fingerprint of every existing sql-checks.json."""
    plain = demo_with_database_permission(tmp_path, db_perm(Read="Allowed"))
    assert "administer" not in plain.ir["database"]["permissions"][0]
    (tmp_path / "b").mkdir()
    admin = demo_with_database_permission(tmp_path / "b", db_perm(Administer="true"))
    assert admin.ir["database"]["permissions"][0]["administer"] == "true"


# ---------------------------------------------------------------- row 2: dynamic set through a bridge (hand-built model)

PACKT_SET = """NonEmpty (
    Reseller.Reseller.Members,
    (
        StrToMember ("[Users].[User].[" + UserName () + "]"),
        [Measures].[Bridge Reseller Users Count]
    )
)"""
EXPECTED = ("VAR u = USERPRINCIPALNAME() RETURN IF(LEN(u) = 0, FALSE(), "
            "CALCULATE(COUNTROWS('Bridge Reseller Users'), 'Users'[User] = u) > 0)")


def attr(aid, name, usage="Regular"):
    return {"id": aid, "name": name, "usage": usage, "relationships": []}


def md_dim(cd, attr_id, usage="Regular", dim_type="Regular"):
    return {"cube_dimension": cd, "type": dim_type,
            "attributes": [{"attribute": attr_id, "type": "Granularity"}] if attr_id else []}


def count_measure(name="Bridge Reseller Users Count", agg="Count", kind="row", expr=None):
    return {"id": name, "name": name, "aggregate_function": agg, "measure_expression": expr,
            "source": {"binding": {"kind": kind}}}


def build(allowed=PACKT_SET, denied=None, *, measure=None, mg_dims=None, rel=None, att_usage="Key",
          user_type="string", user_key_is_name=True, options=None, extra_measure_groups=(), database=None):
    """A model of its own: dimension Reseller (key Reseller), dimension Users (key User), bridge 'Bridge Reseller Users'."""
    def perm(aps):
        return {"role": "r1", "read": "Allowed", "attribute_permissions": aps, "dimension_permissions": [],
                "cell_permissions": []}
    ap = {"attribute": "Reseller", "allowed_set": allowed, "denied_set": denied, "default_member": None,
          "visual_totals": "1"}
    dims = {
        "Reseller": {"id": "Reseller", "name": "Reseller", "permissions": [perm([ap])], "all_member_name": None,
                     "attributes": [attr("Reseller", "Reseller", att_usage)]},
        "Users": {"id": "Users", "name": "Users", "permissions": [], "all_member_name": None,
                  "attributes": [attr("User", "User", "Key")]},
    }
    cube = {
        "name": "C", "permissions": [perm([])],
        "dimensions": [{"id": "Reseller", "name": "Reseller", "dimension_id": "Reseller"},
                       {"id": "Users", "name": "Users", "dimension_id": "Users"}],
        "measure_groups": [{"id": "G", "name": "Bridge Reseller Users", "measures": [measure or count_measure()],
                            "dimensions": mg_dims or [md_dim("Reseller", "Reseller"), md_dim("Users", "User")]},
                           *extra_measure_groups],
    }
    ir = {"roles": [{"id": "r1", "name": "Dyn", "members": []}], "database": database, "dimensions": dims,
          "cubes": [cube]}
    g = object.__new__(gen_tmdl.Generator)
    g.ir, g.cube, g.opt, g.report = ir, cube, dict(options or {}), gen_tmdl.Report()
    g.cube_dims = {d["id"]: d for d in cube["dimensions"]}
    g.dim_tables, g.dim_attr_cols, g.dim_attr_keycols = {}, defaultdict(dict), defaultdict(dict)
    for did, cname, kname in (("Reseller", "Reseller", "ID_Reseller"),
                              ("Users", "User", "User" if user_key_is_name else "ID_User")):
        t = gen_tmdl.Table(did, "dimension")
        t.add_column(gen_tmdl.Column(cname, user_type if did == "Users" else "string"))
        if kname != cname:
            t.add_column(gen_tmdl.Column(kname, "int64"))
        g.dim_tables[did] = t
        g.dim_attr_cols[did][cname] = cname
        g.dim_attr_keycols[did][cname] = kname
    bt = gen_tmdl.Table("Bridge Reseller Users", "fact")
    g.mg_table = {"G": bt}
    ukey = "User" if user_key_is_name else "ID_User"
    g.relationships = [gen_tmdl.Relationship(bt.name, "ID_Reseller", "Reseller", "ID_Reseller", origin="Reseller"),
                       gen_tmdl.Relationship(bt.name, "ID_User", "Users", ukey, origin="Users")]
    if rel:
        rel(g.relationships)
    g.roles = []
    g.plan_security()
    return g


def role_filter(g):
    (r,) = g.roles
    return r, r["filters"].get("Reseller")


def test_the_packt_pattern_becomes_a_lookup_in_the_bridge():
    g = build()
    r, f = role_filter(g)
    assert f == [EXPECTED] and not r.get("incomplete")
    (item,) = items(g, "dimension data security (dynamic)")
    assert item["status"] == "review" and item["automation"] == "B" and item["suggestion"] == EXPECTED
    assert "returns no rows" in item["detail"] and "'Users'[User]" in item["detail"]
    assert not items(g, "dimension data security")           # not the placeholder item
    assert not items(g, "role not equivalent to the original")


@pytest.mark.parametrize("text", [
    "NonEmpty(Reseller.Reseller.Members,([Measures].[Bridge Reseller Users Count],"
    "StrToMember('[Users].[User].[' + UserName() + ']')))",                                    # swapped, single quotes
    "{ NonEmpty([Reseller].[Reseller].Members, (StrToMember(\"[Users].[User].[\"+USERNAME()+\"]\"),"
    "Measures.[Bridge Reseller Users Count])) }",                                              # braces, case, no spaces
    "nonempty(reseller.reseller.members,(strtomember(\"[users].[user].[\"+username()+\"]\"),"
    "[measures].[bridge reseller users count]))",                                              # lower case
    "/* who may see which reseller */ NonEmpty(Reseller.Reseller.Members, (StrToMember(\"[Users].[User].[\" + "
    "UserName() + \"]\"), [Measures].[Bridge Reseller Users Count])) -- end",                  # comments
    "Exists(Reseller.Reseller.Members, StrToMember(\"[Users].[User].[\" + UserName() + \"]\"), "
    "\"Bridge Reseller Users\")",                                                              # Exists with the group
])
def test_spelling_variants_of_the_pattern(text):
    assert role_filter(build(text))[1] == [EXPECTED]


def test_the_user_function_can_be_chosen():
    g = build(options={"security_user_function": "USERNAME()"})
    assert role_filter(g)[1] == [EXPECTED.replace("USERPRINCIPALNAME()", "USERNAME()")]


def ids(*xs):
    return xs


def edit(i, **kw):
    def f(rels):
        for k, v in kw.items():
            setattr(rels[i], k, v)
    return f


def drop(i):
    return lambda rels: rels.pop(i)


REFUSED = [
    ("denied set next to it", dict(denied="{[Reseller].[Reseller].&[1]}")),
    ("another function", dict(allowed="Filter(Reseller.Reseller.Members, [Reseller].[Reseller].CurrentMember.Name = "
                                      "UserName())")),
    ("union with a static member", dict(allowed=PACKT_SET + " + {[Reseller].[Reseller].&[1]}")),
    ("not the permission's attribute", dict(allowed=PACKT_SET.replace("Reseller.Reseller.Members",
                                                                       "Reseller.[Reseller Type].Members"))),
    ("another dimension than the permission's", dict(allowed=PACKT_SET.replace("Reseller.Reseller", "Users.User"))),
    ("key form of the user member", dict(allowed=PACKT_SET.replace("[Users].[User].[", "[Users].[User].&["))),
    ("user attribute missing", dict(allowed=PACKT_SET.replace("[Users].[User].[", "[Users].[Login].["))),
    ("user dimension missing", dict(allowed=PACKT_SET.replace("[Users].[User].[", "[People].[User].["))),
    ("static text instead of UserName()", dict(allowed=PACKT_SET.replace("UserName ()", "'x'"))),
    ("a calculated or unknown measure", dict(allowed=PACKT_SET.replace("Bridge Reseller Users Count", "Mine"))),
    ("a sum, not a row count", dict(measure=count_measure(agg="Sum", kind="column"))),
    ("a count of a column", dict(measure=count_measure(kind="column"))),
    ("a measure with a measure expression", dict(measure=count_measure(expr="1"))),
    ("Exists with a group that does not exist", dict(allowed="Exists(Reseller.Reseller.Members, StrToMember(\"[Users]"
                                                              ".[User].[\" + UserName() + \"]\"), \"Other\")")),
    ("Exists without a group", dict(allowed="Exists(Reseller.Reseller.Members, StrToMember(\"[Users].[User].[\" + "
                                            "UserName() + \"]\"))")),
    ("permission not on the key attribute", dict(att_usage="Regular")),
    ("user column is not text", dict(user_type="int64")),
    ("bridge not related to the users", dict(rel=drop(1))),
    ("bridge not related to the target", dict(rel=drop(0))),
    ("relationship inactive", dict(rel=edit(0, active=False))),
    ("relationship filters both ways", dict(rel=edit(1, both=True))),
    ("relationship many to many", dict(rel=edit(0, many_to_many=True))),
    ("bridge has a third dimension", dict(mg_dims=[md_dim("Reseller", "Reseller"), md_dim("Users", "User"),
                                                   md_dim("Date", "Date")])),
    ("relationship on another column", dict(rel=edit(0, to_col="Other"))),
    ("relationship of another role", dict(rel=edit(0, origin="Other"))),
    ("bridge relates the users as a reference", dict(mg_dims=[md_dim("Reseller", "Reseller"),
                                                              md_dim("Users", "User", dim_type="Reference")])),
    ("bridge grain is not the key attribute", dict(mg_dims=[md_dim("Reseller", "Other"), md_dim("Users", "User")])),
    ("bridge does not use the user dimension", dict(mg_dims=[md_dim("Reseller", "Reseller")])),
]


@pytest.mark.parametrize("why, kw", REFUSED, ids=[w for w, _ in REFUSED])
def test_anything_not_recognised_keeps_the_placeholder(why, kw):
    """No filter that lets more through than the original: the table is closed and the role is marked not equivalent."""
    g = build(**kw)
    r, f = role_filter(g)
    assert f == ["FALSE()"], why
    assert r["incomplete"]
    assert not items(g, "dimension data security (dynamic)")
    assert [i["status"] for i in items(g, "dimension data security")] == ["placeholder"]


def test_a_measure_name_shared_by_two_groups_is_refused():
    other = {"id": "H", "name": "Other group", "measures": [count_measure()], "dimensions": []}
    assert role_filter(build(extra_measure_groups=[other]))[1] == ["FALSE()"]


def test_exists_does_not_need_the_measure_to_be_a_plain_count():
    """Exists asks for fact rows, not for a value, so the measures of the group do not matter."""
    t = ("Exists(Reseller.Reseller.Members, StrToMember(\"[Users].[User].[\" + UserName() + \"]\"), "
         "\"Bridge Reseller Users\")")
    assert role_filter(build(t, measure=count_measure(agg="Sum", kind="column")))[1] == [EXPECTED]


def test_static_sets_are_not_touched_by_the_dynamic_path():
    g = build("{[Reseller].[Reseller].&[1]}")
    r, f = role_filter(g)
    assert f == ["'Reseller'[ID_Reseller] IN {1}"]
    assert not items(g, "dimension data security (dynamic)")


GUARDED = ("VAR u = USERPRINCIPALNAME() RETURN IF(LEN(u) = 0, FALSE(), IF(COUNTROWS(FILTER(ALL('Users'), "
           "'Users'[User] = u)) = 1, CALCULATE(COUNTROWS('Bridge Reseller Users'), "
           "'Users'[User] = u) > 0, FALSE()))")


def test_name_equal_to_key_gets_the_plain_lookup_without_the_uniqueness_guard():
    f = role_filter(build(user_key_is_name=True))[1]
    assert f == [EXPECTED] and "FILTER(ALL(" not in f[0]


def test_a_user_key_that_differs_from_the_name_finds_the_user_by_name_and_filters_the_bridge_by_key():
    """Packt: Users has key ID_User and name UserName. The role is converted, not left on FALSE()."""
    g = build(user_key_is_name=False)
    r, f = role_filter(g)
    assert f == [GUARDED] and not r.get("incomplete")
    (item,) = items(g, "dimension data security (dynamic)")
    assert item["status"] == "review" and item["automation"] == "B" and item["suggestion"] == GUARDED
    assert "key column other than its name column" in item["detail"]
    assert "lowest key" in item["detail"] and "nothing through" in item["detail"]
    assert not items(g, "dimension data security")
    assert not items(g, "role not equivalent to the original")
    # the bridge is related to the key column (ID_User), the filter names the name column
    assert any(x.to_table == "Users" and x.to_col == "ID_User" for x in g.relationships)


@pytest.mark.parametrize("key_is_name", [True, False])
def test_an_empty_user_name_and_a_case_sensitive_collation(key_is_name):
    for f in (role_filter(build(user_key_is_name=key_is_name))[1][0],):
        assert f.startswith("VAR u = USERPRINCIPALNAME() RETURN IF(LEN(u) = 0, FALSE(),")
    g = build(user_key_is_name=key_is_name, database={"collation": "Latin1_General_CS_AS", "permissions": []})
    assert role_filter(g)[1] == ["FALSE()"] and g.roles[0]["incomplete"]
    g = build(user_key_is_name=key_is_name, database={"collation": "Latin1_General_CI_AS", "permissions": []})
    assert role_filter(g)[1] != ["FALSE()"]


def test_exists_spelling_also_gets_the_guarded_filter_when_the_key_differs():
    t = ("Exists(Reseller.Reseller.Members, StrToMember(\"[Users].[User].[\" + UserName() + \"]\"), "
         "\"Bridge Reseller Users\")")
    assert role_filter(build(t, user_key_is_name=False))[1] == [GUARDED]


def test_the_guarded_filter_follows_the_user_function_option():
    f = role_filter(build(user_key_is_name=False, options={"security_user_function": "USERNAME()"}))[1]
    assert f == [GUARDED.replace("USERPRINCIPALNAME()", "USERNAME()")]


def test_a_user_key_that_differs_from_the_name_is_still_refused_when_the_relationship_is_not_on_the_key():
    """The bridge must filter through the key column; a relationship on the name column is not the same user."""
    def to_name(rels):
        rels[1] = gen_tmdl.Relationship("Bridge Reseller Users", "ID_User", "Users", "User", origin="Users")
    assert role_filter(build(user_key_is_name=False, rel=to_name))[1] == ["FALSE()"]


def test_a_user_name_column_that_is_not_text_is_still_refused_when_the_key_differs():
    assert role_filter(build(user_key_is_name=False, user_type="int64"))[1] == ["FALSE()"]


# ---- what the filter means, on synthetic data (reference model of MD and of the generated DAX) -----------------------
def md_visible(users, bridge, me):
    """MD: the name resolves to ONE member (measured: the first, lowest key); the resellers it has a bridge row for."""
    keys = sorted(k for k, n in users.items() if n.lower() == me.lower())
    return {r for r, k in bridge if keys and k == keys[0]}


def dax_visible(users, bridge, me, guarded):
    """The generated filter: Users filtered by name, the bridge through the key relationship; the guarded form needs
    exactly one user with that name."""
    keys = {k for k, n in users.items() if n.lower() == me.lower()}
    if guarded and len(keys) != 1:
        return set()
    return {r for r, k in bridge if k in keys}


BRIDGE = [(1, 1), (2, 1), (3, 2), (4, 2), (5, 2), (2, 2), (6, 3)]


@pytest.mark.parametrize("users, me, guarded, same", [
    ({1: "a", 2: "b", 3: "c"}, "b", True, True),                  # name != key, unique names: same as MD
    ({1: "a", 2: "b", 3: "c"}, "B", True, True),                  # case-insensitive like both engines
    ({1: "a", 2: "b", 3: "c"}, "zz", True, True),                 # unknown user: nothing on both sides
    ({1: "a", 2: "a", 3: "c"}, "a", True, False),                 # duplicate names: MD picks one, the filter shows nothing
    ({1: "a", 2: "a", 3: "c"}, "c", True, True),                  # a duplicate elsewhere does not matter
])
def test_reference_model_unique_names_match_md_and_duplicates_never_show_more(users, me, guarded, same):
    md, dax = md_visible(users, BRIDGE, me), dax_visible(users, BRIDGE, me, guarded)
    assert dax <= md                                              # never more than the original
    assert (dax == md) is same


def test_reference_model_the_unguarded_name_comparison_would_show_more_with_duplicate_names():
    users = {1: "a", 2: "a"}
    assert dax_visible(users, BRIDGE, "a", guarded=False) > md_visible(users, BRIDGE, "a")


@needs_demo
@pytest.mark.parametrize("where", ["cube", "dimension"])
def test_process_on_a_cube_or_dimension_permission_is_reported(where):
    g = build()
    g.ir["database"] = None
    target = g.cube["permissions"][0] if where == "cube" else g.ir["dimensions"]["Users"]
    if where == "dimension":
        target["permissions"] = [{"role": "r1", "read": "Allowed", "attribute_permissions": [],
                                  "dimension_permissions": [], "cell_permissions": []}]
    target = target if where == "cube" else target["permissions"][0]
    target["process"] = "true"
    g.roles = []
    g.report = gen_tmdl.Report()
    g.plan_security()
    (item,) = items(g, f"Process on a {where} permission")
    assert item["status"] == "manual" and item["automation"] == "C"
