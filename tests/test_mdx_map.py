"""Tests for md2tab/mdx_map.py (MDX -> DAX mapping).

Cases live in tests/mdx_dax_cases.json: input MDX, expected class/status/target/DAX, why the mapping is what it
is, and where the semantics differ. The model they run against is tests/fixtures/aw-ee-spec.json (the spec the
generator builds for the Adventure Works Enterprise cube).

  python tests/test_mdx_map.py            run all tests
  python tests/test_mdx_map.py --update   rewrite the expected values from the current output (review the diff!)
  python tests/test_mdx_map.py --doc      regenerate docs/mdx-dax-mapping-cases.md
"""
import copy
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "md2tab"))

import mdx  # noqa: E402
import mdx_map  # noqa: E402

CASES = os.path.join(HERE, "mdx_dax_cases.json")
SPEC = os.path.join(HERE, "fixtures", "aw-ee-spec.json")
AW_EE = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                     "AWDW2019Multidimensional-EE")
PACKT = os.path.join(ROOT, "samples", "downloads", "packt-src", "Adv - Cubes")
AW_EE_SNAPSHOT = os.path.join(HERE, "fixtures", "aw-ee-mapping-snapshot.json")
DOC = os.path.join(ROOT, "docs", "mdx-dax-mapping-cases.md")
# synthetic SCOPE demo (tools/synthetic/build_scope_demo.py): cases with "fixture": "scope-demo"
DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")
DEMO_SPEC = os.path.join(HERE, "fixtures", "scope-demo-spec.json")
DEMO_CHECKS = os.path.join(ROOT, "out", "scope-demo", "sql-checks.json")
_specs = {}


def spec_for(case, default):
    if case.get("fixture") == "scope-demo":
        if "scope-demo" not in _specs:
            _specs["scope-demo"] = load(DEMO_SPEC)
        return _specs["scope-demo"]
    return default


def demo_spec():
    """Spec of the demo cube; the utility dimension needs its members read from the data (check_sql.py)."""
    import parse_md
    import gen_tmdl
    import mdx_scope
    ir = parse_md.parse_project(DEMO)
    members = load(DEMO_CHECKS).get("utility_members", {})
    gen = gen_tmdl.Generator(ir, options={"mdx_patterns": False}).build()
    gen.utility = mdx_scope.confirmed_utility(mdx_scope.utility_dimensions(ir, gen.cube), members)
    return mdx_map.spec_from_generator(gen)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return " ".join((s or "").split())


def merge(base, patch):
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def run_case(spec, case):
    spec = merge(spec_for(case, spec), case.get("spec_patch", {}))
    mode = case["mode"]
    if mode == "member":
        st = mdx.parse_create_member(f"CREATE MEMBER CURRENTCUBE.[Measures].[Test {case['id']}] AS {case['mdx']}")
        st["text"] = case["mdx"]
        return mdx_map.map_calculated_member(spec, st)
    if mode == "calc_item":
        st = mdx.parse_create_member(f"CREATE MEMBER CURRENTCUBE.{case['member']} AS {case['mdx']}")
        st["text"] = case["mdx"]
        return mdx_map.map_calculated_member(spec, st)
    if mode == "script":
        res = [r for r in mdx_map.map_script(spec, case["mdx"]) if r["kind"] != "CALCULATE"]
        return res[case.get("pick", 0)]
    if mode == "kpi":
        return mdx_map.map_kpi(spec, case["kpi"])
    raise ValueError(mode)


def actual(r):
    return {"class": r["class"], "status": r["status"], "target": r["target"], "dax": r.get("dax"),
            "reason": r.get("reason"), "tmdl": r.get("tmdl"), "notes": r.get("notes")}


def snapshot_aw_ee():
    import parse_md
    import gen_tmdl
    ir = parse_md.parse_project(AW_EE)
    gen = gen_tmdl.Generator(ir).build()
    spec = mdx_map.spec_from_generator(gen)
    return spec, [{"object": r["object"], "class": r["class"], "status": r["status"], "target": r["target"],
                   "reason": r.get("reason")} for r in mdx_map.map_cube(spec, gen.cube)]


