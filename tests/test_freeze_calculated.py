"""A FREEZE of a calculated measure whose source is assigned later (measured: docs/freeze-outside-scope.md, cf-*).

MD keeps the value the formula had before the assignment (81 432), the converted formula shows the new one (14), so
`stale_readers` refuses the calculated measure.
"""
import copy
import os
import sys

import pytest

from test_freeze_outside_scope import PLAIN, PV, ROOT, SPEC, STORE

sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gen_tmdl  # noqa: E402
import mdx_map  # noqa: E402
import parse_md  # noqa: E402

Q, S, D = "[Measures].[Quantity]", "[Measures].[Sales Amount]", "[Measures].[Dbl]"
DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
HELD = "a FREEZE pins it before [Quantity], which it reads, is assigned"


def member(name, expression):
    return f"CREATE MEMBER CURRENTCUBE.[Measures].[{name}] AS {expression};\n"


def assign(target, value="7"):
    return f"SCOPE({target});\n    THIS = {value};\nEND SCOPE;\n"


def scope_freeze(target=D):
    return f"SCOPE({target});\n    FREEZE(THIS);\nEND SCOPE;\n"


DBL = member("Dbl", f"{Q} * 2")
FOUR = member("Four", f"{D} * 2")
CALCULATED = ("Dbl", "Four", "Other")


