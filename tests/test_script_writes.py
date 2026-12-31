"""Writes of the MDX script that were not recognized: the measure, or a KPI goal over it, converted as if nothing assigned it.

A range of measures, a set function on the left of = without parentheses, a target that says "Measures" but names no measure, and an
assignment outside SCOPE to a calculated measure. The other half: a script that writes another measure, a property, a comment
or a string refuses nothing.
"""
import copy

import pytest

import test_kpi_trend  # noqa: F401  (puts md2tab on the path)
from test_freeze_calculated import DEMO, PLAIN, Q, assign, member, run
from test_kpi_trend import BACK, GOAL
import gen_tmdl
import mdx
import mdx_map
import parse_md

Y = "[Date].[Year].&[2024]"
COST, SALES, FOUR = "[Measures].[Cost Amount]", "[Measures].[Sales Amount]", "[Measures].[Four]"
RANGE = f"{SALES}:{COST}"           # [Quantity] may lie between the two
RANGES = [assign(RANGE), assign(f"{{{RANGE}}}, {Y}"), assign("[Sales Amount] : [Cost Amount]"), f"({RANGE}, {Y}) = 5;\n", f"{{{RANGE}}} = 5;\n",
          f"CREATE SET CURRENTCUBE.[MS] AS {{{RANGE}}};\n" + assign("[MS]"),
          f"CREATE SET CURRENTCUBE.[MS] AS '{{{RANGE}}}';\n([MS], {Y}) = 5;\n", assign(f"{SALES}:NULL")]
FUNCTIONS = [f"Descendants({Y}) = 5;\n", "Leaves([Date]) = 5;\n", "Root([Date]) = 5;\n", f"IF 1 = 1 THEN Descendants({Y}) = 5 END IF;\n",
             f"Descendants({Y}, {COST}) = 5;\n", f"(ParallelPeriod([Date].[Calendar].[Year], {COST}, {Y})) = 5;\n", f"(Ancestor({Y}, {COST})) = 5;\n", f"(Ancestors({Y}, {COST})) = 5;\n",
             f"(LastPeriods({COST}, {Y})) = 5;\n",
             "CREATE SET CURRENTCUBE.Written AS {[Date].[Year].&[2024]};\nWritten = 5;\n"]
NAMELESS = [f"([Measures].CurrentMember, {Y}) = 5;\n", f"([Measures].DefaultMember, {Y}) = 5;\n", f"(Measures.CurrentMember, {Y}) = 5;\n",
            "([Product].[Category].&[Measures]) = 5;\n", "([Product].[Category].[Measures]) = 5;\n",
            f"(Filter([Date].[Year].Members, {COST} > 5)) = 5;\n"]
NAMELESS_SCOPES = [assign(f"[Measures].CurrentMember, {Y}"), assign("[Product].[Category].&[Measures]"),
                   assign("[Measures].[MeasuresLevel].Members"), f"SCOPE({Y});\nIF {COST} > 5 THEN THIS = 5 END IF;\nEND SCOPE;\n"]
OTHERS = [f"{COST} = 5;\n", f"({COST}, {Y}) = 5;\n", assign(f"{COST}, {Y}"), f"(Leaves([Date]), {COST}) = 5;\n",
          assign(f"{COST}, [Date].[Year].&[2023]:[Date].[Year].&[2024]"), f"({COST}, {{{Y}:NULL}}) = 5;\n",
          f"SCOPE({COST});\n([Measures].CurrentMember, {Y}) = 5;\nEND SCOPE;\n", f"SCOPE({COST});\nDescendants({Y}) = 5;\nEND SCOPE;\n",
          f"CREATE SET CURRENTCUBE.[MS] AS {{{COST}}};\n([MS], {Y}) = 5;\n", f"CREATE SET CURRENTCUBE.[MS] AS {{{COST}}};\n" + assign(f"[MS], {Y}"),
          f"{COST} = {Q} * 2;\n", f"IF {Q} > 5 THEN {COST} = 5 END IF;\n", "[Cost Amount] = 5;\n"]
NO_WRITES = [f"FORMAT_STRING({Q}) = '0';\n", "Format_String([Measures].CurrentMember) = '0';\n", f"VISIBLE({FOUR}) = 0;\n",
             f"Font_Color({RANGE}) = 1;\n", assign(Q).replace("THIS", "FORMAT_STRING(THIS)"), f"DESCRIPTION({FOUR}) = 'x';\n",
             f"-- {RANGE} = 5;\n/* Descendants({Y}) = 5; */\n// {FOUR} = 5;\n",
             f"CREATE MEMBER CURRENTCUBE.[Measures].[Note] AS \"{RANGE} = 5; {FOUR} = 5\", FORMAT_STRING = \"0;{RANGE}\", VISIBLE = 0;\n",
             f"CREATE MEMBER CURRENTCUBE.[Measures].[Wide] AS Sum({{{RANGE}}}, 1), VISIBLE = 1;\n",
             f"CREATE SET CURRENTCUBE.[Unused] AS {{{RANGE}}};\n", f"CREATE ACTION CURRENTCUBE.[a] FOR CELLS AS '{FOUR} = 5';\n"]


