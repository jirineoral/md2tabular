"""A closing bracket in a measure, column or table name (`[Bad [%]]]` in MDX and in DAX).

The deterministic translator wrote the reference without doubling the bracket: `[Bad [%]] * 2` is no valid DAX, and the
dependency rule looks for the doubled form, so a reader of a placeholder stayed `converted`."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gap_check  # noqa: E402
import mdx  # noqa: E402

NAMES = ["Bad [%]", "A]B", "Rate]", "[Rate]"]


def translate(expression, **kw):
    ctx = mdx.TranslationContext(NAMES, lambda dim, hier: ("Bob's", "Code [x]", True, "key"),
                                 dimension_lookup=lambda dim: "Bob's", **kw)
    return mdx.translate_expression(expression, ctx)[0]


@pytest.mark.parametrize("name", NAMES)
def test_a_measure_reference_reads_back_as_the_same_name(name):
    ref = "[" + name.replace("]", "]]") + "]"
    for text in (f"[Measures].{ref} * 2", f"{ref} * 2"):
        assert translate(text) == f"{ref} * 2"
        assert gap_check.dax_refs(translate(text)) == [(None, name)]


def test_column_table_and_default_measure_names_are_escaped_too():
    assert translate("([Measures].[A]]B], [D].[H].&[1])") == "CALCULATE([A]]B], 'Bob''s'[Code [x]]] = 1)"
    assert translate("([D].[H].&[1], Root([D]))", default_measure="A]B") == \
        "CALCULATE([A]]B], 'Bob''s'[Code [x]]] = 1, REMOVEFILTERS('Bob''s'))"


@pytest.fixture(scope="module")
def converted(tmp_path_factory):
    from scripted_demo import convert_script
    return convert_script(tmp_path_factory.mktemp("bracket"), """CALCULATE;
CREATE MEMBER CURRENTCUBE.[Measures].[Bad [%]]] AS StrToValue("1"), VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Chain]]2] AS [Measures].[Bad [%]]] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Chain 3] AS [Measures].[Chain]]2] + 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Fine] AS [Measures].[Quantity] + 1, VISIBLE = 1;
""")


def test_the_chain_behind_a_placeholder_with_a_bracket_is_blocked(converted):
    model = gap_check.read_model(os.path.join(converted, "tmdl"))
    got = {n: (m.expr.strip(), m.annotations["MD2TAB_Status"], m.annotations.get("MD2TAB_BlockedBy"))
           for t in model.values() for n, m in t["measures"].items() if n in ("Bad [%]", "Chain]2", "Chain 3", "Fine")}
    assert got == {"Bad [%]": ("BLANK()", "placeholder", None),
                   "Chain]2": ("[Bad [%]]] * 2", "blocked", "Bad [%]"),
                   "Chain 3": ("[Chain]]2] + 1", "blocked", "Chain]2"),
                   "Fine": ("[Quantity] + 1", "converted", None)}
    with open(os.path.join(converted, "conversion-report.json"), encoding="utf-8") as f:
        rows = {i["object"] for i in json.load(f)["items"] if (i["feature"], i["status"]) == ("dependency", "blocked")}
    assert rows == {"[Chain]2]", "[Chain 3]"}


def test_the_checker_lists_the_chain_as_open(converted):
    _, found = gap_check.run(os.path.join(converted, "tmdl"), ["placeholder"])
    assert {f["object"].split("[", 1)[1][:-1]: f["level"] for f in found} == {
        "Bad [%]": "open", "Chain]2": "open", "Chain 3": "open"}


@pytest.mark.parametrize("dax, names", [
    ("[Sales [USD]]] + 1", {"Sales [USD]"}),                      # not [USD]
    ("[USD] + [A]]B]", {"USD", "A]B"}),
    ("'T'[Key] + 'It''s [x'[Col] + [M]", {"M"}),                  # a column of a quoted table is no measure
    ('"a [ b" & [M] & "[N]"', {"M"}),
    ("[M] // don't [N]\n + [O] /* \"[P] */ + [Q] -- [R]", {"M", "O", "Q"}),
    (None, set())])
def test_measure_references_are_read_as_whole_names(dax, names):
    assert mdx.dax_measure_refs(dax) == names


def test_a_name_that_contains_another_name_is_not_blocked_by_it(tmp_path):
    from scripted_demo import convert_script
    out = convert_script(tmp_path, """CALCULATE;
