"""Assignments to a level with attributes beside it on rows, and the guard IsEmpty(<shifted member>) outside plain measures.

Measured 2026-12-28 (docs/measurements/level-assignment-2026-12-28.txt). SCOPE([Product].[Category].[Category].Members): a color
on rows kept the previous step of the measure, MD assigns the cells of every category beside it and adds them up. In a
calculation item the guard without a measure asks for the value of the item itself in that period, not of the selected measure.
"""
import copy
import json
import os
import re

import pytest

from test_freeze_calculated import PLAIN, Q, member, run
from test_utility_scope import convert, flat, item, scope

import mdx_map

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
    AW = json.load(f)
CAL = "[Date].[Calendar]"
QUARTER_BACK = f"ParallelPeriod({CAL}.[Quarter], 1, {CAL}.CurrentMember)"
GUARD = f"IIF(IsEmpty({QUARTER_BACK}), 0, 1)"


def level(target, value="[Measures].[Reseller Order Quantity] * 2"):
    """(DAX of the step, its notes) of one assignment to Reseller Sales Amount on Adventure Works"""
    res = mdx_map.map_script(copy.deepcopy(AW), "CALCULATE;\n" + scope(value, "[Measures].[Reseller Sales Amount]", target))
    steps = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps")
    (chain,) = steps.values()
    step = chain["steps"][-1]
    return step["dax"], " ".join(step["notes"])


def kept(dax):
    """The columns whose filters stay when the rows of a granularity member are counted."""
    (columns,) = set(re.findall(r"ALLEXCEPT\('\w+', ([^()]*)\), TREATAS", dax))
    return set(columns.split(", "))


def test_a_filter_beside_the_level_does_not_put_the_cell_below_it():
    columns = kept(level("[Product].[Category].[Category].Members")[0])
    assert {"'Product'[Color]", "'Product'[Model Name]"} <= columns
    assert not {"'Product'[Category]", "'Product'[Subcategory]", "'Product'[Product]", "'Product'[ProductKey]"} & columns


def test_an_attribute_above_the_level_is_not_ignored():
    columns = kept(level("[Product].[Subcategory].[Subcategory].Members")[0])
    assert "'Product'[Color]" in columns and "'Product'[Category]" not in columns


def test_the_date_column_always_counts():
    """a period-to-date or a date range filters it: a part of a month lies below the month"""
    dax, notes = level("[Date].[Month Name].[Month Name].Members")
    columns = kept(dax)
    assert f"'Date'[{AW['date']['column']}]" not in columns and "'Date'[Day Name]" in columns
    assert "through a time shift" in notes


def test_a_constant_on_a_level_names_the_unknown_member():
    assert "unknown member" in level("[Product].[Category].[Category].Members", "7")[1]
    assert "unknown member" not in level("[Product].[Category].[Category].Members")[1]
    assert "unknown member" not in level("[Product].[Category].[Category].Members", "[Measures].[Reseller Sales Amount] * 2")[1]
    guarded = "IIF(IsEmpty([Measures].[Reseller Order Quantity]), 7, 7)"
    assert "unknown member" in level("[Product].[Category].[Category].Members", guarded)[1]


def test_a_constant_on_members_above_the_key_names_it_too():
    assert "unknown member" in level("[Product].[Color].&[Black]", "5")[1]


def test_a_constant_in_an_item_on_a_level_names_the_unknown_member():
    items, _, _ = convert(item(2, "7", Q, "[Store].[Region].[Region].Members"))
    assert any("unknown member" in n for n in items["Prior Year"]["notes"])


def test_an_item_with_one_statement_asks_about_the_calendar():
    items, _, reason = convert(item(2, GUARD, Q))
    assert not reason.strip(" |")
    dax = items["Prior Year"]["dax"]
    assert "ISEMPTY(DATEADD(" in dax and "ISBLANK(" not in dax     # not the selected measure a quarter back


@pytest.mark.parametrize("script", [
    item(2, f"IIF(IsEmpty({QUARTER_BACK}), NULL, 1)", Q),                                  # MD: empty everywhere
    item(2, f"IIF(IsEmpty(({QUARTER_BACK})), NULL, 1)", Q),                                # parentheses are no way out
    item(2, f"IIF(IsEmpty({CAL}.CurrentMember.Parent), 0, 1)", Q),
    item(2, "7", Q) + item(2, GUARD, Q),                                                   # two statements: not measured
    item(2, GUARD, Q, "[Date].[Year].&[2025]")])
def test_an_item_the_guard_cannot_follow_is_refused(script):
    items, _, reason = convert(script)
    assert items is None and "value of the assigned cell" in reason


def test_parentheses_around_the_shifted_member_change_nothing():
    plain, wrapped = (convert(item(2, f"IIF(IsEmpty({x}), 0, 1)", Q))[0]["Prior Year"]["dax"]
                      for x in (QUARTER_BACK, f"({QUARTER_BACK})"))
    assert flat(plain) == flat(wrapped)


