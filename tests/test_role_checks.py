"""Checks added after the review of the role-playing date / StrToMember(Now()) conversion.

  python tests/test_role_checks.py
"""
import json
import os
import re
import sys
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "md2tab"))

import gen_tmdl  # noqa: E402
import mdx  # noqa: E402
import mdx_map  # noqa: E402
import parse_md  # noqa: E402

AW_EE = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise",
                     "AWDW2019Multidimensional-EE")


def fixture_spec():
    with open(os.path.join(HERE, "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
        return json.load(f)


def real_spec():
    """The spec exactly as the default conversion builds it (calculated measures carry the host table)."""
    cap = {}
    orig = mdx_map.map_cube

    def spy(spec, *a, **k):
        cap["spec"] = spec
        return orig(spec, *a, **k)
    mdx_map.map_cube = spy
    try:
        gen_tmdl.Generator(parse_md.parse_project(AW_EE), options={"mdx_patterns": True}).build()
    finally:
        mdx_map.map_cube = orig
    return cap["spec"]


def as_role(spec, active=None):
    """Make the primary date dimension a role of a shared table (no marked date), as in WWI and Packt."""
    d = spec["date"]
    spec = dict(spec, date=None, date_roles=dict(spec["date_roles"]))
    spec["date_roles"]["Date"] = {"table": d["table"], "column": d["column"], "fiscal_year_end": None, "id": "Date"}
    if active is not None:
        spec["active_rel"] = active
    return spec


def translate(spec, text, mode="measure"):
    return mdx_map.translate(spec, text, mode)


@unittest.skipUnless(os.path.isdir(AW_EE), "AW EE sample not present")
class CalculatedMeasureOnRole(unittest.TestCase):
    """The real spec gives calculated measures a table too: they are told apart by the missing group."""

    @classmethod
    def setUpClass(cls):
        cls.spec = as_role(real_spec())

    def test_calculated_measures_carry_a_table(self):
        m = self.spec["measures"]["Internet Gross Profit"]
        self.assertTrue(m.get("table"))
        self.assertFalse(m.get("group"))

    def test_calculated_measure_over_parallel_period_on_a_role_is_refused(self):
        x = ("(Measures.[Internet Gross Profit], ParallelPeriod([Date].[Calendar].[Calendar Year], 1, "
             "[Date].[Calendar].CurrentMember))")
        with self.assertRaises(mdx.Unsupported) as cm:
            translate(self.spec, x)
        self.assertIn("calculated measure", cm.exception.reason)

    def test_stored_measure_on_the_same_role_converts(self):
        dax, _ = translate(self.spec, "(Measures.[Internet Sales Amount], [Date].[Calendar].CurrentMember.Lag(0))")
        self.assertEqual(dax, "[Internet Sales Amount]")


class QtdMtdGate(unittest.TestCase):
    """QTD/MTD of a member above the period level is empty in MDX: the year level is not in their gate."""

    spec = fixture_spec()
    C = "[Date].[Calendar]"

    def gate(self, fn):
        """The period-level part of the gate (the right side of `<parallel gate> && <period gate>`)."""
        x = (f"Sum({fn}(ParallelPeriod({self.C}.[Calendar Year], 1, {self.C}.CurrentMember)), "
             "[Measures].[Internet Sales Amount])")
        dax, _ = translate(self.spec, x)
        names = dax.split(", IF(FilteredBesideCalendar")[0].rsplit(" && (", 1)[1]
        levels = dict(re.findall(r"VAR (At\w+) =\n    (.*)", dax))
        return re.sub(r"At\w+", lambda x: levels[x.group()], names)

    def test_ytd_gate_includes_the_year_level(self):
        self.assertIn("'Date'[Calendar Year]", self.gate("YTD"))

    def test_qtd_gate_starts_at_the_quarter_level(self):
        g = self.gate("QTD")
        self.assertNotIn("'Date'[Calendar Year]", g)
        self.assertNotIn("'Date'[Calendar Semester]", g)
        self.assertIn("'Date'[Calendar Quarter]", g)

    def test_mtd_gate_starts_at_the_month_level(self):
        g = self.gate("MTD")
        for lv in ("Calendar Year", "Calendar Semester", "Calendar Quarter"):
            self.assertNotIn(f"'Date'[{lv}]", g)
        self.assertIn("'Date'[Month Name]", g)


class PatternInheritance(unittest.TestCase):
    """A converted measure that reads a pattern measure is a pattern (chain), review still wins."""

    @staticmethod
    def measure(name, status, expr):
        return SimpleNamespace(name=name, expr=expr, annotations={"MD2TAB_Status": status})

    def test_inheritance(self):
        a = self.measure("A", "pattern", "CALCULATE([X], DATESYTD('Date'[D]))")
        b = self.measure("B", "converted", "[A] / 2")
        c = self.measure("C", "converted", "[B] + 1")
        d = self.measure("D", "converted", "[X] + 1")
        e = self.measure("E", "placeholder", "[A]")
        gen = SimpleNamespace(tables={"T": SimpleNamespace(measures=[c, b, a, d, e])}, report=gen_tmdl.Report())
        gen_tmdl.propagate_review(gen)
        self.assertEqual([m.annotations["MD2TAB_Status"] for m in (a, b, c, d, e)],
                         ["pattern", "pattern", "pattern", "converted", "placeholder"])
        self.assertEqual({i["object"] for i in gen.report.items}, {"[B]", "[C]"})
        self.assertTrue(all(i["status"] == "pattern" for i in gen.report.items))

    def test_review_wins_over_pattern(self):
        r = self.measure("R", "review", "1")
        a = self.measure("A", "pattern", "1")
        b = self.measure("B", "converted", "[A] + [R]")
        gen = SimpleNamespace(tables={"T": SimpleNamespace(measures=[r, a, b])}, report=gen_tmdl.Report())
        gen_tmdl.propagate_review(gen)
        self.assertEqual(b.annotations["MD2TAB_Status"], "review")



def generator_spec(edit):
    """Spec from the generator (default path) for the AW EE project after `edit(ir)`."""
    ir = parse_md.parse_project(AW_EE)
    edit(ir)
    cap = {}
    orig = mdx_map.map_cube

    def spy(spec, *a, **k):
        cap["spec"] = spec
        return orig(spec, *a, **k)
    mdx_map.map_cube = spy
    try:
        gen_tmdl.Generator(ir, options={"mdx_patterns": True}).build()
    finally:
        mdx_map.map_cube = orig
    return cap["spec"]


def untyped_shared_date(ir):
    """Like WWI: no cube dimension carries the table's name, and the date dimension is of type Regular."""
    for dim in ir["dimensions"].values():
        if dim["name"] == "Date":
            dim["type"] = "Regular"
    for cd in ir["cubes"][0]["dimensions"]:
        if cd["name"] == "Date":
            cd["name"] = "Order Date"


@unittest.skipUnless(os.path.isdir(AW_EE), "AW EE sample not present")
class InactiveRoleOfASharedTable(unittest.TestCase):
    """An inactive role of a shared table must not pass silently, whatever the table is (generator spec)."""

    @classmethod
    def setUpClass(cls):
        cls.spec = generator_spec(untyped_shared_date)

    def test_roles_of_the_untyped_date_table_are_known(self):
        self.assertEqual({"Order Date", "Ship Date", "Delivery Date"}, set(self.spec["date_roles"]))
        self.assertIn("internet sales|order date", self.spec["active_rel"])
        self.assertNotIn("internet sales|ship date", self.spec["active_rel"])

    def test_inactive_role_member_is_refused(self):
        with self.assertRaises(mdx.Unsupported) as cm:
            translate(self.spec, "([Measures].[Internet Sales Amount], [Ship Date].[Calendar].[Calendar Year].&[2013])")
        self.assertIn("active relationship", cm.exception.reason)

    def test_active_role_member_converts_as_a_pattern(self):
        dax, tr = translate(self.spec, "([Measures].[Internet Sales Amount], "
                                       "[Order Date].[Calendar].[Calendar Year].&[2013])")
        self.assertIn("CALCULATE([Internet Sales Amount]", dax)
        self.assertGreater(tr.level, mdx_map.LEVEL_A)

    def test_root_on_an_inactive_role_is_refused(self):
        with self.assertRaises(mdx.Unsupported):
            translate(self.spec, "([Measures].[Internet Sales Amount], Root([Ship Date]))")

    def test_root_on_the_active_role_is_not_class_a(self):
        _, tr = translate(self.spec, "([Measures].[Internet Sales Amount], Root([Order Date]))")
        self.assertGreater(tr.level, mdx_map.LEVEL_A)


@unittest.skipUnless(os.path.isdir(AW_EE), "AW EE sample not present")
class NonDateSharedTable(unittest.TestCase):
    """A shared table that is not a date table (WWI Employee as Salesperson / Picker): the active relationship decides;
    calculation items over its active role stay possible."""

    @classmethod
    def setUpClass(cls):
        spec = real_spec()
        spec["date_roles"] = dict(spec["date_roles"], Customer={
            "table": "Customer", "column": None, "fiscal_year_end": None, "id": "Customer", "date": False})
        cls.spec = spec

    X = "([Measures].[Internet Sales Amount], [Customer].[Customer Geography].[Country].&[US])"

    def test_inactive_non_date_role_is_refused_with_a_neutral_message(self):
        spec = dict(self.spec, active_rel=[k for k in self.spec["active_rel"] if k != "internet sales|customer"])
        with self.assertRaises(mdx.Unsupported) as cm:
            translate(spec, self.X)
        self.assertNotIn("date table", cm.exception.reason)

    def test_active_non_date_role_converts(self):
        self.assertIn("internet sales|customer", self.spec["active_rel"])
        dax, _ = translate(self.spec, self.X)
        self.assertIn("CALCULATE([Internet Sales Amount]", dax)

    def test_calculation_item_over_a_non_date_role_is_not_blocked(self):
        dax, _ = translate(self.spec, "([Customer].[Customer Geography].[Country].&[US])", "calc_item")
        self.assertIn("SELECTEDMEASURE()", dax)


@unittest.skipUnless(os.path.isdir(AW_EE), "AW EE sample not present")
class DateKeyShape(unittest.TestCase):
    """WWI-like: the shared date table has no dateTime column (integer DateKey) and is of type Regular, so it is not
    recognised as a date table. An inactive role must still be refused, also in calculation items and custom members."""

    @classmethod
    def setUpClass(cls):
        ir = parse_md.parse_project(AW_EE)
        untyped_shared_date(ir)
        cap = {}
        orig = mdx_map.spec_from_generator

        def wrap(gen, *a, **k):
            for c in gen.tables["Date"].columns.values():
                if c.datatype == "dateTime":
                    c.datatype = "int64"
            cap["spec"] = orig(gen, *a, **k)
            return cap["spec"]
        mdx_map.spec_from_generator = wrap
        try:
            gen_tmdl.Generator(ir, options={"mdx_patterns": True}).build()
        finally:
            mdx_map.spec_from_generator = orig
        cls.spec = cap["spec"]

    def test_the_table_is_a_role_but_not_a_date_role(self):
        roles = self.spec["date_roles"]
        self.assertEqual({"Order Date", "Ship Date", "Delivery Date"}, set(roles))
        self.assertFalse(any(r["date"] for r in roles.values()))

    def test_inactive_role_is_refused_in_every_mode(self):
        for x in ("([Ship Date].[Calendar].[Calendar Year].&[2013])", "(Root([Ship Date]))"):
            for mode in ("calc_item", "custom_member"):
                with self.subTest(x=x, mode=mode), self.assertRaises(mdx.Unsupported):
                    translate(self.spec, x, mode)

    def test_inactive_role_member_in_a_measure_is_refused(self):
        with self.assertRaises(mdx.Unsupported):
            translate(self.spec, "([Measures].[Internet Sales Amount], [Ship Date].[Calendar].[Calendar Year].&[2013])")

    def test_active_role_calculation_item_is_not_blocked_and_has_no_role_note(self):
        dax, tr = translate(self.spec, "([Order Date].[Calendar].[Calendar Year].&[2013])", "calc_item")
        self.assertIn("SELECTEDMEASURE()", dax)
        self.assertFalse([n for n in tr.notes if "active" in n and "shared" in n])

if __name__ == "__main__":
    unittest.main()
