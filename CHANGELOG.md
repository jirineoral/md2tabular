# Changelog

What changed for people who convert a cube. A newer converter can refuse a statement that an older one converted: mostly
because the older result was measured to differ from the cube or was never measured; a few shapes that happened to agree
are refused as a precaution. The numbers behind most of the MDX changes are in
[docs/measurements/](docs/measurements); the rest is covered by the tests.

## 2026-12-31

Convert your project again if the script has a `SCOPE` inside a `SCOPE` on the same attribute, or assigns measures outside `SCOPE`.

### Wrong numbers fixed

- **A `SCOPE` inside a `SCOPE` that names the same attribute or a measure again** converted as the members in both. In the cube the inner
  members take the place of the outer ones: `SCOPE([Sales], [Store].[Region].&[1]); SCOPE({[Store].[Region].&[1], [Store].[Region].&[2]})`
  writes both regions, and converts that way now. It is refused where the result depends on which members share a parent, for example
  the same statement on two stores ([measured](docs/measurements/nested-scope-2026-12-30.txt)).
- **Two hierarchies of one attribute in one `SCOPE`** keep the members in both.

### Refused now, with the reason in the report

- **Calculated measures the script assigns by a statement that does not convert**: outside `SCOPE`, to a range of measures, or in a
  `SCOPE` that names no measure. The stored measures such a statement writes are marked `review`
  ([compared with the cube](docs/measurements/script-writes-2026-12-31.txt)).
- **`FREEZE(...)` inside a `SCOPE` that restricts other cells**, and `.Members` of an attribute that the outer `SCOPE` restricts.

## 2026-12-30

Convert your project again if it has writeback partitions, `FREEZE`, `SCOPE` assignments, time calculations over
assigned measures, several measure groups at different date grains, or a parent-child dimension: the earlier version could
return wrong numbers there without a note in the report.

### Wrong numbers fixed

- **Writeback partitions** were read as one more partition of the fact table and doubled every measure of the group. They are
  left out and reported; proactive caching is reported too.
- **`FREEZE` outside a `SCOPE`** was ignored. It converts in the measured shapes, is dropped where it has no effect, and is
  refused otherwise ([freeze-outside-scope.md](docs/freeze-outside-scope.md)).
- **Members of a utility dimension** (Prior Year, YTD and similar): a constant assigned to a whole measure now shows on every member,
  and a calculation item changes only the measures its `SCOPE` names
  ([utility-dimension-scope.md](docs/utility-dimension-scope.md)).
- **Period to date** over a measure whose cells do not add up (a constant, a ratio, an assigned year or month) adds the
  members one by one, as the cube does.
- **Time shifts** on a model whose date key is a date, with another measure group at month grain, returned the grand total.
  A calculated or assigned measure read before the first period of the calendar is empty now.
- **A year back, the previous period or a period to date beside another date attribute** (day name, day of the month, a week,
  another calendar) read the wrong days: a year back, the Mondays of a month became Sundays, and a year to date by day name was the whole period.
  They read the same days as the cube now
  ([measured](docs/measurements/shift-date-attribute-2026-12-30.txt), with the cases that still differ). The DAX is
  about three times longer, and a distinct count or a shift that reads another shift is slower beside such an attribute.
- **A member in a tuple** keeps what the cube keeps from the row: `([Sales], [Date].[Fiscal Year].&[2012])` on the row Q1 is Q1
  of 2012, not the whole year. In a dimension with a parent-child hierarchy the other attributes of the row stay.
  Cases that still differ (single days, several members in a slicer) have a note in the report.
- **`[All]` and `.Parent` of an attribute** also clear the attributes above it.
- **Assignments to one member after a wider assignment** (a region, then one of its stores) aggregated the wrong cells. They are
  refused where the cube keeps the first value.

### Converts now

- **KPI trends** of the usual template (empty previous period, then growth), when every branch is a number: all 12 trend
  expressions of Adventure Works Enterprise, all in the model. With
  `--time-shift positional` 2,807 of 2,808 compared cells are equal; the default `dateadd` differs in 215 cells of the Fiscal hierarchy, for the
  reason given in [validation-mdx-patterns.md](docs/validation-mdx-patterns.md).
- **KPI goals that ask for themselves a year back** (the usual template: the sales, or a factor times the sales a year back)
  over a plain sum that the script does not assign: Revenue and Internet Revenue of Adventure Works Enterprise. No difference with `--time-shift
  positional`; the default `dateadd` differs in 20 of 184 cells of the Fiscal hierarchy per goal
  ([measured](docs/measurements/kpi-goal-2026-12-29.txt)).
- **Drillthrough actions**: the report lists the columns, the rows and a DAX proposal. The converter writes the detail rows
  expression itself for the shapes that were compared with the cube.
- **Role-playing dimensions**: `--role-playing copy` creates one table per role, each with an active relationship. The default
  stays one table with inactive relationships.
- **Roles**: Administer and Process permissions become the matching `modelPermission`. A dynamic allowed set that looks up
  the current user in a bridge measure group becomes a row filter, marked for review; it shows nothing when the user name is
  not unique. Still review every role by hand.
- **Members of a degenerate (fact) dimension** in MDX, and reference dimensions reached through one, which used to disappear
  without a note.
- `SCOPE` on an `[All]` member, also above a parent-child hierarchy.

### Refused now, with the reason in the report

- **`THIS` on the right side of an assignment**: it is an error cell in the cube. Write `[Measures].CurrentMember` or the measure
  itself ([this-right-side.md](docs/this-right-side.md)).
- **`Aggregate()`** of a calculated measure or a tuple inside a calculated measure or a KPI, also an error cell in the cube.
- **Assignments whose values do not add up**, and shapes of `FREEZE` and `[All]` that were not measured.
- With `--no-mdx-patterns`, a measure that reads a placeholder is `blocked` instead of looking converted.

### Report and tools

- The report names data mining structures, cubes of the project that were not converted, KPI dimensions it cannot find, and
  trends it lost. A wrong `--cube` name is an error; it used to convert the first cube.
- `md2tab/gap_check.py` checks a TMDL folder after you edited it by hand: placeholders, composite keys, assignments and detail
  rows that are still open or were closed without proof.
- `md2tab/compare.py` no longer passes a calculated measure whose cells in the cube are errors, and marks measures that depend on unproven ones `unverified`.
- `tools/compare_drillthrough.py` and `tools/compare_role.py` compare detail rows, and numbers under a role, on both engines.
- `MD2TAB_DATA_ROOT` moves the databases of the local engines to another folder.
- Measure and column names with `]`, and expressions with a double minus, no longer break the DAX.

### Not changed

- The agent skill in `skills/md-to-tabular/` is the version of 2026-12-06. Where it differs from `docs/` (`THIS` on the right
  side of an assignment), `docs/` is right.
- The [example](examples/adventure-works/README.md) is the output of the version of 2026-12-06.

## 2026-12-06

First public version.
