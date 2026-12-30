"""The converter writes the detail rows expression of a drillthrough action itself only where the result cannot quietly
differ from MD (docs/measurements/detail-rows-write-2026-12-28.txt); everything else stays a proposal.

Adventure Works Standard has no currency conversion: three actions are written. In the Enterprise edition only the
finance action is: the others have columns converted by a MeasureExpression."""
import copy
import json
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "md2tab"), os.path.join(ROOT, "tools")]
import compare_drillthrough  # noqa: E402
import drillthrough  # noqa: E402
import gap_check  # noqa: E402
import gen_tmdl  # noqa: E402
import parse_md  # noqa: E402
import write_tmdl  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project")
ACTIONS = ["Reseller Details", "Internet Details", "Sales Summary Details"]


@pytest.fixture(scope="module")
def ir():
    return parse_md.parse_project(os.path.join(SAMPLES, "Standard", "AWDW2019Multidimensional-SE"))


@pytest.fixture(scope="module")
def enterprise():
    return parse_md.parse_project(os.path.join(SAMPLES, "Enterprise", "AWDW2019Multidimensional-EE"))


def converted(project, out):
    gen = gen_tmdl.Generator(project).build()
    write_tmdl.write(gen, str(out / "tmdl"), "aw")
    (out / "conversion-report.json").write_text(json.dumps({"items": gen.report.items}), encoding="utf-8")
    return out, gen


@pytest.fixture(scope="module")
def built(ir, tmp_path_factory):
    return converted(ir, tmp_path_factory.mktemp("se"))


@pytest.fixture(scope="module")
def built_ee(enterprise, tmp_path_factory):
    return converted(enterprise, tmp_path_factory.mktemp("ee"))


def items(gen):
    return {i["object"]: i for i in gen.report.items if i["feature"] == "Drillthrough"}


def holders(model):
    return {(t, o.kind, o.name): o for t, c in model.items() for o in (c["table"], *c["measures"].values())
            if o.detail_rows is not None}


def test_the_expression_is_on_every_stored_measure_of_the_action_and_nowhere_else(built):
    out, gen = built
    found, model = items(gen), gap_check.read_model(str(out / "tmdl"))
    assert list(found) == ACTIONS and all(i["status"] == "converted" and i["suggestion"] is None for i in found.values())
    expected = {m for i in found.values() for m in i["drillthrough"]["measures"]}
    assert {name for _, kind, name in holders(model) if kind == "measure"} == expected
    assert not any(kind == "table" for _, kind, _ in holders(model))    # the fact tables hold calculated measures too
    assert "Internet Gross Profit" not in expected
    for i in found.values():
        f = i["drillthrough"]
        for name in f["measures"]:
            o = model[f["table"]]["measures"][name]
            assert drillthrough.lines(o.detail_rows) == drillthrough.lines(f["expression"])
            assert o.annotations["MD2TAB_DrillthroughOf"] == i["object"]
            assert o.annotations["MD2TAB_DrillthroughVerified"] == "converter"


def test_in_the_enterprise_edition_only_the_action_without_converted_amounts_is_written(built_ee):
    found = items(built_ee[1])
    assert {n for n, i in found.items() if i["drillthrough"]["written"]} == {"Finance Details"}
    for name in ACTIONS:
        assert "MeasureExpression" in found[name]["drillthrough"]["not_written"] and found[name]["status"] == "manual"


@pytest.mark.parametrize("fixture, written_actions", [("built", ACTIONS), ("built_ee", ["Finance Details"])])
def test_the_checker_closes_what_the_converter_wrote(request, fixture, written_actions):
    _, found = gap_check.run(str(request.getfixturevalue(fixture)[0] / "tmdl"), ["drillthrough"])
    assert [x["object"] for x in found if x["level"] == "closed"] == written_actions
    assert not any(x["level"] == "error" or "changed since" in x["text"] for x in found)


