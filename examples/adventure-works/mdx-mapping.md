# MDX mapping – Adventure Works

- Source: `AWDW2019Multidimensional-EE`
- Classes: **A** deterministic and equal, **B** pattern (verify with numbers), **C** no DAX equivalent.
- Counts: ALTER CUBE B: 1, CALCULATE A: 1, KPI B: 10, KPI C: 2, SCOPE B: 1, SCOPE C: 2, assignment B: 2, assignment C: 1, calculated member A: 16, calculated member B: 5, calculated member (non-measure) B: 2, named set B: 6, named set C: 2, named set (dynamic) B: 3

| # | kind | object | class | status | target | reason |
|---|---|---|---|---|---|---|
| 0 | CALCULATE | `statement #0` | A | dropped | none |  |
| 1 | ALTER CUBE | `statement #1` | B | generator | measure guards |  |
| 2 | SCOPE | `SCOPE #2` | C | dropped | none | Cell LANGUAGE (locale for currency formatting) has no Tabular equivalent. |
| 5 | calculated member | `[Measures].[Internet Gross Profit]` | A | converted | measure |  |
| 6 | calculated member | `[Measures].[Internet Gross Profit Margin]` | A | converted | measure |  |
| 7 | calculated member | `[Measures].[Internet Average Unit Price]` | A | converted | measure |  |
| 8 | calculated member | `[Measures].[Internet Average Sales Amount]` | A | converted | measure |  |
| 9 | calculated member | `[Measures].[Internet Ratio to All Products]` | A | converted | measure |  |
| 10 | calculated member | `[Measures].[Internet Ratio to Parent Product]` | B | pattern | measure |  |
| 11 | calculated member | `[Measures].[Growth in Customer Base]` | B | pattern | measure |  |
| 12 | calculated member | `[Measures].[Reseller Gross Profit]` | A | converted | measure |  |
| 13 | calculated member | `[Measures].[Reseller Gross Profit Margin]` | A | converted | measure |  |
| 14 | calculated member | `[Measures].[Reseller Average Unit Price]` | A | converted | measure |  |
| 15 | calculated member | `[Measures].[Reseller Average Sales Amount]` | A | converted | measure |  |
| 16 | calculated member | `[Measures].[Reseller Ratio to All Products]` | A | converted | measure |  |
| 17 | calculated member | `[Measures].[Reseller Ratio to Parent Product]` | B | pattern | measure |  |
| 18 | calculated member | `[Measures].[Discount Percentage]` | A | converted | measure |  |
| 19 | calculated member | `[Measures].[Average Unit Price]` | A | converted | measure |  |
| 20 | calculated member | `[Measures].[Average Sales Amount]` | A | converted | measure |  |
| 21 | named set (dynamic) | `[Top 25 Selling Products]` | B | pattern | flag measure |  |
| 22 | named set (dynamic) | `[Top 50 Customers]` | B | pattern | flag measure |  |
| 23 | named set (dynamic) | `[Negative Margin Products]` | B | pattern | flag measure |  |
| 24 | named set | `[New Product Models FY 2011]` | B | pattern | calculated column (flag) |  |
| 25 | named set | `[New Product Models FY 2012]` | B | pattern | calculated column (flag) |  |
| 26 | named set | `[New Product Models FY 2013]` | B | pattern | calculated column (flag) |  |
| 27 | named set | `[Long Lead Products]` | B | pattern | calculated column (flag) |  |
| 28 | named set | `[Core Product Group]` | C | manual | none | set expression DRILLDOWNMEMBER |
| 29 | named set | `[Large Resellers]` | C | manual | none | member name '81 - 100' of a discretized attribute (bucket names exist only in MD) |
| 30 | named set | `[High Discount Promotions]` | B | pattern | calculated column (flag) |  |
| 31 | calculated member | `[Measures].[Gross Profit]` | A | converted | measure |  |
| 32 | calculated member | `[Measures].[Gross Profit Margin]` | A | converted | measure |  |
| 33 | calculated member | `[Measures].[Expense to Revenue Ratio]` | B | pattern | measure |  |
| 34 | calculated member | `[Measures].[Ratio to All Products]` | A | converted | measure |  |
| 35 | calculated member | `[Measures].[Ratio to Parent Product]` | B | pattern | measure |  |
| 36 | SCOPE | `SCOPE #36` | C | manual | measure | member range (A : B) in a SCOPE (in Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal].[Month].Members )); [Sales Amount Quota]: reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): MD evaluates those cells in the same pass, recursively |
| 47 | SCOPE | `SCOPE #47` | B | pattern | format string expression (Amount) |  |
| 50 | named set | `[Summary P&L]` | B | pattern | calculated table |  |
| 51 | calculated member (non-measure) | `[Scenario].[Scenario].[Budget Variance]` | B | pattern | calculation item |  |
| 52 | assignment | `FORMAT_STRING([Scenario].[Scenario].[Budget Variance])` | B | pattern | format string expression |  |
| 53 | calculated member (non-measure) | `[Scenario].[Scenario].[Budget Variance %]` | B | pattern | calculation item |  |
| 54 | assignment | `FORMAT_STRING([Scenario].[Scenario].[Budget Variance %])` | B | pattern | format string expression |  |
| 55 | assignment | `statement #55` | C | manual | measure | text assigned to a numeric cell |
|  | KPI | `Growth in Customer Base` | B | pattern | kpi |  |
|  | KPI | `Net Income` | B | pattern | kpi |  |
|  | KPI | `Operating Profit` | B | pattern | kpi |  |
|  | KPI | `Operating Expenses` | B | pattern | kpi |  |
|  | KPI | `Financial Gross Margin` | B | pattern | kpi |  |
|  | KPI | `Return on Assets` | B | pattern | kpi |  |
|  | KPI | `Product Gross Profit Margin` | B | pattern | kpi |  |
|  | KPI | `Financial Variance` | B | pattern | kpi |  |
|  | KPI | `Expense to Revenue Ratio` | B | pattern | kpi |  |
|  | KPI | `Revenue` | C | manual | kpi | goal or status not translatable |
|  | KPI | `Channel Revenue` | B | pattern | kpi |  |
|  | KPI | `Internet Revenue` | C | manual | kpi | goal or status not translatable |

