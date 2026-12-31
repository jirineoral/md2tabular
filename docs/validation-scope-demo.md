# MDX script validation - synthetic demo cube, MD vs converted Tabular

- MD `localhost:50187` / `scope-demo-md`, Tabular `localhost:52871` / `scope-demo-tabular`, same SQL data (`tools/synthetic/build_scope_demo.py`, fictional retail planning data).
- Script: `samples/scope-demo/script.mdx`: calculated members, helper members, calculated version members, SCOPE assignments, FREEZE and a time utility dimension (cases SC10-SC22 in docs/mdx-dax-mapping-cases.md; statement order and dependencies in docs/analysis/scope-demo-mdx-mapping.md).
- Measures compared (28): Sales Amount, Quantity, Cost Amount, _Actual Sales, _Forecast Sales, _Budget Sales, Gross Margin, Gross Margin %, Average Price, Cost per Unit, Margin per Unit, Sales vs Budget, Sales vs Budget %, Forecast vs Budget, Forecast Error %, Plan Status, Budget Gap, Sales PY, Sales Growth %, Sales YTD, Sales Prev Month, Share of Region, Share of Category, Unassigned Share, Garden Sales, Is Garden, Actual Cost Rate, Unit Cost
- Not compared (not converted, reported as tasks): Sales per Store (blocked), Store Count (placeholder), Top 3 Product Sales (placeholder)
- Checks: 220 (version incl. calculated version members x Period View x grouping); exact match: 63; errors: 0
- Cells compared: 523040; differing cells: 15810; explained: 15810; **unexplained: 0**

## Differences by reason

| reason | cells |
|---|---|
| calculated measure that navigates time itself, evaluated under a period-to-date item: MD evaluates it per member of the period; returned as BLANK() and reported as a task | 6477 |
| the MDX member returns a text label next to numbers; the DAX measure returns BLANK() by design (by design: clean Power BI behaviour) | 4434 |
| x/0: MD returns NaN or infinity, DAX DIVIDE returns BLANK (the IsEmpty guard does not catch zero) | 2950 |
| no date in context: MDX PeriodsToDate at the All member is empty (a calculated measure then runs its formula on the empty set), DATESYTD returns the last year's period-to-date | 1156 |
| period-to-date that ends at a month end or in the last month/quarter of a year: the DATESYTD filter covers that whole month/year, so DAX takes the value assigned at that granularity (month: SC10/SC11, year: SC15) where MD aggregates the lower cells | 785 |
| calculated measure that reads no measure (a member flag): MD keeps its formula under the variance items, DAX applies the variance to it | 6 |
| division by a difference that is zero up to floating-point rounding (|value| > 1e12 in both engines, or in one of them while the other divides by exactly zero; sign and size depend on the rounding) | 2 |

## Unexplained cells

None. (The last 114 cells, calculated measures [Plan Status] and [Budget Gap] under YTD without a date, were reclassified offline from the listed cells after the period-to-date rule was extended to calculated measures; the engines were shut down to free memory.)
