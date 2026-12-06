# MDX mapping – Adventure Works

- Source: `AWDW2019Multidimensional-SE`
- Classes: **A** deterministic and equal, **B** pattern (verify with numbers), **C** no DAX equivalent.
- Counts: CALCULATE A: 1, KPI B: 3, KPI C: 2, SCOPE C: 1, calculated member A: 16, calculated member B: 4, named set B: 2, named set C: 2, named set (dynamic) B: 3

| # | kind | object | class | status | target | reason |
|---|---|---|---|---|---|---|
| 0 | CALCULATE | `statement #0` | A | dropped | none |  |
| 1 | calculated member | `[Measures].[Internet Gross Profit]` | A | converted | measure |  |
| 2 | calculated member | `[Measures].[Internet Gross Profit Margin]` | A | converted | measure |  |
| 3 | calculated member | `[Measures].[Internet Average Unit Price]` | A | converted | measure |  |
| 4 | calculated member | `[Measures].[Internet Average Sales Amount]` | A | converted | measure |  |
| 5 | calculated member | `[Measures].[Internet Ratio to All Products]` | A | converted | measure |  |
| 6 | calculated member | `[Measures].[Internet Ratio to Parent Product]` | B | pattern | measure |  |
| 7 | calculated member | `[Measures].[Growth in Customer Base]` | B | pattern | measure |  |
| 8 | calculated member | `[Measures].[Reseller Gross Profit]` | A | converted | measure |  |
| 9 | calculated member | `[Measures].[Reseller Gross Profit Margin]` | A | converted | measure |  |
| 10 | calculated member | `[Measures].[Reseller Average Unit Price]` | A | converted | measure |  |
| 11 | calculated member | `[Measures].[Reseller Average Sales Amount]` | A | converted | measure |  |
| 12 | calculated member | `[Measures].[Reseller Ratio to All Products]` | A | converted | measure |  |
| 13 | calculated member | `[Measures].[Reseller Ratio to Parent Product]` | B | pattern | measure |  |
| 14 | calculated member | `[Measures].[Discount Percentage]` | A | converted | measure |  |
| 15 | calculated member | `[Measures].[Average Unit Price]` | A | converted | measure |  |
| 16 | calculated member | `[Measures].[Average Sales Amount]` | A | converted | measure |  |
| 17 | named set | `[Long Lead Products]` | B | pattern | calculated column (flag) |  |
| 18 | named set | `[Core Product Group]` | C | manual | none | set expression DRILLDOWNMEMBER |
| 19 | named set | `[Large Resellers]` | C | manual | none | member name '81 - 100' of a discretized attribute (bucket names exist only in MD) |
| 20 | named set | `[High Discount Promotions]` | B | pattern | calculated column (flag) |  |
| 21 | named set (dynamic) | `[Top 25 Selling Products]` | B | pattern | flag measure |  |
| 22 | named set (dynamic) | `[Top 50 Customers]` | B | pattern | flag measure |  |
| 23 | named set (dynamic) | `[Negative Margin Products]` | B | pattern | flag measure |  |
| 24 | calculated member | `[Measures].[Gross Profit]` | A | converted | measure |  |
| 25 | calculated member | `[Measures].[Gross Profit Margin]` | A | converted | measure |  |
| 26 | calculated member | `[Measures].[Ratio to All Products]` | A | converted | measure |  |
| 27 | calculated member | `[Measures].[Ratio to Parent Product]` | B | pattern | measure |  |
| 28 | SCOPE | `SCOPE #28` | C | manual | measure | member range (A : B) in a SCOPE (in Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal].[Month].Members )); [Sales Amount Quota]: reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): MD evaluates those cells in the same pass, recursively |
|  | KPI | `Growth in Customer Base` | B | pattern | kpi |  |
|  | KPI | `Product Gross Profit Margin` | B | pattern | kpi |  |
|  | KPI | `Revenue` | C | manual | kpi | goal or status not translatable |
|  | KPI | `Channel Revenue` | B | pattern | kpi |  |
|  | KPI | `Internet Revenue` | C | manual | kpi | goal or status not translatable |

## Script order and dependencies

Every statement in script order with the measures it assigns / defines (writes) and reads. A statement that reads a measure which is not converted is `blocked` (its numbers would be wrong); stored measures with refused assignments are read with a note.