## Script order and dependencies

Every statement in script order with the measures it assigns / defines (writes) and reads. A statement that reads a measure which is not converted is `blocked` (its numbers would be wrong); stored measures with refused assignments are read with a note.

| # | object | writes | reads | class | status |
|---|---|---|---|---|---|
| 1 | `statement #1` | - | - | B | generator |
| 2 | `SCOPE #2` | - | - | C | dropped |
| 5 | `[Measures].[Internet Gross Profit]` | Internet Gross Profit | Internet Sales Amount, Internet Total Product Cost | A | converted |
| 6 | `[Measures].[Internet Gross Profit Margin]` | Internet Gross Profit Margin | Internet Sales Amount, Internet Total Product Cost | A | converted |
| 7 | `[Measures].[Internet Average Unit Price]` | Internet Average Unit Price | Internet Transaction Count, Internet Unit Price | A | converted |
| 8 | `[Measures].[Internet Average Sales Amount]` | Internet Average Sales Amount | Internet Order Count, Internet Sales Amount | A | converted |
| 9 | `[Measures].[Internet Ratio to All Products]` | Internet Ratio to All Products | Internet Sales Amount | A | converted |
| 10 | `[Measures].[Internet Ratio to Parent Product]` | Internet Ratio to Parent Product | Internet Sales Amount | B | pattern |
| 11 | `[Measures].[Growth in Customer Base]` | Growth in Customer Base | Customer Count | B | pattern |
| 12 | `[Measures].[Reseller Gross Profit]` | Reseller Gross Profit | Reseller Sales Amount, Reseller Total Product Cost | A | converted |
| 13 | `[Measures].[Reseller Gross Profit Margin]` | Reseller Gross Profit Margin | Reseller Sales Amount, Reseller Total Product Cost | A | converted |
| 14 | `[Measures].[Reseller Average Unit Price]` | Reseller Average Unit Price | Reseller Transaction Count, Reseller Unit Price | A | converted |
| 15 | `[Measures].[Reseller Average Sales Amount]` | Reseller Average Sales Amount | Reseller Order Count, Reseller Sales Amount | A | converted |
| 16 | `[Measures].[Reseller Ratio to All Products]` | Reseller Ratio to All Products | Reseller Sales Amount | A | converted |
| 17 | `[Measures].[Reseller Ratio to Parent Product]` | Reseller Ratio to Parent Product | Reseller Sales Amount | B | pattern |
| 18 | `[Measures].[Discount Percentage]` | Discount Percentage | Discount Amount, Reseller Sales Amount | A | converted |
| 19 | `[Measures].[Average Unit Price]` | Average Unit Price | Transaction Count, Unit Price | A | converted |
| 20 | `[Measures].[Average Sales Amount]` | Average Sales Amount | Order Count, Sales Amount | A | converted |
| 21 | `[Top 25 Selling Products]` | - | Sales Amount | B | pattern |
| 22 | `[Top 50 Customers]` | - | Internet Sales Amount | B | pattern |
| 23 | `[Negative Margin Products]` | - | Gross Profit Margin | B | pattern |
| 24 | `[New Product Models FY 2011]` | - | - | B | pattern |
| 25 | `[New Product Models FY 2012]` | - | - | B | pattern |
| 26 | `[New Product Models FY 2013]` | - | - | B | pattern |
| 27 | `[Long Lead Products]` | - | - | B | pattern |
| 28 | `[Core Product Group]` | - | - | C | manual |
| 29 | `[Large Resellers]` | - | - | C | manual |
| 30 | `[High Discount Promotions]` | - | - | B | pattern |
| 31 | `[Measures].[Gross Profit]` | Gross Profit | Sales Amount, Total Product Cost | A | converted |
| 32 | `[Measures].[Gross Profit Margin]` | Gross Profit Margin | Sales Amount, Total Product Cost | A | converted |
| 33 | `[Measures].[Expense to Revenue Ratio]` | Expense to Revenue Ratio | Amount, Sales Amount | B | pattern |
| 34 | `[Measures].[Ratio to All Products]` | Ratio to All Products | Sales Amount | A | converted |
| 35 | `[Measures].[Ratio to Parent Product]` | Ratio to Parent Product | Sales Amount | B | pattern |
| 36 | `SCOPE #36` | Sales Amount Quota | Reseller Sales Amount | C | manual |
| 47 | `SCOPE #47` | - | Amount | B | pattern |
| 50 | `[Summary P&L]` | - | - | B | pattern |
| 51 | `[Scenario].[Scenario].[Budget Variance]` | - | Amount | B | pattern |
| 52 | `FORMAT_STRING([Scenario].[Scenario].[Budget Variance])` | - | Amount | B | pattern |
| 53 | `[Scenario].[Scenario].[Budget Variance %]` | - | Amount | B | pattern |
| 54 | `FORMAT_STRING([Scenario].[Scenario].[Budget Variance %])` | - | Amount | B | pattern |
| 55 | `statement #55` | Amount | - | C | manual |
|  | `Growth in Customer Base` | - | Growth in Customer Base | B | pattern |
|  | `Net Income` | - | - | B | pattern |
|  | `Operating Profit` | - | - | B | pattern |
|  | `Operating Expenses` | - | - | B | pattern |
|  | `Financial Gross Margin` | - | - | B | pattern |
|  | `Return on Assets` | - | Amount | B | pattern |
|  | `Product Gross Profit Margin` | - | Gross Profit Margin | B | pattern |
|  | `Financial Variance` | - | Amount | B | pattern |
|  | `Expense to Revenue Ratio` | - | Expense to Revenue Ratio | B | pattern |
|  | `Revenue` | - | Sales Amount | C | manual |
|  | `Channel Revenue` | - | Reseller Sales Amount, Sales Amount Quota | B | pattern |
|  | `Internet Revenue` | - | Internet Sales Amount | C | manual |

