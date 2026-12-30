"""A FREEZE that reaches a calculated measure indirectly (measured: docs/freeze-outside-scope.md, gp-*).

Through a named set, through [Measures].AllMembers, without naming a measure, or when the measure reads the replaced one
through a calculated member of another dimension: MD keeps the value from before the assignment, so the converted
formula would show another number. All are refused.
"""
import pytest

from test_freeze_calculated import D, DBL, HELD, Q, S, STORE, assign, build, demo, live, member, run, scope_freeze
import mdx_scope  # noqa: E402  (test_freeze_calculated puts md2tab on the path)

SEVEN = assign(Q)
NULL_STORE = assign(f"{Q}, {STORE}.&[-1]", "NULL")
MS = f"CREATE SET CURRENTCUBE.[MS] AS {{{D}}};\n"
SM_S = f"CREATE SET CURRENTCUBE.[SM] AS {{{S}}};\n"
SM_D = f"CREATE SET CURRENTCUBE.[SM] AS {{{D}}};\n"
MS2 = "CREATE SET CURRENTCUBE.[MS2] AS [MS];\n"
ALL = "[Measures].AllMembers"
X = f"CREATE MEMBER CURRENTCUBE.{STORE}.[All].[X] AS ({Q}, {STORE}.&[1]);\n"
OTHER = f"CREATE MEMBER CURRENTCUBE.[Measures].[Other] AS ({S}, {STORE}.[X]);\n"
EVERY = f"FREEZE({STORE}.[All]);\n"
STORES = f"{STORE}.[Store].Members"
TOP = f"CREATE SET CURRENTCUBE.[TopS] AS TopCount({STORES}, 2, {S});\n"


@pytest.mark.parametrize("script", [
    DBL + MS + "FREEZE([MS]);\n" + SEVEN,
    DBL + MS + f"FREEZE(([MS], {STORE}.[All]));\n" + SEVEN,
    DBL + MS + MS2 + "FREEZE([MS2]);\n" + SEVEN,
    DBL + MS + NULL_STORE + "FREEZE([MS]);\n" + SEVEN,
    DBL + MS + scope_freeze("[MS]") + SEVEN,
    DBL + MS + scope_freeze(f"[MS], {STORE}.[All]") + SEVEN,
    DBL + MS + NULL_STORE + scope_freeze("[MS]") + SEVEN,
    DBL + MS + f"SCOPE([MS]);\nSCOPE({STORE}.[All]);\nFREEZE(THIS);\nEND SCOPE;\nEND SCOPE;\n" + SEVEN,
    DBL + f"FREEZE({ALL});\n" + SEVEN,
    DBL + f"FREEZE(({ALL}, {STORE}.[All]));\n" + SEVEN,
    DBL + scope_freeze(ALL) + SEVEN,
    DBL + NULL_STORE + f"FREEZE({ALL});\n" + SEVEN,
    DBL + "FREEZE(AddCalculatedMembers([Measures].Members));\n" + SEVEN,
    DBL + NULL_STORE + EVERY + SEVEN,
    DBL + NULL_STORE + scope_freeze(f"{STORE}.[All]") + SEVEN,
    DBL + NULL_STORE + f"FREEZE(Filter({STORES}, {S} > 5));\n" + SEVEN,               # gp-filter
    DBL + NULL_STORE + TOP + "FREEZE([TopS]);\n" + SEVEN,                            # gp-topcount
    DBL + NULL_STORE + TOP + scope_freeze("[TopS]") + SEVEN,
    DBL + NULL_STORE + f"CREATE SET CURRENTCUBE.[TopS] AS 'TopCount({STORES}, 2, {S})';\nFREEZE([TopS]);\n" + SEVEN,
    DBL + NULL_STORE + f"CREATE DYNAMIC SET CURRENTCUBE.[TopS] AS 'Filter({STORES}, {S} > 5)';\nFREEZE([TopS]);\n" + SEVEN,
    DBL + NULL_STORE + "FREEZE([Performance Measures].[Kind].[All]);\n" + SEVEN,
    DBL + NULL_STORE + SM_S + f"FREEZE(Filter({STORES}, Sum([SM]) > 5));\n" + SEVEN,  # gp-cond-set
    DBL + NULL_STORE + SM_S + f"CREATE SET CURRENTCUBE.[T] AS TopCount({STORES}, 2, [SM].Item(0));\nFREEZE([T]);\n" + SEVEN,
    DBL + NULL_STORE + f"CREATE SET CURRENTCUBE.[SM] AS '{{{S}}}';\n"
    f"CREATE SET CURRENTCUBE.[T] AS 'TopCount({STORES}, 2, [SM].Item(0))';\nFREEZE([T]);\n" + SEVEN,
    DBL + NULL_STORE + f"CREATE SET CURRENTCUBE.[Same as 'x'] AS 'TopCount({STORES}, 2, {S})';\n"
    "FREEZE([Same as 'x']);\n" + SEVEN,
    DBL + NULL_STORE + f"FREEZE(IIF({S} > 5, {{{STORE}.&[1]}}, {{{STORE}.&[2]}}));\n" + SEVEN,               # gp-iif
    DBL + NULL_STORE + f"CREATE SET CURRENTCUBE.[T] AS IIF({S} > 5, {STORES}, {{{STORE}.&[1]}});\nFREEZE([T]);\n" + SEVEN,
    DBL + NULL_STORE + f"FREEZE(NonEmptyCrossJoin({STORES}, {{{S}}}, 1));\n" + SEVEN,                      # gp-necj
    DBL + NULL_STORE + f"CREATE SET CURRENTCUBE.[T] AS NonEmptyCrossJoin({STORES}, {{{S}}}, 1);\nFREEZE([T]);\n" + SEVEN,
    DBL + f"FREEZE(IIF({S} > 5, {{{D}}}, {{{S}}}));\n" + SEVEN,          # one of the results holds it
    DBL + f"FREEZE(NonEmptyCrossJoin({STORES}, {{{D}}}));\n" + SEVEN,    # no count: in the result
    DBL + NULL_STORE + 'FREEZE(StrToMember("[Store].[Store].[All]"));\n' + SEVEN,                       # gp-str-member
    DBL + NULL_STORE + 'FREEZE(StrToSet("{[Measures]." + "[Dbl]}"));\n' + SEVEN,                         # gp-str-joined
    DBL + NULL_STORE + f'FREEZE(StrToSet("Filter({STORES}, {S} > 5)"));\n' + SEVEN,     # a condition inside the string
    DBL + NULL_STORE + f'FREEZE(StrToSet("IIF({S} > 5, {{{STORE}.&[1]}}, {{{STORE}.&[2]}})"));\n' + SEVEN,
    DBL + NULL_STORE + f"FREEZE(NonEmptyCrossJoin({STORES}, {{{S}}}, (1)));\n" + SEVEN,
    DBL + MS + NULL_STORE + 'FREEZE(StrToSet("[MS]"));\n' + SEVEN,                                       # gp-str-set
    DBL + f"FREEZE(Except({ALL}, {{{D}}}));\n" + SEVEN,        # needless, the safe direction
    DBL + "FREEZE([Measures].[MeasuresLevel].AllMembers);\n" + SEVEN,
    DBL + "FREEZE([Measures].Levels(0).AllMembers);\n" + SEVEN,
    DBL + 'FREEZE(StrToSet("{[Measures].[Dbl]}"));\n' + SEVEN,
])
def test_an_indirect_freeze_refuses_the_calculated_measure(script):
    r = run(script)[0]["Dbl"]
    assert (r["class"], r["status"], r["dax"]) == ("C", "manual", None)
    assert HELD in r["reason"]


