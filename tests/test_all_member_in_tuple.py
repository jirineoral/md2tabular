"""`[Dim].[Hierarchy].[All]` in an expression is the All member, not a member named All.

The converter wrote `'Store'[Store] = "All"`, which no row matches: a blank cell where MD shows the total
(measured 2026-12-24: 40 716 at the grand total, 42 of 50 rows differ). The same for the name the project gives the
All member. Names inside a level (`[Store].[Store].[Store].[All]`) stay names.
"""
import copy
import json
import os
import re

import pytest

from test_freeze_calculated import Q, S, assign, member, run
from test_freeze_outside_scope import PLAIN, ROOT, SPEC, STORE
import mdx_map  # noqa: E402  (the path is set by the modules above)

GEOGRAPHY = "[Store].[Geography]"
CLEARS_STORE = re.compile(r"REMOVEFILTERS\([^)]*'Store'\[Store\]")


def named(name="All Stores"):
    """The demo model with a name of its own for the All members of Store."""
    spec = copy.deepcopy(PLAIN)
    spec["dimensions"]["Store"]["all_member"] = name
    spec["dimensions"]["Store"]["hierarchies"]["Geography"]["all_member"] = name
    return spec


def aw():
    with open(os.path.join(ROOT, "tests", "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
        return json.load(f)


def dbl(expression, script="", spec=PLAIN):
    return run(member("Dbl", expression) + script, spec)[0]["Dbl"]


@pytest.mark.parametrize("path", [f"{STORE}.[All]", f"{STORE}.[all]", f"{GEOGRAPHY}.[All]"])
def test_all_in_a_tuple_clears_the_hierarchy(path):
    r = dbl(f"({Q}, {path})")
    assert r["status"] == "converted" and '"all' not in r["dax"].lower(), r["dax"]
    assert CLEARS_STORE.search(r["dax"])
    assert r["dax"] == dbl(f"({Q}, {path.rsplit('.', 1)[0]}.[(All)].[All])")["dax"]    # the form that always worked


def test_share_of_the_total_divides_by_the_total():
    dax = dbl(f"{Q} / ({Q}, {STORE}.[All])")["dax"]
    assert dax.count("REMOVEFILTERS") == 2 and '"All"' not in dax       # at a store or below, and above it
    assert dbl(f"{Q} / ({Q}, {STORE.replace('[Store].[Store]', '[Store].[Region]')}.[All])")["dax"].count("REMOVEFILTERS") == 1


@pytest.mark.parametrize("path", [f"{STORE}.[All Stores]", f"{GEOGRAPHY}.[All Stores]"])
def test_the_name_the_project_gives_the_all_member(path):
    assert CLEARS_STORE.search(dbl(f"({Q}, {path})", spec=named())["dax"])


def test_a_member_of_that_name_is_still_a_member():
    assert '"All Stores"' in dbl(f"({Q}, {STORE}.[All Stores])")["dax"]                 # no such All member here
    assert '"All"' in dbl(f"({Q}, {STORE}.[Store].[All])")["dax"]                       # a member of the level


def test_all_as_a_value_is_the_current_measure_at_the_total():
    _, steps = run(assign(f"{Q}, {STORE}.&[1]", f"({S}, {STORE}.[All])"))
    assert steps and '"All"' not in str(steps)


@pytest.mark.parametrize("path", [f"{STORE}.[All]", f"{STORE}.[(All)].[All]"])
def test_no_all_member_without_aggregation(path):
    spec = copy.deepcopy(PLAIN)
    spec["dimensions"]["Store"]["attributes"]["Store"]["is_aggregatable"] = False
    r = dbl(f"({Q}, {path})", spec=spec)
    assert r["status"] == "manual" and "no All member" in r["reason"]


def test_all_of_a_parent_child_hierarchy():
    """MD drops the member and the key, a title or a gender stays (measured on Adventure Works, 2026-12-25): the whole
    table was cleared, so a share by title was a share of everybody"""
    r = dbl("([Measures].[Amount], [Employee].[Employees].[All Employees])", spec=aw())
    cleared = r["dax"][r["dax"].index("REMOVEFILTERS("):]
    assert r["status"] == "converted" and "REMOVEFILTERS('Employee')" not in r["dax"]
    for column in ("Employee", "EmployeeKey", "Employee Sort", "Employees Path", "Employee Level 01", "Employee Level 06"):
        assert f"'Employee'[{column}]" in cleared, column
    assert "Title" not in cleared and "Gender" not in cleared


def test_all_of_a_parent_child_hierarchy_without_aggregation():
    assert dbl("([Measures].[Amount], [Account].[Accounts].[All])", spec=aw())["status"] == "manual"


@pytest.mark.parametrize("path", ["[Date].[Calendar].[All]", "[Date].[Calendar].[(All)].[All]", "[Date].[Year].[All]"])
def test_all_of_the_date_also_clears_the_filter_of_a_date_function(path):
    """a share read a year back: DATEADD filters the typed date column only, the denominator was the same year"""
    assert "'Date'[Date ValueColumn]" in dbl(f"{Q} / ({Q}, {path})")["dax"].split("REMOVEFILTERS")[1]


@pytest.mark.parametrize("path", ["[Date].[Date].[All]", "[Date].[Month].[All]"])
def test_all_of_a_part_of_the_calendar_keeps_the_period_of_a_date_function(path):
    """DATEADD leaves the date column as the only filter of the year: clearing it would divide by all years"""
    r = dbl(f"{Q} / ({Q}, {path})")
    below, above = re.findall(r"REMOVEFILTERS\(([^)]*)\)", r["dax"])
    # on a row of the month MDX drops the year too, shifted or not; on a row of the year it stays (measured, pa-all-*)
    assert "'Date'[Date ValueColumn]" in below and "'Date'[Year]" in below
    assert "'Date'[Date ValueColumn]" not in above and "'Date'[Year]" not in above


def test_the_projects_name_of_a_missing_all_member_is_refused():
    r = dbl("([Measures].[Internet Sales Amount], [Destination Currency].[Destination Currency]."
            "[All Destination Currencies])", spec=aw())
    assert r["status"] == "manual" and "no All member" in r["reason"]


def test_the_all_level_in_any_case_and_only_with_its_own_member():
    want = dbl(f"({Q}, {STORE}.[All])")["dax"]
    assert dbl(f"({Q}, {STORE}.[(all)])")["dax"] == dbl(f"({Q}, {STORE}.[(all)].[all])")["dax"] == want
    assert dbl(f"({Q}, {STORE}.[(All)].[Prague])")["status"] == "manual"


@pytest.mark.parametrize("name", ["[All]", "[(All)].[All]", "[(all)].[All]"])
def test_a_scope_at_a_missing_all_member_is_refused(name):
    assert not run(f"SCOPE({Q}, [Version].[Version].{name});\n    THIS = 7;\nEND SCOPE;\n")[1]


def test_a_level_of_the_same_name_comes_first():
    script = f"SCOPE({Q}, {STORE}.[Store]);\n    THIS = 7;\nEND SCOPE;\n"
    assert str(run(script, named("Store"))[1]) == str(run(script)[1])
    total = f"Sum({STORE}.[Store].Members, {Q})"
    assert dbl(total, spec=named("Store"))["dax"] == dbl(total)["dax"]


def test_all_is_the_all_member_also_when_the_project_renames_it():
    """measured: MD resolves [All], [(All)].[All] and the name of the project (probe variants al-renamed-*)"""
    want = dbl(f"({Q}, {STORE}.[All])")
    for path in ("[All]", "[(All)].[All]", "[All Stores]", "[(All)].[All Stores]"):
        got = dbl(f"({Q}, {STORE}.{path})", spec=named())
        assert (got["dax"], got["status"], got["notes"]) == (want["dax"], want["status"], want["notes"]), path


def test_an_assignment_at_the_total_may_read_its_own_cell():
    _, steps = run(assign(f"{Q}, {STORE}.[All]", f"({Q}, {STORE}.[All]) * 2"))
    assert steps and '"All"' not in str(steps)


@pytest.mark.parametrize("expression", [
    f"IIF({STORE}.CurrentMember IS {STORE}.[All], {Q}, 0)",       # compared the name with "All"
    f"Sum({{{STORE}.[All], {STORE}.&[1]}}, {Q})",
])
def test_unmeasured_uses_of_all_are_refused(expression):
    assert dbl(expression)["status"] == "manual"


def test_all_of_the_utility_dimension_is_refused():
    spec = copy.deepcopy(SPEC)
    spec["dimensions"]["Period View"]["attributes"]["Period View"]["is_aggregatable"] = True
    r = dbl(f"({Q}, [Period View].[Period View].[All])", spec=spec)
    assert r["status"] == "manual" and "no total over its items" in r["reason"]


@pytest.mark.parametrize("path", [f"{STORE}.[All]", f"{STORE}.[(All)].[All]"])
def test_an_assignment_that_reads_its_own_total_is_refused(path):
    """The total of the assigned measure holds the assigned cells."""
    _, steps = run(assign(f"{Q}, {STORE}.&[1]", f"({Q}, {path}) * 2"))
    assert not steps


def test_scope_takes_the_name_of_the_all_member():
    script = "SCOPE({}, {});\n    THIS = 7;\nEND SCOPE;\n"
    want = run(script.format(Q, f"{STORE}.[All]"))
    got = run(script.format(Q, f"{STORE}.[All Stores]"), named())
    assert str(got[1]) == str(want[1]).replace(f"{STORE}.[All]", f"{STORE}.[All Stores]")


def cell_test(sub, value="7", spec=PLAIN):
    """The condition of the assignment on [Quantity]: everything before its value."""
    _, steps = run(assign(f"{Q}, {sub}", value), spec)
    return steps["Quantity"]["steps"][-1]["dax"].split("\n")[0]


def test_an_assignment_on_all_regions_leaves_the_stores():
    """the row of a store has a region in MD: SCOPE on the All member of Region does not reach it"""
    test = cell_test("[Store].[Region].[All]")
    assert "NOT (ISINSCOPE('Store'[Region])" in test and "NOT (ISINSCOPE('Store'[Store])" in test
    assert "'Store'[Region]" not in cell_test(f"{STORE}.[All]")          # nothing below the key, regions keep the value


def test_an_assignment_on_all_years_leaves_the_quarters_and_days():
    test = cell_test("[Date].[Year].[All]")
    for column in ("Year", "Quarter", "Month", "Date"):
        assert f"NOT (ISINSCOPE('Date'[{column}])" in test, column


def test_each_level_of_a_hierarchy_is_tested_once():
    assert cell_test(f"{GEOGRAPHY}.[All]").count("ISINSCOPE('Store'[Store])") == 1


def test_all_regions_beside_the_stores_says_nothing():
    """MD assigns the stores and sums them up, also on the row of a region (measured, ra-region-stores)"""
    both = run(assign(f"{Q}, [Store].[Region].[All], {STORE}.[Store].Members", "7"))[1]
    stores = run(assign(f"{Q}, {STORE}.[Store].Members", "7"))[1]
    assert both["Quantity"]["steps"][-1]["dax"] == stores["Quantity"]["steps"][-1]["dax"]


def test_one_quarter_name_in_two_years_is_not_a_quarter():
    """a date range over two years leaves one name "Q1" and two keys: the cell is still at the All member of Year"""
    assert "HASONEVALUE('Date'[Quarter Key])" in cell_test("[Date].[Year].[All]")


AW_PROJECT = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                          "AWDW2019Multidimensional-EE")


@pytest.mark.skipif(not os.path.isdir(AW_PROJECT), reason="sample project not downloaded")
def test_the_sort_column_of_a_parent_child_member_is_cleared_too():
    """an attribute ordered by another one gets its sort column after the dimensions. A visual groups by it, so a filter
    left on it would make every share 100 %"""
    import gen_tmdl
    import parse_md
    ir = parse_md.parse_project(AW_PROJECT)
    dim = next(d for d in ir["dimensions"].values() if d["name"] == "Employee")
    key = next(a for a in dim["attributes"] if a["usage"] == "Key")
    key["order_by"] = "AttributeKey"
    key["order_by_attribute"] = next(a["id"] for a in dim["attributes"] if a["name"] == "Hire Date")
    cube = next(iter(ir["cubes"].values())) if isinstance(ir["cubes"], dict) else ir["cubes"][0]
    cube["mdx_script"] += ("\nCREATE MEMBER CURRENTCUBE.[Measures].[Share X] AS ([Measures].[Reseller Sales Amount], "
                           "[Employee].[Employees].[All Employees]);\n")
    gen = gen_tmdl.Generator(ir).build()      # the script is translated during the build
    dax = next(m.expr for t in gen.tables.values() for m in t.measures if m.name == "Share X")
    assert gen.tables["Employee"].columns["Employee"].sort_by == "Employee Sort" and "'Employee'[Employee Sort]" in dax


@pytest.mark.parametrize("script", [
    "SCOPE({q}, {all}[Store].[Store].[Store].Members);\n    THIS = ({q}, [Store].[Region].&[1]);\nEND SCOPE;\n",
    "SCOPE({q}, [Product].[Product].&[1], [Store].[Region].&[2]);\n    THIS = ({q}, [Store].[Region].&[1]);\nEND SCOPE;\n"
    "SCOPE({q}, {all}[Store].[Store].[Store].Members);\n    THIS = 7;\nEND SCOPE;\n"])
def test_checks_of_what_an_assignment_reads_ignore_the_same_part(script):
    """a recursive read, and a read of cells a later assignment changes: refused with and without the idle part"""
    for idle in ("", "[Store].[Region].[All], "):
        assert not run(script.format(q=Q, all=idle))[1], idle


def test_the_all_members_of_an_account_and_its_type_are_refused_too():
    script = assign("[Measures].[Amount], [Account].[Account Type].[All], [Account].[Account].[All]", "7")
    assert not run(script, aw())[1]


def test_a_sort_column_that_is_no_number_is_cleared_too():
    """Promotion is ordered by its start date: a visual groups by the sort column as well"""
    dax = dbl("([Measures].[Reseller Sales Amount], [Promotion].[Promotion].[All Promotions])", spec=aw())["dax"]
    assert "'Promotion'[Promotion Sort]" in dax
