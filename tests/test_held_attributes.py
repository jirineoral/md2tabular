"""A member in a tuple clears the attributes below it, not what they had set in attributes beside it.

`([Internet Sales Amount], [Date].[Fiscal Year].&[2012])` on a row Q1 FY 2007: MDX clears the quarter, keeps its
[Fiscal Quarter of Year] = Q1 and shows Q1 FY 2012 (1 454 653). The DAX showed the whole year (9 805 010) and the report
said nothing. Measured on Adventure Works 2026-12-25, docs/measurements/held-year-2026-12-25.txt.
"""
import re

import pytest

from test_all_member_in_tuple import aw, dbl
from test_freeze_calculated import Q, member, run

SALES = "[Measures].[Internet Sales Amount]"
NOTE = "clears the key attribute"


def held(dax):
    """{column that stays: columns whose filter makes it stay}"""
    out = {}
    for tests, col in re.findall(r"\(NOT \((.*?)\) \|\| 'Date'\[([^\]]+)\] IN Held\d+\)", dax):
        out[col] = set(re.findall(r"ISFILTERED\('Date'\[([^\]]+)\]\)", tests))
    return out


def test_a_fiscal_quarter_leaves_its_quarter_of_the_year():
    h = held(dbl(f"({SALES}, [Date].[Fiscal Year].&[2012])", spec=aw())["dax"])
    assert "Fiscal Quarter" in h["Fiscal Quarter of Year"]
    assert "Month Name" in h["Month of Year Key"] and "Calendar Quarter" in h["Calendar Year Key"]
    assert "Fiscal Year Key" not in h                               # the member itself


def test_the_filter_narrows_and_does_not_replace_a_filter_on_the_same_attribute():
    dax = dbl(f"({SALES}, [Date].[Fiscal Year].&[2012])", spec=aw())["dax"]
    assert dax.count("KEEPFILTERS(VAR Held0") == 1


def test_a_member_of_a_user_hierarchy_replaces_its_own_levels():
    """measured: [Date].[Fiscal].[Fiscal Year].&[2012] on fiscal quarters is the whole year, on fiscal weeks it is not"""
    h = held(dbl(f"({SALES}, [Date].[Fiscal].[Fiscal Year].&[2012])", spec=aw())["dax"])
    by = set().union(*h.values())
    assert h and not by & {"Fiscal Semester", "Fiscal Quarter", "Month Name", "Date", "DateKey"}
    assert "Fiscal Week" in h["Fiscal Week of Year Key"]


def test_a_lower_level_of_a_user_hierarchy_clears_what_is_below_the_levels_above_it():
    """measured: Q1 FY 2012 on a row Week 1 FY 2007 is week 1 of FY 2012, not blank"""
    path = "[Date].[Fiscal].[Fiscal Quarter].[Q1 FY 2012]"
    dax = dbl(f"({SALES}, {path})", spec=aw())["dax"]
    assert "'Date'[Fiscal Week]" in re.search(r"REMOVEFILTERS\(([^)]*)\)", dax)[1]
    assert "Fiscal Week" in held(dax)["Fiscal Week of Year Key"]
    plain = dbl(f"({SALES}, [Date].[Fiscal Quarter].[Q1 FY 2012])", spec=aw())["dax"]
    assert "'Date'[Fiscal Week]" not in re.search(r"REMOVEFILTERS\(([^)]*)\)", plain)[1]


@pytest.mark.parametrize("path,noted", [("[Date].[Fiscal Year].&[2012]", True), ("[Date].[Month of Year].&[3]", True),
                                        ("[Date].[Fiscal].[Fiscal Year].&[2012]", False)])
def test_rows_of_single_days_are_said_in_the_report(path, noted):
    r = dbl(f"({SALES}, {path})", spec=aw())
    assert any(NOTE in n for n in r["notes"]) is noted


@pytest.mark.parametrize("path", ["[Date].[Year].&[2024]", "[Date].[Calendar].[Quarter].&[20241]", "[Store].[Region].&[1]"])
def test_a_plain_calendar_stays_as_short_as_it_was(path):
    r = dbl(f"({Q}, {path})")
    assert "KEEPFILTERS" not in r["dax"] and not any(NOTE in n for n in r["notes"])


FY, MOY = "[Date].[Fiscal Year].&[2012]", "[Date].[Month of Year].&[3]"
BESIDE = "clears the attributes below it"


