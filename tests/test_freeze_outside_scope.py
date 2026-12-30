"""FREEZE outside a SCOPE pins cells against the later assignments, like a FREEZE inside one.

Measured on both engines with tools/freeze_probe.py (2026-12-21, synthetic scope-demo cube): before the fix the
converter ignored such a FREEZE and the Tabular grand total of Quantity was 36964 where MD keeps the frozen 40716.
"""
import copy
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import mdx_map  # noqa: E402

with open(os.path.join(HERE, "fixtures", "scope-demo-spec.json"), encoding="utf-8") as f:
    SPEC = json.load(f)

NULL_Q = "SCOPE([Measures].[Quantity], [Store].[Store].&[-1]);\n    THIS = NULL;\nEND SCOPE;\n"
# the fixture has the time utility dimension [Period View]: a FREEZE must name its default member (SC20)
PV = "[Period View].[Period View].&[1]"
FREEZE_Q = f"FREEZE(([Measures].[Quantity], [Store].[Store].[All], {PV}));\n"


def run(script, spec=SPEC):
    res = mdx_map.map_script(spec, "CALCULATE;\n" + script)
    plan = next((r["plan"] for r in res if r["kind"] == "SCOPE steps"), {"steps": {}})
    return {r.get("index"): r for r in res}, plan["steps"]


def test_freeze_before_an_assignment_pins_the_totals():
    res, steps = run(FREEZE_Q + NULL_Q)
    fz = res[1]
    assert (fz["kind"], fz["class"], fz["status"]) == ("FREEZE", "B", "pattern")
    assert fz["target"] == "measure steps (Quantity)" and fz["pinned"] == ["Quantity"]
    dax = steps["Quantity"]["steps"][-1]["dax"]
    # the frozen cells (store attribute not current) return the stored value before the assignment
    assert dax.startswith("IF(") and "[Quantity Base]" in dax.split("\n")[1]
    assert "'Store'[Store]" in dax.split("\n")[0]


def test_freeze_after_the_assignments_changes_nothing():
    res, steps = run(NULL_Q + FREEZE_Q)
    assert (res[4]["class"], res[4]["status"]) == ("C", "manual")
    # the assignment alone, no frozen branch
    assert steps["Quantity"]["steps"][-1]["dax"] == "CALCULATE([Quantity Base], KEEPFILTERS(NOT 'Store'[StoreKey] IN {-1}))"


def test_freeze_between_two_assignments_pins_the_first_step():
    res, steps = run(NULL_Q + FREEZE_Q + NULL_Q.replace("&[-1]", "&[1]"))
    assert (res[4]["class"], res[4]["status"]) == ("B", "pattern")
    chain = steps["Quantity"]["steps"]
    assert [s["name"] for s in chain] == ["Quantity Step 1", "Quantity"]
    assert "[Quantity Step 1]" in chain[-1]["dax"].split("\n")[1]


def test_freeze_of_every_measure_is_refused_with_the_measures_it_may_pin():
    res, steps = run("FREEZE([Store].[Store].[All]);\n" + NULL_Q)
    assert (res[1]["class"], res[1]["status"]) == ("C", "manual")
    assert "FREEZE on every measure" in res[1]["reason"]
    assert "Quantity" not in steps


def test_freeze_of_a_whole_measure_is_refused():
    """MD keeps the totals but the later assignment still nulls the store cell (measured): not reproduced."""
    res, steps = run("FREEZE([Measures].[Quantity]);\n" + NULL_Q)
    assert (res[1]["class"], res[1]["status"]) == ("C", "manual")
    assert "Quantity" not in steps


def test_freeze_of_another_measure_leaves_the_assignment_converted():
    res, steps = run(f"FREEZE(([Measures].[Cost Amount], [Store].[Store].[All], {PV}));\n" + NULL_Q)
    assert (res[1]["class"], res[1]["status"]) == ("C", "manual")
    assert "Quantity" in steps