def goal(script):
    kpi = {"name": "K", "value": Q, "goal": GOAL}
    res = mdx_map.map_cube(copy.deepcopy(PLAIN), {"mdx_script": "CALCULATE;\n" + script, "kpis": [kpi]})
    return next(r for r in res if r["kind"] == "KPI")


def refused(script, name="Four", expression=f"{Q} * 2"):
    r = run(member(name, expression) + script)[0][name]
    assert (r["dax"] is None) == (r["status"] == "manual")
    return r["reason"] if r["dax"] is None else None


@pytest.mark.parametrize("script", RANGES)
def test_a_range_of_measures_refuses_the_goal_and_the_calculated_measure(script):
    got = goal(script)
    assert "goal" not in got["parts"] and any("the script assigns cells" in n for n in got["notes"])
    assert "range of measures" in refused(script)


@pytest.mark.parametrize("script", FUNCTIONS + NAMELESS)
def test_a_target_that_names_no_measure_writes_every_one(script):
    got = goal(script)
    assert "goal" not in got["parts"] and any("the script assigns cells" in n for n in got["notes"])
    assert "outside SCOPE" in refused(script)


@pytest.mark.parametrize("script", NAMELESS_SCOPES + [f"SCOPE({Y});\n{FUNCTIONS[1]}END SCOPE;\n"])
def test_a_scope_that_names_no_measure_refuses_the_goal(script):
    assert "goal" not in goal(script)["parts"]


@pytest.mark.parametrize("script", [
    f"{FOUR} = 5;\n", f"({FOUR}, {Y}) = 5;\n", f"{{{FOUR}, {COST}}} = 5;\n", "Measures.Four = 5;\n", f"Descendants({Y}, {FOUR}) = 5;\n",
    f"({Y}) = 5;\n", f"([Measures].AllMembers, {Y}) = 5;\n", f"IF {Q} > 5 THEN {FOUR} = 5 END IF;\n",
    f"CREATE SET CURRENTCUBE.[MS] AS {{{FOUR}}};\n([MS], {Y}) = 5;\n",
    f"CREATE CELL CALCULATION CURRENTCUBE.[C] FOR '({FOUR})' AS '5';\n"])
def test_a_calculated_measure_assigned_outside_scope_is_refused(script):
    assert "assigns its cells outside SCOPE" in refused(script)


@pytest.mark.parametrize("script", [f"({Y}) = 5;\n", f"{FOUR} = 5;\n", f"CREATE SET CURRENTCUBE.[MS] AS {{{FOUR}}};\n" + assign("[MS]")])
def test_the_guard_of_a_shifted_period_knows_the_assignment(script):
    assert refused(script, expression=f"IIF(IsEmpty({BACK}), 0, 1)")


@pytest.mark.parametrize("script", [""] + OTHERS + NO_WRITES)
def test_a_script_that_writes_something_else_refuses_nothing(script):
    assert "NoGoalYearBack" in goal(script)["parts"]["goal"]
    for expression in (f"{Q} * 2", GOAL, f"IIF(IsEmpty({BACK}), 0, 1)"):
        assert refused(script, expression=expression) is None


def test_an_assignment_of_the_measure_it_reads_keeps_the_formula():
    assert refused(f"({Q}, {Y}) = 5;\n") is None


def test_only_the_assigned_calculated_measure_is_refused():
    members, _ = run(member("Dbl", f"{Q} * 2") + member("Four", f"{Q} * 4") + f"{FOUR} = 5;\n")
    assert members["Four"]["dax"] is None and members["Dbl"]["dax"]


def test_an_assignment_on_another_member_of_a_utility_dimension_keeps_the_formula():
    from test_freeze_outside_scope import SPEC
    assert run(member("Four", f"{Q} * 2") + "([Period View].[Period View].&[3]) = 5;\n", SPEC)[0]["Four"]["dax"]


@pytest.mark.parametrize("text, names, found", [
    ("([Measures].[A]:[Measures].[C])", (), True), ("Measures.A : Measures.C", (), True), ("([Measures].[A: b], [Date].[Year].&[1])", (), False),
    ("[Measures].[A], {[Date].[Year].&[1]:[Date].[Year].&[2]}", (), False), ("[A]:[C]", ("a", "c"), True), ("[A]:[C]", (), False),
    ("([Date].[Year].[A]:[Date].[Year].[C])", ("a", "c"), False), ("[Measures].[A]", ("a",), False)])
def test_range_of_measures_in_a_target(text, names, found):
    assert mdx.targets_measure_range(text, names) is mdx.targets_unbounded_measures(text, names) is found


CELLS = "CREATE CELL CALCULATION CURRENTCUBE.[C for x as y] FOR "


@pytest.mark.parametrize("script", [CELLS + f"({Y}) AS '{COST} * 2';\n", CELLS + f"{{{Y}}} AS '{COST} * 2';\n", CELLS + f"({FOUR}) AS '5';\n",
                                    CELLS + f"{Y} AS {COST} * 2, CONDITION = '{COST} > 1';\n", CELLS + f"'({FOUR})' AS '{COST}';\n"])
def test_the_subcube_of_a_cell_calculation_without_quotes(script):
    """review: the form of the documentation; the measure of the expression was taken for the target"""
    assert "outside SCOPE" in refused(script)
    assert ("goal" in goal(script)["parts"]) == (FOUR in script)


