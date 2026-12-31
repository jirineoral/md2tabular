"""SCOPE and FREEZE on the All member of a parent-child hierarchy, of its key and of the attributes above it, and FREEZE
on an All member beside a member below it (measured: docs/measurements/all-freeze-parent-child-2026-12-27.txt).

In a dimension with a parent-child hierarchy the key does not set the other attributes: on the row of an employee [Title]
is at its All member. In any other dimension the row of a store has its region.
"""
import os
import re

import pytest

from test_all_member_in_tuple import AW_PROJECT, aw
from test_freeze_calculated import Q, assign, member, run

R, E = "[Measures].[Reseller Sales Amount]", "[Employee]"
PC_ALL, KEY_ALL, TITLE_ALL, DEPT_ALL = (f"{E}.[{x}].[All]" for x in ("Employees", "Employee", "Title", "Department Name"))
KEYS, TITLES = f"{E}.[Employee].[Employee].Members", f"{E}.[Title].[Title].Members"
STORE1, DAYS, NO_DAY = "[Store].[Store].&[1]", "[Date].[Date].[Date].Members", "[Date].[Date].[All]"


def steps(script, measure="Reseller Sales Amount", spec=None):
    got = run(script, spec or aw())[1]
    return [s["dax"] for s in got[measure]["steps"]] if measure in got else None


def level_tests(dax):
    """Columns whose level the condition of the step tests."""
    return set(re.findall(r"NOT \(ISINSCOPE\('Employee'\[([^\]]+)\]", dax))


LEVELS = {f"Employee Level {i:02d}" for i in range(1, 7)}


@pytest.mark.parametrize("path", [PC_ALL, KEY_ALL, f"{E}.[Employees].[All Employees]"])
def test_the_all_member_of_the_hierarchy_leaves_the_rows_of_its_levels(path):
    dax = steps(assign(f"{R}, {path}"))[0]
    assert level_tests(dax) == {"Employee"} | LEVELS
    assert "NOT ISFILTERED('Employee'[Employees Path])" in dax       # another measure reads it on one member


def test_an_attribute_above_the_hierarchy_does_not_test_the_employee():
    """MD: 7 on the rows of the employees and of every level, the titles keep their value"""
    assert level_tests(steps(assign(f"{R}, {TITLE_ALL}"))[0]) == {"Title"}
    assert level_tests(steps(assign(f"{R}, {DEPT_ALL}"))[0]) == {"Department Name", "Title"}


def test_the_all_member_beside_the_employees_is_not_idle():
    """the row of a title keeps its value, without the All member it is the sum of its employees"""
    beside, alone = steps(assign(f"{R}, {TITLE_ALL}, {KEYS}")), steps(assign(f"{R}, {KEYS}"))
    assert beside != alone and level_tests(beside[0]) == {"Title"}
    assert steps(assign(f"{R}, {DEPT_ALL}, {TITLES}")) == steps(assign(f"{R}, {TITLES}"))      # a title sets its department


def test_the_row_of_an_employee_is_not_below_its_title():
    dax = steps(assign(f"{R}, {TITLES}"))[0]
    assert "EmployeeKey" not in dax and dax.startswith("SUMX(")


@pytest.mark.parametrize("outer, inner, flat", [
    (KEYS, TITLE_ALL, f"{TITLE_ALL}, {KEYS}"), (TITLES, PC_ALL, f"{PC_ALL}, {TITLES}"), (TITLES, DEPT_ALL, DEPT_ALL)])
def test_a_nested_scope_keeps_the_restriction_of_the_key(outer, inner, flat):
    nested = f"SCOPE({R}, {outer});\nSCOPE({inner});\nTHIS = 7;\nEND SCOPE;\nEND SCOPE;\n"
    same = steps(assign(f"{R}, {flat}"))
    assert same and steps(nested) == same


@pytest.mark.parametrize("path", ["[Account].[Account Type].[All]", "[Account].[Account].[All]"])
def test_a_hierarchy_without_an_all_member_is_refused_with_what_was_measured(path):
    import mdx_map
    res = mdx_map.map_script(aw(), "CALCULATE;\n" + assign(f"[Measures].[Amount], {path}"))
    r = next(x for x in res if x["kind"] == "SCOPE")
    assert (r["class"], r["status"]) == ("C", "manual")
    assert "[Accounts] has no All member" in r["reason"] and "not measured" not in r["reason"]


