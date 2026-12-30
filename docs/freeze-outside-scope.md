# FREEZE outside SCOPE: MD against the converted Tabular model (2026-12-21)

`tools/freeze_probe.py` deploys short variants of a script on the same demo data to both engines (databases
`freeze-probe-<variant>-md` / `-tab`, after the fix `freeze-fix-<variant>-tab`) and compares Quantity and Sales Amount
of version Actual at the grand total, per region and per store. The base statement in every variant is
`SCOPE([Measures].[Quantity], [Store].[Store].&[-1]); THIS = NULL; END SCOPE;`.

| variant | MD total Quantity | Tabular before the fix | Tabular after the fix | converter after the fix |
|---|---|---|---|---|
| no FREEZE | 36 964 | 36 964 | 36 964 | assignment converted |
| `FREEZE(([Measures].[Quantity], [Store].[Store].[All]))` before it | 40 716 | 36 964 (FREEZE ignored) | 40 716 | FREEZE converted |
| the same FREEZE after it | 36 964 | 36 964 | 36 964 | FREEZE reported (no effect) |
| FREEZE between it and a second null-out of store 1 | 36 964 | 29 729 | 36 964 | FREEZE converted |
| `FREEZE(THIS)` in `SCOPE(Quantity, Store.[All])` before it | 40 716 | 40 716, store -1 not emptied (block refused, reported) | 40 716, all rows equal | FREEZE converted |
| FREEZE on another measure before it | 36 964 | 36 964 | 36 964 | assignment converted |
| `FREEZE([Store].[Store].[All])`, no measure | 40 716 | 36 964 | measures refused (class C) | refused: every measure |
| `FREEZE([Measures].[Quantity])`, whole measure | 40 716, store -1 empty | 36 964 | measure refused (class C) | refused |

The frozen cells are the cells where the attributes the FREEZE names are at that member (region totals of the frozen
store total stay too). A FREEZE of a whole measure keeps the totals in MD while the later assignment still empties the
store -1 cell; this is not reproduced and the measure is refused. With a utility dimension the FREEZE must name its
default member, as inside a SCOPE (SC20). Unit cases: `tests/test_freeze_outside_scope.py`.

Conversion rule (2026-12-21): a FREEZE converts only in the measured shape, where it pins the `[All]`
member of the key attribute of a table (nothing below it, like `[Store].[Store]`) that the later assignment restricts
to members or a level (frozen cells lie above the assigned
ones and only aggregate them). A FREEZE of cells that a later assignment writes directly or aggregates otherwise
(a single store, a whole level, a whole measure) is refused, because MD still lets the direct assignment change frozen
cells. Also refused: the `[All]` of a higher attribute (Region, Year), `THIS = NULL` on `Descendants()` after a FREEZE
of the measure, and a subcube set that mixes the All member of an attribute with its members (never measured). Re-measured with the final code (`freeze-fix3-<variant>-tab`): every converted variant equals MD on all rows;
the refused variants differ only in the cells of the measures reported as class C.

The probe cube has no data-confirmed utility dimension (check_sql was not run), so the FREEZEs above need not name
`[Period View]`; with a confirmed utility dimension the FREEZE must name its default member. The variant
`before-bare` (`FREEZE` without parentheses) is not valid MDX: MD then has no cube, so it is left out of the table.

An `[All]` of a higher attribute beside a member or a level below it says nothing (measured 2026-12-27, `fa-*`):
`FREEZE(([Quantity], [Store].[Region].[All], [Store].[Store].&[1], [Date].[Date].[All]))` pins the same cells as without
the region, also through `FREEZE(THIS)`. The converter drops it. Alone, the `[All]` of a higher attribute stays refused.
Exception: the key of a dimension with a parent-child hierarchy sets no other attribute, there the `[All]` counts.
Output: `docs/measurements/all-freeze-parent-child-2026-12-27.txt`.

## A whole-measure replacement after a FREEZE (measured 2026-12-22)

