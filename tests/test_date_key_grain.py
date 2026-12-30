"""A measure group at month grain where the key of the date dimension is a date itself (tools/grain_probe.py).

The date column of DATEADD was the key, which the guard of the measure group clears (REMOVEFILTERS) or refuses
(ISFILTERED): the plan of the previous year was the grand total, or blank (measured 2026-12-25).
"""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPY = "'Date'[Date ValueColumn]"


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    out = {}
    for name, more in (("key-named", ()), ("key-blank", ()), ("weekday", ()), ("roles", ("--role-playing", "copy"))):
        folder = tmp_path_factory.mktemp(name)
        for args in ((os.path.join(ROOT, "tools", "grain_probe.py"), "--only", name, "--one", str(folder / "project")),
                     (os.path.join(ROOT, "md2tab", "cli.py"), "convert", str(folder / "project"), "--out",
                      str(folder / "model"), "--no-validate", *more)):
            done = subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            assert done.returncode == 0, done.stdout + done.stderr
        tables = next((folder / "model").rglob("Plan.tmdl")).parent
        out[name] = {t: (tables / f"{t}.tmdl").read_text(encoding="utf-8") for t in ("Plan", "Date", "Sales", "Ship Date")
                     if (tables / f"{t}.tmdl").exists()}
    return out


def test_time_functions_use_a_copy_the_guard_does_not_clear(models):
    plan = models["key-named"]["Plan"]
    assert f"DATEADD({COPY}, -1, YEAR)" in plan and f"DATESYTD({COPY})" in plan
    guard = plan[plan.index("REMOVEFILTERS("):].split(")", 1)[0]
    assert "[Date]" in guard and "ValueColumn" not in guard


def test_the_copy_is_the_date_of_the_table(models):
    column = models["key-named"]["Date"].split("column 'Date ValueColumn'", 1)[1].split("\n\tcolumn", 1)[0]
    assert "dataType: dateTime" in column and "isKey" in column and "isHidden" in column


def test_a_shifted_day_stays_blank_where_days_are_refused(models):
    test = f"(ISFILTERED({COPY}) && HASONEVALUE({COPY}))"
    assert test in models["key-blank"]["Plan"] and test not in models["key-named"]["Plan"]


def test_every_role_table_is_a_date_table_by_its_copy(models):
    """review: only the first date table was marked, so the row year stayed beside the shifted period: blank"""
    column = models["roles"]["Ship Date"].split("column 'Date ValueColumn'", 1)[1].split("\n\tcolumn", 1)[0]
    assert "isKey" in column and "DATEADD('Ship Date'[Date ValueColumn]" in "".join(models["roles"].values())


def test_the_copy_is_cleared_with_the_key_it_repeats(models):
    """review: beside a weekday the shifted period stayed under a month of the tuple and under .Parent"""
    lists = [c.split(")", 1)[0] for c in "".join(models["weekday"].values()).split("REMOVEFILTERS(")[1:]]
    lists = [c for c in lists if "'Date'[FullDate]" in c and "[Month]" in c]
    assert lists and all(COPY in c for c in lists)


def test_a_shifted_month_does_not_hold_the_days_of_the_month(models):
    """review: ([Quantity], [Month].&[202503]) read from February kept the days 1 to 29"""
    dax = "".join(models["weekday"].values())
    assert "ALL('Date'[MonthDay]" in dax or "= VALUES('Date'[MonthDay])" in dax or "CALCULATETABLE(VALUES('Date'[MonthDay])" in dax
    assert f"ISFILTERED({COPY}) && HASONEVALUE({COPY})" in dax
    assert f"|| ISFILTERED({COPY}))" not in dax
