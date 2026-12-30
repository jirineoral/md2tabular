"""A member of a degenerate (fact) dimension used in a calculated measure.

Found on a public cube: a tuple of a member key of a fact
dimension attribute and a count measure was reported as "unknown attribute" although the degenerate dimension's attributes are columns of
the fact table, and the measures that depend on it were blocked too. The cases reuse the miniature project of
test_degenerate_reference.py (orders with a degenerate dimension `Orders`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_degenerate_reference as base  # noqa: E402

parse_md = base.parse_md

SCRIPT = ("CALCULATE;\n"
          "CREATE MEMBER CURRENTCUBE.[Measures].[Open Orders] AS ([Orders].[StatusKey].&[1], [Measures].[Order Count]);\n"
          "CREATE MEMBER CURRENTCUBE.[Measures].[Open Share] AS "
          "IIF([Measures].[Order Count] = 0, NULL, [Measures].[Open Orders] / [Measures].[Order Count]);\n")


def build(tmp_path, **kw):
    base.write_project(tmp_path, **kw)
    ir = parse_md.parse_project(str(tmp_path))
    ir["cubes"][0]["mdx_script"] = SCRIPT
    gen = base.gen_tmdl.Generator(ir)
    gen.build()
    return gen


def measure(gen, name):
    return next(m for t in gen.tables.values() for m in t.measures if m.name == name)


def item(gen, obj):
    return [i for i in gen.report.items if i["object"] == obj and i["feature"] in ("calculated measure", "dependency")]


def test_member_key_of_a_degenerate_attribute_becomes_a_filter_on_the_fact_column(tmp_path):
    gen = build(tmp_path)
    m = measure(gen, "Open Orders")
    assert "'Orders'[StatusKey] = 1" in m.expr and m.expr.startswith("CALCULATE(")
    assert not [i for i in item(gen, "[Open Orders]") if i["status"] in ("placeholder", "manual")]
    # the dependent ratio is not blocked any more
    assert not [i for i in gen.report.items if i["feature"] == "dependency"]


def test_attribute_with_a_separate_name_column_stays_a_reported_hole(tmp_path):
    gen = build(tmp_path, name_on_status_key=True)
    got = item(gen, "[Open Orders]")
    assert got and got[0]["status"] == "placeholder" and "unknown attribute" in got[0]["detail"]