Databases `freeze-probe-n22-<variant>-md` / `-tab`. The script is one FREEZE and then
`SCOPE([Measures].[Quantity]); THIS = <value>; END SCOPE;`, without the `store -1` base statement. MD values below are
Quantity of version Actual; the grand total, the 3 regions and the 6 stores (10 rows) all show the same value.

| FREEZE before the replacement | variants | `THIS = 7` | `THIS = 0` | `THIS = NULL` |
|---|---|---|---|---|
| none | `seven`, `zero`, `null` | 7 | 0 | empty |
| `FREEZE([Measures].[Quantity])` | `whole-then-*` | 7 | 0 | empty |
| `FREEZE(([Measures].[Quantity], [Store].[Store].[All]))` | `all-then-*` | 7 | 0 | empty |
| `FREEZE(([Measures].[Quantity], [Store].[Store].&[1]))` | `store-then-*` | 7 | 0 | empty |
| `FREEZE([Store].[Store].[All])`, no measure | `every-then-*` | 7 | 0 | empty |
| `SCOPE(Quantity, store 1); FREEZE(THIS); END SCOPE;` | `scope-then-*` | 7 | 0 | empty |
| `FREEZE(THIS)` inside the replacing SCOPE, before `THIS =` | `inside-then-*` | 7 | 0 | empty |

So a later assignment that writes the whole measure changes the frozen cells too. The variants without a FREEZE are
converted and equal Tabular on all rows.

Other shapes (again 10 rows each; the last three rows are MD only, with their own query):

| variant | script after `CALCULATE;` | MD |
|---|---|---|
| `bare-then-zero` | `FREEZE(Quantity); Quantity = 0;` without a SCOPE | 0 everywhere |
| `members-then-zero` | `FREEZE(Quantity); SCOPE(Measures.Members); THIS = 0;` | 0 everywhere, also Sales Amount |
| `assign-freeze-zero` | `THIS = 5` on store 1, `FREEZE(Quantity)`, whole measure `= 0` | 0 everywhere |
| `frozen-all-written` | `FREEZE(Quantity, [Store].[All])`, then `THIS = 7` on the same cells | grand total and regions 7, stores unchanged |
| `whole-then-expression` | `FREEZE(Quantity)`, whole measure `= [Sales Amount] * 0 + 3` | 3 everywhere, as `expression` without FREEZE |
| `calc-then-zero` | calculated measure, `FREEZE` of it, whole measure `= 0` | 0 everywhere |
| `utility-whole-then-zero` | member 2 of `[Period View]` assigned, `FREEZE(Quantity)`, whole measure `= 0` | 0 on every Period View member |
| `whole-utility-then-zero` | `FREEZE(Quantity)` first, then the same two assignments | 0 on every Period View member |

The raw cells are in `out/freeze-probe/<variant>/cells-<prefix>.json` (not in Git);
`tools/freeze_probe.py --prefix <prefix> --only <variants>` measures them again.

Sales Amount (total 634 110) is the same on both engines in every variant measured on both, except
`members-then-zero`, where MD shows 0 and the Tabular model still 634 110. The MD-only variants do not measure it.

Consequences: `md2tab/gap_check.py` accepts a body of `0` or `BLANK()` for a whole-measure replacement also when a
FREEZE precedes it.

## The converter drops a FREEZE with no effect (measured 2026-12-22)

Databases `n23_freeze-<variant>-md` / `-tab`. Each model is compared on Quantity and Sales Amount of version Actual at
the grand total, per region, store, product and year (18 rows; 6 x 18 = 108 rows with a utility dimension, one set per
Period View member).

The converter drops the FREEZE (report: feature `FREEZE`, status `dropped`) only through an allowlist
(`idle_freezes` in `md2tab/mdx_scope.py`): **every** statement of the script must be one of the items below. Anything
else, whether the converter understands it or not, keeps the earlier rules, which refuse the FREEZE.

1. `CALCULATE` as the first statement.
2. Exactly one FREEZE in the whole script (two FREEZEs were never measured), of one of these shapes: the measure alone;
   the measure and the `[All]` member of a key attribute; the measure and one member of a key attribute by key; the
   `[All]` member of a key attribute without a measure; `SCOPE(<measure>, <one member of a key attribute>);
   FREEZE(THIS); END SCOPE`; `FREEZE(THIS)` inside the replacement. Members are written as
   `[Dimension].[Attribute].&[key]`. **A FREEZE of a measure that is not a Sum measure was not measured and is refused.**
