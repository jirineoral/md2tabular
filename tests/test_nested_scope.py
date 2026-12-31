"""A SCOPE inside a SCOPE that names the same attribute or a measure again (measured: docs/measurements/nested-scope-2026-12-30.txt).

MD does not intersect the two: the inner members take the place of the outer ones, but the attributes above (the region of the
outer store) stay. What depends on which members belong together is refused, the rest gives the steps of one flat SCOPE.
"""
import pytest

from test_freeze_calculated import Q, S, assign, run

ST, RG, ALL_RG = "[Store].[Store]", "[Store].[Region]", "[Store].[Region].[All]"
STORES, REGIONS = "[Store].[Store].[Store].Members", "[Store].[Region].[Region].Members"
MONTH, QUARTER, YEAR = "[Date].[Month]", "[Date].[Quarter]", "[Date].[Year]"
TWO = f"{{{ST}.&[1], {ST}.&[2]}}"


def nested(outer, *inner, then="THIS = 5;"):
    return "".join(f"SCOPE({h});\n" for h in (outer, *inner)) + then + "\n" + "END SCOPE;\n" * (len(inner) + 1)


def dax(script):
    """{measure: DAX of its steps}"""
    return {k: [s["dax"] for s in v["steps"]] for k, v in run(script)[1].items()}


@pytest.mark.parametrize("outer, inner, flat", [
    (f"{Q}, {TWO}", f"{ST}.&[2]", f"{Q}, {ST}.&[2]"),
    (f"{Q}, {STORES}", f"{ST}.&[2]", f"{Q}, {ST}.&[2]"),
    (f"{Q}, {ST}.[All]", f"{ST}.&[1]", f"{Q}, {ST}.&[1]"),
    (f"{Q}, {RG}.&[1]", f"{{{RG}.&[1], {RG}.&[2]}}", f"{Q}, {{{RG}.&[1], {RG}.&[2]}}"),       # nothing above a region
    (f"{Q}, {RG}.&[1]", REGIONS, f"{Q}, {REGIONS}"),
    (f"{Q}, {RG}.&[1]", ALL_RG, f"{Q}, {ALL_RG}"),
    (f"{Q}, {ST}.&[2]", f"{RG}.&[2]", f"{Q}, {RG}.&[2]"),
    (f"{Q}, {MONTH}.&[202501]", f"{YEAR}.&[2024]", f"{Q}, {YEAR}.&[2024]"),
    (f"{Q}, {ST}.&[1]", f"{{{Q}, {S}}}", f"{{{Q}, {S}}}, {ST}.&[1]"),
    (f"{Q}, {ST}.&[1]", S, f"{S}, {ST}.&[1]"),
    (f"{Q}, {ST}.&[1]", 'MeasureGroupMeasures("Sales")', f'MeasureGroupMeasures("Sales"), {ST}.&[1]'),
    (f"{{{Q}, {S}}}, {ST}.&[1]", Q, f"{Q}, {ST}.&[1]"),
])
def test_the_inner_scope_takes_the_place_of_the_outer_one(outer, inner, flat):
    got = dax(nested(outer, inner))
    assert got and got == dax(assign(flat, "5"))


@pytest.mark.parametrize("outer, inner, above", [
    (f"{ST}.&[2]", TWO, "[Region]"),                                   # the silent wrong number: only store 2 was written
    (TWO, f"{{{ST}.&[2], {ST}.&[3]}}", "[Region]"),
    (f"{ST}.&[1]", f"{ST}.&[2]", "[Region]"),
    (f"{ST}.&[2]", STORES, "[Region]"),
    (f"{ST}.&[2]", f"{ST}.[All]", "[Region]"),
    (STORES, f"{ST}.[All]", "[Region]"),
    (f"{ST}.&[2]", "{[Store].[Geography].[Store].&[1], [Store].[Geography].[Store].&[2]}", "[Region]"),
    (f"{MONTH}.&[202501]", f"{QUARTER}.&[20244]", "[Year]"),
    (f"{MONTH}.&[202501]", f"{QUARTER}.[Quarter].Members", "[Year]"),
])
def test_members_that_depend_on_the_attribute_above_are_refused(outer, inner, above):
    assert dax(nested(f"{Q}, {outer}", inner)) == {}
    assert reason(nested(f"{Q}, {outer}", inner)).count(f"only those with the same {above} as the outer ones") == 1


def reason(script):
    import copy
    import mdx_map
    from test_freeze_outside_scope import PLAIN
    return "; ".join(str(r.get("reason")) for r in mdx_map.map_script(copy.deepcopy(PLAIN), "CALCULATE;\n" + script) if r.get("reason"))


def test_a_year_named_with_the_quarter_leaves_nothing_to_depend_on():
    inner = f"{QUARTER}.&[20244], {YEAR}.&[2024]"
    assert dax(nested(f"{Q}, {MONTH}.&[202501]", inner)) == dax(assign(f"{Q}, {inner}", "5")) != {}


def test_a_scope_between_the_two_changes_nothing():
    assert dax(nested(f"{Q}, {ST}.&[2]", "[Product].[Product].&[1]", TWO)) == {}