def test_freeze_this_pins_the_subcube_of_its_scope():
    res, steps = run(f"SCOPE([Measures].[Quantity], [Store].[Store].[All], {PV});\n    FREEZE(THIS);\nEND SCOPE;\n"
                     + NULL_Q)
    assert (res[1]["class"], res[1]["status"]) == ("B", "pattern")
    assert res[1]["target"] == "measure steps / calculation items (Quantity)"
    assert "[Quantity Base]" in steps["Quantity"]["steps"][-1]["dax"].split("\n")[1]


def test_freeze_outside_scope_on_every_utility_member_is_refused():
    res, steps = run("FREEZE(([Measures].[Quantity], [Store].[Store].[All]));\n" + NULL_Q)
    assert (res[1]["class"], res[1]["status"]) == ("C", "manual")
    assert "every member of [Period View]" in res[1]["reason"]
    assert "Quantity" not in steps


@pytest.mark.parametrize("script", ["FREEZE(THIS);\n" + NULL_Q, "FREEZE [Measures].[Quantity];\n" + NULL_Q])
def test_unreadable_freeze_outside_scope_refuses_the_measure(script):
    res, steps = run(script)
    assert (res[1]["class"], res[1]["status"]) == ("C", "manual")
    assert "Quantity" not in steps


@pytest.mark.parametrize("script", [
    # frozen cells that the assignment writes directly (store -1) or aggregates other than from below [All]
    f"FREEZE(([Measures].[Quantity], [Store].[Store].&[-1], {PV}));\n" + NULL_Q,
    f"FREEZE(([Measures].[Quantity], [Store].[Store].[Store].Members, {PV}));\n" + NULL_Q,
    f"FREEZE(([Measures].[Quantity], [Store].[Store].&[1], {PV}));\n"
    "SCOPE([Measures].[Quantity], [Store].[Store].[Store].Members);\n    THIS = [Measures].CurrentMember * 2;\nEND SCOPE;\n",
    f"SCOPE([Measures].[Quantity], [Store].[Store].&[-1], {PV});\n    FREEZE(THIS);\nEND SCOPE;\n" + NULL_Q,
    # [All] of a higher attribute: its members contain the store cells in MD (review round 2)
    f"FREEZE(([Measures].[Quantity], [Store].[Region].[All], {PV}));\n"
    "SCOPE([Measures].[Quantity], [Store].[Region].&[1]);\n    THIS = [Measures].CurrentMember * 2;\nEND SCOPE;\n",
    # THIS = NULL on Descendants() must not skip the FREEZE
    FREEZE_Q + "SCOPE([Measures].[Quantity], Descendants([Store].[Geography].[Region].&[1]));\n    THIS = NULL;\n"
    "END SCOPE;\n",
    # a set with the frozen All member and a store: the assignment writes the frozen cell
    FREEZE_Q + "SCOPE([Measures].[Quantity], {[Store].[Store].[All], [Store].[Store].&[1]});\n"
    "    THIS = [Measures].CurrentMember * 2;\nEND SCOPE;\n",
    # a whole measure: MD keeps the totals, the assignment still empties store -1 (measured)
    f"FREEZE(([Measures].[Quantity], {PV}));\n" + NULL_Q,
])
def test_freeze_of_cells_a_later_assignment_writes_is_refused(script):
    res, steps = run(script)
    assert "Quantity" not in steps
    assert all(r["class"] == "C" for i, r in res.items() if r["kind"] in ("FREEZE", "SCOPE"))


def test_unreadable_trailing_freeze_leaves_earlier_assignments_converted():
    res, steps = run(NULL_Q + "FREEZE THIS;\n")
    assert "Quantity" in steps
    fz = next(r for r in res.values() if r["kind"] == "FREEZE")
    assert fz["class"] == "C" and "nothing else is affected" in fz["reason"]


def test_freeze_with_no_later_assignment_says_so():
    res, steps = run(NULL_Q + FREEZE_Q)
    assert "no later converted assignment" in res[4]["reason"]


