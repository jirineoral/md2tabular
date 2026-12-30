"""A member that sets the year, and `.Parent`, read a period back by another measure.

DATEADD and DATESYTD leave the shifted period as one filter on the typed date column. `([Quantity], [Date].[Year].&[2024])`
kept that filter, so a reader one year back got the overlap of 2023 and 2024: blank, where MDX shows 2024. `.Parent` kept
it too and returned the member itself. Found in the generated DAX 2026-12-24, variants `yd-*` in tools/freeze_probe.py.
"""
import copy
import re

import pytest

from test_all_member_in_tuple import aw, dbl
from test_freeze_calculated import Q
from test_freeze_outside_scope import PLAIN

TYPED = "'Date'[Date ValueColumn]"
NOTE = "does not replace every attribute"
SALES = "[Measures].[Internet Sales Amount]"


def cleared(dax):
    """The column lists of every REMOVEFILTERS."""
    return re.findall(r"REMOVEFILTERS\(([^)]*)\)", dax)


@pytest.mark.parametrize("path", ["[Date].[Year].&[2024]", "[Date].[Calendar].[Year].&[2024]", "[Date].[Quarter].&[20241]",
                                  "[Date].[Month].&[202403]"])
def test_a_member_that_sets_the_year_replaces_the_shifted_period(path):
    r = dbl(f"({Q}, {path})")
    assert all(TYPED in c for c in cleared(r["dax"])) and cleared(r["dax"])
    assert not any(NOTE in n for n in r["notes"])


@pytest.mark.parametrize("path", ["[Date].[Day of Week].&[1]", "[Date].[Month of Year].&[3]", "[Date].[Fiscal Year].&[2008]"])
def test_a_member_without_the_calendar_year_keeps_the_period_and_says_so(path):
    r = dbl(f"({SALES}, {path})", spec=aw())
    assert TYPED not in r["dax"] and any(NOTE in n for n in r["notes"])


@pytest.mark.parametrize("path", ["[Date].[Calendar Year].&[2008]", "[Date].[Calendar Week].&[20071]"])
def test_the_period_stays_where_the_model_has_other_calendar_attributes(path):
    """review: a fiscal shift with a calendar year, or [Month of Year] on rows, was right and became the whole year"""
    r = dbl(f"({SALES}, {path})", spec=aw())
    assert TYPED not in r["dax"] and any("the date column, which stays" in n.replace("\n", " ") for n in r["notes"])


@pytest.mark.parametrize("path", ["[Date].[Calendar].[All]", "[Date].[Calendar Year].[All]", "[Date].[Fiscal].[All]",
                                  "[Date].[Fiscal Year].[All]", "[Date].[Fiscal Weeks].[All]"])
def test_all_of_a_calendar_with_the_year_drops_the_period_and_says_when_that_is_too_high(path):
    """review: with the period kept, a share of the total read a year back was always 100 %"""
    r = dbl(f"({SALES}, {path})", spec=aw())
    assert all(TYPED in c for c in cleared(r["dax"])) and any("the total is too high" in n for n in r["notes"])


@pytest.mark.parametrize("types", [("FiscalYears", "FiscalQuarters", "FiscalMonths"), ("Regular",) * 3])
@pytest.mark.parametrize("path", ["[Date].[Calendar].[All]", "[Date].[Calendar].CurrentMember.Parent"])
def test_all_of_the_only_calendar_drops_the_period_whatever_the_type_of_its_year(types, path):
    """review: only the type Years counted, so a share in a fiscal calendar read a year back was always 100 %"""
    spec = copy.deepcopy(PLAIN)
    for name, kind in zip(("Year", "Quarter", "Month"), types):
        spec["dimensions"]["Date"]["attributes"][name]["type"] = kind
    r = dbl(f"({Q}, {path})", spec=spec)
    assert cleared(r["dax"]) and all(TYPED in c for c in cleared(r["dax"]))
    assert not any("the total is too high" in n or "a part of the calendar only" in n for n in r["notes"])