3. A replacement: `SCOPE(<stored Sum measure>); THIS = <number or NULL>; END SCOPE`, each measure at most once. The
   frozen measure must be replaced after the FREEZE; other measures may be replaced too.
4. With the FREEZE of the measure alone only: `SCOPE(<frozen measure>, <one member of a key attribute>);
   THIS = <number or NULL>; END SCOPE` before the FREEZE.
5. A reader `SCOPE(<another stored Sum measure>); THIS = <frozen measure>; END SCOPE` (optionally `* number`), after the
   FREEZE (anywhere with `FREEZE(THIS)` inside the replacement), with no other assignment of that measure.
6. A reader `CREATE MEMBER [Measures].[x] AS <frozen measure>` (optionally `* number`), with no property other than
   `FORMAT_STRING`, `VISIBLE`, `DISPLAY_FOLDER`, `ASSOCIATED_MEASURE_GROUP`.
7. No utility dimension is confirmed by `check_sql.py`.

With the FREEZE without a measure only items 1 to 3 and 6 apply, all replacements follow the FREEZE, and calculated
members come after the last replacement.

So a script with a named set, a `CREATE KPI` (KPIs defined in the cube are not checked), a cell calculation, `ALTER CUBE`, a cell property, `CREATE CALCULATED MEMBER`, a
calculated member on another dimension or with any other expression keeps its FREEZE refused, even when that statement
never mentions the frozen measure: the converter cannot prove it does not (dynamic references such as `StrToValue` or
`Measures.Members`). Real cube scripts will therefore rarely have a FREEZE dropped. The measured constants are 7, 0 and
NULL; the converter takes any number. Only Quantity and Sales Amount were measured as Sum measures.

| variants (Store unless named) | value | MD | Tabular | result |
|---|---|---|---|---|
| `whole-`, `all-`, `store-`, `every-`, `scope-`, `inside-then-seven` | 7 | 7 everywhere | equal, 18 of 18 rows | converted |
| the same six `-then-zero` | 0 | 0 everywhere | equal | converted |
| the same six `-then-null` | NULL | empty | equal | converted |
| `assign-freeze-seven`, `assign-freeze-zero` (earlier `THIS = 5` on store 1) | 7, 0 | 7, 0 | equal | converted |
| `product-all-`, `product-member-`, `product-every-then-seven` | 7 | 7 | equal | converted |
| `date-all-`, `date-member-then-seven` | 7 | 7 | equal | converted |
| `every-then-two` (Quantity 7 and Sales Amount 0) | 7, 0 | 7, 0 | equal | converted |
| `whole-then-expression` (`[Sales Amount] * 0 + 3`) | 3 | 3 | plain aggregation, 18 rows differ | refused |
| `bare-then-zero` (no SCOPE), `members-then-zero` | 0 | 0 | 18 rows differ | refused |
| `frozen-all-written` | 7 | 7 on totals | 12 rows differ | refused |

Also refused and not measured on either engine: a member written through a user hierarchy or a shorter path, the `[All]`
or a member of a higher attribute, level `.Members`, sets, two attributes, non-aggregatable attributes, a comma list
without parentheses, a member without a measure, a FREEZE of a calculated measure.

### Who else reads the frozen measure

Databases `n23b_freeze-<variant>-md` / `-tab`; `[Dbl]` is `CREATE MEMBER [Measures].[Dbl] AS [Measures].[Quantity] * 2`,
"reads" is `SCOPE([Measures].[Sales Amount]); THIS = [Measures].[Quantity]; END SCOPE`. FREEZE shapes: none, `whole`,
`all`, `member`, `scope`, `every`, `inside`; the value is 7.

