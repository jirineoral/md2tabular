"""tools/compare_role.py without engines: connection strings, normalization and the verdicts (fake query function)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import compare_role as cr  # noqa: E402

ARGS = ["--md", "m:1", "--md-db", "mdb", "--tab", "t:2", "--tab-db", "tdb"]


def test_identity_and_catalog():
    assert cr.identity_clause("R 1") == "Roles=R 1"
    assert cr.identity_clause(effective_user="D\\u") == "EffectiveUserName=D\\u"
    assert cr.identity_clause() is None
    assert cr.catalog("db", None) == "db"
    assert cr.catalog("db", "Roles=R") == "db;Roles=R"
    for bad in ("a,b", "a;b", "a=b"):
        with pytest.raises(ValueError):
            cr.identity_clause(bad)
    with pytest.raises(ValueError):
        cr.identity_clause("r", "u")


def test_default_queries_quote_names():
    mdx, dax = cr.default_queries("Sales Amount", "Product.Category")
    assert "[Measures].[Sales Amount]" in mdx and "[Product].[Category].Members" in mdx
    assert "'Product'[Category]" in dax and "[Sales Amount]" in dax and "EVALUATE" in dax
    mdx, dax = cr.default_queries("A]B", "Prod'x.Cat")
    assert "[A]]B]" in mdx and "'Prod''x'[Cat]" in dax


def test_normalize_keys_and_values():
    md = cr.normalize([["All Products", 10.0], ["Bikes", 7], ["Empty", None]], mdx=True)
    tab = cr.normalize([["All", 10.0], ["Bikes", 7.0]], mdx=False)
    assert md == tab == {("All",): 10.0, ("Bikes",): 7.0}
    assert cr.normalize([[None, 1]], mdx=True) == {("All",): 1.0}            # the All member has no caption in MD
    assert cr.normalize([["Allied", 1]], mdx=True) == {("Allied",): 1.0}     # only "All <something>" is the All member


def test_diff_and_tolerance():
    assert cr.close(1.0, 1.0 + 1e-12) and not cr.close(1.0, 1.01)
    only_a, only_b, different = cr.diff({"a": 1.0, "b": 2.0}, {"b": 2.5, "c": 1.0})
    assert (only_a, only_b, different) == (["a"], ["c"], ["b"])


class Engines:
    """Fake engines: (server, catalog) -> rows."""
    def __init__(self, table):
        self.table = table
        self.calls = []

    def __call__(self, server, catalog, text):
        self.calls.append((server, catalog))
        v = self.table[(server, catalog)]
        if isinstance(v, Exception):
            raise v
        return ["k", "v"], v


ADMIN = [["All Products", 10.0], ["Bikes", 7.0], ["Clothing", 3.0]]
TAB_ADMIN = [["All", 10.0], ["Bikes", 7.0], ["Clothing", 3.0]]


def run(md_role, tab_role, md_admin=ADMIN, tab_admin=TAB_ADMIN):
    q = Engines({("m:1", "mdb"): md_admin, ("t:2", "tdb"): tab_admin,
                 ("m:1", "mdb;Roles=R"): md_role, ("t:2", "tdb;Roles=R"): tab_role})
    return cr.main(ARGS + ["--role", "R"], query_fn=q), q


def test_equal_when_both_engines_remove_the_same():
    code, q = run([["All Products", 7.0], ["Bikes", 7.0]], [["All", 7.0], ["Bikes", 7.0]])
    assert code == 0
    assert ("m:1", "mdb;Roles=R") in q.calls and ("t:2", "tdb;Roles=R") in q.calls


def test_differs_when_the_total_is_not_visual():
    code, _ = run([["All Products", 10.0], ["Bikes", 7.0]], [["All", 7.0], ["Bikes", 7.0]])
    assert code == 1


def test_a_role_that_changes_nothing_is_unverified_not_equal(capsys):
    code, _ = run(ADMIN, TAB_ADMIN)
    assert code == 3
    assert "UNVERIFIED" in capsys.readouterr().out


def test_engines_that_differ_without_a_role_are_unverified(capsys):
    code, _ = run([["All Products", 7.0]], [["All", 7.0]], tab_admin=[["All", 11.0], ["Bikes", 7.0]])
    assert code == 3 and "UNVERIFIED" in capsys.readouterr().out


def test_query_error_gives_exit_2():
    code, _ = run(RuntimeError("The role 'R' does not exist\nstack"), [["All", 7.0]])
    assert code == 2


def test_a_role_that_shows_nothing_on_both_engines_is_unverified(capsys):
    code, _ = run([], [])
    out = capsys.readouterr().out
    assert code == 3 and "UNVERIFIED" in out and "no rows" in out
