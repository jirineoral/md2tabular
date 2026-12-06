# MDX -> DAX Cookbook (SSAS Multidimensional -> the converter's Tabular/TMDL output)

Agent-oriented reference for translating MDX Script calculated members from an MD cube into DAX
in a Tabular model produced by the `md2tab` converter. Companion to `docs/analysis/aw-ee-mdx-mapping.md`
(45-statement AW inventory + traps) and `docs/feature-mapping.md` (full MD->Tabular catalogue) —
read those for the "why"; this file is the "how", template by template. Automation classes (same
as elsewhere): **A** deterministic, **B** pattern + judgment, **C** manual redesign / no DAX equivalent.

---

## 1. Mapping conventions: MDX reference -> the converted model

The converter emits one Tabular table per MD dimension (its name = the MD dimension name, e.g.
`Account`, `Product`, `Date`). Columns are named after the MD attribute; key columns are hidden and
named `<Attribute> Key` (or the DSV source key column name, e.g. `AccountKey`, `DateKey`).
Hierarchies keep their MD names/levels verbatim. Placeholder measures carry `annotation MD_MDX =
<original expression>` and `annotation MD2TAB_Status = placeholder`.

| MDX reference | Converted model | Notes |
|---|---|---|
| `[Measures].[X]` | `[X]` (DAX measure reference) | Same table as the MD measure group unless it was merged; check `annotation MD_MeasureGroup`. |
| `[Dim].[Attribute].[Attribute].Members` | `'Table'[Column]` / `VALUES('Table'[Column])` | Attribute hierarchy == plain column. |
| `[Dim].[Hierarchy].[Level]` | `hierarchy 'Hierarchy'` level column, e.g. `'Product Category'[Category]` for `[Product].[Product Categories].[Category]` | Level->column map is in the table's `hierarchy` block (see `Product.tmdl`: `Product Categories` -> `Category`/`Subcategory`/`Product`). |
| `[Dim].[Attr].&[key]` | `'Table'[KeyColumn] = <key>` | Use the hidden key column, not the display column, for exact-member filters (`CALCULATE(..., 'Account'[AccountKey] = 58)`), unless the reference is a parent-child path node — then use `PATHCONTAINS` (see §2.7 / T1 in the inventory). |
| `.CurrentMember` | Implicit filter context | Read the single selected value with `SELECTEDVALUE('Table'[Column])`; test "is this level in scope" with `ISINSCOPE('Table'[Column])`. |
| `.Properties("X")` (member property) | Ordinary column on the same table | e.g. `Properties("Account Type")` -> `'Account'[Account Type]`. |
| `[Measures].CurrentMember` | `SELECTEDMEASURE()` | Only valid inside a calculation group item. |

### Role-playing dimensions (one physical table, several logical roles)

MD role-playing dimensions (e.g. `Order Date`, `Ship Date`, `Due Date` all pointing at the `Date`
dimension) become **one Tabular table** (`Date`) with **one active relationship** and the other
roles as **inactive relationships**, exactly as emitted in `relationships.tmdl`:

```
relationship ...  fromColumn: 'Internet Sales'.OrderDateKey   toColumn: Date.DateKey   -- active
relationship ...  fromColumn: 'Internet Sales'.ShipDateKey    toColumn: Date.DateKey   isActive: false
relationship ...  fromColumn: 'Internet Sales'.DueDateKey     toColumn: Date.DateKey   isActive: false
```

Every MDX calculation expressed in MD against `[Ship Date]`/`[Delivery Date]` as if it were an
independent dimension must be rewritten with `USERELATIONSHIP`:

```dax
Internet Sales Amount (Ship Date) =
CALCULATE ( [Internet Sales Amount], USERELATIONSHIP ( 'Internet Sales'[ShipDateKey], 'Date'[DateKey] ) )
```

If a report needs Order Date and Ship Date filterable **at the same time**, `USERELATIONSHIP`
alone can't do it — duplicate the `Date` table (`Ship Date`) with an active relationship instead,
decided per-report, not globally (duplicating every role by default bloats the model for no
benefit in the common single-active-role case).

`Source Currency`/`Destination Currency` here are *not* role-playing — separate dimensions with
different keys, don't conflate the two.

---

## 2. Pattern catalogue

Each entry: MDX idiom -> DAX template -> caveats. Cross-refs to the AW inventory statement numbers
(`#n`) and traps (`Tn`) where a worked example exists.

