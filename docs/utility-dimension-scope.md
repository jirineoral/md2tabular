# Members of a utility dimension: what a script fills (measured 2026-12-23)

A utility dimension carries data on its default member only; a script fills the other members (time calculations). The
converter turns it into a calculation group once `check_sql.py` confirms that from the data. This page says what MD
shows on those members, what a calculation item can reproduce, and what is refused.

`tools/freeze_probe.py`, variants `pv-none` and `us-*`, deploys short scripts on the scope-demo cube to both engines and
compares Quantity and Sales Amount (and `[Dbl]` = Quantity * 2 where a calculated measure matters) of version Actual on
all six `[Period View]` members, at the grand total and per region, store, product, year and quarter: 6 x 26 = 156 rows
(`pv-none`: 108, without quarters). "Before" is the converter at 5dae5d6, "after" the one with this change. `Q` is
Quantity, `S` is Sales Amount, `PV1` to `PV6` the members Current, Prior Year, YTD, Prior Year YTD, Var PY, Var PY %.

The totals and row counts of every run are in
[measurements/utility-dimension-2026-12-23.txt](measurements/utility-dimension-2026-12-23.txt); the per-level calendar
counts and the demo comparison below come from `tools/utility_recheck.py`.

## Two rules of MD

1. An assignment that names no utility member applies to **all** of them. `SCOPE(Q); THIS = 7` shows 7 on YTD and Var PY
   too. The converted items without an assignment were blank.
2. An assignment of a member fills only the measures its SCOPE names. `SCOPE(Q, PV2); THIS = PV1 * 2` leaves Sales
   Amount empty on Prior Year. The converted item applied the expression to every measure.

`pv-none` has both; it differed in 90 of 108 rows and is equal in all 108 now.

## Converted

Every variant below is equal in all rows after the change.

| variants | script | rows different before |
|---|---|---|
| `pv-none` | `Q = 7`; `Q, PV2 = PV1 * 2` | 90 of 108 |
| `us-item-only`, `-two-items`, `-item-number` | items on one measure, no constant | 24, 24, 26 |
| `us-both-measures` | one item on both measures | 0 |
| `us-every-then-one`, `-one-then-every`, `-every-measure`, `-item-minus` | items on every measure, with and without one measure on top | 128, 104, 104, 130 |
| `us-item-grain`, `-item-version`, `-item-reads-constant`, `-item-reads-item` | the constant 7 under items per store, on another version, reading another member | 128, 130, 130, 128 |
| `us-two-constants`, `-const-null`, `-part-then-seven`, `-item-null` | the last assignment of the whole measure decides | 104, 24, 128, 104 |
| `us-times-two`, `-half`, `-null-store` | expressions that are empty on the other members | 24, 24, 24 |
| `us-part-covered`, `-two-then-part`, `-seven-then-level` | a partial assignment that every member's own item overwrites | 120, 120, 120 |
| `us-item-store-only`, `-item-then-store`, `-item-later` | an item on one store; a member read before it is assigned | 17, 26, 48 |
| `us-ytd`, `-ytd-other`, `-parallel` | period to date of the constant (also equal per month and per day) and of another measure, prior period of the constant | 114, 126, 109 |
| `us-calc`, `-calc-every`, `-calc-plus`, `-calc-grain`, `-calc-whole` | calculated measures | 128, 104, 130, 128, 130 |
| `us-calc-member` | `[Dbl]` = `(Q, PV1) * 2` | the model did not deploy |

- The other members show the constant through `IF(ISSELECTEDMEASURE([Quantity]), SELECTEDMEASURE())`; an item with named
  measures is wrapped in `IF(ISSELECTEDMEASURE(<measures>), <expression>, <what the member showed before>)`.
- A member without an assignment on every measure: a calculated measure runs its formula on the transformed stored
  measures. One whose formula names its own utility member in everything it reads stays as it is.
- A formula that names a utility member by key now filters the caption column; a calculation group has no key column.

## Refused, with the reason in the report

