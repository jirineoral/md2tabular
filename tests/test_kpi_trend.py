"""KPI trends: `IsEmpty(ParallelPeriod(<level>, 1, CurrentMember))`, the guard of the KPI templates, names no measure.

The measure of the cell is the expression itself, so MD asks for its own value in that period (measured 2026-12-28,
docs/measurements/kpi-trend-2026-12-28.txt). A trend is a number in every branch: its guard is true only where the period does not
exist. A goal is empty without data, its guard follows itself back through the years (docs/measurements/kpi-goal-2026-12-29.txt).
The converter refused both, so every trend of Adventure Works was lost behind a note of an item that read as done, and the KPIs
Revenue and Internet Revenue stayed open.
"""
import copy
import glob
import itertools
import os
import re

import pytest

from test_freeze_calculated import PLAIN, Q, assign, member, run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURRENT = "[Date].[Calendar].CurrentMember"
BACK = f"ParallelPeriod([Date].[Calendar].[Year], 1, {CURRENT})"


def dax(expression, **spec):
    return run(member("Four", expression), dict(copy.deepcopy(PLAIN), **spec))[0]["Four"]


@pytest.mark.parametrize("mode, shift", [("dateadd", "ISEMPTY(DATEADD("), ("positional", "ISEMPTY(TREATAS(")])
def test_a_missing_period_is_a_question_about_the_calendar(mode, shift):
    r = dax(f"IIF(IsEmpty({BACK}), 0, 1)", time_shift=mode)
    assert shift in r["dax"] and f"ISBLANK([" not in r["dax"]
    assert any("value of this expression itself" in n for n in r["notes"])


def test_above_the_level_the_period_is_missing():
    text = " ".join(dax(f"IIF(IsEmpty({BACK}), 0, 1)")["dax"].split())
    assert re.search(r"IF\(AtYear \|\| .*?, ISEMPTY\(DATEADD\('Date'\[[^\]]+\], -1, YEAR\)\), NOT \(\(ISFILTERED\('Date'\[Year\]\)", text)
    assert "&& NOT HASONEVALUE('Date'[Month])" in text


def test_every_level_of_prevmember_asks_for_its_own_period():
    text = dax(f"IIF(IsEmpty({CURRENT}.PrevMember), 0, 1)")["dax"]
    assert text.count("ISEMPTY(DATEADD(") == 4 and "NOT HASONEVALUE(" in text


@pytest.mark.parametrize("expression", [
    f"CASE WHEN IsEmpty({BACK}) THEN 0 WHEN {Q} > 5 THEN 1 END",
    f"CASE WHEN IsEmpty({BACK}) THEN 0 ELSE NULL END", f"1 + IIF(IsEmpty({BACK}), 0, {Q})"])
def test_an_expression_that_can_be_empty_is_refused(expression):
    r = dax(expression)
    assert r["dax"] is None and "depends on the current measure" in r["reason"]


GOAL = f"IIF(IsEmpty({BACK}), {Q}, 1.1 * ({Q}, {BACK}))"


@pytest.mark.parametrize("mode, shift", [("dateadd", "DATEADD('Date'[Date ValueColumn], -NthBack, YEAR)"), ("positional", "- NthBack >= 1")])
@pytest.mark.parametrize("expression", [
    GOAL, f"CASE WHEN IsEmpty({BACK}) THEN {Q} ELSE 1.1 * ({Q}, {BACK}) END", f"IIF(IsEmpty({BACK}), {Q}, ({BACK}, {Q}) * 1.1)",
    f"IIF(IsEmpty({BACK}), {Q}, ({Q}, {BACK}))"])
def test_a_goal_looks_at_the_years_before_it(mode, shift, expression):
    """measured: the goal of [Internet Revenue] on FY 2010 is the sales of FY 2010, although FY 2009 exists; of a city with sales
    in 2011 and 2013 only it is empty in 2013"""
    r = dax(expression, time_shift=mode)
    assert shift in r["dax"] and "NoGoalYearBack, [Quantity]," in r["dax"]
    assert "HasData = MAXX(FILTER(YearsBack, [Value] = NthBack + 1), [@Data])" in r["dax"] and "MOD(Turns, 2) = 1" in r["dax"]
    assert any("asks for the goal itself" in n and ("found by dates" in n) == (mode == "dateadd") for n in r["notes"])
    assert not any("empty * 5 = 0" in n for n in r["notes"])


