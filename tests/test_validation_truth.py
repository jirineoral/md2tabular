"""Regression tests for a truthful conversion report and validation (foreign cube test, bugs 9 to 12).

  python tests/test_validation_truth.py
"""
import contextlib
import io
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import compare  # noqa: E402
import gen_tmdl  # noqa: E402
import mdx  # noqa: E402
import parse_md  # noqa: E402

SCRIPT = """CALCULATE;
CREATE MEMBER CURRENTCUBE.Measures.HideGrossProfit AS False, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.Measures.[Plain Calc] AS 1 + 1, VISIBLE = 1;
CREATE HIDDEN SET ExistingSalePeriods AS NonEmpty([Date].[Calendar].[Month].Members);
CREATE SET CurrentCube.[Bracketed Set] AS {[Date].[Calendar].[Month].Members};
SCOPE (Measures.HideGrossProfit);
    THIS = True;
END SCOPE;
"""


def run_plan(script, measures=("HideGrossProfit", "Plain Calc")):
    """plan_mdx_script on a minimal stand-in for the generator: only the report is of interest."""
    home = gen_tmdl.Table("Sales", "fact")
    stub = SimpleNamespace(
        cube={"mdx_script": script, "calculation_properties": [], "measure_groups": [], "default_measure": None},
        tables={"Sales": home}, measure_by_mdname={}, report=gen_tmdl.Report(), mg_table={},
        model_measure_names={m: m for m in measures})
    stub.translation_context = lambda: mdx.TranslationContext([])
    stub.add_calculated_measure = lambda *a: gen_tmdl.Generator.add_calculated_measure(stub, *a)
    gen_tmdl.Generator.plan_mdx_script(stub)
    return stub


def status_of(script, name):
    items = {i["object"]: i["status"] for i in run_plan(script, (name, "Other")).report.items
             if i["feature"] == "calculated measure"}
    return items[f"[{name}]"]


class ScopeTargets(unittest.TestCase):
    def test_targets_measure_accepts_every_bracket_form(self):
        for text in ("SCOPE ([Measures].[X])", "SCOPE (Measures.[X])", "SCOPE (Measures.X)", "scope(measures . x)"):
            self.assertTrue(mdx.targets_measure(text, "X"), text)

    def test_targets_measure_rejects_other_names(self):
        for text in ("SCOPE (Measures.XY)", "SCOPE (Measures.[XY])", "SCOPE (Dim.X)", "SCOPE (Measures.Y)", ""):
            self.assertFalse(mdx.targets_measure(text, "X"), text)

    def test_targets_measure_escaped_bracket_in_name(self):
        self.assertTrue(mdx.targets_measure("SCOPE (Measures.[A]]B])", "A]B"))

    def test_measure_overwritten_in_scope_is_not_converted(self):
        items = {i["object"]: i for i in run_plan(SCRIPT).report.items if i["feature"] == "calculated measure"}
        self.assertEqual(items["[HideGrossProfit]"]["status"], "review")
        self.assertIn("SCOPE", items["[HideGrossProfit]"]["detail"])
        self.assertEqual(items["[Plain Calc]"]["status"], "converted")

    def test_annotation_follows_the_report(self):
        stub = run_plan(SCRIPT)
        ann = {m.name: m.annotations["MD2TAB_Status"] for m in stub.tables["Sales"].measures}
        self.assertEqual(ann, {"HideGrossProfit": "review", "Plain Calc": "converted"})


