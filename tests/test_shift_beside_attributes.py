"""A time shift or a period-to-date with attributes of the date dimension beside the hierarchy (day name, day of month).

`([Sales], ParallelPeriod(year, 1, CurrentMember))` on the row "April 2013, Monday": MDX reads the Mondays of April 2012.
DATEADD moved the dates of the Mondays of 2013, which are Sundays in 2012, and DATESYTD returned the whole period without the
day (95 and 632 rows of 3 863 on Adventure Works). Measured on both engines: shift-date-attribute-2026-12-30.txt,
tools/shift_probe.py, tools/parent_child_probe.py level-date-*.
"""
import json
import os
import re

import pytest

from test_all_member_in_tuple import aw

import mdx_map  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
S, CUR = "[Measures].[Internet Sales Amount]", "[Date].[Calendar].CurrentMember"
BACK = f"ParallelPeriod([Date].[Calendar].[Calendar Year], 1, {CUR})"
NOTE = "MDX moves the member of [Calendar]"
BESIDE = "FilteredBesideCalendar"


def dax(text, mode="measure", spec=None, **options):
    return mdx_map.translate(dict(spec or aw(), **options), text, mode)


def variables(text):
    """{name: expression} of the VARs of the measure, on one line each."""
    parts = re.split(r"^(?:VAR (\w+) =|RETURN)$", text, flags=re.M)
    return {n: " ".join(x.split()) for n, x in zip(parts[1::2], parts[2::2]) if n}


def kept(text):
    """The filters that stay beside the shifted period."""
    return [x for n, x in variables(text).items() if n.startswith("Kept")]


@pytest.mark.parametrize("text, date_function", [
    (f"({S}, {BACK})", "DATEADD('Date'[Date ValueColumn], -1, YEAR)"),
    (f"({S}, {CUR}.PrevMember)", "DATEADD('Date'[Date ValueColumn], -1, MONTH)"),
    (f"Sum(YTD({CUR}), {S})", "DATESYTD('Date'[Date ValueColumn])"),
    (f"Sum(QTD({CUR}), {S})", "DATESQTD('Date'[Date ValueColumn])"),
    (f"Sum(YTD({BACK}), {S})", "DATESYTD(DATEADD('Date'[Date ValueColumn], -1, YEAR))")])
def test_the_period_moves_without_the_day_name_and_the_day_name_stays(text, date_function):
    out, tr = dax(text)
    flat = " ".join(out.split())
    # the period is taken by the filters of the hierarchy alone
    assert f"CALCULATETABLE({date_function}, ALLEXCEPT('Date', 'Date'[Calendar Year]," in flat
    assert not re.search(r"ALLEXCEPT\('Date', 'Date'\[Calendar Year\][^)]*Day Name", flat)
    # what the row says about the day is applied to it; no condition, a day name never goes with a month
    day = [x for x in kept(out) if "'Date'[Day Name Key]" in x]
    assert day and all(x == "CALCULATETABLE(VALUES('Date'[Day Name Key]), "
                       "ALLEXCEPT('Date', 'Date'[Day Name], 'Date'[Day Name Key]))" for x in day)
    # without such an attribute the expression is the one before
    assert re.search(rf"IF\({BESIDE}, .*, CALCULATE\(\[Internet Sales Amount\], {re.escape(date_function)}\)\)", flat)
    assert any(NOTE in n and "[Day Name]" in n for n in tr.notes)


def test_an_attribute_above_the_level_goes_with_the_member():
    out = dax(f"({S}, {BACK})")[0]
    month, = [x for x in kept(out) if "'Date'[Month of Year Key]" in x]
    assert "CurrentIsMonthName || 'Date'[Month of Year Key] IN Kept" in month and "CurrentIsCalendarQuarter" not in month
    fiscal, = [x for x in kept(out) if "'Date'[Fiscal Year Key]" in x]     # above a quarter, beside a calendar year
    assert "CurrentIsCalendarQuarter || CurrentIsMonthName || 'Date'[Fiscal Year Key] IN Kept" in fiscal