## statement #0 (CALCULATE, A, dropped)

```mdx
Calculate
```

- Default aggregation pass; Tabular measures aggregate by themselves.

## statement #1 (ALTER CUBE, B, generator)

```mdx
Alter Cube 
  CurrentCube 
    Update Dimension [Destination Currency].[Destination Currency], 
      Default_Member = [Destination Currency].[Destination Currency].[US Dollar]
```

- Default member: handled by the generator (IF(ISFILTERED(dim), <m>, CALCULATE(<m>, <default member filter>)) in related measures). Tabular has no default member.

## SCOPE #2 (SCOPE, C, dropped)

```mdx
Scope
(
   
   [Destination Currency].[Destination Currency Code].Members,
   [Destination Currency].[Destination Currency].[Destination Currency].Members

);
Language( This ) = 
   [Destination Currency].[Destination Currency].Properties( "Locale" );
END SCOPE
```

Not mapped: Cell LANGUAGE (locale for currency formatting) has no Tabular equivalent.

- Use per-culture format strings or a currency-format column with a dynamic format string.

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

## [New Product Models FY 2011] (named set, B, pattern)

```mdx
Exists
    (
       [Product].[Model Name].[Model Name].Members,
       [Product].[Start Date].&[2011-07-01T00:00:00]
    ), DISPLAY_FOLDER = 'Sets'
```

```tmdl
column 'New Product Models FY 2011' = 'Product'[Model Name] IN SELECTCOLUMNS(FILTER(ALL('Product'), 'Product'[Start Date Key] = DATE(2011, 7, 1)), "@k", 'Product'[Model Name])
	dataType: boolean
```

- Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