@pytest.mark.parametrize("idle, cells, later", [
    ("[Store].[Region].[All]", f"{STORE1}, {NO_DAY}", DAYS),
    ("[Store].[Region].[All]", f"[Store].[Store].[Store].Members, {NO_DAY}", DAYS),
    ("[Product].[Category].[All]", f"[Product].[Product].&[1], {NO_DAY}", DAYS),
    ("[Date].[Year].[All]", "[Date].[Quarter].[Quarter].Members, [Store].[Store].[All]", "[Store].[Store].[Store].Members"),
    ("[Date].[Year].[All], [Date].[Quarter].[All]", "[Date].[Month].[Month].Members, [Store].[Store].[All]",
     "[Store].[Store].[Store].Members")])
def test_a_freeze_pins_the_same_cells_with_an_idle_all_member(idle, cells, later):
    later = assign(f"{Q}, {later}")
    want = run(f"FREEZE(({Q}, {cells}));\n" + later)[1]["Quantity"]["steps"]
    assert "[Quantity Base]" in want[-1]["dax"].split("\n")[1]
    for freeze in (f"FREEZE(({Q}, {idle}, {cells}));\n", f"FREEZE(({Q}, {cells}, {idle}));\n",
                   f"SCOPE({Q}, {idle}, {cells});\n    FREEZE(THIS);\nEND SCOPE;\n",
                   f"SCOPE({Q}, {idle});\n    SCOPE({cells});\n        FREEZE(THIS);\n    END SCOPE;\nEND SCOPE;\n"):
        got = run(freeze + later)[1]
        assert "Quantity" in got, freeze
        assert [s["dax"] for s in got["Quantity"]["steps"]] == [s["dax"] for s in want], freeze


def test_a_freeze_on_the_hierarchy_pins_the_rows_above_the_employees():
    dax = steps(f"FREEZE(({R}, {PC_ALL}));\n" + assign(f"{R}, {KEYS}"))[-1]
    head = dax.split("\n")[0]
    assert dax.startswith("IF(") and level_tests(head) == {"Employee"} | LEVELS


@pytest.mark.skipif(not os.path.isdir(AW_PROJECT), reason="sample project not downloaded")
def test_the_level_columns_are_those_of_the_generated_model():
    import mdx_scope
    import gen_tmdl
    import parse_md
    ir = parse_md.parse_project(AW_PROJECT)
    cube = next(iter(ir["cubes"].values())) if isinstance(ir["cubes"], dict) else ir["cubes"][0]
    cube["mdx_script"] += "\n" + assign(f"{R}, {PC_ALL}")
    gen = gen_tmdl.Generator(ir).build()
    dax = next(m.expr for t in gen.tables.values() for m in t.measures if m.name == "Reseller Sales Amount")
    assert mdx_scope and level_tests(dax) == {"Employee"} | {c for c in gen.tables["Employee"].columns if " Level 0" in c}


ONE, ONE_TITLE, GENDER = f"{E}.[Employee].&[272]", f"{E}.[Title].&[Sales Representative]", f"{E}.[Gender].&[F]"


def reason(script):
    import mdx_map
    return " ".join(r.get("reason") or "" for r in mdx_map.map_script(aw(), "CALCULATE;\n" + script))


@pytest.mark.parametrize("first, then", [
    (TITLE_ALL, ONE), (DEPT_ALL, ONE), (TITLE_ALL, ONE_TITLE), (PC_ALL, ONE_TITLE), (KEY_ALL, ONE_TITLE),
    (f"{E}.[Gender].[All]", ONE_TITLE), (f"{PC_ALL}, {TITLE_ALL}", ONE_TITLE)])