| # | object | writes | reads | class | status |
|---|---|---|---|---|---|
| 1 | `[Measures].[Internet Gross Profit]` | Internet Gross Profit | Internet Sales Amount, Internet Total Product Cost | A | converted |
| 2 | `[Measures].[Internet Gross Profit Margin]` | Internet Gross Profit Margin | Internet Sales Amount, Internet Total Product Cost | A | converted |
| 3 | `[Measures].[Internet Average Unit Price]` | Internet Average Unit Price | Internet Transaction Count, Internet Unit Price | A | converted |
| 4 | `[Measures].[Internet Average Sales Amount]` | Internet Average Sales Amount | Internet Order Count, Internet Sales Amount | A | converted |
| 5 | `[Measures].[Internet Ratio to All Products]` | Internet Ratio to All Products | Internet Sales Amount | A | converted |
| 6 | `[Measures].[Internet Ratio to Parent Product]` | Internet Ratio to Parent Product | Internet Sales Amount | B | pattern |
| 7 | `[Measures].[Growth in Customer Base]` | Growth in Customer Base | Customer Count | B | pattern |
| 8 | `[Measures].[Reseller Gross Profit]` | Reseller Gross Profit | Reseller Sales Amount, Reseller Total Product Cost | A | converted |
| 9 | `[Measures].[Reseller Gross Profit Margin]` | Reseller Gross Profit Margin | Reseller Sales Amount, Reseller Total Product Cost | A | converted |
| 10 | `[Measures].[Reseller Average Unit Price]` | Reseller Average Unit Price | Reseller Transaction Count, Reseller Unit Price | A | converted |
| 11 | `[Measures].[Reseller Average Sales Amount]` | Reseller Average Sales Amount | Reseller Order Count, Reseller Sales Amount | A | converted |
| 12 | `[Measures].[Reseller Ratio to All Products]` | Reseller Ratio to All Products | Reseller Sales Amount | A | converted |
| 13 | `[Measures].[Reseller Ratio to Parent Product]` | Reseller Ratio to Parent Product | Reseller Sales Amount | B | pattern |
| 14 | `[Measures].[Discount Percentage]` | Discount Percentage | Discount Amount, Reseller Sales Amount | A | converted |
| 15 | `[Measures].[Average Unit Price]` | Average Unit Price | Transaction Count, Unit Price | A | converted |
| 16 | `[Measures].[Average Sales Amount]` | Average Sales Amount | Order Count, Sales Amount | A | converted |
| 17 | `[Long Lead Products]` | - | - | B | pattern |
| 18 | `[Core Product Group]` | - | - | C | manual |
| 19 | `[Large Resellers]` | - | - | C | manual |
| 20 | `[High Discount Promotions]` | - | - | B | pattern |
| 21 | `[Top 25 Selling Products]` | - | Sales Amount | B | pattern |
| 22 | `[Top 50 Customers]` | - | Internet Sales Amount | B | pattern |
| 23 | `[Negative Margin Products]` | - | Gross Profit Margin | B | pattern |
| 24 | `[Measures].[Gross Profit]` | Gross Profit | Sales Amount, Total Product Cost | A | converted |
| 25 | `[Measures].[Gross Profit Margin]` | Gross Profit Margin | Sales Amount, Total Product Cost | A | converted |
| 26 | `[Measures].[Ratio to All Products]` | Ratio to All Products | Sales Amount | A | converted |
| 27 | `[Measures].[Ratio to Parent Product]` | Ratio to Parent Product | Sales Amount | B | pattern |
| 28 | `SCOPE #28` | Sales Amount Quota | Reseller Sales Amount | C | manual |
|  | `Growth in Customer Base` | - | Growth in Customer Base | B | pattern |
|  | `Product Gross Profit Margin` | - | Gross Profit Margin | B | pattern |
|  | `Revenue` | - | Sales Amount | C | manual |
|  | `Channel Revenue` | - | Reseller Sales Amount, Sales Amount Quota | B | pattern |
|  | `Internet Revenue` | - | Internet Sales Amount | C | manual |

## statement #0 (CALCULATE, A, dropped)

```mdx
Calculate
```

- Default aggregation pass; Tabular measures aggregate by themselves.

## [Measures].[Internet Gross Profit] (calculated member, A, converted)

```mdx
[Measures].[Internet Sales Amount] 
    - 
    [Measures].[Internet Total Product Cost]
```

```tmdl
measure 'Internet Gross Profit' = [Internet Sales Amount] - [Internet Total Product Cost]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Gross Profit Margin] (calculated member, A, converted)

```mdx
( 
      [Measures].[Internet Sales Amount] 
      - 
      [Measures].[Internet Total Product Cost] 
    ) 
    /
    [Measures].[Internet Sales Amount]
```

```tmdl
measure 'Internet Gross Profit Margin' = CONVERT(([Internet Sales Amount] - [Internet Total Product Cost]), DOUBLE) / [Internet Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Average Unit Price] (calculated member, A, converted)

```mdx
[Measures].[Internet Unit Price] 
    /
    [Measures].[Internet Transaction Count]
```

