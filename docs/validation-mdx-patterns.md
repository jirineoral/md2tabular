# Pattern validation - AW Enterprise, MD cube vs converted Tabular (mdx patterns, default options)

- Run of 2026-11-12, local engines, same SQL data (AdventureWorksDW2022).
- Checks: 80; exact match: 60; with differences: 20; errors: 0
- Differences without an explanation: 0

Options: CurrentMember = grouped or one value in a slicer/WHERE (default `--current-member slicer`); time navigation = DAX time intelligence (default `--time-shift dateadd`, calendar year, no fiscal year end). Checks marked 'positional option' run the same expression with `--time-shift positional`.

Where AW differs because of the data: AdventureWorksDW2022 `DimDate` labels Jan-Jun 2011 as fiscal year 2010 (FY 2010 has 546 days, FY 2011 550). The cube navigates fiscal members by position, DAX time intelligence by dates, so measures that navigate the Fiscal hierarchy (Growth in Customer Base, PrevMember/ParallelPeriod on Fiscal) differ around FY 2010-2011. Calendar-year navigation matches exactly. The positional option matches the cube everywhere.

| check | cells | mismatches | explained by | example (key, column, MD, Tabular) / error |
|---|---|---|---|---|
| Internet Ratio to Parent Product @ Product Categories level 1 | 3 | 0 |  |  |
| Internet Ratio to Parent Product @ Product Categories level 2 | 17 | 0 |  |  |
| Internet Ratio to Parent Product @ Product Categories level 3 | 130 | 28 | grain: product names repeat under several keys (SCD history); MD keeps one member per key, Tabular groups by name | (('Bikes', 'Mountain Bikes', 'Mountain-200 Black, 38'), 'Internet Ratio to Parent Product', 0.09592473663434216, 0.1301012179407612) |
| Reseller Ratio to Parent Product @ Product Categories level 1 | 4 | 0 |  |  |
| Reseller Ratio to Parent Product @ Product Categories level 2 | 33 | 0 |  |  |
| Reseller Ratio to Parent Product @ Product Categories level 3 | 250 | 66 | grain: product names repeat under several keys (SCD history); MD keeps one member per key, Tabular groups by name | (('Accessories', 'Helmets', 'Sport-100 Helmet, Black'), 'Reseller Ratio to Parent Product', 0.1698811876517856, 0.3398182229176489) |
| Ratio to Parent Product @ Product Categories level 1 | 4 | 0 |  |  |
| Ratio to Parent Product @ Product Categories level 2 | 35 | 0 |  |  |
| Ratio to Parent Product @ Product Categories level 3 | 266 | 66 | grain: product names repeat under several keys (SCD history); MD keeps one member per key, Tabular groups by name | (('Accessories', 'Helmets', 'Sport-100 Helmet, Black'), 'Ratio to Parent Product', 0.24151423338590602, 0.3323417140335372) |
| Internet Ratio to Parent Product with Category Bikes in WHERE / slicer | 4 | 0 |  |  |
| Internet Ratio to Parent Product with Category Clothing in WHERE / slicer | 3 | 0 |  |  |
| Ratio to Parent Product with Category Bikes in WHERE / slicer | 4 | 0 |  |  |
| Ratio to Parent Product with Category Clothing in WHERE / slicer | 5 | 0 |  |  |
| Growth in Customer Base @ Fiscal level 1 | 4 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011',), 'Growth in Customer Base', 1.7017017017017018, 1.6643632773938795) |
| Growth in Customer Base @ Fiscal level 2 | 8 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010'), 'Growth in Customer Base', None, 70.35714285714286) |
| Growth in Customer Base @ Fiscal level 3 | 14 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010', 'Q3 FY 2010'), 'Growth in Customer Base', None, 30.285714285714285) |
| Growth in Customer Base @ Fiscal level 4 | 41 | 7 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010', 'Q3 FY 2010', 'January 2011'), 'Growth in Customer Base', None, 9.285714285714286) |
| Expense to Revenue Ratio @ Fiscal Year | 4 | 0 |  |  |
| KPI Net Income @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Net Income @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Operating Profit @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Operating Profit @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Operating Expenses @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Operating Expenses @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Financial Gross Margin @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Financial Gross Margin @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Return on Assets @ Fiscal level 1 | 30 | 10 | goal returns the text 'Not Budgeted' in MD; the converted goal returns BLANK() so the measure stays numeric (by design: clean Power BI behaviour) | (('FY 2005',), 'Goal', 'Not Budgeted', None) |
| KPI Return on Assets @ Fiscal level 3 | 108 | 36 | goal returns the text 'Not Budgeted' in MD; the converted goal returns BLANK() so the measure stays numeric (by design: clean Power BI behaviour) | (('FY 2005', 'H2 FY 2005', 'Q3 FY 2005'), 'Goal', 'Not Budgeted', None) |
| KPI Channel Revenue @ Fiscal level 1 | 30 | 2 | goal [Sales Amount Quota] is changed by the SCOPE/FREEZE quota allocation in MD (class C, not converted) | (('FY 2013',), 'Goal', 55242000.0, 10359000.0) |
| KPI Channel Revenue @ Fiscal level 3 | 108 | 5 | goal [Sales Amount Quota] is changed by the SCOPE/FREEZE quota allocation in MD (class C, not converted) | (('FY 2013', 'H1 FY 2013', 'Q1 FY 2013'), 'Goal', 10852650.0, 10359000.0) |
| KPI Product Gross Profit Margin @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Product Gross Profit Margin @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Expense to Revenue Ratio @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Expense to Revenue Ratio @ Fiscal level 3 | 108 | 0 |  |  |
| KPI Growth in Customer Base @ Fiscal level 1 | 30 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011',), 'Value', 1.7017017017017018, 1.6643632773938795) |
| KPI Growth in Customer Base @ Fiscal level 3 | 108 | 3 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010', 'Q3 FY 2010'), 'Value', None, 30.285714285714285) |
| KPI Financial Variance @ Fiscal level 1 | 30 | 0 |  |  |
| KPI Financial Variance @ Fiscal level 3 | 108 | 0 |  |  |
| expression ParallelPeriod year @ level 1 | 4 | 3 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011',), 'ParallelPeriod year', 10799059.346799783, 11331808.9619) |
| expression ParallelPeriod year @ level 3 | 13 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011', 'H1 FY 2011', 'Q2 FY 2011'), 'ParallelPeriod year', None, 532749.6151) |
| expression ParallelPeriod year @ level 4 | 37 | 13 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011', 'H1 FY 2011', 'Q2 FY 2011', 'December 2011'), 'ParallelPeriod year', None, 532749.6151) |
| expression PrevMember fiscal @ level 1 | 4 | 3 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2011',), 'PrevMember fiscal', 10799059.346799783, 11331808.9619) |
| expression PrevMember fiscal @ level 3 | 14 | 2 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010', 'Q3 FY 2010'), 'PrevMember fiscal', None, 532749.6151) |
| expression PrevMember fiscal @ level 4 | 41 | 7 | default DAX time intelligence (DATEADD) on the Fiscal hierarchy: AdventureWorksDW2022 DimDate labels Jan-Jun 2011 as FY 2010 (FY 2010 = 546 days, FY 2011 = 550), so shifting dates does not land on the cube's previous fiscal member; the positional option matches exactly (checks marked 'positional option') | (('FY 2010', 'H2 FY 2010', 'Q3 FY 2010', 'January 2011'), 'PrevMember fiscal', None, 532749.6151) |
| expression Lag 3 calendar @ level 1 | 2 | 0 |  |  |
| expression Lag 3 calendar @ level 3 | 14 | 0 |  |  |
| expression Lag 3 calendar @ level 4 | 38 | 0 |  |  |
| expression YTD calendar @ level 1 | 5 | 0 |  |  |
| expression YTD calendar @ level 3 | 17 | 0 |  |  |
| expression YTD calendar @ level 4 | 49 | 0 |  |  |
| expression ParallelPeriod year (positional option) @ level 1 | 4 | 0 |  |  |
| expression ParallelPeriod year (positional option) @ level 3 | 12 | 0 |  |  |
| expression ParallelPeriod year (positional option) @ level 4 | 25 | 0 |  |  |
| expression PrevMember fiscal (positional option) @ level 1 | 4 | 0 |  |  |
| expression PrevMember fiscal (positional option) @ level 3 | 13 | 0 |  |  |
| expression PrevMember fiscal (positional option) @ level 4 | 38 | 0 |  |  |
| expression Lag 3 calendar (positional option) @ level 1 | 2 | 0 |  |  |
| expression Lag 3 calendar (positional option) @ level 3 | 14 | 0 |  |  |
| expression Lag 3 calendar (positional option) @ level 4 | 38 | 0 |  |  |
| expression YTD calendar (positional option) @ level 1 | 5 | 0 |  |  |
| expression YTD calendar (positional option) @ level 3 | 17 | 0 |  |  |
| expression YTD calendar (positional option) @ level 4 | 49 | 0 |  |  |
| expression fiscal year-to-date (positional option) @ level 1 | 4 | 0 |  |  |
| expression fiscal year-to-date (positional option) @ level 3 | 14 | 0 |  |  |
| expression fiscal year-to-date (positional option) @ level 4 | 48 | 0 |  |  |
| Amount (ByAccount, unary operators) @ Accounts level 1, FY 2012 | 3 | 1 | MDX script assigns the text "NA" to (Statistical Accounts, Amount) (cell assignment, class C, not converted) | (('Statistical Accounts',), 'Amount', 'NA', None) |
| Amount (ByAccount, unary operators) @ Accounts level 2, FY 2012 | 9 | 0 |  |  |
| Amount (ByAccount, unary operators) @ Accounts level 3, FY 2012 | 12 | 0 |  |  |
| Amount (ByAccount, unary operators) @ Accounts level 4, FY 2012 | 30 | 0 |  |  |
| Amount (ByAccount, unary operators) @ Accounts level 5, FY 2012 | 40 | 0 |  |  |
| calc item Budget Variance @ Fiscal Year | 2 | 0 |  |  |
| calc item Budget Variance % @ Fiscal Year | 2 | 0 |  |  |
| named set New Product Models FY 2011 (flag column) | 12 | 0 |  |  |
| named set New Product Models FY 2012 (flag column) | 52 | 0 |  |  |
| named set New Product Models FY 2013 (flag column) | 80 | 0 |  |  |
| named set Long Lead Products (flag column) | 15 | 0 |  |  |
| named set High Discount Promotions (flag column) | 6 | 0 |  |  |
| named set Top 25 Selling Products (flag measure) | 19 | 0 |  |  |
| named set Top 50 Customers (flag measure) | 50 | 0 |  |  |
| named set Negative Margin Products (flag measure) | 3 | 0 |  |  |