class MappingCases(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.spec = load(SPEC)
        cls.cases = load(CASES)

    def test_cases(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                exp = case.get("expected")
                self.assertIsNotNone(exp, "no expected value (run --update and review)")
                got = actual(run_case(self.spec, case))
                for k in ("class", "status", "target"):
                    self.assertEqual(exp[k], got[k], f"{case['id']} {k}")
                self.assertEqual(norm(exp.get("dax")), norm(got["dax"]), f"{case['id']} dax")
                if exp.get("reason"):
                    self.assertIn(norm(exp["reason"]), norm(got["reason"]), f"{case['id']} reason")

    def test_every_case_is_documented(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(case.get("why"))
                self.assertTrue(case.get("semantics"))
                self.assertTrue(case.get("sources"))

    def test_c_class_never_emits_dax(self):
        for case in self.cases:
            got = run_case(self.spec, case)
            if got["class"] == "C" and got["status"] == "manual" and got["kind"] != "KPI":
                self.assertIsNone(got.get("dax"), case["id"])


class Fingerprint(unittest.TestCase):
    def test_changes_with_the_project_not_with_its_folder(self):
        import ir_fingerprint
        ir = {"project_folder": "a", "cubes": [{"name": "C"}]}
        self.assertEqual(ir_fingerprint.of_ir(ir), ir_fingerprint.of_ir(dict(ir, project_folder="b")))
        self.assertNotEqual(ir_fingerprint.of_ir(ir), ir_fingerprint.of_ir(dict(ir, cubes=[{"name": "D"}])))

    def test_same_project_file_typed_differently_matches(self):
        import ir_fingerprint
        a = {"project_folder": "x", "project_file": "samples/E/P/P.dwproj", "cubes": []}
        b = dict(a, project_file=r"samples/E\P\P.dwproj")
        self.assertEqual(ir_fingerprint.of_ir(a), ir_fingerprint.of_ir(b))
        self.assertTrue(ir_fingerprint.matches(ir_fingerprint.of_ir(a), b))

    def test_old_fingerprint_over_a_full_path_is_accepted_through_the_previous_ir(self):
        import ir_fingerprint
        old_ir = {"project_folder": "C:/x/P", "project_file": "C:/x/P/P.dwproj", "cubes": []}
        new_ir = {"project_folder": "P", "project_file": "P.dwproj", "cubes": []}
        fp = ir_fingerprint.legacy_of_ir(old_ir)
        self.assertFalse(ir_fingerprint.matches(fp, new_ir))
        self.assertTrue(ir_fingerprint.matches(fp, new_ir, old_ir))
        other = dict(old_ir, cubes=[{"name": "D"}])
        self.assertFalse(ir_fingerprint.matches(ir_fingerprint.legacy_of_ir(other), new_ir, other))

    def test_fingerprint_written_by_older_code_is_still_accepted(self):
        import ir_fingerprint
        ir = {"project_folder": "x", "project_file": "samples/E/P/P.dwproj", "cubes": []}
        self.assertTrue(ir_fingerprint.matches(ir_fingerprint.legacy_of_ir(ir), ir))
        self.assertFalse(ir_fingerprint.matches(None, ir))
        self.assertFalse(ir_fingerprint.matches("0" * 16, ir))


class ParserTests(unittest.TestCase):
    def test_comments_and_vba(self):
        n = mdx_map.parse("VBA!Abs( -- comment\n [Measures].[X] ) /* c */ + 1")
        self.assertEqual(n.t, "bin")
        self.assertEqual(n.a[1].t, "call")
        self.assertEqual(n.a[1].a[0], "ABS")

    def test_member_function_chain(self):
        n = mdx_map.parse("[Date].[Fiscal].CurrentMember.Parent.PrevMember")
        self.assertEqual((n.t, n.a[1]), ("prop", "PREVMEMBER"))
        self.assertEqual(n.a[0].a[1], "PARENT")

    def test_empty_argument(self):
        n = mdx_map.parse("Descendants([Account].[Accounts].CurrentMember, , Self_And_After)")
        self.assertEqual(n.a[1][1].t, "empty")

    def test_case_without_else(self):
        n = mdx_map.parse("Case When 1 = 1 Then 2 End")
        self.assertIsNone(n.a[2])

    def test_unbalanced(self):
        with self.assertRaises(mdx_map.Unsupported):
            mdx_map.parse("([Measures].[X]")


class VarHoisting(unittest.TestCase):
    def test_repeated_tuple_becomes_var(self):
        spec = load(SPEC)
        dax, _ = mdx_map.translate(spec, "([Measures].[Sales Amount], [Product].[Category].&[1]) / "
                                         "([Measures].[Sales Amount], [Product].[Category].&[1])")
        self.assertTrue(dax.startswith("VAR Value1 ="))
        self.assertEqual(dax.count("CALCULATE("), 1)

    def test_tuple_inside_rankx_is_not_hoisted(self):
        spec = load(SPEC)
        r = mdx_map.map_script(spec, "CREATE DYNAMIC SET CURRENTCUBE.[S] AS TopCount("
                                     "[Product].[Product].[Product].Members, 5, "
                                     "([Measures].[Sales Amount], [Product].[Category].&[1]))")[0]
        self.assertNotIn("VAR", r["dax"])
        self.assertNotIn("\x00", r["dax"])


class SemanticRules(unittest.TestCase):
    """Property checks for rules found in review (independent of the snapshot)."""

    @classmethod
    def setUpClass(cls):
        cls.spec = load(SPEC)

    def tr(self, text, mode="measure"):
        return mdx_map.translate(self.spec, text, mode)[0]

    def refused(self, text):
        with self.assertRaises(mdx_map.Unsupported):
            self.tr(text)

    def test_tuple_inside_period_aggregate_is_not_hoisted_out(self):
        t = "([Measures].[Sales Amount], [Product].[Category].&[1])"
        dax = mdx_map.translate(dict(self.spec, time_shift="positional"),
                                f"Aggregate(YTD([Date].[Calendar].CurrentMember), {t}) + {t}")[0]
        # the tuple stays inside the period-to-date CALCULATE instead of becoming a VAR evaluated outside it
        self.assertIn("CALCULATE(CALCULATE([Sales Amount]", dax)
        dax = mdx_map.translate(self.spec,
                                f"Aggregate(YTD([Date].[Calendar].CurrentMember), {t}) + {t}")[0]
        self.assertIn("CALCULATE(CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Category]", dax)
        self.assertIn("'Product'[Category Key] = 1), DATESYTD('Date'", dax)

    def test_zero_guard_needs_every_test_on_the_denominator(self):
        dax = self.tr("IIf([Measures].[Order Quantity] = 0 OR [Measures].[Sales Amount] = 0, Null, "
                      "[Measures].[Sales Amount] / [Measures].[Order Quantity])")
        self.assertTrue(dax.startswith("IF("))
        dax = self.tr("IIf(IsEmpty([Measures].[Order Quantity]) OR [Measures].[Order Quantity] = 0, Null, "
                      "[Measures].[Sales Amount] / [Measures].[Order Quantity])")
        self.assertTrue(dax.startswith("DIVIDE("))

    def test_xor_is_valid_dax(self):
        dax = self.tr("IIf([Measures].[Sales Amount] > 0 XOR [Measures].[Order Quantity] > 0, 1, 0)")
        self.assertNotIn("XOR(", dax)
        self.assertIn("<>", dax)

    def test_function_arity_and_libraries(self):
        self.refused("Abs()")
        self.refused("IsEmpty()")
        self.refused("Log([Measures].[Sales Amount], 2)")
        self.refused("Excel!Log([Measures].[Sales Amount])")
        self.assertIn("ROUND([Sales Amount], 0)", self.tr("Round([Measures].[Sales Amount])"))

    def test_non_integer_offsets_refused(self):
        self.refused("([Date].[Calendar].CurrentMember.Lag(1.5), [Measures].[Sales Amount])")
        self.refused("([Measures].[Sales Amount], ParallelPeriod([Date].[Fiscal].[Fiscal Year], 1.5, "
                     "[Date].[Fiscal].CurrentMember))")

    def test_is_on_upper_level_member_excludes_deeper_levels(self):
        dax = self.tr("IIf([Product].[Product Categories].CurrentMember IS "
                      "[Product].[Product Categories].[Category].&[1], 1, 0)")
        self.assertIn("NOT (AtSubcategory || AtProduct)", dax)
        self.assertIn("==", dax)

    def test_level_test_excludes_all_deeper_levels(self):
        dax = self.tr("IIf([Date].[Fiscal].CurrentMember.Level.Ordinal = 1, 1, 0)")
        self.assertIn("AtMonthName", dax)  # skipped levels still count as deeper

    def test_overwrite_clears_own_and_sort_columns(self):
        dax = self.tr("([Measures].[Sales Amount], [Product].[Category].&[1])")
        for col in ("'Product'[Category]", "'Product'[Category Sort]", "'Product'[ProductKey]"):
            self.assertIn(col, dax)

    def test_ytd_needs_calendar_level(self):
        self.refused("Aggregate(YTD([Date].[Fiscal].CurrentMember), [Measures].[Sales Amount])")
        self.refused("Aggregate(YTD([Product].[Product Categories].CurrentMember), [Measures].[Sales Amount])")

    def test_row_condition_rejects_measures(self):
        r = mdx_map.map_script(self.spec, "CREATE SET CURRENTCUBE.[S] AS Exists("
                                          "[Product].[Model Name].[Model Name].Members, Filter("
                                          "[Product].[Product].[Product].Members, [Measures].[Sales Amount] > 0))")[0]
        self.assertEqual(r["class"], "C")

    def test_scope_self_reference_reads_the_previous_step(self):
        res = mdx_map.map_script(self.spec, "Scope([Measures].[Sales Amount]); This = [Measures].[Sales Amount] * 2; "
                                            "End Scope;")
        self.assertEqual((res[0]["class"], res[0]["status"]), ("B", "pattern"))
        chain = next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"]["Sales Amount"]
        self.assertEqual(chain["steps"][-1]["dax"], "[Sales Amount Base] * 2")

    def test_cell_format_next_to_a_value_assignment_is_only_a_note(self):
        res = mdx_map.map_script(self.spec, "Scope([Measures].[Freight Cost]); This = [Measures].[Sales Amount]; "
                                            "Format_String(This) = \"0\"; End Scope;")
        self.assertEqual(res[0]["class"], "B")
        self.assertTrue(any("Cell property not converted" in n for n in res[0]["notes"]))
        self.assertIn("Freight Cost", next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"])

    def test_refused_scope_on_every_measure_taints_unless_it_stays_on_its_member(self):
        import mdx_scope
        from unittest import mock
        script = ("Scope([Measures].[Sales Amount]); This = NULL; End Scope; "
                  "Scope([Date].[Calendar Year].&[2013]); This = 1; End Scope;")
        res = mdx_map.map_script(self.spec, script)
        self.assertFalse([r for r in res if r["kind"] == "SCOPE steps"])
        limit = {"text": "'T'[C] = x", "tokens": ["no such token"]}
        with mock.patch.object(mdx_scope, "off_default_member", return_value=limit), \
                mock.patch.object(mdx_scope, "named_again", return_value=False):      # the made-up limit has no member in the script
            res = mdx_map.map_script(self.spec, script)
        chain = next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"]["Sales Amount"]
        self.assertEqual(chain["limits"], ["'T'[C] = x"])
        self.assertEqual([r["class"] for r in res if r["kind"] == "SCOPE"], ["B", "C"])

    def test_off_default_member(self):
        import mdx_scope
        part, cube = mdx_scope.Part, mdx_scope.Subcube
        attr = {"table": "T", "column": "C", "is_aggregatable": False, "default_key": "1"}
        script = {"_script_members": {("g", "ytd")}}

        def off(a, kind="members", values=("2",), by="key"):
            p = part(None, a, kind, set(values), by)
            r = mdx_scope.off_default_member(script, cube(None, {p.id: p}))
            return r and r["text"]

        self.assertEqual(off(attr), "'T'[C] = 2")
        self.assertIsNone(off(attr, values=("1",)))             # the default member itself
        self.assertIsNone(off(attr, values=("1", "2")))         # a set that holds the default member
        self.assertIsNone(off(attr, values=()))                 # empty intersection of nested scopes
        self.assertIsNone(off(dict(attr, default_key=None)))    # default not known
        self.assertIsNone(off(attr, by="name"))                 # default known only as a key
        self.assertIsNone(off(dict(attr, is_aggregatable=True)))  # rolls up into its All member
        self.assertIsNone(off(dict(attr, overwrite=["Group"])))   # an attribute above it: not measured
        self.assertEqual(off(dict(attr, overwrite=["Low"], below=["Low"])), "'T'[C] = 2")
        self.assertIsNone(off(attr, kind="level", values=()))
        item = {"table": "G", "column": "I", "usage": "CalcItem"}
        self.assertEqual(off(item, values=("YTD",), by="name"), "'G'[I] = YTD")
        self.assertIsNone(off(item, values=("Current",), by="name"))   # not created by the script

    def test_off_default_member_set_with_a_member_of_the_same_dimension(self):
        import mdx_scope
        dim = {}
        calc = mdx_scope.Part(dim, {"table": "G", "column": "I", "usage": "CalcItem"}, "members", {"x"}, "name")
        real = mdx_scope.Part(dim, {"table": "T", "column": "C", "is_aggregatable": False, "default_key": "1"},
                              "members", {"1"})
        sc = mdx_scope.Subcube(None, {calc.id: calc, real.id: real})
        self.assertIsNone(mdx_scope.off_default_member({"_script_members": {("g", "x")}}, sc))

    def demo_plan(self, script):
        spec = spec_for({"fixture": "scope-demo"}, None)
        res = mdx_map.map_script(spec, "Scope([Measures].[Sales Amount]); This = 5; End Scope; " + script)
        plan = next((r["plan"] for r in res if r["kind"] == "SCOPE steps"), {"steps": {}, "groups": []})
        return plan, [r for r in res if r["kind"] == "SCOPE"]

    def test_scope_on_a_set_of_utility_members_is_refused_not_a_crash(self):
        pv = "[Period View].[Period View]"
        for name, body in {"value": "This = 1;", "format": "Format_String(This) = '0';"}.items():
            with self.subTest(name):
                plan, scopes = self.demo_plan(f"Scope({{{pv}.&[2],{pv}.&[3]}}); {body} End Scope;")
                self.assertEqual(scopes[-1]["class"], "C")
                self.assertIn("other than one member by key", scopes[-1]["reason"])
                self.assertEqual("Sales Amount" in plan["steps"], name == "format")   # a format changes no number

    def test_refused_utility_shapes_fail_the_group_and_block_the_measures(self):
        pv = "[Period View].[Period View]"
        item = f"Scope({pv}.&[2]); This = 7; End Scope;"
        plan, _ = self.demo_plan(item)
        self.assertEqual(len(plan["groups"]), 1)
        for name, head in {"set by key": f"{{{pv}.&[3],{pv}.&[4]}}",
                           "set with the default": f"{{{pv}.&[1],{pv}.&[3]}}",
                           "set by name": f"{{{pv}.[YTD],{pv}.[Var PY]}}",
                           "name and key": f"{{{pv}.&[3],{pv}.[YTD]}}",
                           "one member by name": f"{pv}.[YTD]",
                           "range": f"{pv}.&[3]:{pv}.&[4]",
                           "except": f"Except({pv}.[Period View].Members, {{{pv}.&[1]}})",
                           "children": f"{pv}.&[3].Children",
                           "leaf level": f"{pv}.[Period View].Members",
                           "hierarchy members": f"{pv}.Members",
                           "with a measure": f"[Measures].[Quantity], {pv}.[YTD]",
                           "with a measure, members": f"[Measures].[Quantity], {pv}.Members"}.items():
            with self.subTest(name):
                plan, scopes = self.demo_plan(f"{item} Scope({head}); This = 1; End Scope;")
                self.assertEqual(plan["groups"], [])
                self.assertEqual(scopes[-1]["class"], "C")
                self.assertNotIn("Quantity", plan["steps"])

    def test_member_the_script_creates_on_a_utility_dimension_keeps_the_group(self):
        pv = "[Period View].[Period View]"
        plan, _ = self.demo_plan(f"Create Member CurrentCube.{pv}.[Calc X] As 1; Scope({pv}.&[2]); This = 7; End Scope; "
                                 f"Scope({pv}.[Calc X]); This = 2; End Scope;")
        self.assertEqual(len(plan["groups"]), 1)

    def test_unread_scope_keeps_the_group_of_a_dimension_it_does_not_name(self):
        plan, scopes = self.demo_plan("Scope([Period View].[Period View].&[2]); This = 7; End Scope; "
                                      "Scope([Version].[Version].&[1]:[Version].[Version].&[2]); This = 1; End Scope;")
        self.assertEqual(scopes[-1]["class"], "C")
        self.assertEqual(len(plan["groups"]), 1)

    def demo_cube(self, script, spec=None):
        spec = spec or spec_for({"fixture": "scope-demo"}, None)
        res = mdx_map.map_cube(spec, {"mdx_script": "Scope([Measures].[Sales Amount]); This = 5; End Scope; "
                                                    "Scope([Period View].[Period View].&[2]); This = 7; End Scope; "
                                                    + script, "kpis": []})
        plan = next((r["plan"] for r in res if r["kind"] == "SCOPE steps"), {"steps": {}, "groups": []})
        return plan, res

    def assert_refused(self, script, spec=None):
        plan, res = self.demo_cube(script, spec)
        self.assertEqual(plan["groups"], [])
        self.assertEqual(plan["steps"], {})
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["class"], "C")
        return res

    def test_refused_assignment_on_the_default_utility_member_blocks_the_measures(self):
        pv = "[Period View].[Period View]"
        alter = f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = {pv}.&[3]; "
        for name, script in {
                "data member": f"Scope({pv}.&[1]); [Measures].[Sales Amount] = 1; End Scope;",
                "script default": f"{alter}Scope({pv}.&[3]); [Measures].[Sales Amount] = 1; End Scope;",
                "data member next to a script default": f"{alter}Scope({pv}.&[1]); [Measures].[Sales Amount] = 1; End Scope;",
                "default by name": f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = {pv}.[YTD]; "
                                   f"Scope({pv}.&[3]); [Measures].[Sales Amount] = 1; End Scope;"}.items():
            with self.subTest(name):
                self.assert_refused(script)

    def test_refused_assignment_on_another_utility_member_keeps_the_measures(self):
        pv = "[Period View].[Period View]"
        plan, res = self.demo_cube(f"Scope({pv}.&[3]); [Measures].[Sales Amount] = 1; End Scope;")
        self.assertEqual(plan["groups"], [])
        self.assertIn("Sales Amount", plan["steps"])
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["class"], "C")

    def test_cell_property_on_the_default_utility_member_changes_no_measure(self):
        pv = "[Period View].[Period View]"
        for body in ("Back_Color(This) = 255;", "Format_String(This) = Iif(1 = 1, '0', '1');"):
            with self.subTest(body):
                plan, _ = self.demo_cube(f"Scope({pv}.&[1]); {body} End Scope;")
                self.assertEqual(plan["groups"], [])
                self.assertIn("Sales Amount", plan["steps"])

    def test_scope_over_a_named_set_of_utility_members_fails_the_group(self):
        pv = "[Period View].[Period View]"
        members = f"{{{pv}.&[3],{pv}.&[4]}}"
        for name, script in {
                "brackets": f"Create Set CurrentCube.[Views] As {members}; Scope([Views]); This = 1; End Scope;",
                "bare": f"Create Set CurrentCube.Views As {members}; Scope(Views); This = 1; End Scope;",
                "set of a set": f"Create Set CurrentCube.[Inner] As {members}; Create Set CurrentCube.[Views] As [Inner]; "
                                "Scope([Views]); This = 1; End Scope;",
                "no THIS": f"Create Set CurrentCube.[Views] As {members}; "
                           "Scope([Views]); [Measures].[Quantity] = 1; End Scope;"}.items():
            with self.subTest(name):
                self.assert_refused(script)

    def test_unread_scope_names_a_utility_dimension_without_brackets(self):
        spec = copy.deepcopy(spec_for({"fixture": "scope-demo"}, None))
        spec["dimensions"]["Views"] = spec["dimensions"].pop("Period View")
        spec["utility"] = {"Views": dict(spec["utility"]["Period View"])}
        for a in spec["dimensions"]["Views"]["attributes"].values():
            a["utility"] = "Views"
        res = mdx_map.map_cube(spec, {"mdx_script": "Scope([Views].[Period View].&[2]); This = 7; End Scope; "
                                                    "Scope(Views.[Period View].&[3]:Views.[Period View].&[4]); "
                                                    "This = 1; End Scope;", "kpis": []})
        self.assertFalse([r for r in res if r["kind"] == "SCOPE steps" and r["plan"]["groups"]])

    def test_unread_scope_inside_one_utility_member_fails_what_it_names(self):
        pv = "[Period View].[Period View]"
        self.assert_refused(f"Scope({pv}.&[3]); Scope([Version].[Version].&[1]:[Version].[Version].&[2]); This = 1; "
                            "End Scope; End Scope;")

    def test_block_without_this_and_without_a_key_goes_to_the_plan(self):
        pv = "[Period View].[Period View]"
        for name, script in {"one member": f"Scope({pv}.[YTD]); [Measures].[Quantity] = 1; End Scope;",
                             "in the target": f"Scope([Measures].[Quantity]); {pv}.[YTD] = 1; End Scope;"}.items():
            with self.subTest(name):
                plan, res = self.demo_cube(script)
                self.assertEqual(plan["groups"], [])
                self.assertNotIn("Quantity", plan["steps"])
                self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["class"], "C")

    def test_block_that_only_reads_a_utility_dimension_stays_out_of_the_plan(self):
        spec = dict(spec_for({"fixture": "scope-demo"}, None), _set_mdx={})
        blk = {"scope": {"text": "Scope([Measures].[Quantity])"}, "children": [
            {"kind": "statement", "text": "Format_String(This) = Iif([Period View].[Period View].CurrentMember "
                                          "Is [Period View].[Period View].[YTD], '0', '1')"}]}
        self.assertFalse(mdx_map.assigns_values(spec, blk))

    def kind_spec(self):
        spec = copy.deepcopy(spec_for({"fixture": "scope-demo"}, None))
        key = spec["dimensions"]["Period View"]["attributes"]["Period View"]
        spec["dimensions"]["Period View"]["attributes"]["Kind"] = dict(
            key, name="Kind", column="Kind", key_column="Kind", usage="Regular", utility=None, default_key=None)
        spec["dimensions"]["Period View"]["attributes"]["Kind"].pop("utility")
        spec["dimensions"]["Period View"]["hierarchies"]["Kind"] = {
            "levels": [{"name": "Kind", "attribute": "Kind"}], "attribute_hierarchy": True, "attribute": "Kind"}
        return spec

    def test_reader_through_another_attribute_may_reach_the_refused_member(self):
        pv = "[Period View].[Period View]"
        _, res = self.demo_cube(f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; Create Member CurrentCube."
                                "[Measures].[R] As ([Measures].[Quantity], [Period View].[Kind].&[1]);", self.kind_spec())
        self.assertEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "blocked")

    def test_member_keys_compare_as_numbers(self):
        pv = "[Period View].[Period View]"
        reader = "Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {});"
        for a, b in (("03", "3"), ("3", "03")):
            with self.subTest(a):
                _, res = self.demo_cube(f"Scope({pv}.&[{a}]); [Measures].[Quantity] = 1; End Scope; "
                                        + reader.format(f"{pv}.&[{b}]"))
                self.assertEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "blocked")

    def test_member_with_only_a_format_lost_no_value(self):
        pv = "[Period View].[Period View]"
        _, res = self.demo_cube(f"Scope({pv}.&[5]); Format_String(This) = '0.0'; End Scope; "
                                f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; "
                                f"Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {pv}.&[5]);")
        self.assertNotEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "blocked")

    def test_named_target_is_what_a_refused_assignment_taints(self):
        pv = "[Period View].[Period View]"
        plan, res = self.demo_cube(f"Scope({pv}.&[1]); [Measures].[Quantity] = 1; End Scope; "
                                   "Create Member CurrentCube.[Measures].[R] As [Measures].[Cost Amount] * 2;")
        self.assertIn("Sales Amount", plan["steps"])
        self.assertNotEqual(next(x for x in res if x["object"].endswith("[R]"))["class"], "C")

    def test_measure_in_a_condition_is_not_the_target_of_the_assignment(self):
        day = "[Date].[Date].&[20200101]"
        for name, body in {"if": "If [Measures].[Quantity] > 0 Then This = 1 End If;",
                           "except": "Except([Measures].Members, {[Measures].[Quantity]}) = 1;",
                           "filter": "Filter([Measures].Members, [Measures].[Quantity] > 0) = 1;",
                           "comparison": "Iif([Measures].[Quantity] = 0, [Measures].[Quantity], "
                                         "[Measures].[Cost Amount]) = 1;"}.items():
            with self.subTest(name):
                plan, _ = self.demo_cube(f"Scope({day}); Scope([Measures].[Quantity]); This = 2; End Scope; {body} "
                                         "End Scope;")
                self.assertNotIn("Sales Amount", plan["steps"])

    def test_tuple_on_the_left_side_is_the_target_of_the_assignment(self):
        plan, _ = self.demo_cube("Scope([Date].[Date].&[20200101]); Scope([Measures].[Quantity]); This = 2; End Scope; "
                                 "([Measures].[Quantity], [Version].[Version].&[1]) = 1; End Scope;")
        self.assertIn("Sales Amount", plan["steps"])

    def test_default_on_a_caption_of_another_attribute_is_not_certain(self):
        pv = "[Period View].[Period View]"
        spec = self.kind_spec()
        caption = spec["utility"]["Period View"]["members"]["4"]   # the caption of another member than the SCOPE's
        self.assert_refused(f"Alter Cube CurrentCube Update Dimension [Period View].[Kind], "
                            f"Default_Member = [Period View].[Kind].[{caption}]; Scope({pv}.&[3]); This = 1; End Scope;",
                            spec)

    def test_default_caption_shared_by_two_members_counts_for_both(self):
        pv = "[Period View].[Period View]"
        spec = copy.deepcopy(spec_for({"fixture": "scope-demo"}, None))
        names = spec["utility"]["Period View"]["members"]
        ytd = next(k for k, v in names.items() if v == "YTD")
        names["7"] = "YTD"
        alter = f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = {pv}.[YTD]; "
        for key in (ytd, "7"):
            with self.subTest(key):
                self.assert_refused(f"{alter}Scope({pv}.&[{key}]); This = 1; End Scope;", spec)

    def test_key_text_of_a_digit_that_is_no_number(self):
        self.assertEqual(mdx_map.key_text("\u00b2"), "\u00b2")
        self.assertEqual(mdx_map.key_text("007"), "7")

    def test_defaults_of_other_dimensions_say_nothing_about_a_utility_member(self):
        pv = "[Period View].[Period View]"
        for name, alter in {"measures": "Alter Cube CurrentCube Update Dimension Measures, "
                                        "Default_Member = [Measures].[Quantity]; ",
                            "member": "Alter Cube CurrentCube Update Dimension [Version].[Version], "
                                      "Default_Member = [Version].[Version].&[1]; ",
                            "dynamic": "Alter Cube CurrentCube Update Dimension [Date].[Date], "
                                       "Default_Member = StrToMember('x'); "}.items():
            with self.subTest(name):
                plan, _ = self.demo_cube(f"{alter}Scope({pv}.&[3]); [Measures].[Sales Amount] = 1; End Scope;")
                self.assertEqual(plan["groups"], [])
                self.assertIn("Sales Amount", plan["steps"])
                self.assert_refused(f"{alter}Scope({pv}.&[1]); This = 1; End Scope;")

    def test_default_of_the_utility_dimension_that_cannot_be_read_blocks_this(self):
        pv = "[Period View].[Period View]"
        self.assert_refused(f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = StrToMember('x'); "
                            f"Scope({pv}.&[3]); This = 1; End Scope;")

    def test_default_by_caption_is_compared_with_the_key(self):
        pv = "[Period View].[Period View]"
        spec = spec_for({"fixture": "scope-demo"}, None)
        names = spec["utility"]["Period View"]["members"]
        ytd = next(k for k, v in names.items() if v == "YTD")
        other = next(k for k in names if k not in (ytd, "1", "2"))
        alter = f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = {pv}.[YTD]; "
        self.assert_refused(f"{alter}Scope({pv}.&[{ytd}]); This = 1; End Scope;")
        plan, _ = self.demo_cube(f"{alter}Scope({pv}.&[{other}]); This = 1; End Scope;")
        self.assertEqual(len(plan["groups"]), 1)

    def test_other_attribute_of_a_utility_dimension_is_the_utility_dimension(self):
        spec = self.kind_spec()
        for name, script in {"by key": "Scope([Period View].[Kind].&[3]); This = 1; End Scope;",
                             "by name": "Scope([Period View].[Kind].[Time]); This = 1; End Scope;",
                             "next to the key": "Scope([Period View].[Period View].&[3], [Period View].[Kind].&[1]); "
                                                "This = 1; End Scope;"}.items():
            with self.subTest(name):
                self.assert_refused(script, spec)

    def test_calculated_member_reading_refused_cells_is_blocked(self):
        pv = "[Period View].[Period View]"
        refused = f"Scope([Measures].[Quantity], {pv}.[YTD]); [Measures].[Quantity] = 1; End Scope; "
        spec = spec_for({"fixture": "scope-demo"}, None)
        spec = dict(spec, measures=dict(spec["measures"], R0={"name": "R0", "aggregate": None}))
        for name, script in {
                "the dimension": refused + f"Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {pv}.[YTD]);",
                "the chain": refused + f"Create Member CurrentCube.[Measures].[R0] As ([Measures].[Cost Amount], {pv}.[YTD]); "
                                       "Create Member CurrentCube.[Measures].[R] As [Measures].[R0] * 2;",
                "the default member": f"Scope({pv}.&[1]); [Measures].[Quantity] = 1; End Scope; "
                                      "Create Member CurrentCube.[Measures].[R] As [Measures].[Quantity] * 2;"}.items():
            with self.subTest(name):
                _, res = self.demo_cube(script, spec)
                r = next(x for x in res if x["object"].endswith("[R]"))
                self.assertEqual((r["class"], r["status"]), ("C", "blocked"))

    def test_calculated_member_away_from_a_refused_member_stays_converted(self):
        pv = "[Period View].[Period View]"
        for name, member in {"key": f"{pv}.&[3]", "caption": f"{pv}.[YTD]"}.items():
            with self.subTest(name):
                _, res = self.demo_cube(f"Scope({member}); [Measures].[Quantity] = 1; End Scope; "
                                        "Create Member CurrentCube.[Measures].[R] As [Measures].[Quantity] * 2;")
                self.assertNotEqual(next(x for x in res if x["object"].endswith("[R]"))["class"], "C")

    def test_caption_of_a_member_refuses_what_its_key_refuses(self):
        pv = "[Period View].[Period View]"
        caption = next(c for k, c in spec_for({"fixture": "scope-demo"}, None)["utility"]["Period View"]["members"].items()
                       if k == "3")
        plan, res = self.demo_cube(f"Scope({pv}.[{caption}]); This = 1; End Scope;")
        self.assertEqual(plan["groups"], [])
        self.assertIn("Sales Amount", plan["steps"])
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["refused_dims"], {"Period View": ["3"]})

    def test_format_on_a_member_by_caption_becomes_the_format_of_its_item(self):
        pv = "[Period View].[Period View]"
        members = spec_for({"fixture": "scope-demo"}, None)["utility"]["Period View"]["members"]
        plan, _ = self.demo_cube(f"Scope({pv}.[{members['3']}]); Format_String(This) = '0.0'; End Scope;")
        self.assertEqual({str(i["key"]): i["format"] for i in plan["groups"][0]["items"]}["3"], "0.0")

    def test_caption_several_members_share_says_no_one_member(self):
        pv = "[Period View].[Period View]"
        spec = spec_for({"fixture": "scope-demo"}, None)
        names = spec["utility"]["Period View"]["members"]
        spec = dict(spec, utility={"Period View": dict(spec["utility"]["Period View"],
                                                       members=dict(names, **{"4": names["3"]}))})
        plan, _ = self.demo_cube(f"Scope({pv}.[{names['3']}]); Format_String(This) = '0.0'; End Scope;", spec)
        self.assertEqual(plan["groups"], [])
        self.assertIn("Sales Amount", plan["steps"])
        plan, _ = self.demo_cube(f"Scope({pv}.[{names['3']}]); This = 1; End Scope;", spec)
        self.assertEqual((plan["groups"], plan["steps"]), ([], {}))

    def test_value_assignment_outside_scope_counts_like_a_refused_statement(self):
        pv = "[Period View].[Period View]"
        for name, (script, groups, sales) in {
                "other utility member": (f"([Measures].[Quantity], {pv}.&[3]) = 1;", 0, True),
                "default utility member": (f"([Measures].[Sales Amount], {pv}.&[1]) = 1;", 0, False),
                "no utility dimension": ("([Measures].[Sales Amount], [Version].[Version].&[2]) = 1;", 1, False),
                "another measure": ("([Measures].[Quantity], [Version].[Version].&[2]) = 1;", 1, True),
                "target not read": (f"(Tail({pv}.Members, 1).Item(0)) = 1;", 0, False),
                "cell property": (f"Format_String(([Measures].[Quantity], {pv}.&[3])) = '0';", 1, True)}.items():
            with self.subTest(name):
                plan, _ = self.demo_cube(script)
                self.assertEqual(len(plan["groups"]), groups)
                self.assertEqual("Sales Amount" in plan["steps"], sales)

    def test_conditional_cell_property_changes_no_number(self):
        for name, script in {
                "outside SCOPE": "If ([Measures].[Quantity] > 0) Then Format_String([Measures].[Quantity]) = '0' End If;",
                "comparison": "If ([Measures].[Quantity] = 0) Then Back_Color([Measures].[Quantity]) = 255 End If;",
                "no brackets": "If IsEmpty([Measures].[Quantity]) Then Format_String([Measures].[Quantity]) = '0' End If;",
                "inside SCOPE": "Scope([Measures].[Sales Amount], [Version].[Version].&[1]); "
                                "If ([Measures].[Quantity] > 0) Then Format_String(This) = '0' End If; End Scope;",
                "then in a string": "If [Measures].[Cost Amount] > 0 And [Version].[Version].CurrentMember.Name = 'Then x' "
                                    "Then Format_String([Measures].[Quantity]) = '0' End If;",
                "then in a name": "If [Measures].[Then Value] > 0 Then Format_String([Measures].[Quantity]) = '0' End If;",
                "case in the condition": "If Case When [Measures].[Quantity] > 0 Then 1 Else 0 End = 1 Then "
                                         "Format_String([Measures].[Quantity]) = '0' End If;",
                "case": "Case When [Measures].[Quantity] > 0 Then Format_String([Measures].[Quantity]) = '0' End;"}.items():
            with self.subTest(name):
                plan, res = self.demo_cube(script)
                self.assertIn("Sales Amount", plan["steps"])
                self.assertEqual(len(plan["groups"]), 1)
                self.assertEqual(res[-1].get("refused_writes", []), [])

    def test_statements_that_assign_nothing_keep_the_steps(self):
        for script in ('Call ASSP.Foo("a=b");', "Drop Set [A=B];", "If [Measures].[Quantity] = 0 Then Calculate End If;",
                       "If [Measures].[Quantity] = 0 Then Drop Set [X] End If;",
                       "If [Measures].[Quantity] = 0 Then Freeze([Measures].[Quantity]) End If;",
                       "Visible([Measures].[Quantity]) = 0;", "Caption([Measures].[Quantity]) = 'x';",
                       "Create Session Set CurrentCube.[S] As Filter({[Version].[Version].&[1]}, [Measures].[Quantity] = 1);",
                       "Create Session Member CurrentCube.[Measures].[S] As 1, Visible = 0;"):
            with self.subTest(script):
                self.assertIn("Sales Amount", self.demo_cube(script)[0]["steps"])

    def test_condition_of_an_assignment_says_where_it_lands(self):
        pv = "[Period View].[Period View]"
        reader = f"Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {pv}.&[2]);"
        for name, script in {
                "in a scope": f"Scope([Version].[Version].&[1]); If {pv}.CurrentMember Is {pv}.&[2] Then This = 1 End If; "
                              f"End Scope; {reader}",
                "on a measure": f"Scope([Measures].[Cost Amount]); If {pv}.CurrentMember Is {pv}.&[2] Then This = 1 End If; "
                                f"End Scope; {reader}",
                "outside a scope": f"If {pv}.CurrentMember Is {pv}.&[2] Then [Measures].[Quantity] = 1 End If; {reader}"}.items():
            with self.subTest(name):
                plan, res = self.demo_cube(script)
                self.assertEqual(plan["groups"], [])
                # the first one names no measure: it writes [R] itself
                self.assertEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "manual" if name == "in a scope" else "blocked")

    def test_condition_of_a_cell_property_keeps_the_group(self):
        pv = "[Period View].[Period View]"
        plan, _ = self.demo_cube(f"Scope([Measures].[Sales Amount]); If {pv}.CurrentMember Is {pv}.&[2] Then "
                                 "Back_Color(This) = 255 End If; End Scope;")
        self.assertEqual(len(plan["groups"]), 1)

    def test_cell_calculation_reaches_the_measures_of_its_subcube(self):
        for name, script in {
                "outside": "Create Cell Calculation CurrentCube.[C] For '([Measures].[Quantity])' As '1';",
                "in a scope": "Scope([Version].[Version].&[1]); "
                              "Create Cell Calculation CurrentCube.[C] For '([Measures].[Quantity])' As '1'; End Scope;"}.items():
            with self.subTest(name):
                self.assertIn("Sales Amount", self.demo_cube(script)[0]["steps"])

    def test_every_way_to_write_a_value_assignment_is_seen(self):
        pv = "[Period View].[Period View]"
        for name, script in {
                "measures without brackets": "Measures.[Sales Amount] = 1;",
                "if then": "If [Measures].[Quantity] > 0 Then [Measures].[Sales Amount] = 1 End If;",
                "if then in brackets": "If ([Measures].[Quantity] > 0) Then [Measures].[Sales Amount] = 1 End If;",
                "cell calculation": "Create Cell Calculation CurrentCube.[C] For '([Measures].[Sales Amount])' As '1';",
                "in a scope": "Scope([Version].[Version].&[1]); Measures.[Sales Amount] = 1; End Scope;",
                "if then in a scope": "Scope([Version].[Version].&[1]); If [Measures].[Quantity] > 0 Then This = 1 "
                                      "End If; End Scope;"}.items():
            with self.subTest(name):
                self.assertNotIn("Sales Amount", self.demo_cube(script)[0]["steps"])
        plan, res = self.demo_cube(f"{{ {pv}.&[2] }} = 1; Create Member CurrentCube.[Measures].[R] As "
                                   f"([Measures].[Cost Amount], {pv}.&[2]);")
        self.assertEqual(plan["groups"], [])
        self.assertEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "blocked")

    def test_two_groups_failing_through_each_other(self):
        pv, ver = "[Period View].[Period View]", "[Version].[Version]"
        spec = copy.deepcopy(self.bad_spec())
        spec["utility"]["Version"] = {"attribute": "Version", "default": "1", "scoped": ["2"], "table": "Version",
                                      "column": "Version", "members": {"1": "Actual", "2": "Budget"}}
        spec["dimensions"]["Version"]["attributes"]["Version"]["utility"] = "Version"
        store = "[Store].[Store].&"
        res = mdx_map.map_cube(spec, {"kpis": [], "mdx_script": self.BAD +
                                      f"Scope({store}[1]); Scope({pv}.&[3]); This = ([Measures].[Bad], {pv}.&[1]); End Scope; "
                                      f"Scope({ver}.&[2]); This = 1; End Scope; End Scope; "
                                      f"Scope({store}[2]); Scope({pv}.&[4]); This = 2; End Scope; "
                                      f"Scope({ver}.&[2]); This = 3; End Scope; End Scope;"})
        self.assertEqual(next((r["plan"]["groups"] for r in res if r["kind"] == "SCOPE steps"), []), [])

    def test_format_of_an_item_is_not_an_assignment_before_a_step(self):
        pv = "[Period View].[Period View]"
        for name, member in {"key": f"{pv}.&[3]", "caption": f"{pv}.[YTD]"}.items():
            with self.subTest(name):
                res = mdx_map.map_cube(spec_for({"fixture": "scope-demo"}, None), {"kpis": [], "mdx_script":
                                       f"Scope({member}); Format_String(This) = '0.0'; End Scope; "
                                       "Scope([Measures].[Quantity]); This = 3; End Scope;"})
                self.assertIn("Quantity", next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"])

    def test_scope_with_only_a_lost_cell_property_is_not_class_b(self):
        pv = "[Period View].[Period View]"
        _, res = self.demo_cube(f"Scope([Measures].[Quantity]); Format_String(This) = Iif({pv}.&[1] Is {pv}.&[1], '0', '1'); "
                                "End Scope;")
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["class"], "C")

    def test_cell_properties_next_to_a_value_assignment_keep_the_step(self):
        for body in ("Non_Empty_Behavior(This) = [Measures].[Quantity];", "Format_String([Measures].[Sales Amount]) = '0';",
                     "Back_Color(This) = 255;"):
            with self.subTest(body):
                res = mdx_map.map_cube(spec_for({"fixture": "scope-demo"}, None), {"kpis": [], "mdx_script":
                                       f"Scope([Measures].[Sales Amount]); This = 3; {body} End Scope;"})
                self.assertIn("Sales Amount", next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"])

    def test_format_of_an_item_on_one_measure_says_it_reaches_every_measure(self):
        pv = "[Period View].[Period View]"
        _, res = self.demo_cube(f"Scope([Measures].[Quantity], {pv}.&[3]); Format_String(This) = '0'; End Scope;")
        self.assertTrue(any("applies to every measure" in n for n in [r for r in res if r["kind"] == "SCOPE"][-1]["notes"]))

    def test_reader_of_a_value_assignment_outside_scope(self):
        pv = "[Period View].[Period View]"
        reader = "Create Member CurrentCube.[Measures].[R] As "
        _, res = self.demo_cube(f"([Measures].[Quantity], {pv}.&[3]) = 1; {reader}([Measures].[Quantity], {pv}.&[3]);")
        r = next(x for x in res if x["object"].endswith("[R]"))
        self.assertEqual((r["class"], r["status"]), ("C", "blocked"))
        _, res = self.demo_cube(f"([Measures].[Quantity], [Version].[Version].&[2]) = 1; {reader}[Measures].[Quantity] * 2;")
        r = next(x for x in res if x["object"].endswith("[R]"))
        self.assertNotEqual(r["class"], "C")
        self.assertTrue(any("[Quantity]" in n and "not (fully) converted" in n for n in r["notes"]))

    def test_reader_of_a_refused_scope_outside_a_utility_dimension_gets_a_note(self):
        reader = "Create Member CurrentCube.[Measures].[R] As [Measures].[Quantity] * 2;"
        for name, script in {
                "target": "Scope([Version].[Version].&[1]); [Measures].[Quantity] = 1; End Scope; ",
                "every stored measure": "Scope([Version].[Version].&[1], [Measures].Members); This = 1; End Scope; "}.items():
            with self.subTest(name):
                _, res = self.demo_cube(script + reader)
                r = next(x for x in res if x["object"].endswith("[R]"))
                self.assertNotEqual(r["class"], "C")
                self.assertTrue(any("[Quantity]" in n and "not (fully) converted" in n for n in r["notes"]))

    def test_assignment_other_than_this_in_a_scope_stops_the_steps_of_its_measure(self):
        plan, res = self.demo_cube("Scope([Version].[Version].&[1]); [Measures].[Sales Amount] = 1; End Scope;")
        self.assertNotIn("Sales Amount", plan["steps"])
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["class"], "C")

    def test_refused_scope_on_every_measure_refuses_the_calculated_measures(self):
        spec = spec_for({"fixture": "scope-demo"}, None)
        spec = dict(spec, measures=dict(spec["measures"], R0={"name": "R0", "aggregate": None}))
        _, res = self.demo_cube("Scope([Version].[Version].&[1]); This = 1; End Scope; "
                                "Create Member CurrentCube.[Measures].[R0] As 1; "
                                "Create Member CurrentCube.[Measures].[R] As [Measures].[R0] * 2;", spec)
        for name in ("[R0]", "[R]"):
            r = next(x for x in res if x["object"].endswith(name))
            self.assertEqual((r["class"], r["dax"]), ("C", None))
            self.assertIn("in a SCOPE over every measure", r["reason"])

    def bad_spec(self):
        spec = spec_for({"fixture": "scope-demo"}, None)
        return dict(spec, measures=dict(spec["measures"], Bad={"name": "Bad", "aggregate": None}))

    BAD = "Create Member CurrentCube.[Measures].[Bad] As Foo([Measures].[Cost Amount]); "

    def test_blocked_scope_on_a_utility_member_fails_the_group(self):
        pv = "[Period View].[Period View]"
        plan, res = self.demo_cube(self.BAD + f"Scope({pv}.&[3]); This = ([Measures].[Bad], {pv}.&[1]); End Scope; "
                                   f"Scope({pv}.&[4]); Format_String(This) = '0'; End Scope; "
                                   "Create Member CurrentCube.[Measures].[R2] As "
                                   f"([Measures].[Cost Amount], {pv}.&[2]); "
                                   "Create Member CurrentCube.[Measures].[R4] As "
                                   f"([Measures].[Cost Amount], {pv}.&[4]);", self.bad_spec())
        self.assertEqual(plan["groups"], [])
        self.assertIn("Sales Amount", plan["steps"])
        scopes = [r for r in res if r["kind"] == "SCOPE"]
        self.assertEqual({r["class"] for r in scopes[1:]}, {"C"})     # every item of the group, not only the blocked one
        self.assertIn("[Period View] is not converted", scopes[1]["reason"])
        self.assertEqual(next(x for x in res if x["object"].endswith("[R2]"))["status"], "blocked")
        self.assertNotEqual(next(x for x in res if x["object"].endswith("[R4]"))["class"], "C")  # only a format there

    def test_reader_of_a_stored_measure_with_a_blocked_scope_keeps_its_stored_values(self):
        res = mdx_map.map_cube(self.bad_spec(), {"kpis": [], "mdx_script": self.BAD + "Scope([Measures].[Quantity]); "
                               "This = [Measures].[Bad]; End Scope; "
                               "Create Member CurrentCube.[Measures].[R] As [Measures].[Quantity] * 2;"})
        self.assertEqual([r for r in res if r["kind"] == "SCOPE"][-1]["status"], "blocked")
        self.assertNotIn("Quantity", next((r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps"), {}))
        r = next(x for x in res if x["object"].endswith("[R]"))
        self.assertNotEqual(r["class"], "C")
        self.assertTrue(any("[Quantity]" in n and "not (fully) converted" in n for n in r["notes"]))

    def test_cell_property_in_a_scope_not_understood_changes_no_measure(self):
        pv = "[Period View].[Period View]"
        for name, script in {
                "set": f"Create Set CurrentCube.[Views] As {{{pv}.&[5],{pv}.&[6]}}; "
                       "Scope([Views]); Format_String(This) = '0.0'; End Scope;",
                "color": f"Create Set CurrentCube.[Views] As {{{pv}.&[5],{pv}.&[6]}}; "
                         "Scope([Views]); Back_Color(This) = 255; End Scope;",
                "members": f"Scope({pv}.Members, [Measures].[Quantity]); Format_String(This) = '0.0'; End Scope;",
                "target is a measure": f"Scope({pv}.Members); Format_String([Measures].[Quantity]) = '0.0'; End Scope;",
                "target on a caption": f"Scope({pv}.[YTD]); Format_String([Measures].CurrentMember) = '0.0'; End Scope;",
                "non empty behavior": f"Scope({pv}.Members, [Measures].[Quantity]); "
                                      "Non_Empty_Behavior(This) = [Measures].[Quantity]; End Scope;"}.items():
            with self.subTest(name):
                plan, _ = self.demo_cube(script)
                self.assertIn("Sales Amount", plan["steps"])

    def test_bare_dimension_name_is_not_part_of_another_identifier(self):
        self.assertTrue(mdx_map.names_identifier("period.[x].&[1]", "period"))
        self.assertTrue(mdx_map.names_identifier("[period].[x]", "period"))
        for text in ("[measures].[period sales]", "[period sales]", "[measures].[the period]", "periods.[x]"):
            with self.subTest(text):
                self.assertFalse(mdx_map.names_identifier(text, "period"))

    def test_comparison_in_a_subcube_does_not_hide_the_utility_dimension(self):
        pv = "[Period View].[Period View]"
        plan, _ = self.demo_cube(f"Scope(Filter([Product].[Category].Members, [Measures].[Quantity] = 1), {pv}.[YTD]); "
                                 "[Measures].[Cost Amount] = 1; End Scope;")
        self.assertEqual(plan["groups"], [])

    def test_reader_of_other_members_than_the_refused_one_stays_converted(self):
        pv = "[Period View].[Period View]"
        reader = "Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {});"
        for name, script, blocked in [
                ("another key", f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; " + reader.format(f"{pv}.&[1]"), False),
                ("the same key", f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; " + reader.format(f"{pv}.&[3]"), True),
                ("a caption", f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; " + reader.format(f"{pv}.[YTD]"), True),
                ("cell property", f"Scope({pv}.&[3]); Back_Color(This) = 255; End Scope; " + reader.format(f"{pv}.&[3]"), False),
                ("an item the failed group lost", f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; " + reader.format(f"{pv}.&[2]"), True),
                ("two refusals", f"Scope({pv}.&[3]); [Measures].[Quantity] = 1; End Scope; "
                                 f"Scope({pv}.&[4]); [Measures].[Quantity] = 1; End Scope; " + reader.format(f"{pv}.&[4]"), True)]:
            with self.subTest(name):
                _, res = self.demo_cube(script)
                r = next(x for x in res if x["object"].endswith("[R]"))
                self.assertEqual(r["status"] == "blocked", blocked)

    def test_this_on_the_default_utility_member_blocks_the_measures(self):
        pv = "[Period View].[Period View]"
        alter = f"Alter Cube CurrentCube Update Dimension {pv}, Default_Member = {pv}.&[3]; "
        for name, script in {"data member": f"Scope({pv}.&[1], [Measures].[Sales Amount]); This = 1; End Scope;",
                             "script default": f"{alter}Scope({pv}.&[3]); This = 1; End Scope;"}.items():
            with self.subTest(name):
                self.assert_refused(script)

    def test_unreadable_default_keeps_the_calculation_items(self):
        pv = "[Period View].[Period View]"
        plan, _ = self.demo_cube(f"Alter Cube CurrentCube Update Dimension [Date].[Date], Default_Member = "
                                 f"StrToMember('x'); Scope({pv}.&[3]); This = 1; End Scope;")
        self.assertEqual(len(plan["groups"]), 1)

    def test_reader_of_a_group_that_fails_while_built_is_blocked(self):
        pv = "[Period View].[Period View]"
        plan, res = self.demo_cube(f"Scope({pv}.&[3]); This = Generate({{1}},2); End Scope; "
                                   f"Create Member CurrentCube.[Measures].[R] As ([Measures].[Cost Amount], {pv}.&[3]);")
        self.assertEqual(plan["groups"], [])
        self.assertEqual(next(x for x in res if x["object"].endswith("[R]"))["status"], "blocked")

    def test_refused_assignment_taints_the_measure_it_targets(self):
        pv = "[Period View].[Period View]"
        res = mdx_map.map_cube(spec_for({"fixture": "scope-demo"}, None), {
            "mdx_script": f"Scope([Measures].[Quantity]); This = 2; End Scope; Scope({pv}.&[2]); This = 7; End Scope; "
                          f"Scope({pv}.&[1], [Measures].[Cost Amount]); [Measures].[Quantity] = 1; End Scope;", "kpis": []})
        plan = next((r["plan"] for r in res if r["kind"] == "SCOPE steps"), {"steps": {}})
        self.assertNotIn("Quantity", plan["steps"])

    def test_utility_part_on_two_utility_dimensions(self):
        import mdx_scope
        one = mdx_scope.Part({}, {"table": "A", "column": "K", "utility": "A"}, "members", {"2"})
        other = mdx_scope.Part({}, {"table": "B", "column": "K", "utility": "B"}, "members", {"3", "4"})
        utility = {"A": {"table": "A"}, "B": {"table": "B"}}
        for parts in ([one, other], [other, one]):
            with self.assertRaises(mdx_map.Unsupported):
                mdx_scope.utility_part(mdx_scope.Subcube(None, {p.id: p for p in parts}), utility)

    def demo_steps(self, script):
        spec = spec_for({"fixture": "scope-demo"}, None)
        res = mdx_map.map_script(spec, "Scope([Measures].[Sales Amount]); This = 5; End Scope; " + script)
        return next((r["plan"]["steps"] for r in res if r["kind"] == "SCOPE steps"), {})

    def test_refused_scope_on_a_default_member_keeps_blocking(self):
        off = "Scope([Version].[Version].&[2]); This = 1; End Scope;"
        self.assertIn("Sales Amount", self.demo_steps(off))
        for name, script in {
            "utility default by caption": "Scope([Period View].[Period View].[Current]); This = 1; End Scope;",
            "calculated member with a real member": "Create Member CurrentCube.[Version].[Version].[Calc] AS 1; "
            "Scope({[Version].[Version].[Calc],[Version].[Version].&[1]}); This = 1; End Scope;",
            "name and key in one set": "Scope({[Version].[Version].[Actual],[Version].[Version].&[2]}); This = 1; "
            "End Scope;",
            "dynamic default": "Alter Cube CurrentCube Update Dimension [Version], Default_Member = "
            "Tail([Version].[Version].Members, 1).Item(0); " + off,
            "quoted default": "Alter Cube CurrentCube Update Dimension [Version], Default_Member = "
            "'[Version].[Version].&[2]'; " + off,
            "last default wins": "Alter Cube CurrentCube Update Dimension [Version], Default_Member = "
            "[Version].[Version].&[1]; Alter Cube CurrentCube Update Dimension [Version], Default_Member = "
            "[Version].[Version].&[2]; " + off,
            "set with Members": "Scope({[Version].[Version].&[2],[Version].[Version].Members}); This = 1; End Scope;",
            "set with a level": "Scope({[Version].[Version].[Version].Members,[Version].[Version].&[2]}); This = 1; "
            "End Scope;",
            "set with Descendants": "Scope({Descendants([Version].[Version].&[1]),[Version].[Version].&[2]}); "
            "This = 1; End Scope;",
            "calculated member with Members": "Create Member CurrentCube.[Version].[Version].[Calc] AS 1; "
            "Scope({[Version].[Version].[Calc],[Version].[Version].Members}); This = 1; End Scope;",
            "calculated member is the default": "Create Member CurrentCube.[Version].[Version].[Calc] AS 1; "
            "Alter Cube CurrentCube Update Dimension [Version], Default_Member = [Version].[Version].[Calc]; "
            "Scope([Version].[Version].[Calc]); This = 1; End Scope;",
            "calculated member and a dynamic default": "Create Member CurrentCube.[Version].[Version].[Calc] AS 1; "
            "Alter Cube CurrentCube Update Dimension [Version], Default_Member = "
            "Tail([Version].[Version].AllMembers, 1).Item(0); Scope([Version].[Version].[Calc]); This = 1; End Scope;",
            "another statement in the block": "Scope([Version].[Version].&[2]); This = 1; "
            "Scope([Measures].[Quantity]); This = 2; End Scope; End Scope;",
        }.items():
            with self.subTest(name):
                self.assertNotIn("Sales Amount", self.demo_steps(script))

    def test_script_default_names_are_compared_without_case(self):
        script = ("Alter Cube CurrentCube Update Dimension [Version], Default_Member = [Version].[Version].[Actual]; "
                  "Scope([Version].[Version].[ACTUAL]); This = 1; End Scope;")
        self.assertNotIn("Sales Amount", self.demo_steps(script))

    def test_chain_that_reads_refused_cells_is_not_applied(self):
        steps = self.demo_steps("Scope([Measures].[Quantity]); This = ([Measures].[Sales Amount], "
                                "[Version].[Version].&[2]); End Scope; "
                                "Scope([Version].[Version].&[2]); This = 1; End Scope;")
        self.assertIn("Sales Amount", steps)
        self.assertNotIn("Quantity", steps)

    def test_reads_of_refused_cells_spread_to_the_readers(self):
        off = "Scope([Version].[Version].&[2]); This = 1; End Scope;"
        first = "Scope([Measures].[Cost Amount]); This = ([Measures].[Sales Amount],[Version].[Version].&[2]); End Scope; "
        for name, script in {
            "stored measure": first + "Scope([Measures].[Quantity]); This = [Measures].[Cost Amount] * 2; End Scope; ",
            "calculated measure": first + "Create Member CurrentCube.[Measures].[CM] AS [Measures].[Cost Amount] * 2; "
            "Scope([Measures].[Quantity]); This = [Measures].[CM]; End Scope; ",
        }.items():
            with self.subTest(name):
                steps = self.demo_steps(script + off)
                self.assertIn("Sales Amount", steps)
                self.assertNotIn("Cost Amount", steps)
                self.assertNotIn("Quantity", steps)

    def test_read_of_refused_cells_through_a_named_set(self):
        steps = self.demo_steps("Create Set CurrentCube.[Fc] AS {[Version].[Version].&[2]}; "
                                "Create Member CurrentCube.[Measures].[CS] AS Sum([Fc],[Measures].[Sales Amount]); "
                                "Scope([Measures].[Quantity]); This = [Measures].[CS]; End Scope; "
                                "Scope([Version].[Version].&[2]); This = 1; End Scope;")
        self.assertNotIn("Quantity", steps)

    def test_default_below_the_attribute_is_not_proof(self):
        import mdx_scope
        from unittest import mock
        attr = {"table": "T", "column": "Group", "below": ["Low"], "is_aggregatable": False, "default_key": "1"}
        ref = mock.Mock(kind="member", by="key", value="7", attr={"table": "T", "column": "Low"})
        with mock.patch.object(mdx_scope.Translator, "resolve", return_value=ref):
            self.assertEqual(mdx_scope.script_default({"_script_defaults": ["[T].[Low].&[7]"]}, attr), (False, None))

    def test_numeric_key_of_the_default_ignores_leading_zeros(self):
        import mdx_scope
        p = mdx_scope.Part(None, {"table": "T", "column": "C", "is_aggregatable": False, "default_key": "02",
                                  "key_numeric": True}, "members", {"2"})
        self.assertIsNone(mdx_scope.off_default_member({}, mdx_scope.Subcube(None, {p.id: p})))

    def test_limits_keep_the_measure_in_review_and_are_reported(self):
        import apply_mdx_map
        from types import SimpleNamespace as NS
        added = []
        m = NS(name="X", expr="1", format=None, folder=None, annotations={})
        home = NS(measures=[m], columns=[], names=NS(reserve=lambda n: None))
        gen = NS(tables={"T": home}, report=NS(add=lambda *a, **k: added.append(a)))
        chain = {"base": "X Base", "limits": ["'T'[C] = 2"],
                 "steps": [{"name": "X", "dax": "2", "index": 3, "patterns": []}]}
        apply_mdx_map.apply_scope_plan(gen, {"steps": {"X": chain}, "groups": []}, None, None, set(), {})
        self.assertEqual(m.annotations["MD2TAB_Status"], "review")
        self.assertIn("'T'[C] = 2", added[0][5])

    @unittest.skipUnless(os.path.isdir(PACKT), "Packt sample not downloaded")
    def test_packt_all_member_null_converts_next_to_date_tool_scopes(self):
        import parse_md
        import gen_tmdl
        gen = gen_tmdl.Generator(parse_md.parse_project(PACKT), cube_name="Sales", options={"mdx_patterns": False}).build()
        spec = mdx_map.spec_from_generator(gen)
        res = mdx_map.map_cube(spec, gen.cube)
        steps = next(r["plan"] for r in res if r["kind"] == "SCOPE steps")["steps"]
        self.assertIn("RatioOverParent", steps)
        self.assertNotIn("HideGrossProfit", steps)     # its own SCOPE (UserSet) is refused on the measure itself
        self.assertEqual(len(steps["RatioOverParent"]["limits"]), 4)
        dax = steps["RatioOverParent"]["steps"][-1]["dax"]
        self.assertTrue(dax.startswith("IF(NOT (") and "BLANK()" in dax and "[RatioOverParent Base]" in dax)

    def test_measure_format_fallback_is_not_selectedmeasureformatstring(self):
        r = mdx_map.map_script(self.spec, "If IsEmpty([Measures].[Sales Amount]) Then "
                                          "Format_String([Measures].[Sales Amount]) = \"0\" End If")[0]
        self.assertNotIn("SELECTEDMEASUREFORMATSTRING", r["dax"] or "")

    def test_navigation_uses_hierarchy_order(self):
        tr = mdx_map.Translator(dict(self.spec, time_shift="positional"))
        dax = tr.translate("([Date].[Fiscal].CurrentMember.PrevMember, [Measures].[Sales Amount])")
        self.assertIn("VAR Target = (", dax)
        self.assertIn("'Date'[Fiscal Month Position]", dax)
        self.assertNotIn("DATEADD", dax)
        # the month position orders by fiscal year, semester, quarter, then month (sort, key as tie-breaker)
        pos = tr.positions[("Date", "Fiscal Month Position")]
        order = ["'Date'[Fiscal Year Sort]", "'Date'[Fiscal Semester Sort]", "'Date'[Fiscal Quarter Sort]",
                 "'Date'[Month Name Sort]", "'Date'[Month Name Key]"]
        self.assertTrue(all(pos.index(a) < pos.index(b) for a, b in zip(order, order[1:])))
        self.assertIn("FILTER(ALL(", pos)  # ALL(columns): no dependency on other calculated columns

    def test_custom_member_formula_uses_current_measure_placeholder(self):
        dax = mdx_map.translate(self.spec, "[Account].[Accounts].[Account Level 04].&[50] / "
                                           "[Account].[Accounts].[Account Level 02].&[97]", "custom_member")[0]
        self.assertEqual(dax.count(mdx_map.CURRENT_MEASURE), 2)
        self.assertIn("PATHCONTAINS('Account'[Accounts Path], 50)", dax)
        self.refused("[Account].[Accounts].[Account Level 04].&[50] * 2")  # measure mode: no current measure

    def test_lag_zero_is_the_member_itself(self):
        self.assertEqual(self.tr("([Date].[Fiscal].CurrentMember.Lag(0), [Measures].[Sales Amount])"),
                         "[Sales Amount]")

    def test_parallel_period_keeps_position_per_level(self):
        dax = mdx_map.translate(dict(self.spec, time_shift="positional"), "([Measures].[Sales Amount], ParallelPeriod([Date].[Fiscal].[Fiscal Year], 1, "
                                "[Date].[Fiscal].CurrentMember))")[0]
        for v in ("VAR first3 =", "VAR kids3 =", "VAR t3 =", "VAR t4 ="):
            self.assertIn(v, dax)

    def test_lexicographic_condition(self):
        """lex() must match Python tuple comparison for every operator."""
        import itertools
        import operator
        ops = {"<": operator.lt, ">": operator.gt, "<=": operator.le}
        for width in (1, 2, 3):
            cols = [f"a{i}" for i in range(width)]
            cvs = [f"b{i}" for i in range(width)]
            for op, fn in ops.items():
                expr = mdx_map.Translator.lex(cols, cvs, op).replace("&&", " and ").replace("||", " or ") \
                    .replace("<=", "LE").replace(" = ", " == ").replace("LE", "<=")
                for a in itertools.product(range(3), repeat=width):
                    for b in itertools.product(range(3), repeat=width):
                        env = {**{f"a{i}": a[i] for i in range(width)}, **{f"b{i}": b[i] for i in range(width)}}
                        self.assertEqual(eval(expr, {}, env), fn(a, b), (op, a, b, expr))

    def test_dateadd_is_the_default(self):
        dax = mdx_map.translate(self.spec, "([Date].[Fiscal].CurrentMember.PrevMember, [Measures].[Sales Amount])")[0]
        self.assertIn("DATEADD(", dax)

    def test_names_with_brackets_are_escaped(self):
        spec = copy.deepcopy(self.spec)
        spec["measures"]["K]x"] = {"name": "K]x", "aggregate": "Sum"}
        self.assertEqual(mdx_map.translate(spec, "[Measures].[K]]x] + 1")[0], "[K]]x] + 1")


@unittest.skipUnless(os.path.isdir(AW_EE), "AW Enterprise sample not present")
class ApplyToModel(unittest.TestCase):
    """--mdx-patterns end to end: generator -> TMDL -> TOM deserialization."""

    def test_convert_with_patterns(self):
        import tempfile
        import parse_md
        import gen_tmdl
        import write_tmdl
        ir = parse_md.parse_project(AW_EE)
        gen = gen_tmdl.Generator(ir, options={"mdx_patterns": True}).build()
        self.assertEqual([g.name for g in gen.calc_groups], ["Scenario Calculations"])
        self.assertEqual([i[0] for i in gen.calc_groups[0].items], ["Budget Variance", "Budget Variance %"])
        kpis = [m.name for t in gen.tables.values() for m in t.measures if m.kpi]
        self.assertEqual(len(kpis), 12)
        cols = [c.name for c in gen.tables["Product"].columns.values() if c.dax and c.datatype == "boolean"]
        self.assertIn("Long Lead Products", cols)
        # ByAccount + unary operators: signed rollup over the Account parent-child hierarchy
        acc = gen.tables["Account"]
        self.assertIn("Accounts Unary Operator", acc.columns)
        self.assertEqual(len([c for c in acc.columns if c.startswith("Accounts Sign ")]), 7)
        fin = gen.tables["Financial Reporting"]
        amount = next(m for m in fin.measures if m.name == "Amount")
        self.assertIn("SUMX(VALUES('Account'[AccountKey])", amount.expr)
        self.assertTrue(next(m for m in fin.measures if m.name == "Amount Base").hidden)
        import cli
        order = cli.hierarchy_order_checks(gen)
        self.assertIn(("Date", "Fiscal", "Fiscal Quarter", "Month"),
                      [(x["table"], x["hierarchy"], x["parent"], x["child"]) for x in order])
        placeholders = [m.name for t in gen.tables.values() for m in t.measures
                        if m.annotations.get("MD2TAB_Status") == "placeholder"]
        self.assertEqual(placeholders, [])
        self.assertFalse([i for i in gen.report.items if i["status"] == "placeholder" and i["area"] == "mdx"])
        with tempfile.TemporaryDirectory() as d:
            write_tmdl.write(gen, d, "test")
            with open(os.path.join(d, "database.tmdl"), encoding="utf-8") as f:
                db_text = f.read()
            self.assertIn("compatibilityLevel: 1601", db_text)
            try:
                sys.path.insert(0, os.path.join(ROOT, "tools"))
                import tom
                tom.load()
            except Exception as ex:  # pythonnet / TOM libraries not available
                self.skipTest(f"TOM not available: {ex}")
            db, err = tom.validate_tmdl(d)
            self.assertIsNone(err)


@unittest.skipUnless(os.path.isdir(AW_EE), "AW Enterprise sample not present")
class V0Mode(unittest.TestCase):
    def test_no_mdx_patterns_adds_nothing(self):
        import parse_md
        import gen_tmdl
        gen = gen_tmdl.Generator(parse_md.parse_project(AW_EE), options={"mdx_patterns": False}).build()
        self.assertFalse(getattr(gen, "calc_groups", []))
        self.assertFalse([c for c in gen.tables["Account"].columns if "Unary" in c or "Sign" in c])
        self.assertTrue([m for t in gen.tables.values() for m in t.measures
                         if m.annotations.get("MD2TAB_Status") == "placeholder"])
        self.assertFalse([m for t in gen.tables.values() for m in t.measures if m.kpi])


@unittest.skipUnless(os.path.isdir(AW_EE), "AW Enterprise sample not present")
class AdventureWorksEnterprise(unittest.TestCase):
    """Whole-cube regression: every MDX script object and KPI keeps its class / status / target."""

    def test_snapshot(self):
        spec, got = snapshot_aw_ee()
        self.assertEqual(load(AW_EE_SNAPSHOT), got)

    def test_fixture_spec_is_current(self):
        spec, _ = snapshot_aw_ee()
        self.assertEqual(load(SPEC), json.loads(json.dumps(spec)))


@unittest.skipUnless(os.path.isdir(DEMO) and os.path.exists(DEMO_CHECKS), "scope demo not built (run_scope_demo.ps1)")
class ScopeDemo(unittest.TestCase):
    def test_fixture_spec_is_current(self):
        self.assertEqual(load(DEMO_SPEC), json.loads(json.dumps(demo_spec())))

    def test_whole_script_converts(self):
        with open(os.path.join(ROOT, "samples", "scope-demo", "script.mdx"), encoding="utf-8") as f:
            res = mdx_map.map_cube(load(DEMO_SPEC), {"mdx_script": f.read()})
        scopes = [r for r in res if r["kind"] == "SCOPE"]
        self.assertGreaterEqual(len(scopes), 12)
        self.assertEqual([r["object"] for r in scopes if r["class"] != "B"], [])
        # the deliberately unconvertible members are reported, and their dependants are blocked
        self.assertEqual({r["object"]: r["status"] for r in res if r["class"] == "C" and r["kind"] != "CALCULATE"},
                         {"[Measures].[Store Count]": "manual", "[Measures].[Sales per Store]": "blocked",
                          "[Measures].[Top 3 Product Sales]": "manual"})
        plan = next(r["plan"] for r in res if r["kind"] == "SCOPE steps")
        self.assertEqual(sorted(plan["steps"]), ["Cost Amount", "Gross Margin %", "Quantity", "Sales Amount",
                                                 "Sales Growth %"])
        self.assertEqual([i["name"] for i in plan["groups"][0]["items"]],
                         ["Current", "Prior Year", "YTD", "Prior Year YTD", "Var PY", "Var PY %"])


# ---------------------------------------------------------------- maintenance


def update():
    spec = load(SPEC) if os.path.exists(SPEC) else None
    if os.path.isdir(AW_EE):
        spec, snap = snapshot_aw_ee()
        os.makedirs(os.path.dirname(SPEC), exist_ok=True)
        with open(SPEC, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=1, ensure_ascii=False)
        with open(AW_EE_SNAPSHOT, "w", encoding="utf-8") as f:
            json.dump(snap, f, indent=1, ensure_ascii=False)
        spec = load(SPEC)
    if os.path.isdir(DEMO) and os.path.exists(DEMO_CHECKS):
        with open(DEMO_SPEC, "w", encoding="utf-8") as f:
            json.dump(demo_spec(), f, indent=1, ensure_ascii=False)
    cases = load(CASES)
    for case in cases:
        got = actual(run_case(spec, case))
        case["expected"] = {k: got[k] for k in ("class", "status", "target", "dax", "reason")}
    with open(CASES, "w", encoding="utf-8") as f:
        json.dump(cases, f, indent=1, ensure_ascii=False)
    print(f"updated {len(cases)} cases")


def doc():
    spec = load(SPEC)
    cases = load(CASES)
    L = ["# MDX -> DAX mapping: test cases", "",
         "Generated by `python tests/test_mdx_map.py --doc` from `tests/mdx_dax_cases.json`; the model is the "
         "Adventure Works Enterprise cube as converted by md2tab (`tests/fixtures/aw-ee-spec.json`).", "",
         "Classes: **A** deterministic and equal, **B** known pattern - verify with numbers, **C** no DAX "
         "equivalent (manual redesign; the mapper refuses and says why).", "",
         "| id | category | class | target | status |", "|---|---|---|---|---|"]
    for c in cases:
        e = c["expected"]
        L.append(f"| [{c['id']}](#{c['id'].lower()}) | {c['category']} | {e['class']} | {e['target']} | {e['status']} |")
    L.append("")
    for c in cases:
        r = run_case(spec, c)
        e = c["expected"]
        L += [f"## {c['id']}", "", f"**{c['category']}** - class {e['class']}, target: {e['target']}, "
              f"status: {e['status']}", ""]
        src = c["mdx"] if c["mode"] != "kpi" else "\n".join(f"{k.upper()}: {v}" for k, v in c["kpi"].items()
                                                              if k in ("value", "goal", "status", "trend"))
        L += ["MDX:", "```mdx", src, "```", ""]
        if r.get("tmdl") and c["mode"] in ("kpi",):
            L += ["TMDL:", "```tmdl", r["tmdl"], "```", ""]
        elif e.get("dax"):
            L += ["DAX:", "```dax", e["dax"], "```", ""]
        if e.get("reason"):
            L += [f"Refused: {e['reason']}", ""]
        L += [f"Why: {c['why']}", "", f"Semantic difference: {c['semantics']}", ""]
        if r.get("notes"):
            L += ["Mapper notes:", ""] + [f"- {n}" for n in r["notes"]] + [""]
        L += ["Sources: " + ", ".join(f"<{u}>" for u in c["sources"]), ""]
    with open(DOC, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("wrote", DOC)


if __name__ == "__main__":
    if "--update" in sys.argv:
        update()
    elif "--doc" in sys.argv:
        doc()
    else:
        unittest.main()
