"""Fix 1 (reference through the degenerate dimension that no fact measure group uses) and Fix 2 (`--role-playing copy`,
unrelated-dimension guard), both found on the public LA Crime cube.

The cases use the synthetic project of tools/synthetic/build_role_copy_demo.py (orders, tags, channel, a calendar played
four times): the fact `Orders` has the roles `Date Ordered` and `Date Shipped`, the bridge `Order Tags` has its own roles
`Orders - Date Ordered` / `Orders - Date Shipped` and reaches `Channel` through the degenerate dimension, which the fact
does not use."""
import filecmp
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
sys.path.insert(0, os.path.join(ROOT, "tools", "synthetic"))
import build_role_copy_demo as demo  # noqa: E402
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402

BRIDGE_ROLES = ("Orders - Date Ordered", "Orders - Date Shipped")
FACT_ROLES = ("Date Ordered", "Date Shipped")


def build(tmp_path, options=None, edit=None, **kw):
    demo.write_project(str(tmp_path), **kw)
    ir = parse_md.parse_project(str(tmp_path))
    if edit:
        edit(ir)
    return gen_tmdl.Generator(ir, options=options or {}).build()


def measure(gen, name):
    return next(m for t in gen.tables.values() for m in t.measures if m.name == name)


def rel(gen, from_table, to_table, col_part=None):
    return [r for r in gen.relationships if r.from_table == from_table and r.to_table == to_table
            and (col_part is None or col_part in r.from_col)]


def items(gen, feature):
    return [i for i in gen.report.items if i["feature"] == feature]


def reaches(gen, start, target):
    """Does a filter on table `start` reach table `target` over the active relationships (one-to-many direction, or
    both directions for a bidirectional relationship)?"""
    edges = {}
    for r in gen.relationships:
        if r.active:
            edges.setdefault(r.to_table, set()).add(r.from_table)
            if r.both:
                edges.setdefault(r.from_table, set()).add(r.to_table)
    seen, todo = {start}, [start]
    while todo:
        for n in edges.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return target in seen


def test_placeholder_row_says_why_the_mapping_layer_refused(tmp_path):
    """The calendar of this project is a Regular dimension, like Date of Wide World Importers: MDX Ytd has no Years
    level there. The report row used to name only the MDX function `.CurrentMember`."""
    def add_ytd(ir):
        next(iter(ir["cubes"].values()) if isinstance(ir["cubes"], dict) else iter(ir["cubes"]))["mdx_script"] += (
            "\nCREATE MEMBER CURRENTCUBE.[Measures].[YTD] AS SUM(YTD([Date Ordered].[Calendar].CurrentMember), "
            "[Measures].[Order Rows]);")
    gen = build(tmp_path, edit=add_ytd)
    (row,) = [i for i in items(gen, "calculated measure") if i["object"] == "[YTD]"]
    assert row["status"] == "placeholder" and "Mapping layer: " in row["detail"], row["detail"]


# ---------------------------------------------------------------- fix 1


def test_reference_dimension_no_fact_group_uses_is_inactive_and_the_bridge_activates_it(tmp_path):
    gen = build(tmp_path)
    (r,) = rel(gen, "Orders", "Channel")
    assert not r.active, "MD ignores Channel in the fact measure group: it must not filter the fact measures"
    tag_rows = measure(gen, "Tag Rows").expr
    assert "USERELATIONSHIP('Orders'[ChannelKey], 'Channel'[ChannelKey" in tag_rows
    for name in ("Amount", "Order Count"):
        assert "USERELATIONSHIP" not in measure(gen, name).expr
    # the relationships the fact group uses stay active
    assert all(x.active for x in rel(gen, "Orders", "Status") + rel(gen, "Orders", "Region"))
    detail = items(gen, "reference dimension via fact dimension")[0]["detail"]
    assert "'Channel'" in detail and "inactive" in detail and "USERELATIONSHIP" in detail