def test_a_member_after_a_value_on_the_all_member_is_refused_where_md_keeps_other_cells(first, then):
    """[Title].[All] = 7, then one employee = 5: MD 159, the steps 2 070. The departments around it stay 7."""
    for value in ("7", "0", f"{R} / [Measures].[Reseller Order Quantity]"):
        script = assign(f"{R}, {first}", value) + assign(f"{R}, {then}", "5")
        assert steps(script) is None, value
        assert "do not add up" in reason(script)


@pytest.mark.parametrize("first, then", [(PC_ALL, ONE), (KEY_ALL, ONE), (DEPT_ALL, ONE_TITLE), (TITLE_ALL, GENDER),
                                         (DEPT_ALL, GENDER), (f"{TITLE_ALL}, {KEYS}", ONE), (TITLE_ALL, KEYS), (PC_ALL, TITLES)])
def test_a_member_after_a_value_on_the_all_member_converts_where_it_was_measured_equal(first, then):
    assert len(steps(assign(f"{R}, {first}") + assign(f"{R}, {then}", "5"))) == 2


@pytest.mark.parametrize("first, value", [(TITLE_ALL, "NULL"), (TITLE_ALL, f"{R} * 2"), (PC_ALL, "NULL")])
def test_a_first_value_that_adds_up_does_not_stop_the_member(first, value):
    assert len(steps(assign(f"{R}, {first}", value) + assign(f"{R}, {ONE_TITLE}", "5"))) == 2


def test_null_on_a_member_after_a_value_on_the_all_member_adds_up_the_others():
    """[Employees].[All] = 7, then one employee = NULL: the total is the sum of the others, not 7"""
    dax = steps(assign(f"{R}, {PC_ALL}") + assign(f"{R}, {ONE}", "NULL"))[-1]
    assert dax.startswith("SUMX(") and "KEEPFILTERS" not in dax
    assert "KEEPFILTERS" in steps(assign(f"{R}, {ONE}", "NULL"))[-1]


@pytest.mark.parametrize("target, level_tests_of", [(DEPT_ALL, {"Department Name", "Title"}), (TITLE_ALL, {"Title"})])
def test_null_on_the_all_member_of_an_attribute(target, level_tests_of):
    dax = steps(assign(f"{R}, {target}", "NULL"))[0]
    assert level_tests(dax) == level_tests_of and "BLANK()" in dax


@pytest.mark.parametrize("attribute, lower", [("Department Name", ["Title"]), ("Gender", [])])
def test_the_members_of_an_attribute_test_only_what_is_between_it_and_the_key(attribute, lower):
    dax = steps(assign(f"{R}, {E}.[{attribute}].[{attribute}].Members"))[0]
    assert "EmployeeKey" not in dax
    assert set(re.findall(r"ISFILTERED\('Employee'\[([^\]]+)\]", dax)) == set(lower)


PRODUCT, PRODUCTS = "[Product].[Product].[All Products]", "[Product].[Product].[Product].Members"


@pytest.mark.parametrize("outer, inner, flat", [
    (PC_ALL, KEYS, KEYS), (KEY_ALL, KEYS, KEYS), (KEYS, PC_ALL, PC_ALL), (TITLE_ALL, TITLES, TITLES),
    (PRODUCT, PRODUCTS, PRODUCTS)])
def test_the_inner_scope_on_the_same_attribute_wins(outer, inner, flat):
    """the All member outside swallowed the level inside: 7 everywhere, MD adds up the members"""
    nested = f"SCOPE({R}, {outer});\nSCOPE({inner});\nTHIS = 7;\nEND SCOPE;\nEND SCOPE;\n"
    assert steps(nested) == steps(assign(f"{R}, {flat}"))


def test_the_all_member_inside_its_level_keeps_the_attributes_above():
    """measured on the synthetic cube (nn-level-all): MD writes the regions, not the grand total"""
    assert steps(f"SCOPE({R}, {PRODUCTS});\nSCOPE({PRODUCT});\nTHIS = 7;\nEND SCOPE;\nEND SCOPE;\n") is None


@pytest.mark.parametrize("outer, inner, converts", [
    (PRODUCTS, "[Product].[Color].&[Red]", False), (PRODUCTS, "[Product].[Category].&[1]", False),
    ("[Product].[Subcategory].[Subcategory].Members", "[Product].[Category].&[1]", True),
    (PRODUCTS, "[Product].[Color].&[Red], [Product].[Product].[Product].Members", True)])