def test_the_parent_of_the_year_is_the_all_member():
    """the top branch of .Parent clears the same as [All]; the branches below keep the period"""
    spec = aw()
    top = dbl(f"({SALES}, [Date].[Calendar Year].CurrentMember.Parent)", spec=spec)
    assert cleared(top["dax"]) and all(TYPED in c for c in cleared(top["dax"]))
    assert any("the total is too high" in n for n in top["notes"])
    lists = cleared(dbl(f"({SALES}, [Date].[Calendar].CurrentMember.Parent)", spec=spec)["dax"])
    assert sum(TYPED in c for c in lists) == 1 and len(lists) > 1


def test_one_note_per_hierarchy_for_parent():
    notes = dbl(f"({SALES}, [Date].[Calendar].CurrentMember.Parent)", spec=aw())["notes"]
    assert sum("share of the parent is 100 %" in n for n in notes) == 1
    assert sum("the total is too high" in n for n in notes) == 1


def test_the_note_alone_does_not_change_the_class():
    assert dbl(f"({SALES}, [Date].[Day of Week].&[1])", spec=aw())["status"] == "converted"


def test_no_note_without_date_functions():
    spec = dict(aw(), time_shift="positional")
    for path in ("[Date].[Calendar Year].&[2008]", "[Date].[Calendar].[All]", "[Date].[Month of Year].[All]",
                 "[Date].[Calendar].CurrentMember.Parent"):
        notes = dbl(f"({SALES}, {path})", spec=spec)["notes"]
        assert not any(NOTE in n or "a part of the calendar only" in n for n in notes), path


def test_parent_keeps_its_key_when_the_date_is_the_key_column():
    spec = copy.deepcopy(PLAIN)
    spec["date"]["column"] = "DateKey"
    for role in (spec.get("date_roles") or {}).values():
        role["column"] = "DateKey"
    spec["dimensions"]["Date"]["attributes"]["Date"]["value_column"] = None
    assert "VALUES('Date'[Quarter Key])" in dbl(f"({Q}, [Date].[Calendar].CurrentMember.Parent)", spec=spec)["dax"]


def test_parent_clears_the_shifted_period_and_keeps_the_key_of_the_parent():
    """the key, because the date column held the year: VALUES of a name such as "Q1" alone would match every year"""
    dax = dbl(f"({Q}, [Date].[Calendar].CurrentMember.Parent)")["dax"]
    assert len(cleared(dax)) == 4 and all(TYPED in c for c in cleared(dax))
    for level in ("Month", "Quarter", "Year"):
        assert f"VALUES('Date'[{level}]), VALUES('Date'[{level} Key])" in dax


@pytest.mark.parametrize("path, above", [("[Date].[Month]", ("Quarter", "Year")), ("[Date].[Quarter]", ("Year",)),
                                         ("[Store].[Store]", ("Region",)), ("[Product].[Product]", ("Category",))])
def test_parent_of_an_attribute_is_the_total_also_beside_the_attributes_above_it(path, above):
    """measured 2026-12-25, variants pa-*: on rows Year x Month MDX shows the grand total, not the year"""
    r = dbl(f"({Q}, {path}.CurrentMember.Parent)")
    (columns,) = cleared(r["dax"])
    assert all(f"[{a}]" in columns and f"[{a} Key]" in columns for a in above)
    assert (TYPED in columns) == ("[Date]" in path) and not any(NOTE in n for n in r["notes"])


def test_parent_in_a_hierarchy_keeps_the_levels_above():
    lists = cleared(dbl(f"({Q}, [Store].[Geography].CurrentMember.Parent)")["dax"])
    assert ["[Region]" in c for c in lists] == [False, True]


def test_the_fiscal_parents():
    """the fiscal quarter has no calendar year above it: its parent keeps the period of a date function, with a note"""
    r = dbl(f"({SALES}, [Date].[Fiscal].CurrentMember.Parent)", spec=aw())
    assert any(NOTE in n for n in r["notes"])


@pytest.mark.parametrize("path", ["[Store].[Region].&[1]", "[Store].[Geography].CurrentMember.Parent"])
def test_other_dimensions_do_not_change(path):
    r = dbl(f"({Q}, {path})")
    assert "ValueColumn" not in r["dax"] and " Key])" not in "".join(re.findall(r"VALUES\([^)]*\)\)", r["dax"]))
    assert not any(NOTE in n for n in r["notes"])
