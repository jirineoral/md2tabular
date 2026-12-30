# MDX mapping – Retail Planning

- Source: `RetailPlanning`
- Classes: **A** deterministic and equal, **B** pattern (verify with numbers), **C** no DAX equivalent.
- Counts: CALCULATE A: 1, SCOPE B: 16, SCOPE steps B: 1, calculated member A: 15, calculated member B: 9, calculated member C: 3, calculated member (non-measure) B: 2, named set B: 1

| # | kind | object | class | status | target | reason |
|---|---|---|---|---|---|---|
| 0 | CALCULATE | `statement #0` | A | dropped | none |  |
| 1 | calculated member | `[Measures].[_Actual Sales]` | A | converted | measure |  |
| 2 | calculated member | `[Measures].[_Forecast Sales]` | A | converted | measure |  |
| 3 | calculated member | `[Measures].[_Budget Sales]` | A | converted | measure |  |
| 4 | calculated member | `[Measures].[Gross Margin]` | A | converted | measure |  |
| 5 | calculated member | `[Measures].[Gross Margin %]` | B | pattern | measure |  |
| 6 | calculated member | `[Measures].[Average Price]` | A | converted | measure |  |
| 7 | calculated member | `[Measures].[Cost per Unit]` | A | converted | measure |  |
| 8 | calculated member | `[Measures].[Margin per Unit]` | A | converted | measure |  |
| 9 | calculated member | `[Measures].[Sales vs Budget]` | A | converted | measure |  |
| 10 | calculated member | `[Measures].[Sales vs Budget %]` | A | converted | measure |  |
| 11 | calculated member | `[Measures].[Forecast vs Budget]` | A | converted | measure |  |
| 12 | calculated member | `[Measures].[Forecast Error %]` | A | converted | measure |  |
| 13 | calculated member | `[Measures].[Plan Status]` | A | converted | measure |  |
| 14 | calculated member | `[Measures].[Budget Gap]` | B | pattern | measure |  |
| 15 | calculated member | `[Measures].[Sales PY]` | B | pattern | measure |  |
| 16 | calculated member | `[Measures].[Sales Growth %]` | B | pattern | measure |  |
| 17 | calculated member | `[Measures].[Sales YTD]` | B | pattern | measure |  |
| 18 | calculated member | `[Measures].[Sales Prev Month]` | B | pattern | measure |  |
| 19 | calculated member | `[Measures].[Share of Region]` | B | pattern | measure |  |
| 20 | calculated member | `[Measures].[Share of Category]` | B | pattern | measure |  |
| 21 | calculated member | `[Measures].[Unassigned Share]` | A | converted | measure |  |
| 22 | calculated member | `[Measures].[Garden Sales]` | A | converted | measure |  |
| 23 | calculated member | `[Measures].[Is Garden]` | B | pattern | measure |  |
| 24 | calculated member | `[Measures].[Actual Cost Rate]` | A | converted | measure |  |
| 25 | calculated member | `[Measures].[Store Count]` | C | manual | measure | function COUNT |
| 26 | calculated member | `[Measures].[Sales per Store]` | C | blocked | measure | depends on [Store Count], which is not converted |
| 27 | calculated member | `[Measures].[Top 3 Product Sales]` | C | manual | measure | set other than level members, a member list or Except() of them |
| 28 | calculated member (non-measure) | `[Version].[Version].[Actual vs Budget]` | B | pattern | calculation item |  |
| 29 | calculated member (non-measure) | `[Version].[Version].[Actual vs Budget %]` | B | pattern | calculation item |  |
| 30 | named set | `[Core Stores]` | B | pattern | calculated column (flag) |  |
| 31 | SCOPE | `SCOPE #31` | B | pattern | measure steps / calculation items (Gross Margin %) |  |
| 34 | SCOPE | `SCOPE #34` | B | pattern | measure steps / calculation items (Sales Growth %) |  |
| 37 | SCOPE | `SCOPE #37` | B | pattern | measure steps / calculation items (Quantity) |  |
| 40 | SCOPE | `SCOPE #40` | B | pattern | measure steps / calculation items (Sales Amount) |  |
| 43 | SCOPE | `SCOPE #43` | B | pattern | measure steps / calculation items (Cost Amount, Quantity, Sales Amount) |  |
| 50 | SCOPE | `SCOPE #50` | B | pattern | measure steps / calculation items (Quantity) |  |
| 55 | SCOPE | `SCOPE #55` | B | pattern | measure steps / calculation items (Cost Amount, Quantity, Sales Amount) |  |
| 60 | SCOPE | `SCOPE #60` | B | pattern | measure steps / calculation items (Cost Amount) |  |
| 65 | SCOPE | `SCOPE #65` | B | pattern | measure steps / calculation items (Quantity) |  |
| 68 | SCOPE | `SCOPE #68` | B | pattern | measure steps / calculation items (Sales Amount) |  |
| 75 | SCOPE | `SCOPE #75` | B | pattern | measure steps / calculation items (Cost Amount) |  |
| 79 | SCOPE | `SCOPE #79` | B | pattern | measure steps / calculation items (calculation item (Period View)) |  |
| 84 | SCOPE | `SCOPE #84` | B | pattern | measure steps / calculation items (calculation item (Period View)) |  |
| 87 | SCOPE | `SCOPE #87` | B | pattern | measure steps / calculation items (calculation item (Period View)) |  |
| 92 | SCOPE | `SCOPE #92` | B | pattern | measure steps / calculation items (calculation item (Period View)) |  |
| 95 | SCOPE | `SCOPE #95` | B | pattern | measure steps / calculation items (calculation item (Period View), calculation item format (Period View)) |  |
|  | SCOPE steps | `MDX script assignments` | B | internal | measure steps |  |

## Script order and dependencies

Every statement in script order with the measures it assigns / defines (writes) and reads. A statement that reads a measure which is not converted is `blocked` (its numbers would be wrong); stored measures with refused assignments are read with a note.