@pytest.mark.parametrize("expression", [
    f"IIF(IsEmpty({BACK}), [Measures].[Cost Amount], 1.1 * ({Q}, {BACK}))",             # two measures
    f"IIF(IsEmpty({BACK}), {Q}, 1.1 * ({Q}, {BACK.replace(', 1,', ', 2,')}))",          # two shifts
    f"IIF(IsEmpty({BACK}), {Q}, 1.1 * ({Q}, {BACK}))".replace(", 1,", ", 2,"),          # every second year
    f"IIF(IsEmpty({BACK}), {Q}, 1.1 * ({Q}, {BACK}))".replace("[Year], 1", "[Quarter], 1"),
    f"IIF(IsEmpty({BACK}), {Q}, 0 * ({Q}, {BACK}))", f"IIF(IsEmpty({BACK}), {Q}, 5 + ({Q}, {BACK}))",
    f"IIF(IsEmpty({BACK}), 1.1 * ({Q}, {BACK}), {Q})", f"IIF(NOT IsEmpty({BACK}), {Q}, 1.1 * ({Q}, {BACK}))",
    f"1 + {GOAL}", GOAL.replace(BACK, f"{CURRENT}.PrevMember")])
def test_any_other_shape_of_a_goal_is_refused(expression):
    r = dax(expression)
    assert r["dax"] is None and "depends on the current measure" in r["reason"]


@pytest.mark.parametrize("script", [assign(Q, "7"), assign("[Date].[Year].&[2024]", "NULL"), assign("[Measures].[Four]", "NULL")])
def test_a_goal_over_assigned_cells_is_refused(script):
    r = run(member("Four", GOAL) + script, copy.deepcopy(PLAIN))[0]["Four"]
    assert "NoGoalYearBack" not in (r["dax"] or "")


@pytest.mark.parametrize("script", [
    assign(Q, "7"), assign("[Date].[Year].&[2024]", "NULL"),
    # review: every measure, an assignment outside SCOPE
    assign("[Measures].AllMembers, [Date].[Year].&[2024]", "NULL"), assign("[Measures].Members", "NULL"),
    f"({Q}, [Date].[Year].&[2024]) = 5;\n", f"{Q} = 5;\n", "([Date].[Year].&[2024]) = 5;\n",
    f"CREATE SET CURRENTCUBE.[Written] AS {{{Q}}};\n([Written], [Date].[Year].&[2024]) = 5;\n",
    f"IF [Date].[Year].CurrentMember IS [Date].[Year].&[2024] THEN {Q} = 5 END IF;\n",
    "CREATE CELL CALCULATION CURRENTCUBE.[C] FOR '([Date].[Year].&[2024])' AS '5';\n"])
def test_the_goal_of_a_kpi_over_assigned_cells_is_refused(script):
    import mdx_map
    kpi = {"name": "K", "value": Q, "goal": GOAL}

    def mapped(more):
        return next(r for r in mdx_map.map_cube(copy.deepcopy(PLAIN), {"mdx_script": "CALCULATE;\n" + more, "kpis": [kpi]})
                    if r["kind"] == "KPI")
    assert "NoGoalYearBack" in mapped("")["parts"]["goal"]
    got = mapped(script)
    assert "goal" not in got["parts"] and any("the script assigns cells" in n for n in got["notes"])


@pytest.mark.parametrize("script", [
    "[Measures].[Cost Amount] = 5;\n", assign("[Measures].[Cost Amount], [Date].[Year].&[2024]"), "FORMAT_STRING([Measures].[Quantity]) = '0';\n"])
def test_an_assignment_of_another_measure_leaves_the_goal(script):
    assert "NoGoalYearBack" in run(member("Four", GOAL) + script, copy.deepcopy(PLAIN))[0]["Four"]["dax"]


