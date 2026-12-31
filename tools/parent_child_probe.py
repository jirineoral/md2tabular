"""MD vs Tabular on Adventure Works: SCOPE (and FREEZE) on the All member of a parent-child hierarchy, of its key and of the
attributes above it. [Employee].[Employees] has an All member, [Account].[Accounts] has none (IsAggregatable = false).

Every variant is a statement appended to the script of the sample project: deploy to MD, convert, deploy to Tabular, compare
the assigned measure on the levels of the hierarchy, on the attributes of the dimension and on pairs of them.

  python tools/parent_child_probe.py [--only v1,v2] [--prefix pc] [--tab-prefix P] [--compare-only] [--tab-only] [--drop]
                                      [--code <md2tab folder of another version, with its tools beside it>]
Needs LocalDB with AdventureWorksDW2022 and both private engines (tools/start_as.ps1, MD2TAB_DATA_ROOT)."""
import argparse
import concurrent.futures
import json
import os
import shutil
import sys
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from freeze_probe import run, same  # noqa: E402
from tom import port, query, ref  # noqa: E402

PROJECT = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                       "AWDW2019Multidimensional-EE")
SQL_DB = "AdventureWorksDW2022"
R, C, A = "[Measures].[Reseller Sales Amount]", "[Measures].[Reseller Order Quantity]", "[Measures].[Amount]"
UNRELATED = "[Measures].[Internet Sales Amount]"
E, AC = "[Employee]", "[Account]"
PC_ALL, KEY_ALL, TITLE_ALL, DEPT_ALL = (f"{E}.[{x}].[All Employees]" for x in
                                        ("Employees", "Employee", "Title", "Department Name"))
KEYS, TITLES, ONE = f"{E}.[Employee].[Employee].Members", f"{E}.[Title].[Title].Members", f"{E}.[Employee].&[272]"
ONE_TITLE = f"{E}.[Title].&[Sales Representative]"
MONTHS = "[Date].[Month Name].[Month Name].Members"


def scope(target, value="7", measure=R):
    return f"SCOPE({measure}, {target});\n    THIS = {value};\nEND SCOPE;\n"


def nested(outer, inner):
    return f"SCOPE({R}, {outer});\n    SCOPE({inner});\n        THIS = 7;\n    END SCOPE;\nEND SCOPE;\n"


def member(expression):
    return f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {expression};\n"