def test_a_level_leaves_the_other_attributes_above_it(outer, inner, converts):
    """measured (nest-product-color): inside the products MD writes red per category, size and so on, 66 577 477.70 in total,
    the flat SCOPE on red 66 577 043.70"""
    got = steps(f"SCOPE({R}, {outer});\nSCOPE({inner});\nTHIS = 7;\nEND SCOPE;\nEND SCOPE;\n")
    assert got == (steps(assign(f"{R}, {inner}")) if converts else None)


def test_a_member_of_the_hierarchy_in_a_tuple_leaves_the_other_attributes():
    """measured 2026-12-27, tuple-member: on a row of a title MD shows the part of the manager that has the title"""
    dax = run(member("Dbl", f"({R}, {E}.[Employees].&[272])"), aw())[0]["Dbl"]["dax"]
    cleared = re.search(r"REMOVEFILTERS\((.*?)\)", dax).group(1)
    assert "PATHCONTAINS('Employee'[Employees Path], 272)" in dax
    assert "'Employee'[Employee]" in cleared and "'Employee'[Employee Level 03]" in cleared
    assert not any(x in cleared for x in ("Title", "Gender", "Department"))


COST = "[Measures].[Cost Amount]"


@pytest.mark.parametrize("first, then, converts", [
    ("Region", "[Store].[Store].&[1]", True), ("Region", "[Store].[Region].&[1]", True), ("Store", "[Store].[Region].&[1]", True),
    ("Store", "[Store].[Store].&[1]", False), ("Year", "[Date].[Quarter].&[20251]", True),
    ("Month", "[Date].[Quarter].&[20251]", False), ("Month", "[Date].[Month].&[202501]", False)])
def test_a_member_after_the_all_member_without_a_parent_child_hierarchy(first, then, converts):
    """[Store].[All] = 7, then store 1 = 5: MD keeps 7 in the other regions, the steps added up their stores (ra-*-then-*)"""
    script = assign(f"{COST}, {then.split('.')[0]}.[{first}].[All]") + assign(f"{COST}, {then}", "5")
    assert ("Cost Amount" in run(script)[1]) == converts


@pytest.mark.parametrize("first", ["Product", "Category", "Subcategory", "Color"])
@pytest.mark.parametrize("then", ["[Subcategory].&[2]", "[Category].&[1]", "[Color].&[Black]", "[Product].&[310]"])
def test_a_dimension_with_attributes_beside_the_member_is_refused(first, then):
    """[Category].[All] = 7, then one product = 5: the colors stay 7 in MD (seq-product-*)"""
    script = assign(f"{R}, [Product].[{first}].[All Products]") + assign(f"{R}, [Product].{then}", "5")
    assert steps(script) is None and "do not add up" in reason(script)


SALES, MALE = f"{E}.[Department Name].&[Sales]", f"{E}.[Marital Status].&[Married]"
PALL, CAT, COLOR = "[Product].[Product].[All Products]", "[Product].[Category].&[1]", "[Product].[Color].&[Black]"
SUB, SUBS = "[Product].[Subcategory].&[2]", "[Product].[Subcategory].[Subcategory].Members"


@pytest.mark.parametrize("first, pair", [
    (TITLE_ALL, f"{SALES}, {TITLES}"), (PC_ALL, f"{SALES}, {TITLES}"), (TITLE_ALL, f"{GENDER}, {KEYS}"),
    (TITLE_ALL, f"{GENDER}, {MALE}"), (PALL, f"{CAT}, {SUBS}"), (PALL, f"{COLOR}, {CAT}"), (PALL, f"{COLOR}, {SUB}")])
def test_two_attributes_after_a_value_on_the_all_member_are_refused(first, pair):
    script = assign(f"{R}, {first}") + assign(f"{R}, {pair}", "5")
    assert steps(script) is None and "do not add up" in reason(script)


