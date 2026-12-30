"""Drillthrough actions: what the converter reports about them and the acceptance check of detail rows
written by hand: `gap_check.py --gap drillthrough`.

The conversion is that of the public Adventure Works sample. The model is resolved the way a person would, from the
proposal in the report; every negative case then breaks one rule and must turn into an `error`."""
import copy
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "md2tab"), os.path.join(ROOT, "tools")]
import compare_drillthrough  # noqa: E402
import drillthrough  # noqa: E402
import gap_check  # noqa: E402
import gen_tmdl  # noqa: E402
import ir_fingerprint  # noqa: E402
import parse_md  # noqa: E402
import write_tmdl  # noqa: E402

PROJECT = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                       "AWDW2019Multidimensional-EE")
ACTION, TABLE, LOST = "Reseller Details", "Reseller Sales", "Destination Currency Code"


@pytest.fixture(scope="module")
def ir():
    return parse_md.parse_project(PROJECT)


@pytest.fixture(scope="module")
def converted(ir, tmp_path_factory):
    """The model an agent starts from when the converter writes no expression itself (tests of what it writes are in
    test_detail_rows_write.py)."""
    out = tmp_path_factory.mktemp("aw")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(drillthrough, "kept_back", lambda *_: "switched off for this test")
        gen = gen_tmdl.Generator(ir).build()
    write_tmdl.write(gen, str(out / "tmdl"), "aw")
    return out, gen.report.items


def item(items, name=ACTION):
    return next(i for i in items if i["feature"] == "Drillthrough" and i["object"] == name)


class Case:
    """The converted table of the action with the edits of the agent; the other tables are read once."""

    def __init__(self, folder, items, tmp):
        self.src, self.tmp = folder / "tmdl" / "tables", tmp
        self.items = copy.deepcopy([i for i in items if i["feature"] == "Drillthrough"])
        self.f = item(self.items)["drillthrough"]
        self.dax = self.f["expression"]
        self.notes = {"MD2TAB_DrillthroughOf": ACTION,
                      "MD2TAB_DrillthroughOmitted": f"{LOST}: many-to-many, no single value on a fact row",
                      "MD2TAB_DrillthroughVerified": "compare: total and one year, rows equal"}
        self.on = None      # None: default of the table, else names of measures

    def block(self, word, depth):
        pad = "\t" * depth
        dax = "\n".join(pad + "\t\t" + x for x in self.dax.splitlines())
        text = f"{pad}{word} = ```\n{dax}\n{pad}\t\t```\n" if self.dax else ""
        return text + "".join(f"{pad}annotation {k} = {v}\n" for k, v in self.notes.items() if v is not None)

    def findings(self, model=[]):   # noqa: B006  one parsed model for the module
        if not model:
            model.append(gap_check.read_model(str(self.src.parent)))
        text = (self.src / f"{TABLE}.tmdl").read_text(encoding="utf-8")
        if self.on is None:
            head, rest = text.split("\n", 1)
            text = head + "\n" + self.block("defaultDetailRowsDefinition", 1) + rest
        for name in self.on or []:
            m = re.search(rf"^\tmeasure '?{re.escape(name)}'? = .*?(?=^\t\tannotation )", text, re.M | re.S)
            text = text[:m.end()] + self.block("detailRowsDefinition", 2) + text[m.end():]
        path = self.tmp / "table.tmdl"
        path.write_text(text, encoding="utf-8")
        name, content = gap_check.parse_table_file(str(path))
        content["_text"] = text
        report = self.tmp / "conversion-report.json"
        report.write_text(json.dumps({"items": self.items}), encoding="utf-8")
        found = gap_check.check_drillthrough({**model[0], name: content}, str(report))
        return [x for x in found if x["object"] not in ("Internet Details", "Finance Details", "Sales Summary Details")]

    def errors(self):
        return [x["text"] for x in self.findings() if x["level"] == "error"]


@pytest.fixture
def case(converted, tmp_path):
    return Case(*converted, tmp_path)


# ---- the report

def test_the_report_names_rows_measures_and_every_column(converted):
    f = item(converted[1])["drillthrough"]
    assert (f["measure_group"], f["table"], f["default"], f["problem"]) == ("Reseller Sales", TABLE, True, None)
    assert len(f["measures"]) == 11 and len(f["columns"]) == 27
    by = {c["name"]: c for c in f["columns"]}
    assert by["Reseller"]["dax"] == "RELATED('Reseller'[Reseller])"
    assert by["Sales Order Number"]["dax"] == "'Reseller Sales'[Sales Order Number]"      # a fact dimension
    assert "many-to-many" in by[LOST]["problem"] and "dax" not in by[LOST]
    assert LOST not in f["expression"]


