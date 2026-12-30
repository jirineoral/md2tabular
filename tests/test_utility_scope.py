"""Members of a confirmed utility dimension: what a script fills besides their own assignments.

Measured on both engines with tools/freeze_probe.py (variants pv-none and us-*, 2026-12-23, synthetic scope-demo cube,
docs/utility-dimension-scope.md). Before the fix the members without an assignment were empty where MD shows the
constant of the measure, and an item reached measures its SCOPE does not name.
"""
import copy
import json
import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import apply_mdx_map  # noqa: E402
import mdx_map  # noqa: E402

with open(os.path.join(HERE, "fixtures", "scope-demo-spec.json"), encoding="utf-8") as f:
    DEMO = json.load(f)
SPEC = copy.deepcopy(DEMO)              # without the calculated measures of the demo script
for _n in [n for n, m in SPEC["measures"].items() if not m.get("group")]:
    del SPEC["measures"][_n]

Q, S, PV = "[Measures].[Quantity]", "[Measures].[Sales Amount]", "[Period View].[Period View]"
STORE, STORES = "[Store].[Store].&[1]", "[Store].[Store].[Store].Members"
CUR = f"({PV}.&[1])"
PTD = f"Aggregate(PeriodsToDate([Date].[Calendar].[Year], [Date].[Calendar].CurrentMember), {PV}.&[1])"
OTHERS = ["YTD", "Prior Year YTD", "Var PY", "Var PY %"]


def scope(value, *subcube):
    return f"SCOPE({', '.join(subcube)});\n    THIS = {value};\nEND SCOPE;\n"


def item(k, value, *subcube):
    return scope(value, *subcube, f"{PV}.&[{k}]")


SEVEN = scope("7", Q)
TWICE = f"{CUR} * 2"
DBL = f"CREATE MEMBER CURRENTCUBE.[Measures].[Dbl] AS {Q} * 2;\n"
ALL_ITEMS = "".join(item(k, TWICE, Q) for k in range(2, 7))


def convert(script, calc=()):
    spec = copy.deepcopy(SPEC)
    for n in calc:
        spec["measures"][n] = {"name": n, "aggregate": None}
    res = mdx_map.map_script(spec, "CALCULATE;\n" + script)
    plan = next(r["plan"] for r in res if r["kind"] == "SCOPE steps") if any(
        r["kind"] == "SCOPE steps" for r in res) else {"steps": {}, "groups": []}
    items = {i["name"]: i for i in plan["groups"][0]["items"]} if plan["groups"] else None
    return items, plan["steps"], " | ".join(r.get("reason") or "" for r in res)


def flat(dax):
    return " ".join(dax.split())


def test_members_without_an_assignment_show_the_constant_of_the_measure():
    """pv-none: MD shows 7 on YTD and Var PY, the items were empty (72 rows)"""
    items, steps, _ = convert(SEVEN + item(2, TWICE, Q))
    assert steps["Quantity"]["steps"][-1]["dax"] == "7"
    for name in OTHERS:
        assert flat(items[name]["dax"]) == "IF(ISSELECTEDMEASURE([Unit Cost], [Quantity]), SELECTEDMEASURE())"


def test_an_item_reaches_only_the_measures_its_scope_names():
    """pv-none: Sales Amount is empty on Prior Year in MD, the item showed twice its value (18 rows)"""
    items, _, _ = convert(SEVEN + item(2, TWICE, Q))
    assert flat(items["Prior Year"]["dax"]) == (
        "IF(ISSELECTEDMEASURE([Quantity]), (CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = \"Current\")) * 2, "
        "IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE()))")


def test_two_measures_get_their_own_expression_on_one_member():
    items, _, _ = convert(item(2, TWICE, Q) + item(2, f"{CUR} * 3", S))
    dax = flat(items["Prior Year"]["dax"])
    assert dax.startswith("IF(ISSELECTEDMEASURE([Sales Amount]), ") and "* 3, IF(ISSELECTEDMEASURE([Quantity])," in dax