@pytest.mark.parametrize("outer", [f"{ST}.&[2]", STORES, f"{ST}.[All]"])
def test_members_with_the_all_member_replace_the_outer_restriction(outer):
    assert dax(nested(f"{Q}, {outer}", f"{ST}.Members")) == {}
    assert dax(nested(Q, f"{ST}.Members", outer)) == dax(assign(f"{Q}, {outer}", "5")) != {}      # the other order narrows


def test_a_set_of_a_member_and_all_members_is_not_the_member():
    assert dax(assign(f"{Q}, {{{ST}.&[2], {ST}.Members}}", "5")) == {}


def test_two_hierarchies_of_one_attribute_cross():
    one = dax(assign(f"{Q}, {ST}.&[2]", "5"))
    assert dax(assign(f"{Q}, {ST}.&[2], [Store].[Geography].[Store].Members", "5")) == one
    assert dax(assign(f"{Q}, [Store].[Geography].[Store].Members, {ST}.&[2]", "5")) == one
    assert dax(assign(f"{Q}, {ST}.&[2], [Store].[Geography].[Store].&[1]", "5")) == {}
    assert dax(assign(f"({Q}, {ST}.&[2], [Store].[Geography].[Store].&[1])", "5")) == {}


@pytest.mark.parametrize("target", [
    f"({Q}, {ST}.&[2], [Store].[Geography].[Store].Members)", f"({Q}, [Store].[Geography].[Store].Members, {ST}.&[2])",
    f"{Q}, {ST}.&[2], [Store].[Geography].[Store].Members", f"{Q}, {ST}.Members, [Store].[Geography].[Store].&[2]"])
def test_a_tuple_crosses_like_the_arguments(target):
    """the tuple wrote every store"""
    assert dax(assign(target, "5")) == dax(assign(f"{Q}, {ST}.&[2]", "5")) != {}


def test_tuples_of_a_set_add_up():
    assert dax(assign(f"{{({Q}, {ST}.&[1]), ({Q}, {ST}.&[2])}}", "5")) == dax(assign(f"{Q}, {TWO}", "5")) != {}


def test_two_subtrees_are_not_the_last_one():
    trees = "Descendants([Product].[Products].[Category].&[1]), Descendants([Product].[Products].[Category].&[2])"
    assert dax(assign(f"{Q}, {{{trees}}}", "NULL")) == {}


def test_a_refused_scope_taints_the_measure_the_inner_scope_names():
    """the inner SCOPE writes [Sales Amount]: a later step on it would stand on the wrong value (not checked for [Quantity])"""
    refused = nested(f"{Q}, {ST}.&[2]", f"{S}, {TWO}")
    assert dax(refused + assign(f"{S}, {YEAR}.&[2024]")) == {}
    deeper = nested(f"{Q}, {ST}.&[2]", TWO, S)
    assert dax(deeper + assign(f"{S}, {YEAR}.&[2024]")) == {}
    unread = nested(f"{Q}, {ST}.&[2]", f"Except([Measures].AllMembers, {{{Q}}}), Filter({STORES}, {Q} > 5)")
    assert dax(unread + assign(f"{S}, {YEAR}.&[2024]")) == {}


@pytest.mark.parametrize("scope, freeze, converts", [
    ("[Product].[Product].&[1]", f"{Q}, {ST}.[All]", False),           # MD pins the totals of product 1 only
    (f"{ST}.&[1]", f"{Q}, {ST}.[All]", False),
    (REGIONS, f"{Q}, {ST}.&[1], [Date].[Date].[All]", None),            # every store has a region: like the FREEZE alone
    (STORES, f"{Q}, {ST}.[All]", True),                                # measured: SC14 of the synthetic script
])
def test_a_freeze_inside_a_scope_pins_only_the_cells_of_both(scope, freeze, converts):
    script = nested(f"{Q}, {scope}", then=f"FREEZE(({freeze}));") + assign(f"{Q}, {ST}.&[-1]", "NULL")
    if converts is None:
        days = assign(f"{Q}, [Date].[Date].[Date].Members")
        assert dax(nested(f"{Q}, {scope}", then=f"FREEZE(({freeze}));") + days) == dax(f"FREEZE(({freeze}));\n" + days) != {}
        return
    assert (dax(script) != {}) is converts


@pytest.mark.parametrize("md, tabular, reason", [
    ("-inf", 1.8e15, "noise"), (3e13, "inf", "noise"), (3e13, -2e14, "noise"), ("-inf", None, "zero"), ("-inf", 5.0, None), (3e13, 5.0, None), (3e13, None, None)])
def test_division_by_a_rounding_error_in_the_comparison(md, tabular, reason):
    """tools/validate_scope.py: actual minus budget is zero in one engine and 1e-12 in the other; a normal number stays unexplained"""
    import os
    import sys
    from test_freeze_outside_scope import ROOT
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import validate_scope
    ctx = {"no_refs": (), "label_blank": (), "text": (), "ytd_calc": (), "timed": (), "mdx": {}}
    assert validate_scope.classify("Actual vs Budget %", "Current", "month x product", ("2025",), "Sales Growth %", md, tabular, ctx) == reason