@pytest.mark.parametrize("freeze", ["FREEZE([Measures].[Other]);\n", scope_freeze("[Measures].[Other]")])
@pytest.mark.parametrize("member", [
    X,
    X.replace(f"({Q}, {STORE}.&[1])", f"({STORE}.[Y], {STORE}.&[1])") +
    f"CREATE MEMBER CURRENTCUBE.{STORE}.[All].[Y] AS ({Q}, {STORE}.&[2]);\n",
])
def test_a_source_read_through_a_member_of_another_dimension_is_followed(member, freeze):
    r = run(member + OTHER + freeze + SEVEN)[0]["Other"]
    assert (r["class"], r["status"], r["dax"]) == ("C", "manual", None)
    assert HELD in r["reason"]


@pytest.mark.parametrize("script", [
    DBL + MS + SEVEN + "FREEZE([MS]);\n",                             # assigned before the FREEZE
    DBL + MS + SEVEN + scope_freeze("[MS]"),
    DBL + SEVEN + f"FREEZE({ALL});\n",
    DBL + MS + f"FREEZE([MS]);\n" + assign(S, "0"),                   # something else is assigned
    DBL + MS + "FREEZE([Measures].[Cost Amount]);\n" + SEVEN,         # the set is not used
    DBL + "FREEZE([Measures].Members);\n" + SEVEN,                    # no calculated measure (gp-mm-whole)
    DBL + "FREEZE([Measures].Children);\n" + SEVEN,                   # nor here (gp-mc-whole)
    DBL + scope_freeze("[Measures].Members") + SEVEN,
    # the FREEZE names another measure; what only filters or builds the other dimensions does not widen it
    DBL + f'FREEZE(({S}, StrToMember("{STORE}.&[1]")));\n' + SEVEN,
    DBL + f"FREEZE((AddCalculatedMembers({STORES}), {S}));\n" + SEVEN,
    DBL + SM_D + f"FREEZE(({S}, Filter({STORES}, Sum([SM]) > 5)));\n" + SEVEN,           # gp-cond-set-dbl
    DBL + f"FREEZE(Except({{{S}, [Measures].[Cost Amount]}}, {{{D}}}));\n" + SEVEN,       # gp-except
    DBL + f"FREEZE(NonEmptyCrossJoin({{{S}}}, {STORES}, {{{D}}}, 2));\n" + SEVEN,
    DBL + f"FREEZE(IIF({D} > 5, {{{S}}}, {{[Measures].[Cost Amount]}}));\n" + SEVEN,
    DBL + 'FREEZE(StrToSet("{[Measures].[Sales Amount]}"));\n' + SEVEN,                                 # gp-str-sales
    DBL + f"CREATE SET CURRENTCUBE.[TopD] AS TopCount({STORES}, 2, {D});\nFREEZE(({S}, [TopD]));\n" + SEVEN,
])
def test_no_needless_refusal(script):
    r = run(script)[0]["Dbl"]
    assert not r.get("stale_freeze") and r["class"] != "C" and r["dax"]