| # | object | writes | reads | class | status |
|---|---|---|---|---|---|
| 1 | `[Measures].[_Actual Sales]` | _Actual Sales | Sales Amount | A | converted |
| 2 | `[Measures].[_Forecast Sales]` | _Forecast Sales | Sales Amount | A | converted |
| 3 | `[Measures].[_Budget Sales]` | _Budget Sales | Sales Amount | A | converted |
| 4 | `[Measures].[Gross Margin]` | Gross Margin | Cost Amount, Sales Amount | A | converted |
| 5 | `[Measures].[Gross Margin %]` | Gross Margin % | Gross Margin, Sales Amount | B | pattern |
| 6 | `[Measures].[Average Price]` | Average Price | Quantity, Sales Amount | A | converted |
| 7 | `[Measures].[Cost per Unit]` | Cost per Unit | Cost Amount, Quantity | A | converted |
| 8 | `[Measures].[Margin per Unit]` | Margin per Unit | Average Price, Cost per Unit | A | converted |
| 9 | `[Measures].[Sales vs Budget]` | Sales vs Budget | _Actual Sales, _Budget Sales | A | converted |
| 10 | `[Measures].[Sales vs Budget %]` | Sales vs Budget % | Sales vs Budget, _Budget Sales | A | converted |
| 11 | `[Measures].[Forecast vs Budget]` | Forecast vs Budget | _Budget Sales, _Forecast Sales | A | converted |
| 12 | `[Measures].[Forecast Error %]` | Forecast Error % | _Actual Sales, _Forecast Sales | A | converted |
| 13 | `[Measures].[Plan Status]` | Plan Status | Sales vs Budget %, _Budget Sales | A | converted |
| 14 | `[Measures].[Budget Gap]` | Budget Gap | _Actual Sales, _Budget Sales | B | pattern |
| 15 | `[Measures].[Sales PY]` | Sales PY | Sales Amount | B | pattern |
| 16 | `[Measures].[Sales Growth %]` | Sales Growth % | Sales Amount, Sales PY | B | pattern |
| 17 | `[Measures].[Sales YTD]` | Sales YTD | Sales Amount | B | pattern |
| 18 | `[Measures].[Sales Prev Month]` | Sales Prev Month | Sales Amount | B | pattern |
| 19 | `[Measures].[Share of Region]` | Share of Region | Sales Amount | B | pattern |
| 20 | `[Measures].[Share of Category]` | Share of Category | Sales Amount | B | pattern |
| 21 | `[Measures].[Unassigned Share]` | Unassigned Share | Sales Amount | A | converted |
| 22 | `[Measures].[Garden Sales]` | Garden Sales | Sales Amount | A | converted |
| 23 | `[Measures].[Is Garden]` | Is Garden | - | B | pattern |
| 24 | `[Measures].[Actual Cost Rate]` | Actual Cost Rate | Cost Amount, Sales Amount | A | converted |
| 25 | `[Measures].[Store Count]` | Store Count | Sales Amount | C | manual |
| 26 | `[Measures].[Sales per Store]` | Sales per Store | Sales Amount, Store Count | C | blocked |
| 27 | `[Measures].[Top 3 Product Sales]` | Top 3 Product Sales | Sales Amount | C | manual |
| 28 | `[Version].[Version].[Actual vs Budget]` | - | - | B | pattern |
| 29 | `[Version].[Version].[Actual vs Budget %]` | - | - | B | pattern |
| 30 | `[Core Stores]` | - | - | B | pattern |
| 31 | `SCOPE #31` | Gross Margin % | - | B | pattern |
| 34 | `SCOPE #34` | Sales Growth % | - | B | pattern |
| 37 | `SCOPE #37` | Quantity | - | B | pattern |
| 40 | `SCOPE #40` | Sales Amount | - | B | pattern |
| 43 | `SCOPE #43` | Cost Amount, Quantity, Sales Amount | - | B | pattern |
| 50 | `SCOPE #50` | Quantity | - | B | pattern |
| 55 | `SCOPE #55` | Cost Amount, Quantity, Sales Amount | - | B | pattern |
| 60 | `SCOPE #60` | Cost Amount | Quantity, Unit Cost | B | pattern |
| 65 | `SCOPE #65` | Quantity | - | B | pattern |
| 68 | `SCOPE #68` | Sales Amount | - | B | pattern |
| 75 | `SCOPE #75` | Cost Amount | - | B | pattern |
| 79 | `SCOPE #79` | - | - | B | pattern |
| 84 | `SCOPE #84` | - | - | B | pattern |
| 87 | `SCOPE #87` | - | - | B | pattern |
| 92 | `SCOPE #92` | - | - | B | pattern |
| 95 | `SCOPE #95` | - | - | B | pattern |

## statement #0 (CALCULATE, A, dropped)

```mdx
CALCULATE
```

- Default aggregation pass; Tabular measures aggregate by themselves.

## [Measures].[_Actual Sales] (calculated member, A, converted)

```mdx
([Measures].[Sales Amount], [Version].[Version].&[1])
```

```tmdl
measure '_Actual Sales' = CALCULATE([Sales Amount], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1)
```


## [Measures].[_Forecast Sales] (calculated member, A, converted)

```mdx
([Measures].[Sales Amount], [Version].[Version].&[2])
```

```tmdl
measure '_Forecast Sales' = CALCULATE([Sales Amount], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 2)
```


## [Measures].[_Budget Sales] (calculated member, A, converted)

```mdx
([Measures].[Sales Amount], [Version].[Version].&[3])
```

```tmdl
measure '_Budget Sales' = CALCULATE([Sales Amount], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3)
```


## [Measures].[Gross Margin] (calculated member, A, converted)

```mdx
[Measures].[Sales Amount] - [Measures].[Cost Amount]
```

```tmdl
measure 'Gross Margin' = [Sales Amount] - [Cost Amount]
```


## [Measures].[Gross Margin %] (calculated member, B, pattern)

```mdx
IIF(IsEmpty([Measures].[Sales Amount]) OR [Measures].[Sales Amount] = 0, NULL,
        [Measures].[Gross Margin] / [Measures].[Sales Amount])
```

```tmdl
measure 'Gross Margin %' = DIVIDE(CONVERT([Gross Margin], DOUBLE), [Sales Amount])
```

- The measure is also targeted by SCOPE/assignment statements: values may differ.

## [Measures].[Average Price] (calculated member, A, converted)

```mdx
Divide([Measures].[Sales Amount], [Measures].[Quantity])
```

```tmdl
measure 'Average Price' = DIVIDE([Sales Amount], [Quantity])
```

- MDX Divide returns empty (or the alternate result) for a zero or empty denominator, like DAX DIVIDE.
- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Cost per Unit] (calculated member, A, converted)

```mdx
Divide([Measures].[Cost Amount], [Measures].[Quantity])
```

```tmdl
measure 'Cost per Unit' = DIVIDE([Cost Amount], [Quantity])
```

- MDX Divide returns empty (or the alternate result) for a zero or empty denominator, like DAX DIVIDE.

## [Measures].[Margin per Unit] (calculated member, A, converted)

```mdx
[Measures].[Average Price] - [Measures].[Cost per Unit]
```

```tmdl
measure 'Margin per Unit' = [Average Price] - [Cost per Unit]
```