```tmdl
measure 'Internet Average Unit Price' = CONVERT([Internet Unit Price], DOUBLE) / [Internet Transaction Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Average Sales Amount] (calculated member, A, converted)

```mdx
[Measures].[Internet Sales Amount] 
    /
    [Measures].[Internet Order Count]
```

```tmdl
measure 'Internet Average Sales Amount' = CONVERT([Internet Sales Amount], DOUBLE) / [Internet Order Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Ratio to All Products] (calculated member, A, converted)

```mdx
[Measures].[Internet Sales Amount]
    /
    ( 
      Root( [Product] ),
      [Measures].[Internet Sales Amount] 
    )
```

```tmdl
measure 'Internet Ratio to All Products' = CONVERT([Internet Sales Amount], DOUBLE) / CALCULATE([Internet Sales Amount], REMOVEFILTERS('Product'))
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Ratio to Parent Product] (calculated member, B, pattern)

```mdx
Case

        When [Product].[Product Categories].CurrentMember.Level.Ordinal 
             = 0
        Then 1

        Else [Measures].[Internet Sales Amount]
             /
             ( [Product].[Product Categories].CurrentMember.Parent,
               [Measures].[Internet Sales Amount] )

    End
```

```tmdl
measure 'Internet Ratio to Parent Product' = ```
		VAR AtProduct =
		    (ISINSCOPE('Product'[Product]) || ((ISFILTERED('Product'[Product]) || ISFILTERED('Product'[ProductKey])) && HASONEVALUE('Product'[Product])))
		VAR AtSubcategory =
		    (ISINSCOPE('Product'[Subcategory]) || ((ISFILTERED('Product'[Subcategory]) || ISFILTERED('Product'[Subcategory Key])) && HASONEVALUE('Product'[Subcategory])))
		VAR AtCategory =
		    (ISINSCOPE('Product'[Category]) || ((ISFILTERED('Product'[Category]) || ISFILTERED('Product'[Category Key])) && HASONEVALUE('Product'[Category])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtProduct, CALCULATE([Internet Sales Amount], REMOVEFILTERS('Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Subcategory])),
		        AtSubcategory, CALCULATE([Internet Sales Amount], REMOVEFILTERS('Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Category])),
		        AtCategory, CALCULATE([Internet Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtProduct || AtSubcategory || AtCategory), 1,
		        CONVERT([Internet Sales Amount], DOUBLE) / Value1)
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both.

## [Measures].[Growth in Customer Base] (calculated member, B, pattern)

```mdx
Case

        When [Date].[Fiscal].CurrentMember.Level.Ordinal = 0
        Then "NA"

        When IsEmpty
             (  
               ( 
                 [Date].[Fiscal].CurrentMember.PrevMember, 
                 [Measures].[Customer Count] 
               ) 
             ) 
        Then Null

        Else ( 
               ( [Date].[Fiscal].CurrentMember, [Measures].[Customer Count] ) 
               -
               ( [Date].[Fiscal].PrevMember, [Measures].[Customer Count] ) 
             ) 
             /
             ( [Date].[Fiscal].PrevMember,[Measures].[Customer Count] )

    End
```

```tmdl
measure 'Growth in Customer Base' = ```
		VAR AtDate =
		    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
		VAR AtMonthName =
		    (ISINSCOPE('Date'[Month Name]) || ((ISFILTERED('Date'[Month Name]) || ISFILTERED('Date'[Month Name Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month Name])) && HASONEVALUE('Date'[Month Name])))
		VAR AtFiscalQuarter =
		    (ISINSCOPE('Date'[Fiscal Quarter]) || ((ISFILTERED('Date'[Fiscal Quarter]) || ISFILTERED('Date'[Fiscal Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Quarter])) && HASONEVALUE('Date'[Fiscal Quarter])))
		VAR AtFiscalSemester =
		    (ISINSCOPE('Date'[Fiscal Semester]) || ((ISFILTERED('Date'[Fiscal Semester]) || ISFILTERED('Date'[Fiscal Semester Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Semester])) && HASONEVALUE('Date'[Fiscal Semester])))
		VAR AtFiscalYear =
		    (ISINSCOPE('Date'[Fiscal Year]) || ((ISFILTERED('Date'[Fiscal Year]) || ISFILTERED('Date'[Fiscal Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Year])) && HASONEVALUE('Date'[Fiscal Year])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtDate, CALCULATE([Customer Count], DATEADD('Date'[Date ValueColumn], -1, DAY)),
		        AtMonthName, CALCULATE([Customer Count], DATEADD('Date'[Date ValueColumn], -1, MONTH)),
		        AtFiscalQuarter, CALCULATE([Customer Count], DATEADD('Date'[Date ValueColumn], -1, QUARTER)),
		        AtFiscalSemester, CALCULATE([Customer Count], DATEADD('Date'[Date ValueColumn], -6, MONTH)),
		        AtFiscalYear, CALCULATE([Customer Count], DATEADD('Date'[Date ValueColumn], -1, YEAR)),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtDate || AtMonthName || AtFiscalQuarter || AtFiscalSemester || AtFiscalYear), BLANK(),
		        ISBLANK(Value1), BLANK(),
		        CONVERT(([Customer Count] - Value1), DOUBLE) / Value1)
		```
