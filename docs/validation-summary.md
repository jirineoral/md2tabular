# Validation summary

Each original cube on a local SSAS Multidimensional engine, the converted model on a local Tabular
engine, same SQL data. `md2tab/compare.py` compares every converted measure with every related attribute.

The five cubes in the table were compared on 2026-12-30 on fresh engines (details below), and again on 2026-12-31 with the
current converter: every single comparison has the same status, reason and number of differing cells. The counts per status are
the same as in the earlier runs since 2026-11-12. What was measured for single changes is in [measurements/](measurements).

| Status | Adventure Works Enterprise | Adventure Works Standard | Tutorial, Lesson 10 | Packt Sales | WideWorldImporters |
|---|---|---|---|---|---|
| pass | 3463 | 3326 | 1728 | 1664 | 815 |
| fail | 0 | 0 | 0 | 0 | 0 |
| unverified | 35 | 31 | 0 | 14 | 0 |
| known-gap | 241 | 159 | 171 | 173 | 54 |
| grain | 12 | 11 | 0 | 2 | 0 |
| skipped | 11 | 11 | 12 | 12 | 7 |

- `known-gap`: explained by an item of the conversion report. `unverified`: the measure is touched by a SCOPE that
  was not converted. `grain`: members with the same caption are merged by name in Tabular. `skipped`: attribute with
  more than 400 members.
- `pass` includes cells that are empty on both sides.
- WideWorldImporters, extra check of the KPIs that read the current date: 12 same, 8 different (`[Date]` Purchase and
  Transaction KPIs, where MD returns empty and the converted model returns a value). The report marks them `review`.
- Packt Sales and WideWorldImporters are not included in this repository; Adventure Works is, with the committed
  [example](../examples/adventure-works/README.md).

## Full run of 2026-12-30

The whole pipeline (convert, data checks, deploy and process both models, compare) on fresh engines, run from the
files of this repository. No `fail`, no query error.

| Cube | comparisons | measures | attributes compared | attributes skipped | cells with a value | differing cells | excused one by one |
|---|---|---|---|---|---|---|---|
| Adventure Works Enterprise | 3751 | 59 | 104 | 11 | 83456 | 6671 | 885 |
| Adventure Works Standard | 3527 | 55 | 95 | 11 | 81150 | 5744 | 895 |
| Tutorial, Lesson 10 | 1899 | 35 | 86 | 12 | 37865 | 3987 | 1193 |
| Packt Sales | 1853 | 22 | 100 | 12 | 30047 | 5307 | 99 |
| WideWorldImporters | 869 | 52 | 39 | 7 | 12800 | 1631 | 237 |

- A cell is one measure on one attribute member where either side is neither empty nor zero. Differing cells are in
  `known-gap`, `unverified` and `grain` comparisons; none is in a `pass`. The last column is not included in them: more
  differing cells that the tool excuses one by one with a reason.
- An attribute with more than 400 members is skipped; the status table above counts each of them as one `skipped` row.
- Every single comparison has the same status, reason and number of differing cells as in the run before it: Adventure Works
  2026-12-29, Packt Sales 2026-12-22, WideWorldImporters 2026-12-21, Lesson 10 2026-10-21.
- Adventure Works Enterprise, one cell since 2026-11-12: `Amount` on account number 9530 (Average Unit Price, a custom
  rollup formula) returned 486.84 where the cube is empty. It is empty now. The comparison stays `unverified` (a SCOPE on
  `Amount` is not converted).
- `compare.py` compares measures by attribute. It does not test KPI goals and trends, time shifts beside other date attributes or
  detail rows. Those were checked separately in the same run, on Adventure Works Enterprise:

| Check (Adventure Works Enterprise) | result |
|---|---|
| `validate_patterns.py` | 80 checks, 60 exact, 20 with differences, all explained |
| `validate_kpi_trend.py --part goal --time-shift positional`, Revenue and Internet Revenue | 0 of 468 cells differ (measured 2026-12-29) |
| the same with the default `dateadd` | 20 of 184 cells per goal differ on the Fiscal hierarchy, 0 of 50 on the Calendar |
| `validate_kpi_trend.py`, all 12 trends, default `dateadd` | 215 of 2808 cells differ, all on the Fiscal hierarchy |
| `shift_probe.py`, 7 of its measures, 66287 rows each | 0 to 671 rows differ per measure, the counts and reasons of [shift-date-attribute-2026-12-30.txt](measurements/shift-date-attribute-2026-12-30.txt) |
| `parent_child_probe.py`, the 10 variants `level-date-*`, 3863 rows each | 0 rows differ |
| `compare_drillthrough.py`, the one action written as detail rows | 15304 rows on both sides, 0 differ |

Why the default differs on the Fiscal hierarchy is in [validation-mdx-patterns.md](validation-mdx-patterns.md).
WideWorldImporters, KPIs that read the current date: again 12 same and 8 different (see above).

### Synthetic SCOPE cube

`validate_scope.py` was repeated in 14 of its 20 combinations of version and period view: 154 checks, 366128 cells, 12566 differ, every
one with a reason from [validation-scope-demo.md](validation-scope-demo.md), 0 unexplained, 0 query errors in these 14. Not completed: Prior Year YTD in all three versions (the first query ran
out of memory on the test machine) and Var PY % (stopped, for lack of time). Some queries of Prior Year YTD take
minutes and gigabytes of memory. [validation-scope-demo.md](validation-scope-demo.md) is the last complete run.
Repeated on 2026-12-31 with the current converter, the same 14 combinations: 154 checks, 366128 cells, 12565 differ, all with a reason,
0 unexplained. One cell first had no reason (the cube divides by exactly zero, Tabular by a rounding error); the rule for
divisions by a rounding error was widened for it. The converted model is identical, a few cells that divide by a rounding error change from run to run. The other checks above gave
the same counts as well.