## [Measures].[Sales vs Budget] (calculated member, A, converted)

```mdx
[Measures].[_Actual Sales] - [Measures].[_Budget Sales]
```

```tmdl
measure 'Sales vs Budget' = [_Actual Sales] - [_Budget Sales]
```


## [Measures].[Sales vs Budget %] (calculated member, A, converted)

```mdx
IIF(IsEmpty([Measures].[_Budget Sales]), NULL, [Measures].[Sales vs Budget] / [Measures].[_Budget Sales])
```

```tmdl
measure 'Sales vs Budget %' = DIVIDE(CONVERT([Sales vs Budget], DOUBLE), [_Budget Sales])
```


## [Measures].[Forecast vs Budget] (calculated member, A, converted)

```mdx
[Measures].[_Forecast Sales] - [Measures].[_Budget Sales]
```

```tmdl
measure 'Forecast vs Budget' = [_Forecast Sales] - [_Budget Sales]
```


## [Measures].[Forecast Error %] (calculated member, A, converted)

```mdx
IIF(IsEmpty([Measures].[_Actual Sales]) OR IsEmpty([Measures].[_Forecast Sales]), NULL,
        Abs([Measures].[_Forecast Sales] - [Measures].[_Actual Sales]) / [Measures].[_Actual Sales])
```

```tmdl
measure 'Forecast Error %' = IF(ISBLANK([_Actual Sales]) || ISBLANK([_Forecast Sales]), BLANK(), CONVERT(ABS([_Forecast Sales] - [_Actual Sales]), DOUBLE) / [_Actual Sales])
```


## [Measures].[Plan Status] (calculated member, A, converted)

```mdx
CASE WHEN IsEmpty([Measures].[_Budget Sales]) THEN "no budget"
         WHEN [Measures].[Sales vs Budget %] < -0.05 THEN "behind"
         WHEN [Measures].[Sales vs Budget %] > 0.05 THEN "ahead"
         ELSE "on plan" END
```

```tmdl
measure 'Plan Status' = ```
		SWITCH(TRUE(),
		    ISBLANK([_Budget Sales]), "no budget",
		    [Sales vs Budget %] < -0.05, "behind",
		    [Sales vs Budget %] > 0.05, "ahead",
		    "on plan")
		```
```


## [Measures].[Budget Gap] (calculated member, B, pattern)

```mdx
IIF(IsEmpty([Measures].[_Budget Sales]), "n/a", [Measures].[_Budget Sales] - [Measures].[_Actual Sales])
```

```tmdl
measure 'Budget Gap' = IF(ISBLANK([_Budget Sales]), BLANK(), [_Budget Sales] - [_Actual Sales])
```

- The MDX expression returns a text label ("n/a") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure.

## [Measures].[Sales PY] (calculated member, B, pattern)

```mdx
([Measures].[Sales Amount], ParallelPeriod([Date].[Calendar].[Year], 1, [Date].[Calendar].CurrentMember))
```

```tmdl
measure 'Sales PY' = ```
		VAR AtYear =
		    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
		VAR AtQuarter =
		    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
		VAR AtMonth =
		    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
		VAR AtDate =
		    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
		RETURN
		    IF((AtYear || AtQuarter || AtMonth || AtDate), IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE([Sales Amount], DATEADD('Date'[Date ValueColumn], -1, YEAR))))
		```
```

- ParallelPeriod returns the member at the same relative position n periods back; DATEADD shifts the dates in context by n periods (not PARALLELPERIOD, which returns whole periods). Above the ParallelPeriod level MDX returns an empty member, reproduced by the ISINSCOPE gate. On February 29 MDX has no cousin in a common year and returns empty, DATEADD gives February 28 (measured on Packt Sales); the same for the 31st where the month a quarter back has 30 days. In a first year without all its quarters or months the position and the date differ too (measured on AW, fiscal quarters of FY 2006).

## [Measures].[Sales Growth %] (calculated member, B, pattern)

```mdx
IIF(IsEmpty([Measures].[Sales PY]), NULL, ([Measures].[Sales Amount] - [Measures].[Sales PY]) / [Measures].[Sales PY])
```

```tmdl
measure 'Sales Growth %' = DIVIDE(CONVERT(([Sales Amount] - [Sales PY]), DOUBLE), [Sales PY])
```

- The measure is also targeted by SCOPE/assignment statements: values may differ.

## [Measures].[Sales YTD] (calculated member, B, pattern)

```mdx
Aggregate(YTD([Date].[Calendar].CurrentMember), [Measures].[Sales Amount])
```

```tmdl
measure 'Sales YTD' = ```
		VAR AtDate =
		    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
		VAR AtMonth =
		    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
		VAR AtQuarter =
		    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
		VAR AtYear =
		    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
		RETURN
		    SWITCH(TRUE(),
		        AtDate, SUMX(CALCULATETABLE(VALUES('Date'[DateKey]), DATESYTD('Date'[Date ValueColumn])),
		            VAR k = 'Date'[DateKey]
		            RETURN CALCULATE([Sales Amount], REMOVEFILTERS('Date'), 'Date'[DateKey] = k)),
		        AtMonth, SUMX(CALCULATETABLE(VALUES('Date'[Month Key]), DATESYTD('Date'[Date ValueColumn])),
		            VAR k = 'Date'[Month Key]
		            RETURN CALCULATE([Sales Amount], REMOVEFILTERS('Date'), 'Date'[Month Key] = k)),
		        AtQuarter, SUMX(CALCULATETABLE(VALUES('Date'[Quarter Key]), DATESYTD('Date'[Date ValueColumn])),
		            VAR k = 'Date'[Quarter Key]
		            RETURN CALCULATE([Sales Amount], REMOVEFILTERS('Date'), 'Date'[Quarter Key] = k)),
		        AtYear, SUMX(CALCULATETABLE(VALUES('Date'[Year Key]), DATESYTD('Date'[Date ValueColumn])),
		            VAR k = 'Date'[Year Key]
		            RETURN CALCULATE([Sales Amount], REMOVEFILTERS('Date'), 'Date'[Year Key] = k)),
		        BLANK())
		```
```

- Period-to-date over the marked date column: DATESYTD/QTD/MTD end at the last date in the filter context, MDX ends at the current member. Equal for complete periods. Above the period level (e.g. the grand total) MDX returns empty; a measure reproduces it with the ISINSCOPE gate, elsewhere DATESYTD gives the period-to-date of the last period in context. Periods follow the calendar of the date column (and --fiscal-year-end). A filter on a column added to the date table after the conversion does not reach the period-to-date. A cube whose period attributes disagree with the dates (irregular or mislabelled fiscal periods) gives other numbers - use --time-shift positional there.
- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- The script gives the measure values that do not add up: Aggregate(PeriodsToDate()) sums the cells of the current level's members from the period start, like MD (a calculated measure is evaluated per member).