```

- The MDX expression returns a text label ("NA") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure.
- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX PrevMember/Lag is positional (previous member of the level); DATEADD shifts dates. Equal for complete calendar periods; differs for partial periods at the edges of the date table, for levels that are not whole months/quarters/years, and when members are missing.

## [Measures].[Reseller Gross Profit] (calculated member, A, converted)

```mdx
[Measures].[Reseller Sales Amount] 
    - 
    [Measures].[Reseller Total Product Cost]
```

```tmdl
measure 'Reseller Gross Profit' = [Reseller Sales Amount] - [Reseller Total Product Cost]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Gross Profit Margin] (calculated member, A, converted)

```mdx
( 
      [Measures].[Reseller Sales Amount] 
      - 
      [Measures].[Reseller Total Product Cost] 
    ) 
    /
    [Measures].[Reseller Sales Amount]
```

```tmdl
measure 'Reseller Gross Profit Margin' = CONVERT(([Reseller Sales Amount] - [Reseller Total Product Cost]), DOUBLE) / [Reseller Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Average Unit Price] (calculated member, A, converted)

```mdx
[Measures].[Reseller Unit Price] 
    /
    [Measures].[Reseller Transaction Count]
```

```tmdl
measure 'Reseller Average Unit Price' = CONVERT([Reseller Unit Price], DOUBLE) / [Reseller Transaction Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Average Sales Amount] (calculated member, A, converted)

```mdx
[Measures].[Reseller Sales Amount] 
    /
    [Measures].[Reseller Order Count]
```

```tmdl
measure 'Reseller Average Sales Amount' = CONVERT([Reseller Sales Amount], DOUBLE) / [Reseller Order Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Ratio to All Products] (calculated member, A, converted)

```mdx
[Measures].[Reseller Sales Amount]
    /
    ( 
      Root( [Product] ),
      [Measures].[Reseller Sales Amount] 
    )
```

```tmdl
measure 'Reseller Ratio to All Products' = CONVERT([Reseller Sales Amount], DOUBLE) / CALCULATE([Reseller Sales Amount], REMOVEFILTERS('Product'))
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Ratio to Parent Product] (calculated member, B, pattern)

```mdx
Case

        When [Product].[Product Categories].CurrentMember.Level.Ordinal 
             = 0
        Then 1

        Else [Measures].[Reseller Sales Amount]
             /
             ( [Product].[Product Categories].CurrentMember.Parent,
               [Measures].[Reseller Sales Amount] )

    End
```