def test_unused_reference_with_an_active_role_between_the_same_tables_is_activated_over_it(tmp_path):
    # USERELATIONSHIP switches the active relationship between the same two tables off inside the measure, so the
    # bridge gets its own role (ChannelKey) although the fact has an active one (AltChannelKey)
    gen = build(tmp_path, alt_channel=True)
    new, alt = sorted(rel(gen, "Orders", "Channel"), key=lambda r: r.active)
    assert not new.active and alt.active and alt.origin == "Channel Alt"
    assert "USERELATIONSHIP('Orders'[ChannelKey], 'Channel'[ChannelKey" in measure(gen, "Tag Rows").expr
    assert "USERELATIONSHIP" not in measure(gen, "Amount").expr
    assert not items(gen, "inactive relationship not activated")
    detail = items(gen, "reference dimension via fact dimension")[0]["detail"]
    assert "activate them with USERELATIONSHIP" in detail


def test_sibling_the_group_itself_uses_blocks_the_activation_and_is_reported(tmp_path):
    gen = build(tmp_path, alt_channel=True)
    new, alt = sorted(rel(gen, "Orders", "Channel"), key=lambda r: r.active)
    bridge = next(g for g in gen.cube["measure_groups"] if g["name"] == "Order Tags")
    gen.mg_rels[bridge["id"]].append(alt)      # the bridge would use both roles of the pair
    assert dict((id(r), st) for r, st in gen.userel_plan(bridge))[id(new)] == "sibling"
    assert gen.mg_userelationships(bridge) == [] or "ChannelKey" not in "".join(gen.mg_userelationships(bridge))
    assert items(gen, "inactive relationship not activated")[0]["status"] == "review"


def test_two_inactive_roles_on_one_pair_activate_only_the_first(tmp_path):
    gen = build(tmp_path)
    bridge = next(g for g in gen.cube["measure_groups"] if g["name"] == "Order Tags")
    first = rel(gen, "Orders", "Channel")[0]
    second = gen_tmdl.Relationship("Orders", "AltChannelKey", "Channel", first.to_col, active=False, origin="Alt")
    gen.relationships.append(second)
    gen.degenerate_inactive.append(second)
    gen.mg_rels[bridge["id"]].append(second)
    states = {id(r): st for r, st in gen.userel_plan(bridge) if r in (first, second)}
    assert states == {id(first): "use", id(second): "pair"}
    gen.mg_userelationships(bridge)
    assert items(gen, "inactive relationship not activated")[0]["status"] == "review"


def test_unused_reference_does_not_depend_on_the_order_of_measure_groups(tmp_path):
    demo.write_project(str(tmp_path))
    ir = parse_md.parse_project(str(tmp_path))
    ir["cubes"][0]["measure_groups"].reverse()
    gen = gen_tmdl.Generator(ir).build()
    assert not rel(gen, "Orders", "Channel")[0].active
    assert "USERELATIONSHIP" in measure(gen, "Tag Rows").expr


# ---------------------------------------------------------------- default mode


def test_default_mode_keeps_one_table_for_the_calendar(tmp_path):
    gen = build(tmp_path)
    names = list(gen.tables)
    assert "Calendar" in names and not any(n in names for n in FACT_ROLES + BRIDGE_ROLES)
    assert not items(gen, "role-playing dimension (copy per role)")
    assert all("REMOVEFILTERS" not in (m.expr or "") for t in gen.tables.values() for m in t.measures)
    # a calendar filter reaches the bridge too: the known difference to MD
    assert reaches(gen, "Calendar", "Order Tags")


# ---------------------------------------------------------------- fix 2: copy mode


def test_copy_mode_gives_every_cube_dimension_its_own_table(tmp_path):
    gen = build(tmp_path, options={"role_playing": "copy"})
    names = list(gen.tables)
    assert "Calendar" not in names
    assert all(n in names for n in FACT_ROLES + BRIDGE_ROLES)
    got = items(gen, "role-playing dimension (copy per role)")
    assert len(got) == 1 and "Date Ordered" in got[0]["detail"] and "Orders - Date Shipped" in got[0]["detail"]
    # database dimensions used once stay as they are
    assert "Status" in names and "Region" in names and "Tag" in names
    # copy mode keeps every relationship active (row-level security does not propagate over an inactive one); the
    # roles no fact group uses are cut off by the guard instead
    assert all(r.active for t in FACT_ROLES + BRIDGE_ROLES for r in rel(gen, "Orders", t))
    assert not gen.degenerate_inactive
    assert not items(gen, "role-playing dimension")   # nothing is left to share