| variants | MD | Tabular |
|---|---|---|
| `calc-none`, `-whole`, `-all`, `-member`, `-scope`, `-inside` (`[Dbl]` before) | `[Dbl]` 14 | equal |
| `calc-after-whole`, `-all`, `-member`, `-scope`, `-inside`, `-every` | `[Dbl]` 14 | equal |
| `calc-every` (`[Dbl]` before the FREEZE without a measure) | `[Dbl]` 81432, the value from before the replacement (12 rows differ from 14) | 14: refused now |
| `reads-whole`, `-all`, `-member`, `-scope`, `-inside` (before the replacement) | Sales Amount 7 | equal |
| `reads-after-` the same five | Sales Amount 7 | equal |
| `reads-every`, `reads-after-every` | Sales Amount 7 | plain aggregation (refused before and now) |

### A reader frozen by its own FREEZE (measured, databases n23c_old-* and n23c_new-*)

`S` = `SCOPE([Measures].[Sales Amount]); THIS = [Measures].[Quantity]; END SCOPE`, `7` = the replacement of Quantity.
Quantity / Sales Amount at the grand total; all 18 rows differ wherever the totals do.

| variant | script | MD | Tabular before (adde408) | Tabular now |
|---|---|---|---|---|
| `m2-whole`, `m2-all` | `FREEZE(Q)` or `FREEZE(Q, [All])`; S; `FREEZE(Sales Amount)`; 7 | 7 / 40716 | 7 / 7 | 40716 / 634110, both refused |
| `m2-inside` | S; `FREEZE(Sales Amount)`; 7 with `FREEZE(THIS)` inside | 7 / 40716 | 7 / 7 | 40716 / 634110, both refused |
| `m2-this` | `FREEZE(Q)`; S with `FREEZE(THIS)` inside; 7 | 7 / 40716 | 7 / 7 | 40716 / 634110, both refused |
| `stale-freeze`, `stale-this` | the same two without a FREEZE of Quantity | 7 / 40716 | 7 / 7 (also at 4ff9e68) | 7 / 634110, Sales Amount refused |
| `calc-every` | `[Dbl]`; FREEZE without a measure; 7 | 7, `[Dbl]` 81432 | refused | refused |

The older case (`stale-*`) is fixed in `stale_readers`: a measure that a FREEZE pins before something it reads, directly
or through other measures, is assigned is not converted and its statements are reported as manual. The pinned measures
come from the resolved FREEZE, so `MeasureGroupMeasures("...")` and `Except([Measures].Members, ...)` count too (these
spellings were not measured). The check goes by measure, not by cell: a later assignment on other members only (for
example time calculations on a utility dimension at the end of the script) refuses the measure as well, although its
frozen cells may not be affected.

### Known behaviour

`SCOPE([Measures].[Quantity]); THIS = 7; FREEZE(THIS); END SCOPE` is converted and the report does not mention the
FREEZE. It was so before this change too.

A measure refused because its FREEZE is not on the allowlist keeps the plain aggregation in Tabular and is reported,
also where MD would most likely show the constant.

### With a utility dimension confirmed by check_sql.py

The script is the replacement of Quantity followed by `SCOPE(Quantity, [Period View].&[2]); THIS = [Period View].&[1] * 2`.
Variants `pv-none` (no FREEZE) and `pv-whole`, `-all`, `-store`, `-every` (each also `-named`, with the default member
`[Period View].&[1]` in the tuple), `pv-scope`, `pv-inside`, `pv-assign-whole`, `pv-whole-zero`, `pv-whole-null`,
`pv-other-items` (the items are on Sales Amount).

- MD: a FREEZE changes nothing in the variants comparable with `pv-none`: Quantity and Sales Amount of all 108 rows are
  equal. The zero and NULL variants have another constant, so only their Sales Amount is compared (equal).
  `pv-other-items` has its items on Sales Amount, so it is not comparable with `pv-none` (Prior Year differs in both
  measures) and has no control without a FREEZE of its own.
- At the time of this measurement Tabular differed from MD **without any FREEZE** (`pv-none`: 90 of 108 rows): members
  without their own assignment were blank and an item did not keep the measure restriction of its SCOPE. Both are fixed,
  `pv-none` is equal in all 108 rows ([utility-dimension-scope.md](utility-dimension-scope.md), 2026-12-23).
