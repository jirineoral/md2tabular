"""A sum over members of a measure whose cells do not add up, and a cell of the only member below an assigned one.

Measured on both engines with tools/freeze_probe.py (variants cs-* and ue-region*, 2026-12-23, synthetic scope-demo
cube, docs/utility-dimension-scope.md). Before the fix a period-to-date of a constant showed the constant (MD adds it
per period), a sum over two stores too, and the only store of a region showed the value assigned to the region.
"""
import copy
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "md2tab"))
sys.path.insert(0, HERE)
import mdx_map  # noqa: E402
from test_utility_scope import DEMO, Q, S, SPEC, STORES, flat, scope  # noqa: E402

COST = "[Measures].[Cost Amount]"
YTD = "Aggregate(PeriodsToDate([Date].[Calendar].[Year], [Date].[Calendar].CurrentMember), {})"
SEVEN = scope("7", Q)
MONTHS = "[Date].[Month].[Month].Members"
BY_MEMBER = "SUMX(CALCULATETABLE(VALUES('Date'[Quarter Key]), DATESYTD('Date'[Date ValueColumn]))"


def member(expression, name="Dbl"):
    return f"CREATE MEMBER CURRENTCUBE.[Measures].[{name}] AS {expression};\n"


def convert(script, calc=("Dbl",), spec=SPEC, **options):
    spec = dict(copy.deepcopy(spec), **options)
    for n in calc:
        spec["measures"][n] = {"name": n, "aggregate": None}
    return mdx_map.map_script(spec, "CALCULATE;\n" + script)


def dbl(res):
    r = next(r for r in res if r["object"] == "[Measures].[Dbl]")
    return r["status"], flat(r["dax"] or ""), r.get("reason") or ""


@pytest.mark.parametrize("assigned", [
    SEVEN, scope("7", Q, STORES), scope("7", Q, "[Version].[Version].&[1]"), scope(f"{S} / {COST}", Q),
    scope(S, Q, "[Date].[Year].[Year].Members"), scope("7", Q, MONTHS), scope("7", Q, "[Date].[Quarter].[Quarter].Members"),
    scope(f"{S} / {COST}", Q, STORES), scope(f"{S} / {COST}", COST, STORES) + scope(COST, Q)])
def test_a_period_to_date_of_values_that_do_not_add_up_visits_every_member(assigned):
    """cs-ytd, -stores, -version, -ratio, -months, -quarters, -store-ratio: 7 in the first quarter, 14 in the second"""
    for script in (member(YTD.format(Q)) + assigned, assigned + member(YTD.format(Q))):
        status, dax, _ = dbl(convert(script))
        assert status == "pattern" and BY_MEMBER in dax and "CALCULATE([Quantity], DATESYTD" not in dax


@pytest.mark.parametrize("assigned", ["", scope(f"{S} * 2", Q), scope("7", S),
                                      scope("7", Q, "[Date].[Date].[Date].Members")])
def test_a_period_to_date_of_values_that_add_up_stays_one_filter(assigned):
    """cs-ytd-double"""
    status, dax, _ = dbl(convert(member(YTD.format(Q)) + assigned))
    assert status == "pattern" and "CALCULATE([Quantity], DATESYTD('Date'[Date ValueColumn]))" in dax and "SUMX" not in dax


def test_an_assignment_that_reads_the_period_to_date_visits_every_member():
    """cs-ytd-step"""
    res = convert(scope(YTD.format(Q), COST) + SEVEN, calc=())
    steps = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")
    assert BY_MEMBER in flat(steps["Cost Amount"]["steps"][0]["dax"])


def test_a_kpi_reads_the_period_to_date_like_a_calculated_measure():
    spec = copy.deepcopy(SPEC)
    cube = {"mdx_script": "CALCULATE;\n" + SEVEN, "kpis": [{"name": "K", "value": YTD.format(Q)}]}
    res = mdx_map.map_cube(spec, cube)
    text = flat(str(res[-1]).replace("\\n", " "))
    assert res[-1]["kind"] == "KPI" and BY_MEMBER.split("(CALC")[0] + "(CALCULATETABLE(VALUES('Date'[Quarter Key])" in text
    cube["mdx_script"] = "CALCULATE;\n" + member(f"{Q} * 2", "Four") + SEVEN        # through a calculated measure
    spec["measures"]["Four"] = {"name": "Four", "aggregate": None}
    res = mdx_map.map_cube(spec, cube | {"kpis": [{"name": "K", "value": YTD.format("[Measures].[Four]")}]})
    assert res[-1]["class"] == "C" and "calculated members" in str(res[-1])