class TargetShapes(unittest.TestCase):
    """Which statements make a measure `review`: cells whose value changes, not mere mentions."""
    HEAD = ("CREATE MEMBER CURRENTCUBE.Measures.X AS 1, VISIBLE = 1;\n"
            "CREATE MEMBER CURRENTCUBE.Measures.Other AS 2, VISIBLE = 1;\n")

    def review(self, body):
        return status_of(self.HEAD + body, "X") == "review"

    def test_value_assignment_shapes_are_targets(self):
        for body in ("Measures.X = 5;", "Measures.[X] = 5;", "[Measures].[X] = 5;", "[X] = 5;",
                     "SCOPE (Measures.X);\nTHIS = 5;\nEND SCOPE;", "SCOPE ([X]);\nTHIS = 5;\nEND SCOPE;",
                     "SCOPE ([Measures].[X], [Date].[Year].&[2020]);\nTHIS = 5;\nEND SCOPE;",
                     "SCOPE (Measures.X);\nSCOPE ([Date].[Year].&[2020]);\nTHIS = 5;\nEND SCOPE;\nEND SCOPE;",
                     "FREEZE (Measures.X);",
                     "CREATE CELL CALCULATION CURRENTCUBE.[c] FOR '({[Measures].[X]})' AS 5;",
                     'CREATE CELL CALCULATION CURRENTCUBE.[c] FOR "({Measures.X})" AS 5;'):
            self.assertTrue(self.review(body), body)

    def test_unbounded_measure_sets_name_no_single_measure(self):
        for body in ("SCOPE (Measures.Members);\nTHIS = 5;\nEND SCOPE;",
                     "SCOPE ([Measures].AllMembers);\nTHIS = 5;\nEND SCOPE;",
                     'SCOPE (MeasureGroupMeasures("Internet Sales"));\nTHIS = 5;\nEND SCOPE;'):
            self.assertFalse(self.review(body), body)

    def test_unbounded_measure_sets_give_a_warning_item(self):
        script = self.HEAD + "SCOPE (Measures.Members);\nTHIS = 5;\nEND SCOPE;"
        items = [i for i in run_plan(script, ("X", "Other")).report.items if i["object"] == "SCOPE over all measures"]
        self.assertEqual([i["status"] for i in items], ["review"])
        plain = run_plan(self.HEAD + "Measures.X = 5;", ("X", "Other")).report.items
        self.assertFalse([i for i in plain if i["object"] == "SCOPE over all measures"])

    def test_measure_group_measures_names_only_stored_measures_of_that_group(self):
        text = mdx.value_target_text(mdx.parse_script(
            'SCOPE (MeasureGroupMeasures("Internet Sales"), [Date].[Year].&[2013]);\nTHIS = 0;\nEND SCOPE;'))
        groups = {"internet sales": {"A", "B"}, "reseller sales": {"C"}}
        self.assertTrue(mdx.targets_measure(text, "A", groups))
        self.assertTrue(mdx.targets_measure(text, "B", groups))
        self.assertFalse(mdx.targets_measure(text, "C", groups))
        self.assertFalse(mdx.targets_measure(text, "A"))
        self.assertFalse(mdx.targets_measure(text, "Calc", groups))

    def test_set_on_the_left_of_an_assignment_is_a_target(self):
        for body in ("({[Measures].[X], [Measures].[Other]}, [Date].[Year].&[2020]) = 5;",
                     "( { [Measures].[X] } ) = 5;", "{[Measures].[X]} = 5;",
                     "SCOPE (Measures.X);\n({[Date].[Year].&[2020]}) = 5;\nEND SCOPE;"):
            self.assertTrue(self.review(body), body)

    def test_assignment_shapes_in_a_scope_body_change_the_value(self):
        for stmt in ("([Date].[Year].&[2020]) = 5;", "[Date].[Year].&[2020] = 5;",
                     "(THIS, [Date].[Year].&[2020]) = 5;", "(THIS) = 5;",
                     "IF [Date].CurrentMember.Level.Ordinal > 0 THEN THIS = 5 END IF;"):
            self.assertTrue(self.review(f"SCOPE (Measures.X);\n{stmt}\nEND SCOPE;"), stmt)

    def test_if_condition_only_reads(self):
        self.assertFalse(self.review("IF Measures.X > 0 THEN Measures.Other = 1 END IF;"))
        self.assertTrue(self.review("IF Measures.Other > 0 THEN Measures.X = 1 END IF;"))
        self.assertFalse(self.review('IF IsEmpty(Measures.X) THEN Format_String(Measures.Other) = "0" END IF;'))
        self.assertFalse(self.review('SCOPE (Measures.X);\nIF IsEmpty(Measures.X) THEN FORMAT_STRING(THIS) = "0" END IF;'
                                     '\nEND SCOPE;'))

    def test_reading_a_measure_is_not_targeting_it(self):
        for body in ("SCOPE (Measures.Other);\nTHIS = Measures.X * 2;\nEND SCOPE;",
                     "Measures.Other = Measures.X + 1;",
                     "SCOPE ([Date].[Year].&[2020]);\nTHIS = [Measures].[X];\nEND SCOPE;",
                     "SCOPE ([Dim].[X].[All]);\nTHIS = 5;\nEND SCOPE;"):
            self.assertFalse(self.review(body), body)

    def test_scope_with_only_property_assignments_does_not_change_values(self):
        self.assertFalse(self.review('SCOPE (Measures.X);\nFORMAT_STRING(THIS) = "0.00";\nEND SCOPE;'))
        self.assertFalse(self.review('SCOPE (Measures.X);\nLANGUAGE(THIS) = 1033;\nEND SCOPE;'))

    def test_scope_with_property_and_value_assignment_changes_values(self):
        self.assertTrue(self.review('SCOPE (Measures.X);\nFORMAT_STRING(THIS) = "0";\nTHIS = 1;\nEND SCOPE;'))

    def test_value_target_text_has_no_right_sides(self):
        st = mdx.parse_script("SCOPE (Measures.Y);\nTHIS = Measures.X * 2;\nEND SCOPE;")
        text = mdx.value_target_text(st)
        self.assertIn("Measures.Y", text)
        self.assertNotIn("Measures.X", text)


