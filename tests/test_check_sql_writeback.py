"""check_sql.writeback_sums: size of the writes per measure, on a fake cursor (no database needed)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
pytest.importorskip("pyodbc")
import check_sql  # noqa: E402


class FakeCursor:
    """Writeback table W with columns Qty_0 / Price_1 / MS_AUDIT_TIME_2 and the given values."""
    def __init__(self, tables):
        self.tables, self._row = tables, None

    def columns(self, table):
        if table not in self.tables:
            raise RuntimeError("no such table")
        return [(None, None, table, c) for c in self.tables[table]["columns"]]

    def execute(self, sql):
        t = next(t for t in self.tables if f"[{t}]" in sql)
        data = self.tables[t]
        if "COUNT_BIG" in sql:
            self._row = (len(next(iter(data["values"].values()))),)
        else:
            col = sql.split("CAST([")[1].split("]")[0]
            self._row = (sum(abs(v) for v in data["values"][col] if v is not None) or None,)

    def fetchone(self):
        return self._row


def ir(table="W"):
    def m(name, col):
        return {"name": name, "source": {"binding": {"kind": "column", "table": "t", "column": col}}}
    return {"cubes": [{"measure_groups": [
        {"name": "G", "measures": [m("Qty", "Qty"), m("Price", "Price"), m("Other", "Other")],
         "partitions": [{"type": "Data", "db_table": None},
                        {"type": "Writeback", "db_table": table}]},
        {"name": "H", "measures": [m("N", "N")], "partitions": [{"type": "Data", "db_table": None}]}]}]}


TABLES = {"W": {"columns": ["Qty_0", "Price_1", "MS_AUDIT_TIME_2"],
                "values": {"Qty_0": [2, 3, None], "Price_1": [-4.5, 0.5, None]}}}


def test_sums_the_absolute_writes_per_measure():
    out = check_sql.writeback_sums(FakeCursor(TABLES), ir())
    assert out["Qty"] == {"table": "W", "column": "Qty_0", "rows": 3, "abs_sum": 5.0}
    assert out["Price"]["abs_sum"] == 5.0
    assert "error" in out["Other"], "a measure without a column in the write table is reported, not guessed"
    assert "N" not in out, "groups without writeback are not touched"


def test_missing_table_is_an_error_entry_for_each_measure():
    out = check_sql.writeback_sums(FakeCursor(TABLES), ir("Gone"))
    assert set(out) == {"Qty", "Price", "Other"} and all("error" in v for v in out.values())


def test_column_match_needs_the_numeric_suffix_and_is_unambiguous():
    assert check_sql.writeback_column(["Qty_0", "QtyX_1"], "Qty") == "Qty_0"
    assert check_sql.writeback_column(["Qty_0", "qty_1"], "Qty") is None
    assert check_sql.writeback_column(["Qty"], "Qty") is None