CREATE MEMBER CURRENTCUBE.[Measures].[USD] AS StrToValue("1"), VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Sales [USD]]] AS [Measures].[Quantity] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Reader] AS [Measures].[Sales [USD]]] + 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Real Reader] AS [Measures].[USD] + 1, VISIBLE = 1;
""")
    model = gap_check.read_model(os.path.join(out, "tmdl"))
    got = {n: m.annotations.get("MD2TAB_Status") for t in model.values() for n, m in t["measures"].items()}
    assert (got["Reader"], got["Real Reader"]) == ("converted", "blocked")


def test_a_double_minus_does_not_start_a_comment(tmp_path):
    """`--[X]` is a comment in DAX: the value and the dependency on [X] would be gone, in both translators"""
    from scripted_demo import convert_script
    out = convert_script(tmp_path, """CALCULATE;
CREATE MEMBER CURRENTCUBE.[Measures].[Bad] AS StrToValue("1"), VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Doubt] AS [Measures].[Quantity] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Plain] AS 1 + - -[Measures].[Bad], VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Mapped] AS
  CASE WHEN [Measures].[Quantity] > 1 THEN - -[Measures].[Doubt] ELSE 0 END, VISIBLE = 1;
SCOPE([Measures].[Doubt]); THIS = [Measures].[Quantity] * 3; END SCOPE;
""")
    model = gap_check.read_model(os.path.join(out, "tmdl"))
    got = {n: m for t in model.values() for n, m in t["measures"].items() if n in ("Plain", "Mapped")}
    assert {n: m.annotations["MD2TAB_Status"] for n, m in got.items()} == {"Plain": "blocked", "Mapped": "review"}
    assert "- -[Bad]" in got["Plain"].expr and "- -[Doubt]" in got["Mapped"].expr
    assert not any("--" in m.expr for m in got.values())


def test_a_calculated_measure_goes_to_the_table_of_a_referenced_measure_with_a_bracket(tmp_path):
    from scripted_demo import convert_script
    out = convert_script(tmp_path, """CALCULATE;
CREATE MEMBER CURRENTCUBE.[Measures].[Cost]]] AS [Measures].[Unit Cost] * 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Reader] AS [Measures].[Cost]]] + 1, VISIBLE = 1;
""")
    model = gap_check.read_model(os.path.join(out, "tmdl"))
    home = {n: t for t, v in model.items() for n in v["measures"]}
    assert home["Reader"] == home["Cost]"] == home["Unit Cost"] != home["Sales Amount"]


@pytest.mark.parametrize("default, name", [("[Measures].[Amt. [%]]]", "Amt. [%]"),
                                           ("[Measures].[Sales v1.2]", "Sales v1.2"),
                                           ("[Measures] . [Cost Amount] ", "Cost Amount"),
                                           ("Measures.Cost Amount", "Cost Amount"), ("Cost Amount", "Cost Amount")])
def test_the_default_measure_name_is_not_split_at_a_dot_inside_brackets(default, name):
    import gen_tmdl
    import parse_md
    demo = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
    gen = gen_tmdl.Generator(parse_md.parse_project(demo), options={"mdx_patterns": False}).build()
    gen.cube["default_measure"] = default
    assert gen.translation_context().default_measure == name


@pytest.mark.parametrize("mdx_set", ["{[Product].[Category].&[1], [Product].[Category].&[3]}",
                                     "YTD([Date].[Calendar].CurrentMember)"])
def test_sum_over_a_set_finds_a_measure_with_a_bracket(mdx_set):
    """the DAX reference doubles the bracket; the measure was looked up with the doubled name and Sum() refused"""
    import mdx_map
    with open(os.path.join(ROOT, "tests", "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
        spec = json.load(f)
    spec["measures"]["Internet Sales Amount"]["name"] = "Sales [USD]"
    dax = mdx_map.Translator(spec).translate(f"Sum({mdx_set}, [Measures].[Internet Sales Amount])")
    assert "CALCULATE([Sales [USD]]]," in dax


@pytest.mark.parametrize("name", ["V", "V]"])
def test_sum_over_a_set_of_a_calculated_measure_stays_a_placeholder(tmp_path, name):
    """a calculated measure has no aggregate (None): the lookup crashed the whole conversion"""
    from scripted_demo import convert_script
    ref = "[Measures].[" + name.replace("]", "]]") + "]"
    out = convert_script(tmp_path, f"""CALCULATE;