@pytest.mark.parametrize("expression", [
    f"({SALES}, {MOY}, [Date].[Calendar].PrevMember)",
    f"({SALES}, {FY}, [Date].[Calendar].CurrentMember.Parent)",
    f"({SALES}, {FY}, ParallelPeriod([Date].[Calendar].[Calendar Year], 1, [Date].[Calendar].CurrentMember))",
    f"({SALES}, {FY}, [Date].[Month of Year].[All])",
    f"([Measures].[Internet Gross Profit], {FY})",                  # its formula is not in this script
])
def test_navigation_and_unknown_formulas_get_a_note_instead(expression):
    """review: the filter marked columns as filtered for a measure that looks for its current member (a share of the
    parent 100 %)"""
    r = dbl(expression, spec=aw())
    assert "KEEPFILTERS" not in r["dax"] and any(BESIDE in n for n in r["notes"])


def test_another_dimension_in_the_tuple_does_not_matter():
    r = dbl(f"({SALES}, {FY}, [Product].[Category].&[1])", spec=aw())
    assert r["dax"].count("KEEPFILTERS") == 1 and not any(BESIDE in n and "Fiscal Year" in n for n in r["notes"])


def test_a_measure_with_a_granularity_guard_gets_a_note_instead():
    spec = aw()
    spec["measures"]["Internet Sales Amount"]["tests_filters"] = True
    r = dbl(f"({SALES}, {FY})", spec=spec)
    assert "KEEPFILTERS" not in r["dax"] and any(BESIDE in n for n in r["notes"])


def test_an_assigned_measure_gets_a_note_instead():
    r = dbl(f"({SALES}, {FY})", spec=aw(), script="SCOPE([Measures].[Internet Sales Amount], [Date].[Month Name].[Month Name].Members);\n"
            "    THIS = 5;\nEND SCOPE;\n")
    assert "KEEPFILTERS" not in (r["dax"] or "")


def test_a_created_member_in_the_tuple_gets_a_note_instead():
    """review: the calculation item [ParentView] took the held columns for its current member (36 of 36 quarters)"""
    script = ("CREATE MEMBER CURRENTCUBE.[Scenario].[Scenario].[ParentView] AS ([Date].[Calendar].CurrentMember.Parent);\n"
              + member("Dbl", f"({SALES}, {FY}, [Scenario].[Scenario].[ParentView])"))
    r = run(script, aw())[0]["Dbl"]
    assert r["dax"] and "ParentView" in r["dax"] and "KEEPFILTERS" not in r["dax"]
    assert any(BESIDE in n for n in r["notes"])


@pytest.mark.parametrize("expression", [f"({SALES}, {FY}, {MOY})", f"({SALES}, {MOY}, {FY})"])
def test_two_members_of_the_dimension_hold_what_neither_of_them_sets_or_clears(expression):
    """measured: 0 differences on 13 kinds of rows, also in the other order (held-tuple-2026-12-26.txt). Two filters, one
    per member, gave a blank in 117 of 120 months: the month held for the year is not the March of the tuple."""
    dax = dbl(expression, spec=aw())["dax"]
    h = held(dax)
    assert dax.count("KEEPFILTERS") == 1
    assert not {"Month of Year Key", "Month of Year", "Fiscal Year Key", "Fiscal Year"} & set(h)
    assert "Fiscal Quarter" in h["Fiscal Quarter of Year"] and "Month Name" in h["Calendar Year Key"]


def test_the_levels_of_a_user_hierarchy_leave_nothing_beside_another_member_either():
    h = held(dbl(f"({SALES}, [Date].[Fiscal].[Fiscal Year].&[2012], {MOY})", spec=aw())["dax"])
    assert h and not set().union(*h.values()) & {"Fiscal Quarter", "Month Name", "Date"}


GP = member("Four", f"{SALES} - [Measures].[Internet Total Product Cost]")
PROFIT = f"([Measures].[Four], {FY})"


@pytest.mark.parametrize("formula", [
    f"{SALES} - [Measures].[Internet Total Product Cost]",
    f"IIF(IsEmpty({SALES}), NULL, ({SALES} + 1) * 2)",
    f"CASE WHEN {SALES} > 0 THEN {SALES} END",
    "[Measures].[Other] / 2",                                      # through another calculated measure
])
def test_a_calculated_measure_that_only_reads_rows_is_held_too(formula):
    script = member("Other", f"{SALES} * 2") + member("Four", formula) + member("Dbl", PROFIT)
    r = run(script, aw())[0]["Dbl"]
    assert r["dax"].count("KEEPFILTERS") == 1 and not any(BESIDE in n for n in r["notes"])


