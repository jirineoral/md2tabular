"""A period before the first member of the calendar is an empty cell in MD, whatever the measure.

DATEADD returns no dates there. A stored measure is then blank by itself, but a calculated or an assigned one may
clear the empty filter or be a constant: `([Dbl], ParallelPeriod(...))` with `[Dbl] = ([Quantity], [Date].[Year].&[2024])`
showed 27 439 in 2024, where MD is empty (measured 2026-12-24, variants yd-year*, gm-all-seven and gm-level-is of
tools/freeze_probe.py).
"""
import copy
import re

import pytest

from test_freeze_calculated import CALCULATED, PLAIN, Q, S, SPEC, assign, mdx_map, member, run

CURRENT = "[Date].[Calendar].CurrentMember"
YEAR_BACK = f"ParallelPeriod([Date].[Calendar].[Year], 1, {CURRENT})"
GUARD = "IF(ISEMPTY(DATEADD("


def back(measure, shift=YEAR_BACK):
    return member("Four", f"({measure}, {shift})")


@pytest.mark.parametrize("expression", [f"({Q}, [Date].[Year].&[2024])", f"{Q} * 0 + 3"])
def test_a_calculated_measure_is_empty_outside_the_calendar(expression):
    dax = run(member("Dbl", expression) + back("[Measures].[Dbl]"))[0]["Four"]["dax"]
    assert dax.count(GUARD) == 1 and dax.index(GUARD) < dax.index("CALCULATE([Dbl]")


def test_every_level_of_prevmember_has_its_own_guard():
    dax = run(member("Dbl", f"{Q} * 2") + back("[Measures].[Dbl]", f"{CURRENT}.PrevMember"))[0]["Four"]["dax"]
    assert dax.count(GUARD) == dax.count("CALCULATE([Dbl]") == 4


def test_a_stored_measure_needs_no_guard():
    assert "ISEMPTY" not in run(back(Q))[0]["Four"]["dax"]
    assert "ISEMPTY" not in run(assign(S) + back(Q))[0]["Four"]["dax"]        # another measure is assigned


@pytest.mark.parametrize("script", [assign(Q) + back(Q), back(Q) + assign(Q)])
def test_an_assigned_measure_is_empty_outside_the_calendar(script):
    assert GUARD in run(script)[0]["Four"]["dax"]


def test_an_assignment_that_reads_an_assigned_measure_a_period_back():
    _, steps = run(assign(Q) + assign(S, f"({Q}, {YEAR_BACK})"))
    assert GUARD in str(steps)


def cube(script, kpis=(), spec=PLAIN):
    spec = copy.deepcopy(spec)
    for n in CALCULATED:
        spec["measures"][n] = {"name": n, "aggregate": None}
    return mdx_map.map_cube(spec, {"mdx_script": "CALCULATE;\n" + script, "kpis": list(kpis)})


@pytest.mark.parametrize("part", ["value", "goal"])
def test_a_kpi_over_an_assigned_measure(part):
    """review: the set of assigned measures did not reach the KPIs"""
    kpi = {"name": "K", "value": S, part: f"({Q}, {YEAR_BACK})"}
    assert GUARD in str([r for r in cube(assign(Q), [kpi]) if r["kind"] == "KPI"])
    assert GUARD not in str([r for r in cube("", [kpi]) if r["kind"] == "KPI"])


@pytest.mark.parametrize("target", [f"{Q}, [Period View].[Period View].&[2]", "[Period View].[Period View].&[2]"])
def test_a_measure_assigned_on_a_member_of_the_utility_dimension(target):
    """review: its formula replaces the measure inside the calculation item"""
    four = next(r for r in cube(back(Q) + assign(target), spec=SPEC) if r["object"] == "[Measures].[Four]")
    assert GUARD in four["dax"]


def test_a_stored_measure_on_a_created_member():
    script = "CREATE MEMBER CURRENTCUBE.[Store].[Store].[X] AS 5;\n" + back(f"{Q}, [Store].[Store].[X]")
    assert GUARD in run(script)[0]["Four"]["dax"]


def test_a_measure_group_without_the_date_dimension():
    spec = copy.deepcopy(PLAIN)
    next(m for m in spec["measures"].values() if m["name"] == "Unit Cost")["dimensions"] = ["Product"]
    assert GUARD in run(back("[Measures].[Unit Cost]"), spec)[0]["Four"]["dax"]
    assert GUARD not in run(back("[Measures].[Unit Cost]"))[0]["Four"]["dax"]


SHIFTED = "IF(ISEMPTY(Shifted), BLANK(), CALCULATE("


@pytest.mark.parametrize("shift, guards", [(YEAR_BACK, 4), (f"{CURRENT}.PrevMember", 4)])
def test_hierarchy_order_has_the_same_guard(shift, guards):
    """measured 2026-12-25, variants pa-pos-*: a constant showed 3 in the year before the calendar"""
    spec = dict(copy.deepcopy(PLAIN), time_shift="positional")
    four = run(member("Dbl", f"{Q} * 0 + 3") + back("[Measures].[Dbl]", shift), spec)[0]["Four"]
    assert four["dax"].count(SHIFTED + "[Dbl]") == guards and four["dax"].count("VAR Shifted = TREATAS(") == guards
    assert SHIFTED not in run(back(Q, shift), spec)[0]["Four"]["dax"]


@pytest.mark.parametrize("expression", [f"({Q}, {YEAR_BACK})", f"({Q}, {CURRENT}.PrevMember)",
                                        f"Sum(PeriodsToDate([Date].[Calendar].[Year], {CURRENT}), {Q})"])
def test_the_shifted_member_filters_the_columns_of_its_levels(expression):
    """measured 2026-12-27, variants pa-pos-month, -parent and -year: a filter on the hidden position column is out of the
    sight of a measure that names a year, a parent or its current member"""
    spec = dict(copy.deepcopy(PLAIN), time_shift="positional")
    dax = run(member("Four", expression), spec)[0]["Four"]["dax"]
    filters = re.findall(r'RETURN SELECTCOLUMNS\(FILTER\(ALL\(.*?\n\s*("@0", .*?)\), (.*?)\)[,)]', dax, re.S)
    assert len(filters) == dax.count("SELECTCOLUMNS(") > 1
    for picked, columns in filters:
        assert "Position" not in picked + columns and "'Date'[Year]" in columns and "'Date'[Year Key]" in columns


def test_hierarchy_order_and_a_measure_group_without_the_date_dimension():
    spec = dict(copy.deepcopy(PLAIN), time_shift="positional")
    next(m for m in spec["measures"].values() if m["name"] == "Unit Cost")["dimensions"] = ["Product"]
    assert SHIFTED in run(back("[Measures].[Unit Cost]"), spec)[0]["Four"]["dax"]