def test_the_rule_of_the_goal_is_the_recursion_for_every_pattern_of_years():
    """the rule goal_is_empty() writes in DAX, against G(y) = S(y) if G(y-1) is empty else S(y-1); None: no such period"""
    def recursion(back):
        if not back or back[0] is None:
            return True
        return not back[0] if recursion(back[1:]) else not (len(back) > 1 and back[1])

    def rule(back):
        state = [-1 if x is None else int(x) for x in back] + [-1]
        settled = next(i for i, x in enumerate(state) if x == -1 or x == state[i + 1])
        return (state[settled] < 1) != (sum(x == 1 for x in state[:settled]) % 2 == 1)
    patterns = [p for n in range(9) for p in itertools.product((True, False, None), repeat=n)]
    assert [p for p in patterns if recursion(p) != rule(p)] == []
    simple = [p for p in patterns if None not in p and p and recursion(p) != (not p[0])]
    assert (True, False, True) in simple        # "the goal is empty where the measure is" is not enough


@pytest.mark.parametrize("more", [assign("[Measures].[Four]", "NULL"), assign("[Date].[Year].&[2024]", "NULL"),
                                  assign("[Measures].AllMembers, [Date].[Year].&[2024]", "NULL")])
def test_a_measure_the_script_assigns_has_other_values_than_its_formula(more):
    """review, measured: SCOPE(CY 2009) = NULL names no measure, the trend of 2010 then finds an empty year before it"""
    r = run(member("Four", f"IIF(IsEmpty({BACK}), 0, 1)") + more, copy.deepcopy(PLAIN))[0]["Four"]
    assert "ISEMPTY(DATEADD(" not in (r["dax"] or "")


def test_a_scope_inside_one_that_names_the_measure_is_no_scope_over_all():
    script = member("Four", f"IIF(IsEmpty({BACK}), 0, 1)") + \
        f"SCOPE({Q});\nSCOPE([Date].[Year].&[2024]);\nTHIS = 7;\nEND SCOPE;\nEND SCOPE;\n"
    assert "ISEMPTY(DATEADD(" in run(script, copy.deepcopy(PLAIN))[0]["Four"]["dax"]


def test_a_non_empty_hint_leaves_cells_empty():
    script = f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS IIF(IsEmpty({BACK}), 0, 1), NON_EMPTY_BEHAVIOR = {{ {Q} }};\n"
    assert run(script, copy.deepcopy(PLAIN))[0]["Four"]["dax"] is None


def test_an_attribute_with_others_below_it_is_refused():
    """review, measured: [Calendar Year].CurrentMember.PrevMember on the row Q1 2006: no such cell"""
    r = dax("IIF(IsEmpty([Date].[Year].CurrentMember.PrevMember), 0, 1)")
    assert r["dax"] is None and "attribute below" in r["reason"]


def test_with_a_measure_it_stays_a_question_about_its_value():
    assert "ISBLANK(" in dax(f"IIF(IsEmpty(({Q}, {BACK})), 0, 1)")["dax"]


def test_a_member_without_a_measure_that_is_no_shifted_period_is_still_refused():
    assert dax(f"IIF(IsEmpty([Date].[Year].&[2024]), 0, 1)")["dax"] is None


@pytest.fixture(scope="module")
def adventure_works():
    import gen_tmdl
    import parse_md
    project = next(os.path.dirname(p) for p in glob.glob(os.path.join(ROOT, "samples", "**", "*.dwproj"), recursive=True)
                   if "Enterprise" in p)
    return parse_md.parse_project(project), gen_tmdl


def test_every_converted_kpi_of_adventure_works_has_its_trend(adventure_works):
    ir, gen_tmdl = adventure_works
    gen = gen_tmdl.Generator(ir).build()
    kpis = [m.kpi for t in gen.tables.values() for m in t.measures if m.kpi]
    assert len(kpis) == 12 and all(k["trend"] and k["target"] for k in kpis)
    assert not [i for i in gen.report.items if i["feature"] == "KPI trend"]


def test_a_trend_that_is_lost_has_its_own_open_item(adventure_works):
    ir, gen_tmdl = adventure_works
    ir = copy.deepcopy(ir)
    k = next(k for k in ir["cubes"][0]["kpis"] if k["name"] == "Net Income")
    k["trend"] = "LinRegSlope([Date].[Fiscal].[Fiscal Year].Members, KpiValue(\"Net Income\"))"
    gen = gen_tmdl.Generator(ir).build()
    (item,) = [i for i in gen.report.items if i["feature"] == "KPI trend"]
    assert item["status"] == "manual" and item["object"] == "[Net Income] KPI Net Income"
    assert item["original"].startswith("LinRegSlope") and "not translated" in item["detail"]
