---
name: md-to-tabular
description: Migrate an SSAS Multidimensional (MD) project to a Tabular / Power BI semantic model (TMDL) with the md2tab toolkit - deterministic conversion, agent-assisted MDX->DAX translation of the remaining work items, and number-level validation (MDX on the original cube vs DAX on the converted model). Use when the user asks to convert, migrate, assess or validate an SSAS Multidimensional cube (.dwproj/.cube/.dim files, XMLA/ASSL, MDX script) towards Tabular, Power BI, Fabric or TMDL.
---

# SSAS Multidimensional -> Tabular (TMDL)

The toolkit does the mechanical 70-80 % deterministically and leaves a typed work list for the rest.
Your job as the agent: run the pipeline, resolve **B** items (pattern + judgment), document **C** items
(manual redesign) for the human, and prove equivalence with numbers.

## Inputs
- MD project folder with ASSL source files (`*.ds, *.dsv, *.dim, *.cube, *.partitions, *.role, *.database`).
  If you only have a deployed MD database, script it to XMLA and split it (or use the `.asdatabase` file).
- Relational source reachable from the test engines (SQL Server / LocalDB).

## Pipeline (run from the toolkit root)
1. **Convert** (deterministic):
   `python md2tab/cli.py convert <md_project> --out out/<name> --target ssas|pbi --database <SqlDb> --name "<ModelName>"`
   Outputs: `md.ir.json` (parsed MD), `tmdl/` (model), `conversion-report.md/.json` (work items).
   TMDL is validated by TOM deserialization; `--target pbi` emits Power Query partitions with `Server`/`Database` parameters.
   The MDX mapping layer (`md2tab/mdx_map.py`, see below) is on by default; `--no-mdx-patterns` gives v0 output.
2. **SQL checks**: `python md2tab/check_sql.py out/<name> --server <sql> --database <db>` - every partition query
   runs, every `sortByColumn` maps 1:1, attribute relationships hold in the data, and "HIERARCHY ORDER" lists
   user-hierarchy levels whose key order interleaves parents (there MDX navigation and key order differ; the
   mapping layer follows the hierarchy order).
3. **Test engines without admin rights** (Windows):
   `tools/start_as.ps1` (Tabular) and `tools/start_as.ps1 -Mode multidimensional` (MD) start private
   `msmdsrv.exe` instances from the local SQL Server AS install; ports in `data/as*/port.txt`.
   `python tools/deploy.py out/<name>/tmdl --as localhost:<tabPort> --db-name "<ModelName>"` deploys + processes Tabular.
   `python tools/deploy_md.py <md_project> --as localhost:<mdPort> --db-name "<MdDb>"` deploys + processes the original cube.
4. **Validate numbers**: `python md2tab/compare.py <md_project> out/<name> --md localhost:<mdPort> --md-db "<MdDb>" --tab localhost:<tabPort> --tab-db "<ModelName>"`
   -> `validation-report.md`: every converted measure x every related attribute, MDX vs DAX.
   Status `fail` = conversion bug to fix; `known-gap` = explained by a reported C/B item; `grain` = MD
   composite-key members merged by name in Tabular.

## MDX mapping layer (`md2tab/mdx_map.py`)
Maps what the deterministic subset leaves as placeholders. Each result has a class (A equal, B pattern - verify
with numbers, C refused with a reason), a target Tabular object, DAX, and notes on where semantics differ.
- Calculated measures: `CurrentMember.Level.Ordinal`/`.Level IS` -> ladder of level flags, deepest first; a level
  is current when its column is grouped **or filtered to one value** (`ISINSCOPE(c) || ISFILTERED(c) &&
  HASONEVALUE(c)`), so a slicer on one member behaves like an MDX WHERE member (`--current-member grouping` =
  `ISINSCOPE` only); the flags are named VARs (`AtCategory`). `.Parent` -> `REMOVEFILTERS` of the level and below
  + `VALUES(parent level)`. Time navigation defaults to readable **DAX time intelligence**: `PrevMember/Lag/Lead`
  and `ParallelPeriod` -> `DATEADD` by the level's period, `YTD/QTD/MTD/PeriodsToDate` -> `DATESYTD/QTD/MTD`
  (calendar year; fiscal YTD only with `--fiscal-year-end`). `--time-shift positional` (opt-in) navigates by
  position in **hierarchy order** instead, exact also when the period attributes disagree with the dates.
  `Properties()`/`IS` -> `SELECTEDVALUE`; parent-child member -> `PATHCONTAINS`; tuple members overwrite related
  attributes (`REMOVEFILTERS` incl. key and sortBy columns); repeated tuples become `VAR`s. A text label next to
  numbers (`CASE`/`IIF` returning "NA" or a number) -> `BLANK()`, the measure stays numeric (no variant).