VERSIONS = "Sum({[Version].[Version].&[1], [Version].[Version].&[2]}, " + Q + ")"


@pytest.mark.parametrize("expression, assigned", [
    (f"Sum({{[Store].[Store].&[1], [Store].[Store].&[2]}}, {Q})", scope(f"{S} / {COST}", Q, MONTHS)),   # cs-sum-ratio
    (VERSIONS, SEVEN), (VERSIONS, scope(S, Q, "[Version].[Version].&[1]")),              # cs-sum-versions, -version-part
    (f"Sum([Version].[Version].[Version].Members, {Q})", SEVEN)])
def test_a_sum_over_members_the_steps_cannot_follow_is_refused(expression, assigned):
    assert dbl(convert(member(expression)))[0] == "pattern"
    status, dax, reason = dbl(convert(member(expression) + assigned))
    assert (status, dax) == ("manual", "") and "do not add up" in reason


@pytest.mark.parametrize("expression, options", [
    ("Aggregate(YTD(ParallelPeriod([Date].[Calendar].[Year], 1, [Date].[Calendar].CurrentMember)), " + Q + ")", {}),
    (YTD.format(Q), {"time_shift": "positional"}),
    (f"Sum({{[Store].[Store].&[1], [Store].[Store].&[2]}}, {Q})", {}),                  # cs-sum-set
    (f"Sum({STORES}, {Q})", {})])                                                       # cs-sum-members
def test_what_cannot_visit_every_member_is_refused(expression, options):
    script = member(f"{Q} * 2", "Four") + member(expression)
    assert dbl(convert(script, ("Dbl", "Four"), **options))[0] == "pattern"
    status, dax, reason = dbl(convert(script + SEVEN, ("Dbl", "Four"), **options))
    assert (status, dax) == ("manual", "") and "do not add up" in reason and "[Quantity]" in reason


ERROR_IN_MD = [YTD.format("[Measures].[Four]"),                        # cs-ytd-through
               YTD.format(f"({Q}, [Store].[Store].&[1])"),              # cs-ytd-tuple
               YTD.format("(([Measures].[Four]))"),
               YTD.format("[Measures].[Four] * 1"),                     # cs-plain-calculated-times
               YTD.format("-[Measures].[Four]"),                        # cs-plain-calculated-minus
               YTD.format("IIF(1 = 1, [Measures].[Four], NULL)"),       # cs-plain-calculated-iif
               YTD.format(f"{Q} * 2")]                                  # cs-plain-stored-times


@pytest.mark.parametrize("assigned", ["", SEVEN])
@pytest.mark.parametrize("expression", ERROR_IN_MD)
def test_aggregate_of_anything_but_a_stored_measure_is_refused(expression, assigned):
    """an error cell in MD, with or without an assignment in the script"""
    script = member(f"{Q} * 2", "Four") + member(expression) + assigned
    status, dax, reason = dbl(convert(script, ("Dbl", "Four")))
    assert (status, dax) == ("manual", "") and "Aggregate functions cannot be used on calculated members" in reason


def test_an_argument_without_a_translation_keeps_its_own_reason():
    """the error of MD was not measured for it"""
    status, _, reason = dbl(convert(member(YTD.format("[Measures].DefaultMember"))))
    assert status == "manual" and "DEFAULTMEMBER" in reason and "gives an error" not in reason


@pytest.mark.parametrize("expression", [
    YTD.format(Q), YTD.format(f"({Q})"),
    YTD.format(Q).replace("Aggregate", "Sum")])
def test_a_stored_measure_and_sum_stay_converted(expression):
    assert dbl(convert(member(expression)))[0] == "pattern"


def test_aggregate_without_a_measure_in_a_calculated_measure_is_refused():        # cs-plain-none
    status, dax, reason = dbl(convert(member(YTD.replace(", {})", ")"))))
    assert (status, dax) == ("manual", "") and "without a measure" in reason


@pytest.mark.parametrize("value", [Q, "[Measures].[Four]"])                       # kp-goal-kpivalue-*
@pytest.mark.parametrize("function, part", [("KPIValue", "goal"), ("KPIValue", "status"), ("KPIGoal", "status")])
def test_a_kpi_that_aggregates_its_own_value_or_goal_is_refused(value, function, part):
    kpi = {"name": "K", "value": value, "goal": Q} | {part: YTD.format(f'{function}("K")')}
    spec = copy.deepcopy(SPEC)
    spec["measures"]["Four"] = {"name": "Four", "aggregate": None}
    r = mdx_map.map_kpi(spec, kpi)
    assert any(n.startswith(f"{part}: not translated (Aggregate() of anything but a stored measure") for n in r["notes"])


