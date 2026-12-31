"""What FREEZE outside a SCOPE does on MD, and whether the converted Tabular model shows the same cells.

Every variant is a short script on the synthetic demo cube (samples/scope-demo, database MD2TabScopeDemo). For each
one: write a project, deploy it to MD, convert it, deploy the result to Tabular, compare Quantity and Sales Amount
at the grand total, by region and by store (version Actual).

  python tools/freeze_probe.py [--only v1,v2] [--prefix freeze-probe] [--tab-prefix P] [--compare-only] [--tab-only]
                                [--code <md2tab folder of another version>]
Needs LocalDB with MD2TabScopeDemo and both private engines (tools/start_as.ps1, also -Mode multidimensional). An empty
data folder keeps the engines fast: start_as.ps1 -DataRoot F and --data-root F here (or MD2TAB_DATA_ROOT for both).
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from tom import port  # noqa: E402

SQL_DB = "MD2TabScopeDemo"
NULL_Q = "SCOPE([Measures].[Quantity], [Store].[Store].&[-1]);\n    THIS = NULL;\nEND SCOPE;\n"
NULL_S = "SCOPE([Measures].[Sales Amount], [Store].[Store].&[-1]);\n    THIS = NULL;\nEND SCOPE;\n"
ALL_Q = "([Measures].[Quantity], [Store].[Store].[All])"
VARIANTS = {
    "none": NULL_Q,
    "before": f"FREEZE({ALL_Q});\n" + NULL_Q,
    "before-bare": "FREEZE [Measures].[Quantity], [Store].[Store].[All];\n" + NULL_Q,
    "after": NULL_Q + f"FREEZE({ALL_Q});\n",
    "between": NULL_Q + f"FREEZE({ALL_Q});\n" + NULL_Q.replace("&[-1]", "&[1]"),
    "own-scope": "SCOPE([Measures].[Quantity], [Store].[Store].[All]);\n    FREEZE(THIS);\nEND SCOPE;\n" + NULL_Q,
    "no-measure": "FREEZE([Store].[Store].[All]);\n" + NULL_Q + NULL_S,
    "other-measure": "FREEZE(([Measures].[Cost Amount], [Store].[Store].[All]));\n" + NULL_Q,
    "whole-measure": "FREEZE([Measures].[Quantity]);\n" + NULL_Q,
}
# the whole measure replaced after a FREEZE: does MD keep the frozen cells at their old value?
def _replace(value, freeze="", inside=""):
    return f"{freeze}SCOPE([Measures].[Quantity]);\n{inside}    THIS = {value};\nEND SCOPE;\n"


for _value, _word in (("7", "seven"), ("0", "zero"), ("NULL", "null")):
    VARIANTS[_word] = _replace(_value)
    VARIANTS[f"whole-then-{_word}"] = _replace(_value, "FREEZE([Measures].[Quantity]);\n")
    VARIANTS[f"all-then-{_word}"] = _replace(_value, f"FREEZE({ALL_Q});\n")
    VARIANTS[f"store-then-{_word}"] = _replace(_value, "FREEZE(([Measures].[Quantity], [Store].[Store].&[1]));\n")
    VARIANTS[f"every-then-{_word}"] = _replace(_value, "FREEZE([Store].[Store].[All]);\n")
    VARIANTS[f"scope-then-{_word}"] = _replace(
        _value, "SCOPE([Measures].[Quantity], [Store].[Store].&[1]);\n    FREEZE(THIS);\nEND SCOPE;\n")
    VARIANTS[f"inside-then-{_word}"] = _replace(_value, inside="    FREEZE(THIS);\n")
# other shapes of the constant after a FREEZE (all compared like the variants above)
_Q = "[Measures].[Quantity]"
_FZ = f"FREEZE({_Q});\n"
VARIANTS["bare-then-zero"] = _FZ + f"{_Q} = 0;\n"
VARIANTS["members-then-zero"] = _FZ + "SCOPE([Measures].Members);\n    THIS = 0;\nEND SCOPE;\n"
VARIANTS["assign-freeze-zero"] = (f"SCOPE({_Q}, [Store].[Store].&[1]);\n    THIS = 5;\nEND SCOPE;\n" + _FZ +
                                  _replace("0"))
VARIANTS["frozen-all-written"] = (f"FREEZE({ALL_Q});\nSCOPE({_Q}, [Store].[Store].[All]);\n    THIS = 7;\n"
                                  "END SCOPE;\n")
VARIANTS["whole-then-expression"] = _replace("[Measures].[Sales Amount] * 0 + 3", _FZ)
VARIANTS["expression"] = _replace("[Measures].[Sales Amount] * 0 + 3")
# MD only, with their own query: a calculated measure and the members of the utility dimension
_PV = "[Period View].[Period View]"
_UTILITY = f"SCOPE({_Q}, {_PV}.&[2]);\n    THIS = ({_PV}.&[1]) * 2;\nEND SCOPE;\n"
_BY_VIEW = (f"SELECT {{{_Q}}} ON 0, {_PV}.{_PV.split('.')[1]}.Members ON 1 FROM [Retail Planning] "
            "WHERE ([Version].[Version].&[1])")
_CALC = f"CREATE MEMBER CURRENTCUBE.[Measures].[Calc Q] AS {_Q};\n"
_CALC_ZERO = "SCOPE([Measures].[Calc Q]);\n    THIS = 0;\nEND SCOPE;\n"
_BY_STORE = ("SELECT {[Measures].[Calc Q]} ON 0, [Store].[Geography].AllMembers ON 1 FROM [Retail Planning] "
             "WHERE ([Version].[Version].&[1])")
MD_ONLY = {
    "calc": (_CALC, _BY_STORE),
    "calc-then-zero": (_CALC + "FREEZE([Measures].[Calc Q]);\n" + _CALC_ZERO, _BY_STORE),
    "utility": (_UTILITY, _BY_VIEW),
    "utility-whole-then-zero": (_UTILITY + _FZ + _replace("0"), _BY_VIEW),
    "whole-utility-then-zero": (_FZ + _UTILITY + _replace("0"), _BY_VIEW),
}
# the FREEZE shapes the converter drops before a whole-measure replacement (mdx_scope.idle_freezes), on other key
# attributes, after an earlier assignment, and with the utility dimension confirmed by check_sql.py (UTILITY)
for _name, _freeze in (("product-all", f"({_Q}, [Product].[Product].[All])"),
                       ("product-member", f"({_Q}, [Product].[Product].&[1])"),
                       ("date-all", f"({_Q}, [Date].[Date].[All])"),
                       ("date-member", f"({_Q}, [Date].[Date].&[20250110])"),
                       ("product-every", "[Product].[Product].[All]")):
    VARIANTS[f"{_name}-then-seven"] = _replace("7", f"FREEZE({_freeze});\n")
_PART = f"SCOPE({_Q}, [Store].[Store].&[1]);\n    THIS = 5;\nEND SCOPE;\n"
VARIANTS["assign-freeze-seven"] = _PART + _replace("7", _FZ)
VARIANTS["every-then-two"] = (f"FREEZE([Store].[Store].[All]);\n" + _replace("7") +
                              "SCOPE([Measures].[Sales Amount]);\n    THIS = 0;\nEND SCOPE;\n")

_PV1 = f"{_PV}.&[1]"
_OWN = f"SCOPE({_Q}, [Store].[Store].&[1]);\n    FREEZE(THIS);\nEND SCOPE;\n"
UTILITY = set()


def _utility(name, freeze="", value="7", inside="", before="", items=_UTILITY):
    VARIANTS[f"pv-{name}"] = before + _replace(value, freeze, inside) + items
    UTILITY.add(f"pv-{name}")


_utility("none")
_utility("whole", _FZ)
_utility("whole-named", f"FREEZE(({_Q}, {_PV1}));\n")
_utility("all", f"FREEZE({ALL_Q});\n")
_utility("all-named", f"FREEZE(({_Q}, [Store].[Store].[All], {_PV1}));\n")
_utility("store", f"FREEZE(({_Q}, [Store].[Store].&[1]));\n")
_utility("store-named", f"FREEZE(({_Q}, [Store].[Store].&[1], {_PV1}));\n")
_utility("every", "FREEZE([Store].[Store].[All]);\n")
_utility("every-named", f"FREEZE(([Store].[Store].[All], {_PV1}));\n")
_utility("scope", _OWN)
_utility("inside", inside="    FREEZE(THIS);\n")
_utility("assign-whole", _FZ, before=_PART)
_utility("whole-zero", _FZ, value="0")
_utility("whole-null", _FZ, value="NULL")
# the dimension confirmed by items of another measure only
_utility("other-items", _FZ, items=_UTILITY.replace(_Q, "[Measures].[Sales Amount]"))

# who else sees the frozen measure: a calculated measure ([Dbl]) and an assignment of another measure that reads it
_DBL = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 2;\n"
_READ = f"SCOPE([Measures].[Sales Amount]);\n    THIS = {_Q};\nEND SCOPE;\n"
EXTRA = {}                  # variant -> measures compared besides MEASURES
for _name, _freeze in (("none", ""), ("whole", _FZ), ("all", f"FREEZE({ALL_Q});\n"),
                       ("member", f"FREEZE(({_Q}, [Store].[Store].&[1]));\n"),
                       ("every", "FREEZE([Store].[Store].[All]);\n"), ("scope", _OWN)):
    VARIANTS[f"calc-{_name}"] = _DBL + _replace("7", _freeze)
    EXTRA[f"calc-{_name}"] = ["Dbl"]
    VARIANTS[f"reads-{_name}"] = _freeze + _READ + _replace("7")
    VARIANTS[f"reads-after-{_name}"] = _freeze + _replace("7") + _READ
VARIANTS["calc-inside"] = _DBL + _replace("7", inside="    FREEZE(THIS);\n")
VARIANTS["calc-after-every"] = "FREEZE([Store].[Store].[All]);\n" + _replace("7") + _DBL
EXTRA["calc-inside"] = EXTRA["calc-after-every"] = ["Dbl"]
_INSIDE = _replace("7", inside="    FREEZE(THIS);\n")
VARIANTS["reads-inside"] = _READ + _INSIDE
VARIANTS["reads-after-inside"] = _INSIDE + _READ
VARIANTS["calc-after-inside"] = _INSIDE + _DBL
for _name, _freeze in (("whole", _FZ), ("all", f"FREEZE({ALL_Q});\n"),
                       ("member", f"FREEZE(({_Q}, [Store].[Store].&[1]));\n"), ("scope", _OWN)):
    VARIANTS[f"calc-after-{_name}"] = _replace("7", _freeze) + _DBL
for _name in ("inside", "whole", "all", "member", "scope"):
    EXTRA[f"calc-after-{_name}"] = ["Dbl"]
# a reader that its own FREEZE holds back: MD keeps the value it had before the read measure was replaced
_FS = "FREEZE([Measures].[Sales Amount]);\n"
_READ_THIS = f"SCOPE([Measures].[Sales Amount]);\n    THIS = {_Q};\n    FREEZE(THIS);\nEND SCOPE;\n"
VARIANTS["m2-whole"] = _FZ + _READ + _FS + _replace("7")
VARIANTS["m2-all"] = f"FREEZE({ALL_Q});\n" + _READ + _FS + _replace("7")
VARIANTS["m2-inside"] = _READ + _FS + _INSIDE
VARIANTS["m2-this"] = _FZ + _READ_THIS + _replace("7")
VARIANTS["stale-freeze"] = _READ + _FS + _replace("7")
VARIANTS["stale-this"] = _READ_THIS + _replace("7")

# the utility dimension without any FREEZE: which cells of its members a script fills (docs/utility-dimension-scope.md)
_S = "[Measures].[Sales Amount]"
_SEVEN = _replace("7")


def _item(k, expr, measures=_Q, more=""):
    head = ", ".join(x for x in (measures, f"{_PV}.&[{k}]", more) if x)
    return f"SCOPE({head});\n    THIS = {expr};\nEND SCOPE;\n"


def _whole(measure, value):
    return f"SCOPE({measure});\n    THIS = {value};\nEND SCOPE;\n"


_STORES = "[Store].[Store].[Store].Members"
_PTD = f"Aggregate(PeriodsToDate([Date].[Calendar].[Year], [Date].[Calendar].CurrentMember), {_PV1})"
_CUR, _TWICE = f"({_PV}.&[1])", f"({_PV}.&[1]) * 2"
for _name, _script, _extra in (
        # one member filled for one measure, nothing else assigned
        ("item-only", _item(2, _TWICE), []),
        ("two-items", _item(2, _TWICE) + _item(2, f"{_CUR} * 3", _S), []),
        ("both-measures", _item(2, _TWICE, f"{{{_Q}, {_S}}}"), []),
        ("every-then-one", _SEVEN + _item(2, _TWICE, "") + _item(2, f"{_CUR} * 3"), []),
        ("one-then-every", _SEVEN + _item(2, f"{_CUR} * 3") + _item(2, _TWICE, ""), []),
        ("every-measure", _SEVEN + _item(2, _TWICE, ""), []),
        # the constant under restricted items
        ("item-store", _SEVEN + _item(2, _TWICE, _Q, "[Store].[Store].&[1]"), []),
        ("item-grain", _SEVEN + _item(2, _TWICE, _Q, _STORES), []),
        ("item-version", _SEVEN + _item(2, _TWICE, "", "[Version].[Version].&[2]"), []),
        ("item-reads-constant", _SEVEN + _item(2, f"({_Q}, {_PV}.&[3]) * 2", _S), []),
        ("item-reads-item", _SEVEN + _item(2, _TWICE) + _item(3, f"({_PV}.&[2]) + 1"), []),
        ("item-minus", _SEVEN + _item(5, f"{_PV}.&[1] - {_PV}.&[2]", ""), []),
        ("two-constants", _SEVEN + _whole(_S, "0") + _item(2, _TWICE), []),
        ("const-null", _SEVEN + _whole(_Q, "NULL") + _item(2, _TWICE), []),
        ("part-then-seven", _PART + _SEVEN + _item(2, _TWICE), []),
        # not a constant of the whole measure
        ("part", _PART + _item(2, _TWICE), []),
        ("seven-then-part", _SEVEN + _PART + _item(2, _TWICE), []),
        ("seven-then-null", _SEVEN + NULL_Q + _item(2, _TWICE), []),
        ("plus-three", _whole(_Q, f"{_S} * 0 + 3") + _item(2, _TWICE), []),
        ("times-two", _whole(_Q, f"{_S} * 2") + _item(2, _TWICE), []),
        ("half", _whole(_Q, f"{_S} / 2") + _item(2, _TWICE), []),
        ("reader", _SEVEN + _whole(_S, _Q) + _item(2, _TWICE), []),
        ("reads-item", _whole(_S, _Q) + _item(2, _TWICE), []),
        ("part-covered", _PART + "".join(_item(k, _TWICE) for k in range(2, 7)), []),
        ("null-store", NULL_Q + _item(2, _TWICE), []),
        # the item reads its own member
        ("own-this", _SEVEN + _item(2, "THIS * 2"), []),
        ("own-measure", _item(2, f"{_Q} * 2"), []),
        ("own-other", _item(2, f"{_S} * 2"), []),
        ("own-version", _item(2, "[Version].[Version].&[1]", ""), []),
        # calculated measures
        ("calc", _DBL + _SEVEN + _item(2, f"{_CUR} * 3"), ["Dbl"]),
        ("calc-every", _DBL + _SEVEN + _item(2, f"{_CUR} * 3", ""), ["Dbl"]),
        ("calc-plus", _DBL.replace("* 2", "+ 1") + _item(2, f"{_CUR} * 3"), ["Dbl"]),
        ("calc-member", _DBL.replace(f"{_Q} * 2", f"({_Q}, {_PV1}) * 2") + _item(2, f"{_CUR} * 3"), ["Dbl"]),
        ("calc-assigned", _DBL + _item(2, f"{_CUR} * 3", "[Measures].[Dbl]"), ["Dbl"]),
        ("calc-mixed", _DBL + _SEVEN + _item(2, f"{_CUR} * 3", "") + _item(2, f"{_CUR} * 5"), ["Dbl"]),
        # assignments of a part after an assignment of the whole measure
        ("two-then-part", _whole(_Q, f"{_S} * 2") + _PART + "".join(_item(k, _TWICE) for k in range(2, 7)), []),
        ("three-then-part", _whole(_Q, f"{_S} * 0 + 3") + _PART + "".join(_item(k, _TWICE) for k in range(2, 7)), []),
        ("seven-then-level", _SEVEN + _whole(f"{_Q}, {_STORES}", "5") +
         "".join(_item(k, _TWICE) for k in range(2, 7)), []),
        ("item-store-only", _item(2, _TWICE, _Q, "[Store].[Store].&[1]"), []),
        ("item-then-store", _item(2, _TWICE) + _item(2, "5", _Q, "[Store].[Store].&[1]"), []),
        ("item-seven-store", _item(2, "7") + _item(2, "5", _Q, "[Store].[Store].&[1]"), []),
        ("item-number", _item(2, "7"), []),
        ("item-null", _SEVEN + _item(2, "NULL"), []),
        ("item-later", _item(5, f"{_PV}.&[1] - {_PV}.&[2]") + _item(2, _TWICE), []),
        # time navigation of the constant
        ("ytd", _SEVEN + _item(3, _PTD), []),
        ("sum-set", _SEVEN + _item(2, f"Sum({_STORES}, {_PV1})"), []),
        ("ytd-other", _SEVEN + _item(3, _PTD, _S), []),
        ("parallel", _SEVEN + _item(2, f"({_PV1}, ParallelPeriod([Date].[Calendar].[Year], 1, "
                                       "[Date].[Calendar].CurrentMember))"), []),
        ("calc-second", _DBL.replace(f"{_Q} * 2", f"({_Q}, {_PV}.&[2]) * 2") + _item(2, f"{_CUR} * 3"), ["Dbl"]),
        ("calc-whole", _DBL + _whole("[Measures].[Dbl]", "9") + _item(2, f"{_CUR} * 3"), ["Dbl"]),
        ("calc-grain", _DBL + _SEVEN + _item(2, f"{_CUR} * 3", _Q, _STORES), ["Dbl"])):
    VARIANTS[f"us-{_name}"] = _script
    UTILITY.add(f"us-{_name}")
    if _extra:
        EXTRA[f"us-{_name}"] = _extra
# values that do not add up (or do) before an assignment of some members, no utility dimension
_C, _V1, _P1 = "[Measures].[Cost Amount]", "[Version].[Version].&[1]", "[Product].[Product].&[1]"
_REGION, _REGIONS = "[Store].[Region]", "[Store].[Region].[Region].Members"
_S5 = _whole(f"{_S}, [Store].[Store].&[1]", "5")
for _name, _script in (
        ("reader", _SEVEN + _whole(_S, _Q) + _S5),
        ("reader-twice", _SEVEN + _whole(_Q, "THIS * 2") + _PART),
        ("all-coord", _whole(_Q, f"({_S}, [Store].[Store].[All])") + _PART),
        ("store2-coord", _whole(_Q, f"({_S}, [Store].[Store].&[2])") + _PART),
        ("version-coord", _whole(_Q, f"({_S}, [Version].[Version].&[3])") + _PART),
        ("version", _whole(f"{_Q}, {_V1}", "7") + _whole(f"{_Q}, {_V1}, [Store].[Store].&[1]", "5")),
        ("version-all", _whole(f"{_Q}, {_V1}", "7") + _PART),
        ("version-other", _whole(f"{_Q}, [Version].[Version].&[2]", "7") +
         _whole(f"{_Q}, {_V1}, [Store].[Store].&[1]", "5")),
        ("chain", _whole(_C, f"{_S} / 2 + 1") + _whole(_Q, _C) + _PART),
        ("max", _whole(_Q, "[Measures].[Unit Cost]") + _PART),
        ("zero", _whole(_Q, "0") + _PART),
        ("zero-null", _whole(_Q, "0") + NULL_Q),
        ("zero-two", _whole(_Q, "0") + _PART + _PART.replace("&[1]", "&[2]").replace("5", "3")),
        ("regions", _whole(f"{_Q}, {_REGION}.{_REGION.split('.')[1]}.Members", "7") + _PART),
        ("region-one", _whole(f"{_Q}, {_REGION}.&[1]", "7") + _PART),
        ("stores", _whole(f"{_Q}, {_STORES}", "7") + _PART),
        ("stores-region", _whole(f"{_Q}, {_STORES}", "7") + _whole(f"{_Q}, {_REGION}.&[1]", "5")),
        ("stores-product", _whole(f"{_Q}, {_STORES}", "7") + _whole(f"{_Q}, {_P1}", "5")),
        # the upper attribute of a hierarchy first, then a member below it
        ("regions-only", _whole(f"{_Q}, {_REGIONS}", _S)),
        ("regions-seven", _whole(f"{_Q}, {_REGIONS}", "7")),
        ("region-zero", _whole(f"{_Q}, {_REGION}.&[0]", "7")),
        ("regions-linear", _whole(f"{_Q}, {_REGIONS}", _S) + _PART),
        ("region-two", _whole(f"{_Q}, {_REGION}.&[2]", f"{_S} * 2") + _PART),
        ("regions-null", _whole(f"{_Q}, {_REGIONS}", "NULL") + _PART),
        ("regions-read", _whole(f"{_Q}, {_REGIONS}", _S) + _whole(_C, _Q) +
         _whole(f"{_C}, [Store].[Store].&[1]", "5")),
        ("years-month", _whole(f"{_Q}, [Date].[Year].[Year].Members", _S) +
         _whole(f"{_Q}, [Date].[Month].&[202401]", "5")),
        ("regions-product", _whole(f"{_Q}, {_REGIONS}", _S) + _whole(f"{_Q}, {_P1}", "5")),
        ("years-store", _whole(f"{_Q}, [Date].[Year].[Year].Members", _S) + _PART),
        ("store-store", _PART + _PART.replace("&[1]", "&[2]").replace("5", "3")),
        ("store-product", _PART + _whole(f"{_Q}, {_P1}", "3"))):
    VARIANTS[f"ue-{_name}"] = _script
EXTRA["ue-regions-read"] = ["Cost Amount"]
_REST = "".join(_item(k, _TWICE) for k in range(3, 7))
for _name, _script in (
        ("item-const-part", _SEVEN + _item(2, _TWICE) + _item(2, "5", _Q, "[Store].[Store].&[1]")),
        ("item-of-item-part", _item(2, "7") + _item(3, f"({_PV}.&[2])") + _item(3, "5", _Q, "[Store].[Store].&[1]")),
        ("zero-part", _whole(_Q, "0") + _PART + _item(2, _TWICE) + _REST),
        ("item-regions-store", _item(2, _TWICE, _Q, _REGIONS) + _item(2, "5", _Q, "[Store].[Store].&[1]")),
        ("reads-refused", _SEVEN + _PART + _item(2, f"({_Q}, {_PV1}) * 2", _S))):
    VARIANTS[f"us-{_name}"] = _script
    UTILITY.add(f"us-{_name}")
VARIANTS["us-this-alone"] = _item(2, "THIS * 2")
UTILITY.add("us-this-alone")
VARIANTS["cs-ytd"] = ("CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS Aggregate(PeriodsToDate([Date].[Calendar].[Year], "
                      f"[Date].[Calendar].CurrentMember), {_Q});\n" + _SEVEN)
# a calculated measure (or another assigned one) that sums a measure whose cells do not add up over members
_YTD = "Aggregate(PeriodsToDate([Date].[Calendar].[Year], [Date].[Calendar].CurrentMember), {})"
_SUM = _YTD.replace("Aggregate", "Sum")
_AS = "CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {};\n"
for _name, _script in (
        ("ytd-sum", _AS.format(_SUM.format(_Q)) + _SEVEN),
        ("ytd-stores", _AS.format(_YTD.format(_Q)) + _whole(f"{_Q}, {_STORES}", "7")),
        ("ytd-months", _AS.format(_YTD.format(_Q)) + _whole(f"{_Q}, [Date].[Month].[Month].Members", "7")),
        ("ytd-ratio", _AS.format(_YTD.format(_Q)) + _whole(_Q, f"{_S} / {_C}")),
        ("ytd-double", _AS.format(_YTD.format(_Q)) + _whole(_Q, f"{_S} * 2")),
        ("ytd-version", _AS.format(_YTD.format(_Q)) + _whole(f"{_Q}, {_V1}", "7")),
        ("ytd-tuple", _AS.format(_YTD.format(f"({_Q}, [Store].[Store].&[1])")) + _SEVEN),
        ("ytd-max", _AS.format(_YTD.format("[Measures].[Unit Cost]")) + _whole("[Measures].[Unit Cost]", f"{_S} / {_Q}")),
        ("ytd-through", _AS.format(_YTD.format("[Measures].[Four]")).replace("CREATE", f"CREATE MEMBER CURRENTCUBE."
         f"[Measures].[Four] AS {_Q} * 2;\nCREATE", 1) + _SEVEN),
        ("ytd-step", _AS.format(f"{_C} * 1") + _whole(_C, _YTD.format(_Q)) + _SEVEN),
        ("ytd-quarters", _AS.format(_YTD.format(_Q)) + _whole(f"{_Q}, [Date].[Quarter].[Quarter].Members", "7")),
        ("ytd-store-ratio", _AS.format(_YTD.format(_Q)) + _whole(f"{_Q}, {_STORES}", f"{_S} / {_C}")),
        ("sum-ratio", _AS.format(f"Sum({{[Store].[Store].&[1], [Store].[Store].&[2]}}, {_Q})") +
         _whole(f"{_Q}, [Date].[Month].[Month].Members", f"{_S} / {_C}")),
        ("sum-versions", _AS.format(f"Sum({{{_V1}, [Version].[Version].&[2]}}, {_Q})") + _SEVEN),
        ("sum-version-part", _AS.format(f"Sum({{{_V1}, [Version].[Version].&[2]}}, {_Q})") + _whole(f"{_Q}, {_V1}", _S)),
        ("sum-set", _AS.format(f"Sum({{[Store].[Store].&[1], [Store].[Store].&[2]}}, {_Q})") + _SEVEN),
        ("sum-members", _AS.format(f"Sum({_STORES}, {_Q})") + _SEVEN)):
    VARIANTS[f"cs-{_name}"] = _script
# the second argument of Aggregate() over a period-to-date, with no assignment in the script
_FOUR = f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS {_Q} * 2;\n"
for _name, _arg in (("stored", _Q), ("tuple", f"({_Q}, [Store].[Store].&[1])"), ("calculated", "[Measures].[Four]"),
                    ("calculated-times", "[Measures].[Four] * 1"), ("calculated-minus", "-[Measures].[Four]"),
                    ("calculated-iif", "IIF(1 = 1, [Measures].[Four], NULL)"), ("stored-times", f"{_Q} * 2"),
                    ("stored-paren", f"({_Q})")):
    VARIANTS[f"cs-plain-{_name}"] = _FOUR + _AS.format(_YTD.format(_arg))
VARIANTS["cs-plain-sum-tuple"] = _FOUR + _AS.format(_SUM.format(f"({_Q}, [Store].[Store].&[1])"))
VARIANTS["cs-plain-sum-calculated"] = _FOUR + _AS.format(_SUM.format("[Measures].[Four]"))
VARIANTS["cs-plain-none"] = _FOUR + _AS.format(_YTD.replace(", {})", ")"))
for _name in [n for n in VARIANTS if n.startswith("cs-")]:
    EXTRA[_name] = ["Dbl"]
# a member the script creates on the utility dimension
MD_ONLY["utility-created"] = (f"CREATE MEMBER CURRENTCUBE.{_PV}.[Diff] AS {_PV}.&[1] - {_PV}.&[2];\n" + _SEVEN +
                              _UTILITY, _BY_VIEW.replace(".Members ON 1", ".AllMembers ON 1").replace(
                                  f"{{{_Q}}}", f"{{{_Q}, {_S}}}"))
for _name, _script in (("linear", _whole(_Q, f"{_S} * 2")), ("default", _whole(_Q, f"({_S}, {_PV1})")),
                       ("null", NULL_Q)):
    MD_ONLY[f"created-{_name}"] = (MD_ONLY["utility-created"][0].split(_SEVEN)[0] + _script + _UTILITY,
                                   MD_ONLY["utility-created"][1])
# a FREEZE of a calculated measure whose source measure is replaced later
_FD = "FREEZE([Measures].[Dbl]);\n"
for _name, _script in (
        ("none", _DBL + _SEVEN), ("whole", _DBL + _FD + _SEVEN),
        ("all", _DBL + "FREEZE(([Measures].[Dbl], [Store].[Store].[All]));\n" + _SEVEN),
        ("member", _DBL + "FREEZE(([Measures].[Dbl], [Store].[Store].&[1]));\n" + _SEVEN),
        ("scope", _DBL + "SCOPE([Measures].[Dbl]);\n    FREEZE(THIS);\nEND SCOPE;\n" + _SEVEN),
        ("after", _DBL + _SEVEN + _FD), ("null-store", _DBL + _FD + NULL_Q),
        ("chain", _DBL + "CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS [Measures].[Dbl] * 2;\n"
         "FREEZE([Measures].[Four]);\n" + _SEVEN)):
    VARIANTS[f"cf-{_name}"] = _script
    EXTRA[f"cf-{_name}"] = ["Dbl"] + (["Four"] if _name == "chain" else [])

# a FREEZE that reaches a calculated measure through a named set or [Measures].AllMembers, and a dependency through a
# calculated member on another dimension (docs/freeze-outside-scope.md, gp-*)
_MS = "CREATE SET CURRENTCUBE.[MS] AS {[Measures].[Dbl]};\n"
_AM = "[Measures].AllMembers"
_X = "CREATE MEMBER CURRENTCUBE.[Store].[Store].[All].[X] AS ([Measures].[Quantity], [Store].[Store].&[1]);\n"
_OTHER = "CREATE MEMBER CURRENTCUBE.[Measures].[Other] AS ([Measures].[Sales Amount], [Store].[Store].[X]);\n"


def _frozen(what):
    return f"SCOPE({what});\n    FREEZE(THIS);\nEND SCOPE;\n"


for _name, _script, _extra in (
        ("ns-whole", _DBL + _MS + "FREEZE([MS]);\n" + _SEVEN, "Dbl"),
        ("ns-tuple", _DBL + _MS + "FREEZE(([MS], [Store].[Store].[All]));\n" + _SEVEN, "Dbl"),
        ("ns-nested", _DBL + _MS + "CREATE SET CURRENTCUBE.[MS2] AS [MS];\nFREEZE([MS2]);\n" + _SEVEN, "Dbl"),
        ("ns-between", _DBL + _MS + NULL_Q + "FREEZE([MS]);\n" + _SEVEN, "Dbl"),
        ("sc-between", _DBL + _MS + NULL_Q + _frozen("[MS]") + _SEVEN, "Dbl"),
        ("ns-after", _DBL + _MS + _SEVEN + "FREEZE([MS]);\n", "Dbl"),
        ("sc-set", _DBL + _MS + _frozen("[MS]") + _SEVEN, "Dbl"),
        ("sc-set-all", _DBL + _MS + _frozen("[MS], [Store].[Store].[All]") + _SEVEN, "Dbl"),
        ("am-whole", _DBL + f"FREEZE({_AM});\n" + _SEVEN, "Dbl"),
        ("am-all", _DBL + f"FREEZE(({_AM}, [Store].[Store].[All]));\n" + _SEVEN, "Dbl"),
        ("am-scope", _DBL + _frozen(_AM) + _SEVEN, "Dbl"),
        ("am-between", _DBL + NULL_Q + f"FREEZE({_AM});\n" + _SEVEN, "Dbl"),
        ("mm-whole", _DBL + "FREEZE([Measures].Members);\n" + _SEVEN, "Dbl"),
        ("mc-whole", _DBL + "FREEZE([Measures].Children);\n" + _SEVEN, "Dbl"),
        ("acm-whole", _DBL + "FREEZE(AddCalculatedMembers([Measures].Members));\n" + _SEVEN, "Dbl"),
        ("every-between", _DBL + NULL_Q + "FREEZE([Store].[Store].[All]);\n" + _SEVEN, "Dbl"),
        ("od-step", _X + "SCOPE([Measures].[Sales Amount]);\n    THIS = ([Measures].[Sales Amount], [Store].[Store].[X]);\n"
         "END SCOPE;\nFREEZE([Measures].[Sales Amount]);\n" + _SEVEN, "Quantity"),
        ("am-late", NULL_Q + f"FREEZE({_AM});\n" + _DBL + _SEVEN, "Dbl"),
        ("every-late", NULL_Q + "FREEZE([Store].[Store].[All]);\n" + _DBL + _SEVEN, "Dbl"),
        ("filter", _DBL + NULL_Q + "FREEZE(Filter([Store].[Store].[Store].Members, [Measures].[Sales Amount] > 5));\n"
         + _SEVEN, "Dbl"),
        ("topcount", _DBL + NULL_Q + "CREATE SET CURRENTCUBE.[TopS] AS TopCount([Store].[Store].[Store].Members, 2, "
         "[Measures].[Sales Amount]);\nFREEZE([TopS]);\n" + _SEVEN, "Dbl"),
        # a measure in the condition of a set function, named through a set (both directions)
        ("cond-set", _DBL + NULL_Q + "CREATE SET CURRENTCUBE.[SM] AS {[Measures].[Sales Amount]};\n"
         "FREEZE(Filter([Store].[Store].[Store].Members, Sum([SM]) > 5));\n" + _SEVEN, "Dbl"),
        ("cond-set-dbl", _DBL + NULL_Q + "CREATE SET CURRENTCUBE.[SM] AS {[Measures].[Dbl]};\nFREEZE(([Measures].[Sales "
         "Amount], Filter([Store].[Store].[Store].Members, Sum([SM]) > 5)));\n" + _SEVEN, "Dbl"),
        ("except", _DBL + NULL_Q + "FREEZE(Except({[Measures].[Sales Amount], [Measures].[Cost Amount]}, "
         "{[Measures].[Dbl]}));\n" + _SEVEN, "Dbl"),
        ("od-none", _X + _OTHER + _SEVEN, "Other"),
        ("od-whole", _X + _OTHER + "FREEZE([Measures].[Other]);\n" + _SEVEN, "Other"),
        ("od-scope", _X + _OTHER + _frozen("[Measures].[Other]") + _SEVEN, "Other"),
        ("od-only", _X + _OTHER.replace("([Measures].[Sales Amount], [Store].[Store].[X])",
                                        "([Store].[Store].[X]) * 2") + "FREEZE([Measures].[Other]);\n" + _SEVEN,
         "Other")):
    VARIANTS[f"gp-{_name}"] = _script
    EXTRA[f"gp-{_name}"] = [_extra]

# the All member in an expression, no FREEZE and no assignment (tests/test_all_member_in_tuple.py)
for _name, _arg in (("store", f"({_Q}, [Store].[Store].[All])"), ("store-level", f"({_Q}, [Store].[Store].[(All)].[All])"),
                    ("geography", f"({_Q}, [Store].[Geography].[All])"), ("region", f"({_Q}, [Store].[Region].[All])"),
                    ("share", f"{_Q} / ({_Q}, [Store].[Store].[All])"),
                    ("share-geography", f"{_Q} / ({_Q}, [Store].[Geography].[All])"),
                    ("calendar", f"({_Q}, [Date].[Calendar].[All])"),
                    ("is", f"IIF([Store].[Geography].CurrentMember IS [Store].[Geography].[All], {_Q}, 0)"),
                    ("other-name", f"({_Q}, [Store].[Store].[All Stores])")):
    VARIANTS[f"al-{_name}"] = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_arg};\n"
    EXTRA[f"al-{_name}"] = ["Dbl"]
# the project gives the All members of Store a name of its own: does MD still know [All]?
ALL_STORE = {}
for _name, _path in (("key", "[Store].[Store].[All]"), ("geography", "[Store].[Geography].[All]"),
                     ("level", "[Store].[Store].[(All)].[All]"), ("own", "[Store].[Store].[All Stores]"),
                     ("own-geography", "[Store].[Geography].[All Stores]"),
                     ("own-level", "[Store].[Store].[(All)].[All Stores]")):
    VARIANTS[f"al-renamed-{_name}"] = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, {_path});\n"
    EXTRA[f"al-renamed-{_name}"] = ["Dbl"]
    ALL_STORE[f"al-renamed-{_name}"] = "All Stores"
# a share of all dates read a year or a quarter back (DATEADD must not stay in the denominator)
for _name, _all, _back in (("year", "[Date].[Calendar].[All]", "[Year]"), ("quarter", "[Date].[Calendar].[All]", "[Quarter]"),
                           ("date", "[Date].[Date].[All]", "[Year]")):
    VARIANTS[f"al-share-back-{_name}"] = (
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} / ({_Q}, {_all});\n"
        "CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], ParallelPeriod([Date].[Calendar]."
        f"{_back}, 1, [Date].[Calendar].CurrentMember));\n")
    EXTRA[f"al-share-back-{_name}"] = ["Dbl", "Four"]
# a member that sets the year, and .Parent, read a period back by another measure (tests/test_year_under_date_function.py)
_CAL = "[Date].[Calendar]"
_CUR = f"{_CAL}.CurrentMember"
for _name, _arg, _back in (
        ("year", f"({_Q}, [Date].[Year].&[2024])", "[Year]"),
        ("year-quarter", f"({_Q}, [Date].[Year].&[2024])", "[Quarter]"),
        ("year-calendar", f"({_Q}, {_CAL}.[Year].&[2024])", "[Year]"),
        ("year-share", f"{_Q} / ({_Q}, [Date].[Year].&[2024])", "[Year]"),
        ("parent", f"({_Q}, {_CUR}.Parent)", "[Year]"),
        ("parent-quarter", f"({_Q}, {_CUR}.Parent)", "[Quarter]"),
        ("parent-share", f"{_Q} / ({_Q}, {_CUR}.Parent)", "[Year]"),
        ("parent-month", f"({_Q}, [Date].[Month].CurrentMember.Parent)", "[Year]")):
    VARIANTS[f"yd-{_name}"] = (
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_arg};\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], ParallelPeriod({_CAL}.{_back}, 1, {_CUR}));\n")
    EXTRA[f"yd-{_name}"] = ["Dbl", "Four"]
# a measure with a value where the shifted period lies before the calendar (tests/test_outside_the_calendar.py)
_PY = f"ParallelPeriod({_CAL}.[Year], 1, {_CUR})"
for _name, _script in (
        ("constant", f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 0 + 3;\n"
         f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_PY});\n"),
        ("constant-prev", f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 0 + 3;\n"
         f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_CUR}.PrevMember);\n"),
        ("constant-ytd", f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 0 + 3;\n"
         f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS Sum(YTD({_PY}), [Measures].[Dbl]);\n"),
        ("step", f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, {_PY});\n"
         f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS [Measures].[Cost Amount];\n"
         + _whole(_Q, "7") + _whole("[Measures].[Cost Amount]", f"({_Q}, {_PY})"))):
    VARIANTS[f"yd-{_name}"] = _script
    EXTRA[f"yd-{_name}"] = ["Dbl", "Four"]
VARIANTS["yd-created"] = ("CREATE MEMBER CURRENTCUBE.[Store].[Store].[X] AS 5;\n"
                          f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, [Store].[Store].[X]);\n"
                          f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ({_Q}, [Store].[Store].[X], {_PY});\n")
EXTRA["yd-created"] = ["Dbl", "Four"]

# IsEmpty(<shifted member>) without a measure in a calculation item and in a measure under FREEZE
# (docs/measurements/level-assignment-2026-12-28.txt)
def _guard(shifted=_PY):
    return f"IIF(IsEmpty({shifted}), 0, 1)"


_PQ = f"ParallelPeriod({_CAL}.[Quarter], 1, {_CUR})"
_TG = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_guard()};\n"
for _name, _script in (("item-year", _item(2, _guard())), ("item-quarter", _item(2, _guard(_PQ))),
                       ("item-prev", _item(2, _guard(f"{_CUR}.PrevMember"))), ("item-every", _item(2, _guard(), "")),
                       ("item-constant", _SEVEN + _item(2, _guard()))):
    VARIANTS[f"tg-{_name}"] = _script
    UTILITY.add(f"tg-{_name}")
for _name, _script in (("measure", _TG), ("whole", _TG + _FD), ("all", _TG + f"FREEZE(([Measures].[Dbl], [Store].[Store].[All]));\n"),
                       ("whole-seven", _TG + _FD + _SEVEN), ("seven-whole", _TG + _SEVEN + _FD),
                       ("store", _TG + "FREEZE(([Measures].[Dbl], [Store].[Store].&[1]));\n" + _SEVEN),
                       ("scope", _TG + _frozen("[Measures].[Dbl]") + _SEVEN),
                       ("every", _TG + "FREEZE([Store].[Store].[All]);\n" + _SEVEN),
                       ("stored", _FZ + _TG + _SEVEN)):
    VARIANTS[f"tg-{_name}"] = _script
    EXTRA[f"tg-{_name}"] = ["Dbl"]

# the same guard in an assignment to a stored measure, and in items with a branch that is no number or a restriction
_ON_Q = _whole(_Q, _guard(_PQ))
for _name, _script in (("step", _ON_Q), ("step-year", _whole(_Q, _guard())), ("step-after", _SEVEN + _ON_Q),
                       ("step-null", _whole(_Q, f"IIF(IsEmpty({_PQ}), NULL, 1)"))):
    VARIANTS[f"tg-{_name}"] = _script
for _name, _script in (("item-null", _item(2, f"IIF(IsEmpty({_PQ}), NULL, 1)")),
                       ("item-value", _item(2, f"IIF(IsEmpty({_PQ}), 0, {_CUR.replace(_CUR, _PV + '.&[1]')})")),
                       ("item-store", _item(2, _guard(_PQ), _Q, "[Store].[Store].&[1]")),
                       ("item-one-year", _item(2, _guard(_PQ), _Q, "[Date].[Year].&[2025]")),
                       ("item-paren", _item(2, f"IIF(IsEmpty(({_PQ})), 0, 1)")),
                       ("item-parent", _item(2, f"IIF(IsEmpty({_CUR}.Parent), 0, 1)")),
                       ("item-region", _item(2, "7", _Q, "[Store].[Region].[Region].Members")),
                       ("item-later-null", _item(2, _guard(_PQ)) + _item(2, "NULL", _Q, "[Date].[Year].&[2024]"))):
    VARIANTS[f"tg-{_name}"] = _script
    UTILITY.add(f"tg-{_name}")

# .Parent of an attribute hierarchy with attributes above it, also with those on rows or in a slicer (PAIRS)
_PA = {"month": "[Date].[Month]", "quarter": "[Date].[Quarter]", "year": "[Date].[Year]", "date": "[Date].[Date]",
       "store": "[Store].[Store]", "region": "[Store].[Region]", "product": "[Product].[Product]"}
for _name, _hier in _PA.items():
    VARIANTS[f"pa-{_name}"] = (
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, {_hier}.CurrentMember.Parent);\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_PY});\n")
VARIANTS["pa-share"] = (f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} / ({_Q}, [Date].[Month].CurrentMember.Parent);\n"
                        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_PY});\n")
VARIANTS["pa-two"] = (
    f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, [Date].[Month].CurrentMember.Parent, [Store].[Store].&[1]);\n"
    f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_CUR}.PrevMember);\n")
# the All member of the same hierarchies; two of them in one tuple, three, beside navigation, beside a member above
for _name, _hier in _PA.items():
    VARIANTS[f"pa-all-{_name}"] = (
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, {_hier}.[All]);\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_PY});\n")
for _name, _more in (("two", "[Date].[Month].[All], [Store].[Store].[All]"),
                     ("three", "[Date].[Month].[All], [Store].[Store].[All], [Product].[Product].[All]"),
                     ("nav", "[Store].[Store].[All], [Date].[Month].CurrentMember.Parent"),
                     ("member", "[Date].[Month].[All], [Date].[Year].&[2025]"),
                     ("back", f"[Store].[Store].[All], {_PY}")):
    VARIANTS[f"pa-all-{_name}"] = (
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({_Q}, {_more});\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS {_Q} / [Measures].[Dbl];\n")
# the same shapes in hierarchy order, and a value outside the calendar there (OPTIONS)
_POSITIONAL = {"pa-pos-month": "pa-month", "pa-pos-parent": "yd-parent", "pa-pos-constant": "yd-constant",
               "pa-pos-prev": "yd-constant-prev", "pa-pos-year": "yd-year", "pa-pos-step": "yd-step",
               "pa-pos-created": "yd-created"}
for _name, _of in _POSITIONAL.items():
    VARIANTS[_name] = VARIANTS[_of]
for _name, _dbl in (("ytd", f"Sum(PeriodsToDate({_CAL}.[Year], {_CUR}), {_Q})"), ("share", f"{_Q} / ({_Q}, {_CUR}.Parent)"),
                    ("all", f"({_Q}, [Date].[Month].[All])"), ("twice", f"({_Q}, {_CUR}.PrevMember)"),
                    ("quarter", f"({_Q}, [Date].[Quarter].&[20251])"), ("level", f"IIF({_CUR}.Level.Ordinal = 3, {_Q}, 1)")):
    VARIANTS[f"pa-pos-{_name}"] = (f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_dbl};\n"
                                   f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ([Measures].[Dbl], {_PY});\n")
    _POSITIONAL[f"pa-pos-{_name}"] = None
# a measure assigned on members of the utility dimension, read outside the calendar
for _name, _value in (("constant", "7"), ("own", f"({_PV}.&[1]) * 0 + 7")):
    VARIANTS[f"pa-utility-{_name}"] = (
        f"SCOPE({_Q}, {_PV}.&[2]);\n    THIS = {_value};\nEND SCOPE;\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 2;\n"
        f"CREATE MEMBER CURRENTCUBE.[Measures].[Four] AS ({_Q}, {_PY});\n")
    UTILITY.add(f"pa-utility-{_name}")
for _name in [n for n in VARIANTS if n.startswith("pa-")]:
    EXTRA[_name] = ["Dbl", "Four"]
# (name, MDX rows, the columns of the DAX, more of the slicer, its DAX filter)
PAIRS = (("year x month", "[Date].[Year].[Year].Members * [Date].[Month].[Month].Members", ("'Date'[Year]", "'Date'[Month]"), "", ""),
         ("quarter x month", "[Date].[Quarter].[Quarter].Members * [Date].[Month].[Month].Members",
          ("'Date'[Quarter]", "'Date'[Month]"), "", ""),
         ("region x store", "[Store].[Region].[Region].Members * [Store].[Store].[Store].Members",
          ("'Store'[Region]", "'Store'[Store]"), "", ""),
         ("month in 2025", "[Date].[Month].[Month].Members", ("'Date'[Month]",), ", [Date].[Year].&[2025]",
          ", TREATAS({2025}, 'Date'[Year Key])"),
         ("store in North", "[Store].[Store].[Store].Members", ("'Store'[Store]",), ", [Store].[Region].&[1]",
          ", TREATAS({1}, 'Store'[Region Key])"))

# THIS on the right side of an assignment, beside the other ways to name the assigned measure (docs/this-right-side.md)
_ST1 = "[Store].[Store].&[1]"
_CM = "[Measures].CurrentMember"
_DM = "[Measures].[Dbl]"
for _name, _script, _extra in (
        ("this", _whole(_Q, "THIS"), []),
        ("this-twice", _whole(_Q, "THIS * 2"), []),
        ("this-paren", _whole(_Q, "(THIS) * 2"), []),
        ("this-plus", _whole(_Q, "THIS + 1"), []),
        ("this-plus-other", _whole(_Q, f"THIS + {_S}"), []),
        ("this-iif", _whole(_Q, "IIF(IsEmpty(THIS), 1, 2)"), []),
        ("this-iif-value", _whole(_Q, "IIF(THIS > 10, 1, 2)"), []),
        ("this-coalesce", _whole(_Q, "CoalesceEmpty(THIS, 3)"), []),
        ("this-tuple", _whole(_Q, "(THIS, [Store].[Store].[All]) * 2"), []),
        ("this-sum", _whole(_Q, f"Sum({_STORES}, THIS)"), []),
        ("this-store", _whole(f"{_Q}, {_ST1}", "THIS * 1.1"), []),
        ("this-stores", _whole(f"{_Q}, {_STORES}", "THIS * 2"), []),
        ("this-region", _whole(f"{_Q}, {_REGION}.&[1]", "THIS * 2"), []),
        ("this-version", _whole(f"{_Q}, {_V1}", "THIS * 2"), []),
        ("this-no-measure", _whole(_ST1, "THIS * 2"), []),
        ("this-two-measures", _whole(f"{{{_Q}, {_S}}}", "THIS * 2"), []),
        ("this-outside", f"({_Q}, {_ST1}) = THIS * 2;\n", []),
        ("this-inner", f"SCOPE({_Q});\n    ({_ST1}) = THIS * 2;\nEND SCOPE;\n", []),
        ("seven-this", _SEVEN + _whole(_Q, "THIS"), []),
        ("seven-this-twice", _SEVEN + _whole(_Q, "THIS * 2"), []),
        ("one-scope", f"SCOPE({_Q});\n    THIS = 7;\n    THIS = THIS * 2;\nEND SCOPE;\n", []),
        ("part-this", _PART + _whole(f"{_Q}, {_ST1}", "THIS * 2"), []),
        ("read-this", _whole(_Q, "THIS * 2") + _whole(_S, _Q), []),
        ("current", _whole(_Q, f"{_CM} * 2"), []),
        ("current-store", _whole(f"{_Q}, {_ST1}", f"{_CM} * 1.1"), []),
        ("current-two-measures", _whole(f"{{{_Q}, {_S}}}", f"{_CM} * 2"), []),
        ("seven-current", _SEVEN + _whole(_Q, f"{_CM} * 2"), []),
        ("own", _whole(_Q, f"{_Q} * 2"), []),
        ("own-store", _whole(f"{_Q}, {_ST1}", f"{_Q} * 1.1"), []),
        ("seven-own", _SEVEN + _whole(_Q, f"{_Q} * 2"), []),
        ("calc-this", _DBL + _whole(_DM, "THIS * 2"), ["Dbl"]),
        ("calc-this-only", _DBL + _whole(_DM, "THIS"), ["Dbl"]),
        ("calc-this-store", _DBL + _whole(f"{_DM}, {_ST1}", "THIS * 1.1"), ["Dbl"]),
        ("calc-current", _DBL + _whole(_DM, f"{_CM} * 2"), ["Dbl"]),
        ("calc-current-store", _DBL + _whole(f"{_DM}, {_ST1}", f"{_CM} * 1.1"), ["Dbl"]),
        ("calc-own", _DBL + _whole(_DM, f"{_DM} * 2"), ["Dbl"]),
        ("calc-own-store", _DBL + _whole(f"{_DM}, {_ST1}", f"{_DM} * 1.1"), ["Dbl"]),
        ("this-iif-unused", _whole(_Q, "IIF(1 = 1, 5, THIS)"), []),
        ("this-value", _whole(_Q, "THIS.Value * 2"), []),
        ("this-measure-tuple", _whole(_Q, f"({_S}, THIS)"), []),
        ("this-string", _whole(_Q, "IIF('THIS' = 'x', 1, 5)"), []),
        ("calc-formula-this", _DBL.replace(f"{_Q} * 2", "THIS * 2"), ["Dbl"]),
        ("this-then-seven", _whole(_Q, "THIS * 2") + _SEVEN, []),
        ("store-this-then-five", _whole(f"{_Q}, {_ST1}", "THIS * 2") + _PART, []),
        ("calc-source-this", _DBL + _whole(_Q, "THIS * 2"), ["Dbl"])):
    VARIANTS[f"tr-{_name}"] = _script
    if _extra:
        EXTRA[f"tr-{_name}"] = _extra

# Aggregate() over a period-to-date in an assignment (SCOPE) instead of a calculated measure: of a calculated measure
# ([Dbl]) and of a stored one (docs/utility-dimension-scope.md, sa-*)
_TUPLE = f"({_Q}, {_ST1})"
_DBL0 = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_C} * 1;\n"
for _name, _target, _arg in (
        ("calc-stored", _DM, _Q), ("calc-calculated", _DM, "[Measures].[Four]"), ("calc-tuple", _DM, _TUPLE),
        ("calc-times", _DM, f"{_Q} * 2"), ("stored-stored", _C, _Q), ("stored-calculated", _C, "[Measures].[Four]"),
        ("stored-tuple", _C, _TUPLE), ("stored-times", _C, f"{_Q} * 2"), ("calc-current", _DM, _CM), ("calc-store-calculated", f"{_DM}, {_ST1}", "[Measures].[Four]"),
        ("stored-store-tuple", f"{_C}, {_ST1}", f"({_Q}, [Store].[Store].&[2])")):
    VARIANTS[f"sa-{_name}"] = _FOUR + _DBL0 + _whole(_target, _YTD.format(_arg))
    EXTRA[f"sa-{_name}"] = ["Cost Amount", "Dbl"]
for _name, _target in (("calc-none", _DM), ("stored-none", _C)):     # no second argument: the current measure
    VARIANTS[f"sa-{_name}"] = _DBL0 + _whole(_target, _YTD.replace(", {})", ")"))
    EXTRA[f"sa-{_name}"] = ["Cost Amount", "Dbl"]

# a period-to-date step on cells above the period: another period level, and subcubes with and without a date grain
_QTD = _YTD.replace("[Calendar].[Year]", "[Calendar].[Quarter]")
for _name, _target, _value in (
        ("qtd", _C, _QTD.format(_Q)), ("sum", _C, _YTD.replace("Aggregate", "Sum").format(_Q)),
        ("times", _C, _YTD.format(_Q) + " * 2 + 1"), ("calc-qtd", _DM, _QTD.format(_Q)),
        ("stores", f"{_C}, [Store].[Store].[Store].Members", _YTD.format(_Q)),
        ("years-qtd", f"{_C}, [Date].[Year].[Year].Members", _QTD.format(_Q)),
        ("years", f"{_C}, [Date].[Year].[Year].Members", _YTD.format(_Q)),
        ("quarters", f"{_C}, [Date].[Quarter].[Quarter].Members", _YTD.format(_Q)),
        ("months", f"{_C}, [Date].[Month].[Month].Members", _YTD.format(_Q)),
        ("date-all", f"{_C}, [Date].[Calendar].[All]", _YTD.format(_Q))):
    VARIANTS[f"sa-above-{_name}"] = _DBL0 + _whole(_target, _value)
    EXTRA[f"sa-above-{_name}"] = ["Cost Amount", "Dbl"]

# Aggregate() of a calculated measure assigned to a calculated measure gives the formula of the assigned one: next to
# other assignments, inside an expression, and read by another measure (sk-*)
_BAD, _FIVE = _YTD.format("[Measures].[Four]"), _DBL0.replace("[Dbl]", "[Five]").replace(f"{_C} * 1", f"{_DM} + 1")
_SK = _whole(_DM, _BAD)
for _name, _script in (
        ("alone", _SK), ("then-seven", _SK + _whole(_DM, "7")), ("seven-then", _whole(_DM, "7") + _SK),
        ("then-store", _SK + _whole(f"{_DM}, {_ST1}", "7")), ("store-then", _whole(f"{_DM}, {_ST1}", "7") + _SK),
        ("twice", _SK + _SK), ("between", _whole(_DM, "7") + _SK + _whole(f"{_DM}, {_ST1}", f"{_DM} * 2")),
        ("one-scope", f"SCOPE({_DM});\n    THIS = 7;\n    THIS = {_BAD};\nEND SCOPE;\n"),
        ("quarters", _whole(f"{_DM}, [Date].[Quarter].[Quarter].Members", _BAD)),
        ("paren", _whole(_DM, f"({_BAD})")), ("plus", _whole(_DM, f"{_BAD} + 1")), ("minus", _whole(_DM, f"-{_BAD}")),
        ("own", _whole(_DM, "7") + _whole(_DM, _YTD.format(_DM))),
        ("reader", _whole(_DM, "7") + _whole(_DM, _YTD.format("[Measures].[Five]"))),
        ("tuple", _whole(_DM, "7") + _whole(_DM, _YTD.format(_TUPLE))),
        ("qtd-times", _whole(_DM, "7") + _whole(_DM, _QTD.format(f"{_Q} * 2"))),
        ("current", _whole(_DM, "7") + _whole(_DM, _YTD.format(_CM))),
        ("none", _whole(_DM, "7") + _whole(_DM, _YTD.replace(", {})", ")"))),
        ("seven-plus", _whole(_DM, "7") + _whole(_DM, f"{_BAD} + 1")),
        ("seven-store", _whole(_DM, "7") + _whole(f"{_DM}, {_ST1}", _BAD)),
        ("assigned-argument", _whole("[Measures].[Four]", "3") + _whole(_DM, "7") + _SK),
        ("iif", _whole(_DM, f"IIF({_Q} > 5000, {_BAD}, 7)")), ("iif-never", _whole(_DM, f"IIF(1 = 1, 7, {_BAD})"))):
    VARIANTS[f"sk-{_name}"] = _FOUR + _DBL0 + _FIVE + _script
    EXTRA[f"sk-{_name}"] = ["Dbl", "Five"]

# the cube named instead of CURRENTCUBE
VARIANTS["sk-cube-name"] = (_DBL0 + _FIVE + _whole(_DM, "7")).replace("CURRENTCUBE.", "[Retail Planning].")
EXTRA["sk-cube-name"] = ["Dbl", "Five"]

# the same in a KPI, and KPIValue() / KPIGoal() as the argument (kp-*); MD and Tabular both name the goal [K Goal]
KPIS = {}                   # variant -> the KPIs of its cube
_KV = 'KPIValue("K")'
for _name, _value, _goal, _calc in (
        ("goal-stored", _S, _YTD.format(_Q), None), ("goal-calculated", _S, _YTD.format("[Measures].[Four]"), None),
        ("goal-tuple", _S, _YTD.format(_TUPLE), None), ("goal-times", _S, _YTD.format(f"{_Q} * 2"), None),
        ("goal-kpivalue-stored", _Q, _YTD.format(_KV), None),
        ("goal-kpivalue-calculated", "[Measures].[Four]", _YTD.format(_KV), None),
        ("goal-kpivalue-expression", f"{_Q} * 2", _YTD.format(_KV), None),
        ("calc-kpivalue-stored", _Q, "7", _YTD.format(_KV)),
        ("calc-kpivalue-calculated", "[Measures].[Four]", "7", _YTD.format(_KV)),
        ("calc-kpigoal", _S, _Q, _YTD.format('KPIGoal("K")')),
        ("calc-kpigoal-expression", _S, f"{_Q} * 2", _YTD.format('KPIGoal("K")'))):
    VARIANTS[f"kp-{_name}"] = _FOUR + (_AS.format(_calc) if _calc else "")
    KPIS[f"kp-{_name}"] = [{"name": "K", "value": _value, "goal": _goal}]
    EXTRA[f"kp-{_name}"] = ["Dbl"] if _calc else ["K Goal"]
VARIANTS["kp-outside"] = _whole(_Q, "7")          # the goal lies before the calendar, the measure is a constant
KPIS["kp-outside"] = [{"name": "K", "value": _S, "goal": f"({_Q}, {_PY})"}]
EXTRA["kp-outside"] = ["K Goal"]
VARIANTS["pa-all-kpi"] = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_Q} * 2;\n"    # the value starts with a level test
KPIS["pa-all-kpi"] = [{"name": "K", "value": f"{_Q} / ({_Q}, [Store].[Store].[All])", "goal": f"({_Q}, [Date].[Month].[All])"}]
EXTRA["pa-all-kpi"] = ["Dbl", "K Goal"]

# what was left unmeasured about a FREEZE that names no measure outside a condition or a string (gp-*)
_CS = "CREATE SET CURRENTCUBE."
for _name, _script, _extra in (
        ("iif", _DBL + NULL_Q + f"FREEZE(IIF({_S} > 5, {{{_ST1}}}, {{[Store].[Store].&[2]}}));\n" + _SEVEN, "Dbl"),
        ("iif-set", _DBL + NULL_Q + f"{_CS}[T] AS IIF({_S} > 5, {_STORES}, {{{_ST1}}});\nFREEZE([T]);\n" + _SEVEN, "Dbl"),
        ("necj", _DBL + NULL_Q + f"FREEZE(NonEmptyCrossJoin({_STORES}, {{{_S}}}, 1));\n" + _SEVEN, "Dbl"),
        ("necj-set", _DBL + NULL_Q + f"{_CS}[T] AS NonEmptyCrossJoin({_STORES}, {{{_S}}}, 1);\nFREEZE([T]);\n" + _SEVEN,
         "Dbl"),
        ("str-store", _DBL + NULL_Q + 'FREEZE(StrToSet("{[Store].[Store].&[1]}"));\n' + _SEVEN, "Dbl"),
        ("str-member", _DBL + NULL_Q + 'FREEZE(StrToMember("[Store].[Store].[All]"));\n' + _SEVEN, "Dbl"),
        ("str-dbl", _DBL + NULL_Q + 'FREEZE(StrToSet("{[Measures].[Dbl]}"));\n' + _SEVEN, "Dbl"),
        ("str-member-dbl", _DBL + NULL_Q + 'FREEZE(StrToMember("[Measures].[Dbl]"));\n' + _SEVEN, "Dbl"),
        ("str-sales", _DBL + NULL_Q + 'FREEZE(StrToSet("{[Measures].[Sales Amount]}"));\n' + _SEVEN, "Dbl"),
        ("str-joined", _DBL + NULL_Q + 'FREEZE(StrToSet("{[Measures]." + "[Dbl]}"));\n' + _SEVEN, "Dbl"),
        ("str-set", _DBL + _MS + NULL_Q + 'FREEZE(StrToSet("[MS]"));\n' + _SEVEN, "Dbl"),
        ("odm-none", _X + _AS.format(f"Sum([Store].[Store].AllMembers, {_S})") + _whole(_S, "7"), "Dbl"),
        ("odm-freeze", _X + _AS.format("Sum([Store].[Store].AllMembers, [Measures].[Sales Amount])") + _FD + _SEVEN, "Dbl"),
        ("odm-freeze-add", _X + _AS.format("Sum(AddCalculatedMembers([Store].[Store].[Store].Members), "
                                           "[Measures].[Sales Amount])") + _FD + _SEVEN, "Dbl"),
        ("odm-members", _X + _AS.format("Sum([Store].[Store].[Store].Members, [Measures].[Sales Amount])") + _FD + _SEVEN,
         "Dbl")):
    VARIANTS[f"gp-{_name}"] = _script
    EXTRA[f"gp-{_name}"] = [_extra]

# --current-member grouping: a measure that reads a period-to-date step on another period filters the period, it does
# not group by it. [Dbl] = the step a quarter back; "plain" adds up (one filter), the others visit every member
OPTIONS = {n: ("--time-shift", "positional") for n in _POSITIONAL}
_BACK = "CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS ({}, ParallelPeriod([Date].[Calendar].[Quarter], 1, " \
        "[Date].[Calendar].CurrentMember));\n"
_MONTHS7 = _whole(f"{_Q}, [Date].[Month].[Month].Members", "7")
for _name, _script in (
        ("plain", _whole(_C, _YTD.format(_Q))), ("months", _MONTHS7 + _whole(_C, _YTD.format(_Q))),
        ("months-qtd", _MONTHS7 + _whole(_C, _QTD.format(_Q))),
        ("quarters", _whole(f"{_Q}, [Date].[Quarter].[Quarter].Members", "7") + _whole(_C, _YTD.format(_Q))),
        ("months-stores", _MONTHS7 + _whole(f"{_C}, [Store].[Store].[Store].Members", _YTD.format(_Q)))):
    VARIANTS[f"gm-{_name}"] = _BACK.format(_C) + _script
    EXTRA[f"gm-{_name}"] = ["Cost Amount", "Dbl"]
    OPTIONS[f"gm-{_name}"] = ("--current-member", "grouping")
_CUR, _YEAR1 = "[Date].[Calendar].CurrentMember", "[Date].[Year].&[2024]"
for _name, _reader, _script in (      # the other level tests of a step, and a reader on a year
        ("year", f"({_C}, {_YEAR1})", _MONTHS7 + _whole(_C, _YTD.format(_Q))),
        ("month-grain", None, _MONTHS7 + _whole(f"{_C}, [Date].[Month].[Month].Members", _YTD.format(_Q))),
        ("parallel", None, _whole(_C, f"({_Q}, ParallelPeriod([Date].[Calendar].[Quarter], 1, {_CUR}))")),
        ("prev", None, _whole(_C, f"({_Q}, {_CUR}.PrevMember)")),
        ("parent", None, _whole(_C, f"{_Q} / ({_Q}, {_CUR}.Parent)")),
        ("all-prev", None, _whole(f"{_C}, [Date].[Calendar].[All]", f"({_Q}, {_CUR}.PrevMember)")),
        ("all-seven", None, _whole(f"{_C}, [Date].[Calendar].[All]", "7")),
        ("level-is", None, _whole(_C, f"IIF({_CUR}.Level IS [Date].[Calendar].[Quarter], {_Q}, 1)"))):
    _head = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {_reader};\n" if _reader else _BACK.format(_C)
    VARIANTS[f"gm-{_name}"] = _head + _script
    EXTRA[f"gm-{_name}"] = ["Cost Amount", "Dbl"]
    OPTIONS[f"gm-{_name}"] = ("--current-member", "grouping")

# the same for calculation items: a measure under the item reads another quarter, which filters the level
_P2 = f"SCOPE({_Q}, {_PV}.&[2]);\n    THIS = {{}};\nEND SCOPE;\n"
for _name, _value in (
        ("parallel", f"({_PV1}, ParallelPeriod([Date].[Calendar].[Quarter], 1, {_CUR}))"),
        ("prev", f"({_PV1}, {_CUR}.PrevMember)"),
        ("parent", f"({_PV1}) / ({_PV1}, {_CUR}.Parent)"),
        ("level-is", f"IIF({_CUR}.Level IS [Date].[Calendar].[Quarter], ({_PV1}) * 2, ({_PV1}))")):
    VARIANTS[f"gm-item-{_name}"] = _BACK.format(_Q) + _P2.format(_value)
    EXTRA[f"gm-item-{_name}"] = ["Dbl"]
    OPTIONS[f"gm-item-{_name}"] = ("--current-member", "grouping")
    UTILITY.add(f"gm-item-{_name}")

# an assignment on the All member of an attribute with others below it: MD keeps the rows of the stores and quarters,
# they have a region and a year of their own (ra-*)
_REGION_ALL, _YEAR_ALL = "[Store].[Region].[All]", "[Date].[Year].[All]"
for _name, _script in (
        ("region", _whole(f"{_C}, {_REGION_ALL}", "7")),
        ("region-expression", _whole(f"{_C}, {_REGION_ALL}", f"{_Q} * 2")),
        ("year", _whole(f"{_C}, {_YEAR_ALL}", "7")),
        ("both", _whole(f"{_C}, {_REGION_ALL}, {_YEAR_ALL}", "7")),
        ("month", _whole(f"{_C}, [Date].[Month].[All]", "7")),
        ("geography", _whole(f"{_C}, [Store].[Geography].[All]", "7")),
        ("store", _whole(f"{_C}, [Store].[Store].[All]", "7")),
        ("region-one-store", _whole(f"{_C}, {_REGION_ALL}, [Store].[Store].&[1]", "7")),
        ("region-stores", _whole(f"{_C}, {_REGION_ALL}, [Store].[Store].[Store].Members", "7"))):
    VARIANTS[f"ra-{_name}"] = _BACK.format(_C) + _script
    EXTRA[f"ra-{_name}"] = ["Cost Amount", "Dbl"]
VARIANTS["ra-calculated"] = _DBL0 + _whole(f"{_DM}, {_REGION_ALL}", "7")
EXTRA["ra-calculated"] = ["Dbl"]

# FREEZE on the All member of an attribute beside a member or a level below it, then an assignment on the other dimension:
# which cells does MD pin? fa-<shape> names the All member, fa-<shape>-plain does not (fa-*)
_DAYS7 = _whole(f"{_Q}, [Date].[Date].[Date].Members", "7")
_STORES7 = _whole(f"{_Q}, {_STORES}", "7")
_DALL, _SALL = "[Date].[Date].[All]", "[Store].[Store].[All]"
for _name, _all, _cells, _later in (
        ("store", _REGION_ALL, f"{_ST1}, {_DALL}", _DAYS7),
        ("stores", _REGION_ALL, f"{_STORES}, {_DALL}", _DAYS7),
        ("two-stores", _REGION_ALL, f"{{{_ST1}, [Store].[Store].&[2]}}, {_DALL}", _DAYS7),
        ("one-region", _REGION_ALL, f"{_ST1}, {_DALL}", _whole(f"{_Q}, {_REGION}.&[1], [Date].[Date].[Date].Members", "7")),
        ("product", "[Product].[Category].[All]", f"[Product].[Product].&[1], {_DALL}", _DAYS7),
        ("quarters", _YEAR_ALL, f"[Date].[Quarter].[Quarter].Members, {_SALL}", _STORES7),
        ("months", f"{_YEAR_ALL}, [Date].[Quarter].[All]", f"[Date].[Month].[Month].Members, {_SALL}", _STORES7),
        ("day", _YEAR_ALL, f"[Date].[Date].&[20250110], {_SALL}", _STORES7),
        ("expression", _REGION_ALL, f"{_ST1}, {_DALL}", _DAYS7.replace("= 7", f"= {_S} * 2")),
        ("part-first", _REGION_ALL, f"{_ST1}, {_DALL}", _DAYS7)):
    _before = _PART if _name == "part-first" else ""
    VARIANTS[f"fa-{_name}"] = _before + f"FREEZE(({_Q}, {_all}, {_cells}));\n" + _later
    VARIANTS[f"fa-{_name}-last"] = _before + f"FREEZE(({_Q}, {_cells}, {_all}));\n" + _later
    VARIANTS[f"fa-{_name}-this"] = _before + f"SCOPE({_Q}, {_all}, {_cells});\n    FREEZE(THIS);\nEND SCOPE;\n" + _later
    VARIANTS[f"fa-{_name}-plain"] = _before + f"FREEZE(({_Q}, {_cells}));\n" + _later
VARIANTS["fa-none"] = _DAYS7
VARIANTS["fa-nested"] = (f"SCOPE({_Q}, {_REGION_ALL});\n    SCOPE({_ST1}, {_DALL});\n        FREEZE(THIS);\n    END SCOPE;\n"
                         f"END SCOPE;\n" + _DAYS7)
FA_PAIRS = (("store x year", f"{_STORES} * [Date].[Year].[Year].Members", ("'Store'[Store]", "'Date'[Year]"), "", ""),
            ("region x year", "[Store].[Region].[Region].Members * [Date].[Year].[Year].Members",
             ("'Store'[Region]", "'Date'[Year]"), "", ""),
            ("product x year", "[Product].[Product].[Product].Members * [Date].[Year].[Year].Members",
             ("'Product'[Product]", "'Date'[Year]"), "", ""),
            ("category x product", "[Product].[Category].[Category].Members * [Product].[Product].[Product].Members",
             ("'Product'[Category]", "'Product'[Product]"), "", ""),
            ("store x month", f"{_STORES} * [Date].[Month].[Month].Members", ("'Store'[Store]", "'Date'[Month]"), "", ""),
            ("day", "[Date].[Date].[Date].Members", ("'Date'[Date]",), "", ""))

# then one member of the dimension: [Region].[All] leaves both attributes of the stores alone, [Store].[All] the stores only
for _a, _o, _all, _one in (("region", "store", _REGION_ALL, _ST1), ("region", "region", _REGION_ALL, f"{_REGION}.&[1]"),
                           ("store", "store", _SALL, _ST1), ("store", "region", _SALL, f"{_REGION}.&[1]"),
                           ("year", "quarter", _YEAR_ALL, "[Date].[Quarter].&[20251]"), ("month", "quarter", "[Date].[Month].[All]", "[Date].[Quarter].&[20251]"),
                           ("month", "month", "[Date].[Month].[All]", "[Date].[Month].&[202501]")):
    VARIANTS[f"ra-{_a}-then-{_o}"] = _BACK.format(_C) + _whole(f"{_C}, {_all}", "7") + _whole(f"{_C}, {_one}", "5")
    EXTRA[f"ra-{_a}-then-{_o}"] = ["Cost Amount", "Dbl"]

# a SCOPE inside a SCOPE that names the same attribute again: does the inner one narrow the outer one or take its place? (nn-*)
_ST = "[Store].[Store]"


def _nested(outer, *inner, value="5"):
    heads = [f"{_Q}, {outer}" if outer else _Q, *inner]
    return "".join(f"{'    ' * i}SCOPE({h});\n" for i, h in enumerate(heads)) + f"{'    ' * len(heads)}THIS = {value};\n" + \
        "".join(f"{'    ' * i}END SCOPE;\n" for i in reversed(range(len(heads))))


_ST12, _ST23 = f"{{{_ST}.&[1], {_ST}.&[2]}}", f"{{{_ST}.&[2], {_ST}.&[3]}}"
for _name, _script in (
        ("single-2", _nested(f"{_ST}.&[2]")),                                     # what an intersection writes
        ("single-12", _nested(_ST12)),                                            # what the inner SCOPE writes
        ("wider", _nested(f"{_ST}.&[2]", _ST12)),
        ("narrower", _nested(_ST12, f"{_ST}.&[2]")),
        ("overlap", _nested(_ST12, _ST23)),
        ("disjoint", _nested(f"{_ST}.&[1]", f"{_ST}.&[2]")),
        ("level", _nested(f"{_ST}.&[2]", _STORES)),
        ("members", _nested(f"{_ST}.&[2]", f"{_ST}.Members")),
        ("all", _nested(f"{_ST}.&[2]", f"{_ST}.[All]")),
        ("level-first", _nested(_STORES, f"{_ST}.&[2]")),
        ("hierarchy", _nested(f"{_ST}.&[2]", "{[Store].[Geography].[Store].&[1], [Store].[Geography].[Store].&[2]}")),
        ("three", _nested(f"{_ST}.&[1]", "[Product].[Product].&[1]", _ST12)),
        ("beside", _nested(f"{_ST}.&[2], [Product].[Product].&[1]", _ST12)),
        ("region", _nested("[Store].[Region].&[1]", "{[Store].[Region].&[1], [Store].[Region].&[2]}")),
        ("region-stores", _nested("[Store].[Region].&[1]", f"{{{_ST}.&[1], {_ST}.&[3]}}")),
        ("region-store-other", _nested("[Store].[Region].&[1]", f"{_ST}.&[3]")),
        ("expression", _nested(f"{_ST}.&[2]", _ST12, value=f"{_S} * 2")),
        ("tuple", f"SCOPE({_Q}, {_ST}.&[1]);\n    ({_ST}.&[2]) = 5;\nEND SCOPE;\n"),
        ("freeze", _nested(f"{_ST}.&[2]", _ST12, value="THIS").replace("THIS = THIS", "FREEZE(THIS)") +
         _whole(f"{_Q}, {_ST12}, [Date].[Date].[Date].Members", "7")),
        ("measure", f"SCOPE({_Q}, {_ST}.&[1]);\n    SCOPE({{{_Q}, {_S}}});\n        THIS = 5;\n    END SCOPE;\nEND SCOPE;\n"),
        ("measure-other", f"SCOPE({_Q}, {_ST}.&[1]);\n    SCOPE({_S});\n        THIS = 5;\n    END SCOPE;\nEND SCOPE;\n"),
        ("measure-group", f"SCOPE({_Q}, {_ST}.&[1]);\n    SCOPE(MeasureGroupMeasures(\"Sales\"));\n        THIS = 5;\n    END SCOPE;\n"
         "END SCOPE;\n"),
        # a member also sets the attributes above it (the region of the store, the year of the month): do those stay?
        ("other-region", _nested(f"{_ST}.&[1]", f"{_ST}.&[3]")),
        ("two-regions", _nested(f"{{{_ST}.&[1], {_ST}.&[3]}}", f"{{{_ST}.&[2], {_ST}.&[4], {_ST}.&[-1]}}")),
        ("tuple-other-region", f"SCOPE({_Q}, {_ST}.&[1]);\n    ({_ST}.&[3]) = 5;\nEND SCOPE;\n"),
        ("store-region", _nested(f"{_ST}.&[2]", "[Store].[Region].&[2]")),
        ("store-regions", _nested(f"{_ST}.&[2]", "[Store].[Region].[Region].Members")),
        ("month-quarter", _nested("[Date].[Month].&[202501]", "[Date].[Quarter].&[20244]")),
        ("month-quarters", _nested("[Date].[Month].&[202501]", "[Date].[Quarter].[Quarter].Members")),
        ("month-year", _nested("[Date].[Month].&[202501]", "[Date].[Year].&[2024]")),
        ("month-month", _nested("[Date].[Month].&[202501]", "{[Date].[Month].&[202501], [Date].[Month].&[202502], [Date].[Month].&[202504]}")),
        ("subtree", _nested("Descendants([Product].[Products].[Category].&[1])", "{[Product].[Category].&[1], [Product].[Category].&[2]}")),
        ("region-level", _nested("[Store].[Region].&[1]", "[Store].[Region].[Region].Members")),
        ("region-members", _nested("[Store].[Region].&[1]", "[Store].[Region].Members")),
        ("region-all", _nested("[Store].[Region].&[1]", _REGION_ALL)),
        ("level-members", _nested(_STORES, f"{_ST}.Members")),
        ("level-all", _nested(_STORES, f"{_ST}.[All]")),
        ("all-members", _nested(f"{_ST}.[All]", f"{_ST}.Members")),
        ("all-store", _nested(f"{_ST}.[All]", f"{_ST}.&[1]")),
        ("twice", _nested(f"{_ST}.&[2], {_ST12}")),
        ("twice-hierarchy", _nested(f"{_ST}.&[2], [Store].[Geography].[Store].Members")),
        ("tuple-hierarchy", _whole(f"({_Q}, {_ST}.&[2], [Store].[Geography].[Store].Members)", "5")),
        ("freeze-tuple-hierarchy", f"FREEZE(({_Q}, {_ST}.&[2], [Store].[Geography].[Store].Members, [Date].[Date].[All]));\n" + _DAYS7),
        ("freeze-in-region", f"SCOPE({_Q}, [Store].[Region].[Region].Members);\n    FREEZE(({_Q}, {_ST}.&[1], [Date].[Date].[All]));\nEND SCOPE;\n" + _DAYS7),
        ("hierarchy-members", _nested(f"{_STORES}, [Store].[Geography].[Store].Members")),
        ("measure-stores", f"SCOPE({_Q}, {_ST}.&[2]);\n    SCOPE({_S}, {_ST12});\n        THIS = 5;\n    END SCOPE;\nEND SCOPE;\n"),
        ("measure-narrower", f"SCOPE({{{_Q}, {_S}}}, {_ST}.&[1]);\n    SCOPE({_Q});\n        THIS = 5;\n    END SCOPE;\nEND SCOPE;\n"),
        ("freeze-inside", f"SCOPE({_Q}, [Product].[Product].&[1]);\n    FREEZE(({_Q}, {_ST}.[All]));\nEND SCOPE;\n" + NULL_Q),
        ("view", _nested(f"{_PV}.&[2]", f"{{{_PV}.&[2], {_PV}.&[3]}}")),
        ("view-current", _nested(f"{_PV}.&[2]", f"{{{_PV}.&[1], {_PV}.&[2]}}"))):
    VARIANTS[f"nn-{_name}"] = _script
UTILITY |= {"nn-view", "nn-view-current"}

MEASURES = ["Quantity", "Sales Amount"]
VIEW_NAMES = ["Current", "Prior Year", "YTD", "Prior Year YTD", "Var PY", "Var PY %"]


def run(*args):
    r = subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode:
        raise RuntimeError(f"{os.path.basename(args[0])} failed: {(r.stdout + r.stderr)[-1500:]}")
    return r.stdout


def build(name, prefix, tab_prefix=None, code=None, tab_only=False):
    out = os.path.join(ROOT, "out", "freeze-probe", name)
    os.makedirs(out, exist_ok=True)
    script = os.path.join(out, "script.mdx")
    with open(script, "w", encoding="utf-8") as f:
        f.write("CALCULATE;\n" + (MD_ONLY[name][0] if name in MD_ONLY else VARIANTS[name]))
    proj, conv = os.path.join(out, "project"), os.path.join(
        out, "model" + (f"-{tab_prefix}" if tab_prefix and tab_prefix != prefix else ""))
    more = ("--all-store", ALL_STORE[name]) if name in ALL_STORE else ()
    if name in KPIS:
        more += ("--kpis", os.path.join(out, "kpis.json"))
        with open(more[-1], "w", encoding="utf-8") as f:
            json.dump(KPIS[name], f)
    run(os.path.join(HERE, "synthetic", "build_scope_demo.py"), "--project", "--out", proj, "--script", script,
        "--database", SQL_DB, *more)
    result = {"name": name}
    code, tab_prefix = code or os.path.join(ROOT, "md2tab"), tab_prefix or prefix
    try:
        tab_only or run(os.path.join(HERE, "deploy_md.py"), proj, "--as", port("as-md"), "--db-name", f"{prefix}-{name}-md",
            "--sql-db", SQL_DB)
    except RuntimeError as e:
        result["md_error"] = str(e)
    if name in MD_ONLY:
        return result
    convert = (os.path.join(code, "cli.py"), "convert", proj, "--out", conv, "--database", SQL_DB,
               "--name", f"{tab_prefix}-{name}-tab", *OPTIONS.get(name, ()))
    run(*convert)
    if name in UTILITY:      # the data confirms the utility dimension, the second convert builds the calculation group
        run(os.path.join(code, "check_sql.py"), conv, "--database", SQL_DB)
        run(*convert)
    try:
        run(os.path.join(HERE, "deploy.py"), os.path.join(conv, "tmdl"), "--as", port("as"), "--db-name",
            f"{tab_prefix}-{name}-tab", "--sql-db", SQL_DB)
    except RuntimeError as e:
        result["tab_error"] = str(e)
    return result


def cells(name, prefix, tab_prefix=None):
    """{(grouping, member): (MD values, Tabular values)}"""
    import tom
    from validate_patterns import num
    out = {}
    measures = MEASURES + EXTRA.get(name, [])
    mds = ", ".join(f"[Measures].{tom.ref(m)}" for m in measures)
    dms = ", ".join(f'"m{i}", {tom.ref(m)}' for i, m in enumerate(measures))
    views = list(enumerate(VIEW_NAMES, 1)) if name in UTILITY else [(None, None)]
    groups = (("total", "[Store].[Geography].[(All)].Members", None),
              ("region", "[Store].[Geography].[Region].Members", "'Store'[Region]"),
              ("store", "[Store].[Store].[Store].Members", "'Store'[Store]"),
              ("product", "[Product].[Product].[Product].Members", "'Product'[Product]"),
              ("year", "[Date].[Calendar].[Year].Members", "'Date'[Year]"))
    if name.startswith(("us-", "cs-", "sa-", "sk-", "kp-", "al-", "gm-", "yd-", "ra-", "pa-", "fa-", "tg-", "nn-")):
        groups += (("quarter", "[Date].[Calendar].[Quarter].Members", "'Date'[Quarter]"),)
    if name.startswith(("cs-", "sa-", "sk-", "kp-", "al-", "gm-", "yd-", "ra-", "pa-", "fa-", "tg-", "nn-")):
        groups += (("month", "[Date].[Calendar].[Month].Members", "'Date'[Month]"),)
    groups = [(g, rows, col, "", "") for g, rows, col in groups]
    if name.startswith(("pa-", "fa-")):
        groups += PAIRS
    if name.startswith("fa-"):
        groups += FA_PAIRS
    for (view, caption), (g, rows, col, more, more_dax) in ((v, g) for v in views for g in groups):
        flt = "TREATAS({1}, 'Version'[VersionKey])"
        flt += more_dax
        where = "[Version].[Version].&[1]" + more
        keys = 0 if not col else 1 if isinstance(col, str) else len(col)
        col = col if keys < 2 and not isinstance(col, tuple) else ", ".join(col)
        if view:
            g = f"{caption} / {g}"
            flt += f", TREATAS({{\"{caption}\"}}, 'Period View'[Period View])"
            where += f", [Period View].[Period View].&[{view}]"
        try:
            _, a = tom.query(port("as-md"), f"{prefix}-{name}-md",
                             f"SELECT {{{mds}}} ON 0, {rows} ON 1 FROM [Retail Planning] "
                             f"WHERE ({where})")
        except Exception as e:  # the variant may not be valid MDX: say so instead of comparing
            return {"error": str(e)[:300]}
        q = (f"EVALUATE SUMMARIZECOLUMNS({col}, {flt}, {dms})" if col else
             "EVALUATE ROW(" + ", ".join(f'"m{i}", CALCULATE({tom.ref(m)}, {flt})' for i, m in enumerate(measures)) + ")")
        try:
            _, b = tom.query(port("as"), f"{tab_prefix or prefix}-{name}-tab", q)
        except Exception as e:  # e.g. the goal of a refused KPI: the model has no such measure
            return {"tab_error": str(e).splitlines()[0][:300]}
        n = len(measures)
        md = {" / ".join(map(str, r[-n - keys:-n])) or "All": [num(v) for v in r[-n:]] for r in a}
        tab = {" / ".join(map(str, r[:keys])) or "All": [num(v) for v in r[-n:]] for r in b}
        for k in sorted(set(md) | set(tab)):
            out[f"{g} {k}"] = (md.get(k, [None] * n), tab.get(k, [None] * n))
    return out


def same(a, b):
    if isinstance(a, str) or isinstance(b, str):      # "inf", "nan"
        return a == b
    return a == b or a is not None and b is not None and abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--prefix", default="freeze-probe")
    ap.add_argument("--tab-prefix", help="name prefix of the Tabular databases (default: --prefix)")
    ap.add_argument("--compare-only", action="store_true", help="the databases exist: only compare")
    ap.add_argument("--tab-only", action="store_true", help="the MD databases exist: only convert, deploy, compare")
    ap.add_argument("--code", help="md2tab folder of another version of the converter (default: this one)")
    ap.add_argument("--data-root", help="folder of the engines, start_as.ps1 -DataRoot (default: MD2TAB_DATA_ROOT, else data)")
    a = ap.parse_args()
    if a.data_root:
        os.environ["MD2TAB_DATA_ROOT"] = os.path.abspath(a.data_root)
    # "before-bare" is not valid MDX: MD drops the cube (measured 2026-12-21), it stays as a parser case only
    names = a.only.split(",") if a.only else [n for n in VARIANTS if n != "before-bare"]
    if a.compare_only:
        built = [{"name": n} for n in names]
    else:
        with concurrent.futures.ThreadPoolExecutor(3) as ex:
            built = list(ex.map(lambda n: build(n, a.prefix, a.tab_prefix, a.code, a.tab_only), names))
    bad = 0
    for b in built:
        name = b["name"]
        if "md_error" in b:
            print(f"== {name}: MD refuses the script: {b['md_error'][-300:]}")
            continue
        if "tab_error" in b:
            bad += 1
            print(f"== {name}: the converted model does not deploy: {b['tab_error'][-300:]}")
            continue
        if name in MD_ONLY:
            import tom
            try:
                _, rows = tom.query(port("as-md"), f"{a.prefix}-{name}-md", MD_ONLY[name][1])
            except Exception as e:
                print(f"== {name}: MD cannot run it: {str(e)[:300]}")
                continue
            got = [[str(v) for v in r] for r in rows]
            with open(os.path.join(ROOT, "out", "freeze-probe", name, f"cells-{a.tab_prefix or a.prefix}.json"), "w",
                      encoding="utf-8") as f:
                json.dump(got, f, indent=1)
            print(f"== {name} (MD only): {got}")
            continue
        got = cells(name, a.prefix, a.tab_prefix)
        if "error" in got:
            print(f"== {name}: MD cannot run it: {got['error']}")
            continue
        if "tab_error" in got:
            print(f"== {name}: Tabular cannot run it: {got['tab_error']}")
            continue
        with open(os.path.join(ROOT, "out", "freeze-probe", name, f"cells-{a.tab_prefix or a.prefix}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(got, f, indent=1)
        diff = {k: v for k, v in got.items() if not all(same(x, y) for x, y in zip(*v))}
        bad += bool(diff)
        first = next(k for k in got if k.endswith("total All"))
        print(f"== {name}: {len(got)} rows, {len(diff)} differ; total MD {got[first][0]} "
              f"Tabular {got[first][1]}")
        for k, (x, y) in diff.items():
            print(f"   {k}: MD {x} Tabular {y}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