- ByAccount measures on a parent-child account dimension with unary operators -> signed rollup (`<Parent> Sign
  NN` columns + `SUMX` over accounts; member = deepest common ancestor in the filter context); original measure
  kept as hidden `<name> Base`.
  Custom rollup formulas live in the data: run `check_sql.py` (translates them into `sql-checks.json`), then
  `convert` again with the same `--out` to apply them.
- Calculated members on other dimensions -> calculation group `<Hierarchy> Calculations`; conditional
  `FORMAT_STRING` -> `formatStringDefinition` of the item.
- Named sets: static -> boolean calculated column; dynamic `TopCount`/`Filter` -> flag measure (visual filter = 1);
  parent-child member list -> calculated table; `DrillDownMember` -> report (C).
- SCOPE value assignments (`md2tab/mdx_scope.py`): every assignment on a stored measure becomes a hidden step
  measure (`<M> Base` = stored aggregation, `<M> Step n`, the visible measure = last step), so script order is kept.
  Granularity = the attributes the (nested, intersected) SCOPE names: at it the expression, above it the cells at
  that granularity re-aggregated with the measure's aggregate function (SUMX/MAXX over key+caption columns), below it
  (the filter covers only part of a grain member, e.g. some days of a month) the previous step. THIS / the cell itself
  = previous step; other measures = their final values. FREEZE -> frozen cells return the step before it. A
  dimension whose members carry no data except the default member (confirmed by `check_sql.py`) becomes a
  calculation group of the same name (time utility dimension: Prior Year, YTD, variances). Refused with the reason
  (C): reads of the assigned measure through navigation or inside its own subcube (recursive in MD), reads of cells a
  later assignment changes, member ranges, FREEZE/assignments that would also hit the utility members, non-additive
  re-aggregation. Measured MD rules and the validation: `docs/validation-scope-demo.md`, cases SC10-SC22.
  `FORMAT_STRING(This)` alone -> dynamic format string. Assignments on calculated measures override them only at
  the subcube's granularity (MD does not aggregate calculated members).
- Calculated measures inside utility items (MD assigns stored measures; calculated members follow their formula):
  above an item's granularity the formula is expanded with each stored measure replaced by the item's expression for
  it; at the granularity and in items without one, the item applies per cell. Calculated measures that navigate time
  themselves return BLANK() under period-to-date items (task).
- Whole script: `cli.py analyze` lists every statement in order with what it writes and reads; a statement that
  reads a measure which is not converted is `blocked` (C), and the converted model marks such measures
  `MD2TAB_Status = blocked` instead of shipping wrong numbers. Stored measures with refused assignments are read with
  a note. Deterministic tuple translations are replaced by the mapping layer's (related attributes overwritten).
- Known limits to check on a real cube (reported, not hidden): step measures iterate the SCOPE grain members
  (SUMX over month x product etc.) and expanded utility items grow with the number of calculated measures (items
  over 2 MB of DAX are refused) - measure query times before go-live; a date filter put directly on the hidden marked
  date column counts as a period selection; ParallelPeriod outside the calendar is BLANK only inside items.
- Validate a whole script the way `tools/run_scope_demo.ps1` does for the synthetic demo: convert, `check_sql.py`,
  convert again, deploy both engines, then compare every converted measure cell by cell with a reason per difference
  (`tools/validate_scope.py` is the template for a customer cube).
- KPIs -> `kpi` on the value measure + hidden `<KPI> Goal` measure.
- Never guesses: fiscal year end, role-playing dimensions on inactive relationships, discretized member names,
  expressions that depend on the cell's current measure are refused with the reason.
- Analyse without converting: `python md2tab/cli.py analyze <md_project> --out out/<name> [--fiscal-year-end 6/30]`
  -> `mdx-mapping.md/.json` (every MDX script object and KPI, class, target, DAX, notes).
- Cases with expected DAX, reasons and semantic differences: `docs/mdx-dax-mapping-cases.md`
  (`python tests/test_mdx_map.py`, `--update` to refresh after a reviewed change).