The dimension then stays a plain table, and the conversion report has a row `utility dimension` / `manual` (or
`SCOPE assignments` / `manual` for a measure) with the exact reason.

| variant | MD | converter before | reason |
|---|---|---|---|
| `us-part` (`Q, store 1 = 5`) | 5 on YTD for the total, North and store 1 | blank | not a number or NULL for the whole measure |
| `us-plus-three` (`Q = S * 0 + 3`) | 3 on YTD | blank | the same |
| `us-reader` (`Q = 7`, `S = Q`), `us-reads-item` | S shows what Q shows on each member | blank (`us-reads-item` was equal) | S reads a measure that is not empty there |
| `us-own-this`, `-own-measure`, `-own-other`, `-own-version` | empty on Prior Year (`us-own-this`: an error): the expression reads the member it assigns | value of Current | the expression must name another member |
| `us-item-store` (`Q = 7`, `Q, PV2, store 1 = PV1 * 2`) | total 35, North 21, South 7 | 14, 14, blank | values that do not add up |
| `us-seven-then-part` (`Q = 7`, `Q, store 1 = 5`) | total 26 = 5 + 7 + 7 + 7, South 7 | 40, South 21 | the same, the measure is refused |
| `us-seven-then-null`, `us-three-then-part` | total 14 and 14 | 7 and 20 | the same |
| `us-item-seven-store` | the same inside one member | differs | the same |
| `us-sum-set` (`Q = 7`, `PV2` = `Sum(<stores>, PV1)`) | 42 | refused too | a sum over members of a measure that is not known |
| `us-calc-assigned` | `[Dbl]` on Prior Year = its value on Current * 3 | blank | an item on a calculated measure |
| `us-calc-mixed` | `[Dbl]` 42, Quantity 35 | differs | items on every measure and on a named one, with calculated measures |
| `us-calc-second` (`[Dbl]` = `(Q, PV2) * 2`) | follows Prior Year on every member | did not deploy | DAX does not apply an item inside itself |
| `utility-created` (`CREATE MEMBER PV.[Diff] AS PV1 - PV2`, `Q = 7`) | 7 on `[Diff]`, not the formula | not measured | the constant also covers the created member |
| `created-linear`, `created-default` (`[Diff]` with `Q = S * 2` or `(S, PV1)`) | 1 268 220 and 634 110 on `[Diff]` | would show the formula | an assignment of a stored measure without a utility member also covers the created member; only `NULL` assignments convert (`created-null`, equal to the formula), and only when the items and the formula are sums and multiples that name nothing but members of the utility dimension and the assigned measure |
| `us-item-const-part` (`Q = 7`; `Q, PV2 = PV1 * 2`; `Q, PV2, store 1 = 5`), `us-item-of-item-part` | differs in 18 of 156 rows | steps over all stores | values that do not add up |
| `us-reads-refused` (`Q = 7`; `Q, store 1 = 5`; `S, PV2 = (Q, PV1) * 2`) | follows Q | read a measure that is not converted | the item reads a refused measure |

Items on members of two utility dimensions at once are refused too. That is a precaution, not a measured rule: the demo has
one such dimension.

## Values that do not add up

After an assignment of some members MD recalculates only the totals above those members; every other cell keeps its value. A
measure step aggregates everything again. Both agree only when the values before the assignment add up along the attributes
it names. This does not depend on a utility dimension. Variants `ue-*`, 18 rows, Quantity (or Sales Amount) of version
Actual at the grand total; "steps" is the converter at 3c87df8 (at f9e512a for the
rows with an upper attribute, `ue-regions-linear` to `ue-regions-product`).