def test_an_assignment_of_every_measure_is_not_restricted():
    items, _, _ = convert(item(2, TWICE))
    assert flat(items["Prior Year"]["dax"]) == \
        "(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = \"Current\")) * 2"


@pytest.mark.parametrize("before", [
    scope("NULL", Q), SEVEN + scope("NULL", Q), scope(f"{S} * 2", Q), scope(f"{S} / 2", Q), scope(f"{S} - {S}", Q),
    scope("NULL", Q, "[Store].[Store].&[-1]"), scope("[Version].[Version].&[3]", Q, "[Version].[Version].&[2]")])
def test_an_assignment_that_gives_nothing_on_the_member_stays_empty(before):
    items, steps, _ = convert(before + item(2, TWICE, Q))
    assert "Quantity" in steps
    assert flat(items["YTD"]["dax"]) == "IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE())"


@pytest.mark.parametrize("script, reason", [
    # not a constant of the whole measure: MD shows it on every member
    (scope("5", Q, STORE) + item(2, TWICE, Q), "assigns [Quantity] on every member"),
    (scope(f"{S} * 0 + 3", Q) + item(2, TWICE, Q), "assigns [Quantity] on every member"),
    (scope(f"{S} / {S}", Q) + item(2, TWICE, Q), "assigns [Quantity] on every member"),
    (scope(f"{S} + [Measures].[Unit Cost]", Q) + item(2, TWICE, Q), "assigns [Quantity] on every member"),
    (SEVEN + scope(Q, S) + item(2, TWICE, Q), "assigns [Sales Amount] on every member"),
    (scope(Q, S) + item(2, TWICE, Q), "assigns [Sales Amount] on every member"),
    (scope(f"({S}, {PV}.&[1])", Q) + item(2, TWICE, Q), "assigns [Quantity] on every member"),
    # the member's own cells: nothing there in MD, the item would take the default member
    (SEVEN + item(2, "THIS * 2", Q), "the right side names THIS"),
    (SEVEN + item(2, "[Measures].CurrentMember * 2", Q), "reads [Measures].CurrentMember on the member it assigns"),
    (item(2, f"{Q} * 2", Q), "reads [Quantity] on the member it assigns"),
    (item(2, f"{S} * 2", Q), "reads [Sales Amount] on the member it assigns"),
    (item(2, "[Version].[Version].&[1]"), "on the member it assigns"),
    (item(2, f"IIF(IsEmpty({Q}), NULL, {PV}.&[1])", Q), "reads [Quantity] on the member it assigns"),
    (item(2, f"({Q}, {PV}.&[2]) * 2", Q), "on the member it assigns"),
    # values that do not add up
    (SEVEN + item(2, TWICE, Q, STORE), "do not add up"),
    (item(2, "7", Q) + item(2, "5", Q, STORE), "do not add up"),
    (SEVEN + item(2, f"Sum({STORES}, {PV}.&[1])", Q), "needs iteration"),
])
def test_what_an_item_cannot_show_refuses_the_group(script, reason):
    items, _, reasons = convert(script)
    assert items is None and reason in reasons, reasons


@pytest.mark.parametrize("part", [scope("5", Q, STORE), scope("NULL", Q, "[Store].[Store].&[-1]")])
def test_a_part_after_a_constant_of_the_whole_measure_is_refused(part):
    """us-seven-then-part: MD total 26 (5 + 7 + 7 + 7), the steps gave 40"""
    _, steps, reasons = convert(SEVEN + part)
    assert "Quantity" not in steps and "do not add up" in reasons
    _, steps, _ = convert(scope(f"{S} * 2", Q) + part)
    assert "Quantity" in steps
    _, steps, _ = convert(SEVEN + scope("5", Q, STORES))          # every store: every total is recalculated
    assert "Quantity" in steps
    _, steps, _ = convert(SEVEN + scope("5", Q, "[Version].[Version].&[2]"))      # rolls up nowhere
    assert "Quantity" in steps