## [New Product Models FY 2012] (named set, B, pattern)

```mdx
Exists
    (
       [Product].[Model Name].[Model Name].Members,
       [Product].[Start Date].&[2012-07-01T00:00:00]
    ), DISPLAY_FOLDER = 'Sets'
```

```tmdl
column 'New Product Models FY 2012' = 'Product'[Model Name] IN SELECTCOLUMNS(FILTER(ALL('Product'), 'Product'[Start Date Key] = DATE(2012, 7, 1)), "@k", 'Product'[Model Name])
	dataType: boolean
```

- Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

## [New Product Models FY 2013] (named set, B, pattern)

```mdx
Exists
    (
       [Product].[Model Name].[Model Name].Members,
       [Product].[Start Date].&[2013-07-01T00:00:00]
    ), DISPLAY_FOLDER = 'Sets'
```

```tmdl
column 'New Product Models FY 2013' = 'Product'[Model Name] IN SELECTCOLUMNS(FILTER(ALL('Product'), 'Product'[Start Date Key] = DATE(2013, 7, 1)), "@k", 'Product'[Model Name])
	dataType: boolean
```

- Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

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

## [Measures].[Expense to Revenue Ratio] (calculated member, B, pattern)

```mdx
IIf
    (
       IsEmpty
       (
          [Measures].[Sales Amount]
       ), 
       Null, 
       ( 
         [Measures].[Amount], [Account].[Accounts].[Account Level 03].&[58] 
       )
       / 
       [Measures].[Sales Amount]
    )
```

```tmdl
measure 'Expense to Revenue Ratio' = DIVIDE(CONVERT(CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 58)), DOUBLE), [Sales Amount])
```

- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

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

## SCOPE #36 (SCOPE, C, manual)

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

## SCOPE #47 (SCOPE, B, pattern)

```mdx
Scope 
(
   [Measures].[Amount],
   { 
     [Account].[Accounts].[Account Level 02].&[96],   
     [Account].[Accounts].[Account Level 02].&[97],   
     [Account].[Accounts].[Account Level 02].&[99]    
   } 
);
Format_String ( This ) = "#,#";
END SCOPE
```

```dax
IF(ISEMPTY(FILTER(VALUES('Account'[Accounts Path]), NOT (PATHCONTAINS('Account'[Accounts Path], 96) || PATHCONTAINS('Account'[Accounts Path], 97) || PATHCONTAINS('Account'[Accounts Path], 99)))), "#,#", "\$#,0.00;(\$#,0.00);\$#,0.00")
```

- Format string assignment over a subcube -> dynamic format string of the measure. The cell is in the subcube when every row in the filter context belongs to the scoped members (subtrees for parent-child).
- Format strings of .NET/VBA style are copied verbatim; check the Tabular rendering of MDX-specific sections.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

## [Summary P&L] (named set, B, pattern)

```mdx
{
      [Account].[Accounts].[Account Level 01].&[47], 
      [Account].[Accounts].[Account Level 02].&[48], 
      [Account].[Accounts].[Account Level 03].&[49], 
      [Account].[Accounts].[Account Level 04].&[50], 
      [Account].[Accounts].[Account Level 05].&[54], 
      [Account].[Accounts].[Account Level 05].&[51], 
      [Account].[Accounts].[Account Level 05].&[53], 
      [Account].[Accounts].[Account Level 04].&[55], 
      [Account].[Accounts].[Account Level 03].&[58], 
      [Account].[Accounts].[Account Level 02].&[88], 
      [Account].[Accounts].[Account Level 03].&[93], 
      [Account].[Accounts].[Account Level 03].&[91], 
      [Account].[Accounts].[Account Level 03].&[90], 
      [Account].[Accounts].[Account Level 03].&[89], 
      [Account].[Accounts].[Account Level 03].&[92], 
      [Account].[Accounts].[Account Level 02].&[94]  
    } 
,
Display_Folder = 'Sets'
```

```tmdl
table 'Summary P&L'
	partition 'Summary P&L' = calculated
		source = DATATABLE("AccountKey", INTEGER, "Sort Order", INTEGER, {{47, 1}, {48, 2}, {49, 3}, {50, 4}, {54, 5}, {51, 6}, {53, 7}, {55, 8}, {58, 9}, {88, 10}, {93, 11}, {91, 12}, {90, 13}, {89, 14}, {92, 15}, {94, 16}})
```

- Ordered member list of a parent-child hierarchy (mixed levels) -> calculated table with the member keys and their order. Each key stands for the member's subtree (PATHCONTAINS) when used in measures; a flag column cannot represent non-leaf members.