def test_the_rows_repeated_by_a_bridge_are_said_by_the_report_and_the_checker(built):
    out, gen = built
    found = items(gen)
    assert "every member of Sales Reason;" in found["Internet Details"]["detail"]
    assert "every member of" not in found["Reseller Details"]["detail"]
    _, checked = gap_check.run(str(out / "tmdl"), ["drillthrough"])
    assert [x["object"] for x in checked if x["level"] == "info" and "every member of Sales Reason" in x["text"]] == \
        ["Internet Details"]


def checked(model, report, tmp_path):
    (tmp_path / "r.json").write_text(json.dumps({"items": report}), encoding="utf-8")
    return gap_check.check_drillthrough(model, str(tmp_path / "r.json"))


@pytest.mark.parametrize("change", ["expression", "not written"])
def test_the_converter_mark_is_only_for_what_the_converter_wrote(built, tmp_path, change):
    out, gen = built
    model, report = gap_check.read_model(str(out / "tmdl")), copy.deepcopy(gen.report.items)
    f = next(i for i in report if i["object"] == "Reseller Details")["drillthrough"]
    if change == "expression":
        o = model["Reseller Sales"]["measures"]["Reseller Sales Amount"]
        o.detail_rows = o.detail_rows.replace("RELATED(", "MIN(", 1)
    else:
        f["written"] = None
    found = checked(model, report, tmp_path)
    assert any(x["level"] == "error" and "converter wrote" in x["text"] and x["object"] == "Reseller Details"
               for x in found)


@pytest.mark.parametrize("change", ["measure", "relationship"])
def test_a_model_changed_after_the_conversion_needs_a_new_comparison(built, tmp_path, change):
    out, gen = built
    model = gap_check.read_model(str(out / "tmdl"))
    if change == "measure":
        model["Reseller Sales"]["measures"]["Reseller Sales Amount"].expr = "1"
    else:
        row = next(r for r in model.relationships if r[0].startswith("'Reseller Sales'.") and r[2])
        row[2] = False
    found = [x for x in checked(model, gen.report.items, tmp_path) if x["object"] == "Reseller Details"]
    assert any(x["level"] == "open" and "compare again" in x["text"] for x in found)
    assert not any(x["level"] == "closed" for x in found)


# ---- what stays a proposal

def action(changed, name="Reseller Details"):
    return next(a for a in changed["cubes"][0]["actions"] if a["name"] == name)


def second(ir, default, first="true", **other):
    """Another action on the measures of Reseller Details."""
    changed = copy.deepcopy(ir)
    cube = changed["cubes"][0]
    a = action(changed)
    a["default"] = first
    cube["actions"].append({**a, "id": "Second", "name": "Second", "default": default, **other})
    changed["drillthrough"][cube["id"]]["Second"] = copy.deepcopy(changed["drillthrough"][cube["id"]][a["id"]])
    return changed


def written(changed):
    gen = gen_tmdl.Generator(changed).build()
    return {n: i["drillthrough"]["written"] is not None for n, i in items(gen).items()}, gen


def test_of_two_actions_the_default_is_written(ir):
    got, gen = written(second(ir, default=None))
    assert got["Reseller Details"] and not got["Second"]
    assert items(gen)["Second"]["status"] == "manual" and "Not written" in items(gen)["Second"]["detail"]
    assert gen.measure_by_mdname["Reseller Sales Amount"][1].annotations["MD2TAB_DrillthroughOf"] == "Reseller Details"


@pytest.mark.parametrize("first, other", [("true", "true"), (None, None), ("false", None)])
def test_two_actions_without_one_default_are_not_written(ir, first, other):
    got, gen = written(second(ir, default=other, first=first))
    assert not got["Reseller Details"] and not got["Second"] and got["Internet Details"]
    assert gen.measure_by_mdname["Reseller Sales Amount"][1].detail_rows is None


def test_an_action_with_an_unreadable_target_is_a_rival_of_every_measure_group(ir):
    got, _ = written(second(ir, default="true", target=None))
    assert not got["Reseller Details"] and not got["Internet Details"]
    got, _ = written(second(ir, default=None, target=None))
    assert got["Reseller Details"] and got["Internet Details"] and not got["Second"]


