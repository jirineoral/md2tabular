"""tools/run_pipeline.ps1: in a fresh output folder the first convert runs before check_sql.py has read the custom
rollup formulas, so the pipeline must convert again after the SQL checks (AW EE, 2026-11-12: Amount on the
Average Unit Price account was blank in Tabular and the comparison hid it as `unverified`)."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "tools", "run_pipeline.ps1")


class PipelineOrder(unittest.TestCase):
    def test_convert_runs_again_after_sql_checks_and_before_deploy(self):
        text = open(SCRIPT, encoding="utf-8").read()
        steps = [m.group(1) for m in re.finditer(r"Step '([^']+)'", text)]
        self.assertIn("convert (with sql-checks.json)", steps)
        self.assertLess(steps.index("sql checks"), steps.index("convert (with sql-checks.json)"))
        self.assertLess(steps.index("convert (with sql-checks.json)"), steps.index("deploy tabular"))

    def test_second_convert_reads_rollups_and_utility_members(self):
        text = open(SCRIPT, encoding="utf-8").read()
        self.assertIn("custom_rollups", text)
        self.assertIn("utility_members", text)


if __name__ == "__main__":
    unittest.main()