```tmdl
measure 'Reseller Ratio to Parent Product' = ```
		VAR AtProduct =
		    (ISINSCOPE('Product'[Product]) || ((ISFILTERED('Product'[Product]) || ISFILTERED('Product'[ProductKey])) && HASONEVALUE('Product'[Product])))
		VAR AtSubcategory =
		    (ISINSCOPE('Product'[Subcategory]) || ((ISFILTERED('Product'[Subcategory]) || ISFILTERED('Product'[Subcategory Key])) && HASONEVALUE('Product'[Subcategory])))
		VAR AtCategory =
		    (ISINSCOPE('Product'[Category]) || ((ISFILTERED('Product'[Category]) || ISFILTERED('Product'[Category Key])) && HASONEVALUE('Product'[Category])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtProduct, CALCULATE([Reseller Sales Amount], REMOVEFILTERS('Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Subcategory])),
		        AtSubcategory, CALCULATE([Reseller Sales Amount], REMOVEFILTERS('Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Category])),
		        AtCategory, CALCULATE([Reseller Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtProduct || AtSubcategory || AtCategory), 1,
		        CONVERT([Reseller Sales Amount], DOUBLE) / Value1)
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both.

## [Measures].[Discount Percentage] (calculated member, A, converted)

```mdx
[Measures].[Discount Amount] 
    / 
    [Measures].[Reseller Sales Amount]
```

```tmdl
measure 'Discount Percentage' = CONVERT([Discount Amount], DOUBLE) / [Reseller Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Average Unit Price] (calculated member, A, converted)

```mdx
[Measures].[Unit Price] 
    /
    [Measures].[Transaction Count]
```

```tmdl
measure 'Average Unit Price' = CONVERT([Unit Price], DOUBLE) / [Transaction Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Average Sales Amount] (calculated member, A, converted)

```mdx
[Measures].[Sales Amount] 
    /
    [Measures].[Order Count]
```

```tmdl
measure 'Average Sales Amount' = CONVERT([Sales Amount], DOUBLE) / [Order Count]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Long Lead Products] (named set, B, pattern)

```mdx
Exists
    (
       [Product].[Model Name].[Model Name].Members,
       [Product].[Days to Manufacture].&[4]
    ) 
,
Display_Folder = 'Sets'
```

```tmdl
column 'Long Lead Products' = 'Product'[Model Name] IN SELECTCOLUMNS(FILTER(ALL('Product'), 'Product'[Days to Manufacture] = 4), "@k", 'Product'[Model Name])
	dataType: boolean
```

- Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

## [Core Product Group] (named set, C, manual)

```mdx
DrillDownMember
    (
      [Product].[Product Categories].[Category].Members, 
      [Product].[Product Categories].[Category].[Bikes]
    ) 
,
Display_Folder = 'Sets'
```

Not mapped: set expression DRILLDOWNMEMBER

- Named sets have no Tabular object; DrillDownMember-style layout sets belong to the report (bookmarks / visual hierarchy).

## [Large Resellers] (named set, C, manual)

```mdx
Exists
    (
       [Reseller].[Reseller].[Reseller].Members,
       [Reseller].[Number of Employees].[Number of Employees].[81 - 100]
    ) 
,
Display_Folder = 'Sets'
```

Not mapped: member name '81 - 100' of a discretized attribute (bucket names exist only in MD)

- Named sets have no Tabular object; DrillDownMember-style layout sets belong to the report (bookmarks / visual hierarchy).

## [High Discount Promotions] (named set, B, pattern)

```mdx
Exists
    (
       [Promotion].[Promotion].[Promotion].Members,
       Filter
       (
		  [Promotion].[Discount Percent].[Discount Percent].Members,
	      [Promotion].[Discount Percent].CurrentMember.MemberValue >= .30
	   )
    ) 
,
Display_Folder = 'Sets'
```

```tmdl
column 'High Discount Promotions' = 'Promotion'[Discount Percent ValueColumn] >= .30
	dataType: boolean
```

- Set on the key attribute: the flag is the row condition itself (exact).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

## [Top 25 Selling Products] (named set (dynamic), B, pattern)

```mdx
TopCount
    (
       [Product].[Product].[Product].Members,
       25,
       [Measures].[Sales Amount]
    ) 
,
Display_Folder = 'Sets'
```

```tmdl
measure 'Top 25 Selling Products Flag' = IF(ISINSCOPE('Product'[Product]) && NOT ISEMPTY(FILTER(TOPN(25, ALLSELECTED('Product'[ProductKey], 'Product'[Product], 'Product'[Product Sort]), [Sales Amount], DESC), 'Product'[Product] = SELECTEDVALUE('Product'[Product]))), 1)
```

- Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED stands for the query context of a dynamic set; the measure is evaluated per cell, the MDX set once per query.
- TopCount returns exactly N members; TOPN and RANKX keep ties, so the flag can mark more than N members. Members with an empty measure rank as 0.
- Ranked by member key 'Product'[ProductKey]: members that share a caption stay separate, so the set can show fewer captions than N. A key with two captions would split into two rows.
- A filter on another column of the table stays in context: rows of Category -> Product give the top N per category, the MDX set is global.

## [Top 50 Customers] (named set (dynamic), B, pattern)

```mdx
TopCount
    (
       [Customer].[Customer].[Customer].Members,
       50,
       [Measures].[Internet Sales Amount]
    ) 
,
Display_Folder = 'Sets'
```

```tmdl
measure 'Top 50 Customers Flag' = IF(ISINSCOPE('Customer'[Customer]) && NOT ISEMPTY(FILTER(TOPN(50, ALLSELECTED('Customer'[CustomerKey], 'Customer'[Customer], 'Customer'[Customer Sort]), [Internet Sales Amount], DESC), 'Customer'[Customer] = SELECTEDVALUE('Customer'[Customer]))), 1)
```

- Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED stands for the query context of a dynamic set; the measure is evaluated per cell, the MDX set once per query.
- TopCount returns exactly N members; TOPN and RANKX keep ties, so the flag can mark more than N members. Members with an empty measure rank as 0.
- Ranked by member key 'Customer'[CustomerKey]: members that share a caption stay separate, so the set can show fewer captions than N. A key with two captions would split into two rows.
- A filter on another column of the table stays in context: rows of Category -> Product give the top N per category, the MDX set is global.

## [Negative Margin Products] (named set (dynamic), B, pattern)

```mdx
Filter
    (
       [Product].[Subcategory].[Subcategory], 
       [Measures].[Gross Profit Margin] < 0
    )
,
Display_Folder = 'Sets'
```

```tmdl
measure 'Negative Margin Products Flag' = IF(ISINSCOPE('Product'[Subcategory]) && [Gross Profit Margin] < 0, 1)
```

- Dynamic set -> flag measure used as a visual-level filter (= 1) on 'Product'[Subcategory]. Members that share a caption are evaluated together.

## [Measures].[Gross Profit] (calculated member, A, converted)

```mdx
[Measures].[Sales Amount] 
    - 
    [Measures].[Total Product Cost]
```

```tmdl
measure 'Gross Profit' = [Sales Amount] - [Total Product Cost]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Gross Profit Margin] (calculated member, A, converted)

```mdx
( 
      [Measures].[Sales Amount] 
      - 
      [Measures].[Total Product Cost] 
    ) 
    /
    [Measures].[Sales Amount]
```

```tmdl
measure 'Gross Profit Margin' = CONVERT(([Sales Amount] - [Total Product Cost]), DOUBLE) / [Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Ratio to All Products] (calculated member, A, converted)

```mdx
[Measures].[Sales Amount]
    /
    ( 
      Root( [Product] ),
      [Measures].[Sales Amount] 
    )
```

```tmdl
measure 'Ratio to All Products' = CONVERT([Sales Amount], DOUBLE) / CALCULATE([Sales Amount], REMOVEFILTERS('Product'))
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Ratio to Parent Product] (calculated member, B, pattern)

```mdx
Case

        When [Product].[Product Categories].CurrentMember.Level.Ordinal 
             = 0
        Then 1

        Else [Measures].[Sales Amount]
             /
             ( [Product].[Product Categories].CurrentMember.Parent,
               [Measures].[Sales Amount] )

    End
```

```tmdl
measure 'Ratio to Parent Product' = ```
		VAR AtProduct =
		    (ISINSCOPE('Product'[Product]) || ((ISFILTERED('Product'[Product]) || ISFILTERED('Product'[ProductKey])) && HASONEVALUE('Product'[Product])))
		VAR AtSubcategory =
		    (ISINSCOPE('Product'[Subcategory]) || ((ISFILTERED('Product'[Subcategory]) || ISFILTERED('Product'[Subcategory Key])) && HASONEVALUE('Product'[Subcategory])))
		VAR AtCategory =
		    (ISINSCOPE('Product'[Category]) || ((ISFILTERED('Product'[Category]) || ISFILTERED('Product'[Category Key])) && HASONEVALUE('Product'[Category])))
		VAR Value1 =
		    SWITCH(TRUE(),
		        AtProduct, CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Subcategory])),
		        AtSubcategory, CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort]), VALUES('Product'[Category])),
		        AtCategory, CALCULATE([Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product], 'Product'[ProductKey], 'Product'[Product Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])),
		        BLANK())
		RETURN
		    SWITCH(TRUE(),
		        NOT (AtProduct || AtSubcategory || AtCategory), 1,
		        CONVERT([Sales Amount], DOUBLE) / Value1)
		```
```

- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both.

## SCOPE #28 (SCOPE, C, manual)

```mdx
Scope 
 ( 
    [Date].[Fiscal Year].&[2013],
    [Date].[Fiscal].[Fiscal Quarter].Members,
    [Measures].[Sales Amount Quota]
 );
This = ParallelPeriod                             
          ( 
             [Date].[Fiscal].[Fiscal Year], 1,
             [Date].[Fiscal].CurrentMember 
          ) * 1.35;
Scope 
  ( 
     [Date].[Fiscal Year].&[2011],
     [Date].[Fiscal].[Month].Members 
  );
This = [Date].[Fiscal].CurrentMember.Parent / 3;
Freeze 
  ( 
     [Date].[Fiscal].[Fiscal Quarter].Members, 
     [Measures].[Sales Amount Quota] 
  );
Scope 
  ( 
     [Date].[Fiscal Year].&[2012] : Null,
     [Date].[Fiscal].[Month].Members
  );
This = 
   ( 
     ParallelPeriod         
     ( 
        [Date].[Fiscal].[Fiscal Year], 1,
        [Date].[Fiscal].CurrentMember 
     ),
     [Measures].[Reseller Sales Amount] 
   )
   /
   ( 
     ParallelPeriod         
     ( 
        [Date].[Fiscal].[Fiscal Year], 1,
        [Date].[Fiscal].CurrentMember.Parent 
     ),
     [Measures].[Reseller Sales Amount] 
   );
This = [Measures].CurrentMember * [Date].[Fiscal].Parent;
END SCOPE
```