def assigned_dbl(target, value):
    res = convert(member(f"{COST} * 1") + member(f"{Q} * 2", "Four") + f"SCOPE({target});\n    THIS = {value};\nEND SCOPE;\n",
                  ("Dbl", "Four"))
    return next(r for r in res if r["kind"].startswith("SCOPE") and r["kind"] != "SCOPE steps")


@pytest.mark.parametrize("target", ["[Measures].[Dbl]", "[Measures].[Dbl], [Store].[Store].&[1]"])
@pytest.mark.parametrize("value", ERROR_IN_MD + [YTD.format("[Measures].CurrentMember"), YTD.replace(", {})", ")")])
def test_an_assigned_aggregate_of_a_calculated_measure_is_the_formula_of_the_target(target, value):   # sa-calc-*
    r = assigned_dbl(target, value)
    assert r["status"] == "pattern" and "[Dbl Base]" in r["dax"] and "DATESYTD" not in r["dax"]
    assert any("gives the value of the formula" in n for n in r["notes"])


def dbl_steps(*assignments, target="[Measures].[Dbl]"):
    script = member(f"{COST} * 1") + member(f"{Q} * 2", "Four") + member("[Measures].[Dbl] + 1", "Five")
    res = convert(script + "".join(assignments), ("Dbl", "Four", "Five"))
    steps = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")
    return res, [flat(s["dax"]) for s in steps[target[12:-1]]["steps"]]


BAD = YTD.format("[Measures].[Four]")
DBL = "[Measures].[Dbl]"


def test_the_formula_comes_back_after_an_earlier_assignment():
    """sk-seven-then, -seven-plus, -seven-store, -own, -current: not 7, the value before the assignment"""
    assert dbl_steps(scope("7", DBL), scope(BAD, DBL))[1] == ["7", "[Dbl Base]"]
    assert dbl_steps(scope("7", DBL), scope(f"{BAD} + 1", DBL))[1][1] == "[Dbl Base] + 1"
    _, (_, store) = dbl_steps(scope("7", DBL), scope(BAD, DBL, "[Store].[Store].&[1]"))
    assert "[Dbl Base]" in store and "[Dbl Step 1]" in store
    for arg in (DBL, "[Measures].CurrentMember"):
        assert dbl_steps(scope("7", DBL), scope(YTD.format(arg), DBL))[1] == ["7", "[Dbl Base]"]


def test_other_assignments_and_readers_stay_converted():
    """sk-then-seven, -iif: the assignment used to refuse the measure and block what reads it"""
    res, steps = dbl_steps(scope(BAD, DBL), scope("7", DBL))
    assert steps == ["[Dbl Base]", "7"]
    five = next(r for r in res if r["object"] == "[Measures].[Five]")
    assert five["status"] == "converted" and "[Dbl]" in five["dax"]
    assert "[Dbl Base]" in dbl_steps(scope(f"IIF({Q} > 5000, {BAD}, 7)", DBL))[1][0]