CALC = member(f"{R} * 1")
VARIANTS = {
    "none": "", "all": scope(PC_ALL), "key": scope(KEY_ALL), "title": scope(TITLE_ALL), "dept": scope(DEPT_ALL),
    "dept-hierarchy": scope(f"{E}.[Employee Department].[All Employees]"),
    "all-title": scope(f"{PC_ALL}, {TITLE_ALL}"), "all-expression": scope(PC_ALL, f"{C} * 2"),
    "title-expression": scope(TITLE_ALL, f"{C} * 2"), "all-own": scope(PC_ALL, f"{R} * 2"), "title-own": scope(TITLE_ALL, f"{R} * 2"),
    # a measure of a group that has no employees: every cell shows its total, the rule is the same
    "unrelated-all": scope(PC_ALL, measure=UNRELATED), "unrelated-title": scope(TITLE_ALL, measure=UNRELATED),
    # beside a level or a member
    "title-keys": scope(f"{TITLE_ALL}, {KEYS}"), "title-one": scope(f"{TITLE_ALL}, {ONE}"),
    "all-titles": scope(f"{PC_ALL}, {TITLES}"), "all-one-title": scope(f"{PC_ALL}, {ONE_TITLE}"),
    "all-gender": scope(f"{PC_ALL}, {E}.[Gender].&[F]"), "dept-titles": scope(f"{DEPT_ALL}, {TITLES}"),
    "dept-keys": scope(f"{DEPT_ALL}, {KEYS}"),
    "titles": scope(TITLES), "one-title": scope(ONE_TITLE), "keys": scope(KEYS), "titles-keys": scope(f"{TITLES}, {KEYS}"),
    "titles-expression": scope(TITLES, f"{C} * 2"),
    # a level outside, one of several attributes above it inside: do the others stay? The flat ones for comparison
    "nest-product-color": nested("[Product].[Product].[Product].Members", "[Product].[Color].&[Red]"),
    "nest-product-flat-color": scope("[Product].[Color].&[Red]"),
    "nest-product-category-in": nested("[Product].[Product].[Product].Members", "[Product].[Category].&[1]"),
    "nest-product-flat-category": scope("[Product].[Category].&[1]"),
    "nest-product-subcategory-in": nested("[Product].[Subcategory].[Subcategory].Members", "[Product].[Category].&[1]"),
    "nest-product-color-keys": nested("[Product].[Product].[Product].Members", "[Product].[Color].&[Red], [Product].[Product].[Product].Members"),
    # nested
    "nest-keys-title": nested(KEYS, TITLE_ALL), "nest-title-keys": nested(TITLE_ALL, KEYS),
    "nest-titles-all": nested(TITLES, PC_ALL), "nest-titles-keys": nested(TITLES, KEYS), "nest-titles-dept": nested(TITLES, DEPT_ALL),
    # a calculated measure, and one that reads the assigned measure on a member of the hierarchy or at its All member
    "calc-all": CALC + scope(PC_ALL, measure="[Measures].[Dbl]"), "calc-title": CALC + scope(TITLE_ALL, measure="[Measures].[Dbl]"),
    "calc-titles": CALC + scope(f"{PC_ALL}, {TITLES}", measure="[Measures].[Dbl]"),
    "read-member": member(f"({R}, {E}.[Employees].&[272])") + scope(PC_ALL),
    "read-member-title": member(f"({R}, {E}.[Employees].&[272])") + scope(TITLE_ALL),
    "read-member-plain": member(f"({R}, {E}.[Employees].&[272])"),
    "read-all": member(f"({R}, {PC_ALL})") + scope(PC_ALL),
    # a FREEZE there, then an assignment below or on another dimension
    "freeze-all": f"FREEZE(({R}, {PC_ALL}));\n" + scope(KEYS),
    "freeze-all-one": f"FREEZE(({R}, {PC_ALL}));\n" + scope(ONE, "0"),
    "freeze-title-one": f"FREEZE(({R}, {TITLE_ALL}, {ONE}, [Date].[Date].[All Periods]));\n" + scope("[Date].[Date].[Date].Members"),
    "freeze-title-date": f"FREEZE(({R}, {TITLE_ALL}, [Date].[Date].[All Periods]));\n" + scope("[Date].[Date].[Date].Members"),
    "freeze-dept-title": f"FREEZE(({R}, {DEPT_ALL}, {ONE_TITLE}, [Date].[Date].[All Periods]));\n" + scope("[Date].[Date].[Date].Members"),
}
# one assignment after another: a value on an All member, then a member of an attribute of the same dimension (seq-<All>-<member>)
GENDER, DEPT = f"{E}.[Gender].&[F]", f"{E}.[Department Name].&[Sales]"
_ALLS = {"all": PC_ALL, "key": KEY_ALL, "title": TITLE_ALL, "dept": DEPT_ALL, "gender": f"{E}.[Gender].[All Employees]",
         "hierarchy": f"{E}.[Employee Department].[All Employees]", "both": f"{PC_ALL}, {TITLE_ALL}",
         "title-keys": f"{TITLE_ALL}, {KEYS}", "all-titles": f"{PC_ALL}, {TITLES}"}
_ONES = {"one": ONE, "title": ONE_TITLE, "gender": GENDER, "dept": DEPT}
for _pair, _values in (("all-one", 5), ("dept-title", 5), ("title-gender", 5), ("title-one", 4), ("title-title", 4), ("dept-one", 4),
                       ("all-title", 4), ("key-one", 0), ("key-title", 0), ("gender-title", 0), ("dept-gender", 0),
                       ("title-keys-one", 0), ("all-titles-one", 0), ("both-title", 0), ("hierarchy-one", 0)):
    _a, _o = _pair.rsplit("-", 1)
    VARIANTS[f"seq-{_pair}"] = scope(_ALLS[_a]) + scope(_ONES[_o], "5")
    for _n, _value in (("null", "NULL"), ("zero", "0"), ("ratio", f"{R} / {C}"), ("quantity", f"{C} * 2"))[:_values]:
        VARIANTS[f"seq-{_pair}-{_n}"] = scope(_ALLS[_a], _value) + scope(_ONES[_o], "5")
    if _values == 5:
        VARIANTS[f"seq-{_pair}-then-null"] = scope(_ALLS[_a]) + scope(_ONES[_o], "NULL")
# the same without a parent-child hierarchy
_P = "[Product].[{}].[All Products]"
_SUB, _BIKE, _COLOR = "[Product].[Subcategory].&[2]", "[Product].[Product].&[310]", "[Product].[Color].&[Black]"
_CAT = "[Product].[Category].&[1]"
for _a, _o, _one in (("Product", "sub", _SUB), ("Color", "sub", _SUB), ("Category", "sub", _SUB), ("Subcategory", "sub", _SUB),
                     ("Product", "one", _BIKE), ("Color", "one", _BIKE), ("Category", "one", _BIKE), ("Product", "category", _CAT),
                     ("Category", "category", _CAT), ("Product", "color", _COLOR), ("Category", "color", _COLOR)):
    VARIANTS[f"seq-product-{_a}-{_o}"] = scope(_P.format(_a)) + scope(_one, "5")