def group(changed, name):
    return next(g for g in changed["cubes"][0]["measure_groups"] if g["name"] == name)


def with_condition(changed):
    action(changed)["condition"] = "[Date].[Calendar Year].CurrentMember IS [Date].[Calendar Year].&[2012]"


def with_target_of_columns(changed):
    action(changed)["target"] = None


def with_a_column_without_dax(changed):
    cube = changed["cubes"][0]
    changed["drillthrough"][cube["id"]][action(changed)["id"]]["columns"].append({"kind": "unknown", "text": "Other"})


def with_a_converted_column(changed):
    next(m for m in group(changed, "Reseller Sales")["measures"]
         if m["name"] == "Reseller Sales Amount")["measure_expression"] = "[Sales Amount] * [Rate]"


def aggregated(how):
    def change(changed):
        group(changed, "Reseller Sales")["measures"][0]["aggregate_function"] = how
    return change


def without_dimension(changed, group_name, role, action_name):
    """The measure group does not use the role; the action has no column of it."""
    cube = changed["cubes"][0]
    cd = next(d["id"] for d in cube["dimensions"] if d["name"] == role)
    g = group(changed, group_name)
    g["dimensions"] = [md for md in g["dimensions"] if md["cube_dimension"] != cd]
    details = changed["drillthrough"][cube["id"]][action(changed, action_name)["id"]]
    details["columns"] = [c for c in details["columns"] if c.get("cube_dimension") != cd]


def with_no_active_role(changed):     # only Ship Date and Delivery Date: the active Date belongs to another group
    without_dimension(changed, "Internet Sales", "Date", "Internet Details")


def with_a_dimension_of_a_neighbour(changed):     # Reseller Orders on the same table still uses Promotion
    without_dimension(changed, "Reseller Sales", "Promotion", "Reseller Details")


@pytest.mark.parametrize("change, name, why", [
    (with_condition, "Reseller Details", "condition"),
    (with_target_of_columns, "Reseller Details", "target"),
    (with_a_column_without_dax, "Reseller Details", "no DAX for Other"),
    (with_a_converted_column, "Reseller Details", "MeasureExpression"),
    (aggregated("LastNonEmpty"), "Reseller Details", "LastNonEmpty"),
    (aggregated("DistinctCount"), "Reseller Details", "DistinctCount"),
    (aggregated("Min"), "Reseller Details", "Min"),
    (aggregated("Max"), "Reseller Details", "Max"),
    (with_no_active_role, "Internet Details", "no active relationship to 'Date'"),
    (with_a_dimension_of_a_neighbour, "Reseller Details", "filtered by 'Promotion'")])
def test_an_action_that_could_differ_stays_a_proposal(ir, change, name, why):
    changed = copy.deepcopy(ir)
    change(changed)
    got, gen = written(changed)
    item = items(gen)[name]
    assert not got[name] and why in item["drillthrough"]["not_written"]
    assert item["status"] == "manual" and "```dax" in item["suggestion"]
    assert all(gen.measure_by_mdname[m][1].detail_rows is None for m in item["drillthrough"]["measures"])


def test_a_many_to_many_dimension_without_a_relationship_keeps_the_expression_back(enterprise):
    changed = copy.deepcopy(enterprise)     # no currency conversion on the measures: only the missing relationship
    for g in changed["cubes"][0]["measure_groups"]:
        for m in g["measures"]:
            m["measure_expression"] = None
    got, gen = written(changed)
    assert not got["Reseller Details"]
    assert "'Destination Currency' has no active relationship from its bridge" in items(gen)["Reseller Details"]["drillthrough"]["not_written"]