def test_an_inactive_role_is_looked_up_by_its_own_key(converted):
    by = {c["name"]: c for c in item(converted[1])["drillthrough"]["columns"]}
    assert by["Date Date"]["dax"] == "RELATED('Date'[Date])"
    assert by["Ship Date Date"]["dax"] == "LOOKUPVALUE('Date'[Date], 'Date'[DateKey], 'Reseller Sales'[ShipDateKey])"
    assert by["Delivery Date Date"]["dax"].endswith("'Reseller Sales'[DueDateKey])")


def test_the_target_decides_the_group_and_an_unknown_target_is_said(converted, ir):
    changed = copy.deepcopy(ir)
    cube = changed["cubes"][0]
    for a, target in zip([a for a in cube["actions"] if a["kind"] == "DrillThroughAction"],
                         ('MeasureGroupMeasures("Nowhere")', None)):
        a["target"] = target
    items = gen_tmdl.Generator(changed).build().report.items
    assert "'Nowhere'" in item(items)["drillthrough"]["problem"] and not item(items)["drillthrough"]["measures"]
    assert item(items, "Internet Details")["drillthrough"]["measure_group"] == "Internet Sales"   # from its measures


def test_the_details_do_not_change_the_fingerprint(ir):
    assert ir["drillthrough"]
    assert ir_fingerprint.of_ir(ir) == ir_fingerprint.of_ir({k: v for k, v in ir.items() if k != "drillthrough"})


# ---- the checker

def test_untouched_action_is_open(case):
    case.dax, case.notes = "", {}
    assert [(x["level"], x["object"]) for x in case.findings()] == [("open", ACTION)]


def test_the_proposal_on_the_table_closes_the_action(case):
    """the calculated measures of the table get the default as well, which is said"""
    found = case.findings()
    assert [x["level"] for x in found] == ["info", "closed"]
    assert "[Reseller Gross Profit]" in found[0]["text"] and "[Reseller Sales Amount]" not in found[0]["text"]


def test_the_proposal_on_every_measure_closes_the_action(case):
    case.on = case.f["measures"]
    assert [x["level"] for x in case.findings()] == ["closed"]


def test_a_measure_without_detail_rows_is_named(case):
    case.on = case.f["measures"][1:]
    assert case.errors() == [f"not on every measure of the action: [{case.f['measures'][0]}]"]


def test_a_dropped_column_needs_a_reason(case):
    case.dax = re.sub(r'\n.*"Promotion".*', "", case.dax)
    assert any("column 'Promotion' of the action is missing" in e for e in case.errors())
    case.notes["MD2TAB_DrillthroughOmitted"] += " | Promotion: nobody uses it, agreed with the owner"
    assert case.errors() == []
    case.notes["MD2TAB_DrillthroughOmitted"] = f"{LOST}: x | Promotion: nobody uses it"
    assert case.errors() == [f"{TABLE}: MD2TAB_DrillthroughOmitted needs a reason for '{LOST}'"]


def test_a_role_read_through_the_active_relationship_is_an_error(case):
    ship = next(c for c in case.f["columns"] if c["name"] == "Ship Date Date")["dax"]
    assert ship in case.dax
    case.dax = case.dax.replace(ship, "RELATED('Date'[Date])")
    assert len(case.errors()) == 1 and "'Reseller Sales'[ShipDateKey]" in case.errors()[0]


def test_unknown_references_and_missing_rows_are_errors(case):
    case.dax = case.dax.replace("'Reseller'[Reseller]", "'Reseller'[Shop]")
    assert any("'Reseller'[Shop]" in e and "unknown" in e for e in case.errors())
    case.dax = 'ROW("x", 1)'
    assert any("does not return rows of 'Reseller Sales'" in e for e in case.errors())


def test_an_annotation_without_an_expression_is_an_error(case):
    case.dax = ""
    assert any("no detail rows expression" in e for e in case.errors())


@pytest.mark.parametrize("record, level", [(None, "error"), ("fine", "error"), ("manual-query", "error"),
                                           ("not-run: no engine here", "open"), ("manual-query: total", "closed")])
def test_the_comparison_must_be_recorded(case, record, level):
    case.notes["MD2TAB_DrillthroughVerified"] = record
    assert [x["level"] for x in case.findings() if x["level"] != "info"] == [level]