def run(script, spec=PLAIN):
    spec = copy.deepcopy(spec)
    for n in CALCULATED:
        spec["measures"][n] = {"name": n, "aggregate": None}
    res = mdx_map.map_script(spec, "CALCULATE;\n" + script)
    mdx_map.script_dependencies(spec, res)
    steps = next((r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps"), {})
    members = {r["object"][len("[Measures].["):-1]: r for r in res if r["kind"] == "calculated member"}
    return members, steps


@pytest.mark.parametrize("script", [
    DBL + f"FREEZE({D});\n" + assign(Q),
    DBL + scope_freeze() + assign(Q),
    DBL + f"FREEZE(({D}, {STORE}.[All]));\n" + assign(Q),
    DBL + f"FREEZE(({D}, {STORE}.&[1]));\n" + assign(Q),
    DBL + f"FREEZE({D});\n" + assign(f"{Q}, {STORE}.&[-1]", "NULL"),
    DBL + f"FREEZE({D});\n" + f"{Q} = 7;\n",                     # assigned without a SCOPE
    DBL + f"FREEZE({D});\n" + assign(Q, 'StrToValue("1")'),      # assigned by a statement that does not convert
])
def test_freeze_before_the_source_is_assigned_refuses_the_calculated_measure(script):
    members, _ = run(script)
    r = members["Dbl"]
    assert (r["class"], r["status"], r["dax"]) == ("C", "manual", None)
    assert HELD in r["reason"]


@pytest.mark.parametrize("freeze", [f"FREEZE([Measures].[Four]);\n", scope_freeze("[Measures].[Four]")])
def test_transitive_source_refuses_only_the_frozen_measure(freeze):
    members, steps = run(DBL + FOUR + freeze + assign(Q))
    assert (members["Four"]["class"], members["Four"]["stale_freeze"].split(",")[0]) == \
        ("C", "a FREEZE pins it before [Quantity]")
    assert members["Dbl"]["class"] != "C" and "Quantity" in steps


def test_readers_of_the_refused_measure_are_refused():
    members, steps = run(DBL + FOUR + f"FREEZE({D});\n" + assign(Q) + assign(S, D))
    assert members["Dbl"].get("stale_freeze")
    assert (members["Four"]["class"], members["Four"]["status"]) == ("C", "blocked")
    assert "[Dbl]" in members["Four"]["reason"]
    assert "Sales Amount" not in steps and "Quantity" in steps     # the step that reads [Dbl]


@pytest.mark.parametrize("script", [
    DBL + f"FREEZE({D});\n",                                       # the source is not assigned
    DBL + f"FREEZE({D});\n" + assign(S, "0"),                      # something else is
    DBL + assign(Q) + f"FREEZE({D});\n",                           # assigned before the FREEZE
    DBL + assign(Q) + scope_freeze(),
    DBL + member("Other", f"{S} * 2") + "FREEZE([Measures].[Other]);\n" + assign(Q),
    DBL + "FREEZE([Measures].[Cost Amount]);\n" + assign(Q),
    DBL + f"FREEZE({D});\n" + f'FORMAT_STRING({Q}) = "#";\n',     # a cell property changes no value
    DBL + FOUR + "FREEZE([Measures].[Four]);\n",
])
def test_no_needless_refusal(script):
    members, _ = run(script)
    assert not any(r.get("stale_freeze") for r in members.values())
    assert members["Dbl"]["class"] != "C" and members["Dbl"]["dax"]


def test_utility_members_count_unless_the_freeze_names_the_default_member():
    pv2 = "[Period View].[Period View].&[2]"
    later = assign(f"{Q}, {pv2}", "[Period View].[Period View].&[1] * 2")
    members, _ = run(DBL + f"FREEZE(({D}, {PV}));\n" + later, SPEC)
    assert not members["Dbl"].get("stale_freeze")
    members, _ = run(DBL + f"FREEZE({D});\n" + later, SPEC)        # pins the other members of [Period View] too
    assert members["Dbl"].get("stale_freeze")


@pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")
@pytest.mark.parametrize("freeze", [True, False])
def test_the_model_gets_a_placeholder_and_the_report_names_it(freeze):
    ir = parse_md.parse_project(DEMO)
    cube = ir["cubes"][0]
    cube["mdx_script"] = "CALCULATE;\n" + DBL + FOUR + (f"FREEZE({D});\n" if freeze else "") + assign(Q)
    gen = gen_tmdl.Generator(ir).build()
    ms = {m.name: m for t in gen.tables.values() for m in t.measures}
    dbl, four = ms["Dbl"], ms["Four"]
    rows = [i for i in gen.report.items if i["object"] == "[Dbl]" and i["status"] != "superseded"]
    if not freeze:
        assert dbl.expr != "BLANK()" and dbl.annotations["MD2TAB_Status"] != "placeholder"
        return
    assert (dbl.expr, dbl.annotations["MD2TAB_Status"]) == ("BLANK()", "placeholder")
    assert HELD in dbl.annotations["MD2TAB_HandOff"]
    assert four.annotations["MD2TAB_Status"] == "blocked" and four.annotations["MD2TAB_BlockedBy"] == "Dbl"
    assert [(i["feature"], i["status"]) for i in rows] == [("calculated measure", "placeholder")]
    assert HELD in rows[0]["detail"]


# ---- findings of the independent review, through the Generator

A1 = f"{D}, {STORE}.&[1]"
UNREADABLE = f"Filter({STORE}.[Store].Members, {S} > 5)"
FREEZE_D = f"FREEZE({D});\n"
FOUR_F = "[Measures].[Four]"
demo = pytest.mark.skipif(not os.path.isdir(DEMO), reason="scope-demo sample missing")


def build(script):
    ir = parse_md.parse_project(DEMO)
    ir["cubes"][0]["mdx_script"] = "CALCULATE;\n" + script
    gen = gen_tmdl.Generator(ir).build()
    return gen, {m.name: m for t in gen.tables.values() for m in t.measures}


def live(gen, obj):
    return [i for i in gen.report.items if i["object"] == obj and i["status"] != "superseded"]


@demo
@pytest.mark.parametrize("name, script", [
    ("Dbl", DBL + assign(A1, "5") + FREEZE_D + assign(Q)),
    ("Dbl", DBL + FREEZE_D + assign(A1, "5") + assign(Q)),        # its own assignment after the FREEZE
    ("Four", DBL + FOUR + assign(f"{FOUR_F}, {STORE}.&[1]", "5") + f"FREEZE({FOUR_F});\n" + assign(Q)),
])
def test_a_frozen_calculated_measure_with_its_own_assignment_is_a_placeholder(name, script):
    gen, ms = build(script)
    assert (ms[name].expr, ms[name].annotations["MD2TAB_Status"]) == ("BLANK()", "placeholder")
    assert HELD in ms[name].annotations["MD2TAB_HandOff"]
    details = [i["detail"] for i in live(gen, f"[{name}]") if i["feature"] == "SCOPE assignments"]
    assert details and all("BLANK() placeholder" in d and "stored aggregation" not in d for d in details)


@demo
@pytest.mark.parametrize("script", [
    DBL + f"SCOPE({D});\nSCOPE({UNREADABLE});\nFREEZE(THIS);\nEND SCOPE;\nEND SCOPE;\n" + assign(Q),
    DBL + f"SCOPE({D}, {UNREADABLE});\n    FREEZE(THIS);\nEND SCOPE;\n" + assign(Q),
    DBL + FREEZE_D + f"({STORE}.&[1]) = 7;\n",                    # names no measure
    DBL + FREEZE_D + f"{STORE}.&[1] = 7;\n",
    DBL + FREEZE_D + "([Measures].Members) = 7;\n",
    DBL + FREEZE_D + f"CREATE CELL CALCULATION CURRENTCUBE.[cc] FOR '({Q})' AS '7';\n",
])
def test_lost_pins_and_unnamed_targets_are_refused(script):
    _, ms = build(script)
    assert (ms["Dbl"].expr, ms["Dbl"].annotations["MD2TAB_Status"]) == ("BLANK()", "placeholder")


@demo
@pytest.mark.parametrize("statement", [
    f"VISIBLE({Q}) = 0;\n", f'CAPTION({Q}) = "x";\n', f"CREATE ACTION CURRENTCUBE.[a] FOR CELLS AS '{Q}';\n",
    f'FORMAT_STRING({Q}) = "#";\n',
])
def test_statements_that_change_no_value_refuse_nothing(statement):
    _, ms = build(DBL + FREEZE_D + statement)
    assert ms["Dbl"].expr != "BLANK()"


@demo
def test_a_format_string_is_no_assignment_for_a_frozen_stored_measure():
    script = f"SCOPE({S});\n    THIS = {Q};\nEND SCOPE;\nFREEZE({S});\n" + f'FORMAT_STRING({Q}) = "#";\n'
    _, ms = build(script)
    assert ms["Sales Amount"].expr == "[Quantity]"


@demo
@pytest.mark.parametrize("freeze", [True, False])
def test_a_named_set_ordered_by_a_refused_measure_is_blocked(freeze):
    top = f"CREATE SET CURRENTCUBE.[Top] AS TopCount({STORE}.[Store].Members, 2, {D});\n"
    gen, _ = build(DBL + top + (FREEZE_D if freeze else "") + assign(Q))
    table = next(c for c in gen.calc_tables if c.name == "Top")
    rows = [(i["feature"], i["status"]) for i in live(gen, "Top")]
    if freeze:
        assert table.annotations["MD2TAB_BlockedBy"] == "Dbl" and rows == [("dependency", "blocked")]
    else:
        assert "MD2TAB_Status" not in table.annotations and ("dependency", "blocked") not in rows


# ---- a later time calculation on another member of the utility dimension (second review round)

PV2 = "[Period View].[Period View].&[2]"
PV1X2 = "[Period View].[Period View].&[1] * 2"
STORED = (f"SCOPE({S}, {STORE}.&[-1]);\n    THIS = {Q};\nEND SCOPE;\nFREEZE(({S}, {STORE}.[All], {PV}));\n"
          + assign(f"{S}, {STORE}.&[2]", "NULL"))
LATER = {
    "scope": assign(PV2, PV1X2),
    "loose tuple": f"({PV2}) = {PV1X2};\n",
    "loose path": f"{PV2} = {PV1X2};\n",
    "loose with measure": f"({Q}, {PV2}) = {PV1X2};\n",
}


@pytest.mark.parametrize("later", LATER)
def test_another_utility_member_does_not_refuse_a_frozen_stored_measure(later):
    _, steps = run(STORED + LATER[later], SPEC)
    assert "Sales Amount" in steps


@pytest.mark.parametrize("later", LATER)
def test_another_utility_member_does_not_refuse_a_frozen_calculated_measure(later):
    members, _ = run(DBL + f"FREEZE(({D}, {PV}));\n" + LATER[later], SPEC)
    assert not members["Dbl"].get("stale_freeze")


@pytest.mark.parametrize("later", [f"({PV}) = 7;\n", f"({Q}, {PV}) = 7;\n", f"{PV} = 7;\n"])
def test_a_loose_assignment_on_the_default_member_still_refuses(later):
    members, _ = run(DBL + f"FREEZE(({D}, {PV}));\n" + later, SPEC)
    assert members["Dbl"].get("stale_freeze")
