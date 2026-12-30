"""Tests for project loading in md2tab/parse_md.py and for CREATE MEMBER paths in md2tab/mdx.py.

  python tests/test_parse_project.py
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "md2tab"))

import mdx  # noqa: E402
import parse_md  # noqa: E402

BOM = "﻿"
DWPROJ = """<Project xmlns="http://example.org/dwproj">
  <Database><Name>M.database</Name><FullPath>M.database</FullPath></Database>
  <Cubes><ProjectItem><Name>Sales.cube</Name><FullPath>Sales.cube</FullPath></ProjectItem></Cubes>
  <Dimensions><ProjectItem><Name>Date.dim</Name><FullPath>Date.dim</FullPath></ProjectItem></Dimensions>
  <DataSourceViews><ProjectItem><Name>M.dsv</Name><FullPath>M.dsv</FullPath></ProjectItem></DataSourceViews>
</Project>
"""


def load(folder):
    """parse_project with the file parsers replaced: the test is about which files are read."""
    def name(path):
        return os.path.basename(path)
    stderr = io.StringIO()
    with mock.patch.object(parse_md, "parse_dsv", name), \
            mock.patch.object(parse_md, "parse_dim", lambda p: {"id": name(p)}), \
            mock.patch.object(parse_md, "parse_cube", name), \
            mock.patch.object(parse_md, "parse_partitions", lambda p, c: None), \
            mock.patch.object(parse_md, "parse_database_file", name), \
            contextlib.redirect_stderr(stderr):
        return parse_md.parse_project(folder), stderr.getvalue()


class ParseProject(unittest.TestCase):
    def folder(self, files):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for name, text in files.items():
            with open(os.path.join(d.name, name), "w", encoding="utf-8") as f:
                f.write(text)
        return d.name

    def test_machine_copies_on_disk_are_not_loaded(self):
        ir, _ = load(self.folder({"m.dwproj": DWPROJ, "Date.dim": "", "Date-MYPC.dim": "", "Sales.cube": "",
                                  "Sales-MYPC.cube": "", "A-MYPC.dsv": "", "M.dsv": ""}))
        self.assertEqual(list(ir["dimensions"]), ["Date.dim"])
        self.assertEqual(ir["cubes"], ["Sales.cube"])
        self.assertEqual(ir["dsvs"], ["M.dsv"])

    def test_match_ignores_case(self):
        ir, _ = load(self.folder({"m.dwproj": DWPROJ, "DATE.DIM": "", "Sales.cube": "", "M.dsv": ""}))
        self.assertEqual(len(ir["dimensions"]), 1)

    def test_bom_in_project_file(self):
        ir, _ = load(self.folder({"m.dwproj": BOM + DWPROJ, "Date.dim": "", "Date-MYPC.dim": ""}))
        self.assertEqual(list(ir["dimensions"]), ["Date.dim"])

    def test_listed_file_missing_on_disk_warns(self):
        _, err = load(self.folder({"m.dwproj": DWPROJ, "Sales.cube": "", "M.dsv": ""}))
        self.assertIn("date.dim", err)

    def test_project_without_model_items_loads_everything(self):
        ir, _ = load(self.folder({"m.dwproj": "<Project><FullPath>notes.txt</FullPath></Project>", "Date.dim": ""}))
        self.assertEqual(list(ir["dimensions"]), ["Date.dim"])

    def test_broken_project_file_warns_and_loads_everything(self):
        ir, err = load(self.folder({"m.dwproj": "<Project", "Date.dim": ""}))
        self.assertEqual(list(ir["dimensions"]), ["Date.dim"])
        self.assertIn("not readable", err)

    def test_two_project_files_warn(self):
        ir, err = load(self.folder({"a.dwproj": DWPROJ, "b.dwproj": DWPROJ, "Date.dim": "", "Date-MYPC.dim": ""}))
        self.assertEqual(len(ir["dimensions"]), 2)
        self.assertIn("2 .dwproj", err)


class CreateMember(unittest.TestCase):
    def member(self, text):
        return mdx.parse_script(text)[0]

    def test_measures_prefix_without_brackets(self):
        m = self.member("CREATE MEMBER CURRENTCUBE.Measures.[Gross Profit] AS [Measures].[A] - [Measures].[B];")
        self.assertEqual((m["name"], m["is_measure"]), ("Gross Profit", True))

    def test_cube_name_instead_of_currentcube(self):
        for head in ("[Retail Planning].[Measures].[Dbl]", "Retail.Measures.[Dbl]", "[a]]b].Measures.Dbl",
                     "HIDDEN MEMBER [Retail Planning].[Measures].[Dbl]"):
            m = self.member(f"CREATE {'' if 'MEMBER' in head else 'MEMBER '}{head} AS [Measures].[A] * 2;")
            self.assertEqual((m["is_measure"], m["member_path"], m["name"]), (True, ["Measures", "Dbl"], "Dbl"))
        for name in ("Measures", "Measures.X"):       # a measure of that name, not a cube
            m = self.member(f"CREATE MEMBER [Measures].[{name}] AS 1;")
            self.assertEqual(m["member_path"], ["Measures", name])

    def test_measure_name_without_brackets(self):
        m = self.member("CREATE MEMBER CurrentCube.Measures.SalesInCountry  AS 1, VISIBLE = 1;")
        self.assertEqual((m["name"], m["is_measure"]), ("SalesInCountry", True))

    def test_bracketed_path_unchanged(self):
        m = self.member("CREATE MEMBER CURRENTCUBE.[Product].[Color].[All].[X] AS 1;")
        self.assertEqual((m["member_path"][0], m["is_measure"]), ("Product", False))


if __name__ == "__main__":
    unittest.main()
