# MDX mapping – Analysis Services Tutorial

- Source: `Analysis Services Tutorial`
- Classes: **A** deterministic and equal, **B** pattern (verify with numbers), **C** no DAX equivalent.
- Counts: CALCULATE A: 1, KPI B: 2, calculated member A: 8, named set B: 2

| # | kind | object | class | status | target | reason |
|---|---|---|---|---|---|---|
| 0 | CALCULATE | `statement #0` | A | dropped | none |  |
| 1 | calculated member | `[Measures].[Total Sales Amount]` | A | converted | measure |  |
| 2 | calculated member | `[Measures].[Total Product Cost]` | A | converted | measure |  |
| 3 | calculated member | `[Measures].[Internet GPM]` | A | converted | measure |  |
| 4 | calculated member | `[Measures].[Reseller GPM]` | A | converted | measure |  |
| 5 | calculated member | `[Measures].[Total GPM]` | A | converted | measure |  |
| 6 | calculated member | `[Measures].[Internet Sales Ratio to All Products]` | A | converted | measure |  |
| 7 | calculated member | `[Measures].[Reseller Sales Ratio to All Products]` | A | converted | measure |  |
| 8 | calculated member | `[Measures].[Total Sales Ratio to All Products]` | A | converted | measure |  |
| 9 | named set | `[Core Products]` | B | pattern | calculated column (flag) |  |
| 10 | named set | `[Large Resellers]` | B | pattern | calculated column (flag) |  |
|  | KPI | `Reseller Revenue` | B | pattern | kpi |  |
|  | KPI | `Product Gross Profit Margin` | B | pattern | kpi |  |

## Script order and dependencies

Every statement in script order with the measures it assigns / defines (writes) and reads. A statement that reads a measure which is not converted is `blocked` (its numbers would be wrong); stored measures with refused assignments are read with a note.

| # | object | writes | reads | class | status |
|---|---|---|---|---|---|
| 1 | `[Measures].[Total Sales Amount]` | Total Sales Amount | Internet Sales-Sales Amount, Reseller Sales-Sales Amount | A | converted |
| 2 | `[Measures].[Total Product Cost]` | Total Product Cost | Internet Sales-Total Product Cost, Reseller Sales-Total Product Cost | A | converted |
| 3 | `[Measures].[Internet GPM]` | Internet GPM | Internet Sales-Sales Amount, Internet Sales-Total Product Cost | A | converted |
| 4 | `[Measures].[Reseller GPM]` | Reseller GPM | Reseller Sales-Sales Amount, Reseller Sales-Total Product Cost | A | converted |
| 5 | `[Measures].[Total GPM]` | Total GPM | Total Product Cost, Total Sales Amount | A | converted |
| 6 | `[Measures].[Internet Sales Ratio to All Products]` | Internet Sales Ratio to All Products | Internet Sales-Sales Amount | A | converted |
| 7 | `[Measures].[Reseller Sales Ratio to All Products]` | Reseller Sales Ratio to All Products | Reseller Sales-Sales Amount | A | converted |
| 8 | `[Measures].[Total Sales Ratio to All Products]` | Total Sales Ratio to All Products | Total Sales Amount | A | converted |
| 9 | `[Core Products]` | - | - | B | pattern |
| 10 | `[Large Resellers]` | - | - | B | pattern |
|  | `Reseller Revenue` | - | Reseller Sales-Sales Amount, Sales Amount Quota | B | pattern |
|  | `Product Gross Profit Margin` | - | Total GPM | B | pattern |

## statement #0 (CALCULATE, A, dropped)

```mdx
CALCULATE
```

- Default aggregation pass; Tabular measures aggregate by themselves.

## [Measures].[Total Sales Amount] (calculated member, A, converted)

```mdx
[Measures].[Internet Sales-Sales Amount]+[Measures].[Reseller Sales-Sales Amount]
```

```tmdl
measure 'Total Sales Amount' = [Internet Sales-Sales Amount] + [Reseller Sales-Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Total Product Cost] (calculated member, A, converted)

```mdx
[Measures].[Internet Sales-Total Product Cost]+[Measures].[Reseller Sales-Total Product Cost]
```

```tmdl
measure 'Total Product Cost' = [Internet Sales-Total Product Cost] + [Reseller Sales-Total Product Cost]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet GPM] (calculated member, A, converted)

```mdx
([Measures].[Internet Sales-Sales Amount] - 
[Measures].[Internet Sales-Total Product Cost]) /
[Measures].[Internet Sales-Sales Amount]
```

