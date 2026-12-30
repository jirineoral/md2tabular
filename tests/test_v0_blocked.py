"""--no-mdx-patterns: a converted measure that reads a placeholder gives wrong numbers there too, so it is `blocked`."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import gap_check  # noqa: E402


def test_without_mdx_patterns_a_reader_of_a_placeholder_is_blocked_too(tmp_path):
    from scripted_demo import convert_script
    out = convert_script(tmp_path, """CALCULATE;
CREATE MEMBER CURRENTCUBE.[Measures].[Bad] AS StrToValue("1"), VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Chain] AS [Measures].[Bad] * 2, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Chain 2] AS [Measures].[Chain] + 1, VISIBLE = 1;
CREATE MEMBER CURRENTCUBE.[Measures].[Fine] AS [Measures].[Quantity] + 1, VISIBLE = 1;
""", flags=["--no-mdx-patterns"])
    model = gap_check.read_model(os.path.join(out, "tmdl"))
    got = {n: (m.annotations["MD2TAB_Status"], m.annotations.get("MD2TAB_BlockedBy"))
           for t in model.values() for n, m in t["measures"].items() if n in ("Bad", "Chain", "Chain 2", "Fine")}
    assert got == {"Bad": ("placeholder", None), "Chain": ("blocked", "Bad"), "Chain 2": ("blocked", "Chain"),
                   "Fine": ("converted", None)}
    with open(os.path.join(out, "conversion-report.json"), encoding="utf-8") as f:
        rows = {i["object"] for i in json.load(f)["items"] if (i["feature"], i["status"]) == ("dependency", "blocked")}
    assert rows == {"[Chain]", "[Chain 2]"}

