"""compare.py must not exit 0 when it proved nothing: run_pipeline.ps1 stops only on the exit code, and a run
against an MD database without a cube (340 x mdx_error) once ended as success."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "md2tab"))

import compare  # noqa: E402


class ExitCode(unittest.TestCase):
    def test_clean_run_with_reported_gaps_succeeds(self):
        self.assertEqual(compare.exit_code({"pass": 10, "known-gap": 3, "unverified": 1, "grain": 1, "skipped": 2}), 0)

    def test_failures_and_query_errors_fail_the_run(self):
        for status in ("fail", "mdx_error", "dax_error"):
            self.assertEqual(compare.exit_code({"pass": 10, status: 1}), 1, status)

    def test_nothing_compared_is_not_success(self):
        self.assertEqual(compare.exit_code({}), 1)
        self.assertEqual(compare.exit_code({"skipped": 5}), 1)


if __name__ == "__main__":
    unittest.main()