def test_a_condition_and_a_modifier_of_the_measures_must_be_answered(case):
    case.f["condition"], case.f["context"] = "[Date].[Calendar Year].CurrentMember IS x", ["USERELATIONSHIP('A'[a], 'B'[b])"]
    assert len(case.errors()) == 2
    case.f["context"] = ["REMOVEFILTERS('Customer')"]
    case.dax = f"CALCULATETABLE({case.dax}, REMOVEFILTERS( 'Customer' ))"
    case.notes["MD2TAB_DrillthroughCondition"] = "only hid the menu item, dropped"
    assert case.errors() == []


def test_the_default_of_a_table_names_the_measures_it_covers_beyond_the_action(case):
    extra = case.f["measures"].pop()
    assert f"[{extra}]" in case.findings()[0]["text"]
    case.on = [extra]
    assert any("is not a measure of the action" in e for e in case.errors())


def test_a_hand_off_stays_open_and_needs_a_reason(case):
    case.dax, case.notes = "", {"MD2TAB_DrillthroughHandOff": f"{ACTION}: second action on the same measures"}
    found = case.findings()
    assert [x["level"] for x in found] == ["open"] and "second action" in found[0]["text"]
    case.notes = {"MD2TAB_DrillthroughHandOff": f"{ACTION}: no"}
    assert len(case.errors()) == 1


def test_an_action_the_report_does_not_know_is_an_error(case):
    case.notes["MD2TAB_DrillthroughOf"] = "Reseler Details"
    assert any("no drillthrough action of that name" in e for e in case.errors())


def test_an_older_report_leaves_the_action_open(case):
    del item(case.items)["drillthrough"]
    found = case.findings()
    assert [x["level"] for x in found] == ["open"] and "older converter" in found[0]["text"]


def test_a_missing_report_is_an_error_alone_and_an_info_in_the_all_run(tmp_path):
    (tmp_path / "tmdl" / "tables").mkdir(parents=True)
    for optional, level in ((False, "error"), (True, "info")):
        _, found = gap_check.run(str(tmp_path / "tmdl"), ["drillthrough"], scope_optional=optional)
        assert [x["level"] for x in found] == [level]


@pytest.mark.parametrize("text, expected", [
    ("A: one | B: two", {"A": "one", "B": "two"}), ("a : one", {"A": "one"}), ("C: x", {}), (None, {}),
    ("A | B: both | A: alone", {"A | B": "both", "A": "alone"})])
def test_reasons_find_names_that_hold_the_separator(text, expected):
    assert gap_check.reasons(text, ["A", "B", "A | B"] if text and "|" in text and "both" in text else ["A", "B"]) == expected


# ---- review of 2026-12-27: what used to close, crash or be refused

def swap(case, a, b):
    by = {c["name"]: c["dax"] for c in case.f["columns"] if "dax" in c}
    case.dax = case.dax.replace(by[a], "@").replace(by[b], by[a]).replace("@", by[b])


@pytest.mark.parametrize("a, b", [("Ship Date Date", "Delivery Date Date"), ("Reseller", "Employee")])
def test_two_columns_that_change_places_are_errors(case, a, b):
    swap(case, a, b)
    assert len(case.errors()) == 2 and all("should read" in e for e in case.errors())


def test_every_column_of_a_role_is_checked_on_its_own(case):
    year = {"name": "Ship Date Calendar Year", "source": "[$Ship Date].[Calendar Year]", "dax": "LOOKUPVALUE(...)",
            "reads": [["Date", "Calendar Year"], ["Date", "DateKey"], [TABLE, "ShipDateKey"]]}
    case.f["columns"].append(year)
    case.dax = case.dax.rstrip(")\n") + """), "Ship Date Calendar Year", RELATED('Date'[Calendar Year]))"""
    assert len(case.errors()) == 1 and "'Reseller Sales'[ShipDateKey]" in case.errors()[0]


@pytest.mark.parametrize("rows, level", [("TOPN(10, 'Reseller Sales')", "error"), ("FILTER('Reseller Sales', FALSE())", "info")])
def test_rows_left_out_are_said(case, rows, level):
    case.dax = case.dax.replace("'Reseller Sales',", rows + ",", 1)
    assert [x["level"] for x in case.findings() if "rows" in x["text"] and "default detail" not in x["text"]
            and x["level"] != "closed"] == [level]


def test_names_are_compared_like_dax_does(case):
    case.dax = case.dax.replace("RELATED('Reseller'[Reseller])", "RELATED(reseller[RESELLER])")
    assert case.errors() == []