@pytest.mark.parametrize("head", [
    "{[Store].[Store].[All], [Store].[Store].[Store].Members}",
    "{[Store].[Store].[Store].Members, [Store].[Store].[All]}",
    "{[Store].[Store].&[1], [Store].[Store].[All]}",
    "{[Store].[Store].[All], [Store].[Store].&[1]}",
    "{[Store].[Geography].[All], Descendants([Store].[Geography].[Region].&[1])}",
])
def test_scope_mixing_the_all_member_with_members_of_its_attribute_is_refused(head):
    """No FREEZE needed: the All member is written directly, a set without it would aggregate (review round 3)."""
    res, steps = run(f"SCOPE([Measures].[Quantity], {head});\n    THIS = 5;\nEND SCOPE;\n")
    assert res[1]["class"] == "C" and "Quantity" not in steps


def test_freeze_of_the_year_all_member_is_refused():
    res, steps = run(f"FREEZE(([Measures].[Quantity], [Date].[Year].[All], {PV}));\n"
                     "SCOPE([Measures].[Quantity], [Date].[Year].&[2024]);\n    THIS = [Measures].CurrentMember * 2;\nEND SCOPE;\n")
    assert "Quantity" not in steps


# ---- a FREEZE before a whole-measure replacement has no effect (measured shapes, docs/freeze-outside-scope.md)

Q = "[Measures].[Quantity]"
STORE = "[Store].[Store]"
S = "[Measures].[Sales Amount]"


def whole(value="7", measure=Q, inside=""):
    return f"SCOPE({measure});\n{inside}    THIS = {value};\nEND SCOPE;\n"


# measured without a confirmed utility dimension only: the fixture with [Period View] left an ordinary dimension
PLAIN = copy.deepcopy(SPEC)
del PLAIN["utility"]
for _d in PLAIN["dimensions"].values():
    for _a in _d["attributes"].values():
        _a.pop("utility", None)


def plain(script):
    return run(script, PLAIN)


PART = f"SCOPE({Q}, {STORE}.&[1]);\n    THIS = 5;\nEND SCOPE;\n"
OWN = f"SCOPE({Q}, {STORE}.&[1]);\n    FREEZE(THIS);\nEND SCOPE;\n"
SHAPES = {
    "whole": f"FREEZE({Q});\n",
    "all": f"FREEZE(({Q}, {STORE}.[All]));\n",
    "member": f"FREEZE(({Q}, {STORE}.&[1]));\n",
    "every": f"FREEZE({STORE}.[All]);\n",
    "scope": OWN,
}


def idle(script, value="7"):
    res, steps = plain(script)
    assert "Quantity" in steps, [r.get("reason") for r in res.values()]
    assert steps["Quantity"]["steps"][-1]["dax"] == ("BLANK()" if value == "NULL" else value)
    rows = [r for r in res.values() if r.get("no_effect")]
    assert [r["no_effect"] for r in rows] == [["Quantity"]]
    assert "FREEZE has no effect" in " ".join(rows[0]["notes"])
    return rows[0]


@pytest.mark.parametrize("value", ["7", "0", "NULL"])
@pytest.mark.parametrize("freeze", SHAPES)
def test_freeze_before_a_whole_replacement_has_no_effect(freeze, value):
    r = idle(SHAPES[freeze] + whole(value), value)
    assert (r["class"], r["status"], r["target"]) == ("B", "dropped", "none")


def test_freeze_this_inside_the_replacing_scope_has_no_effect():
    r = idle(whole(inside="    FREEZE(THIS);\n"))
    assert (r["class"], r["status"]) == ("B", "pattern")


def test_earlier_assignments_do_not_matter_to_a_frozen_whole_measure():
    idle(PART + SHAPES["whole"] + whole())


@pytest.mark.parametrize("script", [SHAPES[f] + whole() for f in SHAPES] + [whole(inside="    FREEZE(THIS);\n")])
def test_no_freeze_is_dropped_with_a_confirmed_utility_dimension(script):
    """not measured again since the calculation items show the constant (probe variants pv-*)"""
    res, _ = run(script)
    assert not any(r.get("no_effect") for r in res.values())