def test_a_week_goes_and_leaves_its_week_of_the_year():
    out = dax(f"({S}, {BACK})")[0]
    week, = [x for x in kept(out) if "'Date'[Calendar Week of Year Key]" in x]
    assert week.startswith("CALCULATETABLE(VALUES('Date'[Calendar Week of Year Key]), ALLEXCEPT(") and "'Date'[Calendar Week Key]" in week
    assert not any("VALUES('Date'[Calendar Week Key])" in x for x in kept(out))


def test_a_date_decides_every_attribute():
    v = variables(dax(f"({S}, {BACK})")[0])
    assert v[BESIDE].startswith("NOT CurrentIsDate && ")
    # by the hierarchy alone: day 45 of a year that another shift already moved is one date, its level is still the year
    assert re.match(r"\(AtDate && CALCULATE\(HASONEVALUE\('Date'\[DateKey\]\), ALLEXCEPT\(", v["CurrentIsDate"])


@pytest.mark.parametrize("day", ["[Date].[Day Name].&[2]", "[Date].[Day Name].[All Periods]"])
def test_an_attribute_the_tuple_names_does_not_stay(day):
    out = dax(f"({S}, {BACK}, {day})")[0]
    assert not any("Day Name" in x for x in kept(out)) and any("[Day of Month]" in x for x in kept(out))


def test_the_guard_of_a_calculated_measure_looks_at_the_period_alone():
    out = " ".join(dax("([Measures].[Internet Gross Profit], " + BACK + ")")[0].split())
    assert f"IF({BESIDE}, IF(ISEMPTY(MovedPeriod), BLANK(), CALCULATE(" in out


def test_a_calculation_item_has_it_too():
    out = dax(f"([Measures].CurrentMember, {BACK})", "calc_item")[0]
    assert BESIDE in out and any("[Day Name Key]" in x for x in kept(out))


def test_the_goal_that_asks_for_itself_has_it_in_every_year():
    out = " ".join(dax(f"Case When IsEmpty({BACK}) Then {S} Else 1.1 * ({S}, {BACK}) End")[0].split())
    assert re.search(r"RETURN IF\(FilteredBesideCalendar, IF\(ISEMPTY\(CALCULATETABLE\(DATEADD\('Date'\[Date ValueColumn\], -NthBack", out)


def test_nothing_changes_without_an_attribute_beside_the_hierarchy():
    with open(os.path.join(HERE, "fixtures", "scope-demo-spec.json"), encoding="utf-8") as f:
        spec = json.load(f)
    out, tr = dax(f"([Measures].[Quantity], ParallelPeriod([Date].[Calendar].[Year], 1, {CUR}))", spec=spec)
    assert "ALLEXCEPT" not in out and "CALCULATE([Quantity], DATEADD('Date'[Date ValueColumn], -1, YEAR))" in out
    assert not any(NOTE in n for n in tr.notes)


def test_the_hierarchy_order_needs_nothing():
    out, tr = dax(f"({S}, {BACK})", time_shift="positional")
    assert BESIDE not in out and not any(NOTE in n for n in tr.notes)


def test_the_note_names_the_weeks_that_stay_blank():
    note, = [n for n in dax(f"({S}, {BACK})")[1].notes if NOTE in n]
    assert "[Calendar Week] on rows without a level of the hierarchy beside it gives blank" in note


SETS = """CREATE SET CURRENTCUBE.[Weekend] AS {[Date].[Day Name].&[1], [Date].[Day Name].&[7]};
CREATE SET CURRENTCUBE.[Spring] AS {[Date].[Month of Year].&[3], [Date].[Month of Year].&[4]};
CREATE SET CURRENTCUBE.[Two Years] AS {[Date].[Calendar Year].&[2012], [Date].[Calendar Year].&[2013]};
"""


def in_a_script(statements, text, spec=None):
    results = mdx_map.map_script(spec or aw(), f"CALCULATE;\n{statements}CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {text};")
    return next(r for r in results if r["object"] == "[Measures].[Dbl]")["dax"]