@pytest.mark.parametrize("script", [CELLS + f"({COST}) AS '{FOUR} * {Q}';\n", CELLS + f"'({COST})' AS '{FOUR} * {Q}';\n",
                                    CELLS + f"{{({COST}, {Y})}} AS {FOUR} * {Q};\n"])
def test_the_expression_of_a_cell_calculation_only_reads(script):
    assert refused(script) is None and "goal" in goal(script)["parts"]
    assert "Quantity" not in mdx.value_target_text(mdx.parse_script(script))
    assert "Quantity" not in mdx_map.assignment_target(script)


@pytest.mark.parametrize("target", [
    f"AddCalculatedMembers({{{COST}}})", f"AddCalculatedMembers({COST})", "AddCalculatedMembers([Measures].Members)", f"{COST}.Level.AllMembers",
    f"{COST}.Hierarchy.AllMembers", f"{COST}.Dimension.AllMembers", "Measures.[Cost Amount].Level.AllMembers", f"{COST}.Siblings",
    "[Measures].AllMembers", "StrToSet('[Measures].[F' + 'our]')", "StrToMember(\"[Measures].[\" + UserName() + \"]\")"])
def test_a_set_reached_from_one_measure_may_hold_every_measure(target):
    script = f"({target}, {Y}) = 5;\n"
    assert "outside SCOPE" in refused(script) and "goal" not in goal(script)["parts"]
    assert "goal" not in goal(assign(target))["parts"]


STORED = ["[Measures].Members", "[Measures].Children", "[Measures].[MeasuresLevel].Members", f"{COST}.Level.Members", f"{COST}.Hierarchy.Members",
          f"{COST}.Dimension.Members", f"{COST}.Parent.Children"]


@pytest.mark.parametrize("target", STORED)
def test_the_members_of_measures_are_the_stored_ones(target):
    """measured for FREEZE (mm-whole, mc-whole): no calculated measure among them"""
    script = f"({target}, {Y}) = 5;\n"
    assert refused(script) is None and "goal" not in goal(script)["parts"]
    assert refused(script, expression=GOAL)
    assert refused(script + f"{FOUR} = 5;\n") and refused(f"({{{target}, {FOUR}}}, {Y}) = 5;\n")


@pytest.mark.parametrize("literal", ["StrToMember('[Date].[Year].&[2024]')", "StrToMember('[Date].[Year].&[' + '2024]')"])
def test_a_string_about_another_dimension_leaves_the_named_measure(literal):
    script = f"({COST}, {literal}) = 5;\n({literal}, StrToMember('{COST}')) = 5;\n"
    assert refused(script) is None and "goal" in goal(script)["parts"]


@pytest.mark.parametrize("condition", ["Measures.CurrentMember IS {}", "([Measures].CurrentMember is {})"])
def test_a_condition_on_the_current_measure_says_which_one_is_written(condition):
    def scripts(name):
        test = f"IF {condition.format(name)} THEN "
        return [f"{test}({Y}) = 10 END IF;\n", f"SCOPE({Y});\n{test}THIS = 10 END IF;\nEND SCOPE;\n"]
    for script in scripts(COST) + scripts("[Cost Amount]") + scripts("Measures.[Cost Amount]"):
        assert "goal" in goal(script)["parts"]
        for expression in (f"{Q} * 2", f"IIF(IsEmpty({BACK}), 0, 1)"):
            assert refused(script, expression=expression) is None
    assert all("goal" not in goal(script)["parts"] for script in scripts(Q))
    assert "outside SCOPE" in refused(scripts(FOUR)[0])


@pytest.mark.parametrize("condition", [f"Measures.CurrentMember IS {COST} OR 1 = 1", f"NOT Measures.CurrentMember IS {COST}", f"{COST} > 5",
                                       f"[Date].[Year].CurrentMember IS {Y}", "Measures.CurrentMember IS Measures.DefaultMember"])
def test_any_other_condition_says_nothing_about_the_target(condition):
    script = f"IF {condition} THEN ({Y}) = 10 END IF;\n"
    assert "outside SCOPE" in refused(script) and "goal" not in goal(script)["parts"]


def test_a_condition_with_else_writes_the_other_measures():
    assert refused(f"IF Measures.CurrentMember IS {COST} THEN ({Y}) = 10 ELSE ({Y}) = 5 END IF;\n")


@pytest.mark.parametrize("target, calculated", [(Y, True), ("[Measures].AllMembers", True), ("[Measures].Members", False), (COST, False), (FOUR, True)])
def test_the_writes_of_an_assignment_hold_the_calculated_measures(target, calculated):
    spec = copy.deepcopy(PLAIN)
    spec["measures"]["Four"] = {"name": "Four", "aggregate": None}
    res = mdx_map.map_script(spec, "CALCULATE;\n" + member("Four", f"{Q} * 2") + f"({target}) = 5;\n")
    (r,) = [r for r in res if r["kind"] == "assignment"]
    assert ("Four" in r["refused_writes"]) is calculated
    assert ("Cost Amount" in r["refused_writes"]) is (target != FOUR)


@pytest.fixture(scope="module")
def demo():
    return parse_md.parse_project(DEMO)