## [Measures].[Sales Prev Month] (calculated member, B, pattern)

```mdx
([Measures].[Sales Amount], [Date].[Calendar].CurrentMember.PrevMember)
```

```tmdl
measure 'Sales Prev Month' = ```
		VAR AtDate =
		    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
		VAR AtMonth =
		    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
		VAR AtQuarter =
		    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
		VAR AtYear =
		    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
		RETURN
		    SWITCH(TRUE(),
		        AtDate, IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, DAY)), BLANK(), CALCULATE([Sales Amount], DATEADD('Date'[Date ValueColumn], -1, DAY))),
		        AtMonth, IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, MONTH)), BLANK(), CALCULATE([Sales Amount], DATEADD('Date'[Date ValueColumn], -1, MONTH))),
		        AtQuarter, IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, QUARTER)), BLANK(), CALCULATE([Sales Amount], DATEADD('Date'[Date ValueColumn], -1, QUARTER))),
		        AtYear, IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE([Sales Amount], DATEADD('Date'[Date ValueColumn], -1, YEAR))),
		        BLANK())
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX PrevMember/Lag is positional (previous member of the level); DATEADD shifts dates. Equal for complete calendar periods; differs for partial periods at the edges of the date table, for levels that are not whole months/quarters/years, and when members are missing.

## [Measures].[Share of Region] (calculated member, B, pattern)

```mdx
CASE WHEN [Store].[Geography].CurrentMember.Level.Ordinal = 0 THEN 1
         ELSE [Measures].[Sales Amount] / ([Store].[Geography].CurrentMember.Parent, [Measures].[Sales Amount]) END
```

```tmdl
measure 'Share of Region' = ```
		VAR AtStore =
		    (ISINSCOPE('Store'[Store]) || ((ISFILTERED('Store'[Store]) || ISFILTERED('Store'[StoreKey])) && HASONEVALUE('Store'[Store])))
		VAR AtRegion =
		    (ISINSCOPE('Store'[Region]) || ((ISFILTERED('Store'[Region]) || ISFILTERED('Store'[Region Key])) && HASONEVALUE('Store'[Region])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtStore, CALCULATE([Sales Amount], REMOVEFILTERS('Store'[Store], 'Store'[StoreKey], 'Store'[Store Sort]), VALUES('Store'[Region])),
		        AtRegion, CALCULATE([Sales Amount], REMOVEFILTERS('Store'[Region], 'Store'[Region Key], 'Store'[Region Sort], 'Store'[Store], 'Store'[StoreKey], 'Store'[Store Sort])),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtStore || AtRegion), 1,
		        CONVERT([Sales Amount], DOUBLE) / Value1)
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both.

## [Measures].[Share of Category] (calculated member, B, pattern)

```mdx
CASE WHEN [Product].[Products].CurrentMember.Level.Ordinal = 0 THEN 1
         ELSE [Measures].[Sales Amount] / ([Product].[Products].CurrentMember.Parent, [Measures].[Sales Amount]) END
```

```tmdl
measure 'Share of Category' = ```
		VAR AtProduct =
		    (ISINSCOPE('Product'[Product]) || ((ISFILTERED('Product'[Product]) || ISFILTERED('Product'[ProductKey])) && HASONEVALUE('Product'[Product])))
		VAR AtCategory =
		    (ISINSCOPE('Product'[Category]) || ((ISFILTERED('Product'[Category]) || ISFILTERED('Product'[Category Key])) && HASONEVALUE('Product'[Category])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtProduct, CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Category])),
		        AtCategory, CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort])),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtProduct || AtCategory), 1,
		        CONVERT([Sales Amount], DOUBLE) / Value1)
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both.

## [Measures].[Unassigned Share] (calculated member, A, converted)

```mdx
([Measures].[Sales Amount], [Store].[Store].&[-1]) / ([Measures].[Sales Amount], Root([Store]))
```

```tmdl
measure 'Unassigned Share' = CONVERT(CALCULATE([Sales Amount], REMOVEFILTERS('Store'), 'Store'[StoreKey] = -1), DOUBLE) / CALCULATE([Sales Amount], REMOVEFILTERS('Store'))
```


## [Measures].[Garden Sales] (calculated member, A, converted)

```mdx
([Measures].[Sales Amount], [Product].[Category].&[2])
```

```tmdl
measure 'Garden Sales' = CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product], 'Product'[Product Sort], 'Product'[ProductKey]), 'Product'[Category Key] = 2)
```


## [Measures].[Is Garden] (calculated member, B, pattern)

```mdx
IIF([Product].[Products].CurrentMember IS [Product].[Products].[Category].&[2], 1, 0)
```

```tmdl
measure 'Is Garden' = ```
		VAR AtProduct =
		    (ISINSCOPE('Product'[Product]) || ((ISFILTERED('Product'[Product]) || ISFILTERED('Product'[ProductKey])) && HASONEVALUE('Product'[Product])))
		RETURN
		    IF(SELECTEDVALUE('Product'[Category Key]) == 2 && NOT (AtProduct), 1, 0)
		```
```

- CurrentMember IS <member> becomes SELECTEDVALUE(column) == value: true also when a slicer leaves exactly that one member, false at levels above the member's attribute.

## [Measures].[Actual Cost Rate] (calculated member, A, converted)

```mdx
([Measures].[Cost Amount], [Version].[Version].&[1]) / ([Measures].[Sales Amount], [Version].[Version].&[1])
```

```tmdl
measure 'Actual Cost Rate' = CONVERT(CALCULATE([Cost Amount], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1), DOUBLE) / CALCULATE([Sales Amount], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1)
```


## [Measures].[Store Count] (calculated member, C, manual)

```mdx
Count(NonEmpty([Store].[Store].[Store].Members, [Measures].[Sales Amount]))
```

Not mapped: function COUNT


## [Measures].[Sales per Store] (calculated member, C, blocked)

```mdx
[Measures].[Sales Amount] / [Measures].[Store Count]
```

```tmdl
measure 'Sales per Store' = CONVERT([Sales Amount], DOUBLE) / [Store Count]
```

Not mapped: depends on [Store Count], which is not converted


## [Measures].[Top 3 Product Sales] (calculated member, C, manual)

```mdx
Sum(TopCount([Product].[Product].[Product].Members, 3, [Measures].[Sales Amount]), [Measures].[Sales Amount])
```

Not mapped: set other than level members, a member list or Except() of them