def test_freeze_of_every_measure_before_two_replacements_has_no_effect():
    res, steps = plain(SHAPES["every"] + whole() + whole("0", S))
    assert steps["Quantity"]["steps"][-1]["dax"] == "7" and steps["Sales Amount"]["steps"][-1]["dax"] == "0"
    assert res[1]["no_effect"] == ["Quantity", "Sales Amount"]


@pytest.mark.parametrize("script", [
    # not a constant
    SHAPES["whole"] + whole("[Measures].[Sales Amount] * 0 + 3"),
    SHAPES["all"] + whole("[Measures].CurrentMember * 2"),
    # something assigns the measure after the replacement
    SHAPES["whole"] + whole() + PART,
    SHAPES["all"] + whole() + PART,
    SHAPES["whole"] + PART + whole(),
    # earlier assignments are measured only with the FREEZE of the whole measure
    PART + SHAPES["all"] + whole(),
    PART + SHAPES["member"] + whole(),
    PART + SHAPES["every"] + whole(),
    PART + OWN + whole(),
    # two FREEZEs
    SHAPES["whole"] + SHAPES["all"] + whole(),
    SHAPES["every"] + SHAPES["every"] + whole(),
    # shapes never measured
    f"FREEZE(({Q}, [Store].[Region].[All]));\n" + whole(),
    f"FREEZE(({Q}, [Store].[Region].&[1]));\n" + whole(),
    f"FREEZE(({Q}, [Store].[Geography].[All]));\n" + whole(),
    f"FREEZE(({Q}, {STORE}.[Store].Members));\n" + whole(),
    f"FREEZE(({Q}, {{{STORE}.&[1], {STORE}.&[2]}}));\n" + whole(),
    f"FREEZE(({Q}, {STORE}.&[1], [Product].[Product].&[1]));\n" + whole(),
    f"FREEZE(({Q}, [Version].[Version].&[1]));\n" + whole(),
    f"FREEZE({Q}, {STORE}.[All]);\n" + whole(),
    f"FREEZE({STORE}.&[1]);\n" + whole(),
    f"SCOPE({Q}, {STORE}.[All]);\n    FREEZE(THIS);\nEND SCOPE;\n" + whole(),
    SHAPES["whole"] + f"SCOPE({{{Q}}});\n    THIS = 7;\nEND SCOPE;\n",
    SHAPES["whole"] + f"SCOPE({Q}, {STORE}.Members);\n    THIS = 7;\nEND SCOPE;\n",
])
def test_freeze_outside_the_measured_shapes_still_refuses(script):
    res, steps = plain(script)
    assert "Quantity" not in steps
    assert not any(r.get("no_effect") for r in res.values())


def test_freeze_of_every_measure_stays_refused_when_another_measure_is_assigned_in_part():
    res, steps = plain(SHAPES["every"] + whole() + NULL_Q.replace(Q, S))
    assert "Quantity" not in steps and "Sales Amount" not in steps
    assert "FREEZE on every measure" in res[1]["reason"]


def test_freeze_with_no_effect_on_a_measure_that_is_not_converted_says_so():
    res, steps = plain(SHAPES["whole"] + whole() + f"Measures.[Quantity] = 7;\n")
    assert "Quantity" not in steps
    assert not any(r.get("no_effect") for r in res.values())


# ---- who else reads the frozen measure, and how the frozen member is written (review of 477fbbf)

def calc(expression, name="Dbl"):
    return f"CREATE MEMBER CURRENTCUBE.[Measures].[{name}] AS {expression};\n"


def read(expression, measure=S):
    return f"SCOPE({measure});\n    THIS = {expression};\nEND SCOPE;\n"


def refused_freeze(script):
    res, steps = plain(script)
    assert "Quantity" not in steps
    assert not any(r.get("no_effect") for r in res.values())


@pytest.mark.parametrize("script", [
    calc(f"{Q} * 2") + SHAPES["every"] + whole(),
    SHAPES["every"] + calc(f"{Q} * 2") + whole(),
    calc(f"{S} * 2") + SHAPES["every"] + whole(),
    "CREATE MEMBER CURRENTCUBE.[Store].[Store].[All].[X] AS 5;\n" + SHAPES["every"] + whole(),
])
def test_a_freeze_of_every_measure_pins_the_calculated_members_that_exist(script):
    """measured: [Dbl] keeps the value from before the replacement (81432, not 14)"""
    refused_freeze(script)