## [Scenario].[Scenario].[Budget Variance] (calculated member (non-measure), B, pattern)

```mdx
Case
        When IsEmpty
             (
                ( 
                  [Measures].[Amount],
                  [Scenario].[Scenario].[Budget] 
                )
             ) 

        Then Null

        When [Account].[Accounts].CurrentMember.Properties("Account Type") = "Expenditures"
             Or
             [Account].[Accounts].CurrentMember.Properties("Account Type") = "Liabilities"

        Then ( [Measures].[Amount],[Scenario].[Scenario].[Budget] ) 
             -
             ( [Measures].[Amount],[Scenario].[Scenario].[Actual] )

        Else ( [Measures].[Amount],[Scenario].[Scenario].[Actual] ) 
             -
             ( [Measures].[Amount],[Scenario].[Scenario].[Budget] )
    End
```

```tmdl
calculationItem 'Budget Variance' = ```
			VAR Value1 =
			    CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Budget")
			VAR Value2 =
			    CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Actual")
			RETURN
			    SWITCH(TRUE(),
			        ISBLANK(Value1), BLANK(),
			        SELECTEDVALUE('Account'[Account Type]) = "Expenditures" || SELECTEDVALUE('Account'[Account Type]) = "Liabilities", Value1 - Value2,
			        Value2 - Value1)
			```
```

- Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique.
- Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context has several values (e.g. a parent member whose children differ), where MDX returns the property of the parent member itself.
- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.
- Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

## FORMAT_STRING([Scenario].[Scenario].[Budget Variance]) (assignment, B, pattern)

```mdx
If 
    IsEmpty
    (
       ( 
         [Measures].[Amount],
         [Scenario].[Scenario].[Budget] 
       )
    ) 
Then
    Format_String 
    ( 
       [Scenario].[Scenario].[Budget Variance] 
    ) = 
    "#;;;Not Budgeted"
End If
```

```dax
IF(ISBLANK(CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Budget")), "#;;;Not Budgeted", SELECTEDMEASUREFORMATSTRING())
```

- Conditional FORMAT_STRING -> dynamic format string (formatStringDefinition) of the target calculation item / measure.
- The MDX format string has sections (positive;negative;zero;null). Whether Tabular clients render the 4th (null) section for BLANK values is not verified: a BLANK cell may show nothing instead of the text.
- Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique.

## [Scenario].[Scenario].[Budget Variance %] (calculated member (non-measure), B, pattern)

```mdx
Case
        When IsEmpty
             (
                ( 
                  [Measures].[Amount],
                  [Scenario].[Scenario].[Budget] 
                )
             ) 

        Then Null 

        When [Account].[Accounts].CurrentMember.Properties("Account Type") = "Expenditures"
             Or
             [Account].[Accounts].CurrentMember.Properties("Account Type") = "Liabilities"

        Then ( 
               ( [Measures].[Amount],[Scenario].[Scenario].[Budget] ) 
               -
               ( [Measures].[Amount],[Scenario].[Scenario].[Actual] ) 
             )
             / 
             ( [Measures].[Amount],[Scenario].[Scenario].[Budget] )

        Else ( 
               ( [Measures].[Amount],[Scenario].[Scenario].[Actual] ) 
               -
               ( [Measures].[Amount],[Scenario].[Scenario].[Budget] ) 
             )
             / 
             ( [Measures].[Amount],[Scenario].[Scenario].[Budget] ) 
    End
```

```tmdl
calculationItem 'Budget Variance %' = ```
			VAR Value1 =
			    CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Budget")
			VAR Value2 =
			    CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Actual")
			RETURN
			    SWITCH(TRUE(),
			        ISBLANK(Value1), BLANK(),
			        SELECTEDVALUE('Account'[Account Type]) = "Expenditures" || SELECTEDVALUE('Account'[Account Type]) = "Liabilities", CONVERT((Value1 - Value2), DOUBLE) / Value1,
			        CONVERT((Value2 - Value1), DOUBLE) / Value1)
			```
```

- Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique.
- Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context has several values (e.g. a parent member whose children differ), where MDX returns the property of the parent member itself.
- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.
- BACK_COLOR dropped: cell colors are report-level conditional formatting in Tabular.
- Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

## FORMAT_STRING([Scenario].[Scenario].[Budget Variance %]) (assignment, B, pattern)

```mdx
If 
    IsEmpty
    (
       ( 
         [Measures].[Amount],
         [Scenario].[Scenario].[Budget] 
       )
    ) 
Then
    Format_String 
    ( 
       [Scenario].[Scenario].[Budget Variance %] 
    ) = 
    "#;;;Not Budgeted"
End If
```