```tmdl
measure 'Internet GPM' = CONVERT(([Internet Sales-Sales Amount] - [Internet Sales-Total Product Cost]), DOUBLE) / [Internet Sales-Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller GPM] (calculated member, A, converted)

```mdx
([Measures].[Reseller Sales-Sales Amount] - 
[Measures].[Reseller Sales-Total Product Cost]) /
[Measures].[Reseller Sales-Sales Amount]
```

```tmdl
measure 'Reseller GPM' = CONVERT(([Reseller Sales-Sales Amount] - [Reseller Sales-Total Product Cost]), DOUBLE) / [Reseller Sales-Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Total GPM] (calculated member, A, converted)

```mdx
([Measures].[Total Sales Amount] - 
[Measures].[Total Product Cost]) /
[Measures].[Total Sales Amount]
```

```tmdl
measure 'Total GPM' = CONVERT(([Total Sales Amount] - [Total Product Cost]), DOUBLE) / [Total Sales Amount]
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Internet Sales Ratio to All Products] (calculated member, A, converted)

```mdx
Case
    When IsEmpty( [Measures].[Internet Sales-Sales Amount] ) 
    Then 0
    Else ( [Product].[Product Categories].CurrentMember,
           [Measures].[Internet Sales-Sales Amount]) /
         ( [Product].[Product Categories].[(All)].[All], 
           [Measures].[Internet Sales-Sales Amount] )
    End
```

```tmdl
measure 'Internet Sales Ratio to All Products' = ```
		SWITCH(TRUE(),
		    ISBLANK([Internet Sales-Sales Amount]), 0,
		    CONVERT([Internet Sales-Sales Amount], DOUBLE) / CALCULATE([Internet Sales-Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product Name], 'Product'[ProductKey], 'Product'[Product Name Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])))
		```
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Reseller Sales Ratio to All Products] (calculated member, A, converted)

```mdx
Case
    When IsEmpty( [Measures].[Reseller Sales-Sales Amount] ) 
    Then 0
    Else ( [Product].[Product Categories].CurrentMember,
           [Measures].[Reseller Sales-Sales Amount]) /
         ( [Product].[Product Categories].[(All)].[All], 
           [Measures].[Reseller Sales-Sales Amount] )
    End
```

```tmdl
measure 'Reseller Sales Ratio to All Products' = ```
		SWITCH(TRUE(),
		    ISBLANK([Reseller Sales-Sales Amount]), 0,
		    CONVERT([Reseller Sales-Sales Amount], DOUBLE) / CALCULATE([Reseller Sales-Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product Name], 'Product'[ProductKey], 'Product'[Product Name Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])))
		```
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Measures].[Total Sales Ratio to All Products] (calculated member, A, converted)

```mdx
Case
    When IsEmpty( [Measures].[Total Sales Amount] ) 
    Then 0
    Else ( [Product].[Product Categories].CurrentMember,
           [Measures].[Total Sales Amount]) /
         ( [Product].[Product Categories].[(All)].[All], 
           [Measures].[Total Sales Amount] )
    End
```

```tmdl
measure 'Total Sales Ratio to All Products' = ```
		SWITCH(TRUE(),
		    ISBLANK([Total Sales Amount]), 0,
		    CONVERT([Total Sales Amount], DOUBLE) / CALCULATE([Total Sales Amount], REMOVEFILTERS('Product'[Category], 'Product'[Category Key], 'Product'[Category Sort], 'Product'[Product Name], 'Product'[ProductKey], 'Product'[Product Name Sort], 'Product'[Subcategory], 'Product'[Subcategory Key], 'Product'[Subcategory Sort])))
		```
```

- NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property.

## [Core Products] (named set, B, pattern)

```mdx
[Product].[Category].&[1]
```

```tmdl
column 'Core Products' = 'Product'[Category Key] IN {1}
	dataType: boolean
```

- Member list -> boolean flag column; the set order is not kept.

## [Large Resellers] (named set, B, pattern)

```mdx
Exists([Reseller].[Reseller Name].[Reseller Name].Members,
[Reseller].[Number of Employees].&[4])
```

```tmdl
column 'Large Resellers' = 'Reseller'[Number of Employees] = 4
	dataType: boolean