class ReportNames(unittest.TestCase):
    def test_named_sets_have_names(self):
        names = [i["object"] for i in run_plan(SCRIPT).report.items if i["feature"] == "named set"]
        self.assertEqual(names, ["ExistingSalePeriods", "Bracketed Set"])

    def test_no_object_is_called_question_mark(self):
        self.assertNotIn("?", [i["object"] for i in run_plan(SCRIPT).report.items])

    def test_statements_say_what_they_are(self):
        objs = [i["object"] for i in run_plan(SCRIPT).report.items if i["feature"] in ("SCOPE", "ASSIGNMENT")]
        self.assertEqual(len(objs), 2)
        self.assertTrue(objs[0].startswith("statement #5 (SCOPE (Measures.HideGrossProfit))"), objs)
        self.assertTrue(objs[1].startswith("statement #6 (THIS = True"), objs)

    def test_statement_label_is_cut(self):
        label = mdx.statement_label({"index": 3, "text": "SCOPE (" + "x" * 200 + ")"})
        self.assertLess(len(label), 90)
        self.assertTrue(label.startswith("statement #3 (SCOPE (xxx"))


class SettleGaps(unittest.TestCase):
    @staticmethod
    def fail(measure, attr=None, meas=None, attribute="A"):
        return {"measure": measure, "attribute": attribute, "status": "fail", "reason": None,
                "_attr_reason": attr, "_meas_reason": meas}

    def test_attribute_excuse_stands_when_measure_is_clean_elsewhere(self):
        rs = [self.fail("M", attr="discretization"), {"measure": "M", "status": "pass"}]
        compare.settle_gaps(rs)
        self.assertEqual((rs[0]["status"], rs[0]["reason"]), ("known-gap", "discretization"))

    def test_attribute_excuse_does_not_hide_a_measure_that_fails_on_a_clean_attribute(self):
        rs = [self.fail("M", attr="discretization"), self.fail("M", attribute="B")]
        compare.settle_gaps(rs)
        self.assertEqual([r["status"] for r in rs], ["fail", "fail"])
        self.assertIn("not excused", rs[0]["reason"])

    def test_clean_failures_of_other_measures_do_not_matter(self):
        rs = [self.fail("M", attr="discretization"), self.fail("N")]
        compare.settle_gaps(rs)
        self.assertEqual([r["status"] for r in rs], ["known-gap", "fail"])

    def test_measure_excuse_names_the_measure_gap(self):
        why = "targeted by SCOPE/assignment"
        rs = [self.fail("M", attr="x", meas=why), self.fail("M", attribute="B", meas=why)]
        compare.settle_gaps(rs)
        self.assertEqual([(r["status"], r["reason"]) for r in rs], [("known-gap", why)] * 2)

    def test_private_fields_are_removed(self):
        rs = [self.fail("M")]
        compare.settle_gaps(rs)
        self.assertFalse([k for k in rs[0] if k.startswith("_")])

    def test_other_statuses_are_untouched(self):
        rs = [{"measure": "M", "status": "grain", "reason": None}]
        compare.settle_gaps(rs)
        self.assertEqual(rs[0]["status"], "grain")