@pytest.mark.parametrize("first, tree", [(DEPT_ALL, ONE_TITLE), (PC_ALL, GENDER), (TITLE_ALL, GENDER), (KEY_ALL, GENDER), (PALL, CAT)])
def test_null_on_descendants_after_a_value_on_the_all_member_is_refused(first, tree):
    script = assign(f"{R}, {first}") + assign(f"{R}, Descendants({tree})", "NULL")
    assert steps(script) is None and "do not add up" in reason(script)
    assert steps(assign(f"{R}, Descendants({tree})", "NULL"))


def test_null_on_descendants_after_a_value_that_adds_up_converts_where_it_was_measured_equal():
    twice, gone = "[Measures].[Reseller Order Quantity] * 2", assign(f"{R}, Descendants({GENDER})", "NULL")
    assert steps(assign(f"{R}, {KEY_ALL}", twice) + gone) and steps(assign(f"{R}, {PC_ALL}", twice) + gone)
    assert steps(assign(f"{R}, {DEPT_ALL}", twice) + assign(f"{R}, Descendants({ONE_TITLE})", "NULL")) is None      # 8 rows


@pytest.mark.parametrize("first", [PC_ALL, KEY_ALL])
@pytest.mark.parametrize("value", ["NULL", "[Measures].[Reseller Order Quantity] * 2"])
def test_null_on_descendants_is_refused_when_an_attribute_other_than_the_key_is_below(first, value):
    """The titles of the department keep the first value in MD (desc-product-category-quantity), the step empties them"""
    script = assign(f"{R}, {first}", value) + assign(f"{R}, Descendants({SALES})", "NULL")
    assert steps(script) is None and "do not add up" in reason(script)


def test_a_ratio_read_through_another_measure_is_refused_like_the_ratio_itself():
    c, ratio = "[Measures].[Reseller Order Quantity]", "[Measures].[Internet Sales Amount] / [Measures].[Internet Order Quantity]"
    read = assign(f"{c}, {TITLE_ALL}", ratio) + assign(R, c) + assign(f"{R}, {ONE}", "5")
    assert steps(read) is None and steps(assign(f"{R}, {TITLE_ALL}", ratio) + assign(f"{R}, {ONE}", "5")) is None
    assert steps(assign(f"{c}, {PC_ALL}", ratio) + assign(R, c) + assign(f"{R}, {ONE}", "5"))


@pytest.mark.parametrize("value", ["NULL", "[Measures].[Reseller Order Quantity] * 2"])
@pytest.mark.parametrize("first, then", [(PC_ALL, ONE), (PC_ALL, KEYS), (TITLE_ALL, ONE_TITLE), (DEPT_ALL, ONE_TITLE)])
@pytest.mark.parametrize("other", ["[Date].[Calendar Year].&[2012]", "[Product].[Product].&[310]"])
def test_a_member_with_a_member_of_another_dimension_is_refused_even_after_a_value_that_adds_up(first, then, value, other):
    """[Employees].[All] = NULL, then (one employee, 2012) = 5: 2013 stays empty in MD, the steps showed the old total"""
    script = assign(f"{R}, {first}", value) + assign(f"{R}, {then}, {other}", "5")
    assert steps(script) is None and "do not add up" in reason(script)


@pytest.mark.parametrize("first", [PC_ALL, TITLE_ALL, DEPT_ALL])
@pytest.mark.parametrize("level", ["[Date].[Calendar Year].[Calendar Year].Members", "[Product].[Category].[Category].Members"])
@pytest.mark.parametrize("then", ["5", "NULL"])
def test_a_member_with_a_level_of_another_dimension_is_refused_after_a_ratio(first, level, then):
    """[Title].[All] = a ratio, then (Gender F, every year) = 5: Male showed the sum of the ratios of the years"""
    ratio = f"{R} / [Measures].[Reseller Order Quantity]"
    script = assign(f"{R}, {first}", ratio) + assign(f"{R}, {GENDER}, {level}", then)
    assert steps(script) is None and "do not add up" in reason(script)
    assert steps(assign(f"{R}, {first}", "[Measures].[Reseller Order Quantity] * 2") + assign(f"{R}, {GENDER}, {level}", then))