def test_the_arguments_of_a_modifier_may_change_places(case):
    case.f["context"] = ["USERELATIONSHIP('Reseller Sales'[ShipDateKey], 'Date'[DateKey])"]
    case.dax = f"CALCULATETABLE({case.dax}, USERELATIONSHIP( Date[DateKey], 'Reseller Sales'[ShipDateKey] ))"
    assert case.errors() == []


def test_a_comparison_needs_its_cells(case):
    case.notes["MD2TAB_DrillthroughVerified"] = "compare"
    assert len(case.errors()) == 1 and "<cells>" in case.errors()[0]


def test_brackets_in_a_quoted_table_name_are_no_reference():
    assert gap_check.dax_refs("COUNTROWS('Bob''s [R]') + 'Bob''s [R]'[x] + VAR y = 1 RETURN [M]") == [("Bob's [R]", "x"), (None, "M")]


def test_a_reason_is_not_taken_from_the_next_name():
    assert gap_check.reasons("A:  | B: a long reason", ["A", "B"]) == {"A": "", "B": "a long reason"}


def usage(cube, role, group="Reseller Sales"):
    cd = next(c["id"] for c in cube["dimensions"] if c["name"] == role)
    g = next(g for g in cube["measure_groups"] if g["name"] == group)
    return next(a for a in next(d for d in g["dimensions"] if d["cube_dimension"] == cd)["attributes"] if a["type"] == "Granularity")


def columns(ir):
    f = item(gen_tmdl.Generator(ir).build().report.items)["drillthrough"]
    return {c["name"]: c for c in f["columns"]}


def test_a_role_without_a_relationship_does_not_get_the_date_of_another(ir):
    changed = copy.deepcopy(ir)
    for role in ("Ship Date", "Delivery Date"):
        usage(changed["cubes"][0], role)["key_columns"][0]["binding"] = {"kind": "expression", "expression": "x"}
    by = columns(changed)
    assert "no relationship" in by["Ship Date Date"]["problem"] and "no relationship" in by["Delivery Date Date"]["problem"]
    assert by["Date Date"]["dax"] == "RELATED('Date'[Date])"


def test_two_roles_on_one_fact_column_share_its_relationship(ir):
    changed = copy.deepcopy(ir)
    ship = usage(changed["cubes"][0], "Ship Date")
    usage(changed["cubes"][0], "Delivery Date")["key_columns"] = copy.deepcopy(ship["key_columns"])
    by = columns(changed)
    assert by["Delivery Date Date"]["dax"] == by["Ship Date Date"]["dax"] and "ShipDateKey" in by["Ship Date Date"]["dax"]


def finance(converted):
    return item(converted[1], "Finance Details")["drillthrough"]


def test_the_rows_follow_the_default_members_and_the_blank_measures(converted):
    """measured: MD returns 15 304 rows (Actual, US Dollar, ...), the whole table has 39 409; none beside a product"""
    f = finance(converted)
    assert "(ISFILTERED('Scenario') || RELATED('Scenario'[ScenarioKey]) = 1)" in f["rows"]
    assert "NOT (" in f["rows"] and "ISFILTERED('Product')" in f["rows"]
    assert f["expression"].startswith("SELECTCOLUMNS(\n    FILTER('Financial Reporting', (ISFILTERED(")
    assert item(converted[1])["drillthrough"]["rows"] is None


def test_the_parent_attribute_is_the_parent_of_the_member(converted):
    by = {c["name"]: c for c in finance(converted)["columns"]}
    assert by["Accounts"]["dax"].startswith("IF(ISBLANK(RELATED('Account'[Accounts Parent Key])), RELATED('Account'[Account])")


def test_the_condition_on_the_rows_must_stay(case):
    case.f["rows"] = "(ISFILTERED('Promotion') || RELATED('Promotion'[Promotion]) = \"x\")"
    assert len(case.errors()) == 1 and "leave rows out" in case.errors()[0]
    case.dax = case.dax.replace("'Reseller Sales',", f"FILTER('Reseller Sales', {case.f['rows']}),", 1)
    assert case.errors() == []
    assert not any("condition on the rows" in x["text"] for x in case.findings())
    rows, good = case.f["rows"], case.dax
    for other, same in ((f"( {rows} )", True), (f"TRUE() || ({rows})", False), (f"NOT ({rows})", False), (f"({rows}) && FALSE()", False),
                        (rows.replace('"x"', '"X"'), False), (rows.replace('"x"', '" x"'), False)):
        case.dax = good.replace(rows, other)
        assert any("condition on the rows" in x["text"] for x in case.findings()) != same, other
    case.dax = good.replace('= "x"', '= "WRONG"')
    assert any(x["level"] == "info" and "condition on the rows" in x["text"] for x in case.findings())
    case.notes["MD2TAB_DrillthroughVerified"] = "not-run: no engine"
    assert len(case.errors()) == 1 and "only a comparison" in case.errors()[0]
    case.dax = good.replace("ISFILTERED('Promotion') ||", "")
    assert len(case.errors()) == 1 and "leave rows out" in case.errors()[0]