```dax
IF(ISBLANK(CALCULATE([Amount], REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = "Budget")), "#;;;Not Budgeted", SELECTEDMEASUREFORMATSTRING())
```

- Conditional FORMAT_STRING -> dynamic format string (formatStringDefinition) of the target calculation item / measure.
- The MDX format string has sections (positive;negative;zero;null). Whether Tabular clients render the 4th (null) section for BLANK values is not verified: a BLANK cell may show nothing instead of the text.
- Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique.

## statement #55 (assignment, C, manual)

```mdx
( [Account].[Accounts].&[95], [Measures].[Amount] ) = "NA"
```

Not mapped: text assigned to a numeric cell

- A measure cannot keep a number type and return text for some cells. Options: dynamic format string that displays the text (value stays a number), or return BLANK() for those cells.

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

## Net Income (KPI, B, pattern)

```mdx
VALUE: // Account 47 = Net Income | Scenario 1 = Actual ( [Account].[Accounts].&[47], [Scenario].[Scenario].&[1], [Measures].[Amount] )
GOAL: // Account 47 = Net Income | Scenario 2 = Budget ( [Account].[Accounts].&[47], [Scenario].[Scenario].&[2], [Measures].[Amount] )
STATUS: Case When KpiValue( "Net Income" ) / KpiGoal( "Net Income" ) >= .95 Then 1 When KpiValue( "Net Income" ) / KpiGoal( "Net Income" ) < .95 And KpiValue( "Net Income" ) / KpiGoal( "Net Income" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Net Income" ) - ( KpiValue( "Net Income" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Net Income" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.03 Then 0 When ( KpiValue( "Net Income" ) - ( KpiValue( "Net Income" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Net Income" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.03 Then 1 Else -1 End
```

```tmdl
measure 'Net Income Goal' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 47), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)
	isHidden

measure 'Net Income' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 47), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1)
	kpi
		targetExpression = [Net Income Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Net Income], DOUBLE) / [Net Income Goal] >= .95, 1,
				    CONVERT([Net Income], DOUBLE) / [Net Income Goal] < .95 && CONVERT([Net Income], DOUBLE) / [Net Income Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Road Signs
```

- Value is an expression: new measure 'Net Income' carries it and the KPI is attached to it.
- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Net Income Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Road Signs', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name.

## Operating Profit (KPI, B, pattern)

```mdx
VALUE: // Account 48 = Operating Profit | Scenario 1 = Actual ( [Account].[Accounts].&[48], [Scenario].[Scenario].&[1], [Measures].[Amount] )
GOAL: // Account 48 = Operating Profit | Scenario 2 = Budget ( [Account].[Accounts].&[48], [Scenario].[Scenario].&[2], [Measures].[Amount] )
STATUS: Case When KpiValue( "Operating Profit" ) / KpiGoal( "Operating Profit" ) >= .95 Then 1 When KpiValue( "Operating Profit" ) / KpiGoal( "Operating Profit" ) < .95 And KpiValue( "Operating Profit" ) / KpiGoal( "Operating Profit" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Operating Profit" ) - ( KpiValue( "Operating Profit" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Operating Profit" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.03 Then 0 When ( KpiValue( "Operating Profit" ) - ( KpiValue( "Operating Profit" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Operating Profit" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.03 Then 1 Else -1 End
```

```tmdl
measure 'Operating Profit Goal' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 48), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)
	isHidden

measure 'Operating Profit' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 48), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1)
	kpi
		targetExpression = [Operating Profit Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Operating Profit], DOUBLE) / [Operating Profit Goal] >= .95, 1,
				    CONVERT([Operating Profit], DOUBLE) / [Operating Profit Goal] < .95 && CONVERT([Operating Profit], DOUBLE) / [Operating Profit Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Traffic Light
```

- Value is an expression: new measure 'Operating Profit' carries it and the KPI is attached to it.
- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Operating Profit Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name.
- Parent KPI / weight dropped: Tabular KPIs are flat.

## Operating Expenses (KPI, B, pattern)

```mdx
VALUE: // Account 58 = Operating Profit | Scenario 1 = Actual ( [Account].[Accounts].&[58], [Scenario].[Scenario].&[1], [Measures].[Amount] )
GOAL: // Account 58 = Operating Profit | Scenario 2 = Budget ( [Account].[Accounts].&[58], [Scenario].[Scenario].&[2], [Measures].[Amount] )
STATUS: Case When KpiValue( "Operating Expenses" ) / KpiGoal( "Operating Expenses" ) >= .95 Then 1 When KpiValue( "Operating Expenses" ) / KpiGoal( "Operating Expenses" ) < .95 And KpiValue( "Operating Expenses" ) / KpiGoal( "Operating Expenses" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Operating Expenses" ) - ( KpiValue( "Operating Expenses" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Operating Expenses" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.03 Then 0 When ( KpiValue( "Operating Expenses" ) - ( KpiValue( "Operating Expenses" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Operating Expenses" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.03 Then 1 Else -1 End
```