```

- Set on the key attribute: the flag is the row condition itself (exact).
- Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not.

## Reseller Revenue (KPI, B, pattern)

```mdx
VALUE: [Measures].[Reseller Sales-Sales Amount]
GOAL: [Measures].[Sales Amount Quota]
STATUS: Case When KpiValue("Reseller Revenue")/KpiGoal("Reseller Revenue")>=.95 Then 1 When KpiValue("Reseller Revenue")/KpiGoal("Reseller Revenue")<.95 And KpiValue("Reseller Revenue")/KpiGoal("Reseller Revenue")>=.85 Then 0 Else-1 End
TREND: Case When IsEmpty (ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember)) Then 0 When ( KpiValue("Reseller Revenue") - (KpiValue("Reseller Revenue"), ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember)) / (KpiValue ("Reseller Revenue"), ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember))) >=.02 Then 1 When( KpiValue("Reseller Revenue") - (KpiValue ( "Reseller Revenue" ), ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember)) / (KpiValue("Reseller Revenue"), ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember))) <=.02 Then -1 Else 0 End
```

```tmdl
measure 'Reseller Revenue Goal' = [Sales Amount Quota]
	isHidden

measure 'Reseller Sales-Sales Amount'
	kpi
		targetExpression = [Reseller Revenue Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Reseller Sales-Sales Amount], DOUBLE) / [Reseller Revenue Goal] >= .95, 1,
				    CONVERT([Reseller Sales-Sales Amount], DOUBLE) / [Reseller Revenue Goal] < .95 && CONVERT([Reseller Sales-Sales Amount], DOUBLE) / [Reseller Revenue Goal] >= .85, 0,
				    -1)
				```
		statusGraphic: Gauge - Ascending
```

- trend: not translated (no marked date column in the model (time intelligence needs one)).
- KPIGoal() inside status/trend references the hidden helper measure 'Reseller Revenue Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Gauge - Ascending', trend 'Standard Arrow'): check that the Tabular client knows the name.

## Product Gross Profit Margin (KPI, B, pattern)

```mdx
VALUE: [Measures].[Total GPM]
GOAL: Case When [Product].[Category].CurrentMember Is [Product].[Category].[Accessories] Then .40 When [Product].[Category].CurrentMember Is [Product].[Category].[Bikes] Then .12 When [Product].[Category].CurrentMember Is [Product].[Category].[Clothing] Then .20 When [Product].[Category].CurrentMember Is [Product].[Category].[Components] Then .10 Else .12 End
STATUS: Case When KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) >= .90 Then 1 When KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) < .90 And KpiValue( "Product Gross Profit Margin" ) / KpiGoal ( "Product Gross Profit Margin" ) >= .80 Then 0 Else -1 End
TREND: Case When IsEmpty (ParallelPeriod ([Date].[Calendar Date].[Calendar Year],1, [Date].[Calendar Date].CurrentMember)) Then 0 When VBA!Abs ( KpiValue( "Product Gross Profit Margin" ) - ( KpiValue ( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[ Calendar Date].[ Calendar Year], 1, [Date].[ Calendar Date].CurrentMember ) ) / ( KpiValue ( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[ Calendar Date].[ Calendar Year], 1, [Date].[ Calendar Date].CurrentMember ) ) ) <=.02 Then 0 When KpiValue( "Product Gross Profit Margin" ) - ( KpiValue ( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[ Calendar Date].[ Calendar Year], 1, [Date].[ Calendar Date].CurrentMember ) ) / ( KpiValue ( "Product Gross Profit Margin" ), ParallelPeriod ( [Date].[Calendar Date].[Calendar Year], 1, [Date].[Calendar Date].CurrentMember ) ) >.02 Then 1 Else -1 End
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

measure 'Total GPM'
	kpi
		targetExpression = [Product Gross Profit Margin Goal]
		statusExpression = ```
				SWITCH(TRUE(),
				    CONVERT([Total GPM], DOUBLE) / [Product Gross Profit Margin Goal] >= .90, 1,
				    CONVERT([Total GPM], DOUBLE) / [Product Gross Profit Margin Goal] < .90 && CONVERT([Total GPM], DOUBLE) / [Product Gross Profit Margin Goal] >= .80, 0,
				    -1)
				```
		statusGraphic: Cylinder
```

- CurrentMember IS <member> becomes SELECTEDVALUE(column) == value: true also when a slicer leaves exactly that one member, false at levels above the member's attribute.
- trend: not translated (no marked date column in the model (time intelligence needs one)).
- KPIGoal() inside status/trend references the hidden helper measure 'Product Gross Profit Margin Goal' that carries the goal expression; the KPI targetExpression references it too.
- Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name.