@pytest.mark.parametrize("member", [
    f"[Store].[Geography].[Store].&[1]", "[Date].[Calendar].[Date].&[20250110]", "[Store].&[1]",
    "[Store].[Store].[Store].&[1]",
])
def test_a_member_written_outside_its_attribute_hierarchy_is_refused(member):
    refused_freeze(f"FREEZE(({Q}, {member}));\n" + whole())
    if "Store" in member:
        refused_freeze(f"SCOPE({Q}, {member});\n    FREEZE(THIS);\nEND SCOPE;\n" + whole())


@pytest.mark.parametrize("script", [
    calc(Q) + SHAPES["whole"] + whole(),
    calc(f"{Q} * 2") + SHAPES["member"] + whole(),
    SHAPES["all"] + whole() + calc(f"{Q} * 2"),
    calc(f"{Q} * 2") + whole(inside="    FREEZE(THIS);\n"),
    SHAPES["whole"] + read(Q) + whole(),
    SHAPES["scope"] + whole() + read(Q),
    read(Q) + whole(inside="    FREEZE(THIS);\n"),
    SHAPES["every"] + whole() + calc(f"{Q} * 2"),
])
def test_the_measured_readers_leave_the_freeze_without_effect(script):
    res, steps = plain(script)
    assert steps["Quantity"]["steps"][-1]["dax"] == "7"
    assert [r["no_effect"] for r in res.values() if r.get("no_effect")] == [["Quantity"]]


@pytest.mark.parametrize("script", [
    calc(f"{Q} + {S}") + SHAPES["whole"] + whole(),
    calc(f"({Q}, {STORE}.[All])") + SHAPES["all"] + whole(),
    SHAPES["whole"] + whole() + calc(f"IIF({Q} > 5, 1, 0)"),
    SHAPES["whole"] + read(f"{Q} + 1") + whole(),
    SHAPES["member"] + whole() + read(f"({Q}, {STORE}.&[2])"),
    read(Q) + SHAPES["whole"] + whole(),                       # read before the FREEZE
    calc(f"{Q} * 2") + calc("[Measures].[Dbl] * 2", "Four") + SHAPES["whole"] + whole(),
    SHAPES["every"] + whole() + calc(f"{Q} + 1"),
])
def test_a_reader_that_was_not_measured_keeps_the_freeze(script):
    refused_freeze(script)


# ---- allowlist over the whole script (second review round)

READER_THIS = f"SCOPE({S});\n    THIS = {Q};\n    FREEZE(THIS);\nEND SCOPE;\n"
FREEZE_S = f"FREEZE({S});\n"
INSIDE = whole(inside="    FREEZE(THIS);\n")


@pytest.mark.parametrize("script", [
    SHAPES["whole"] + read(Q) + FREEZE_S + whole(),           # the reader is held by its own FREEZE
    read(Q) + FREEZE_S + INSIDE,
    SHAPES["whole"] + READER_THIS + whole(),
])
def test_a_reader_with_its_own_freeze_is_not_converted(script):
    res, steps = plain(script)
    assert "Sales Amount" not in steps and "Quantity" not in steps
    assert not any(r.get("no_effect") for r in res.values())
    assert [r for r in res.values() if r["kind"] == "FREEZE" and r["class"] == "C"] or INSIDE in script