@pytest.mark.parametrize("script, four, five", [
    ("", "converted", "converted"), (f"{COST} = 5;\n", "converted", "converted"), (f"{Q} = 5;\n", "review", "review"),
    (f"{FOUR} = 5;\n", "placeholder", "blocked"), (assign(RANGE), "placeholder", "placeholder"),
    ("Leaves([Date]) = 5;\n", "placeholder", "placeholder"), (f"([Measures].AllMembers, {Y}) = 5;\n", "placeholder", "placeholder"),
    (f"([Measures].Members, {Y}) = 5;\n", "review", "review"), (f"({COST}.Level.Members, {Y}) = 5;\n", "review", "review"),
    (f"CREATE SET CURRENTCUBE.[MS] AS [Measures].Members;\n([MS], {Y}) = 5;\n", "review", "review"),
    (f"IF Measures.CurrentMember IS {Q} THEN ({Y}) = 5 END IF;\n", "review", "review")])
def test_the_model_does_not_keep_the_formula(demo, script, four, five):
    """the generator translates [Q] * 2 before the mapping layer: that DAX has to leave the model too"""
    ir = copy.deepcopy(demo)
    ir["cubes"][0].update(kpis=[], mdx_script="CALCULATE;\n" + member("Four", f"{Q} * 2") + member("Five", f"{FOUR} + 1") + script)
    gen = gen_tmdl.Generator(ir).build()
    got = {m.name: m for t in gen.tables.values() for m in t.measures}
    assert [got[n].annotations["MD2TAB_Status"] for n in ("Four", "Five")] == [four, five]
    assert (got["Four"].expr == "BLANK()") == (four == "placeholder")
    if four == "review":
        assert got["Quantity"].annotations["MD2TAB_Status"] == "review" and got["Four"].annotations["MD2TAB_ReviewBecause"] == '["Quantity"]'
        assert [i for i in gen.report.items if i["object"] == "[Quantity]" and "changes the values of this stored measure" in i["detail"]]
    if four == "placeholder":
        assert "not converted" in got["Four"].annotations["MD2TAB_HandOff"]
        assert [i for i in gen.report.items if i["object"] == "[Four]" and i["status"] == "placeholder" and "statement #" in i["detail"]]


# ---- 2026-12-30, second round: a SCOPE that names no measure, the stored measures, writes and non-writes not recognized


def statuses(demo, script, options=None):
    ir = copy.deepcopy(demo)
    ir["cubes"][0].update(kpis=[], mdx_script="CALCULATE;\n" + member("Four", f"{Q} * 2") + member("Five", f"{COST} + 1") + script)
    gen = gen_tmdl.Generator(ir, options=options).build()
    got = {m.name: m for t in gen.tables.values() for m in t.measures}
    return [got[n].annotations.get("MD2TAB_Status") for n in ("Quantity", "Cost Amount", "Four", "Five")], got, gen.report.items


UNTOUCHED = [None, None, "converted", "converted"]
EVERY = ["review", "review", "placeholder", "placeholder"]
ONLY_COST = [None, "review", "converted", "review"]
ONLY_FOUR = [None, None, "placeholder", "converted"]
LIST = f"{{{FOUR}, {COST}}}"


@pytest.mark.parametrize("script", [
    assign(Y, "5"), assign("[Measures].AllMembers"), assign(f"[Measures].AllMembers, {Y}"), assign(f"AddCalculatedMembers({{{COST}}})"),
    assign(f"{COST}.Level.AllMembers, {Y}"), f"SCOPE({Y});\nSCOPE([Store].[Store].&[1]);\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\n",
    f"SCOPE({Y});\n([Store].[Store].&[1]) = 5;\nEND SCOPE;\n", assign("[Product].[Category].&[1], [Product].[Category].[All]"),
    f"SCOPE({Y});\nIF {COST} > 5 THEN THIS = 5 END IF;\nEND SCOPE;\n", assign("[Period View].[Period View].&[1]")])
def test_a_scope_over_every_measure_refuses_the_calculated_and_marks_the_stored(demo, script):
    """row 1 and 2: the formula stayed `converted` and the stored measures had no mark"""
    assert "in a SCOPE over every measure" in refused(script) or "[Period View]" in script
    found, got, items = statuses(demo, script)
    assert found == EVERY and got["Four"].expr == "BLANK()"
    assert "in a SCOPE over every measure" in got["Four"].annotations["MD2TAB_HandOff"]
    assert [i for i in items if i["object"] == "[Quantity]" and i["status"] == "review" and "statement #" in i["detail"]]


@pytest.mark.parametrize("script, expected", [
    (f"({Y}) = 5;\n", EVERY), ("Leaves([Date]) = 5;\n", EVERY), (assign(RANGE), EVERY),
    (f"CREATE SET CURRENTCUBE.[MS] AS {{{COST}}};\n" + assign(f"[MS], {Y}"), ONLY_COST),
    (f"CREATE SET CURRENTCUBE.[MS] AS {{{COST}}};\n([MS], {Y}) = 5;\n", ONLY_COST),
    (f"IF 1 = 1 THEN ({COST}, {Y}) = 5 ELSE ({Y}) = 5 END IF;\n", EVERY)])
def test_the_stored_measures_an_assignment_writes_by_no_name_are_marked(demo, script, expected):
    assert statuses(demo, script)[0] == expected