- Numbers for navigation patterns, KPIs and sets: `python tools/validate_patterns.py --md ... --tab ...`
  (full level chains, KPIValue/Goal/Status, set member lists) -> `pattern-validation.md`; every difference must
  have an entry in its `EXPLAINED` list or be fixed.

## Resolving work items (conversion-report.md)
Work in this order; after each batch re-run TOM validation, deploy and `compare.py`.

| status | what to do |
|---|---|
| `placeholder` measure (`BLANK()`) | Translate the MDX in annotation `MD_MDX` to DAX. Use `references/mdx-to-dax-patterns.md` and `docs/analysis/aw-ee-mdx-mapping.md`. Keep `MD_MDX`; set `MD2TAB_Status = agent`. |
| `pattern` (MD2TAB_Status) | Generated by the mapping layer (class B). Validate with `validate_patterns.py` / `compare.py`; read the notes in the report item for the known semantic differences. |
| `review` | Generated but semantics may differ (SCOPE-affected measures, non-key granularity, parent-child depth). Check with `compare.py`, adjust DAX. |
| `manual` B | Implement the suggested pattern (many-to-many via CROSSFILTER, discretization bands, KPIs, dynamic format strings, drillthrough -> `detailRowsDefinition`, translations -> cultures). |
| `manual` C | Do **not** invent behavior. Write the decision needed into the hand-off (SCOPE/FREEZE allocations, ByAccount, unary operators/custom rollups, currency conversion, cell security, default members, writeback, actions). Propose the pattern and the cost. |

Rules:
- Never silently drop an object. Every MD object must end as converted, placeholder, or a hand-off item.
- Do not change a deterministic `converted` item unless `compare.py` shows a real `fail`.
- Security: untranslatable dimension security stays `FALSE()` (deny-all) until a human signs off.
- MD default members and `IsAggregatable=false` change unfiltered totals - always surface them to the human.
- Report any number difference you cannot explain; "known-gap" requires a matching report item.

## Lessons from the first agent run (AW Enterprise placeholders)
- `compare.py` slices by one attribute at a time. Ratio-to-parent / `.Parent` / `.Level.Ordinal` measures
  show false `fail`s there - verify them with a query over the full hierarchy level chain
  (MDX `[Product].[Product Categories].[Subcategory].MEMBERS` vs DAX `SUMMARIZECOLUMNS(Category, Subcategory, ...)`).
- A key member of a **parent-child** hierarchy (`[Account].[Accounts].[Account Level 03].&[58]`) means the member
  **and its descendants**: use `PATHCONTAINS('Account'[Accounts Path], 58)`, not `'Account'[AccountKey] = 58`.
- MDX `CASE WHEN ...Level.Ordinal = 0 THEN 1` returns 1 even when the measure is empty - reproduce literally,
  do not "improve" semantics without checking the MD engine.
- Cross-hierarchy `CurrentMember` (e.g. a Fiscal-hierarchy calc queried by Calendar attributes) has no clean DAX
  equivalent - report it, don't force it.

## Semantics to keep in mind (most frequent traps)
- Role-playing dimensions: one table + inactive relationships (`USERELATIONSHIP`); duplicate the table if users need two roles at once.
- Non-key granularity (e.g. quotas by quarter): many-to-many relationship on the attribute key + generated guard
  (`IF(ISFILTERED(below-grain columns), BLANK(), ...)` when `IgnoreUnrelatedDimensions=false`).
- MD partitions define the data: they are converted 1:1 to Tabular partitions (same queries).
- Dimensions are read with `SELECT DISTINCT` (MD KeyDuplicate tolerance); sorting uses `MIN(key) OVER (PARTITION BY name)`.
- Parent-child -> `PATH` + level columns (depth from data). Unary operators + - ~ and custom rollup formulas on an
  account dimension (ByAccount measures) are a B pattern (signed rollup); weights, * / and other dimensions are C.
- Semi-additive (LastChild, LastNonEmpty, AverageOfChildren...) use the time dimension date column; verify with data.

## Deliverables to hand back
1. `tmdl/` folder (open in Tabular Editor / VS Code, deploy to AS/Power BI, or wrap into PBIP).
2. `conversion-report.md` updated with resolved items.
3. `validation-report.md` with zero unexplained `fail`.
4. Hand-off list of C items with a recommended pattern per item.