YEAR_ALL, YEARS = "[Date].[Calendar Year].[All Periods]", "[Date].[Calendar Year].[Calendar Year].Members"


@pytest.mark.parametrize("value", ["NULL", "[Measures].[Reseller Order Quantity] * 2"])
@pytest.mark.parametrize("first", [PC_ALL, TITLE_ALL])
@pytest.mark.parametrize("then", [f"{GENDER}, {YEARS}", f"{ONE_TITLE}, {YEARS}",
                                  "[Date].[Calendar Year].&[2012], [Product].[Category].&[1]"])
def test_the_all_member_of_two_dimensions_then_a_member_and_a_level_is_refused(first, value, then):
    """([Title].[All], [Year].[All]) = NULL, then (Gender F, every year) = 5: Male showed the total from before"""
    script = assign(f"{R}, {first}, {YEAR_ALL}", value) + assign(f"{R}, {then}", "5")
    assert steps(script) is None and "do not add up" in reason(script)


@pytest.mark.parametrize("attribute, then", [("Gender", f"{GENDER}, {MALE}"), ("Title", f"{SALES}, {TITLES}")])
@pytest.mark.parametrize("read", ["{c}", "{c} * 2", "{c} * {c}"])
def test_two_attributes_after_a_level_that_reads_another_measure_are_refused(attribute, then, read):
    """C on [Gender].[All] = 7, R of every employee = C, then (Gender F, Married) = 5: the step added up 7 per employee"""
    c = "[Measures].[Reseller Order Quantity]"
    script = (assign(f"{c}, {E}.[{attribute}].[All]") + assign(f"{R}, {KEYS}", read.format(c=c)) + assign(f"{R}, {then}", "5"))
    assert steps(script) is None and "do not add up" in reason(script)


@pytest.mark.parametrize("year", ["7", f"{R} / [Measures].[Reseller Order Quantity]"])
def test_a_member_of_another_dimension_after_the_all_member_is_refused(year):
    assert steps(assign(f"{R}, {TITLE_ALL}", year) + assign(f"{R}, [Date].[Calendar Year].&[2012]", "5")) is None


# ---- 2026-12-28: tuples in a dimension with a parent-child hierarchy, NULL on an All member in any other one

def cleared(expression):
    """[(columns one REMOVEFILTERS clears)] of the converted measure"""
    dax = run(member("Dbl", expression), aw())[0]["Dbl"]["dax"]
    return [set(re.findall(r"'Employee'\[([^\]]+)\]", x)) for x in re.findall(r"REMOVEFILTERS\((.*?)\)", dax)], dax


@pytest.mark.parametrize("path, own", [
    (f"{E}.[Title].&[Sales Representative]", "Title"), (f"{E}.[Department Name].&[Sales]", "Department Name"), (TITLE_ALL, "Title")])
def test_a_title_in_a_tuple_leaves_the_employee_of_the_row(path, own):
    """measured, tuple-title, -dept, -all-title: blank on the row of an employee with another title, the DAX showed the title"""
    lists, _ = cleared(f"({R}, {path})")
    assert all(own in x and not x & ({"Employee", "EmployeeKey"} | LEVELS) for x in lists) and lists


def test_an_employee_in_a_tuple_leaves_the_title_and_replaces_the_hierarchy():
    (columns,), dax = cleared(f"({R}, {E}.[Employee].&[272])")
    assert {"Employee", "EmployeeKey"} | LEVELS <= columns and not columns & {"Title", "Gender", "Department Name"}
    (columns,), _ = cleared(f"Sum({{{E}.[Employee].&[272], {E}.[Employee].&[281]}}, {R})")
    assert LEVELS <= columns and "Title" not in columns


@pytest.mark.parametrize("path", [KEY_ALL, f"{E}.[Employee Department].[All Employees]"])
def test_the_all_member_of_the_key_in_a_tuple_is_refused(path):
    """measured, tuple-all-key: MD goes to the manager of the row, 1 141 of 1 515 rows differed"""
    r = run(member("Dbl", f"({R}, {path})"), aw())[0]["Dbl"]
    assert r["dax"] is None and "goes to its parent" in r["reason"]


UH = f"{E}.[Employee Department]"