### 2.1 Arithmetic, IIF, IsEmpty, DIVIDE guards

Plain arithmetic between measures converts 1:1 (converter already does this — class A, statements
#4, #6, #7, #11-14, #17-19, #30-31 in the inventory). The only recurring judgment call is division:

| MDX | DAX |
|---|---|
| `[A] / [B]` | `CONVERT([A], DOUBLE) / [B]` — keep `/` (design decision D15). Learn: MDX `x / empty` = infinity, DAX `5/BLANK` = Infinity, `BLANK/BLANK` = BLANK in both; `DIVIDE` would turn MD's infinity into BLANK. (Corrected 2026-10-21: the earlier "DAX raises on 0/BLANK" was wrong.) |
| `IIf(IsEmpty([B]), Null, [A]/[B])` | `DIVIDE([A], [B])` — this guard is exactly DIVIDE's blank-denominator behaviour |
| `IIf(<cond>, <a>, <b>)` | `IF(<cond>, <a>, <b>)` |
| `IsEmpty(tuple)` | `ISBLANK(<the equivalent DAX expression evaluated as a scalar>)` — a tuple's emptiness in MDX becomes "does this CALCULATE/variable return BLANK" in DAX |

Caveat: MDX `IsEmpty` on a tuple with an explicit member (e.g. `(PrevMember, [Measures].[X])`)
tests the *cell*, not a variable — replicate by computing that exact cell as a DAX `VAR` first
(`VAR PriorVal = CALCULATE(...)`), then `ISBLANK(PriorVal)`. Don't test `ISBLANK` on the *current*
context measure when the MDX tested a *different* tuple.

### 2.2 Tuples with slicers -> CALCULATE + filter

An MDX tuple `( [Dim].[Attr].&[key], [Measures].[X] )` evaluates `[X]` as if `[Dim].[Attr]` were
sliced to that one member, ignoring whatever the query actually had on that axis. The direct DAX
translation is always `CALCULATE([X], <filter>)`, because `CALCULATE` replaces filter context on
the referenced column(s) the same way an MDX tuple overrides the current coordinate on that axis:

```dax
CALCULATE ( [X], 'Table'[Column] = <value> )          -- single member, key-column preferred
CALCULATE ( [X], TREATAS ( {<value>}, 'Table'[Column] ) )   -- when value comes from a variable/table
```

For a tuple that names a member on a hierarchy level several tables away (snowflake), filter the
table that actually owns that column (`'Product Category'[Category] = "Bikes"`), not `Product`.

### 2.3 Root() / All member -> REMOVEFILTERS

`Root(Dim)` / the "All" member ignores the current filter on the whole dimension, across every
physical table that dimension spans (snowflake-aware):

```dax
DIVIDE ( [Internet Sales Amount],
  CALCULATE ( [Internet Sales Amount], REMOVEFILTERS('Product'), REMOVEFILTERS('Product Subcategory'), REMOVEFILTERS('Product Category') ) )
```

List **every** table of the snowflake, not just the one the current visual happens to filter —
this is the #8/#15/#33 pattern in the inventory (class A, converter auto-generates this once it
knows the dimension's table list from the `.dim` file).

### 2.4 `.CurrentMember.Level.Ordinal` / ratio-to-parent -> ISINSCOPE ladder

> **Implemented in `md2tab/mdx_map.py` (default since 2026-10-22):** each level flag is
> `ISINSCOPE(c) || (ISFILTERED(c) && HASONEVALUE(c))`, so one member picked in a slicer or page filter counts as the
> current member (MDX WHERE behaviour). Trade-offs: a multi-select is treated as the level above; a value left only
> by cross-filtering another column is not a current member. `--current-member grouping` keeps plain `ISINSCOPE`.

MDX `Case When Hier.CurrentMember.Level.Ordinal = 0 Then 1 Else [X] / (Hier.CurrentMember.Parent, [X]) End`
has no single DAX construct — build a `SWITCH(TRUE(), ...)` ladder with one branch **per real
level of the Tabular user hierarchy**, ordered most-granular first, each branch removing filters
on that level's column and everything below it:

```dax
Internet Ratio to Parent Product =
VAR CurrentSales = [Internet Sales Amount]
RETURN
SWITCH (
    TRUE (),
    ISINSCOPE ( 'Product'[Product] ),             DIVIDE ( CurrentSales, CALCULATE ( [Internet Sales Amount], REMOVEFILTERS ( 'Product' ) ) ),
    ISINSCOPE ( 'Product Subcategory'[Subcategory] ), DIVIDE ( CurrentSales, CALCULATE ( [Internet Sales Amount], REMOVEFILTERS ( 'Product Subcategory' ), REMOVEFILTERS ( 'Product' ) ) ),
    ISINSCOPE ( 'Product Category'[Category] ),       DIVIDE ( CurrentSales, CALCULATE ( [Internet Sales Amount], REMOVEFILTERS ( 'Product Category' ), REMOVEFILTERS ( 'Product Subcategory' ), REMOVEFILTERS ( 'Product' ) ) ),
    1
)
```

Get the level->column map for `<Hier>` from the table's `hierarchy` block in the emitted TMDL
(e.g. `Product.tmdl`'s `hierarchy 'Product Categories'`), never guess it — a snowflaked hierarchy
spans several physical tables and `REMOVEFILTERS` must list exactly the tables at and below the
current level. Class B — converter proposes the ladder, human/agent confirms level order and the
"top of hierarchy" default (`1` here, sometimes `BLANK()`).

### 2.5 ParallelPeriod / PrevMember / Lag

> **Implemented in `md2tab/mdx_map.py` (default since 2026-10-22):** PrevMember/Lag/NextMember/Lead and
> ParallelPeriod -> `DATEADD` by the level's period (not `PARALLELPERIOD`, which returns whole periods; ParallelPeriod
> behind a level gate), YTD/PeriodsToDate -> `DATESYTD/QTD/MTD`: readable standard time intelligence on the calendar
> year. Where the cube's period attributes disagree with the dates (AdventureWorksDW2022 labels Jan-Jun 2011 as
> FY 2010), the numbers on that hierarchy differ from the cube; `--time-shift positional` (opt-in) navigates by
> position in hierarchy order and matches exactly. Worked cases: `docs/mdx-dax-mapping-cases.md` (CM09-CM13, CM26).