## [Version].[Version].[Actual vs Budget] (calculated member (non-measure), B, pattern)

```mdx
[Version].[Version].&[1] - [Version].[Version].&[3]
```

```tmdl
calculationItem 'Actual vs Budget' = ```
			IF(ISSELECTEDMEASURE([Plan Status]), BLANK(),
			    CALCULATE(SELECTEDMEASURE(), REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1) - CALCULATE(SELECTEDMEASURE(), REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3))
			```
```

- Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group.
- Text measures return BLANK() in this item: the arithmetic is an error cell in MD and would fail the whole DAX query.

## [Version].[Version].[Actual vs Budget %] (calculated member (non-measure), B, pattern)

```mdx
IIF(IsEmpty([Version].[Version].&[3]), NULL,
        ([Version].[Version].&[1] - [Version].[Version].&[3]) / [Version].[Version].&[3])
```

```tmdl
calculationItem 'Actual vs Budget %' = ```
			IF(ISSELECTEDMEASURE([Plan Status]), BLANK(),
			    VAR Value1 =
			    CALCULATE(SELECTEDMEASURE(), REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3)
			RETURN
			    DIVIDE(CONVERT((CALCULATE(SELECTEDMEASURE(), REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1) - Value1), DOUBLE), Value1))
			```
```

- Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group.
- Text measures return BLANK() in this item: the arithmetic is an error cell in MD and would fail the whole DAX query.

## [Core Stores] (named set, B, pattern)

```mdx
{[Store].[Store].&[1], [Store].[Store].&[2], [Store].[Store].&[3]}
```

```tmdl
column 'Core Stores' = 'Store'[StoreKey] IN {1, 2, 3}
	dataType: boolean
```

- Member list -> boolean flag column; the set order is not kept.

## SCOPE #31 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Gross Margin %], [Store].[Store].&[-1]);
THIS = NULL;
END SCOPE
```

```dax
-- measure [Gross Margin %] (statement #32)
IF((ISINSCOPE('Store'[Store]) || ((ISFILTERED('Store'[Store]) || ISFILTERED('Store'[StoreKey])) && HASONEVALUE('Store'[Store]))) && SELECTEDVALUE('Store'[StoreKey]) IN {-1},
    BLANK(),
    [Gross Margin % Base])
```

- Calculated measures are not aggregated in MD: the assignment replaces the formula only in cells at the subcube's granularity (level current, filter not below it); other cells keep the formula.

## SCOPE #34 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Sales Growth %], [Date].[Year].&[2024]);
THIS = NULL;
END SCOPE
```

```dax
-- measure [Sales Growth %] (statement #35)
IF((ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year]))) && SELECTEDVALUE('Date'[Year Key]) IN {2024} && NOT (COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Year Key]), 'Date'[Year Key])))) && NOT ((ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey])) && NOT ((ISFILTERED('Date'[Month]) && COUNTROWS(FILTERS('Date'[Month])) = 1 || ISFILTERED('Date'[Month Key]) && COUNTROWS(FILTERS('Date'[Month Key])) = 1) && HASONEVALUE('Date'[Month Key])) && NOT ((ISFILTERED('Date'[Quarter]) && COUNTROWS(FILTERS('Date'[Quarter])) = 1 || ISFILTERED('Date'[Quarter Key]) && COUNTROWS(FILTERS('Date'[Quarter Key])) = 1) && HASONEVALUE('Date'[Quarter Key])),
    BLANK(),
    [Sales Growth % Base])
```

- Calculated measures are not aggregated in MD: the assignment replaces the formula only in cells at the subcube's granularity (level current, filter not below it); other cells keep the formula.

## SCOPE #37 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Quantity], [Version].[Version].&[3], Descendants([Product].[Products].[Category].&[3]));
THIS = NULL;
END SCOPE
```

```dax
-- measure [Quantity Step 1] (statement #38)
IF(IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {3}, CALCULATE([Quantity Base], KEEPFILTERS(NOT 'Product'[Category Key] IN {3})), [Quantity Base])
```


## SCOPE #40 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Sales Amount], [Version].[Version].&[3], [Store].[Geography].[All]);
THIS = Sum(Except([Store].[Store].[Store].Members, {[Store].[Store].&[-1]}), [Measures].[Sales Amount]);
END SCOPE
```

```dax
-- measure [Sales Amount Step 1] (statement #41)
IF(IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {3} && NOT (ISINSCOPE('Store'[Region]) || ((ISFILTERED('Store'[Region]) || ISFILTERED('Store'[Region Key])) && HASONEVALUE('Store'[Region]))) && NOT (ISINSCOPE('Store'[Store]) || ((ISFILTERED('Store'[Store]) || ISFILTERED('Store'[StoreKey])) && HASONEVALUE('Store'[Store]))),
    CALCULATE([Sales Amount Base], REMOVEFILTERS('Store'), NOT 'Store'[StoreKey] IN {-1}),
    [Sales Amount Base])
```

- Sum/Aggregate over members of one attribute = the measure with that attribute and its related attributes set to the members (filters on them are replaced, like the MDX member overwrite). Equal for Sum/Count measures.
- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #43 (SCOPE, B, pattern)

```mdx
SCOPE([Version].[Version].&[2], MeasureGroupMeasures("Sales"));
SCOPE([Date].[Month].[Month].Members);
SCOPE([Date].[Year].&[2024]);
THIS = [Version].[Version].&[3];
END SCOPE
```

```dax
-- measure [Quantity Step 2] (statement #46)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Year Key]), 'Date'[Year Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || (ISFILTERED('Date'[Month]) && COUNTROWS(FILTERS('Date'[Month])) = 1 || ISFILTERED('Date'[Month Key]) && COUNTROWS(FILTERS('Date'[Month Key])) = 1) && HASONEVALUE('Date'[Month Key]) || (ISFILTERED('Date'[Quarter]) && COUNTROWS(FILTERS('Date'[Quarter])) = 1 || ISFILTERED('Date'[Quarter Key]) && COUNTROWS(FILTERS('Date'[Quarter Key])) = 1) && HASONEVALUE('Date'[Quarter Key]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {2}),
    [Quantity Step 1],
    SUMX(SUMMARIZE('Date', 'Date'[Year Key], 'Date'[Year]),
        CALCULATE(
            IF(SELECTEDVALUE('Date'[Year Key]) IN {2024},
                    CALCULATE([Quantity Step 1], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3),
                    [Quantity Step 1]))))

-- measure [Sales Amount Step 2] (statement #46)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Year Key]), 'Date'[Year Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || (ISFILTERED('Date'[Month]) && COUNTROWS(FILTERS('Date'[Month])) = 1 || ISFILTERED('Date'[Month Key]) && COUNTROWS(FILTERS('Date'[Month Key])) = 1) && HASONEVALUE('Date'[Month Key]) || (ISFILTERED('Date'[Quarter]) && COUNTROWS(FILTERS('Date'[Quarter])) = 1 || ISFILTERED('Date'[Quarter Key]) && COUNTROWS(FILTERS('Date'[Quarter Key])) = 1) && HASONEVALUE('Date'[Quarter Key]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {2}),
    [Sales Amount Step 1],
    SUMX(SUMMARIZE('Date', 'Date'[Year Key], 'Date'[Year]),
        CALCULATE(
            IF(SELECTEDVALUE('Date'[Year Key]) IN {2024},
                    CALCULATE([Sales Amount Step 1], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3),
                    [Sales Amount Step 1]))))

-- measure [Cost Amount Step 1] (statement #46)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Year Key]), 'Date'[Year Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || (ISFILTERED('Date'[Month]) && COUNTROWS(FILTERS('Date'[Month])) = 1 || ISFILTERED('Date'[Month Key]) && COUNTROWS(FILTERS('Date'[Month Key])) = 1) && HASONEVALUE('Date'[Month Key]) || (ISFILTERED('Date'[Quarter]) && COUNTROWS(FILTERS('Date'[Quarter])) = 1 || ISFILTERED('Date'[Quarter Key]) && COUNTROWS(FILTERS('Date'[Quarter Key])) = 1) && HASONEVALUE('Date'[Quarter Key]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {2}),
    [Cost Amount Base],
    SUMX(SUMMARIZE('Date', 'Date'[Year Key], 'Date'[Year]),
        CALCULATE(
            IF(SELECTEDVALUE('Date'[Year Key]) IN {2024},
                    CALCULATE([Cost Amount Base], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3),
                    [Cost Amount Base]))))
```

- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #50 (SCOPE, B, pattern)

```mdx
SCOPE([Version].[Version].&[2], [Measures].[Quantity]);
SCOPE([Product].[Product].[Product].Members);
THIS = IIF([Product].[Category].CurrentMember.Name = "Garden", [Measures].[Quantity], NULL);
END SCOPE
```

```dax
-- measure [Quantity Step 3] (statement #52)
IF(NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {2}),
    [Quantity Step 2],
    SUMX(SUMMARIZE('Product', 'Product'[ProductKey], 'Product'[Product]),
        CALCULATE(
            IF(SELECTEDVALUE('Product'[Category]) = "Garden", [Quantity Step 2], BLANK()))))
```

- Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context has several values (e.g. a parent member whose children differ), where MDX returns the property of the parent member itself.
- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #55 (SCOPE, B, pattern)

```mdx
SCOPE([Version].[Version].&[1], MeasureGroupMeasures("Sales"));
SCOPE([Date].[Month].[Month].Members);
THIS = CoalesceEmpty([Version].[Version].&[1], [Version].[Version].&[2], [Version].[Version].&[3]);
END SCOPE
```

```dax
-- measure [Quantity Step 4] (statement #57)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
    [Quantity Step 3],
    SUMX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
        CALCULATE(
            COALESCE(CALCULATE([Quantity Step 3], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1), CALCULATE([Quantity Step 3], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 2), CALCULATE([Quantity Step 3], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3)))))

-- measure [Sales Amount Step 3] (statement #57)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
    [Sales Amount Step 2],
    SUMX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
        CALCULATE(
            COALESCE(CALCULATE([Sales Amount Step 2], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1), CALCULATE([Sales Amount Step 2], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 2), CALCULATE([Sales Amount Step 2], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3)))))

-- measure [Cost Amount Step 2] (statement #57)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
    [Cost Amount Step 1],
    SUMX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
        CALCULATE(
            COALESCE(CALCULATE([Cost Amount Step 1], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 1), CALCULATE([Cost Amount Step 1], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 2), CALCULATE([Cost Amount Step 1], REMOVEFILTERS('Version'), 'Version'[VersionKey] = 3)))))
```

- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #60 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Cost Amount], [Version].[Version].&[1]);
SCOPE([Date].[Month].[Month].Members, [Product].[Product].[Product].Members);
THIS = [Measures].[Quantity] * [Measures].[Unit Cost];
END SCOPE
```

```dax
-- measure [Cost Amount Step 3] (statement #62)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
    [Cost Amount Step 2],
    SUMX(CROSSJOIN(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]), SUMMARIZE('Product', 'Product'[ProductKey], 'Product'[Product])),
        CALCULATE(
            [Quantity] * [Unit Cost])))