| variant | script | MD | steps | now |
|---|---|---|---|---|
| `ue-reader` | `Q = 7`; `S = Q`; `S, store 1 = 5` | 26 | 40 | refused |
| `ue-all-coord` | `Q = (S, Store.[All])`; `Q, store 1 = 5` | 1 043 477 | 5 | refused |
| `ue-store2-coord` | `Q = (S, store 2)`; `Q, store 1 = 5` | 344 828 | 574 710 | refused |
| `ue-version` | `Q, Actual = 7`; `Q, Actual, store 1 = 5` | 26 | 40 | refused |
| `ue-version-all` | `Q, Actual = 7`; `Q, store 1 = 5` | 26 | 40 | refused |
| `ue-chain` | `Cost = S / 2 + 1`; `Q = Cost`; `Q, store 1 = 5` | 262 159.5 | 262 161.5 | refused |
| `ue-max` | `Q = [Unit Cost]` (Max); `Q, store 1 = 5` | 53.24 | 85.40 | refused |
| `ue-regions` | `Q, Region.Members = 7`; `Q, store 1 = 5` | 7 418 | 29 741 | refused |
| `ue-stores-product` | `Q, every store = 7`; `Q, product 1 = 5` | 131 | 215 | refused |
| `ue-store-product` | `Q, store 1 = 5`; `Q, product 1 = 3` | 28 544 | 28 554 | refused |
| `ue-zero-null` | `Q = 0`; `Q, store -1 = NULL` | 0, store -1 empty | refused | refused |
| `ue-reader-twice` | `Q = 7`; `Q = THIS * 2`; `Q, store 1 = 5` | error | 75 | refused |
| `ue-regions-linear` | `Q, Region.Members = S`; `Q, store 1 = 5` | 416 766 | 93 206 | refused |
| `ue-region-two` | `Q, region 2 = S * 2`; `Q, store 1 = 5` | 702 936 | 33 486 | refused |
| `ue-regions-null` | `Q, Region.Members = NULL`; `Q, store 1 = 5` | 7 404 | 29 734 | refused |
| `ue-regions-read` | `Q, Region.Members = S`; `Cost = Q`; `Cost, store 1 = 5` (Cost) | 416 766 | 93 206 | refused |
| `ue-years-month` | `Q, Year.Members = S`; `Q, month 2024-01 = 5` | 231 503 | 38 397 | refused |
| `us-item-regions-store` | the same inside Prior Year | 52 169 | 7 509 | refused |
| `ue-years-store` | `Q, Year.Members = S`; `Q, store 1 = 5` | 524 308 | equal | converted, equal |
| `ue-regions-product` | `Q, Region.Members = S`; `Q, product 1 = 5` | 583 899 | equal | converted, equal (1 row differed, see below) |
| `ue-region-one` | `Q, region 1 = 7`; `Q, store 1 = 5` | 33 486 | 33 486 | refused, cautious |
| `ue-zero`, `ue-zero-two` | `Q = 0`; one store = 5; another = 3 | 5, 8 | refused | converted, equal |
| `ue-version-coord` | `Q = (S, Budget)`; `Q, store 1 = 5` | 795 958.55 | equal | converted, equal |
| `ue-version-other` | `Q, Forecast = 7`; `Q, Actual, store 1 = 5` | 33 486 | equal | converted, equal |
| `ue-stores`, `ue-stores-region` | `Q, every store = 7`; one store or one region = 5 | 40, 33 | equal | converted, equal |
| `ue-store-store` | store 1 = 5; store 2 = 3 | 26 090 | equal | converted, equal |

The converter decides it on the expressions (`Evenness` in `md2tab/utility_cells.py`), following the assignments of the
measures they read. It takes as adding up: stored Sum and Count measures times or divided by a number, their sums and
differences, and members of attributes without an All member. An assignment restricted only by such attributes counts as
one of the whole measure for its slice. A number, a pinned member, a set, a Max or Min measure, a ratio, a condition or a
calculated measure over the whole measure is refused before an assignment of some members.

An assignment that names an attribute above one of the later assignment (a region before a store, a year before a month),
or another branch of the same dimension, is refused whatever its expression is, also when it is read through another
measure: MD keeps the assigned totals the later assignment does not touch, a measure step aggregates them from cells below,
which the first assignment did not change.

### A region with one store