| MDX | DAX (calendar-hierarchy, contiguous marked date table) |
|---|---|
| `ParallelPeriod([Date].[Calendar].[Calendar Year], 1, CurrentMember)` | `CALCULATE([X], SAMEPERIODLASTYEAR('Date'[Date]))` |
| `ParallelPeriod(..., n, ...)` generic n-period offset | `CALCULATE([X], DATEADD('Date'[Date], -n, MONTH \| QUARTER \| YEAR))` (pick the granularity matching the MDX level) |
| `.PrevMember` at Month level | `CALCULATE([X], PREVIOUSMONTH('Date'[Date]))` or `DATEADD('Date'[Date], -1, MONTH)` |
| `.PrevMember` at Quarter/Year level | `PREVIOUSQUARTER`/`PREVIOUSYEAR`, or `DATEADD(..., -1, QUARTER\|YEAR)` |

**Fiscal calendars need a different approach.** `PARALLELPERIOD`, `SAMEPERIODLASTYEAR`,
`PREVIOUSMONTH`/`PREVIOUSQUARTER`/`PREVIOUSYEAR` all require a date table marked
`dataCategory: Time` on the **calendar** date column and walk Gregorian year/quarter/month
boundaries. AW's `Date.Fiscal` hierarchy starts the year on **July 1** (T4 in the inventory) —
`DATEADD` with `YEAR` still works for whole-year offsets (shifts every date by 12 months, lands on
the same fiscal position), but is **wrong at quarter/month boundaries** not aligned to Jan 1, and
`PARALLELPERIOD`/`PREVIOUSQUARTER` are calendar-only. For fiscal-quarter/month "previous period",
build an explicit offset column instead (`'Date'[Fiscal Period Key] - 1` self-lookup) — flag
**uncertain, verify** until validated with `compare.py` against the MD baseline. Statement #10
(`Growth in Customer Base`) and #35/#38 (quota `ParallelPeriod`) are exactly this trap.

### 2.6 PeriodsToDate / YTD / QTD / MTD

```dax
Internet Sales YTD = TOTALYTD ( [Internet Sales Amount], 'Date'[Date] )
Internet Sales YTD (fiscal) = TOTALYTD ( [Internet Sales Amount], 'Date'[Date], "6/30" )   -- AW fiscal year end
Internet Sales QTD = TOTALQTD ( [Internet Sales Amount], 'Date'[Date] )
Internet Sales MTD = TOTALMTD ( [Internet Sales Amount], 'Date'[Date] )
```