```

- Empty cells: MDX treats an empty operand as 0 when the other operand is not empty (empty * 5 = 0); DAX BLANK() * 5 = BLANK(). Values agree, display of zero vs blank differs.
- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #65 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Quantity], [Version].[Version].&[1], [Store].[Store].&[-1]);
THIS = NULL;
END SCOPE
```

```dax
-- measure [Quantity] (statement #66)
IF(IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1},
    CALCULATE([Quantity Step 4], KEEPFILTERS(NOT 'Store'[StoreKey] IN {-1})),
    [Quantity Step 4])
```

- Null-out of members at the most detailed level of their dimension for a Sum/Count measure: the members are removed from the filter, so their parents and totals exclude them, as in MD.

## SCOPE #68 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Sales Amount], [Version].[Version].&[1], [Store].[Store].&[5]);
SCOPE([Date].[Year].&[2025]);
SCOPE([Date].[Month].[Month].Members);
THIS = NULL;
END SCOPE
```

```dax
-- measure [Sales Amount] (statement #71)
IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]) || NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
    [Sales Amount Step 3],
    SUMX(CROSSJOIN(SUMMARIZE('Store', 'Store'[StoreKey], 'Store'[Store]), SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month])),
        CALCULATE(
            IF(SELECTEDVALUE('Store'[StoreKey]) IN {5} && SELECTEDVALUE('Date'[Year Key]) IN {2025},
                    BLANK(),
                    [Sales Amount Step 3]))))
```

- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #75 (SCOPE, B, pattern)

```mdx
SCOPE([Measures].[Cost Amount], [Version].[Version].&[1], [Store].[Store].[Store].Members);
FREEZE(([Measures].[Cost Amount], [Version].[Version].&[1], [Store].[Store].[All],
            [Period View].[Period View].&[1]));