- The converter still refuses the FREEZE variants, so those Tabular models keep the plain aggregation. They were not
  measured again.

A FREEZE that converts names the default member of the utility dimension, so assignments on its other members do not
make the pinned measure stale (scope-demo: SC14 before SC17). `stale_readers` counts them only when a formula names the
dimension. Between 4a93027 and 5dae5d6 it counted them always and refused `[Cost Amount]` of the demo, which was wrong.

### A FREEZE of a calculated measure whose source is replaced later (measured 2026-12-23)

`[Dbl]` is `CREATE MEMBER [Measures].[Dbl] AS [Measures].[Quantity] * 2`, `7` is the replacement of Quantity; 18 rows, no
utility dimension confirmed. Values are `[Dbl]` at the grand total.

| variant | script | MD | Tabular | rows different |
|---|---|---|---|---|
| `cf-none` | `[Dbl]`; 7 | 14 | 14 | 0 |
| `cf-whole` | `[Dbl]`; `FREEZE([Dbl])`; 7 | 81432 | 14 | 18 |
| `cf-scope` | `[Dbl]`; `SCOPE([Dbl]); FREEZE(THIS)`; 7 | 81432 | 14 | 18 |
| `cf-all` | `[Dbl]`; `FREEZE([Dbl], Store.[All])`; 7 | 81432 | 14 | 12 |
| `cf-member` | `[Dbl]`; `FREEZE([Dbl], store 1)`; 7 | 14 (store 1: old value) | 14 | 1 |
| `cf-chain` | `[Dbl]`; `[Four]` = `[Dbl] * 2`; `FREEZE([Four])`; 7 | `[Four]` 162864, `[Dbl]` 14 | 28, 14 | 18 |
| `cf-null-store` | `[Dbl]`; `FREEZE([Dbl])`; Quantity of store -1 = NULL | 81432 | 73928 | 8 |
| `cf-after` | `[Dbl]`; 7; `FREEZE([Dbl])` | 14 | 14 | 0 |

So a FREEZE of a calculated measure is effective in MD: the frozen cells keep the value the formula had before its source
was assigned, while the converted formula would show the new one (before the fix the report had only the FREEZE row as
`manual`).

Since 2026-12-23 `stale_readers` refuses such a calculated measure like a stored one, directly and through other
measures (`cf-whole`, `-scope`, `-all`, `-member`, `-chain`, `-null-store`). The measure becomes a `BLANK()` placeholder
(its deterministic translation is removed), the report row `calculated measure` names it with the reason, the reason is
also in annotation `MD2TAB_HandOff` so that it is not translated from the formula again, and its readers are `blocked`.
In `cf-chain` only `[Four]` is refused, `[Dbl]` stays converted. Nothing is refused when the source is not assigned, is
assigned only before the FREEZE (`cf-after`), or the FREEZE is on another measure. As for stored measures the check goes
by measure, not by cell (`cf-member` differs in one row and is refused as a whole). A FREEZE that does not name the
default member of a confirmed utility dimension also pins its other members, so assignments on them count too (not
measured). The converted result was checked by unit tests only, not measured on the engines again. Unit cases:
`tests/test_freeze_calculated.py`.

A calculated measure with script assignments of its own is refused the same way (its
assignments go with it); `FREEZE(THIS)` in an unreadable nested SCOPE pins the measures of the outer one; a calculated
table or flag column of a named set that reads a refused measure is `blocked`; an assignment that names no measure and a
cell calculation count as "any measure", `VISIBLE()`, `CAPTION()` and `CREATE ACTION` do not.

### A FREEZE that reaches a calculated measure indirectly (measured 2026-12-24)

Databases `gp-gp-<variant>-md`; Tabular `gp-gp-<variant>-tab` and, for variants added later,
`gpbase-gp-<variant>-tab` (both affc493) and `gpfinal2-gp-<variant>-tab` (now); raw output in
[measurements/freeze-indirect-2026-12-24.txt](measurements/freeze-indirect-2026-12-24.txt). `[Dbl]` is
`[Measures].[Quantity] * 2`, `[MS]` is `CREATE SET ... AS {[Measures].[Dbl]}`, `[Store].[Store].[X]` is
`([Measures].[Quantity], store 1)`, `[Other]` is `([Measures].[Sales Amount], [Store].[Store].[X])`, `7` is the
replacement of Quantity. Values are `[Dbl]` / `[Other]` at the grand total; "before" is the converter at affc493,
where the live formula stayed without a reason of its own (`except` was already refused there).

