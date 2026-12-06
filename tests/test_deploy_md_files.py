"""deploy_md.project_files: the .dwproj decides which files belong to the project, per-machine copies stay out."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import deploy_md  # noqa: E402

DWPROJ = """<Project><Database><FullPath>X.database</FullPath></Database>
<Cubes><ProjectItem><FullPath>Sales.cube</FullPath></ProjectItem></Cubes>
<DataSources><ProjectItem><FullPath>Source.ds</FullPath></ProjectItem></DataSources></Project>"""


def touch(folder, name, text=""):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(text)


class ProjectFiles(unittest.TestCase):
    def test_machine_copies_stay_out(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, "P.dwproj", DWPROJ)
            for n in ("Source.ds", "Source-MYPC.ds", "Sales.cube", "Sales-MYPC.cube"):
                touch(d, n)
            self.assertEqual([os.path.basename(f) for f in deploy_md.project_files(d, "ds")], ["Source.ds"])
            self.assertEqual([os.path.basename(f) for f in deploy_md.project_files(d, "cube")], ["Sales.cube"])

    def test_without_project_file_everything_counts(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, "A.ds")
            touch(d, "B.ds")
            self.assertEqual(len(deploy_md.project_files(d, "ds")), 2)


class ProjectFolder(unittest.TestCase):
    """AW EE ships as a solution folder (Enterprise/<project>/); convert accepted it, deploy_md created a
    database without a cube and compare then failed every query with 'cube does not exist'."""

    def test_solution_folder_resolves_to_the_project_below(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Proj")
            os.mkdir(p)
            touch(p, "P.dwproj", DWPROJ)
            touch(p, "Sales.cube")
            self.assertEqual(os.path.normcase(deploy_md.project_folder(d)), os.path.normcase(p))

    def test_folder_with_glob_characters_finds_the_cube(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "AW [EE]")
            os.mkdir(p)
            touch(p, "P.dwproj", DWPROJ)
            touch(p, "Sales.cube")
            self.assertEqual(os.path.normcase(deploy_md.project_folder(p)), os.path.normcase(p))
            self.assertEqual([os.path.basename(f) for f in deploy_md.project_files(p, "cube")], ["Sales.cube"])

    def test_dwproj_path_is_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, "P.dwproj", DWPROJ)
            touch(d, "Sales.cube")
            self.assertEqual(os.path.normcase(deploy_md.project_folder(os.path.join(d, "P.dwproj"))),
                             os.path.normcase(os.path.abspath(d)))

    def test_project_without_cube_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, "P.dwproj", DWPROJ)
            touch(d, "Source.ds")
            with self.assertRaises(ValueError):
                deploy_md.project_folder(d)


if __name__ == "__main__":
    unittest.main()