class RealMappingLayer(unittest.TestCase):
    """Through the real generator and the real mapping layer (apply_mdx_map): the default `--mdx-patterns` path."""
    AW = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                      "AWDW2019Multidimensional-EE")
    EXTRA = """
CREATE MEMBER CURRENTCUBE.[Measures].[T Base] AS [Measures].[Internet Sales Amount] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[T Dep] AS [Measures].[T Base] + 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[T Dep2] AS [Measures].[T Dep] + 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[T Reader] AS [Measures].[Internet Sales Amount] + 1, VISIBLE = 1;
SCOPE ([Measures].[T Base]);
    THIS = [Measures].[T Reader] * 3;
END SCOPE;
"""

    @classmethod
    def setUpClass(cls):
        import copy
        import parse_md
        if not os.path.isdir(cls.AW):
            raise unittest.SkipTest("Adventure Works sample project not available")
        ir = copy.deepcopy(parse_md.parse_project(cls.AW))
        ir["cubes"][0]["mdx_script"] = (ir["cubes"][0].get("mdx_script") or "") + "\n" + cls.EXTRA
        cls.gen = gen_tmdl.Generator(ir, options={"mdx_patterns": True}).build()

    def ann(self, name):
        for t in self.gen.tables.values():
            for m in t.measures:
                if m.name == name:
                    return m.annotations.get("MD2TAB_Status")
        self.fail(f"measure {name} missing")

    def report_status(self, name):
        return [i["status"] for i in self.gen.report.items if i["object"] == f"[{name}]"
                and i["feature"] in ("calculated measure", "calculated member")]

    def test_mapping_layer_ran(self):
        self.assertTrue(any(i["feature"] == "calculated member" for i in self.gen.report.items)
                        or any(m.annotations.get("MD2TAB_Status") == "pattern"
                               for t in self.gen.tables.values() for m in t.measures))

    def test_scope_target_stays_review_after_mapping(self):
        self.assertEqual(self.ann("T Base"), "review")
        self.assertIn("review", self.report_status("T Base"))
        self.assertNotIn("pattern", self.report_status("T Base"))
        self.assertNotIn("converted", self.report_status("T Base"))

    def test_reader_of_the_scope_is_not_a_target(self):
        self.assertNotEqual(self.ann("T Reader"), "review")

    def test_dependents_inherit_review_along_the_chain(self):
        self.assertEqual(self.ann("T Dep"), "review")
        self.assertEqual(self.ann("T Dep2"), "review")
        deps = [i for i in self.gen.report.items if i["feature"] == "dependency" and i["status"] == "review"]
        self.assertTrue({"[T Dep]", "[T Dep2]"} <= {i["object"] for i in deps})

    def test_pattern_rows_are_visible_in_the_markdown_report(self):
        import shutil
        import tempfile
        import cli
        out = tempfile.mkdtemp()
        try:
            cli.write_report(self.gen, out, "OK", {})
            md = open(os.path.join(out, "conversion-report.md"), encoding="utf-8").read()
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertIn("## pattern (", md)
        self.assertIn("## review (", md)


class AppliedScope(unittest.TestCase):
    def test_applied_scope_is_not_an_excuse(self):
        text = "(Measures.Applied)\n(Measures.Open)"
        got = compare.scope_excuses(text, {"Applied", "Open", "Untouched"}, {}, {"Applied"})
        self.assertEqual(set(got), {"Open"})
        self.assertIn("not converted", got["Open"])

    def test_measure_group_measures_excuses_stored_measures_only(self):
        text = '(MeasureGroupMeasures("G"))'
        got = compare.scope_excuses(text, {"S1", "S2", "Calc"}, {"g": {"S1", "S2"}}, {"S2"})
        self.assertEqual(set(got), {"S1"})

    def test_unbounded_set_excuses_nothing(self):
        self.assertEqual(compare.scope_excuses("(Measures.Members)", {"A", "B"}, {"g": {"A"}}, set()), {})

    def test_review_dependency_text_tells_applied_from_not_applied(self):
        def run(applied):
            t = gen_tmdl.Table("Sales", "fact")
            base = gen_tmdl.Measure("Base", "1")
            base.annotations["MD2TAB_Status"] = "review"
            dep = gen_tmdl.Measure("Dep", "[Base] + 1")
            dep.annotations["MD2TAB_Status"] = "converted"
            t.measures += [base, dep]
            rep = gen_tmdl.Report()
            if applied:
                rep.add("mdx", "[Base]", "SCOPE assignments", "B", "review", "applied")
            gen = SimpleNamespace(tables={"Sales": t}, report=rep)
            gen_tmdl.propagate_review(gen)
            return [i["detail"] for i in rep.items if i["feature"] == "dependency"][0]
        self.assertIn("reproduced as measure steps", run(True))
        self.assertNotIn("not reproduced", run(True))
        self.assertIn("not reproduced", run(False))


class UnverifiedScope(unittest.TestCase):
    def test_scope_excuse_is_unverified_not_known_gap(self):
        rs = [{"measure": "M", "status": "fail", "reason": None, "_attr_reason": "discretization",
               "_meas_reason": None, "_scope_reason": "targeted by SCOPE/assignment (not converted)"}]
        compare.settle_gaps(rs)
        self.assertEqual(rs[0]["status"], "unverified")
        self.assertIn("SCOPE", rs[0]["reason"])

    def test_other_measures_keep_their_excuses(self):
        rs = [{"measure": "M", "status": "fail", "reason": None, "_attr_reason": "discretization",
               "_meas_reason": None, "_scope_reason": None}]
        compare.settle_gaps(rs)
        self.assertEqual(rs[0]["status"], "known-gap")