def test_a_period_to_date_adds_the_constant_member_by_member():
    """us-ytd: 7 in January, 14 in February, equal on year, quarter, month and day"""
    items, _, _ = convert(SEVEN + item(3, PTD, Q))
    assert "SUMX(CALCULATETABLE(VALUES('Date'[Month Key])" in items["YTD"]["dax"]


def test_a_partial_assignment_the_items_overwrite_does_not_matter():
    items, steps, _ = convert(scope("5", Q, STORE) + ALL_ITEMS)
    assert items and "Quantity" in steps


def test_calculated_measures_run_their_formula_on_a_restricted_item():
    items, _, _ = convert(DBL + SEVEN + item(2, TWICE, Q), ["Dbl"])
    assert items["Prior Year"]["expand"] and items["YTD"]["expand"] and not items["Current"]["expand"]
    assert items["Prior Year"]["grain_test"] is None and "[Dbl]" not in items["Prior Year"]["dax"]
    items, _, _ = convert(DBL + SEVEN + item(2, TWICE, Q, STORES), ["Dbl"])
    assert items["Prior Year"]["expand"] and items["Prior Year"]["grain_test"] is None


@pytest.mark.parametrize("script, reason", [
    (DBL + item(2, TWICE, "[Measures].[Dbl]"), "value assignment on a calculated measure"),
    (DBL + item(2, TWICE) + item(2, f"{CUR} * 3", Q), "need both rules at once"),
    (DBL + SEVEN + item(2, TWICE, "[Version].[Version].&[2]"), "shows its constant"),
    (DBL.replace(f"{Q} * 2", f"({Q}, {PV}.&[1]) - {Q}") + item(2, TWICE, Q), "names [Period View] itself"),
    # us-calc-second: an item is not applied inside itself
    (DBL.replace(f"{Q} * 2", f"({Q}, {PV}.&[2]) * 2") + item(2, TWICE, Q), "names [Period View] itself"),
    (DBL.replace(f"{Q} * 2", f"({Q}, {PV}.&[1]) - {Q}") + item(2, TWICE, STORES), "names [Period View] itself"),
    (DBL.replace(f"{Q} * 2", PTD.replace(f"{PV}.&[1]", Q)) + item(3, PTD, Q), "navigate time themselves"),
])
def test_calculated_measures_that_cannot_follow_refuse_the_group(script, reason):
    items, _, reasons = convert(script, ["Dbl"])
    assert items is None and reason in reasons, reasons


def test_a_calculated_measure_that_names_its_member_is_kept():
    """the calculation group has only the captions, not the key column of the dimension"""
    script = DBL.replace(f"{Q} * 2", f"({Q}, {PV}.&[1]) * 2") + item(2, TWICE, Q)
    spec = copy.deepcopy(SPEC)
    spec["measures"]["Dbl"] = {"name": "Dbl", "aggregate": None}
    res = mdx_map.map_script(spec, "CALCULATE;\n" + script)
    group = next(r["plan"]["groups"][0] for r in res if r["kind"] == "SCOPE steps")
    assert group["fixed"] == ["Dbl"]
    dbl = next(r["dax"] for r in res if r["object"].endswith("[Dbl]"))
    assert "'Period View'[Period View] = \"Current\"" in dbl and "ViewKey" not in dbl


def test_expanded_items_decide_measure_names_with_parentheses():
    def measure(name, expr, **notes):
        return types.SimpleNamespace(name=name, expr=expr, annotations=notes)
    stored = [measure(n, "1", MD_MeasureGroup="Sales") for n in ("Amount (USD)", "Units")]
    group = types.SimpleNamespace(
        name="Period View", annotations={"MD2TAB_Purpose": "utility dimension [Period View]"}, expand={"YTD": (None, None)},
        items=[["YTD", "IF(ISSELECTEDMEASURE([Amount (USD)]), SELECTEDMEASURE())", None]])
    gen = types.SimpleNamespace(tables={"Sales": types.SimpleNamespace(
        measures=stored + [measure("Ratio", "[Amount (USD)] - [Units]")])}, calc_groups=[group])
    apply_mdx_map.expand_calculated_in_utility_items(gen)
    assert "CALCULATE(IF(TRUE(), [Amount (USD)])) - CALCULATE(IF(FALSE(), [Units]))" in group.items[0][1]