def cost_step(value, *cells):
    res = convert(scope(value, COST, *cells), calc=())
    return flat(next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")["Cost Amount"]["steps"][0]["dax"])


QTD = YTD.replace("[Calendar].[Year]", "[Calendar].[Quarter]")


@pytest.mark.parametrize("value, cells, gated", [
    (YTD, (), True), (YTD.replace("Aggregate", "Sum"), (), True), (QTD, (), True),       # sa-stored-stored, sa-above-*
    (YTD, (STORES,), True), (YTD, ("[Date].[Calendar].[All]",), True),
    (QTD, ("[Date].[Year].[Year].Members",), True),
    (YTD, ("[Date].[Year].[Year].Members",), False), (YTD, ("[Date].[Quarter].[Quarter].Members",), False),
    (QTD, ("[Date].[Year].[Year].Members", "[Date].[Month].[Month].Members"), False), (YTD, (MONTHS,), False)])
def test_a_period_to_date_step_is_empty_above_the_period(value, cells, gated):
    dax = cost_step(value.format(Q), *cells)
    period, function = ("Quarter", "DATESQTD") if value is QTD else ("Year", "DATESYTD")
    assert function in dax and (f"ISINSCOPE('Date'[{period}])" in dax) == gated


def with_date_attribute(name, below, year_below=()):
    spec = copy.deepcopy(SPEC)
    dates = next(d for n, d in spec["dimensions"].items() if n == "Date")["attributes"]
    dates[name] = dict(dates["Quarter"], column=name, key_column=name, type=None, below=list(below))
    dates["Year"]["below"] = [*(dates["Year"].get("below") or []), *year_below]
    return spec


@pytest.mark.parametrize("year_below, gated", [((), True), (("Weekday",), False)])
def test_a_grain_beside_the_hierarchy_has_no_current_period(year_below, gated):
    """a weekday or a fiscal year: MD is empty there; an attribute below the year still decides the year"""
    script = scope(YTD.format(Q), COST, "[Date].[Weekday].[Weekday].Members")
    res = convert(script, calc=(), spec=with_date_attribute("Weekday", ["Date"], year_below))
    steps = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")
    assert ("ISINSCOPE('Date'[Year])" in steps["Cost Amount"]["steps"][0]["dax"]) == gated


def test_the_guard_of_a_step_accepts_a_filter_in_grouping_mode():
    """a reader through ParallelPeriod or a tuple with a year filters the period, it does not group by it"""
    res = convert(scope(YTD.format(Q), COST), calc=(), current_member="grouping")
    dax = flat(next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")["Cost Amount"]["steps"][0]["dax"])
    assert "ISINSCOPE('Date'[Year])" in dax and "HASONEVALUE('Date'[Year])" in dax


def test_a_step_that_visits_the_members_accepts_a_filter_in_grouping_mode():
    """gm-*: the same reader when the assigned months make the step visit every member; a calculated measure keeps
    the grouping only (that is the option)"""
    months = scope("7", Q, MONTHS)
    res = convert(months + scope(YTD.format(Q), COST), calc=(), current_member="grouping")
    dax = flat(next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")["Cost Amount"]["steps"][0]["dax"])
    assert BY_MEMBER in dax
    for level in ("Year", "Quarter", "Month", "Date"):
        assert f"ISINSCOPE('Date'[{level}]) || (" in dax and f"HASONEVALUE('Date'[{level}])" in dax
    branches = dax[dax.index("SWITCH("):]
    assert [branches.index(f"At{level},") for level in ("Date", "Month", "Quarter", "Year")] == sorted(
        branches.index(f"At{level},") for level in ("Date", "Month", "Quarter", "Year"))
    status, dax, _ = dbl(convert(months + member(YTD.format(Q)), current_member="grouping"))
    assert status == "pattern" and BY_MEMBER in dax and "HASONEVALUE" not in dax


@pytest.mark.parametrize("cells, value, level", [
    ("[Date].[Calendar].[All]", f"({Q}, [Date].[Calendar].CurrentMember.PrevMember)", "'Date'[Quarter]"),   # gm-all-prev
    ("[Product].[Product].[All]", "7", "'Product'[Product]")])
def test_the_cells_of_a_step_follow_a_filter_in_grouping_mode(cells, value, level):
    """a reader on another member is not at the All member: the step must not answer there"""
    res = convert(scope(value, COST, cells), calc=(), current_member="grouping")
    dax = flat(next(r["dax"] for r in res if r["kind"] == "SCOPE"))
    condition = dax[dax.index("IF("):].split(", ")[0]
    assert f"ISINSCOPE({level}) || (" in condition and f"HASONEVALUE({level})" in condition


@pytest.mark.parametrize("value, options", [
    (f"({Q}, ParallelPeriod([Date].[Calendar].[Quarter], 1, [Date].[Calendar].CurrentMember))", {}),
    (f"({Q}, [Date].[Calendar].CurrentMember.PrevMember)", {}),
    (f"{Q} / ({Q}, [Date].[Calendar].CurrentMember.Parent)", {}),
    (f"IIF([Date].[Calendar].CurrentMember.Level IS [Date].[Calendar].[Quarter], {Q}, 1)", {}),
    (YTD.format(Q), {"time_shift": "positional"})])
def test_every_level_test_of_a_step_accepts_a_filter_in_grouping_mode(value, options):
    res = convert(scope(value, COST), calc=(), current_member="grouping", **options)
    dax = flat(next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")["Cost Amount"]["steps"][0]["dax"])
    assert "ISINSCOPE('Date'[Quarter]) || (" in dax and "HASONEVALUE('Date'[Quarter])" in dax
    dax = dbl(convert(member(value), current_member="grouping", **options))[1]
    assert "ISINSCOPE('Date'[Quarter])" in dax and "HASONEVALUE" not in dax


@pytest.mark.parametrize("target, value", [
    ("[Measures].[Dbl]", YTD.format(Q)), ("[Measures].[Dbl]", YTD.format(f"({Q})")),     # sa-calc-stored
    (COST, YTD.format("[Measures].[Four]")), (COST, YTD.format(f"{Q} * 2"))])            # sa-stored-*
def test_an_assignment_md_carries_out_stays_converted(target, value):
    assert assigned_dbl(target, value)["status"] != "manual"


def test_an_assignment_to_a_stored_measure_may_aggregate_a_tuple():
    """measured (sa-stored-tuple): the refusal covers calculated measures only, an assignment to a stored one has values"""
    tuple_ytd = YTD.format(f"({Q}, [Store].[Store].&[1])")
    res = convert(f"SCOPE({COST});\n    THIS = {tuple_ytd};\nEND SCOPE;\n", calc=())
    steps = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")
    assert "DATESYTD" in steps["Cost Amount"]["steps"][0]["dax"]


def test_a_kpi_that_aggregates_a_calculated_measure_is_refused():
    spec = copy.deepcopy(SPEC)
    spec["measures"]["Four"] = {"name": "Four", "aggregate": None}
    cube = {"mdx_script": "CALCULATE;\n" + member(f"{Q} * 2", "Four"),
            "kpis": [{"name": "K", "value": YTD.format("[Measures].[Four]")}]}
    res = mdx_map.map_cube(spec, cube)
    assert res[-1]["class"] == "C" and "calculated members" in res[-1]["reason"]


def test_a_set_that_overwrites_the_attribute_of_the_assignment_is_refused():
    """a region without an All member: the assignment on region 2 sums stores of region 1 too, where Quantity is 7"""
    spec = copy.deepcopy(SPEC)
    spec["dimensions"]["Store"]["attributes"]["Region"].update(is_aggregatable=False, default_key="1")
    res = convert(scope(f"Sum({STORES}, {Q})", COST, "[Store].[Region].&[2]") + scope("7", Q, "[Store].[Region].&[1]"),
                  calc=(), spec=spec)
    assert any("[Cost Amount]" in (r.get("reason") or "") and "do not add up" in r["reason"] for r in res)


def test_another_version_does_not_matter_to_an_assignment():
    script = scope(f"Sum({STORES}, {Q})", COST, "[Version].[Version].&[2]") + scope("7", Q, "[Version].[Version].&[1]")
    res = convert(script, calc=())
    assert "Cost Amount" in next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")


def test_a_sum_over_members_of_the_utility_dimension_is_refused():
    pv = "[Period View].[Period View]"
    res = convert(member(f"Sum({{{pv}.&[1], {pv}.&[2]}}, {Q})") + scope(f"({pv}.&[1]) * 2", Q, f"{pv}.&[2]"))
    assert dbl(res)[0] == "manual"


def test_a_max_measure_whose_cells_do_not_add_up_is_refused():
    """cs-ytd-max"""
    status, _, reason = dbl(convert(member(YTD.format("[Measures].[Unit Cost]")) +
                                    scope(f"{S} / {Q}", "[Measures].[Unit Cost]")))
    assert status == "manual" and "Sum or Count" in reason


def test_the_only_member_of_a_region_keeps_its_value():
    """ue-regions-only: store Unassigned, the only store of its region, keeps 3 752"""
    res = convert(scope(S, Q, "[Store].[Region].[Region].Members"), calc=())
    dax = flat(next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")["Quantity"]["steps"][0]["dax"])
    assert "(ISFILTERED('Store'[Store]) && COUNTROWS(FILTERS('Store'[Store])) = 1 || ISFILTERED('Store'[StoreKey]) && " \
           "COUNTROWS(FILTERS('Store'[StoreKey])) = 1) && HASONEVALUE('Store'[StoreKey]), [Quantity Base]," in dax


def test_the_demo_year_to_date_adds_the_cells_of_the_current_level():
    """SC15 assigns whole years, SC10 and SC11 months: a quarter or a day in December keeps the cells below them"""
    with open(os.path.join(os.path.dirname(HERE), "samples", "scope-demo", "script.mdx"), encoding="utf-8") as f:
        res = mdx_map.map_script(copy.deepcopy(DEMO), f.read())
    ytd = flat(next(r for r in res if r["object"] == "[Measures].[Sales YTD]")["dax"])
    assert "AtQuarter, " + BY_MEMBER.replace("[Quantity]", "[Sales Amount]") in ytd