THIS = NULL;
END SCOPE
```

```dax
-- measure [Cost Amount] (statement #77)
IF(IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1} && NOT (ISINSCOPE('Store'[Store]) || ((ISFILTERED('Store'[Store]) || ISFILTERED('Store'[StoreKey])) && HASONEVALUE('Store'[Store]))),
    [Cost Amount Step 3],
    IF(NOT (IF(ISFILTERED('Version'[VersionKey]), SELECTEDVALUE('Version'[VersionKey]), 1) IN {1}),
        [Cost Amount Step 3],
        SUMX(SUMMARIZE('Store', 'Store'[StoreKey], 'Store'[Store]),
            CALCULATE(
                BLANK()))))
```

- Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity the expression, above it the cells at that granularity aggregated with the measure's aggregate function, below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the granularity when its filter covers only part of the rows of a granularity member (some days of a month). A filter on an attribute beside the granularity (weekday, color) does not: the expression is evaluated under it, as in MD. Limits: a filter on a column of the table that is no attribute still keeps the previous step, and so does a value that another measure reads through a time shift under a filter beside the granularity (the shift drops that filter and leaves a part of a period). A selection that covers only a part of a period keeps the previous step on the total; a row beside it shows the assigned value when all of its dates are selected (MD itself gives different numbers for WHERE and for a subselect there); several selected members of a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).

## SCOPE #79 (SCOPE, B, pattern)

```mdx
SCOPE([Period View].[Period View].&[2]);
SCOPE([Date].[Month].[Month].Members);
THIS = ([Period View].[Period View].&[1], ParallelPeriod([Date].[Calendar].[Year], 1,
                [Date].[Calendar].CurrentMember));