for _a in ("Product", "Category"):     # empty on the unknown member, which only MD has
    VARIANTS[f"seq-product-{_a}-color-quantity"] = scope(_P.format(_a), f"{C} * 2") + scope(_COLOR, "5")
# two attributes of the dimension after the All member, NULL on Descendants(), a ratio read through another measure
SALES, MALE = f"{E}.[Department Name].&[Sales]", f"{E}.[Marital Status].&[Married]"
SUBS, COLORS = "[Product].[Subcategory].[Subcategory].Members", "[Product].[Color].[Color].Members"
_PALL = _P.format("Product")
for _n, _all, _pair in (("title-sales-titles", TITLE_ALL, f"{SALES}, {TITLES}"), ("all-sales-titles", PC_ALL, f"{SALES}, {TITLES}"),
                        ("title-gender-keys", TITLE_ALL, f"{GENDER}, {KEYS}"), ("title-gender-marital", TITLE_ALL, f"{GENDER}, {MALE}"),
                        ("product-category-subs", _PALL, f"{_CAT}, {SUBS}"), ("product-color-category", _PALL, f"{_COLOR}, {_CAT}"),
                        ("product-color-sub", _PALL, f"{_COLOR}, {_SUB}")):
    VARIANTS[f"pair-{_n}"] = scope(_all) + scope(_pair, "5")
    VARIANTS[f"pair-{_n}-quantity"] = scope(_all, f"{C} * 2") + scope(_pair, "5")
for _n, _all, _tree in (("dept-title", DEPT_ALL, ONE_TITLE), ("all-gender", PC_ALL, GENDER), ("title-gender", TITLE_ALL, GENDER),
                        ("key-gender", KEY_ALL, GENDER), ("product-category", _PALL, _CAT),
                        ("category-category", _P.format("Category"), _CAT)):
    VARIANTS[f"desc-{_n}"] = scope(_all) + scope(f"Descendants({_tree})", "NULL")
    VARIANTS[f"desc-{_n}-quantity"] = scope(_all, f"{C} * 2") + scope(f"Descendants({_tree})", "NULL")
VARIANTS |= {
    "read-ratio": scope(TITLE_ALL, "[Measures].[Internet Sales Amount] / [Measures].[Internet Order Quantity]", C) +
    f"SCOPE({R});\n    THIS = {C};\nEND SCOPE;\n" + scope(ONE, "5"),
    "seq-both-one": scope(f"{PC_ALL}, {TITLE_ALL}") + scope(ONE, "5"), "seq-hierarchy-title": scope(_ALLS["hierarchy"]) + scope(ONE_TITLE, "5"),
    "seq-hierarchy-gender": scope(_ALLS["hierarchy"]) + scope(GENDER, "5"),
    # a level written in between leaves nothing of the All member
    "seq-product-level-sub": scope(_PALL) + scope("[Product].[Product].[Product].Members", f"{C} * 0 + 5") + scope(_SUB, "3"),
    "seq-product-subs-sub": scope(_PALL) + scope(SUBS, "5") + scope(_SUB, "3"),
    "seq-title-level-title": scope(TITLE_ALL) + scope(KEYS, "5") + scope(ONE_TITLE, "3"),
}
VARIANTS |= {"product-flat-color": scope(_COLOR, "5"), "product-flat-sub": scope(_SUB, "5"), "product-flat-category": scope(_CAT, "5")}
VARIANTS["colors"] = scope("[Product].[Color].[Color].Members")
VARIANTS["seq-product-Product-one-then-null"] = scope(_P.format("Product")) + scope(_BIKE, "NULL")
VARIANTS |= {
    "seq-title-keys-level": scope(TITLE_ALL) + scope(KEYS, "5"), "seq-all-titles-level": scope(PC_ALL) + scope(TITLES, "5"),
    "seq-title-year": scope(TITLE_ALL) + scope("[Date].[Calendar Year].&[2012]", "5"),
    # an inner SCOPE on a level replaces the All member of the outer one
    "nest-all-keys": nested(PC_ALL, KEYS), "nest-keyall-keys": nested(KEY_ALL, KEYS), "nest-keys-all": nested(KEYS, PC_ALL),
    "nest-titleall-titles": nested(TITLE_ALL, TITLES), "nest-hierarchy-keys": nested(_ALLS["hierarchy"], KEYS),
    "nest-hierarchy-titles": nested(_ALLS["hierarchy"], TITLES),
    "nest-product": nested("[Product].[Product].[All Products]", "[Product].[Product].[Product].Members"),
    # the level itself, for the cell of the unknown member: MD has one, the Tabular table has not
    "products": scope("[Product].[Product].[Product].Members"),
    "nest-product-quantity": nested("[Product].[Product].[All Products]", "[Product].[Product].[Product].Members")
    .replace("= 7", f"= {C} * 2"),
    "nest-category": nested("[Product].[Category].[All Products]", "[Product].[Category].[Category].Members"),
    "nest-categories": nested("[Product].[Product Categories].[All Products]", "[Product].[Subcategory].[Subcategory].Members"),
    "depts": scope(f"{E}.[Department Name].[Department Name].Members"), "one-title-null": scope(ONE_TITLE, "NULL"),
    # dimensions without a parent-child hierarchy: the key sets its attributes
    "other-Customer-Gender": scope("[Customer].[Gender].[All Customers]", measure=UNRELATED),
    "other-Customer-City": scope("[Customer].[City].[All Customers]", measure=UNRELATED),
    "other-Product-Color": scope("[Product].[Color].[All Products]", measure=UNRELATED),
    "other-Product-Category": scope("[Product].[Category].[All Products]", measure=UNRELATED),
}
# members of the dimension in a tuple, no assignment: what stays of the row (docs/measurements/parent-child-tuple-2026-12-28.txt)
_M272 = f"{E}.[Employees].&[272]"
VARIANTS |= {f"tuple-{_n}": member(f"({R}, {_t})") for _n, _t in {
    "member": _M272, "key": ONE, "title": ONE_TITLE, "dept": DEPT, "member-title": f"{_M272}, {ONE_TITLE}",
    "title-member": f"{ONE_TITLE}, {_M272}", "member-dept-gender": f"{_M272}, {DEPT}, {GENDER}",
    "member-year": f"{_M272}, [Date].[Calendar Year].&[2012]", "member-all-title": f"{_M272}, {TITLE_ALL}",
    "all-title-one": f"{PC_ALL}, {ONE_TITLE}", "key-title": f"{ONE}, {ONE_TITLE}"}.items()}