```tmdl
measure 'Operating Expenses Goal' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 58), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)
	isHidden

measure 'Operating Expenses' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 58), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1)
	kpi
		targetExpression = [Operating Expenses Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Operating Expenses], DOUBLE) / [Operating Expenses Goal] >= .95, 1,
				    CONVERT([Operating Expenses], DOUBLE) / [Operating Expenses Goal] < .95 && CONVERT([Operating Expenses], DOUBLE) / [Operating Expenses Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Traffic Light
```

- Value is an expression: new measure 'Operating Expenses' carries it and the KPI is attached to it.
- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Operating Expenses Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Descending'): check that the Tabular client knows the name.
- Parent KPI / weight dropped: Tabular KPIs are flat.

## Financial Gross Margin (KPI, B, pattern)

```mdx
VALUE: // Account 49 = Gross Margin | Scenario 1 = Actual ( [Account].[Accounts].&[49], [Scenario].[Scenario].&[1], [Measures].[Amount] )
GOAL: // Account 49 = Gross Margin | Scenario 2 = Budget ( [Account].[Accounts].&[49], [Scenario].[Scenario].&[2], [Measures].[Amount] )
STATUS: Case When KpiValue( "Financial Gross Margin" ) / KpiGoal ( "Financial Gross Margin" ) >= .95 Then 1 When KpiValue( "Financial Gross Margin" ) / KpiGoal ( "Financial Gross Margin" ) < .95 And KpiValue( "Financial Gross Margin" ) / KpiGoal ( "Financial Gross Margin" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Financial Gross Margin" ) - ( KpiValue( "Financial Gross Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Financial Gross Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.03 Then 0 When ( KpiValue( "Financial Gross Margin" ) - ( KpiValue( "Financial Gross Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Financial Gross Margin" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.03 Then 1 Else -1 End
```

```tmdl
measure 'Financial Gross Margin Goal' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 49), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)
	isHidden

measure 'Financial Gross Margin' = CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 49), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1)
	kpi
		targetExpression = [Financial Gross Margin Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Financial Gross Margin], DOUBLE) / [Financial Gross Margin Goal] >= .95, 1,
				    CONVERT([Financial Gross Margin], DOUBLE) / [Financial Gross Margin Goal] < .95 && CONVERT([Financial Gross Margin], DOUBLE) / [Financial Gross Margin Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Traffic Light
```

- Value is an expression: new measure 'Financial Gross Margin' carries it and the KPI is attached to it.
- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Financial Gross Margin Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name.
- Parent KPI / weight dropped: Tabular KPIs are flat.

## Return on Assets (KPI, B, pattern)

```mdx
VALUE: // Account 47 = Net Income | Scenario 1 = Actual | Account 2 = Assets ( [Account].[Accounts].&[47], [Scenario].[Scenario].&[1], [Measures].[Amount] ) / ( [Account].[Accounts].&[2], [Scenario].[Scenario].&[1], [Measures].[Amount] )
GOAL: // Account 47 = Net Income | Scenario 2 = Budget | Account 2 = Assets Case When IsEmpty ( ( [Account].[Accounts].&[2], [Scenario].[Scenario].&[2], [Measures].[Amount] ) ) Then "Not Budgeted" Else ( [Account].[Accounts].&[47], [Scenario].[Scenario].&[2], [Measures].[Amount] ) / ( [Account].[Accounts].&[2], [Scenario].[Scenario].&[2], [Measures].[Amount] ) End
STATUS: Case When IsEmpty ( ( [Account].[Accounts].&[2], [Scenario].[Scenario].&[2], [Measures].[Amount] ) ) Then 0 When KpiValue( "Return on Assets" ) / KpiGoal( "Return on Assets" ) >= .95 Then 1 When KpiValue( "Return on Assets" ) / KpiGoal( "Return on Assets" ) < .95 And KpiValue( "Return on Assets" ) / KpiGoal( "Return on Assets" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Return on Assets" ) - ( KpiValue( "Return on Assets" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Return on Assets" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.03 Then 0 When ( KpiValue( "Return on Assets" ) - ( KpiValue( "Return on Assets" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Return on Assets" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.03 Then 1 Else -1 End
```