END SCOPE
```

```dax
-- calculation item Period View[Prior Year]
SWITCH(TRUE(),
    ISSELECTEDMEASURE([Unit Cost]), IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]),
        IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE()),
        MAXX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
            CALCULATE(
                VAR AtYear =
                    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
                VAR AtQuarter =
                    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
                VAR AtMonth =
                    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
                VAR AtDate =
                    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
                RETURN
                    IF((AtYear || AtQuarter || AtMonth || AtDate), IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current", DATEADD('Date'[Date ValueColumn], -1, YEAR))))))),
    IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]),
        IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE()),
        SUMX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
            CALCULATE(
                VAR AtYear =
                    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
                VAR AtQuarter =
                    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
                VAR AtMonth =
                    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
                VAR AtDate =
                    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
                RETURN
                    IF((AtYear || AtQuarter || AtMonth || AtDate), IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current", DATEADD('Date'[Date ValueColumn], -1, YEAR))))))))
```

- ParallelPeriod returns the member at the same relative position n periods back; DATEADD shifts the dates in context by n periods (not PARALLELPERIOD, which returns whole periods). Above the ParallelPeriod level MDX returns an empty member, reproduced by the ISINSCOPE gate. On February 29 MDX has no cousin in a common year and returns empty, DATEADD gives February 28 (measured on Packt Sales); the same for the 31st where the month a quarter back has 30 days. In a first year without all its quarters or months the position and the date differ too (measured on AW, fiscal quarters of FY 2006).

## SCOPE #84 (SCOPE, B, pattern)

```mdx
SCOPE([Period View].[Period View].&[3]);
THIS = Aggregate(PeriodsToDate([Date].[Calendar].[Year], [Date].[Calendar].CurrentMember),
                     [Period View].[Period View].&[1]);
END SCOPE
```

```dax
-- calculation item Period View[YTD]
SWITCH(TRUE(),
    ISSELECTEDMEASURE([Sales Growth %], [Sales PY], [Sales Prev Month], [Sales YTD]), BLANK(),
    ISSELECTEDMEASURE([_Actual Sales], [_Forecast Sales], [_Budget Sales], [Gross Margin], [Gross Margin %], [Average Price], [Cost per Unit], [Margin per Unit], [Sales vs Budget], [Sales vs Budget %], [Forecast vs Budget], [Forecast Error %], [Plan Status], [Budget Gap], [Share of Region], [Share of Category], [Unassigned Share], [Garden Sales], [Is Garden], [Actual Cost Rate], [Store Count], [Sales per Store], [Top 3 Product Sales]),
        CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), DATESYTD('Date'[Date ValueColumn])),
    VAR AtDate =
        (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
    VAR AtMonth =
        (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
    VAR AtQuarter =
        (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
    VAR AtYear =
        (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
    RETURN
        SWITCH(TRUE(),
            AtDate, SWITCH(TRUE(), ISSELECTEDMEASURE([Unit Cost]), MAXX(CALCULATETABLE(VALUES('Date'[DateKey]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[DateKey]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[DateKey] = k)), SUMX(CALCULATETABLE(VALUES('Date'[DateKey]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[DateKey]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[DateKey] = k))),
            AtMonth, SWITCH(TRUE(), ISSELECTEDMEASURE([Unit Cost]), MAXX(CALCULATETABLE(VALUES('Date'[Month Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Month Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Month Key] = k)), SUMX(CALCULATETABLE(VALUES('Date'[Month Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Month Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Month Key] = k))),
            AtQuarter, SWITCH(TRUE(), ISSELECTEDMEASURE([Unit Cost]), MAXX(CALCULATETABLE(VALUES('Date'[Quarter Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Quarter Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Quarter Key] = k)), SUMX(CALCULATETABLE(VALUES('Date'[Quarter Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Quarter Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Quarter Key] = k))),
            AtYear, SWITCH(TRUE(), ISSELECTEDMEASURE([Unit Cost]), MAXX(CALCULATETABLE(VALUES('Date'[Year Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Year Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Year Key] = k)), SUMX(CALCULATETABLE(VALUES('Date'[Year Key]), DATESYTD('Date'[Date ValueColumn])),
                VAR k = 'Date'[Year Key]
                RETURN CALCULATE(CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current"), REMOVEFILTERS('Date'), 'Date'[Year Key] = k))),
            BLANK()))
```

- Period-to-date over the marked date column: DATESYTD/QTD/MTD end at the last date in the filter context, MDX ends at the current member. Equal for complete periods. Above the period level (e.g. the grand total) MDX returns empty; a measure reproduces it with the ISINSCOPE gate, elsewhere DATESYTD gives the period-to-date of the last period in context. Periods follow the calendar of the date column (and --fiscal-year-end). A filter on a column added to the date table after the conversion does not reach the period-to-date. A cube whose period attributes disagree with the dates (irregular or mislabelled fiscal periods) gives other numbers - use --time-shift positional there.
- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- Inside a utility-dimension item, Aggregate(PeriodsToDate()) sums the cells of the current level's members from the period start, like MD (a calculated measure is evaluated per member).
- Calculated measures that navigate time themselves ([Sales Growth %], [Sales PY], [Sales Prev Month], [Sales YTD]) return BLANK() in this item: MD evaluates them per member of the period; not reproduced (task).

## SCOPE #87 (SCOPE, B, pattern)

```mdx
SCOPE([Period View].[Period View].&[4]);
SCOPE([Date].[Month].[Month].Members);
THIS = ([Period View].[Period View].&[3], ParallelPeriod([Date].[Calendar].[Year], 1,
                [Date].[Calendar].CurrentMember));
END SCOPE
```

```dax
-- calculation item Period View[Prior Year YTD]
SWITCH(TRUE(),
    ISSELECTEDMEASURE([Unit Cost]), IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]),
        IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE()),
        MAXX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
            CALCULATE(
                VAR AtYear =
                    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
                VAR AtQuarter =
                    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
                VAR AtMonth =
                    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
                VAR AtDate =
                    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
                RETURN
                    IF((AtYear || AtQuarter || AtMonth || AtDate), IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "YTD", DATEADD('Date'[Date ValueColumn], -1, YEAR))))))),
    IF(COUNTROWS(VALUES('Date'[DateKey])) < COUNTROWS(CALCULATETABLE(VALUES('Date'[DateKey]), REMOVEFILTERS('Date'), TREATAS(VALUES('Date'[Month Key]), 'Date'[Month Key]))) || (ISFILTERED('Date'[Date]) && COUNTROWS(FILTERS('Date'[Date])) = 1 || ISFILTERED('Date'[DateKey]) && COUNTROWS(FILTERS('Date'[DateKey])) = 1) && HASONEVALUE('Date'[DateKey]),
        IF(ISSELECTEDMEASURE([Unit Cost]), SELECTEDMEASURE()),
        SUMX(SUMMARIZE('Date', 'Date'[Month Key], 'Date'[Month]),
            CALCULATE(
                VAR AtYear =
                    (ISINSCOPE('Date'[Year]) || ((ISFILTERED('Date'[Year]) || ISFILTERED('Date'[Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Year])) && HASONEVALUE('Date'[Year])))
                VAR AtQuarter =
                    (ISINSCOPE('Date'[Quarter]) || ((ISFILTERED('Date'[Quarter]) || ISFILTERED('Date'[Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Quarter])) && HASONEVALUE('Date'[Quarter])))
                VAR AtMonth =
                    (ISINSCOPE('Date'[Month]) || ((ISFILTERED('Date'[Month]) || ISFILTERED('Date'[Month Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month])) && HASONEVALUE('Date'[Month])))
                VAR AtDate =
                    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
                RETURN
                    IF((AtYear || AtQuarter || AtMonth || AtDate), IF(ISEMPTY(DATEADD('Date'[Date ValueColumn], -1, YEAR)), BLANK(), CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "YTD", DATEADD('Date'[Date ValueColumn], -1, YEAR))))))))
```

- ParallelPeriod returns the member at the same relative position n periods back; DATEADD shifts the dates in context by n periods (not PARALLELPERIOD, which returns whole periods). Above the ParallelPeriod level MDX returns an empty member, reproduced by the ISINSCOPE gate. On February 29 MDX has no cousin in a common year and returns empty, DATEADD gives February 28 (measured on Packt Sales); the same for the 31st where the month a quarter back has 30 days. In a first year without all its quarters or months the position and the date differ too (measured on AW, fiscal quarters of FY 2006).

## SCOPE #92 (SCOPE, B, pattern)

```mdx
SCOPE([Period View].[Period View].&[5]);
THIS = IIF(IsEmpty([Period View].[Period View].&[1]) OR IsEmpty([Period View].[Period View].&[2]), NULL,
               [Period View].[Period View].&[1] - [Period View].[Period View].&[2]);
END SCOPE
```

```dax
-- calculation item Period View[Var PY]
SWITCH(TRUE(),
    ISSELECTEDMEASURE([Plan Status]), BLANK(),
    ISSELECTEDMEASURE([_Actual Sales], [_Forecast Sales], [_Budget Sales], [Gross Margin], [Gross Margin %], [Average Price], [Cost per Unit], [Margin per Unit], [Sales vs Budget], [Sales vs Budget %], [Forecast vs Budget], [Forecast Error %], [Budget Gap], [Sales PY], [Sales Growth %], [Sales YTD], [Sales Prev Month], [Share of Region], [Share of Category], [Unassigned Share], [Garden Sales], [Is Garden], [Actual Cost Rate], [Store Count], [Sales per Store], [Top 3 Product Sales]),
        VAR Value1 =
            CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current")
        VAR Value2 =
            CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Prior Year")
        RETURN
            IF(ISBLANK(Value1) || ISBLANK(Value2), BLANK(), Value1 - Value2),
    VAR Value1 =
        CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current")
    VAR Value2 =
        CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Prior Year")
    RETURN
        IF(ISBLANK(Value1) || ISBLANK(Value2), BLANK(), Value1 - Value2))
```

- Text measures return BLANK() here: the arithmetic is an error cell in MD and would fail the whole DAX query.

## SCOPE #95 (SCOPE, B, pattern)

```mdx
SCOPE([Period View].[Period View].&[6]);
THIS = IIF(IsEmpty([Period View].[Period View].&[2]), NULL,
               ([Period View].[Period View].&[1] - [Period View].[Period View].&[2]) / [Period View].[Period View].&[2]);
FORMAT_STRING(THIS) = "0.0%";
END SCOPE
```

```dax
-- calculation item Period View[Var PY %]
SWITCH(TRUE(),
    ISSELECTEDMEASURE([Plan Status]), BLANK(),
    ISSELECTEDMEASURE([_Actual Sales], [_Forecast Sales], [_Budget Sales], [Gross Margin], [Gross Margin %], [Average Price], [Cost per Unit], [Margin per Unit], [Sales vs Budget], [Sales vs Budget %], [Forecast vs Budget], [Forecast Error %], [Budget Gap], [Sales PY], [Sales Growth %], [Sales YTD], [Sales Prev Month], [Share of Region], [Share of Category], [Unassigned Share], [Garden Sales], [Is Garden], [Actual Cost Rate], [Store Count], [Sales per Store], [Top 3 Product Sales]),
        VAR Value1 =
            CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Prior Year")
        RETURN
            DIVIDE(CONVERT((CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current") - Value1), DOUBLE), Value1),
    VAR Value1 =
        CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Prior Year")
    RETURN
        DIVIDE(CONVERT((CALCULATE(SELECTEDMEASURE(), 'Period View'[Period View] = "Current") - Value1), DOUBLE), Value1))
```

- Text measures return BLANK() here: the arithmetic is an error cell in MD and would fail the whole DAX query.

## MDX script assignments (SCOPE steps, B, internal)

```mdx

```