@pytest.mark.parametrize("more", [f"FREEZE([Measures].[Four]);\n", f"SCOPE([Measures].[Four]);\n    FREEZE(THIS);\nEND SCOPE;\n"])
def test_a_frozen_measure_with_the_guard_says_why(more):
    r = run(member("Four", GUARD) + more, copy.deepcopy(PLAIN))[0]["Four"]
    assert r["dax"] is None and "FREEZE" in r["reason"] and "value of the cell in that period" in r["reason"]


BUSINESS = "[Reseller].[Business Type].[Business Type].Members"


def arguments(dax):
    """What ALLEXCEPT keeps beside the table it clears."""
    (table, kept_) = set(re.findall(r"ALLEXCEPT\('(\w+)', ([^()]*)\), TREATAS", dax)).pop()
    return table, set(kept_.split(", "))


def test_a_table_that_filters_the_dimension_keeps_its_filters():
    """a country of the reference dimension on rows: REMOVEFILTERS of 'Reseller' would drop it on one side only"""
    table, kept_ = arguments(level(BUSINESS)[0])
    assert table == "Reseller" and "'Geography'" in kept_ and "'Reseller'[Product Line]" in kept_


def test_the_filtering_tables_are_followed_further():
    spec = copy.deepcopy(AW)
    spec["table_rels"] += [["Geography", "Sales Territory"]]
    res = mdx_map.map_script(spec, "CALCULATE;\n" + scope("7", "[Measures].[Reseller Sales Amount]", BUSINESS))
    (chain,) = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps").values()
    assert {"'Geography'", "'Sales Territory'"} <= arguments(chain["steps"][-1]["dax"])[1]


def test_attributes_of_the_dimension_in_a_filtering_table_are_judged_one_by_one():
    spec = copy.deepcopy(AW)
    attrs = spec["dimensions"]["Reseller"]["attributes"]
    attrs["Home City"] = dict(attrs["Business Type"], table="Geography", column="City", key_column="City", sort_column=None,
                              below=[])
    attrs["Home Zip"] = dict(attrs["Home City"], column="Postal Code", key_column="Postal Code")
    attrs["Business Type"] = dict(attrs["Business Type"], below=attrs["Business Type"]["below"] + ["Postal Code"])
    res = mdx_map.map_script(spec, "CALCULATE;\n" + scope("7", "[Measures].[Reseller Sales Amount]", BUSINESS))
    (chain,) = next(r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps").values()
    kept_ = arguments(chain["steps"][-1]["dax"])[1]
    assert "'Geography'[City]" in kept_ and not {"'Geography'", "'Geography'[Postal Code]"} & kept_


@pytest.mark.parametrize("value", [
    QUARTER_BACK, f"{QUARTER_BACK} * 2", f"IIF(IsEmpty({QUARTER_BACK} + 0), 0, 1)", f"IIF({QUARTER_BACK} = 0, 0, 1)",
    f"CoalesceEmpty({QUARTER_BACK}, 0)", f"IIF(IsEmpty(IIF(1 = 1, {QUARTER_BACK}, NULL)), 0, 1)",
    f"Int({CAL}.CurrentMember.PrevMember)"])
def test_an_item_that_reads_a_shifted_member_is_refused(value):
    items, _, reason = convert(item(2, value, Q))
    assert items is None and "without a member of [Period View]" in reason


@pytest.mark.parametrize("value", [
    f"IIF(IsEmpty({QUARTER_BACK}), 0, 1)", f"({QUARTER_BACK}, [Period View].[Period View].&[1])",
    f"IIF(IsEmpty(({QUARTER_BACK}, [Period View].[Period View].&[1])), 0, 1)"])
def test_the_guard_and_a_named_member_still_convert(value):
    items, _, reason = convert(item(2, value, Q))
    assert items is not None and "without a member of" not in reason


@pytest.mark.parametrize("value", [
    "[Measures].[Reseller Order Quantity] + 5", "CoalesceEmpty([Measures].[Reseller Order Quantity], 0)",
    "IIF([Measures].[Reseller Order Quantity] > 0, 1, NULL)", "[Measures].[Reseller Sales Amount] + 5"])
def test_a_value_over_empty_measures_names_the_unknown_member(value):
    assert "unknown member" in level("[Product].[Category].[Category].Members", value)[1]


@pytest.mark.parametrize("value", [
    "[Measures].[Reseller Order Quantity] * 5", "[Measures].[Reseller Order Quantity] + [Measures].[Reseller Sales Amount]"])
def test_a_value_empty_without_data_has_no_note(value):
    assert "unknown member" not in level("[Product].[Category].[Category].Members", value)[1]