```tmdl
measure 'Return on Assets Goal' = ```
		VAR Value1 =
		    CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 2), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)
		RETURN
		    SWITCH(TRUE(),
		        ISBLANK(Value1), BLANK(),
		        CONVERT(CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 47), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2), DOUBLE) / Value1)
		```
	isHidden

measure 'Return on Assets' = CONVERT(CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 47), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1), DOUBLE) / CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 2), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 1)
	kpi
		targetExpression = [Return on Assets Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    ISBLANK(CALCULATE([Amount], REMOVEFILTERS('Account'), PATHCONTAINS('Account'[Accounts Path], 2), REMOVEFILTERS('Scenario'), 'Scenario'[ScenarioKey] = 2)), 0,
				    CONVERT([Return on Assets], DOUBLE) / [Return on Assets Goal] >= .95, 1,
				    CONVERT([Return on Assets], DOUBLE) / [Return on Assets Goal] < .95 && CONVERT([Return on Assets], DOUBLE) / [Return on Assets Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Cylinder
```

- Value is an expression: new measure 'Return on Assets' carries it and the KPI is attached to it.
- Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied.
- The MDX expression returns a text label ("Not Budgeted") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Return on Assets Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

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

## Financial Variance (KPI, B, pattern)

```mdx
VALUE: ( [Scenario].[Scenario].[Scenario].[Budget Variance %], [Measures].[Amount] )
GOAL: // Variance should be as close to zero as possible. 0
STATUS: Case When VBA!Abs ( KpiValue( "Financial Variance" ) ) <= .05 Then 1 When VBA!Abs ( KpiValue( "Financial Variance" ) ) > .05 And VBA!Abs ( KpiValue( "Financial Variance" ) ) <= .10 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Financial Variance" ) - ( KpiValue( "Financial Variance" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Financial Variance" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Financial Variance" ) - ( KpiValue( "Financial Variance" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Financial Variance" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Financial Variance Goal' = 0
	isHidden

measure 'Financial Variance' = CALCULATE([Amount], 'Scenario Calculations'[Scenario Calculation] = "Budget Variance %")
	kpi
		targetExpression = [Financial Variance Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    ABS([Financial Variance]) <= .05, 1,
				    ABS([Financial Variance]) > .05 && ABS([Financial Variance]) <= .10, 0,
				    -1)
				```
		statusGraphic: Variance Arrow
```

- Value is an expression: new measure 'Financial Variance' carries it and the KPI is attached to it.
- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Financial Variance Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Variance Arrow', trend 'Status Arrow - Descending'): check that the Tabular client knows the name.
- Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply.

## Expense to Revenue Ratio (KPI, B, pattern)

```mdx
VALUE: [Measures].[Expense to Revenue Ratio]
GOAL: // Expenses should be at or below 25% of revenue. .25
STATUS: Case When KpiGoal( "Expense to Revenue Ratio" ) / KpiValue ( "Expense to Revenue Ratio" ) >= .95 Then 1 When KpiGoal( "Expense to Revenue Ratio" ) / KpiValue ( "Expense to Revenue Ratio" ) < .95 And KpiGoal( "Expense to Revenue Ratio" ) / KpiValue ( "Expense to Revenue Ratio" ) >= .85 Then 0 Else -1 End
TREND: Case When IsEmpty ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) Then 0 When VBA!Abs ( ( KpiValue( "Expense to Revenue Ratio" ) - ( KpiValue( "Expense to Revenue Ratio" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Expense to Revenue Ratio" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) <=.02 Then 0 When ( KpiValue( "Expense to Revenue Ratio" ) - ( KpiValue( "Expense to Revenue Ratio" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) ) / ( KpiValue( "Expense to Revenue Ratio" ), ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [Date].[Fiscal].CurrentMember ) ) >.02 Then 1 Else -1 End
```

```tmdl
measure 'Expense to Revenue Ratio Goal' = .25
	isHidden

measure 'Expense to Revenue Ratio'
	kpi
		targetExpression = [Expense to Revenue Ratio Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Expense to Revenue Ratio Goal], DOUBLE) / [Expense to Revenue Ratio] >= .95, 1,
				    CONVERT([Expense to Revenue Ratio Goal], DOUBLE) / [Expense to Revenue Ratio] < .95 && CONVERT([Expense to Revenue Ratio Goal], DOUBLE) / [Expense to Revenue Ratio] >= .85, 0,
				    -1)
				```
		statusGraphic: Gauge - Descending
```

- trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)).
- KPIGoal() inside status/trend references the hidden helper measure 'Expense to Revenue Ratio Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Gauge - Descending', trend 'Status Arrow - Descending'): check that the Tabular client knows the name.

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