VARIANTS |= {
    "tuple-all-title": member(f"({R}, {TITLE_ALL})"), "tuple-all-key": member(f"({R}, {KEY_ALL})"),
    "tuple-all-hierarchy": member(f"({R}, {_ALLS['hierarchy']})"), "tuple-parent": member(f"({R}, {E}.[Title].CurrentMember.Parent)"),
    "tuple-sum-titles": member(f"Sum({{{ONE_TITLE}, {E}.[Title].&[North American Sales Manager]}}, {R})"),
    "tuple-sum-keys": member(f"Sum({{{ONE}, {E}.[Employee].&[281]}}, {R})"),
    "tuple-user-key": member(f"({R}, {E}.[Employee Department].[Employee].&[272])"),
    "tuple-user-title": member(f"({R}, {E}.[Employee Department].[Title].&[Sales Representative])"),
    "tuple-user-parent": member(f"({R}, {E}.[Employee Department].CurrentMember.Parent)"),
    "tuple-user-sum": member(f"Sum({E}.[Employee Department].[Employee].Members, {R})"),
    "tuple-title-dept": member(f"({R}, {ONE_TITLE}, {DEPT})"), "tuple-gender-calc": CALC + member(f"([Measures].[Dbl], {GENDER})").replace("[Dbl] AS (", "[Tup] AS ("),
    "tuple-share": member(f"{R} / ({R}, {_M272})"),
    "tuple-calc": member(f"{R} * 2") + f"CREATE MEMBER CURRENTCUBE.[Measures].[Tup] AS ([Measures].[Dbl], {_M272});\n"}
# NULL on the All member, then a member with a member of another dimension
YEAR = "[Date].[Calendar Year].&[2012]"
for _n, _a, _o in (("one", "Product", _BIKE), ("sub", "Product", _SUB), ("category-one", "Category", _BIKE),
                   ("color-sub", "Color", _SUB), ("category", "Category", _CAT)):
    for _v, _value in (("null", "NULL"), ("quantity", f"{C} * 2")):
        VARIANTS[f"year-product-{_n}-{_v}"] = scope(_P.format(_a), _value) + scope(f"{_o}, {YEAR}", "5")
for _a in ("Product", "Category", "Subcategory", "Color"):      # the same without the year: what NULL leaves in the other cells
    for _o, _one in (("one", _BIKE), ("sub", _SUB), ("category", _CAT), ("color", _COLOR)):
        VARIANTS[f"null-product-{_a}-{_o}"] = scope(_P.format(_a), "NULL") + scope(_one, "5")