@pytest.mark.parametrize("member, formula", [
    ("YTD", f"Sum(YTD([Date].[Calendar].CurrentMember), {S})"),       # a function of the same name
    ("1", f"({S}, {STORE}.&[1])"),                                    # a key of the same name
    ("Sales Amount", f"{S} * 2"),                                     # a measure of the same name
])
def test_a_name_that_only_looks_like_a_member_of_another_dimension(member, formula):
    script = (f"CREATE MEMBER CURRENTCUBE.{STORE}.[All].[{member}] AS ({Q}, {STORE}.&[1]);\n"
              f"CREATE MEMBER CURRENTCUBE.[Measures].[Other] AS {formula};\nFREEZE([Measures].[Other]);\n" + SEVEN)
    assert not run(script)[0]["Other"].get("stale_freeze")


@pytest.mark.parametrize("text, names", [
    ('"[" + [ms]', {"ms"}),                                  # the bracket in the string swallowed the name after it
    ('iif([x] = "a [", [ms], "]")', {"x", "ms"}),
    ("'[' + [ms]", {"ms"}),
    ("[o'neil] + [ms] + [d'arc]", {"o'neil", "ms", "d'arc"}),     # an apostrophe in a name opens no string
    ('[say "x"] + [ms]', {'say "x"', "ms"}),
    ('"it\'s [" + [ms]', {"ms"}),
    ('"a ""["" b" + [ms]', {"ms"}),
    ("[a]]b] + [ms]", {"a]b", "ms"}),
    ('strtoset("{[ms]}")', {"ms"}),                            # what a string names is still followed
    ("'filter([ms], \"[\" <> [x])'", {"ms", "x"}),            # a quoted definition with a string inside
])
def test_names_beside_and_inside_strings(text, names):
    sets, members = mdx_scope.mentions(text)
    bracketed = {n for n in sets if n in names or not n.isidentifier()}
    assert bracketed == names and names <= members


def test_a_bracket_in_a_string_does_not_hide_the_set_after_it():
    script = X + f"CREATE SET CURRENTCUBE.[SX] AS {{{STORE}.[X]}};\n" + member(
        "Other", f'IIF("[" = "x", 0, 1) * Sum([SX], {S})') + "FREEZE([Measures].[Other]);\n" + SEVEN
    r = run(script)[0]["Other"]
    assert (r["class"], r["dax"]) == ("C", None) and HELD in r["reason"]


def test_a_member_of_another_dimension_without_a_freeze_changes_nothing():
    members = run(X + OTHER + SEVEN)[0]
    assert not members["Other"].get("stale_freeze")


def test_a_freeze_that_holds_nothing_back_pins_no_later_calculated_measure():
    assert not run(EVERY + SEVEN + DBL)[0]["Dbl"].get("stale_freeze")     # dropped by idle_freezes


@demo
@pytest.mark.parametrize("name, script", [
    ("Dbl", DBL + MS + "FREEZE([MS]);\n" + SEVEN),
    ("Dbl", DBL + f"FREEZE({ALL});\n" + SEVEN),
    ("Other", X + OTHER + "FREEZE([Measures].[Other]);\n" + SEVEN),
])
def test_the_model_gets_a_placeholder_with_the_reason(name, script):
    gen, ms = build(script)
    assert (ms[name].expr, ms[name].annotations["MD2TAB_Status"]) == ("BLANK()", "placeholder")
    assert HELD in ms[name].annotations["MD2TAB_HandOff"]
    rows = [i for i in live(gen, f"[{name}]") if i["feature"] == "calculated measure"]
    assert [i["status"] for i in rows] == ["placeholder"] and HELD in rows[0]["detail"]
