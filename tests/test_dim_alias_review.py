"""A cube dimension addressed by its old ID: measured on WWI, MD returns an empty cell, so the measure must not look
equivalent. The DAX keeps the author's intent and the result is flagged for review."""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "md2tab"))

import mdx_map  # noqa: E402


class DimAliasReview(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "fixtures", "aw-ee-spec.json"), encoding="utf-8") as f:
            self.spec = json.load(f)

    def translate(self, name):
        spec = copy.deepcopy(self.spec)
        spec["dim_alias"] = {"oldname": "Date"}
        tr = mdx_map.Translator(spec)
        tr.dim(name)
        return tr

    def test_alias_is_flagged(self):
        tr = self.translate("OldName")
        self.assertTrue(tr.review)
        self.assertTrue(any("returns an empty cell" in n for n in tr.notes))

    def test_real_name_is_not_flagged(self):
        self.assertFalse(self.translate("Date").review)


if __name__ == "__main__":
    unittest.main()