@pytest.mark.parametrize("script, row, reason", [
    (scope("5", Q, STORE) + item(2, TWICE, Q), "Period View", "assigns [Quantity] on every member"),
    (SEVEN + scope("5", Q, STORE) + item(2, TWICE, S), "[Quantity]", "do not add up")])
def test_the_conversion_report_names_the_reason(tmp_path, script, row, reason):
    from scripted_demo import convert_script
    out = convert_script(tmp_path, "CALCULATE;\n" + script, utility_members={
        "Period View": {"names": SPEC["utility"]["Period View"]["members"], "with_data": [1]}})
    with open(os.path.join(out, "conversion-report.json"), encoding="utf-8") as f:
        items = json.load(f)["items"]
    assert any(i["object"] == row and i["status"] == "manual" and reason in i["detail"] for i in items), items


def test_the_whole_demo_script_converts():
    """a FREEZE of the default member (SC14) is not touched by the later time calculations on the other members (SC17);
    does not depend on out/scope-demo like the test in test_mdx_map.py"""
    with open(os.path.join(ROOT, "samples", "scope-demo", "script.mdx"), encoding="utf-8") as f:
        res = mdx_map.map_script(DEMO, f.read())
    assert [r["reason"] for r in res if r["kind"] == "SCOPE" and r["class"] != "B"] == []


def test_a_frozen_measure_that_reads_the_filled_member_is_still_refused():
    freeze = f"FREEZE(({S}, [Store].[Store].[All], {PV}.&[1]));\n"
    script = scope(f"({Q}, {PV}.&[2])", S) + freeze + item(2, TWICE)
    _, steps, reasons = convert(script)
    assert "Sales Amount" not in steps and "a FREEZE pins it before" in reasons


def test_a_constant_with_a_member_the_script_creates_refuses_the_group():
    """utility-created: MD shows the constant 7 on [Diff] too, not 7 - 14"""
    diff = f"CREATE MEMBER CURRENTCUBE.{PV}.[Diff] AS {PV}.&[1] - {PV}.&[2];\n"
    items, _, reasons = convert(diff + SEVEN + item(2, TWICE, Q))
    assert items is None and "on the members the script creates on [Period View] (Diff)" in reasons
    # created-linear: MD shows S * 2 = 1268220 on [Diff], the formula gives -1268220; created-default: S at PV1
    for value in (f"{S} * 2", f"({S}, {PV}.&[1])"):
        items, _, reasons = convert(diff + scope(value, Q) + ALL_ITEMS)
        assert items is None and "on the members the script creates" in reasons
    assert convert(diff + item(2, TWICE, Q))[0]
    null = scope("NULL", Q, "[Store].[Store].&[-1]")
    # the item or the formula reads cells the NULL did not empty: another measure, another version
    of_s = f"CREATE MEMBER CURRENTCUBE.{PV}.[Diff] AS ({S}, {PV}.&[1]);\n"
    of_v2 = f"CREATE MEMBER CURRENTCUBE.{PV}.[Diff] AS {PV}.&[1] - ({PV}.&[1], [Version].[Version].&[2]);\n"
    for script in (diff + null + item(2, f"({S}, {PV}.&[1])", Q), of_s + null + item(2, TWICE, Q),
                   of_v2 + scope("NULL", Q, V1, "[Store].[Store].&[-1]") + item(2, TWICE, Q)):
        items, _, reasons = convert(script)
        assert items is None and "on the members the script creates" in reasons, script
    own = diff.replace(f"AS {PV}.&[1]", f"AS ({Q}, {PV}.&[1])")
    assert convert(own + null + item(2, f"({Q}, {PV}.&[1]) * 2", Q))[0]
    assert convert(diff + null + item(2, TWICE, Q))[0]            # created-null: equal to the formula
    assert convert(diff + null + item(2, "7", Q))[0] is None      # the formula would give -7 on store -1
    assert convert(diff.replace(f"AS {PV}", f"AS 1 + {PV}") + null + item(2, TWICE, Q))[0] is None


