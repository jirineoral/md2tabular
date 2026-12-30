"""MD cells in error: a data reader shows them as empty, so an empty Tabular measure "passed" against a cube that has no
number at all (Wide World Importers, 20 YTD measures, 2026-12-21)."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "synthetic"))
import build_role_copy_demo as demo  # noqa: E402
import compare  # noqa: E402
import tom  # noqa: E402
import validate_wwi_ytd as ytd  # noqa: E402

YEAR = "By default, a year level was expected. No such level was found in the cube."


class Cell:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    @property
    def Value(self):
        if self._error:
            raise RuntimeError(self._error)
        return self._value


def test_cell_state_tells_an_error_from_an_empty_cell():
    assert tom.cell_state(Cell(5.0)) == ("value", 5.0)
    assert tom.cell_state(Cell(0)) == ("value", 0)
    assert tom.cell_state(Cell()) == ("empty", None)
    assert tom.cell_state(Cell(error=YEAR + "\r\n   at Microsoft...")) == ("error", YEAR)


def test_md_errors_names_only_measures_without_any_value():
    cells = [("error", YEAR), ("empty", None), ("value", 1.0),
             ("empty", None), ("empty", None), ("error", "x")]
    found = compare.md_errors(["ytd", "empty", "partly"], cells)
    assert list(found) == ["ytd"]
    assert "1 of 2 cells are errors, 1 empty" in found["ytd"] and YEAR in found["ytd"]


# ---- compare.main() on the synthetic project, with the engines replaced

CALCS = ("Broken", "Broken YTD", "Broken Scoped")
MEMBERS = {"Year": ["2020", "2020"], "StatusKey": ["Open", "Closed"]}     # a shared caption: `grain`


def run_main(tmp_path, monkeypatch, tabular, cells):
    """rows of validation.json. MD shows the calculated measures as empty (that is what the data reader gives for an
    error), Tabular shows `tabular` for them; stored measures agree. `cells`: what tom.query_cells does."""
    project, out = tmp_path / "project", tmp_path / "out"
    project.mkdir()
    demo.write_project(str(project))
    cube = project / f"{demo.CUBE}.cube"
    script = "CALCULATE;" + "".join(
        f"CREATE MEMBER CURRENTCUBE.[Measures].[{c}] AS SUM(YTD([Date Ordered].[Year].CurrentMember), "
        "[Measures].[Amount]);" for c in CALCS) + "([Measures].[Broken Scoped], [Status].[StatusKey].&amp;[1]) = [Measures].[Amount] * 2;"
    cube.write_text(cube.read_text(encoding="utf-8").replace("CALCULATE;", script), encoding="utf-8")
    cal = project / "Calendar.dim"
    cal.write_text(cal.read_text(encoding="utf-8").replace("<Type>Regular</Type>", "<Type>Time</Type>"),
                   encoding="utf-8")
    (out / "tmdl" / "tables").mkdir(parents=True)
    (out / "tmdl" / "tables" / "Orders.tmdl").write_text("table Orders\n" + "".join(
        f"\tmeasure '{c}' = 1\n\t\tannotation MD2TAB_Status = agent\n" for c in CALCS)
        .replace("'Broken YTD' = 1\n", "'Broken YTD' = 1\n\t\tannotation MD2TAB_Patterns = PeriodsToDate -> DATESYTD\n"),
        encoding="utf-8")

    def query(server, _db, text):
        attr = next((a for a in MEMBERS if a in text or (a == "StatusKey" and "'Status'" in text)), None)
        members = MEMBERS.get(attr, ["m1", "m2"])
        if "COUNTROWS(VALUES" in text:
            return [], [[len(members)]]
        if text.startswith("EVALUATE VALUES"):
            return [], [[x] for x in members]
        names = re.findall(r"\[Measures\]\.\[([^\]]+)\]", text) if server == "md" else \
            re.findall(r'"m\d+", \[([^\]]+)\]', text)
        rows, shown = [], members if server == "md" else sorted(set(members))
        for x in shown:
            stored = float(members.count(x)) if server == "tab" else 1.0       # MD captions are summed per name
            rows.append([x] + [(None if server == "md" else tabular) if n in CALCS else stored for n in names])
        return [], rows

    monkeypatch.setattr(compare.tom, "query", query)
    monkeypatch.setattr(compare.tom, "query_cells", cells)
    monkeypatch.setattr(sys, "argv", ["compare.py", str(project), str(out), "--md", "md", "--md-db", "x",
                                      "--tab", "tab", "--tab-db", "y"])
    code = compare.main()
    return code, json.loads((out / "validation.json").read_text(encoding="utf-8"))


def error_cells(_server, _db, text):
    """Two members in error and one empty for every measure of the query."""
    n = len(re.findall(r"\[Measures\]\.", text))
    return [("error", YEAR)] * (2 * n) + [("empty", None)] * n


def test_main_does_not_pass_an_empty_measure_against_md_errors(tmp_path, monkeypatch):
    code, rows = run_main(tmp_path, monkeypatch, None, error_cells)
    calc = [r for r in rows if r.get("measure") in CALCS]
    assert {r["measure"] for r in calc} == set(CALCS)
    assert {r["status"] for r in calc} == {"unverified"}
    assert all("2 of 3 cells are errors, 1 empty" in r["reason"] and YEAR in r["reason"] for r in calc)
    assert {r["status"] for r in rows if r.get("measure") == "Amount"} == {"pass"} and code == 0


def test_main_fails_a_number_where_md_has_only_errors_and_takes_no_excuse(tmp_path, monkeypatch):
    """Repeated captions (`grain`), date functions on the Time dimension (`known-gap`) and a SCOPE (`unverified`)
    excuse differences between two numbers; the cube has none here."""
    code, rows = run_main(tmp_path, monkeypatch, 7.0, error_cells)
    calc = [r for r in rows if r.get("measure") in CALCS]
    assert {(r["measure"], r["attribute"]) for r in calc} >= {(c, a) for c in CALCS
                                                            for a in ("Year", "DateKey", "StatusKey")}
    assert {r["status"] for r in calc} == {"fail"}
    assert all(r["reason"].startswith("MD returns no value: ") for r in calc) and code == 1


def test_the_same_differences_are_excused_when_the_md_cells_are_empty(tmp_path, monkeypatch):
    """Control: without errors the excuses apply, so the test above exercises them."""
    _, rows = run_main(tmp_path, monkeypatch, 7.0,
                       lambda _s, _d, text: [("empty", None)] * (3 * len(re.findall(r"\[Measures\]\.", text))))
    status = {(r["measure"], r["attribute"]): r["status"] for r in rows if r.get("measure") in CALCS}
    assert status["Broken", "Year"] == "grain"
    assert status["Broken YTD", "DateKey"] == "known-gap"
    assert status["Broken Scoped", "StatusKey"] == "unverified"
    assert status["Broken", "StatusKey"] == "fail"


def test_main_survives_a_failed_read_of_the_cells(tmp_path, monkeypatch):
    def broken(*_):
        raise RuntimeError("connection lost")
    _, rows = run_main(tmp_path, monkeypatch, None, broken)
    calc = [r for r in rows if r.get("measure") in CALCS]
    assert calc and {r["status"] for r in calc} == {"unverified"}
    assert all("connection lost" in r["reason"] for r in calc)


def test_main_shows_a_failed_read_on_rows_with_a_difference(tmp_path, monkeypatch):
    """No excuse may hide that the cells were not checked, and the message stays on one line of the report."""
    def broken(*_):
        raise RuntimeError("connection lost\r\n   at Microsoft...")
    code, rows = run_main(tmp_path, monkeypatch, 7.0, broken)
    calc = [r for r in rows if r.get("measure") in CALCS]
    assert {r["status"] for r in calc} == {"fail", "unverified"} and code == 1
    assert all("connection lost" in r["reason"] and "\n" not in r["reason"] for r in calc)
    status = {(r["measure"], r["attribute"]): r["status"] for r in calc}
    assert status["Broken", "Year"] == status["Broken YTD", "DateKey"] == "unverified"
    assert status["Broken", "StatusKey"] == status["Broken Scoped", "StatusKey"] == "fail"


def test_ytd_comparison_counts_md_errors_apart():
    r = ytd.compare_rows({("2015",): [None], ("2016",): [None], ("2014",): [2.0]},
                         {("2015",): [("error", YEAR)], ("2016",): [("empty", None)], ("2014",): [("value", 2.0)]},
                         {("2015",): [7.0], ("2014",): [2.0]}, ["m"])["m"]
    assert r == {"md_error": 1, "md_error_tab_value": 1, "both_empty": 1, "same": 1, "diffs": []}
    r = ytd.compare_rows({("2015",): [1.0]}, {("2015",): [("value", 1.0)]}, {("2015",): [2.0]}, ["m"])["m"]
    assert r["diff"] == 1 and r["diffs"] == [["2015", 1.0, 2.0]]


def test_captions_match_across_engines():
    assert ytd.caption("3/5/2015 12:00:00 AM") == "2015-03-05"
    assert ytd.caption(None) == ytd.caption("") == "Unknown"
    assert ytd.caption(2015) == "2015"