@pytest.mark.parametrize("script", [assign("[Version].[Version].&[2]"), assign("[Version].[Version].&[2]").replace("THIS = 7;", "THIS = 7;\nFORMAT_STRING(THIS) = '0';")])
def test_a_scope_on_a_member_nothing_rolls_up_from_marks_and_keeps_the_formula(demo, script):
    """[Version] has no All member and &[1] is its default: only the cells of &[2] are wrong"""
    found, got, _ = statuses(demo, script)
    assert found == ["review"] * 4 and got["Four"].expr != "BLANK()"
    assert got["Four"].annotations["MD2TAB_ReviewBecause"] == '["Quantity"]'


def test_a_scope_on_another_member_of_a_utility_dimension_keeps_everything():
    from test_freeze_outside_scope import SPEC
    assert run(member("Four", f"{Q} * 2") + assign("[Period View].[Period View].&[3]", "5"), SPEC)[0]["Four"]["dax"]


@pytest.mark.parametrize("script", [
    assign(COST), assign(f"{COST}, {Y}", "NULL"), f"SCOPE([Measures].AllMembers);\n({COST}, {Y}) = 5;\nEND SCOPE;\n",
    f"SCOPE([Measures].AllMembers);\nSCOPE({COST});\nTHIS = NULL;\nEND SCOPE;\nEND SCOPE;\n"])
def test_the_innermost_measure_decides(demo, script):
    """the other measures stay as they are, also under a SCOPE of every measure"""
    assert statuses(demo, script)[0] == ONLY_COST


def test_without_the_mapping_layer_the_doubt_is_marked_too(demo):
    for script in (assign(Y), f"({Y}) = 5;\n"):
        assert statuses(demo, script, {"mdx_patterns": False})[0] == ["review"] * 4
    assert statuses(demo, "", {"mdx_patterns": False})[0] == UNTOUCHED


CALCULATION = " CELL CALCULATION CURRENTCUBE.[C] FOR "


@pytest.mark.parametrize("script, expected", [
    (f"CREATE SESSION{CALCULATION}'({Y})' AS '5';\n", EVERY), (f"CREATE GLOBAL{CALCULATION}({Y}) AS {COST} * 2;\n", EVERY),
    (f"CREATE SESSION{CALCULATION}'({FOUR})' AS '5';\n", ONLY_FOUR), (f"CREATE GLOBAL{CALCULATION}'({FOUR})' AS '5';\n", ONLY_FOUR),
    (f"CREATE GLOBAL{CALCULATION}'({COST})' AS '{FOUR}';\n", ONLY_COST),
    (f"ALTER CUBE CURRENTCUBE CREATE CELL CALCULATION [C] FOR '({FOUR})' AS '5';\n", ONLY_FOUR),
    ("* = 5;\n", EVERY), ("(*) = 5;\n", EVERY), (f"SCOPE({Y});\n* = 5;\nEND SCOPE;\n", EVERY), ("IF 1 = 1 THEN * = 5 END IF;\n", EVERY),
    (f"SCOPE({COST});\n* = 5;\nEND SCOPE;\n", ONLY_COST),
    (f"({{{Y}}} HAVING {COST} > 5) = 5;\n", EVERY), (f"{{{Y} HAVING {COST} > 5}} = 5;\n", EVERY), (assign(f"{{{Y} HAVING {COST} > 5}}"), EVERY),
    (f"{{{Y} HAVING {COST} > 5, {FOUR}}} = 5;\n", ONLY_FOUR), (f"({{{Y} HAVING {FOUR} > 5}}, {COST}) = 5;\n", ONLY_COST),
    (f"(DrilldownLevelTop({{{Y}}}, 3, , {COST})) = 5;\n", EVERY), (assign(f"DrilldownLevelBottom({{{Y}}}, 3, , {COST})"), EVERY),
    (f"(DrilldownMemberTop({{{Y}}}, {{{Y}}}, 3, {COST})) = 5;\n", EVERY), (f"(DrilldownLevelTop({{{Y}}}, 3, , {FOUR}), {COST}) = 5;\n", ONLY_COST)])
def test_writes_that_were_not_recognized(demo, script, expected):
    """row 3"""
    assert statuses(demo, script)[0] == expected