C, V1, V2 = "[Measures].[Cost Amount]", "[Version].[Version].&[1]", "[Version].[Version].&[2]"
PART, P1 = scope("5", Q, STORE), "[Product].[Product].&[1]"
REGION = "[Store].[Region]"
HALF = scope(f"{S} / 2 + 1", C)


@pytest.mark.parametrize("script, measure", [
    (SEVEN + scope(Q, S) + scope("5", S, STORE), "Sales Amount"),                     # ue-reader: MD 26, steps 40
    (SEVEN + scope("[Measures].CurrentMember * 2", Q) + PART, "Quantity"),
    (scope(f"({S}, [Store].[Store].[All])", Q) + PART, "Quantity"),                   # ue-all-coord: 1043477, 5
    (scope(f"({S}, [Store].[Store].&[2])", Q) + PART, "Quantity"),                    # ue-store2-coord: 344828, 574710
    (scope("7", Q, V1) + scope("5", Q, STORE, V1), "Quantity"),                       # ue-version: 26, 40
    (scope("7", Q, V1) + PART, "Quantity"),                                           # ue-version-all: 26, 40
    (HALF + scope(C, Q) + PART, "Quantity"),                                          # ue-chain: 262159.5, 262161.5
    (scope("[Measures].[Unit Cost]", Q) + PART, "Quantity"),                          # ue-max: 53.24, 85.4
    (scope("7", Q, f"{REGION}.[Region].Members") + PART, "Quantity"),                 # ue-regions: 7418, 29741
    (scope("7", Q, STORES) + scope("5", Q, P1), "Quantity"),                          # ue-stores-product: 131, 215
    (PART + scope("3", Q, P1), "Quantity"),                                           # ue-store-product: 28544, 28554
    (scope("0", Q) + scope("NULL", Q, "[Store].[Store].&[-1]"), "Quantity"),
    (scope("0", Q) + scope(Q, S) + scope("NULL", S, "[Store].[Store].&[-1]"), "Sales Amount"),
])
def test_values_that_do_not_add_up_before_a_part_are_refused(script, measure):
    _, steps, reasons = convert(script)
    assert measure not in steps and "do not add up" in reasons


REGIONS, YEARS = f"{REGION}.[Region].Members", "[Date].[Year].[Year].Members"
MONTH = "[Date].[Month].&[202401]"


@pytest.mark.parametrize("script, measure", [
    *[(scope(value, Q, REGIONS) + PART, "Quantity")                                   # ue-regions-linear, -null
      for value in (S, f"{S} * 2", f"{Q} * 1.1", "[Measures].CurrentMember * 1.1", f"{S} / {C}", "NULL")],
    (scope(f"{S} * 2", Q, f"{REGION}.&[2]") + PART, "Quantity"),                      # ue-region-two
    (scope("NULL", Q, f"{REGION}.&[2]") + PART, "Quantity"),
    (scope(S, Q, YEARS) + scope("5", Q, MONTH), "Quantity"),                          # ue-years-month
    (scope(f"{S} * 2", Q, "[Date].[Year].&[2024]") + scope("5", Q, MONTH), "Quantity"),
    (scope(S, Q, REGIONS) + scope(Q, C) + scope("5", C, STORE), "Cost Amount"),       # ue-regions-read
])
def test_an_upper_attribute_before_a_member_below_it_is_refused(script, measure):
    _, steps, reasons = convert(script)
    assert measure not in steps and "do not add up" in reasons


def test_an_upper_attribute_before_a_member_below_it_refuses_the_group():
    items, _, reasons = convert(item(2, TWICE, Q, REGIONS) + item(2, "5", Q, STORE))
    assert items is None and "do not add up" in reasons