`TOTALYTD`'s optional third argument is the **fiscal year-end date** (`"MM/DD"`) — the one
built-in DAX time-intelligence function with native fiscal support; prefer it over a hand-rolled
fiscal YTD. `TOTALQTD`/`TOTALMTD` have no such parameter — for fiscal quarter/month-to-date, back
to the custom offset-column approach of §2.5.

### 2.7 Aggregate/Sum over sets; Descendants/Children/Ancestor

| MDX | DAX |
|---|---|
| `Sum(<set>, <expr>)` / `Aggregate(<set>, <expr>)` | `SUMX(<table or FILTER(...)>, <expr>)` — `Aggregate` respects each measure's own `AggregateFunction`; for anything but plain Sum, branch per measure (see §2.16 ByAccount) |
| `<Hier>.CurrentMember.Children` | Child-level column of a natural hierarchy: next level down; for parent-child, `FILTER(Account, 'Account'[Accounts Parent Key] = <currentkey>)` |
| `Descendants(member, , Self_And_After)` | `FILTER ( ALL ( 'Account' ), PATHCONTAINS ( 'Account'[Accounts Path], <memberkey> ) )` — needs the `PATH()` column the converter already builds (see `Account.tmdl`: `'Accounts Path' = PATH('Account'[AccountKey], 'Account'[Accounts Parent Key])`) |
| `Ancestor(member, <level>)` | The corresponding higher `'Account'[Account Level 0N]` column already materialized by the converter, or `PATHITEM('Account'[Accounts Path], n, INTEGER)` for a dynamic level |

Parent-child in the converter's output is **naturalized**: the converter emits `Accounts Path` (`PATH`),
`Accounts Depth` (`PATHLENGTH`), and fixed `Account Level 01..06` columns (one `LOOKUPVALUE` chain
per level, see `Account.tmdl`). Any MDX `Descendants`/`Ancestor`/level-key reference against the
`Accounts` parent-child hierarchy should resolve against these columns, not be re-derived. See T1
in the inventory for why sign (`UnaryOperatorColumn`) still needs separate handling (§2.17).

### 2.8 NonEmpty / Filter / TopCount / Rank

| MDX | DAX |
|---|---|
| `Filter(<set>, <condition>)` | `FILTER ( VALUES ( 'Table'[Col] ), <condition> )` |
| `NonEmpty(<set>, <measure>)` | Usually a no-op in DAX — VertiPaq's storage engine already prunes blank rows from iterators/visuals; don't emit anything (class A, "dropped — automatic in Tabular"; see feature-mapping §5, `NON_EMPTY_BEHAVIOR` row) |
| `TopCount(<set>, N, <measure>)` (static, for a calculated table) | `TOPN ( N, <table>, <measure> )` — recomputed only at **refresh**, not per query; see T6 |
| "Top N" as a *live*, per-query-dynamic report filter (the common intent) | `RANKX ( ALLSELECTED ( 'Table'[Col] ), <measure> ) <= N` used as a visual-level filter measure, not a stored set |
| `Rank(<member>, <set>, <measure>)` | `RANKX ( <table/ALLSELECTED>, <measure> )` |
| `WINDOW(...)` (2019+ MDX, less common in classic scripts) | `WINDOW ( n1, ..., n2, ..., <table>, ORDERBY(<measure>, DESC) )` when the intent is "N-th to M-th ranked rows" |