@pytest.mark.parametrize("formula", [
    f"{SALES} / ([Date].[Fiscal].CurrentMember.Parent, {SALES})",
    f"{SALES} / ({SALES}, [Product].[Category].[All])",
    "[Measures].[Other] / 2",
    "[Measures].[Four]",                                           # reads itself
])
def test_a_calculated_measure_with_a_member_in_its_formula_keeps_the_note(formula):
    script = member("Other", f"([Date].[Calendar].PrevMember, {SALES})") + member("Four", formula) + member("Dbl", PROFIT)
    r = run(script, aw())[0]["Dbl"]
    assert "KEEPFILTERS" not in (r["dax"] or "")


def test_a_calculated_measure_over_an_assigned_measure_keeps_the_note():
    script = GP + member("Dbl", PROFIT) + (
        "SCOPE([Measures].[Internet Sales Amount], [Date].[Month Name].[Month Name].Members);\n    THIS = 5;\nEND SCOPE;\n")
    r = run(script, aw())[0]["Dbl"]
    assert "KEEPFILTERS" not in (r["dax"] or "")


@pytest.mark.parametrize("members,own", [
    ("{[Date].[Fiscal Year].&[2011], [Date].[Fiscal Year].&[2012]}", True),
    ("[Date].[Fiscal Year].[Fiscal Year].Members", True),
    ("Except([Date].[Fiscal Year].[Fiscal Year].Members, {[Date].[Fiscal Year].&[2012]})", True),
    ("[Date].[Fiscal].[Fiscal Year].Members", False),               # the whole hierarchy is replaced
    ("{[Date].[Fiscal].[Fiscal Year].&[2012]}", False),
])
@pytest.mark.parametrize("function", ["Sum", "Aggregate"])
def test_a_sum_over_members_holds_the_same(function, members, own):
    """measured: Sum({FY 2011, FY 2012}, S) on a row Q1 FY 2007 is Q1 of both years; the DAX showed both years"""
    r = dbl(f"{function}({members}, {SALES})", spec=aw())
    by = set().union(*held(r["dax"]).values())
    assert "Fiscal Week" in by and ("Fiscal Quarter" in by) is own


def test_a_sum_over_members_of_a_guarded_measure_gets_the_note():
    spec = aw()
    spec["measures"]["Internet Sales Amount"]["tests_filters"] = True
    r = dbl(f"Sum({{{FY}}}, {SALES})", spec=spec)
    assert "KEEPFILTERS" not in r["dax"] and any(BESIDE in n for n in r["notes"])


GUARD = "IF(NOT ISEMPTY('Date'), [Four])"


@pytest.mark.parametrize("formula,guarded", [
    (f"1 - [Measures].[Internet Total Product Cost] / {SALES}", True),
    (f"IIF({SALES} > 100000, 1, 2)", True), (f"CASE WHEN {SALES} > 1 THEN 1 ELSE 7 END", True), (f"{SALES} * 0 + 5", True),
    ("1 - [Measures].[Other]", True),
    (f"{SALES} - [Measures].[Internet Total Product Cost]", False), (f"[Measures].[Other] / {SALES}", False),
    (f"-({SALES} * 2)", False),
])
def test_no_member_left_is_an_empty_cell_for_every_formula(formula, guarded):
    """review, measured: 1 - cost / sales with FY 2012 on a row Q1 CY 2005 is empty in MD, the formula over no rows is 100 %"""
    script = member("Other", f"{SALES} * 2") + member("Four", formula) + member("Dbl", PROFIT)
    assert (GUARD in run(script, aw())[0]["Dbl"]["dax"]) is guarded


def test_the_row_a_member_replaces_does_not_narrow_what_stays():
    """review, measured: rows July, slicer Q1 and Q3 CY 2012: (CY 2012, March) is March, the DAX was blank"""
    r = dbl(f"({SALES}, [Date].[Calendar Year].&[2012], {MOY})", spec=aw())
    kept = re.findall(r"VAR Held\d+ = CALCULATETABLE\(VALUES\([^)]*\), REMOVEFILTERS\((.*?)\)\)", r["dax"])
    assert kept and all("'Date'[Month of Year]" in x and "'Date'[Calendar Year Key]" in x for x in kept)
    assert any("several members selected" in n for n in r["notes"])      # other shapes still differ, held-slicer-2026-12-28.txt
    all_ = dbl(f"({SALES}, [Date].[Fiscal Quarter].[All])", spec=aw())["dax"]      # replaces nothing
    assert re.search(r"VAR Held0 = VALUES\(", all_)