CREATE MEMBER CURRENTCUBE.{ref} AS [Measures].[Quantity] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[SumVia] AS
    Sum({{[Store].[Store].&[1], [Store].[Store].&[2]}}, {ref}), VISIBLE = 1;
""")
    with open(os.path.join(out, "conversion-report.json"), encoding="utf-8") as f:
        report = json.load(f)
    rows = [r for r in report["items"] if "SumVia" in str(r.get("object"))]
    assert rows and rows[0]["status"] == "placeholder"


def test_a_measure_named_inside_another_name_is_not_read():
    """[Cost [Quantity]]] does not read [Quantity], whose values the script makes uneven"""
    import mdx_map
    with open(os.path.join(ROOT, "tests", "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
        spec = json.load(f)
    stored = [v for v in spec["measures"].values() if v.get("group")]
    stored[0]["name"], stored[1]["name"] = "Quantity", "Cost [Quantity]"
    spec["_uneven"] = lambda n, dim, a, at: n == "Quantity"
    tr = mdx_map.Translator(spec)
    assert tr.uneven_in("[Cost [Quantity]]]", None, None) == []
    assert tr.uneven_in("[Quantity] + 1", None, None) == ["Quantity"]


@pytest.mark.parametrize("name", ["Cost]", "Rate [%]", "Plain"])
def test_a_perspective_keeps_a_calculated_measure_with_a_bracket(name):
    import gen_tmdl
    import parse_md
    demo = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
    gen = gen_tmdl.Generator(parse_md.parse_project(demo), options={"mdx_patterns": False}).build()
    table, measure = next(iter(gen.measure_by_mdname.values()))
    gen.measure_by_mdname = {name: (table, measure)}
    gen.cube["perspectives"] = [{"name": "P", "dimensions": [], "measure_groups": [], "kpis": [], "actions": [],
                                 "calculations": ["[Measures].[" + name.replace("]", "]]") + "]"]}]
    gen.perspective_defs = []
    gen.plan_perspectives()
    assert gen.perspective_defs[0][1][table.name]["measures"] == [measure.name]


def _capture(monkeypatch):
    """The queries a validation tool sends, without an engine."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import tom
    sent = []
    monkeypatch.setattr(tom, "query", lambda server, db, text: (sent.append(text), ([], []))[1])
    return sent


def test_validate_scope_queries_escape_measure_names(monkeypatch):
    sent = _capture(monkeypatch)
    import validate_scope as v
    v.mdx_rows("s", "d", "rows", ["A]B"], "w")
    v.dax_rows("s", "d", ["'Date'[Year]"], ["A]B"], ["f"])
    v.dax_rows("s", "d", [], ["A]B"], ["f"])
    assert "[Measures].[A]]B]" in sent[0]
    assert '"m0", [A]]B]' in sent[1] and "CALCULATE([A]]B], f)" in sent[2]
    assert v.time_calcs({"A]B": "x.PrevMember", "C": "[Measures].[A]]B] + 1"}) == {"A]B", "C"}


def test_freeze_probe_queries_escape_measure_names(monkeypatch):
    sent = _capture(monkeypatch)
    import freeze_probe
    monkeypatch.setattr(freeze_probe, "port", lambda folder: folder)
    monkeypatch.setattr(freeze_probe, "MEASURES", ["A]B"])
    freeze_probe.cells("x", "p")
    mdx_q, total = sent[0], sent[1]
    assert "[Measures].[A]]B]" in mdx_q and "CALCULATE([A]]B]," in total
    assert any('"m0", [A]]B]' in q for q in sent[2:])


def test_validate_classb_queries_escape_measure_names(monkeypatch):
    sent = _capture(monkeypatch)
    validate_classb = pytest.importorskip("validate_classb")   # needs a cube that is not in the public repository
    monkeypatch.setattr(validate_classb, "TIME_MEASURES", ["A]B"])
    validate_classb.time_checks("s", "d", "t", "e")
    assert "Measures.[A]]B]" in sent[0] and '"m0", [A]]B]' in sent[1]