@pytest.mark.parametrize("expression", [
    f"({R}, {UH}.[Employee].&[272])", f"({R}, {UH}.[Department].&[Sales])", f"({R}, {UH}.[Title].&[Sales Representative])",
    f"({R}, {UH}.CurrentMember.Parent)", f"({R}, {E}.[Employee].CurrentMember.Parent)", f"Sum({UH}.[Title].Members, {R})",
    f"Sum({UH}.[Employee].Members, {R})", f"({R}, {UH}.CurrentMember)", f"({R}, {UH})", f"IIF({UH}.CurrentMember.Level.Ordinal = 3, 1, {R})",
    f"IIF({UH}.CurrentMember IS {UH}.[Employee].&[272], 1, 2)"])
def test_a_user_hierarchy_down_to_the_key_is_refused(expression):
    """review, measured: (R, [Employee Department].[Employee].&[272]) on the row Accountant is 1 092 124, the DAX was blank"""
    r = run(member("Dbl", expression), aw())[0]["Dbl"]
    assert r["dax"] is None and "parent-child hierarchy" in r["reason"]


@pytest.mark.parametrize("target, converts", [
    (f"{UH}.[Department].&[Sales]", False), (f"{UH}.[Title].&[Sales Representative]", False), (f"{UH}.[Title].Members", False),
    (f"Descendants({UH}.[Title].&[Sales Representative])", False), (f"{UH}.[Employee].&[272]", True), (f"{UH}.[Employee].Members", True),
    (f"{UH}.[All Employees]", True), (f"{E}.[Title].&[Sales Representative]", True)])
def test_an_assignment_through_that_hierarchy(target, converts):
    """review, measured: SCOPE(R, [Employee Department].[Department].&[Sales]) = 5, row Amy E. Alberts: MD 732 078, the step 5"""
    script = assign(f"{R}, {target}", "5")
    assert (steps(script) is not None) == converts
    assert converts or "parent-child hierarchy" in reason(script)


@pytest.mark.parametrize("expression", [
    f"({R}, {UH}.CurrentMember.PrevMember)", f"({R}, {E}.[Employee].CurrentMember.PrevMember)",
    f"({R}, ParallelPeriod({UH}.[Department], 1, {UH}.CurrentMember))",
    f"Sum(PeriodsToDate({UH}.[Department], {UH}.CurrentMember), {R})"])
def test_navigation_in_hierarchy_order_over_the_key_is_refused(expression):
    r = run(member("Dbl", expression), dict(aw(), time_shift="positional"))[0]["Dbl"]
    assert r["dax"] is None and "parent-child hierarchy" in r["reason"]


def test_an_assigned_measure_is_blank_where_nothing_of_the_dimension_is_left():
    """measured, read-member-title: [Title].[All] = 7 read on a manager, the row of a department he has nobody in"""
    tuple_ = member("Dbl", f"({R}, {E}.[Employees].&[272])")
    assert "ISEMPTY('Employee')" in run(tuple_ + assign(f"{R}, {TITLE_ALL}"), aw())[0]["Dbl"]["dax"]
    assert "ISEMPTY" not in run(tuple_, aw())[0]["Dbl"]["dax"]


@pytest.mark.parametrize("first, then, converts", [
    ("Product", "[Product].&[310]", False), ("Category", "[Product].&[310]", False), ("Color", "[Product].&[310]", False),
    ("Category", "[Category].&[1]", False), ("Category", "[Subcategory].&[2]", False), ("Color", "[Color].&[Black]", False),
    ("Product", "[Subcategory].&[2]", True), ("Subcategory", "[Category].&[1]", True), ("Color", "[Subcategory].&[2]", True)])
@pytest.mark.parametrize("more", ["", ", [Date].[Calendar Year].&[2012]"])
def test_null_on_the_all_member_then_a_member(first, then, converts, more):
    """measured, null-product-* and year-product-*: MD leaves the other categories empty, the steps added up their products"""
    script = assign(f"{R}, [Product].[{first}].[All Products]", "NULL") + assign(f"{R}, [Product].{then}{more}", "5")
    assert (steps(script) is not None) == converts