def test_a_bridge_made_inactive_by_an_ambiguous_path_keeps_the_expression_back(ir):
    """The bridge joins Date by a role Internet Sales does not use: Date -> bridge -> Internet Sales is a second path, so
    the relationship of the bridge to the fact table is generated inactive."""
    changed = copy.deepcopy(ir)
    cube = changed["cubes"][0]
    role = next(d["id"] for d in cube["dimensions"] if d["name"] == "Delivery Date")
    usage = copy.deepcopy(next(md for md in group(changed, "Internet Sales")["dimensions"] if md["cube_dimension"] == role))
    for a in usage["attributes"]:
        if a["type"] == "Granularity":
            a["key_columns"][0]["binding"] = {"kind": "column", "table": "dbo_FactInternetSalesReason",
                                              "column": "SalesOrderLineNumber"}
    without_dimension(changed, "Internet Sales", "Delivery Date", "Internet Details")
    group(changed, "Sales Reasons")["dimensions"].append(usage)
    got, gen = written(changed)
    link = next(r for r in gen.relationships if r.both and r.to_table == "Internet Sales")
    assert not link.active and not got["Internet Details"]
    assert "no active relationship from its bridge" in items(gen)["Internet Details"]["drillthrough"]["not_written"]


def test_a_bridge_not_reached_by_its_dimension_keeps_the_expression_back(ir):
    gen = gen_tmdl.Generator(ir).build()
    f = items(gen)["Internet Details"]["drillthrough"]
    assert drillthrough.kept_back(gen, action(ir, "Internet Details"), f, [f]) is None
    next(r for r in gen.relationships if r.to_table == "Sales Reason").active = False
    assert "'Sales Reason' has no active relationship to it" in drillthrough.kept_back(
        gen, action(ir, "Internet Details"), f, [f])


@pytest.mark.parametrize("change, why", [
    ({"problem": "unknown group."}, "unknown group"), ({"measures": []}, "no column or no measure"),
    ({"expression": None}, "no column or no measure"), ({"notes": ["all members"]}, "differ"),
    ({"context": ["USERELATIONSHIP('a'[b], 'c'[d])"]}, "USERELATIONSHIP")])
def test_facts_that_keep_the_expression_back(built, ir, change, why):
    gen = built[1]
    f = items(gen)["Reseller Details"]["drillthrough"]
    assert drillthrough.kept_back(gen, action(ir), f, [f]) is None
    f = {**f, **change}
    assert why in drillthrough.kept_back(gen, action(ir), f, [f])


@pytest.mark.parametrize("kind", ["Regular", "Reference"])
def test_a_dimension_without_a_relationship_keeps_the_expression_back(built_ee, enterprise, monkeypatch, kind):
    gen = built_ee[1]
    f = items(gen)["Finance Details"]["drillthrough"]
    real = drillthrough.Facts.relationship
    monkeypatch.setattr(drillthrough.Facts, "relationship", lambda self, cd, dt:
                        None if self.usage[cd["id"]]["type"] == kind else real(self, cd, dt))
    assert "has no relationship" in drillthrough.kept_back(gen, action(enterprise, "Finance Details"), f, [f])


def test_a_table_with_the_measures_of_the_action_only_gets_the_default(tmp_path):
    table = gen_tmdl.Table("Sales", "fact")
    table.measures = [gen_tmdl.Measure("Amount", "SUM('Sales'[a])"), gen_tmdl.Measure("Qty", "SUM('Sales'[q])")]
    f = {"table": "Sales", "measures": ["Amount", "Qty"], "columns": [], "expression": "SELECTCOLUMNS(\n    'Sales',\n    \"a\", 'Sales'[a]\n)"}
    gen = types.SimpleNamespace(tables={"Sales": table}, relationships=[])
    where = drillthrough.write(gen, {"name": "Details"}, f)
    assert where == "defaultDetailRowsDefinition of 'Sales'" and not any(m.detail_rows for m in table.measures)
    path = tmp_path / "Sales.tmdl"
    path.write_text(write_tmdl.write_table(table, "ssas", "ds"), encoding="utf-8")
    _, content = gap_check.parse_table_file(str(path))
    assert content["table"].detail_rows.split() == f["expression"].split()
    assert content["table"].annotations["MD2TAB_DrillthroughOf"] == "Details"
    assert set(content["measures"]) == {"Amount", "Qty"}