def test_copy_mode_fact_roles_do_not_filter_the_bridge_and_bridge_roles_do_not_filter_the_fact(tmp_path):
    gen = build(tmp_path, options={"role_playing": "copy"})
    tag_rows, amount = measure(gen, "Tag Rows").expr, measure(gen, "Amount").expr
    # the fact roles reach the bridge over the fact table; MD ignores them there
    for t in FACT_ROLES:
        assert reaches(gen, t, "Order Tags")
        assert f"REMOVEFILTERS('{t}')" in tag_rows   # one table per call: the engine refuses several
        assert f"'{t}'" not in amount
    # the roles of the bridge reach the fact (active relationships); MD ignores them there
    for t in BRIDGE_ROLES:
        assert reaches(gen, t, "Orders")
        assert f"REMOVEFILTERS('{t}')" in amount and f"'{t}'" not in tag_rows
    assert "REMOVEFILTERS('Channel')" in amount
    assert "USERELATIONSHIP" not in tag_rows
    assert "REMOVEFILTERS('Channel')" not in tag_rows     # related to the bridge in MD: its filter must stay
    got = items(gen, "unrelated dimensions reaching the table")
    assert sorted(i["object"] for i in got) == ["Order Tags", "Orders"]   # one report item per measure group


def test_remove_filters_on_columns_when_the_unrelated_table_has_tables_behind_it(tmp_path):
    # REMOVEFILTERS(table) would also clear the tables behind it: with a relationship out of the table, its columns
    gen = build(tmp_path, options={"role_playing": "copy"})
    fact = next(g for g in gen.cube["measure_groups"] if g["name"] == "Orders")
    gen.relationships.append(gen_tmdl.Relationship("Orders - Date Ordered", "DateKey", "Region", "RegionKey"))
    calls = gen.mg_remove_calls(fact)
    assert "REMOVEFILTERS('Orders - Date Ordered'[DateKey], 'Orders - Date Ordered'[Year])" in calls
    assert "REMOVEFILTERS('Orders - Date Shipped')" in calls


def test_copy_mode_does_not_change_the_callers_ir(tmp_path):
    demo.write_project(str(tmp_path))
    ir = parse_md.parse_project(str(tmp_path))
    before = sorted(ir["dimensions"]), [d["dimension_id"] for d in ir["cubes"][0]["dimensions"]]
    gen = gen_tmdl.Generator(ir, options={"role_playing": "copy"}).build()
    assert (sorted(ir["dimensions"]), [d["dimension_id"] for d in ir["cubes"][0]["dimensions"]]) == before
    assert len(gen.ir["dimensions"]) > len(ir["dimensions"])


def test_row_filter_behind_an_inactive_relationship_is_reported_in_default_mode_only(tmp_path):
    def secure(ir):
        ir["roles"] = [{"id": "R", "name": "R", "members": []}]
        d = ir["dimensions"]["Channel"]
        d["permissions"] = [{"role": "R", "process": None, "attribute_permissions": [
            {"attribute": "ChannelKey", "allowed_set": "{[Channel].[ChannelKey].&[1]}", "denied_set": None,
             "default_member": None}]}]
    (tmp_path / "d").mkdir()
    (tmp_path / "c").mkdir()
    d = build(tmp_path / "d", edit=secure)
    got = items(d, "row filter on a table behind an inactive relationship")
    assert len(got) == 1 and got[0]["status"] == "review" and got[0]["object"] == "Channel"
    c = build(tmp_path / "c", options={"role_playing": "copy"}, edit=secure)
    assert not items(c, "row filter on a table behind an inactive relationship")
    assert rel(c, "Orders", "Channel")[0].active