@pytest.mark.parametrize("script", [
    scope(S, Q, REGIONS) + scope("5", Q, P1),                                         # ue-regions-product
    scope(S, Q, YEARS) + PART,                                                        # ue-years-store
    scope("0", Q) + PART,                                                             # ue-zero, -zero-two
    scope("0", Q) + PART + scope("3", Q, "[Store].[Store].&[2]"),
    scope(f"({S}, [Version].[Version].&[3])", Q) + PART,                              # ue-version-coord
    scope("7", Q, V2) + scope("5", Q, STORE, V1),                                     # ue-version-other
    scope("7", Q, STORES) + PART,                                                     # ue-stores
    scope("7", Q, STORES) + scope("5", Q, f"{REGION}.&[1]"),                          # ue-stores-region
    PART + scope("3", Q, "[Store].[Store].&[2]"),                                     # ue-store-store
    SEVEN + scope("NULL", Q) + PART,
])
def test_values_that_add_up_before_a_part_convert(script):
    _, steps, reasons = convert(script)
    assert "Quantity" in steps, reasons


@pytest.mark.parametrize("script", [
    SEVEN + item(2, TWICE, Q) + item(2, "5", Q, STORE),                               # us-item-const-part
    item(2, "7", Q) + item(3, f"({PV}.&[2])", Q) + item(3, "5", Q, STORE),            # us-item-of-item-part
    item(2, "7", Q, V2) + item(2, "5", Q, STORE, V2),
])
def test_a_part_of_an_item_over_values_that_do_not_add_up_refuses_the_group(script):
    items, _, reasons = convert(script)
    assert items is None and "do not add up" in reasons


def test_an_item_that_reads_a_refused_measure_refuses_the_group():
    items, _, reasons = convert(SEVEN + PART + item(2, f"({Q}, {PV}.&[1]) * 2", S))
    assert items is None and "reads [Quantity], which is not converted" in reasons


def test_the_report_names_the_reason_without_a_utility_dimension(tmp_path):
    from scripted_demo import convert_script
    out = convert_script(tmp_path, "CALCULATE;\n" + SEVEN + PART)
    with open(os.path.join(out, "conversion-report.json"), encoding="utf-8") as f:
        items = json.load(f)["items"]
    assert [i["status"] for i in items if i["object"] == "[Quantity]" and "do not add up" in i["detail"]] == ["manual"]


def test_two_utility_dimensions_with_items_are_refused():
    spec = copy.deepcopy(SPEC)
    spec["utility"]["Version"] = {"attribute": "Version", "default": "1", "scoped": ["2"], "table": "Version",
                                  "column": "Version", "members": {"1": "Actual", "2": "Budget", "3": "Forecast"}}
    spec["dimensions"]["Version"]["attributes"]["Version"]["utility"] = "Version"
    res = mdx_map.map_script(spec, "CALCULATE;\n" + item(2, "5", Q) + scope("9", Q, V2))
    assert not any(r["plan"]["groups"] for r in res if r["kind"] == "SCOPE steps")
    assert sum("more than one utility dimension" in (r.get("reason") or "") for r in res) == 2


def test_an_item_sees_the_quarter_a_measure_reads_with_grouping():
    """--current-member grouping: a measure under the item reads another quarter, which filters the level and does not
    group by it; with ISINSCOPE alone the item took that quarter for the All member"""
    spec = dict(copy.deepcopy(SPEC), current_member="grouping")
    share = f"{CUR} / ({PV}.&[1], [Date].[Calendar].CurrentMember.Parent)"
    res = mdx_map.map_script(spec, "CALCULATE;\n" + item(2, share, Q))
    group = next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["groups"][0]
    dax = flat(next(i["dax"] for i in group["items"] if str(i["key"]) == "2"))
    assert "ISFILTERED('Date'[Quarter])" in dax and "HASONEVALUE('Date'[Quarter])" in dax


def test_a_created_member_follows_a_filter_with_grouping_too():
    spec = dict(copy.deepcopy(SPEC), current_member="grouping")
    dax = mdx_map.translate(spec, f"({PV}.&[1], [Date].[Calendar].CurrentMember.Parent)", mode="calc_item")[0]
    assert "HASONEVALUE('Date'[Quarter])" in dax
    assert "HASONEVALUE" not in mdx_map.translate(spec, f"({Q}, [Date].[Calendar].CurrentMember.Parent)")[0]