class ScopeBoundToValue(unittest.TestCase):
    SCRIPT = """SCOPE (Measures.Flag);
    SCOPE (UserSet);
        THIS = (Measures.[Users] = 0);
    END SCOPE;
    SCOPE (Reseller.Reseller.[All]);
        THIS = True;
    END SCOPE;
END SCOPE;"""

    def const(self, script=None, name="Flag", groups=None):
        return mdx.constant_assignment(mdx.parse_script(script or self.SCRIPT), name, groups)

    def test_last_constant_under_all_member(self):
        self.assertEqual(self.const(), {"values": (1.0, -1.0), "all_dims": {"reseller"}})

    def test_no_restriction_and_literals(self):
        self.assertEqual(self.const("SCOPE (Measures.Flag); THIS = 5; END SCOPE;"), {"values": (5.0,), "all_dims": set()})
        self.assertEqual(self.const("SCOPE (Measures.Flag); THIS = NULL; END SCOPE;")["values"], (None,))

    def test_stored_measure_through_group(self):
        got = self.const("SCOPE (MeasureGroupMeasures(\"Sales\")); THIS = 0; END SCOPE;", "Amt", {"sales": {"Amt"}})
        self.assertEqual(got["values"], (0.0,))

    def test_not_readable_gives_nothing(self):
        for script in ("SCOPE (Measures.Flag); THIS = [Measures].[X] * 2; END SCOPE;",
                       "SCOPE (Measures.Flag, [Date].[Year].&[2004]); THIS = 1; END SCOPE;",
                       "SCOPE (Measures.Flag); IF 1 = 1 THEN THIS = 1 END IF; END SCOPE;",
                       "SCOPE (Measures.Other); THIS = 1; END SCOPE;",
                       "SCOPE ((Measures.Flag, [Date].[Year].&[2004])); THIS = 1; END SCOPE;",
                       "SCOPE ({Measures.Flag} * {[Date].[Year].&[2004]}); THIS = 1; END SCOPE;",
                       "SCOPE (CrossJoin({Measures.Flag}, [Date].[Year].[Year].Members)); THIS = 1; END SCOPE;",
                       "SCOPE (Filter([Product].[Product].[Product].Members, Measures.Flag > 0)); THIS = 1; END SCOPE;"):
            self.assertIsNone(self.const(script), script)

    def test_later_statement_cancels_the_constant(self):
        for later in ("SCOPE (Measures.Flag, [Date].[Year].&[2004]); THIS = 2 + 2; END SCOPE;",
                      "SCOPE ([Tool].[Calc].[YTD]); THIS = 7; END SCOPE;",
                      "FREEZE (Measures.Flag);",
                      "SCOPE (Measures.Members); THIS = 7; END SCOPE;",
                      "SCOPE ([Date].[Year].&[2004], Measures.AllMembers); THIS = 7; END SCOPE;",
                      "SCOPE (Filter([Date].[Year].Members, Measures.Other > 0)); THIS = 7; END SCOPE;",
                      "([Date].[Year].&[2004]) = 7;",
                      "THIS = 7;",
                      "(THIS, [Date].[Year].&[2004]) = 7;",
                      "CALCULATE;",
                      "SCOPE (Measures.Other); SCOPE (Measures.Members); THIS = 7; END SCOPE; END SCOPE;",
                      "SCOPE (Measures.Other); (Measures.Members) = 7; END SCOPE;",
                      "SCOPE (Measures.DefaultMember); THIS = 7; END SCOPE;",
                      "IF 1 = 1 THEN Measures.Other = 1 ELSE [Date].[Y].&[1] = 2 END IF;"):
            self.assertIsNone(self.const(self.SCRIPT + "\n" + later), later)

    def test_scope_on_other_measure_does_not_cancel(self):
        self.assertIsNotNone(self.const(self.SCRIPT + "\nSCOPE (Measures.Other); THIS = 7; END SCOPE;"))

    def test_check(self):
        c = {"values": (1.0, -1.0), "all_dims": {"reseller"}}
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", 1.0, 0.0), ("b", -1.0, 0.0)]), "explained")
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", 1.0, 0.0), ("b", 3.0, 0.0)]), "contradicted")
        self.assertIsNone(compare.scope_value_check(c, "Reseller", [("a", 1.0, 0.0)]))
        self.assertIsNone(compare.scope_value_check(None, "Date", [("a", 1.0, 0.0)]))

    def test_members_sharing_a_caption_are_summed(self):
        c = {"values": (1.0, -1.0), "all_dims": set()}
        self.assertEqual(compare.scope_value_check(c, "Promo", [("x", 2.0, 0.0)], {"x": 2}), "explained")
        self.assertEqual(compare.scope_value_check(c, "Promo", [("x", 2.0, 0.0)], {"x": 3}), "contradicted")
        self.assertEqual(compare.scope_value_check(c, "Promo", [("x", 2.0, 0.0)]), "contradicted")

    def test_assigned_zero_is_not_an_empty_cell(self):
        c = {"values": (0.0,), "all_dims": set()}
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", 0.0, 5.0)]), "explained")
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", None, 5.0)]), "contradicted")

    def pins(self, attr_default=None, script=""):
        cube = {"mdx_script": script, "dimensions": [{"id": "c1", "name": "Transaction Date", "dimension_id": "Date"}]}
        ir = {"dimensions": {"Date": {"attributes": [{"default_member": attr_default}]}}}
        return cube, ir

    def test_pin_by_id_resolves_to_the_cube_dimension(self):
        got = compare.resolve_pins({"values": (1.0,), "all_dims": {"date"}}, *self.pins())
        self.assertEqual(got["all_dims"], {"transaction date"})
        self.assertIsNone(compare.scope_value_check(got, "Transaction Date", [("a", 1.0, 0.0)]))

    def test_pin_is_void_with_a_default_member_or_unknown_dimension(self):
        c = {"values": (1.0,), "all_dims": {"date"}}
        self.assertIsNone(compare.resolve_pins(c, *self.pins("[Date].[Year].&[2004]")))
        moved = "ALTER CUBE CURRENTCUBE UPDATE DIMENSION [Transaction Date].[Year], Default_Member = [X]"
        self.assertIsNone(compare.resolve_pins(c, *self.pins(script=moved)))
        self.assertIsNone(compare.resolve_pins({"values": (1.0,), "all_dims": {"nope"}}, *self.pins()))
        for dim_ref in ("[Date]", "[c1]"):
            moved = f"ALTER CUBE CURRENTCUBE UPDATE DIMENSION {dim_ref}.[Year], Default_Member = [X]"
            self.assertIsNone(compare.resolve_pins(c, *self.pins(script=moved)), dim_ref)

    def test_pin_is_void_with_a_non_aggregatable_attribute(self):
        cube, ir = self.pins()
        ir["dimensions"]["Date"]["attributes"][0]["is_aggregatable"] = False
        self.assertIsNone(compare.resolve_pins({"values": (1.0,), "all_dims": {"date"}}, cube, ir))

    def test_null_is_not_a_number(self):
        c = {"values": (None,), "all_dims": set()}
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", None, 5.0)]), "explained")
        self.assertEqual(compare.scope_value_check(c, "Date", [("a", 0.0, 5.0)]), "contradicted")

    def settle(self, check):
        rs = [{"measure": "M", "status": "fail", "reason": None, "_attr_reason": None, "_meas_reason": None,
               "_scope_reason": "targeted by SCOPE/assignment (not converted)", "_scope_check": check}]
        compare.settle_gaps(rs)
        return rs[0]

    def test_settle(self):
        self.assertEqual(self.settle("explained")["status"], "known-gap")
        self.assertEqual(self.settle("contradicted")["status"], "fail")
        self.assertIn("not excused", self.settle("contradicted")["reason"])
        self.assertEqual(self.settle(None)["status"], "unverified")
        self.assertNotIn("_scope_check", self.settle(None))