| variant | script | MD | Tabular before | Tabular now |
|---|---|---|---|---|
| `ns-whole`, `-tuple`, `-nested` | `FREEZE([MS])`, with `Store.[All]`, through a second set; 7 | 81432 (`-tuple`: stores 14) | 81432 | refused |
| `ns-between` | store -1 = NULL; `FREEZE([MS])`; 7 | 73928 | 81432 | refused |
| `sc-set`, `-set-all`, `-between` | `SCOPE([MS])` (and with `Store.[All]`); `FREEZE(THIS)`; 7 | 81432, 81432 (stores 14), 73928 | 81432 | refused |
| `am-whole`, `-all`, `-scope`, `-between` | `FREEZE([Measures].AllMembers)`, with `Store.[All]`, in a SCOPE, after a NULL; 7 | 81432, 81432 (stores 14), 81432, 73928 | 81432 | refused |
| `acm-whole` | `FREEZE(AddCalculatedMembers([Measures].Members))`; 7 | 81432 | 81432 | refused |
| `every-between` | store -1 = NULL; `FREEZE(Store.[All])`, no measure; 7 | 73928 (stores 14) | 81432 | refused |
| `filter`, `topcount` | store -1 = NULL; `FREEZE(Filter(stores, Sales Amount > 5))`, `FREEZE` of a `TopCount` set by Sales Amount; 7 | 14 (frozen stores keep the old value) | 81432 | refused |
| `cond-set` | store -1 = NULL; `FREEZE(Filter(stores, Sum([SM]) > 5))`, `[SM]` = `{Sales Amount}`; 7 | 14 (frozen stores keep the old value) | 81432 | refused |
| `cond-set-dbl` | the same with `[SM]` = `{Dbl}`, in `FREEZE((Sales Amount, Filter(...)))`; 7 | 14 everywhere | 81432 | unchanged |
| `except` | store -1 = NULL; `FREEZE(Except({Sales Amount, Cost Amount}, {Dbl}))`; 7 | 14 everywhere | empty | converted |
| `every-late` | store -1 = NULL; `FREEZE(Store.[All])`; `[Dbl]` created here; 7 | empty on totals, stores 14 | 81432 | refused |
| `am-late` | store -1 = NULL; `FREEZE(AllMembers)`; `[Dbl]` created here; 7 | 14 | 81432 | refused, though MD does not freeze it |
| `od-step` | `SCOPE(Sales Amount)` reading `[X]`; `FREEZE(Sales Amount)`; 7 (values are Sales Amount) | 7235 | 634110 | unchanged: the step is not converted |
| `od-whole`, `od-scope` | `[X]`; `[Other]`; `FREEZE([Other])`; 7 | 7235 | 7 | refused |
| `od-only` | `[Other]` = `([Store].[Store].[X]) * 2`; `FREEZE([Other])`; 7 | empty | empty (placeholder already) | refused |
| `mm-whole`, `mc-whole` | `FREEZE([Measures].Members)`, `.Children`; 7 | 14 | 81432 | unchanged: no calculated measure |
| `ns-after` | 7; `FREEZE([MS])` | 14 | 14 | unchanged |
| `od-none` | `[X]`; `[Other]`; 7, no FREEZE | 7 | 7 | unchanged |

The frozen value is never reproduced, so none of these is converted: the calculated measure becomes the `BLANK()`
placeholder with the reason, like the directly frozen ones above. Where Tabular showed the number of MD before, it was
by chance: the refused FREEZE also leaves Quantity with its stored values. In `mm-whole`, `mc-whole`, `cond-set-dbl` and
`except` `[Dbl]` still differs from MD for that reason only (its report row says it depends on an unreproduced assignment).