@pytest.mark.parametrize("path,stays", [
    ("[Date].[Fiscal Quarter].[All]", "Calendar Year Key"), ("[Date].[Fiscal Year].[All]", "Fiscal Quarter of Year"),
    ("[Date].[Fiscal].[All]", "Fiscal Week of Year Key"),
])
def test_the_all_member_leaves_what_is_beside_it_too(path, stays):
    """measured: [Fiscal Year].[All] on a row Q3 FY 2005 is Q3 of all years, [Fiscal Quarter].[All] on Q1 CY 2005 is that row"""
    h = held(dbl(f"({SALES}, {path})", spec=aw())["dax"])
    assert stays in h and "Fiscal Year Key" not in h


def test_the_parent_of_an_attribute_follows_the_same_rule():
    r = dbl(f"({SALES}, [Date].[Fiscal Quarter].CurrentMember.Parent)", spec=aw())
    assert "Calendar Year Key" in held(r["dax"]) and "ISFILTERED('Date'[Month Name])" in r["dax"]
    # a day sets attributes of its own, which MDX keeps: blank as before, not the total
    assert "&& NOT ((ISFILTERED('Date'[DateKey])" in r["dax"]


def test_the_parent_around_a_measure_that_navigates_stays_as_it_was():
    script = member("Four", f"({SALES}, [Date].[Calendar].PrevMember)") + member(
        "Dbl", "([Measures].[Four], [Date].[Fiscal Quarter].CurrentMember.Parent)")
    r = run(script, aw())[0]["Dbl"]
    assert "KEEPFILTERS" not in r["dax"] and "AtOrBelow" not in r["dax"] and any(BESIDE in n for n in r["notes"])


def test_three_all_members_in_one_tuple_do_not_multiply_the_branches():
    three = "[Date].[Month Name].[All], [Product].[Subcategory].[All], [Customer].[City].[All]"
    r = dbl(f"({SALES}, {three})", spec=aw())
    assert r["dax"].count("CALCULATE(") == 4 and any("also drops the attributes above it" in n for n in r["notes"])


def test_the_empty_cell_asks_every_dimension_of_the_tuple():
    """review, measured: a color without products of the category is empty in MD, 1 - a / b was 100 % there"""
    script = member("Four", f"1 - [Measures].[Internet Total Product Cost] / {SALES}") + member(
        "Dbl", f"([Measures].[Four], [Product].[Category].&[1], {FY})")
    assert "IF(NOT (ISEMPTY('Product') || ISEMPTY('Date')), [Four])" in run(script, aw())[0]["Dbl"]["dax"]


@pytest.mark.parametrize("value", [
    "VAR AtStore =\n    (ISINSCOPE('Store'[Store]))\nRETURN\n    DIVIDE([Quantity], [Other])", "'Store'[Quantity] + [Quantity]",
    "[Quantity]"])
def test_the_home_table_of_a_kpi_is_that_of_a_measure_not_of_a_column(value):
    """review: a KPI value with an All member starts with a level test now, the KPI was left out of the model"""
    from types import SimpleNamespace as N

    import apply_mdx_map
    store, sales = N(measures=[N(name="Store")]), N(measures=[N(name="Quantity")])
    assert apply_mdx_map.table_of_first_measure([store, sales], value) is sales
    assert apply_mdx_map.table_of_first_measure([store], value) is None


def test_a_set_that_names_a_member_twice_adds_it_twice():
    """MD adds 2 x FY 2012 (found by review, measured 2026-12-27); IN {2012, 2012} counted it once"""
    dax = dbl(f"Sum({{{FY}, [Date].[Fiscal Year].&[2011], {FY}, {FY}}}, {SALES})", spec=aw())["dax"]
    assert re.findall(r"IN (\{[^}]*\})", dax) == ["{2012, 2011}", "{2012}", "{2012}"]
    once = dbl(f"Sum({{{FY}, [Date].[Fiscal Year].&[2011]}}, {SALES})", spec=aw())["dax"]
    assert dax.count("CALCULATE(") == 3 * once.count("CALCULATE(")
    assert dbl(f"Aggregate({{{FY}, {FY}}}, {SALES})", spec=aw())["dax"].count("CALCULATE(") == 2 * once.count("CALCULATE(")


def test_except_drops_the_repetition():
    dax = dbl(f"Sum(Except({{{FY}, {FY}, [Date].[Fiscal Year].&[2011]}}, {{[Date].[Fiscal Year].&[2011]}}), {SALES})", spec=aw())["dax"]
    assert re.findall(r"IN (\{[^}]*\})", dax) == ["{2012}"]