@pytest.mark.parametrize("script", [
    read(Q) + FREEZE_S + whole(),
    READER_THIS + whole(),
    read(Q) + f"FREEZE(({S}, {STORE}.[All]));\n" + whole(),
    read(S, "[Measures].[Cost Amount]") + read(Q) + "FREEZE([Measures].[Cost Amount]);\n" + whole(),   # a chain
    read(Q) + f"FREEZE(Except([Measures].Members, {{{Q}}}));\n" + whole(),        # pinned without its name in the text
    read(Q) + "FREEZE([Measures].&[Sales Amount]);\n" + whole(),
])
def test_a_reader_frozen_before_the_read_measure_is_replaced_is_manual(script):
    """measured (stale-*): MD keeps the old value of the reader, the DAX chain would show the new one"""
    res, steps = plain(script)
    assert steps["Quantity"]["steps"][-1]["dax"] == "7"
    held = "Cost Amount" if "Cost Amount" in script else "Sales Amount"
    assert held not in steps
    assert any("MD keeps the old value" in (r.get("reason") or "") for r in res.values())


@pytest.mark.parametrize("freeze", ['FREEZE(MeasureGroupMeasures("Sales"));\n',
                                    f'FREEZE((MeasureGroupMeasures("Sales"), {STORE}.[All]));\n'])
def test_a_reader_frozen_through_its_measure_group_is_manual(freeze):
    """the FREEZE names no measure: the pinned ones come from the resolved scope, not from the text"""
    res, steps = plain(read("[Measures].[Unit Cost]") + freeze + whole(measure="[Measures].[Unit Cost]"))
    assert "Sales Amount" not in steps
    assert any("MD keeps the old value" in (r.get("reason") or "") for r in res.values())


@pytest.mark.parametrize("script", [
    "CREATE MEMBER CURRENTCUBE.[Store].[Store].[All].[X] AS [Store].[Store].&[1] * 2;\n" + SHAPES["whole"] + whole(),
    calc("[Measures].&[Quantity] + 1") + SHAPES["whole"] + whole(),
    "CREATE CALCULATED MEMBER CURRENTCUBE.[Measures].[Dbl] AS [Measures].[Sales Amount] * 2;\n" + SHAPES["every"]
    + whole(),
    calc("Sum([Measures].Members)") + SHAPES["whole"] + whole(),
    calc(f"{S} + 1") + SHAPES["whole"] + whole(),             # does not read Quantity, but is not on the list
    "CREATE SET CURRENTCUBE.[Top] AS [Store].[Store].[Store].Members;\n" + SHAPES["whole"] + whole(),
    "ALTER CUBE CURRENTCUBE UPDATE DIMENSION [Store], DEFAULT_MEMBER = [Store].[Store].&[1];\n" + SHAPES["whole"]
    + whole(),
    SHAPES["whole"] + whole() + "CALCULATE;\n",
    SHAPES["whole"] + whole() + "CLEAR CALCULATIONS;\n",
    SHAPES["whole"] + f"SCOPE({Q});\n    THIS = 7;\n",                  # unterminated SCOPE
    SHAPES["whole"] + read(Q, f"{S}, {STORE}.&[1]") + whole(),           # a partial reader was not measured
    SHAPES["whole"] + read("5", f"{S}, {STORE}.&[1]") + whole(),
    SHAPES["whole"] + read(Q) + read("5") + whole(),                     # the reader assigned again
    SHAPES["whole"] + f"SCOPE({S});\n    FORMAT_STRING(THIS) = '0';\nEND SCOPE;\n" + whole(),
])
def test_anything_not_on_the_allowlist_keeps_the_freeze(script):
    refused_freeze(script)


@pytest.mark.parametrize("freeze", [f"FREEZE([Measures].[Unit Cost]);\n",
                                    f"FREEZE(([Measures].[Unit Cost], {STORE}.[All]));\n"])
def test_a_freeze_of_a_measure_other_than_sum_is_refused(freeze):
    res, steps = plain(freeze + whole(measure="[Measures].[Unit Cost]"))
    assert "Unit Cost" not in steps and not any(r.get("no_effect") for r in res.values())


def test_another_measure_replaced_by_a_number_stays():
    res, steps = plain(SHAPES["whole"] + whole("5", S) + whole())
    assert steps["Quantity"]["steps"][-1]["dax"] == "7" and steps["Sales Amount"]["steps"][-1]["dax"] == "5"
    assert [r["no_effect"] for r in res.values() if r.get("no_effect")] == [["Quantity"]]