@pytest.mark.parametrize("script, expected", [
    (f"(Except({LIST}, {{{COST}}}), {Y}) = 5;\n", ONLY_FOUR), (f"(Except({LIST}, {{{FOUR}}}), {Y}) = 5;\n", ONLY_COST),
    (f"(Except({LIST}, Measures.[four]), {Y}) = 5;\n", ONLY_COST), (assign(f"Except({LIST}, {{{FOUR}}}), {Y}"), ONLY_COST),
    (f"CREATE SET CURRENTCUBE.[MS] AS Except({LIST}, {{{FOUR}}});\n([MS], {Y}) = 5;\n", ONLY_COST),
    (f"(Except([Measures].Members, {{{Q}}}), {Y}) = 5;\n", ONLY_COST),
    (f"(Except([Measures].AllMembers, {{{FOUR}, {Q}}}), {Y}) = 5;\n", [None, "review", "converted", "placeholder"]),
    (f"TRANSLATION({FOUR}, 1029) = 'x';\n", UNTOUCHED), (f"{FOUR}.FORMAT_STRING = '0';\n", UNTOUCHED), ("[Four].Format_String = '0';\n", UNTOUCHED),
    ("Measures.Four.FORMAT_STRING = '0';\n", UNTOUCHED), (f"{FOUR}.Caption = 'x';\n", UNTOUCHED), (f"({FOUR}, {Y}).BACK_COLOR = 1;\n", UNTOUCHED),
    (f"IF {Q} > 5 THEN {FOUR}.FORE_COLOR = 1 END IF;\n", UNTOUCHED), (f"SCOPE({FOUR});\n[Four].FORMAT_STRING = '0';\nEND SCOPE;\n", UNTOUCHED),
    (f"CREATE SET [Retail Planning].[T] AS {{{COST}}};\n([T], {Y}) = 5;\n", ONLY_COST),
    (f"CREATE SET [Retail Planning].[T] AS {{{COST}}};\n([Retail Planning].[T], {Y}) = 5;\n", ONLY_COST),
    (f"CREATE SET CURRENTCUBE.[T] AS {{{COST}}};\n(CURRENTCUBE.[T], {Y}) = 5;\n", ONLY_COST),
    (f"CREATE SET [Retail Planning].T AS {{{COST}}};\n" + assign(f"[Retail Planning].[T], {Y}"), ONLY_COST)])
def test_what_was_refused_without_a_reason(demo, script, expected):
    """row 4"""
    assert statuses(demo, script)[0] == expected


@pytest.mark.parametrize("script, expected", [
    (f"(Except({LIST}, Filter({{{FOUR}}}, {Q} > 5)), {Y}) = 5;\n", None), (f"(Except({LIST}, {{({FOUR}, {Y})}}), {Y}) = 5;\n", None),
    (f"({{Except({LIST}, {{{FOUR}}}), {FOUR}}}, {Y}) = 5;\n", None), (f"({{Except([Measures].AllMembers, {{{FOUR}}}), {FOUR}}}, {Y}) = 5;\n", None),
    (f"({{Except([Measures].AllMembers, {{{FOUR}}}), [Measures].AllMembers}}, {Y}) = 5;\n", None),
    (f"(Except([Measures].AllMembers, {{[Product].[Category].&[1]}}), {Y}) = 5;\n", EVERY), ("([Measures].FORMAT_STRING, [Four]) = 5;\n", None),
    ("[Date].[Year].Caption = 5;\n", EVERY), ("([Date].[Year].&[2024], [Four]).Item(0) = 5;\n", None), ("[Measures].* = 5;\n", EVERY),
    (f"CREATE SET CURRENTCUBE.[T] AS {{{COST}}};\n([Product].[T], {Y}) = 5;\n", EVERY),
    (f"CREATE SET CURRENTCUBE.[T] AS {{{COST}}};\n([Product].[Category].[T]) = 5;\n", EVERY)])
def test_the_exceptions_of_the_fourth_row_open_no_hole(demo, script, expected):
    """a measure taken out under a condition or named again, a measure called like a property, a member called like a named set"""
    found = statuses(demo, script)[0]
    assert found[2] == "placeholder" and (expected is None or found == expected)


@pytest.mark.parametrize("text, found", [
    ("Measures.Caption = 5", False), ("[Measures].Format_String = 5", False), ("CURRENTCUBE.[Measures].Description = 5", False),
    ("([Measures].[X].Caption) = 5", False), ("[Product].[Category].Visible = 5", False), ("[Measures].[A.FORMAT_STRING] = 5", False),
    ("[Measures].[X] = [Measures].[Y].FORMAT_STRING", False), ("[Measures].[X] . Format_String = '0'", True), ("[X].FORE_COLOR = 1", True),
    ("THIS.Caption = 'x'", True), ("Translation([Measures].[X], 1029) = 'x'", True), ("[Measures].[X=1].FORMAT_STRING = '0'", True)])
def test_a_property_behind_the_object(text, found):
    assert mdx.assigns_property(text) is found


# ---- review of the second round: names that a measure, a dimension and a named set share, branches of IF, nested SCOPEs

CASE = f"CASE WHEN {Q} > 5 THEN 1 ELSE 2 END"
VERSION = "[Version].[Version]"


@pytest.mark.parametrize("name, target", [
    ("Store", "[Store].[Store].&[1]"), ("Store", f"[Store].[Store].&[1], {Y}"), ("Date", Y), ("Store", "[Store].[Region].[Region].Members"),
    ("Store", "[Store].Children"), ("Date", f"Descendants({Y})"), ("Cost Amount", "[Cost Amount].Level.AllMembers"), ("Cost Amount", "[Cost Amount].Siblings"),
    ("Cost Amount", f"[Cost Amount].NextMember, {Y}"), ("Four", "[Four].Item(0)"), ("Four", "[Four].Value"), ("Four", "[Four].Lead(1)"),
    ("Four", f"{{[Four].Parent.Children}}, {Y}"), ("Cost Amount", f"{COST}.Hierarchy.DefaultMember"), ("Cost Amount", f"{COST}.Parent.FirstChild"), ("Cost Amount", f"({COST}, {Y}).Item(1)"),
    ("Cost Amount", f"{Y}.Lag({COST})"), ("Cost Amount", f"{Y}.Parent.Children.Item(Rank({Y}, {{{Y}}}, {COST}))")])