Not mapped: member range (A : B) in a SCOPE (in Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal].[Month].Members )); [Sales Amount Quota]: reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): MD evaluates those cells in the same pass, recursively

- MD evaluates assignments in script order; the converter only rewrites them when every assignment on the measure has a proven DAX equivalent. Otherwise materialize the values in ETL or rewrite the measure by hand and validate it per level (validate_scope.py).

## Growth in Customer Base (KPI, B, pattern)

```mdx
VALUE: [Measures].[Growth in Customer Base]
GOAL: Case When [Date].[Fiscal].CurrentMember.Level Is [Date].[Fiscal].[Fiscal Year] Then .30 When [Date].[Fiscal].CurrentMember.Level Is [Date].[Fiscal].[Fiscal Semester] Then .15 When [Date].[Fiscal].CurrentMember.Level Is [Date].[Fiscal].[Fiscal Quarter] Then .075 When [Date].[Fiscal].CurrentMember.Level Is [Date].[Fiscal].[Month] Then .025 Else "NA" End
STATUS: Case When KpiValue( "Growth in Customer Base" ) >= KpiGoal ( "Growth in Customer Base" ) Then 1 When KpiValue( "Growth in Customer Base" ) >= KpiGoal ( "Growth in Customer Base" ) * .90 And KpiValue( "Growth in Customer Base" ) < KpiGoal ( "Growth in Customer Base" ) Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Growth in Customer Base" ) - ( KpiValue( "Growth in Customer Base" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Growth in Customer Base" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Growth in Customer Base" ) - ( KpiValue( "Growth in Customer Base" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Growth in Customer Base" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Growth in Customer Base Goal' = ```
		VAR AtDate =
		    (ISINSCOPE('Date'[Date]) || ((ISFILTERED('Date'[Date]) || ISFILTERED('Date'[DateKey]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Date])) && HASONEVALUE('Date'[Date])))
		VAR AtMonthName =
		    (ISINSCOPE('Date'[Month Name]) || ((ISFILTERED('Date'[Month Name]) || ISFILTERED('Date'[Month Name Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Month Name])) && HASONEVALUE('Date'[Month Name])))
		VAR AtFiscalQuarter =
		    (ISINSCOPE('Date'[Fiscal Quarter]) || ((ISFILTERED('Date'[Fiscal Quarter]) || ISFILTERED('Date'[Fiscal Quarter Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Quarter])) && HASONEVALUE('Date'[Fiscal Quarter])))
		VAR AtFiscalSemester =
		    (ISINSCOPE('Date'[Fiscal Semester]) || ((ISFILTERED('Date'[Fiscal Semester]) || ISFILTERED('Date'[Fiscal Semester Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Semester])) && HASONEVALUE('Date'[Fiscal Semester])))
		VAR AtFiscalYear =
		    (ISINSCOPE('Date'[Fiscal Year]) || ((ISFILTERED('Date'[Fiscal Year]) || ISFILTERED('Date'[Fiscal Year Key]) || ISFILTERED('Date'[Date ValueColumn]) && ISCROSSFILTERED('Date'[Fiscal Year])) && HASONEVALUE('Date'[Fiscal Year])))
		RETURN
		    SWITCH(TRUE(),
		        AtFiscalYear && NOT (AtFiscalSemester || AtFiscalQuarter || AtMonthName || AtDate), .30,
		        AtFiscalSemester && NOT (AtFiscalQuarter || AtMonthName || AtDate), .15,
		        AtFiscalQuarter && NOT (AtMonthName || AtDate), .075,
		        AtMonthName && NOT (AtDate), .025,
		        BLANK())
		```
	isHidden

measure 'Growth in Customer Base'
	kpi
		targetExpression = [Growth in Customer Base Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    [Growth in Customer Base] >= [Growth in Customer Base Goal], 1,
				    [Growth in Customer Base] >= [Growth in Customer Base Goal] * .90 && [Growth in Customer Base] < [Growth in Customer Base Goal], 0,
				    -1)
				```
		statusGraphic: Road Signs