# ---- the comparison tool

def run_tool(monkeypatch, folder, gen, *extra, change=lambda report: None):
    """The tool on a converted folder; both sides answer with one row of "x"."""
    report = copy.deepcopy([i for i in gen.report.items if i["feature"] == "Drillthrough"])
    change(report)
    (folder / "conversion-report.json").write_text(json.dumps({"items": report}), encoding="utf-8")
    write_tmdl.write(gen, str(folder / "tmdl"), "aw")

    def query(server, database, text):
        if text.startswith("DRILLTHROUGH"):
            return [], [["x"] * text.split(" RETURN ")[1].count("].[")]
        f = next(i["drillthrough"] for i in report if any(f"[{m}]" in text for m in i["drillthrough"]["measures"]))
        names = [c["name"] for c in f["columns"] if "dax" in c]
        return [f"[{n}]" for n in names], [["x"] * len(names)]
    monkeypatch.setattr(compare_drillthrough, "query", query)
    return compare_drillthrough.main([str(folder), "--md", "a", "--md-db", "b", "--tab", "c", "--tab-db", "d", *extra])


@pytest.fixture(scope="module")
def two(ir):
    return written(second(ir, default=None))[1]


def test_the_tool_skips_a_second_action_and_compares_the_rest(two, tmp_path, monkeypatch, capsys):
    assert run_tool(monkeypatch, tmp_path, two) == 0
    text = capsys.readouterr().out
    assert "SKIP Second" in text and text.count("OK  ") == 3


def test_a_run_without_any_comparison_fails(two, tmp_path, monkeypatch, capsys):
    assert run_tool(monkeypatch, tmp_path, two, "--only", "Second") == 1
    text = capsys.readouterr().out
    assert "SKIP Second" in text and "no comparison was run" in text


@pytest.mark.parametrize("change", ["default", "the other action is gone"])
def test_the_tool_does_not_skip(two, tmp_path, monkeypatch, capsys, change):
    def edit(report):
        if change == "default":
            next(i for i in report if i["object"] == "Second")["drillthrough"]["default"] = True
        else:
            report[:] = [i for i in report if i["object"] != "Reseller Details"]
    assert run_tool(monkeypatch, tmp_path, two, "--only", "Second", change=edit) == 1
    assert "DIFF Second: cannot be compared" in capsys.readouterr().out


@pytest.mark.parametrize("full, warned", [(2, True), (1, False)])
def test_the_tool_warns_when_the_left_out_column_multiplies_the_rows(monkeypatch, full, warned):
    f = {"cube": "C", "measure_group": "Sales", "columns": [
        {"name": "Date", "source": "[$Date].[Date]", "dax": "x"},
        {"name": "Reason", "source": "[$Reason].[Reason]", "problem": drillthrough.MANY_TO_MANY}]}

    def query(server, database, text):
        return ["[Date]"], [["a"]] * (full if "[$Reason]" in text else 1)
    monkeypatch.setattr(compare_drillthrough, "query", query)
    ok, text = compare_drillthrough.compare({"drillthrough": f}, "Amount", {"Reason"}, ("a", "b"), ("c", "d"), ("", ""), 10)
    assert ok and ("WARNING: with Reason MD returns 2 rows, without 1" in text) == warned


def test_the_tool_compares_an_action_without_a_measure_among_its_columns(monkeypatch):
    f = {"cube": "C", "measure_group": "Sales", "columns": [{"name": "Date", "source": "[$Date].[Date]", "dax": "x"}]}
    asked = []

    def query(server, database, text):
        asked.append(text)
        return ["[Date]"], [["a"]]
    monkeypatch.setattr(compare_drillthrough, "query", query)
    ok, _ = compare_drillthrough.compare({"drillthrough": f}, "Amount", set(), ("a", "b"), ("c", "d"), ("", ""), 10)
    assert ok and "SELECT {[Measures].[Amount]} ON 0 FROM [C] RETURN NAME([$Date].[Date])" in asked[1]