VARIANTS["null-product-Product-year"] = scope(_PALL, "NULL") + scope(YEAR, "5")
VARIANTS["null-product-Product-level"] = scope(_PALL, "NULL") + scope("[Product].[Product].[Product].Members", f"{C} * 2")
VARIANTS["null-product-Product-one-years"] = scope(_PALL, "NULL") + scope(f"{_BIKE}, [Date].[Calendar Year].[Calendar Year].Members", "5")
VARIANTS["year-product-one-first"] = scope(f"{_BIKE}, {YEAR}", "5") + scope(_PALL, "NULL")
VARIANTS["year-product-flat"] = scope(f"{_BIKE}, {YEAR}", "5")
# pairs that are converted without a measurement of their own, and the other order
VARIANTS |= {
    "pairs-title-dept": scope(TITLE_ALL) + scope(DEPT, "5"), "pairs-title-titles": scope(TITLE_ALL) + scope(TITLES, "5"),
    "pairs-gender-gender": scope(_ALLS["gender"]) + scope(GENDER, "5"), "pairs-dept-title": scope(DEPT_ALL) + scope(ONE_TITLE, "5"),
    "pairs-dept-first": scope(DEPT, "5") + scope(TITLE_ALL), "pairs-titles-first": scope(TITLES, "5") + scope(TITLE_ALL),
    "pairs-gender-first": scope(GENDER, "5") + scope(_ALLS["gender"]), "pairs-one-first": scope(ONE, "5") + scope(PC_ALL)}