class StoredMeasureDoubt(unittest.TestCase):
    AW_EE = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                         "AWDW2019Multidimensional-EE")
    def test_scope_on_stored_measure_reaches_its_readers(self):
        def edit(ir):
            cube = ir["cubes"][0]
            stored = cube["measure_groups"][0]["measures"][0]["name"]
            cube["mdx_script"] = (f"CALCULATE;\nCREATE MEMBER CURRENTCUBE.[Measures].[Reader] AS [Measures].[{stored}] + 1;\n"
                                  f"SCOPE ([Measures].[{stored}], [Date].[Calendar Year].[Calendar Year].MEMBERS);\n"
                                  f"THIS = [Measures].[{stored}] * 2;\nEND SCOPE;")
            edit.stored = stored
        ir = parse_md.parse_project(self.AW_EE)
        edit(ir)
        gen = gen_tmdl.Generator(ir).build()
        ms = {m.name: m for t in gen.tables.values() for m in t.measures}
        self.assertEqual(ms[edit.stored].annotations["MD2TAB_Status"], "review")
        self.assertEqual(ms["Reader"].annotations["MD2TAB_Status"], "review")


    def test_scope_on_by_account_measure_stays_review(self):
        gen = gen_tmdl.Generator(parse_md.parse_project(self.AW_EE)).build()
        ms = {m.name: m for t in gen.tables.values() for m in t.measures}
        self.assertEqual(ms["Amount"].annotations["MD2TAB_Status"], "review")
        self.assertEqual(ms["Net Income"].annotations["MD2TAB_Status"], "review")