`Q, Region.Members = S` alone (`ue-regions-only`) differed in one of 18 rows: store Unassigned, the only store of its
region, showed the assigned 63 472 where MD keeps 3 752. A filter on that store covers the whole region, so counting rows
cannot tell the two cells apart. The step now also counts a cell as below the assigned level when exactly one member of an
attribute below it is selected. `ue-regions-only`, `ue-regions-seven`, `ue-region-zero` and `ue-regions-product` had one such row
each and are equal now.

A slicer on several stores, one of them that store, keeps the assigned 63 472 for its region, like an MDX subselect. For a
region with only some of its stores selected the two differ, as before the change: MD shows the assigned 109 807, the step
the stored value of the selected stores (7 235).

The same can happen with a year of one month (not measured). There a date filter that is not a member of a lower level (the
year itself under `DATESYTD`) still counts as the whole year.

**Not covered**: a condition, `CoalesceEmpty` or a product of measures assigned at a level (`Q, every month =
CoalesceEmpty(...)`) is taken as adding up along the other attributes. That is right only when its cells do; the demo
script relies on it (SC10, SC11, SC16) and is equal there.

## A sum over members of such a measure

`Aggregate(PeriodsToDate(...), Q)` with `Q = 7` gives 7, 14, 21, 28 per quarter in MD: it adds the cells of the current
level. One filter over the whole period gave 7 everywhere. This does not need a utility dimension. Variants `cs-*`, 50 rows
(total, region, store, product, year, quarter, month); "before" is the converter at 95e8d2e.

| variant | `[Dbl]`, script | rows different before | now |
|---|---|---|---|
| `cs-ytd`, `-ytd-sum` | `Aggregate` or `Sum` over year-to-date of Q, `Q = 7` | 28, 28 | converted, equal |
| `cs-ytd-stores`, `-ytd-version` | the same, `Q, every store = 7`; `Q, Actual = 7` | 28, 28 | converted, equal |
| `cs-ytd-ratio` | the same, `Q = S / Cost` | 28 | converted, equal |
| `cs-ytd-step` | `Cost = Aggregate(year-to-date, Q)`, `Q = 7` | 44 | converted, equal |
| `cs-ytd-store-ratio` | the same, `Q, every store = S / Cost` | 28 | converted, equal |
| `cs-ytd-quarters`, `-ytd-months` | the same, `Q, every quarter = 7`; `every month` | 8, 0 | converted, equal |
| `cs-ytd-double` | the same, `Q = S * 2` | 0 | unchanged (one filter) |
| `cs-ytd-max` | year-to-date of a Max measure, `[Unit Cost] = S / Q` | 28 | refused |
| `cs-sum-set`, `cs-sum-members` | `Sum` of Q over two stores (MD 14), over all stores (MD 42), `Q = 7` | 50, 50 (7) | refused |
| `cs-sum-ratio` | `Sum` of Q over two stores, `Q, every month = S / Cost` | 42 | refused |
| `cs-sum-versions`, `cs-sum-version-part` | `Sum` of Q over two versions, `Q = 7`; `Q, Actual = S` | 50, 42 | refused |
| `cs-ytd-tuple`, `-ytd-through` | over a tuple or a calculated measure | 34, 34 | refused; an error cell in MD |

`cs-ytd`, `-months`, `-quarters` and `-store-ratio` are also equal on all 731 days. The test is the one for an assignment of some members
(`Evenness`), but a ratio or a condition at a level counts as not adding up here: do the final cells add up along every
level below the period, or along the attribute of the set? A set of an attribute without an All member (Version) needs a
measure without any assignment. If the cells do not add up, the period-to-date visits the members of the current level one by one; what cannot do that is refused with the reason. A
period-to-date in hierarchy order (`--time-shift positional`) or of a `ParallelPeriod` is refused.