_AMOUNT = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {A} * 1;\n"
ACCOUNT = {"acc-none": "", "acc-type": scope(f"{AC}.[Account Type].[All]", measure=A), "acc-key": scope(f"{AC}.[Account].[All]", measure=A),
           "acc-number": scope(f"{AC}.[Account Number].[All]", measure=A),
           "acc-calc-types": _AMOUNT + scope(f"{AC}.[Account Type].[Account Type].Members", measure="[Measures].[Dbl]"),
           "acc-tuple": f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({A}, {AC}.[Accounts].&[95]);\n",
           "acc-tuple-type": f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({A}, {AC}.[Accounts].&[95], "
                             f"{AC}.[Account Type].&[Expenditures]);\n",
           "acc-calc-one": _AMOUNT + scope(f"{AC}.[Account Type].&[Expenditures]", measure="[Measures].[Dbl]")}
VARIANTS |= ACCOUNT


# a whole level (or members) of one attribute, filters of attributes beside it on the rows
# (docs/measurements/level-assignment-2026-12-28.txt)
_QTY = f"{C} * 2"
_LEVEL = {a: f"[Product].[{a}].[{a}].Members" for a in ("Category", "Subcategory", "Color", "Product")}
for _a, _t in _LEVEL.items():
    VARIANTS[f"level-product-{_a}"] = scope(_t, _QTY)
    VARIANTS[f"level-product-null-{_a}"] = scope(_P.format("Product"), "NULL") + scope(_t, _QTY)
    VARIANTS[f"level-product-{_a}-constant"] = scope(_t)
VARIANTS |= {
    "level-product-null-own": scope(_P.format("Category"), "NULL") + scope(_LEVEL["Category"], _QTY),
    "level-product-null-sub-own": scope(_P.format("Subcategory"), "NULL") + scope(_LEVEL["Subcategory"], _QTY),
    "level-product-Category-Color": scope(f"{_LEVEL['Category']}, {_LEVEL['Color']}", _QTY),
    "level-product-category-member": scope(_CAT, _QTY), "level-product-sub-member": scope(_SUB, _QTY),
    "level-product-color-member": scope(_COLOR, _QTY),
    "level-product-sub-members": scope(f"{{{_SUB}, [Product].[Subcategory].&[1]}}", _QTY),
    "level-product-calc": CALC + scope(_LEVEL["Category"], _QTY, "[Measures].[Dbl]"),
    "level-product-calc-constant": CALC + scope(_LEVEL["Subcategory"], measure="[Measures].[Dbl]"),
}
_D = "[Date].[{0}].[{0}].Members"
for _n, _a in (("month", "Month Name"), ("quarter", "Calendar Quarter"), ("year", "Calendar Year"), ("day", "Day Name")):
    VARIANTS[f"level-date-{_n}"] = scope(_D.format(_a), _QTY)
VARIANTS |= {
    "level-date-month-day": scope(f"{_D.format('Month Name')}, {_D.format('Day Name')}", _QTY),
    "level-date-month-read": member(f"({R}, ParallelPeriod([Date].[Calendar].[Calendar Year], 1, [Date].[Calendar].CurrentMember))")
    + scope(_D.format("Month Name"), _QTY),
    "level-date-read-plain": member(f"({R}, ParallelPeriod([Date].[Calendar].[Calendar Year], 1, [Date].[Calendar].CurrentMember))"),
    "level-date-ytd-plain": member(f"Sum(YTD([Date].[Calendar].CurrentMember), {R})"),
    "level-date-month-ytd": member(f"Sum(YTD([Date].[Calendar].CurrentMember), {R})") + scope(_D.format("Month Name"), _QTY),
    # a constant does not add up: the period-to-date visits the members one by one
    "level-date-month-constant-ytd": member(f"Sum(YTD([Date].[Calendar].CurrentMember), {R})") + scope(_D.format("Month Name"), "7"),
}


# a level of a dimension that a reference dimension filters through a relationship (Reseller -> Geography)
_BT = "[Reseller].[Business Type].[Business Type].Members"
VARIANTS |= {"level-reseller-type": scope(_BT, f"{C} * 2"),
             "level-reseller-type-member": scope("[Reseller].[Business Type].&[Warehouse]", f"{C} * 2")}


NA = '( [Account].[Accounts].&amp;[95], [Measures].[Amount] ) = "NA";'


def attribute(dim, name):
    return (f"[{dim}].[{name}].[{name}].Members", f"'{dim}'[{name}]")


def groupings(name):
    """[(label, MDX rows, DAX columns, MDX path of a parent-child member or None, slicer, its DAX filter)]"""
    if name.startswith("other-"):
        _, dim, a = name.split("-")
        return [("total", None, (), None, "", "")] + [(x, attribute(dim, x)[0], (attribute(dim, x)[1],), None, "", "")
                                                      for x in (dim, a)]
    dim, hier, first, attrs = ("Account", "Accounts", 0, ("Account", "Account Type", "Account Number")) if name in ACCOUNT else \
        ("Employee", "Employees", 1, ("Employee", "Title", "Gender", "Department Name"))
    if name.startswith("seq-") and "product" not in name:      # attributes no assignment names
        attrs += ("Marital Status", "Sales Person Flag")
    path = f'Generate(Ascendants([{dim}].[{hier}].CurrentMember), [{dim}].[{hier}].CurrentMember.Name, "|")'
    level = [f"'{dim}'[{dim} Level {i:02d}]" for i in range(1, 7)]
    out = [("total", None, (), None, "", "")]
    for n in range(1, 6 if dim == "Employee" else 7):
        out.append((f"level {n}", f"[{dim}].[{hier}].Levels({n - 1 + first}).Members", tuple(level[:n]), path, "", ""))
    for a in attrs:
        rows, col = attribute(dim, a)
        out.append((a, rows, (col,), None, "", ""))
    if dim == "Employee":
        for x, y in (("Title", "Employee"), ("Department Name", "Title"), ("Gender", "Title"), ("Department Name", "Employee")):
            (r1, c1), (r2, c2) = attribute(dim, x), attribute(dim, y)
            out.append((f"{x} x {y}", f"{r1} * {r2}", (c1, c2), None, "", ""))
        if name.startswith("year-product"):
            (r1, c1), (r2, c2) = attribute("Product", "Subcategory"), attribute("Date", "Calendar Year")
            out.append(("Subcategory x year", f"{r1} * {r2}", (c1, c2), None, "", ""))
            (r1, c1) = attribute("Product", "Product")
            out.append(("Product x year", f"{r1} * {r2}", (c1, c2), None, "", ""))
        if "product" in name or name in ("colors", "nest-category", "nest-categories"):
            for a in ("Category", "Subcategory", "Color", "Product"):
                rows, col = attribute("Product", a)
                out.append((a, rows, (col,), None, "", ""))
            for x, y in (("Category", "Subcategory"), ("Category", "Color"), ("Subcategory", "Color")):
                (r1, c1), (r2, c2) = attribute("Product", x), attribute("Product", y)
                out.append((f"{x} x {y}", f"{r1} * {r2}", (c1, c2), None, "", ""))
        if name.startswith("level-product"):
            for a in ("Model Name",):
                rows, col = attribute("Product", a)
                out.append((a, rows, (col,), None, "", ""))
            for x, y in (("Color", "Product"), ("Category", "Model Name")):
                (r1, c1), (r2, c2) = attribute("Product", x), attribute("Product", y)
                out.append((f"{x} x {y}", f"{r1} * {r2}", (c1, c2), None, "", ""))
        if name.startswith("level-date"):
            for a in ("Month Name", "Day Name", "Calendar Quarter", "Day of Month"):
                rows, col = attribute("Date", a)
                out.append((a, rows, (col,), None, "", ""))
            for x, y in (("Month Name", "Day Name"), ("Calendar Year", "Day Name"), ("Calendar Quarter", "Day of Month")):
                (r1, c1), (r2, c2) = attribute("Date", x), attribute("Date", y)
                out.append((f"{x} x {y}", f"{r1} * {r2}", (c1, c2), None, "", ""))
        if name.startswith("level-reseller"):
            (r1, c1) = attribute("Reseller", "Business Type")
            (r2, c2) = attribute("Geography", "Country")
            out += [("Business Type", r1, (c1,), None, "", ""), ("Country", r2, (c2,), None, "", ""),
                    ("Business Type x Country", f"{r1} * {r2}", (c1, c2), None, "", "")]
            (r3, c3) = attribute("Reseller", "Product Line")
            out.append(("Product Line x Country", f"{r3} * {r2}", (c3, c2), None, "", ""))
        out.append(("Title x level 3", f"{attribute(dim, 'Title')[0]} * [{dim}].[{hier}].Levels(3).Members",
                    ("'Employee'[Title]", *level[:3]), path, "", ""))
        year = attribute("Date", "Calendar Year")
        out.append(("year", year[0], (year[1],), None, "", ""))
        out.append(("year, one manager", year[0], (year[1],), None, " WHERE ([Employee].[Employees].&[272])",
                    "TREATAS({\"" + MANAGER + "\"}, 'Employee'[Employee Level 03])"))
        out.append(("year, one title", year[0], (year[1],), None, f" WHERE ({ONE_TITLE})",
                    "TREATAS({\"Sales Representative\"}, 'Employee'[Title])"))
    return out


MANAGER = "Stephen Y. Jiang"        # EmployeeKey 272, third level


def write_project(name, proj):
    """The sample project with the statements of the variant at the end of its script."""
    shutil.copytree(PROJECT, proj, dirs_exist_ok=True)
    cube = os.path.join(proj, "Adventure Works.cube")
    with open(os.path.join(PROJECT, "Adventure Works.cube"), encoding="utf-8-sig") as f:
        text = f.read()
    if name in ACCOUNT:      # the sample assigns a text to one account: that refuses every assignment of [Amount]
        assert text.count(NA) == 1
        text = text.replace(NA, "")
    end = text.index("</Text>", text.index("<MdxScripts"))
    with open(cube, "w", encoding="utf-8-sig") as f:
        f.write(text[:end] + "\n" + escape(VARIANTS[name]) + text[end:])


def build(name, prefix, tab_prefix, code, tab_only):
    out = os.path.join(ROOT, "out", "parent-child-probe", name)
    proj, conv = os.path.join(out, "project"), os.path.join(out, f"model-{tab_prefix}")
    write_project(name, proj)
    try:
        tab_only or run(os.path.join(HERE, "deploy_md.py"), proj, "--as", port("as-md"), "--db-name", f"{prefix}-{name}-md",
                        "--sql-db", SQL_DB)
    except RuntimeError as e:
        return {"name": name, "error": f"MD refuses the script: {str(e)[-300:]}"}
    convert = (os.path.join(code, "cli.py"), "convert", proj, "--out", conv, "--database", SQL_DB, "--name",
               f"{tab_prefix}-{name}-tab")
    try:
        run(*convert)
        if name in ACCOUNT:      # custom rollup formulas of the accounts are in the data
            run(os.path.join(code, "check_sql.py"), conv, "--database", SQL_DB)
            run(*convert)
        run(os.path.join(HERE, "deploy.py"), os.path.join(conv, "tmdl"), "--as", port("as"), "--db-name",
            f"{tab_prefix}-{name}-tab", "--sql-db", SQL_DB)
    except RuntimeError as e:
        return {"name": name, "error": f"the model does not convert or deploy: {str(e)[-300:]}"}
    return {"name": name}


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def cells(name, prefix, tab_prefix):
    """{(grouping, member): (MD values, Tabular values)}"""
    out, skipped = {}, 0
    main = "Internet Sales Amount" if name.startswith(("unrelated", "other")) else "Reseller Sales Amount"
    measures = ["Amount" if name in ACCOUNT else main] + [x for x in ("Dbl", "Tup") if f"[{x}] AS" in VARIANTS[name]]
    n = len(measures)
    mds = ", ".join(f"[Measures].{ref(m)}" for m in measures)
    dms = ", ".join(f'"m{i}", {ref(m)}' for i, m in enumerate(measures))
    for label, rows, cols, path, where, flt in groupings(name):
        with_, shown = (f"WITH MEMBER [Measures].[p] AS {path} ", "[Measures].[p], ") if path else ("", "")
        on1 = f", {rows} ON 1" if rows else ""
        _, a = query(port("as-md"), f"{prefix}-{name}-md",
                     f"{with_}SELECT {{{shown}{mds}}} ON 0{on1} FROM [Adventure Works]{where}")
        _, b = query(port("as"), f"{tab_prefix}-{name}-tab",
                     f"EVALUATE SUMMARIZECOLUMNS({', '.join([*cols, *([flt] if flt else []), dms])})" if cols else
                     f"EVALUATE ROW({dms})")
        md, tab, twice = {}, {}, set()
        for r in a:
            if path:       # Ascendants: the member first, its All member last
                names = [x for x in reversed(str(r[-n - 1]).split("|")) if x != "All Employees"]
                key = tuple(map(str, r[:1])) * (len(cols) > len(names)) + tuple(names)
            else:
                key = tuple(map(str, r[:len(cols)]))
            if key in md:
                twice.add(key)
            md[key] = [number(v) for v in r[-n:]]
        for r in b:
            key = tuple(map(str, r[:len(cols)]))
            if path and (r[len(cols) - 1] is None or len(cols) > 1 and "Level" in cols[-2] and key[-1] == key[-2]):
                continue                                # a shorter branch repeats its last member, MD has no such row
            tab[key] = [number(v) for v in r[-n:]]
        # two members of one name (an employee with two rows) are one row in Tabular: not compared
        skipped += len(twice)
        for k in sorted((set(md) | set(tab)) - twice):
            out[f"{label}: {' / '.join(k)}"] = (md.get(k, [None] * n), tab.get(k, [None] * n))
    return out, skipped


def compare(built, prefix, tab_prefix):
    """(1 when the variant has rows that differ or cannot be compared, the lines to print)"""
    name = built["name"]
    if "error" in built:
        return 1, [f"== {name}: {built['error']}"]
    try:
        got, skipped = cells(name, prefix, tab_prefix)
    except Exception as e:      # a refused measure is a blank placeholder; anything else is said
        return 1, [f"== {name}: cannot be compared: {str(e).splitlines()[0][:300]}"]
    with open(os.path.join(ROOT, "out", "parent-child-probe", name, f"cells-{tab_prefix}.json"), "w", encoding="utf-8") as f:
        json.dump(got, f, indent=1)
    diff = {k: v for k, v in got.items() if not all(same(x, y) for x, y in zip(*v))}
    total = got["total: "]
    lines = [f"== {name}: {len(got)} rows, {len(diff)} differ ({skipped} names of two members left out); total MD {total[0]} "
             f"Tabular {total[1]}"]
    by = {}
    for k in diff:
        by.setdefault(k.split(":")[0], []).append(k)
    lines += [f"   {g}: {len(ks)} differ, e.g. {[(k.split(': ')[1], *diff[k]) for k in ks[:2]]}" for g, ks in by.items()]
    return int(bool(diff)), lines


def drop(server, name):
    """Delete a database this probe created: a hundred copies of the project fill the memory of the engines."""
    import tom
    tom.load()
    from Microsoft.AnalysisServices import Server
    srv = Server()
    srv.Connect(f"Data Source={server}")
    try:
        db = srv.Databases.FindByName(name)
        if db is not None:
            db.Drop()
    finally:
        srv.Disconnect()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--prefix", default="pc")
    ap.add_argument("--tab-prefix")
    ap.add_argument("--compare-only", action="store_true")
    ap.add_argument("--tab-only", action="store_true")
    ap.add_argument("--drop", action="store_true", help="delete the databases of a variant once it is compared")
    ap.add_argument("--code", default=os.path.join(ROOT, "md2tab"))
    a = ap.parse_args()
    names, tab_prefix = a.only.split(",") if a.only else list(VARIANTS), a.tab_prefix or a.prefix

    def one(name):
        built = {"name": name} if a.compare_only else build(name, a.prefix, tab_prefix, a.code, a.tab_only)
        if "does not exist in the server" in built.get("error", ""):       # another variant was deleted meanwhile
            built = build(name, a.prefix, tab_prefix, a.code, a.tab_only)
        try:
            return compare(built, a.prefix, tab_prefix)
        finally:
            if a.drop:
                drop(port("as"), f"{tab_prefix}-{name}-tab")
                drop(port("as-md"), f"{a.prefix}-{name}-md")

    bad = 0
    with concurrent.futures.ThreadPoolExecutor(3) as ex:
        for differs, lines in ex.map(one, names):
            bad += differs
            print("\n".join(lines), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