class RoleSets(unittest.TestCase):
    def setUp(self):
        t = gen_tmdl.Table("Geo", "dim")
        t.columns["Country"] = SimpleNamespace(datatype="string")
        self.t = t
        self.dim = {"id": "d"}
        self.att = {"id": "a", "name": "Country"}
        self.gen = SimpleNamespace(dim_attr_cols={"d": {"a": "Country"}}, dim_attr_keycols={"d": {"a": "Country"}})

    def to_dax(self, allowed, denied):
        return gen_tmdl.Generator.set_to_dax(self.gen, self.t, self.dim, self.att, allowed, denied)

    def test_denied_set_survives_next_to_allowed_set(self):
        got = self.to_dax("{[Geo].[Country].[CZ], [Geo].[Country].[SK]}", "{[Geo].[Country].[SK]}")
        self.assertEqual(got, "('Geo'[Country] IN {\"CZ\", \"SK\"}) && (NOT ('Geo'[Country] IN {\"SK\"}))")

    def test_untranslatable_denied_set_gives_no_partial_rule(self):
        self.assertIsNone(self.to_dax("{[Geo].[Country].[CZ]}", "Filter([Geo].[Country].Members, 1)"))

    def test_member_of_another_attribute_or_all_is_not_translated(self):
        self.assertIsNone(self.to_dax(None, "{[Geo].[City].[Brno]}"))
        self.assertIsNone(self.to_dax(None, "{[Geo].[Country].[All]}"))
        self.assertIsNone(self.to_dax(None, "{[Geo].[Country].[All Geographies]}"))
        self.dim["all_member_name"] = "Everything"
        self.assertIsNone(self.to_dax("{[Geo].[Country].[Everything]}", None))

    def test_all_member_name_is_read_from_the_dimension(self):
        ir = parse_md.parse_project(StoredMeasureDoubt.AW_EE)
        names = {d["name"]: d["all_member_name"] for d in ir["dimensions"].values()}
        self.assertEqual(names["Geography"], "All Geographies")

    def test_single_sets_unchanged(self):
        self.assertEqual(self.to_dax("{[Geo].[Country].[CZ]}", None), "'Geo'[Country] IN {\"CZ\"}")
        self.assertEqual(self.to_dax(None, "{[Geo].[Country].[CZ]}"), "NOT ('Geo'[Country] IN {\"CZ\"})")


class ManyToManyWired(unittest.TestCase):
    ITEMS = [{"feature": "many-to-many", "status": "converted", "object": "Sales x Sales Reason via Sales Reason Bridge"},
             {"feature": "many-to-many", "status": "manual", "object": "Sales x Currency via Rates"}]

    def test_wired_needs_converted_status_group_and_dimension(self):
        self.assertTrue(compare.m2m_wired(self.ITEMS, "Sales", "Sales Reason"))
        self.assertFalse(compare.m2m_wired(self.ITEMS, "Sales", "Currency"))
        self.assertFalse(compare.m2m_wired(self.ITEMS, "Other", "Sales Reason"))
        self.assertFalse(compare.m2m_wired(self.ITEMS, "Sales", "Sales"))

    def test_dimension_name_prefix_is_not_enough(self):
        items = [{"feature": "many-to-many", "status": "converted", "object": "Sales x Sales Reason Extra via B"}]
        self.assertFalse(compare.m2m_wired(items, "Sales", "Sales Reason"))