def test_copy_mode_blank_guard_uses_the_per_role_tables(tmp_path):
    def strict(ir):
        for g in ir["cubes"][0]["measure_groups"]:
            if g["name"] == "Orders":
                g["ignore_unrelated_dimensions"] = False
    gen = build(tmp_path, options={"role_playing": "copy"}, edit=strict)
    expr = measure(gen, "Amount").expr
    assert "BLANK()" in expr
    for t in BRIDGE_ROLES:
        assert f"ISFILTERED('{t}')" in expr
    for t in FACT_ROLES:
        assert f"ISFILTERED('{t}')" not in expr


def test_copy_mode_changes_nothing_without_roles_to_split(tmp_path):
    # a project whose calendar is used once: the option is a no-op (tables, relationships, measures)
    def single(ir):
        cube = ir["cubes"][0]
        cube["dimensions"] = [d for d in cube["dimensions"] if d["name"] not in ("Date Shipped", "Orders - Date Ordered",
                                                                                  "Orders - Date Shipped")]
        for g in cube["measure_groups"]:
            g["dimensions"] = [d for d in g["dimensions"] if d["cube_dimension"] in {c["id"] for c in cube["dimensions"]}]
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = build(tmp_path / "a", edit=single)
    b = build(tmp_path / "b", options={"role_playing": "copy"}, edit=single)
    assert list(a.tables) == list(b.tables)
    # (the Channel relationship differs by design: active in copy mode, cut off by the guard)
    assert [(r.from_table, r.to_table, r.active) for r in a.relationships if r.to_table != "Channel"] == \
        [(r.from_table, r.to_table, r.active) for r in b.relationships if r.to_table != "Channel"]


def tree(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            out[os.path.relpath(os.path.join(d, f), root)] = open(os.path.join(d, f), "rb").read()
    return out


def convert_cli(proj, out, *extra):
    cli = os.path.join(ROOT, "md2tab", "cli.py")
    r = subprocess.run([sys.executable, cli, "convert", str(proj), "--out", str(out), "--no-validate", "--name", "T"]
                       + list(extra), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return str(out)


def test_cli_switch_default_is_merge_byte_for_byte_and_the_mode_is_recorded(tmp_path):
    import json
    proj = tmp_path / "p"
    proj.mkdir()
    demo.write_project(str(proj))
    out = {n: convert_cli(proj, tmp_path / n, *extra) for n, extra in
           (("default", []), ("merge", ["--role-playing", "merge"]), ("copy", ["--role-playing", "copy"]))}
    a, b = tree(out["default"]), tree(out["merge"])
    assert a.keys() == b.keys() and all(a[k] == b[k] for k in a), "merge is the default mode, whole output"
    tables = os.listdir(os.path.join(out["copy"], "tmdl", "tables"))
    assert "Date Ordered.tmdl" in tables and "Calendar.tmdl" not in tables
    assert "Calendar.tmdl" in os.listdir(os.path.join(out["default"], "tmdl", "tables"))
    rec = lambda n: json.load(open(os.path.join(out[n], "conversion-report.json"), encoding="utf-8")).get("role_playing", "merge")  # noqa: E731
    assert (rec("default"), rec("copy")) == ("merge", "copy")


def test_compare_refuses_a_mode_that_differs_from_the_converted_output(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    demo.write_project(str(proj))
    out = convert_cli(proj, tmp_path / "copy", "--role-playing", "copy")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "compare.py"), str(proj), out, "--md", "x:1",
                        "--md-db", "x", "--tab", "x:2", "--tab-db", "x", "--role-playing", "merge"],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "converted with --role-playing copy" in r.stderr


def test_copied_dimension_id_does_not_collide_with_an_existing_one(tmp_path):
    def clash(ir):
        ir["dimensions"]["Calendar (Date Shipped)"] = dict(ir["dimensions"]["Calendar"], id="Calendar (Date Shipped)")
    gen = build(tmp_path, options={"role_playing": "copy"}, edit=clash)
    ids = [cd["dimension_id"] for cd in gen.cube["dimensions"] if cd["name"] in FACT_ROLES + BRIDGE_ROLES]
    assert len(set(ids)) == 4 and "Calendar (Date Shipped) 2" in ids