@pytest.mark.parametrize("form", ["({}) = 5;\n", "SCOPE({});\nTHIS = 5;\nEND SCOPE;\n", "SCOPE([Measures].AllMembers);\n({}) = 5;\nEND SCOPE;\n"])
def test_a_path_that_starts_like_a_measure_names_none(demo, name, target, form):
    before = "" if name in ("Four", "Cost Amount") else member(name, f"{Q} * 3")
    found, got, _ = statuses(demo, before + form.format(target))
    assert found == EVERY and got[name].annotations["MD2TAB_Status"] in ("placeholder", "review")


@pytest.mark.parametrize("target", ["[Cost Amount].NextMember", "[Cost Amount].Level.AllMembers", f"({COST}, {Y}).Item(1)"])
def test_a_step_from_a_measure_leaves_the_scope_of_another_one(demo, target):
    assert statuses(demo, f"SCOPE({Q});\n({target}) = 5;\nEND SCOPE;\n")[0] == EVERY


@pytest.mark.parametrize("name, definition, target", [
    ("Store", f"{{{COST}}}", "[Store].[Store].&[1]"), ("Store", "[Measures].Members", "[Store].[Store].&[1]"), ("Date", f"{{{COST}}}", Y),
    ("Store", f"{{{COST}}}", "[Store].[Region].&[1]"), ("Store", f"{{{COST}}}", "[Store].Children"),
    ("Region", f"{{{COST}}}", "[Retail Planning].[Region].&[1]")])
def test_a_named_set_called_like_a_dimension_is_not_the_dimension(demo, name, definition, target):
    """the last one: a dimension may be called like the cube"""
    create = f"CREATE SET CURRENTCUBE.[{name}] AS {definition};\n"
    for script in (f"({target}) = 5;\n", assign(target)):
        assert statuses(demo, create + script)[0] == EVERY


def test_the_item_of_a_named_set_is_the_set(demo):
    assert statuses(demo, f"CREATE SET CURRENTCUBE.[MS] AS {{{COST}}};\n([MS].Item(0), {Y}) = 5;\n")[0] == ONLY_COST


def test_a_member_below_a_level_called_measures_is_no_measure(demo):
    assert statuses(demo, "([Product].[Measures].[Cost Amount]) = 5;\n")[0] == EVERY
    assert statuses(demo, f"([Retail Planning].[Measures].[Cost Amount], {Y}) = 5;\n")[0] == ONLY_COST


@pytest.mark.parametrize("script, expected", [
    (f"IF 1 = 1 THEN ({COST}, {Y}) = {CASE} END IF;\n", ONLY_COST), (f"SCOPE({Y});\nIF {Q} > 1 THEN {COST} = {CASE} END IF;\nEND SCOPE;\n", ONLY_COST),
    (f"IF CASE WHEN {Q} > 1 THEN 1 ELSE 0 END = 1 THEN {COST} = 5 END IF;\n", ONLY_COST), (f"IF 1 = 1 THEN {COST} = 'a else b' END IF;\n", ONLY_COST),
    (f"IF 1 = 1 THEN ({COST}, [Store].[Store].[Someone Else]) = 5 END IF;\n", ONLY_COST),
    (f"IF 1 = 1 THEN {COST} = 5 ELSE FORMAT_STRING({FOUR}) = '0' END IF;\n", ONLY_COST),
    (f"IF 1 = 1 THEN {COST} = {CASE} ELSE {COST} = {CASE} END IF;\n", ONLY_COST), (f"IF 1 = 1 THEN {COST} = 5 ELSE {FOUR}.FORE_COLOR = 1 END IF;\n", ONLY_COST),
    (f"IF Measures.CurrentMember IS {COST} THEN ({Y}) = {CASE} END IF;\n", ONLY_COST),
    (f"IF 1 = 1 THEN {COST} = {CASE} ELSE ({Y}) = 5 END IF;\n", EVERY), (f"IF 1 = 1 THEN {COST} = 5 ELSE IF 2 = 2 THEN ({Y}) = 5 END IF END IF;\n", EVERY),
    (f"IF 1 = 1 THEN {COST} = 5 ELSEIF 2 = 2 THEN ({Y}) = 5 END IF;\n", EVERY),
    (f"IF 1 = 1 THEN FORMAT_STRING({FOUR}) = '0' ELSE ({Y}) = 6 END IF;\n", EVERY), (f"IF 1 = 1 THEN FORMAT_STRING({COST}) = '0' ELSE {FOUR} = 6 END IF;\n", ONLY_FOUR),
    (f"SCOPE({Y});\nIF 1 = 1 THEN FORMAT_STRING(THIS) = '0' ELSE THIS = 6 END IF;\nEND SCOPE;\n", EVERY),
    (f"IF 1 = 1 THEN FORMAT_STRING({COST}) = '0' ELSE BACK_COLOR({COST}) = 1 END IF;\n", UNTOUCHED)])
def test_the_branches_of_if(demo, script, expected):
    assert statuses(demo, script)[0] == expected