```

- The MDX expression returns a text label ("NA") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure.
- CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member.
- Empty cells: MDX treats an empty operand as 0 when the other operand is not empty (empty * 5 = 0); DAX BLANK() * 5 = BLANK(). Values agree, display of zero vs blank differs.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Growth in Customer Base Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Road Signs', trend 'Standard Arrow'): check that the Tabular client knows the name.

## Product Gross Profit Margin (KPI, B, pattern)

```mdx
VALUE: [Measures].[Gross Profit Margin]
GOAL: Case When [Product].[Category].CurrentMember Is [Product].[Category].[Accessories] Then .40 When [Product].[Category].CurrentMember Is [Product].[Category].[Bikes] Then .12 When [Product].[Category].CurrentMember Is [Product].[Category].[Clothing] Then .20 When [Product].[Category].CurrentMember Is [Product].[Category].[Components] Then .10 Else .12 End
STATUS: Case When KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) >= .90 Then 1 When KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) < .90 And KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) >= .80 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Product Gross Profit Margin" ) - ( KpiValue( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Product Gross Profit Margin" ) - ( KpiValue( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Product Gross Profit Margin Goal' = ```
		SWITCH(TRUE(),
		    SELECTEDVALUE('Product'[Category]) == "Accessories", .40,
		    SELECTEDVALUE('Product'[Category]) == "Bikes", .12,
		    SELECTEDVALUE('Product'[Category]) == "Clothing", .20,
		    SELECTEDVALUE('Product'[Category]) == "Components", .10,
		    .12)
		```
	isHidden

measure 'Gross Profit Margin'
	kpi
		targetExpression = [Product Gross Profit Margin Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Gross Profit Margin], DOUBLE) / [Product Gross Profit Margin Goal] >= .90, 1,
				    CONVERT([Gross Profit Margin], DOUBLE) / [Product Gross Profit Margin Goal] < .90 && CONVERT([Gross Profit Margin], DOUBLE) / [Product Gross Profit Margin Goal] >= .80, 0,
				    -1)
				```
		statusGraphic: Cylinder
```

- CurrentMember IS <member> becomes SELECTEDVALUE(column) == value: true also when a slicer leaves exactly that one member, false at levels above the member's attribute.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Product Gross Profit Margin Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Cylinder', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name.

## Revenue (KPI, C, manual)

```mdx
VALUE: [Measures].[Sales Amount]
GOAL: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then [Measures].[Sales Amount] Else 1.15 * ( [Measures].[Sales Amount], ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) End
STATUS: Case When KpiValue( "Revenue" ) / KpiGoal( "Revenue" ) > 1 Then 1 When KpiValue( "Revenue" ) / KpiGoal( "Revenue" ) <= 1 And KpiValue( "Revenue" ) / KpiGoal( "Revenue" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Revenue" ) - ( KpiValue( "Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Revenue" ) - ( KpiValue( "Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Sales Amount'
	kpi
```

Not mapped: goal or status not translatable

- goal: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- status: not translated (KPI Revenue goal not available).
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name.

## Channel Revenue (KPI, B, pattern)

```mdx
VALUE: [Measures].[Reseller Sales Amount]
GOAL: [Measures].[Sales Amount Quota]
STATUS: Case When KpiValue( "Channel Revenue" ) / KpiGoal( "Channel Revenue" ) > 1 Then 1 When KpiValue( "Channel Revenue" ) / KpiGoal( "Channel Revenue" ) <= 1 And KpiValue( "Channel Revenue" ) / KpiGoal( "Channel Revenue" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Channel Revenue" ) - ( KpiValue( "Channel Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Channel Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Channel Revenue" ) - ( KpiValue( "Channel Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Channel Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Channel Revenue Goal' = [Sales Amount Quota]
	isHidden

measure 'Reseller Sales Amount'
	kpi
		targetExpression = [Channel Revenue Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Reseller Sales Amount], DOUBLE) / [Channel Revenue Goal] > 1, 1,
				    CONVERT([Reseller Sales Amount], DOUBLE) / [Channel Revenue Goal] <= 1 && CONVERT([Reseller Sales Amount], DOUBLE) / [Channel Revenue Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Cylinder
```

- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Channel Revenue Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name.
- Reads [Sales Amount Quota], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

## Internet Revenue (KPI, C, manual)

```mdx
VALUE: [Measures].[Internet Sales Amount]
GOAL: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then [Measures].[Internet Sales Amount] Else 1.10 * ( [Measures].[Internet Sales Amount], ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) End
STATUS: Case When KpiValue( "Internet Revenue" ) / KpiGoal( "Internet Revenue" ) > 1 Then 1 When KpiValue( "Internet Revenue" ) / KpiGoal( "Internet Revenue" ) <= 1 And KpiValue( "Internet Revenue" ) / KpiGoal( "Internet Revenue" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Internet Revenue" ) - ( KpiValue( "Internet Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Internet Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Internet Revenue" ) - ( KpiValue( "Internet Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Internet Revenue" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Internet Sales Amount'
	kpi
```

Not mapped: goal or status not translatable

- goal: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- status: not translated (KPI Internet Revenue goal not available).
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name.