def test_the_flag_of_a_named_set_is_read_as_its_attribute():
    """[Weekend] in a slicer is a filter on the flag column alone; it was lost beside a shift (review of 2026-12-30)."""
    out = in_a_script(SETS, f"({S}, {BACK})")
    v = variables(out)
    assert v["KeptDayName"].endswith("ALLEXCEPT('Date', 'Date'[Day Name], 'Date'[Day Name Key], 'Date'[Weekend]))")
    assert "ALLEXCEPT('Date', 'Date'[Month of Year], 'Date'[Month of Year Key], 'Date'[Spring])" in v["KeptMonthOfYear"]
    period = v["MovedPeriod"]       # years of the hierarchy: with the period
    assert "'Date'[Two Years]" in period and "'Date'[Weekend]" not in period and "'Date'[Spring]" not in period
    assert "'Date'[Two Years]" in v[BESIDE] and "'Date'[Weekend]" not in v[BESIDE]


def test_a_set_that_gets_another_column_name_keeps_it():
    out = in_a_script("CREATE SET CURRENTCUBE.[Day Name] AS {[Date].[Day Name].&[1]};\n", f"Sum(YTD({CUR}), {S})")
    assert "'Date'[Day Name (2)]" in variables(out)["KeptDayName"]


def test_the_level_column_of_a_ragged_hierarchy_is_read_as_its_level():
    spec = aw()
    spec["dimensions"]["Date"]["attributes"]["Calendar Quarter"]["level_columns"] = ["Calendar - Calendar Quarter Level"]
    v = variables(dax(f"({S}, {BACK})", spec=spec)[0])
    assert "'Date'[Calendar - Calendar Quarter Level]" in v["MovedPeriod"] and "'Date'[Calendar - Calendar Quarter Level]" in v[BESIDE]


def date_key(days):
    """The key of the date dimension is the date itself; `days`: the hierarchy has a level of days."""
    spec = aw()
    dim, was = spec["dimensions"]["Date"], spec["date"]["column"]
    key = next(a for a in dim["attributes"].values() if a["usage"] == "Key")
    key["value_column"] = None
    for role in [spec["date"], *(spec.get("date_roles") or {}).values()]:
        assert role["column"] == was
        role["column"] = key["key_column"]
    if not days:
        dim["hierarchies"]["Calendar"]["levels"].pop()
    return spec


@pytest.mark.parametrize("days", [True, False])
@pytest.mark.parametrize("text", [f"({S}, {BACK})", f"Sum(YTD({CUR}), {S})", f"({S}, {CUR}.PrevMember)"])
def test_no_column_twice_when_the_date_is_the_key(days, text):
    for cols in re.findall(r"(?:ALLEXCEPT|REMOVEFILTERS)\(([^()]*)\)", dax(text, spec=date_key(days))[0]):
        cols = cols.split(", ")
        assert len(cols) == len(set(cols))


def test_a_period_left_on_the_key_is_no_single_day():
    """A hierarchy without days, the date as the key: the period of an outer shift filters the key too."""
    v = variables(dax(f"Sum(YTD({CUR}), {S})", spec=date_key(False))[0])
    assert re.match(r"\(\(ISFILTERED\('Date'\[Date\]\) \|\| ISFILTERED\('Date'\[DateKey\]\)\) && CALCULATE\(HASONEVALUE\('Date'\[DateKey\]\)",
                    v["CurrentIsDate"])
    assert "'Date'[DateKey]" in v["MovedPeriod"] and "'Date'[DateKey]" in v[BESIDE]


def test_the_notes_name_the_filter_they_cannot_keep():
    for text in (f"({S}, {BACK})", f"Sum(YTD({CUR}), {S})"):
        assert any("added to" in n and "after the conversion" in n and "does not reach" in n for n in dax(text)[1].notes)


def test_a_distinct_count_says_that_it_can_be_slow():
    slow = "is a distinct count"
    assert any(slow in n for n in dax(f"([Measures].[Customer Count], {BACK})")[1].notes)
    assert not any(slow in n for n in dax(f"({S}, {BACK})")[1].notes)