`Aggregate` over a period-to-date inside a calculated measure or a KPI converts only when its second argument is a stored
measure (parentheses do not matter). Anything else is refused, also when the script assigns nothing: a tuple, a calculated
measure, `KPIValue()` and `KPIGoal()` (even of a KPI whose value is a stored measure), no argument at all, and any expression, even `[Measures].[Quantity] * 2`. MD gives an error there ("Aggregate functions cannot be used on
calculated members in the Measures dimension"); the converter used to return a number. As with
[THIS on the right side](this-right-side.md), there is no value to reproduce, so a number marked `review` would be an
invented one. `Sum` has values in MD for a tuple and for a calculated measure, but it is refused as before, because
CALCULATE does not add the members one by one.

Measured without an assignment in the script (`cs-plain-*`, raw output in
[measurements/aggregate-argument-2026-12-23.txt](measurements/aggregate-argument-2026-12-23.txt)): a tuple, a calculated
measure, `* 1`, `-`, `IIF` and a stored measure `* 2` give the error in all 10 cells read, the other rows show no value.
The tuple and the calculated measure were measured with an assignment too (`cs-ytd-tuple`, `cs-ytd-through`, raw output in
[measurements/uneven-sums-2026-12-23.txt](measurements/uneven-sums-2026-12-23.txt)). Other expressions are refused by the
same rule. Not measured and converted as before: a calculation item.

### In a KPI and in an assignment (measured 2026-12-24)

Variants `kp-*` (the cube has a KPI `K`, read as `[K Goal]`) and `sa-*` (`SCOPE(target); THIS = Aggregate(year-to-date,
<argument>)`), 50 rows, raw output in
[measurements/aggregate-kpi-scope-2026-12-24.txt](measurements/aggregate-kpi-scope-2026-12-24.txt). "Before" is the
converter at d5c5d72.

| variant | argument | MD | rows different before | now |
|---|---|---|---|---|
| `kp-goal-stored` | goal of the KPI: `Q` | values | 0 | converted, equal |
| `kp-goal-calculated`, `-tuple`, `-times` | goal: a calculated measure, a tuple, `Q * 2` | error | refused | refused |
| `kp-goal-kpivalue-*` | goal: `KPIValue("K")`, K = `Q`, a calculated measure, `Q * 2` | error | 34, 34, 34 | refused |
| `kp-calc-*` | calculated measure: `KPIValue("K")`, `KPIGoal("K")` | error | refused | refused |
| `cs-plain-none` | calculated measure: no argument | error | refused | refused |
| `sa-calc-calculated`, `-tuple`, `-times` | `[Dbl]` = the same three | the formula of `[Dbl]` | 50, 50, 50 | converted, equal |
| `sa-calc-current` | `[Dbl]` = `[Measures].CurrentMember` | the formula | 44 | converted, equal |
| `sa-calc-store-calculated` | `[Dbl]`, store 1 = a calculated measure | the formula | 1 | converted, equal |
| `sa-calc-none` | `[Dbl]` = no argument | the formula | 0 (refused) | converted, equal |
| `sa-calc-stored` | `[Dbl]` = `Q` | values | 16 | converted, equal |
| `sa-stored-stored`, `-calculated`, `-tuple`, `-times` | `[Cost Amount]` = `Q` and the same three | values | 16 each | converted, equal |
| `sa-stored-store-tuple` | `[Cost Amount]`, store 1 = a tuple | values | 9 | converted, equal |
| `sa-stored-none` | `[Cost Amount]` = no argument | values | 44 (refused) | refused |

An assignment to a **calculated** measure whose `Aggregate` over a period-to-date has any other argument than a stored
measure gives no error cell and does not aggregate: MD shows the value of the formula the assigned measure was created
with. It is converted to that value, a reference to the hidden `[<name> Base]`, with a note, because the script probably meant
something else. It looks as if MD skipped the assignment, but that is the same only when no other
assignment changes the measure. Variants `sk-*` (`[Dbl]` = `[Cost Amount] * 1`, `[Five]` = `[Dbl] + 1` reads it, `BAD` = the
`Aggregate` of a calculated measure), 50 rows each, none differs now:

| variant | script | MD |
|---|---|---|
| `sk-seven-then`, `-one-scope`, `-store-then` | 7 (everywhere, or in store 1), then `BAD` | the formula, not 7 |
| `sk-then-seven`, `-then-store` | `BAD`, then 7 | 7 where assigned |
| `sk-seven-store` | 7, then `BAD` in store 1 | the formula in store 1, 7 elsewhere |
| `sk-between` | 7, `BAD`, then `[Dbl] * 2` in store 1 | twice the formula in store 1 |
| `sk-plus`, `-minus`, `-seven-plus` | `BAD + 1`, `-BAD`, 7 and then `BAD + 1` | the formula with that arithmetic |
| `sk-iif`, `-iif-never` | `IIF(condition, BAD, 7)` | the formula where the condition holds, else 7 |
| `sk-own`, `-reader`, `-tuple`, `-current`, `-none`, `-qtd-times`, `-assigned-argument` | 7, then another argument, or a quarter-to-date | the formula |

An assignment to a **stored** measure takes any argument.
One SCOPE cannot hold both: with `SCOPE({[Measures].[Cost Amount], [Measures].[Dbl]})` MD refuses the script (`sa-both-stored`).

**Cells above the period** (the grand total, a region, a store, a product without a date): a period-to-date is empty there in
MD. An assignment step used to give the period-to-date of the last period in the context (the 16 and 9 rows above); it has
the guard of a calculated measure now. Variants `sa-above-*`, 50 rows each, none differs: a quarter-to-date, `Sum`, `* 2 + 1`
(MD shows 1 there), every store, every year, quarter or month, and the `[All]` member of the date. A subcube over the members
of a level from the period down needs no guard, its cells always have a period. A subcube over an attribute beside the hierarchy (a weekday, a fiscal
year) has no current period in MD either and gets the guard (measured on a copy of the demo with both attributes: the grand
totals, regions, stores and products are equal; the rows of a year, quarter or weekday keep the previous step, the limit in the
note of the step). Not measured: a subcube over an attribute below the period that is no level of the hierarchy, it keeps
the step without the guard. With `--current-member grouping` every level test of an assignment step (the guard, the
period members, `PrevMember`, `Parent`, `ParallelPeriod`, `Level IS`) also accepts a filter on one member, so that a
measure reading the step on another period gets its value. A calculated measure keeps the grouping only, that is the
option, so with a slicer it and a step may differ. Measured 2026-12-24: all 13 probe variants `gm-*` equal MD on 50 rows each
([measurements/all-year-outside-calendar-2026-12-24.txt](measurements/all-year-outside-calendar-2026-12-24.txt)).

Raw output of `sk-*` and `sa-above-*`:
[measurements/assigned-aggregate-2026-12-24.txt](measurements/assigned-aggregate-2026-12-24.txt).

## The full demo script

`[Sales YTD]` changes with the rule above, because SC15 assigns whole years: 16 of its cells on versions and views Current
and Prior Year (days, months and quarters that end a month or a year) differed from MD and are equal now, with query times
as before. The steps at month level only get the extra test for a single day; the stored measures stay equal.

The converted scope-demo model (its TMDL is the same as before 4a93027) was compared again on the four stored measures, three
versions, six `[Period View]` members and nine groupings (all of `tools/validate_scope.py` except day and month x
product): 3 072 cells, 39 differ, all of them x/0 in `Var PY %` (MD infinity or NaN, DAX blank). The calculated measures
were not compared again: their expanded items take minutes per query.

## Limits

- Constants measured: 7, 0, 3 and NULL. The converter takes any number. Measures: Quantity and Sales Amount, both Sum.
- "Empty on the other members" is decided on the expression, conservatively: stored measures times or divided by a
  number, their sums and differences, products with an empty factor, `IIF` / `CoalesceEmpty` / `Sum` / `Aggregate` of
  such. Everything else is refused although MD may show nothing.
- `THIS` on the right side (`ue-reader-twice`, `us-own-this`) is an error cell in MD, which the probe reads as empty. It is
  refused everywhere now ([this-right-side.md](this-right-side.md)).
- `us-reads-item` and the three `us-own-*` variants without a constant could be converted to blank cells; they are refused.
- A `FREEZE` before the constant is still refused with a confirmed utility dimension
  ([freeze-outside-scope.md](freeze-outside-scope.md)).