@pytest.mark.parametrize("text, parts", [
    ("IF a THEN b = CASE WHEN c THEN 1 ELSE 2 END END IF", ["b = CASE WHEN c THEN 1 ELSE 2 END"]), ("IF a THEN b = 1 ELSE c = 2 END IF", ["b = 1", "c = 2"]),
    ("IF a THEN b = 1 ELSE IF d THEN c = 2 ELSE e = 3 END IF END IF", ["b = 1", "c = 2", "e = 3"]), ("IF a THEN b = 1 ELSEIF d THEN c = 2 ELSE e = 3 END IF", ["b = 1", "c = 2", "e = 3"]),
    ("IF a THEN b = 1 ELSE IF d THEN c = 2 END IF", ["b = 1", "c = 2"]), ("IF [x then y] = 1 THEN [p else q] = 'end if' END  IF", ["[p else q] = 'end if'"]),
    ("[a] = CASE WHEN c THEN 1 ELSE 2 END", ["[a] = CASE WHEN c THEN 1 ELSE 2 END"]), ("IF a", ["IF a"])])
def test_branches(text, parts):
    assert mdx.branches(text) == parts


def test_a_property_first_and_a_value_second_counts_as_an_assignment_after_a_freeze():
    text = f"IF 1 = 1 THEN FORMAT_STRING({Q}) = '0' ELSE {Q} = 6 END IF;\n"
    for later in (text, f"SCOPE({Q});\n{text}END SCOPE;\n"):
        assert "FREEZE" in refused(f"FREEZE({FOUR});\n" + later)


@pytest.mark.parametrize("branch", ["([Period View].[Period View].&[1]) = 6", "THIS = 6"])
def test_a_branch_leaves_the_member_of_the_utility_dimension(branch):
    from test_freeze_outside_scope import SPEC
    script = f"SCOPE([Period View].[Period View].&[3]);\nIF 1 = 1 THEN FORMAT_STRING(THIS) = '0' ELSE {branch} END IF;\nEND SCOPE;\n"
    assert (run(member("Four", f"{Q} * 2") + script, SPEC)[0]["Four"]["dax"] is None) is ("&[1]" in branch)


@pytest.mark.parametrize("inner", [f"{{{VERSION}.&[1], {VERSION}.&[2]}}", f"{VERSION}.Members", f"{VERSION}.[Version].Members", f"{VERSION}.&[2]:{VERSION}.&[1]"])
def test_an_inner_scope_that_names_the_members_again_is_not_one_member(demo, inner):
    assert statuses(demo, f"SCOPE({VERSION}.&[2]);\nSCOPE({inner});\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\n")[0] == EVERY
    assert statuses(demo, f"SCOPE({Y});\nSCOPE({inner});\nSCOPE({VERSION}.&[2]);\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\nEND SCOPE;\n")[0][0] == "review"
    assert statuses(demo, assign(f"{VERSION}.&[2], {inner}"))[0] == EVERY


@pytest.mark.parametrize("script", [f"SCOPE({VERSION}.&[2]);\nSCOPE({Y});\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\n",
                                    f"SCOPE({VERSION}.&[2]);\nSCOPE({VERSION}.&[2], {Y});\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;\n",
                                    assign(f"{VERSION}.&[2], [Store].[Store].Members, [Store].[Region].Members")])
def test_an_inner_scope_on_another_dimension_keeps_the_formula(demo, script):
    assert statuses(demo, script)[0] == ["review"] * 4


@pytest.mark.parametrize("target, expected", [
    (f"Extract({{({COST}, {Y})}}, [Date].[Year])", EVERY), (f"Extract({{({COST}, {Y})}}, [Measures])", ONLY_COST),
    (f"Extract({{({FOUR}, {Y})}}, [Date].[Year]), {COST}", ONLY_COST), (f"StrToSet('Extract({{({COST}, {Y})}}, [Date].[Year])')", EVERY)])
def test_extract_keeps_the_hierarchies_it_names(demo, target, expected):
    assert statuses(demo, f"({target}) = 5;\n")[0] == expected


NESTED = "IF 1 = 1 THEN IF 2 = 2 THEN {} END IF END IF;\n"


@pytest.mark.parametrize("script, expected", [
    (f"SCOPE({Y});\n{NESTED.format('THIS = 5')}END SCOPE;\n", EVERY), (NESTED.format(f"({Y}) = 5"), EVERY), (NESTED.format(f"{FOUR} = 5"), ONLY_FOUR),
    (f"SCOPE({COST});\n{NESTED.format('THIS = 5')}END SCOPE;\n", ONLY_COST), (NESTED.format(f"{COST} = {CASE}"), ONLY_COST),
    (NESTED.format(NESTED.format(f"({Y}) = 5").strip(";\n")), EVERY), (NESTED.format(f"FORMAT_STRING({FOUR}) = '0'"), UNTOUCHED)])
def test_an_if_inside_an_if(demo, script, expected):
    assert statuses(demo, script)[0] == expected


@pytest.mark.parametrize("target", [f"Extract({{({FOUR}, {Y})}}, Measures)", f"Extract({{({FOUR}, {Y})}}, [Date].[Year], [Measures])", f"ASSP.Pick({{{FOUR}}})"])
def test_a_measure_beside_another_one_is_not_lost(demo, target):
    """the hierarchy of Extract() without brackets and dot; the function of an assembly is no .Item()"""
    assert statuses(demo, f"{{{target}, {COST}}} = 5;\n")[0] == [None, "review", "placeholder", "review"]