What `stale_readers` follows now: named sets in a FREEZE and in the heads of the SCOPEs around `FREEZE(THIS)`;
`AllMembers` of the measures and `AddCalculatedMembers` of them; a FREEZE that says nothing about measures (a measure
named only in the condition or ordering of a set, `Filter`, `TopCount`, says nothing); calculated
members of other dimensions (by name, also through sets) in the formulas of calculated measures. `StrToSet`,
`StrToMember` and `StrToTuple` in a FREEZE that names no measure itself are taken as every measure (measured below, `str-*`). A
name is matched in the text, so a false hit refuses more than needed. A calculated measure created after the FREEZE is
refused like an earlier one (`am-late`): the refused FREEZE leaves Quantity with its stored values there anyway. Unit cases: `tests/test_freeze_indirect.py`.

A later assignment outside a SCOPE on a non-default member of a utility dimension counts like the same SCOPE: it does not
refuse a measure whose FREEZE names the default member.

### Conditions, strings and calculated members of a set (measured 2026-12-24)

The same script shape: store -1 = NULL, the FREEZE, 7. Raw output in
[measurements/freeze-rest-2026-12-24.txt](measurements/freeze-rest-2026-12-24.txt); "before" is the converter at d5c5d72. Values
are `[Dbl]` at the grand total.

| variant | FREEZE | MD | Tabular before | Tabular now |
|---|---|---|---|---|
| `iif`, `iif-set` | `IIF(Sales Amount > 5, {store 1}, {store 2})`, also as a named set | 14 (frozen stores keep the old value) | 81432 | refused |
| `necj`, `necj-set` | `NonEmptyCrossJoin(stores, {Sales Amount}, 1)`, also as a named set | the same | 81432 | refused |
| `str-store` | `StrToSet("{[Store].[Store].&[1]}")` | the same | refused | refused |
| `str-member` | `StrToMember("[Store].[Store].[All]")` | 73928 (stores 14) | refused | refused |
| `str-dbl`, `str-member-dbl`, `str-joined`, `str-set` | `[Dbl]` in a string, in one put together with `+`, through a set | 73928 | refused | refused |
| `str-sales` | `StrToSet("{[Measures].[Sales Amount]}")` | 14 everywhere | 81432 | unchanged: it freezes another measure |
| `odm-freeze`, `-add` | `[Dbl]` = `Sum` of Sales Amount over `Store.AllMembers`, over `AddCalculatedMembers(stores)`, `[X]` among them; `FREEZE([Dbl])` | 1275455, 641345 (old) | refused | refused |
| `odm-members` | the same over `Store.Members`, without `[X]` | 634110 | 634110 | unchanged, equal |

So a FREEZE that names a measure only in the condition of an `IIF` or in the filter sets of a `NonEmptyCrossJoin` with a count
says nothing about measures and reaches every one; without a count every set is in the result. `odm-*` were refused for another
reason already: a sum over a set with calculated members does not convert at all.

A bracket inside a string no longer hides the name after it: `IIF("[" = ..., ..., ...) * Sum([Set], ...)` lost `[Set]`, so
the FREEZE was missed. What is inside a string is still followed on its own,
and the conditions inside it are left out like those outside (by the same rule, not measured).

**Other known gaps** (not measured, not fixed):

- A measure named only in the condition of a `CASE`, or a count of `NonEmptyCrossJoin` that is an expression (`1 + 0`): the
  measure counts as one the FREEZE names.
- A function on the left side of an assignment outside a SCOPE (`CrossJoin(...) = ...`) is not counted as an assignment.
- A set of a dimension that brings in its calculated members without naming them (`[Store].[Store].AllMembers`) is
  not followed to what those members read. No formula with such a set converts today (`odm-*` above).
- `Except([Measures].AllMembers, {[Measures].[Dbl]})` in a FREEZE refuses `[Dbl]` too, although the set does not
  hold it: needless, the safe direction.
- With an unreadable SCOPE around `FREEZE(THIS)` the measures named anywhere in the SCOPE heads are taken as pinned, also
  one named only in a filter condition: its refusal then gives an inexact reason.