# ---- the comparison tool, without engines

def tool(monkeypatch, tmp_path, converted, change=lambda items: None, returned=None):
    """Run the tool on the converted model with the proposals as detail rows; both sides answer with one row of "x"."""
    out, items = converted[0], copy.deepcopy([i for i in converted[1] if i["feature"] == "Drillthrough"])
    change(items)
    (tmp_path / "conversion-report.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    model = gap_check.read_model(str(out / "tmdl"))
    for i in items:
        if i["drillthrough"]["table"]:
            t = model[i["drillthrough"]["table"]]["table"]
            t.detail_rows = i["drillthrough"]["expression"]
            t.annotations[gap_check.DRILL_OMITTED] = " | ".join(f"{c['name']}: no single value" for c in i["drillthrough"]["columns"]
                                                              if "problem" in c)
    asked = []

    def query(server, db, text):
        asked.append(text)
        if text.startswith("DRILLTHROUGH"):
            return [], [["x"] * (text.split(" RETURN ")[1].count("].["))]
        f = next(i["drillthrough"] for i in items if any(f"[{m}]" in text for m in i["drillthrough"]["measures"]))
        names = returned or [c["name"] for c in f["columns"] if "dax" in c]
        return [f"[{n}]" for n in names], [["x"] * len(names)]
    monkeypatch.setattr(compare_drillthrough, "query", query)
    monkeypatch.setattr(compare_drillthrough.gap_check, "read_model", lambda _: model)
    args = [str(tmp_path), "--md", "a", "--md-db", "b", "--tab", "c", "--tab-db", "d"]
    return compare_drillthrough.main(args), asked


def test_the_tool_compares_every_action(monkeypatch, tmp_path, converted, capsys):
    code, asked = tool(monkeypatch, tmp_path, converted)
    assert code == 0 and capsys.readouterr().out.count("OK  ") == 4 and "FROM [Adventure Works]" in " ".join(asked)


def test_the_tool_says_missing_columns(monkeypatch, tmp_path, converted, capsys):
    assert tool(monkeypatch, tmp_path, converted, returned=["Reseller Sales Amount"])[0] == 1
    assert "do not return" in capsys.readouterr().out


def test_an_action_without_a_measure_group_does_not_stop_the_others(monkeypatch, tmp_path, converted, capsys):
    def change(items):
        item(items)["drillthrough"].update(problem="unknown target", measure_group=None, table=None, measures=[], columns=[])
    code, _ = tool(monkeypatch, tmp_path, converted, change)
    text = capsys.readouterr().out
    assert code == 1 and "unknown target" in text and text.count("OK  ") == 3


def test_a_text_like_007_is_no_number():
    assert compare_drillthrough.differences(["a"], [["007"], ["Nan"], ["1"]], [["7"], ["Nan"], [1]])[0][1:3] == (1, 1)


def test_the_drillthrough_statement_asks_for_names_and_measures():
    q = compare_drillthrough.drillthrough("Cube", "[Sales].[Amount]", ["[Sales].[Amount]", "[$Date].[Date]"], "[D].[Y].&[1]", 9)
    assert q == ("DRILLTHROUGH MAXROWS 9 SELECT {[Measures].[Amount]} ON 0 FROM [Cube] WHERE ([D].[Y].&[1]) "
                 "RETURN [Sales].[Amount], NAME([$Date].[Date])")


def test_values_are_compared_without_order_and_a_difference_is_counted():
    names = ["a", "b"]
    assert compare_drillthrough.differences(names, [[1, "x"], [2.00001, None]], [["2", ""], [1.0, "x"]]) == []
    (d,) = compare_drillthrough.differences(names, [[1, "x"], [1, "x"]], [[1, "x"], [1, "y"]])
    assert d[:3] == ("b", 1, 1)


def test_equal_values_in_other_rows_are_a_difference():
    assert compare_drillthrough.pairs_differ([[1, "x"], [2, "y"]], [[1, "y"], [2, "x"]]) == 2