class CompareCubeOption(unittest.TestCase):
    """compare.main --cube: an unknown cube name is an error before any engine is touched."""

    def run_main(self, cube):
        argv = ["compare.py", "proj", "out", "--md", "h:1", "--md-db", "a", "--tab", "h:2", "--tab-db", "b",
                "--cube", cube]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(compare.parse_md, "parse_project", return_value={"cubes": [{"name": "Sales"}]}), \
                mock.patch.object(compare.gen_tmdl, "Generator", side_effect=RuntimeError("generator reached")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                compare.main()
            except SystemExit as e:
                return e.code, err.getvalue()
            except RuntimeError as e:
                return str(e), err.getvalue()

    def test_unknown_cube_is_an_error(self):
        code, err = self.run_main("Financial")
        self.assertEqual(code, 2)
        self.assertIn("no cube named 'Financial'", err)

    def test_known_cube_reaches_the_generator(self):
        code, _ = self.run_main("Sales")
        self.assertEqual(code, "generator reached")


def stub_for_many_to_many(coarser):
    """Generator stand-in: bridge (grain: order number) next to fact Sales (grain: order line)."""
    fact_dims = [{"cube_dimension": "so", "type": "Degenerate", "attributes": [
        {"attribute": "line", "type": "Granularity", "key_columns": ["LINE"]}]},
        {"cube_dimension": "sr", "type": "ManyToMany", "bridge_measure_group": "bridge"}]
    bridge_dims = [{"cube_dimension": "so", "type": "Regular", "attributes": [
        {"attribute": "order" if coarser else "line", "type": "Granularity",
         "key_columns": ["ORDER" if coarser else "LINE"]}]},
        {"cube_dimension": "sr", "type": "Regular", "attributes": []}]
    fact = {"id": "fact", "name": "Sales", "dimensions": fact_dims, "measures": []}
    bridge = {"id": "bridge", "name": "Bridge", "dimensions": bridge_dims, "measures": []}
    ft, bt = gen_tmdl.Table("Sales", "fact"), gen_tmdl.Table("Bridge", "fact")
    stub = SimpleNamespace(
        cube={"measure_groups": [fact, bridge]}, mg_table={"bridge": bt, "fact": ft}, report=gen_tmdl.Report(),
        cube_dims={"so": {"name": "Sales Order", "dimension_id": "d"}, "sr": {"name": "Sales Reason", "id": "sr"}},
        ir={"dimensions": {"d": {"attributes": [{"id": "order", "key_columns": ["ORDER"]},
                                                  {"id": "line", "key_columns": ["LINE"]}]}}},
        relationships=[])
    stub.granularity = lambda md: md["attributes"][0]
    stub.fact_concat_column = lambda table, keys, name: f"{table.name}.{'+'.join(keys)}"
    stub.add_rel = lambda rel: stub.relationships.append(rel) or rel
    return stub, fact, ft


class ManyToManyGrain(unittest.TestCase):
    def wire(self, coarser):
        stub, fact, ft = stub_for_many_to_many(coarser)
        gen_tmdl.Generator.many_to_many(stub, fact, ft, stub.cube_dims["sr"], None, None, fact["dimensions"][1])
        return stub

    def test_bridge_above_fact_grain_joins_on_the_bridge_attribute_many_to_many(self):
        stub = self.wire(coarser=True)
        (rel,) = stub.relationships
        self.assertEqual((rel.from_table, rel.from_col, rel.to_table, rel.to_col),
                         ("Bridge", "Bridge.ORDER", "Sales", "Sales.ORDER"))
        self.assertTrue(rel.many_to_many)
        self.assertEqual(stub.report.items[0]["status"], "converted")
        self.assertEqual(stub.report.items[0]["object"], "Sales x Sales Reason via Bridge")

    def test_bridge_at_fact_grain_joins_on_the_fact_key_one_to_many(self):
        stub = self.wire(coarser=False)
        (rel,) = stub.relationships
        self.assertEqual((rel.from_col, rel.to_col), ("Bridge.LINE", "Sales.LINE"))
        self.assertFalse(rel.many_to_many)

    def test_the_wired_condition_sees_the_report_item(self):
        stub = self.wire(coarser=True)
        self.assertTrue(compare.m2m_wired(stub.report.items, "Sales", "Sales Reason"))


if __name__ == "__main__":
    unittest.main()


class LeftoverStatus(unittest.TestCase):
    def test_ratio_on_shared_captions_is_grain(self):
        self.assertEqual(compare.leftover_status([("Berlin", 5.0, 1.0)], {"Berlin"}, "calc"), "grain")

    def test_additive_measure_stays_fail(self):
        self.assertEqual(compare.leftover_status([("Berlin", 5.0, 1.0)], {"Berlin"}, "Sum"), "fail")

    def test_unshared_caption_stays_fail(self):
        rest = [("Berlin", 5.0, 1.0), ("Bonn", 2.0, 1.0)]
        self.assertEqual(compare.leftover_status(rest, {"Berlin"}, "calc"), "fail")