MD `TopCount`-based **dynamic sets** (`CREATE DYNAMIC SET`, statements #20-#21 in the inventory)
have **no persisted Tabular equivalent** — always redesign as the `RANKX`/`ALLSELECTED` flag
measure above, never as a calculated table, unless the business genuinely accepts "recomputed on
refresh" semantics.

### 2.9 Exists (semi-join)

`Exists(SetA, SetB)` — members of `SetA` with at least one related row matching `SetB` — becomes a
`FILTER` over `VALUES` testing a `CALCULATE`d condition:

```dax
-- Exists( [Product].[Model Name].Members, Filter( [Product].[Start Date].Members, ... = #2011-07-01# ) )
New Product Models FY 2011 =
FILTER ( VALUES ( 'Product'[Model Name] ), CALCULATE ( MIN ( 'Product'[Start Date] ) ) = DATE ( 2011, 7, 1 ) )
```

When the condition attribute lives on the same physical table as the set attribute (the common
case), this flattens to a direct column comparison (class A, rule 12, inventory §3). When it lives
on a different, related table, resolve the join path with `CALCULATE`/`RELATED` before flagging B.

### 2.10 CASE WHEN -> SWITCH(TRUE())

```mdx
Case
  When <cond1> Then <r1>
  When <cond2> Then <r2>
  Else <r3>
End
```
->
```dax
SWITCH ( TRUE (), <cond1>, <r1>, <cond2>, <r2>, <r3> )
```
Direct, mechanical (class A once each `<cond>`/`<result>` sub-expression is itself translated).
Watch for **mixed return types** across branches (text in one branch, number in another) — see
§2.20 / Trap T7: this breaks DAX implicit totals and should usually be narrowed to a display-only
format-string trick instead of a literally mixed-type measure.

### 2.11 IIF on member identity (IS) -> SELECTEDVALUE / ISINSCOPE

```mdx
IIf ( [Scenario].[Scenario].CurrentMember IS [Scenario].[Scenario].[Actual], <a>, <b> )
```
->
```dax
IF ( SELECTEDVALUE ( 'Scenario'[Scenario] ) = "Actual", <a>, <b> )
```
Inside a **calculation group** item this instead becomes a `CALCULATE(SELECTEDMEASURE(), 'Scenario'[Scenario] = "Actual")`
pull, not an `IF` — see §2.14.

### 2.12 String functions

Mechanical, 1:1: `Format(x,"...")` -> `FORMAT(x,"...")`, `Left`/`Right`/`Mid` -> `LEFT`/`RIGHT`/`MID`,
`InStr` -> `SEARCH`/`FIND`, `LCase`/`UCase` -> `LOWER`/`UPPER`, `Trim` -> `TRIM`, `VBA!Abs` ->
`ABS()` (class A). `MID`/`FIND` are 1-based in both VBA and DAX — no reindexing needed.

### 2.13 FORMAT_STRING expressions -> formatStringDefinition

A static MDX `Format_String = "Currency"` -> the TMDL `measure` block's `formatString:` property
(`"Currency"` -> `\$#,0.00;(\$#,0.00);\$#,0.00`, `"Percent"` -> `0.00%`, else copy verbatim — MDX
and TOM format-string syntax are compatible for the common masks). A **conditional** MDX
`Format_String(This) = ...` inside a `SCOPE` (statements #39, #42, #44) needs a **dynamic format
string** instead (TOM/Power BI Desktop):

```dax
Amount format string expr =
VAR IsNonCurrencyAccount = SELECTEDVALUE ( 'Account'[AccountKey] ) IN { 96, 97, 99 }
    || PATHCONTAINS ( SELECTEDVALUE ( 'Account'[Accounts Path] ), "|96|" )   -- and 97/99 ancestors
RETURN IF ( IsNonCurrencyAccount, "#,#", "\$#,0.00;(\$#,0.00)" )
```
Set this as the measure's Format String Expression, not a literal `formatString:`. Class B — read
the guarding condition (which accounts, which descendants) off the actual `SCOPE` tuple.

### 2.14 Calculated members on non-measure dimensions -> Calculation Groups

MDX `CREATE MEMBER [Scenario].[Scenario].[Budget Variance] AS ...` (a calculated member that is
not on `[Measures]`) has **no Tabular equivalent** — only measures carry formulas in Tabular. The
target is a **Calculation Group** with one calculation item per calculated member, operating on
`SELECTEDMEASURE()`. Statements #41/#43 (`Budget Variance`, `Budget Variance %`) are the worked
example; T2 explains the modeling-paradigm shift (physical `Scenario` values and calc-group items
now coexist on what looks like the same axis — decide whether `Actual`/`Budget` stay as plain rows
or become calc-group items too, don't do both without a plan). TMDL skeleton (not emitted by the
converter — author by hand / Tabular Editor):

```tmdl
table 'Scenario Calc'
	column 'Scenario Calc'
		dataType: string
		sourceColumn: 'Scenario Calc'
		sortByColumn: Ordinal
		summarizeBy: none
	column Ordinal
		dataType: int64
		isHidden
		sourceColumn: Ordinal
		summarizeBy: none
	calculationGroup
		calculationItem Actual = CALCULATE ( SELECTEDMEASURE(), 'Scenario'[Scenario] = "Actual" )
		calculationItem Budget = CALCULATE ( SELECTEDMEASURE(), 'Scenario'[Scenario] = "Budget" )
		calculationItem 'Budget Variance' =
				VAR BudgetVal = CALCULATE ( SELECTEDMEASURE(), 'Scenario'[Scenario] = "Budget" )
				VAR ActualVal = CALCULATE ( SELECTEDMEASURE(), 'Scenario'[Scenario] = "Actual" )
				VAR IsExpOrLiab = SELECTEDVALUE ( 'Account'[Account Type] ) IN { "Expenditures", "Liabilities" }
				RETURN IF ( ISBLANK ( BudgetVal ), BLANK(), IF ( IsExpOrLiab, BudgetVal - ActualVal, ActualVal - BudgetVal ) )
	partition 'Scenario Calc' = calculationGroup
```
Class C for the decision (which members become calc items, whether the source dimension stays
browsable directly), class B for authoring each item once decided.

### 2.15 Named sets -> flag columns / field parameters

| MD named-set shape | DAX target |
|---|---|
| Explicit literal member list (`CREATE SET ... AS { m1, m2, ... }`), used to drive a fixed report layout/order | Static bridge table (`DATATABLE(...)`) with a `Sort Order` column, joined via `TREATAS`; or a **field parameter** if the set is meant for axis/measure selection in the report | 
| `Exists`/`Filter`-based static set (row-level test, no `TopCount`) | Calculated column / row-level flag on the source table (`'Reseller'[Large Reseller] = ...`) |
| `TopCount`/dynamic `Filter`-based set | See §2.8 — `RANKX` visual-filter measure, not a set |
| `DrillDownMember` (a specific expand-one-branch report layout) | No DAX/table equivalent — recreate as a report bookmark or a calculation-group item that conditionally shows one extra hierarchy level; drop from the model layer entirely |

Statements #23-#26, #28-#29, #40 in the inventory are the `Exists`/literal-list cases (class A —
the converter can auto-generate the flag column or `DATATABLE` once the set body is parsed).
Statement #27 (`DrillDownMember`) and #20-#22 (dynamic sets) are class C/B respectively — see T6,
T10.

### 2.16 SCOPE assignments -> calculation items or measure SWITCH, and when to push to ETL

> **Implemented in `md2tab/mdx_scope.py` (2026-10-22), measured on a synthetic MD cube
> (`tools/run_scope_demo.ps1`, `docs/validation-scope-demo.md`).** MD rules the converter reproduces:
> 1. The subcube's granularity = the attributes named with level members or member sets. Above it MD aggregates the
>    assigned cells (Sum/Count/Max/Min); below it cells keep their previous value; unnamed attributes are evaluated
>    per cell. Non-aggregatable attributes only restrict.
> 2. A nested SCOPE that names an attribute resets the outer restrictions on the attributes below it (a year inside a
>    month scope = year granularity, months untouched) - the MDX attribute overwrite.
> 3. Inside the expression, other measures and other cells are read at the final state of the script; THIS / the
>    cell itself is the previous pass; overlapping assignments: the later wins.
> 4. FREEZE keeps its cells at their value from before the statement.
> 5. A FREEZE or a later assignment that does not name the default member of a utility (shell) dimension also pins or
>    overwrites the utility members (time calculations) of those cells.
>
> DAX: per stored measure a chain of hidden step measures; per step
> `IF(<below granularity> || NOT <cell conditions>, [previous step], SUMX(<grain members>, CALCULATE(IF(<row
> conditions>, <expr>, [previous step]))))`. "Below granularity" in DAX = the filter context covers only part of the
> rows of a grain member (DAX has no member levels; time intelligence filters dates). Known limits shown in the
> validation: a period-to-date ending exactly on a month/year end equals the period itself; 0/0 is BLANK, not NaN.
> The decision tree below stays the guide for what the converter refuses.

Decision tree for any `SCOPE (...) ; This = ... ; End Scope ;` block:

1. **Variant-calculation toggle** (budget/actual, currency override, "displays differently
   depending on which member is selected", no ordering dependency on other `SCOPE` blocks) ->
   **Calculation group item** (§2.14) or a guarded measure `SWITCH(TRUE(), ISINSCOPE(...), ...,
   default)` (§2.4 pattern, reused for scope guards).
2. **Depends on `FREEZE` or on another `SCOPE` block's result** (multi-pass allocation, e.g.
   statements #35-#38 quota allocation) -> **no DAX equivalent.** DAX has no ordered, stateful
   multi-pass evaluation — every measure evaluates independently per query. Move the computation
   into ETL (Power Query/dbt), materialize the allocated values as ordinary fact rows. This is the
   single most common "toolkit cannot finish this automatically" case — see T3.
3. **Cell-property assignment** (`Format_String(This) =`, `Back_Color =`, a literal value override
   like `= "NA"`) -> dynamic format string (§2.13) or a report-level conditional formatting measure
   (§2.20/T8), never a value change to the underlying numeric measure unless the business
   explicitly accepts the semantic narrowing (T7).

Always extract the scope tuple and the `This=`/property assignment text verbatim into the
hand-off item (rule 14, inventory §3) even when routing to ETL — the human implementing the ETL
job needs the original MDX logic, not just "class C, see report".

### 2.17 Semi-additive LastNonEmpty / LastChild / AverageOfChildren

| MD `AggregateFunction` | DAX |
|---|---|
| `LastChild` | `CALCULATE([X], LASTDATE('Date'[Date]))` or `CLOSINGBALANCEMONTH`/`QUARTER`/`YEAR` |
| `FirstChild` | `CALCULATE([X], FIRSTDATE('Date'[Date]))` or `OPENINGBALANCEMONTH`/... |
| `LastNonEmpty` | `CALCULATE ( SUM('Fact'[Amount]), LASTNONBLANK('Date'[Date], CALCULATE(COUNTROWS('Fact'))) )` |
| `FirstNonEmpty` | `FIRSTNONBLANK`/`FIRSTNONBLANKVALUE` mirror |
| `AverageOfChildren` | `AVERAGEX(VALUES(<child-grain column>), [X])` |

Caveat (daxpatterns.com/SQLBI, feature-mapping §4): MD evaluates `LastNonEmpty` **per member of the
relevant granularity attribute independently** (per account, per store), then rolls up. A bare
`LASTNONBLANK` on the date table alone, without iterating the grain too, can silently pick the
wrong "last date" once aggregated higher. If the measure has a natural per-entity grain (e.g.
per-account balance), wrap in `SUMX` over that grain:

```dax
Ending Balance =
SUMX ( VALUES ( Account[AccountKey] ),
    CALCULATE ( SUM ( Balances[Balance] ), LASTNONBLANK ( 'Date'[Date], CALCULATE ( COUNTROWS ( Balances ) ) ) ) )
```

### 2.18 ByAccount -> SWITCH on account type column

```dax
Amount =
SWITCH (
    TRUE (),
    SELECTEDVALUE ( 'Account'[Account Type] ) = "Balance Sheet", [Ending Balance],
    SELECTEDVALUE ( 'Account'[Account Type] ) = "Profit and Loss", SUM ( Fact[Amount] ),
    SUM ( Fact[Amount] )
)
```
Only correct when a **single** account type is in filter context. A report totaling across mixed
account types needs `SUMX` iterating account-by-account with the right per-account aggregation
inside — materially more expensive, validate against the MD baseline (`compare.py`). Class C — the
account-type-to-aggregation mapping must be reconstructed from the source Account dimension.

### 2.19 Unary operators in parent-child (SQLBI signed-path pattern)

`UnaryOperatorColumn` (+/-/*/~) changes how a child rolls up into its parent — a naive `SUM` over
the naturalized `PATH` hierarchy (§2.7) produces **wrong subtotals** for any account that isn't a
plain `+`. Use the recursive/iterative sign-aware pattern from SQLBI's parent-child DAX Patterns
article (verify exact formulation against `daxpatterns.com` before shipping): store the unary
operator per row, then for a given ancestor sum leaf `Amount` weighted by the resolved sign along
each leaf's path, via a helper measure walking `PATHITEM`s and multiplying signs. Not a mechanical
translation — treat every account hierarchy with a non-trivial `UnaryOperatorColumn` as mandatory
manual DAX-authoring, validated at every rollup level, not just the leaves (T1). Class C.

### 2.20 Currency conversion

Use the SQLBI/daxpatterns.com currency-conversion pattern (rate table + `SUMX`/`CALCULATE` over
the correct currency+date grain — see the three canonical scenarios at
[daxpatterns.com/currency-conversion](https://www.daxpatterns.com/currency-conversion/) and
[SQLBI's DAX Patterns book chapter](https://www.sqlbi.com/p/dax-patterns-currency-conversion/)).
Aggregate amounts by currency+rate **before** applying the rate, not row-by-row, for performance.
Validate specifically at exchange-rate **effective-date boundaries** (daily vs. monthly rate
granularity is a common source of rounding mismatches against the MD baseline) — class B.

### 2.21 Many-to-many (CROSSFILTER / bidirectional bridge)

MD `MeasureGroupDimension` type Many-to-Many (e.g. `Sales Reasons` bridging `Internet Sales` and
`Sales Reason`) is already emitted as a bridge table with `crossFilteringBehavior: bothDirections`
(`relationships.tmdl`, `Sales Reasons` -> `Internet Sales`). No DAX needed for the relationship
itself; the caveat is **double counting** wherever a measure sums an amount on the "many" side
filtered through the bridge — re-validate totals with `compare.py`, and if bidirectional filtering
creates an **ambiguous filter path** with another bidirectional relationship, replace it with an
explicit `CALCULATE`/`SUMMARIZE`/`TREATAS` pattern instead (SQLBI: "Different options to model
many-to-many relationships"). Class B.

---

## 3. How to verify

Every translated measure must be proven equivalent against the source MD cube before it leaves
`placeholder`/`review` status — "looks plausible" is not sufficient (see feature-mapping §11 for
the full validation strategy; this section is the quick recipe for one measure at a time).

### 3.1 Run the same query shape on both engines

MD side (MDX, against the deployed original cube — `tools/deploy_md.py`):
`SELECT { [Measures].[Internet Sales Amount], [Measures].[Internet Ratio to Parent Product] } ON 0,
NON EMPTY [Product].[Product Categories].[Category].Members ON 1 FROM [Adventure Works]`

Tabular side (DAX, against the converted model — `tools/deploy.py`):
```dax
EVALUATE
SUMMARIZECOLUMNS (
    'Product Category'[Category],
    "Internet Sales Amount", [Internet Sales Amount],
    "Internet Ratio to Parent Product", [Internet Ratio to Parent Product]
)
```

`md2tab/compare.py` automates exactly this pairing (every converted measure x every related
attribute) and classifies each cell `pass`/`fail`/`known-gap`/`grain`. Use it instead of
hand-comparing once more than a couple of measures are involved; the manual pair above is for
isolating a single `fail` the automated pass already flagged.

### 3.2 Typical reasons for differences

| Symptom | Cause | Fix / check |
|---|---|---|
| Grand total differs from an unfiltered MDX query | MD `Attribute/DefaultMember` (e.g. Scenario default `Actual`) silently slices every unfiltered query; DAX has no equivalent, unfiltered = sum over all members. Top-3 cause of "numbers don't match" (feature-mapping §1.2). | Slice the DAX query the same way the default member would, before concluding it's a bug. |
| Repeated total where MD showed blank, or vice versa | `IgnoreUnrelatedDimensions` (e.g. `Sales Amount Quota` by `Customer`, no grain). MD default `true` repeats the higher-grain total; `false` blanks it. | Add `IF(ISFILTERED(<below-grain cols>), BLANK(), ...)` guard to reproduce `false` (see SKILL.md's non-key-granularity note). |
| `NON EMPTY` rows differ | `NON_EMPTY_BEHAVIOR` was sometimes set in MD to *fix* an incorrect result, not just for speed. | Re-check with an explicit `KEEPFILTERS`/row-count filter rather than assuming VertiPaq's automatic blank-elimination matches. |
| `0` in DAX where MD shows blank | Additive `SUM`/`+` doesn't blank-propagate the way `DIVIDE` does. | Check every additive sub-expression, not just divisions. |
| Infinity / NaN in MD, BLANK in Tabular (or the reverse) | `DIVIDE(x,0)`/`DIVIDE(x,BLANK())` return `BLANK()`; MDX `x/empty` returns infinity, and so does DAX `/` (Learn: `5/BLANK` = Infinity). | Use `DIVIDE` only where the MDX guarded the denominator (§2.1, D15). |
| Fewer distinct rows in Tabular for one attribute (`compare.py` status `grain`) | MD tolerates duplicate keys across a composite key that Tabular's single-column relationship merges by display name (`annotation MD_CompositeKey`, see `Date.tmdl`'s `'Calendar Quarter Key'`). | Not a bug — inherent to the conversion. |
| Quarter/month-level mismatch | Fiscal vs. calendar time intelligence (§2.5/T4), the most common source. | Check which hierarchy (`Calendar` vs `Fiscal`) the original MDX walked before blaming the DAX formula. |

Record every explained difference as a `known-gap` in `validation-report.md` with a pointer to the
matching `conversion-report.md` item (B/C classification) — an unexplained `fail` is a conversion
bug to fix, not a gap to document (SKILL.md's rules section).
