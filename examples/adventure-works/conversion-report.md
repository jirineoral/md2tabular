# Conversion report – Adventure Works

- Source: `AWDW2019Multidimensional-EE`
- Target: `ssas`
- TMDL validation (TOM deserialize): **OK**
- Model: tables 26, columns 439, measures 80, hierarchies 21, relationships 47, roles 0, perspectives 5
- Items by automation level: A=51, B=160, C=35
- Items by status: converted=66, dropped=5, info=21, manual=63, pattern=31, review=33, superseded=27

Automation levels: **A** deterministic, **B** pattern + agent judgment, **C** manual redesign.
Statuses: `converted` done, `placeholder` object exists with BLANK()/FALSE() body, `manual` not generated, `review` generated but semantics may differ, `info` FYI, `dropped`/`skipped` not carried over.

## manual (63)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R017 | dimension | `Customer[Yearly Income]` | Discretization | B | DiscretizationMethod=Automatic buckets=5. |
| R020 | dimension | `Reseller[Number of Employees]` | Discretization | B | DiscretizationMethod=Automatic buckets=4. |
| R026 | dimension | `Geography.Geography.State-Province` | HideMemberIf | B | HideMemberIf=NoName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass. |
| R028 | dimension | `Employee[Sick Leave Hours]` | Discretization | B | DiscretizationMethod=Automatic buckets=4. |
| R029 | dimension | `Employee[Vacation Hours]` | Discretization | B | DiscretizationMethod=Automatic buckets=4. |
| R030 | dimension | `Employee[Base Rate]` | Discretization | B | DiscretizationMethod=Automatic buckets=None. |
| R038 | dimension | `Promotion.Promotions.Type` | HideMemberIf | B | HideMemberIf=OnlyChildWithParentName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass. |
| R039 | dimension | `Promotion.Promotions.Promotion` | HideMemberIf | B | HideMemberIf=OnlyChildWithParentName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass. |
| R047 | dimension | `Destination Currency[Destination Currency]` | IsAggregatable=false | C | MD has no All member here (typical Scenario/Currency). Tabular will sum across members. |
| R051 | dimension | `Scenario[Scenario]` | IsAggregatable=false | C | MD has no All member here (typical Scenario/Currency). Tabular will sum across members. |
| R070 | dimension usage | `Internet Sales x Destination Currency via Exchange Rates` | currency conversion (M2M + MeasureExpression) | C | MD currency conversion via many-to-many + MeasureExpression. |
| R076 | dimension usage | `Reseller Sales x Destination Currency via Exchange Rates` | currency conversion (M2M + MeasureExpression) | C | MD currency conversion via many-to-many + MeasureExpression. |
| R078 | dimension usage | `Sales Summary x Destination Currency via Exchange Rates` | currency conversion (M2M + MeasureExpression) | C | MD currency conversion via many-to-many + MeasureExpression. |
| R093 | measure | `[Internet Sales Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R094 | measure | `[Internet Extended Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R095 | measure | `[Internet Tax Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R096 | measure | `[Internet Freight Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R097 | measure | `[Internet Unit Price]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R098 | measure | `[Internet Total Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R099 | measure | `[Internet Standard Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R102 | measure | `[Reseller Sales Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R103 | measure | `[Reseller Extended Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R104 | measure | `[Reseller Tax Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R105 | measure | `[Reseller Freight Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R106 | measure | `[Discount Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R107 | measure | `[Reseller Unit Price]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R109 | measure | `[Reseller Total Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R110 | measure | `[Reseller Standard Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R112 | measure | `[Unit Price]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R113 | measure | `[Extended Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R114 | measure | `[Standard Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R115 | measure | `[Total Product Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R116 | measure | `[Sales Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R117 | measure | `[Tax Amount]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R118 | measure | `[Freight Cost]` | MeasureExpression | B | MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation. |
| R128 | mdx | `statement #1 (Alter Cube CurrentCube Update Dimension [Destination Currenc...)` | ALTER CUBE | C | ALTER CUBE (default member / current cube changes). |
| R129 | mdx | `statement #2 (Scope ( [Destination Currency].[Destination Currency Code].M...)` | SCOPE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R130 | mdx | `statement #3 (Language( This ) = [Destination Currency].[Destination Curre...)` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R154 | mdx | `Core Product Group` | named set | B | Named sets have no model-level equivalent. |
| R155 | mdx | `Large Resellers` | named set | B | Named sets have no model-level equivalent. |
| R162 | mdx | `statement #36 (Scope ( [Date].[Fiscal Year].&[2013], [Date].[Fiscal].[Fisca...)` | SCOPE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R163 | mdx | `statement #37 (This = ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [D...)` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R164 | mdx | `statement #38 (Scope ( [Date].[Fiscal Year].&[2011], [Date].[Fiscal].[Month...)` | SCOPE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R165 | mdx | `statement #39 (This = [Date].[Fiscal].CurrentMember.Parent / 3)` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R166 | mdx | `statement #41 (Freeze ( [Date].[Fiscal].[Fiscal Quarter].Members, [Measures...)` | FREEZE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R167 | mdx | `statement #42 (Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal]...)` | SCOPE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R168 | mdx | `statement #43 (This = ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1,...)` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R169 | mdx | `statement #44 (This = [Measures].CurrentMember * [Date].[Fiscal].Parent)` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R170 | mdx | `statement #47 (Scope ( [Measures].[Amount], { [Account].[Accounts].[Account...)` | SCOPE | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R171 | mdx | `statement #48 (Format_String ( This ) = "#,#")` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R174 | mdx | `statement #52 (If IsEmpty ( ( [Measures].[Amount], [Scenario].[Scenario].[B...)` | other | C | Unclassified MDX statement. |
| R176 | mdx | `statement #54 (If IsEmpty ( ( [Measures].[Amount], [Scenario].[Scenario].[B...)` | other | C | Unclassified MDX statement. |
| R177 | mdx | `statement #55 (( [Account].[Accounts].&[95], [Measures].[Amount] ) = "NA")` | ASSIGNMENT | C | SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL). |
| R187 | kpi | `Revenue` | KPI | B | KPI expressions are MDX; convert value/goal/status/trend to DAX and attach a KPI to the value measure. |
| R189 | kpi | `Internet Revenue` | KPI | B | KPI expressions are MDX; convert value/goal/status/trend to DAX and attach a KPI to the value measure. |
| R192 | dimension | `Organization.Organizations` | unary operators / custom rollup | C | Parent-child rollup with unary operators, weights or custom rollup formulas on a non-account dimension is not reproduced: measures sum the subtree. Operators are kept in hidden column 'Organizations Unary Operator' (check_sql.py lists the values). |
| R240 | action | `City Map` | StandardAction | C | Actions are not part of the Tabular model (except drillthrough). |
| R241 | action | `Sales Reason Comparisons` | ReportAction | C | Actions are not part of the Tabular model (except drillthrough). |
| R242 | action | `Reseller Details` | Drillthrough | B | Actions are not part of the Tabular model (except drillthrough). |
| R243 | action | `Internet Details` | Drillthrough | B | Actions are not part of the Tabular model (except drillthrough). |
| R244 | action | `Finance Details` | Drillthrough | B | Actions are not part of the Tabular model (except drillthrough). |
| R245 | action | `Sales Summary Details` | Drillthrough | B | Actions are not part of the Tabular model (except drillthrough). |
| R246 | model | `-` | translations | B | 74 caption translations found; not generated in v1. |

## review (33)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R003 | dimension | `Date[Calendar Quarter]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R004 | dimension | `Date[Fiscal Quarter]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R005 | dimension | `Date[Calendar Semester]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R006 | dimension | `Date[Fiscal Semester]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R008 | dimension | `Date[Calendar Week]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R009 | dimension | `Date[Month Name]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R013 | dimension | `Date[Fiscal Week]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R014 | dimension | `Customer[Postal Code]` | composite key | B | MD key has 3 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R015 | dimension | `Customer[State-Province]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R016 | dimension | `Customer[City]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R018 | dimension | `Customer.Customer Geography.State-Province` | HideMemberIf | B | HideMemberIf=NoName -> hidden level column + hideMembers: hideBlankMembers. hideMembers is a hierarchy property: it hides blank members on every level of the hierarchy, also on levels without HideMemberIf, which MD shows. Empty names become NULL in the level column (Tabular hides NULL, not an empty string). Power BI ignores hideBlankMembers in the hierarchy slicer over a live connection to Analysis Services (learn.microsoft.com/power-bi/create-reports/power-bi-slicer-hierarchy-multiple-fields); check the client you use. |
| R023 | dimension | `Geography[City]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R024 | dimension | `Geography[State-Province]` | composite key | B | MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R025 | dimension | `Geography[Postal Code]` | composite key | B | MD key has 3 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy. |
| R045 | dimension | `Sales Territory.Sales Territory.Country` | HideMemberIf | B | HideMemberIf=OnlyChildWithParentName -> hidden level column + hideMembers: hideBlankMembers. hideMembers is a hierarchy property: it hides blank members on every level of the hierarchy, also on levels without HideMemberIf, which MD shows. MD hides the member only when it is the only child of its parent: a member named like its parent that has siblings is hidden in Tabular but shown in MD. The level column is blank where the name equals the parent name (SQL comparison, collation of the source; MD compares the formatted member names). A NULL name is hidden too. Power BI ignores hideBlankMembers in the hierarchy slicer over a live connection to Analysis Services (learn.microsoft.com/power-bi/create-reports/power-bi-slicer-hierarchy-multiple-fields); check the client you use. |
| R046 | dimension | `Sales Territory.Sales Territory.Region` | HideMemberIf | B | HideMemberIf=OnlyChildWithParentName -> hidden level column + hideMembers: hideBlankMembers. hideMembers is a hierarchy property: it hides blank members on every level of the hierarchy, also on levels without HideMemberIf, which MD shows. MD hides the member only when it is the only child of its parent: a member named like its parent that has siblings is hidden in Tabular but shown in MD. The level column is blank where the name equals the parent name (SQL comparison, collation of the source; MD compares the formatted member names). A NULL name is hidden too. Power BI ignores hideBlankMembers in the hierarchy slicer over a live connection to Analysis Services (learn.microsoft.com/power-bi/create-reports/power-bi-slicer-hierarchy-multiple-fields); check the client you use. |
| R064 | measure group | `Sales Orders` | partition scope differs | B | Same fact table as 'Sales Summary' but different partition queries, so the MD measure group sees different rows. Kept as a separate table to preserve numbers. |
| R087 | relationship | `Employee[Sales Territory Key] -> Sales Territory[SalesTerritoryKey]` | ambiguous path | B | Relationship would create an ambiguous filter path; generated as inactive. |
| R126 | measure | `[Sales Amount Quota]` | stored measure changed by the script | B | A SCOPE/assignment changes the values of this stored measure; the plain aggregation does not show that unless the assignment is applied as measure steps. |
| R127 | measure | `[Amount]` | stored measure changed by the script | B | A SCOPE/assignment changes the values of this stored measure; the plain aggregation does not show that unless the assignment is applied as measure steps. |
| R222 | measure | `[Channel Revenue Goal]` | dependency | B | References [Sales Amount Quota], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R223 | measure | `[Expense to Revenue Ratio]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R224 | measure | `[Net Income]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R225 | measure | `[Net Income Goal]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R226 | measure | `[Operating Profit]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R227 | measure | `[Operating Profit Goal]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R228 | measure | `[Operating Expenses]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R229 | measure | `[Operating Expenses Goal]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R230 | measure | `[Financial Gross Margin]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R231 | measure | `[Financial Gross Margin Goal]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R232 | measure | `[Return on Assets]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R233 | measure | `[Return on Assets Goal]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |
| R234 | measure | `[Financial Variance]` | dependency | B | References [Amount], changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the reason in its own report row: its numbers are as uncertain as that measure. |

## pattern (31)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R190 | measure | `[Amount]` | custom rollup formula | B | Member 98 uses its custom rollup formula (read from the data by check_sql.py). Its ancestors aggregate the regular rollup of its children (equal to MD only when the member's unary operator is ~); a formula that refers to another custom member gets that member's regular rollup; a default member with a formula is not covered. |
| R191 | measure | `[Amount]` | ByAccount + unary operators | B | Signed rollup over 'Account' with 7 sign columns; account types Asset, Liability, Balance use LastNonEmpty, others Sum (Learn default mapping; database account aliases are not read). The member = deepest common ancestor of the accounts in the filter context. Not reproduced: custom rollup formulas (Accounts Custom Rollup), operators other than + - ~, Statistical type (None), hidden non-leaf data members; with several accounts selected that have no common ancestor the signs are taken relative to the All member (MD aggregates each selected member). Unknown unary operators stop the refresh with an error. |
| R193 | mdx | `Scenario Calculations[Budget Variance]` | calculated member (non-measure) | B | Calculation item generated from the calculated member. Notes: Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique. Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context has several values (e.g. a parent member whose children differ), where MDX returns the property of the parent member itself. NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property. Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R194 | mdx | `Scenario Calculations[Budget Variance %]` | calculated member (non-measure) | B | Calculation item generated from the calculated member. Notes: Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique. Member property of CurrentMember becomes SELECTEDVALUE(column): BLANK when the filter context has several values (e.g. a parent member whose children differ), where MDX returns the property of the parent member itself. NON_EMPTY_BEHAVIOR dropped: a performance hint of the MD engine, no Tabular property. BACK_COLOR dropped: cell colors are report-level conditional formatting in Tabular. Calculated member on a non-measure dimension -> calculation item. A calculation group requires explicit measures (discourageImplicitMeasures) and turns measures into variant data type in Power BI reports; the original dimension members stay plain rows. The item references explicit measures (like the MDX); how other calculation groups apply to those references is not documented on Learn - test with more than one calculation group. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R195 | mdx | `[Internet Ratio to Parent Product]` | calculated member | B | Placeholder replaced by mapped DAX (verify with validate_patterns.py). Notes: CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member. MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both. |
| R196 | mdx | `[Growth in Customer Base]` | calculated member | B | Placeholder replaced by mapped DAX (verify with validate_patterns.py). Notes: The MDX expression returns a text label ("NA") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure. CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member. MDX PrevMember/Lag is positional (previous member of the level); DATEADD shifts dates. Equal for complete calendar periods; differs for partial periods at the edges of the date table, for levels that are not whole months/quarters/years, and when members are missing. |
| R197 | mdx | `[Reseller Ratio to Parent Product]` | calculated member | B | Placeholder replaced by mapped DAX (verify with validate_patterns.py). Notes: CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member. MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both. |
| R198 | mdx | `[Top 25 Selling Products]` | named set (dynamic) | B | Dynamic named set -> flag measure (visual-level filter = 1). Notes: Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED stands for the query context of a dynamic set; the measure is evaluated per cell, the MDX set once per query. TopCount returns exactly N members; TOPN and RANKX keep ties, so the flag can mark more than N members. Members with an empty measure rank as 0. Ranked by member key 'Product'[ProductKey]: members that share a caption stay separate, so the set can show fewer captions than N. A key with two captions would split into two rows. A filter on another column of the table stays in context: rows of Category -> Product give the top N per category, the MDX set is global. |
| R199 | mdx | `[Top 50 Customers]` | named set (dynamic) | B | Dynamic named set -> flag measure (visual-level filter = 1). Notes: Dynamic set -> flag measure used as a visual-level filter (= 1). ALLSELECTED stands for the query context of a dynamic set; the measure is evaluated per cell, the MDX set once per query. TopCount returns exactly N members; TOPN and RANKX keep ties, so the flag can mark more than N members. Members with an empty measure rank as 0. Ranked by member key 'Customer'[CustomerKey]: members that share a caption stay separate, so the set can show fewer captions than N. A key with two captions would split into two rows. A filter on another column of the table stays in context: rows of Category -> Product give the top N per category, the MDX set is global. |
| R200 | mdx | `[Negative Margin Products]` | named set (dynamic) | B | Dynamic named set -> flag measure (visual-level filter = 1). Notes: Dynamic set -> flag measure used as a visual-level filter (= 1) on 'Product'[Subcategory]. Members that share a caption are evaluated together. |
| R201 | mdx | `Product[New Product Models FY 2011]` | named set | B | Named set -> boolean calculated column. Notes: Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows). Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not. |
| R202 | mdx | `Product[New Product Models FY 2012]` | named set | B | Named set -> boolean calculated column. Notes: Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows). Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not. |
| R203 | mdx | `Product[New Product Models FY 2013]` | named set | B | Named set -> boolean calculated column. Notes: Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows). Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not. |
| R204 | mdx | `Product[Long Lead Products]` | named set | B | Named set -> boolean calculated column. Notes: Set on a non-key attribute: a row is flagged when its attribute member co-exists with the condition in any dimension row (Exists without a measure group = dimension rows). Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not. |
| R205 | mdx | `Promotion[High Discount Promotions]` | named set | B | Named set -> boolean calculated column. Notes: Set on the key attribute: the flag is the row condition itself (exact). Target choice: a boolean column usable in slicers and filters; MD sets also fix member order, which a flag does not. |
| R206 | mdx | `[Expense to Revenue Ratio]` | calculated member | B | Placeholder replaced by mapped DAX (verify with validate_patterns.py). Notes: Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R207 | mdx | `[Ratio to Parent Product]` | calculated member | B | Placeholder replaced by mapped DAX (verify with validate_patterns.py). Notes: CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member. MDX .Parent resets the levels below the parent; DAX removes filters from those level columns (and from attributes below them in the attribute relationships) and keeps the parent level value(s) visible in the current context (VALUES), so the parent is found even when only the lower level is grouped. Filters on unrelated attributes of the same table stay in both. |
| R208 | mdx | `[Amount]` | SCOPE | B | Dynamic format string from SCOPE FORMAT_STRING. Notes: Format string assignment over a subcube -> dynamic format string of the measure. The cell is in the subcube when every row in the filter context belongs to the scoped members (subtrees for parent-child). Format strings of .NET/VBA style are copied verbatim; check the Tabular rendering of MDX-specific sections. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R209 | mdx | `Summary P&L` | named set | B | Named set -> calculated table. Notes: Ordered member list of a parent-child hierarchy (mixed levels) -> calculated table with the member keys and their order. Each key stands for the member's subtree (PATHCONTAINS) when used in measures; a flag column cannot represent non-leaf members. |
| R210 | mdx | `Scenario Calculations[Budget Variance]` | assignment | B | Format string expression of the calculation item. Notes: Conditional FORMAT_STRING -> dynamic format string (formatStringDefinition) of the target calculation item / measure. The MDX format string has sections (positive;negative;zero;null). Whether Tabular clients render the 4th (null) section for BLANK values is not verified: a BLANK cell may show nothing instead of the text. Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique. |
| R211 | mdx | `Scenario Calculations[Budget Variance %]` | assignment | B | Format string expression of the calculation item. Notes: Conditional FORMAT_STRING -> dynamic format string (formatStringDefinition) of the target calculation item / measure. The MDX format string has sections (positive;negative;zero;null). Whether Tabular clients render the 4th (null) section for BLANK values is not verified: a BLANK cell may show nothing instead of the text. Member referenced by name: DAX filters every row with that name; MDX resolves the first member with that name. Equal when names are unique. |
| R212 | mdx | `[Growth in Customer Base] KPI Growth in Customer Base` | KPI | B | KPI attached to the value measure. Notes: The MDX expression returns a text label ("NA") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure. CurrentMember is emulated per level, deepest first: the level is current when its column is grouped (ISINSCOPE) or directly filtered to exactly one value (ISFILTERED && HASONEVALUE), so a slicer or page filter on one member behaves like an MDX WHERE member. Differences: a filter with several members is treated as the level above (MDX: an aggregate of the members); a single-value filter on a deeper level than the grouped one makes the deeper member current; a filter that leaves one value only through another column (cross-filter) is not a current member. Empty cells: MDX treats an empty operand as 0 when the other operand is not empty (empty * 5 = 0); DAX BLANK() * 5 = BLANK(). Values agree, display of zero vs blank differs. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Growth in Customer Base Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Road Signs', trend 'Standard Arrow'): check that the Tabular client knows the name. |
| R213 | mdx | `[Net Income] KPI Net Income` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Net Income' carries it and the KPI is attached to it. Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Net Income Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Road Signs', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name. |
| R214 | mdx | `[Operating Profit] KPI Operating Profit` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Operating Profit' carries it and the KPI is attached to it. Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Operating Profit Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name. Parent KPI / weight dropped: Tabular KPIs are flat. |
| R215 | mdx | `[Operating Expenses] KPI Operating Expenses` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Operating Expenses' carries it and the KPI is attached to it. Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Operating Expenses Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Descending'): check that the Tabular client knows the name. Parent KPI / weight dropped: Tabular KPIs are flat. |
| R216 | mdx | `[Financial Gross Margin] KPI Financial Gross Margin` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Financial Gross Margin' carries it and the KPI is attached to it. Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Financial Gross Margin Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Traffic Light', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name. Parent KPI / weight dropped: Tabular KPIs are flat. |
| R217 | mdx | `[Return on Assets] KPI Return on Assets` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Return on Assets' carries it and the KPI is attached to it. Parent-child member = the member and all its descendants (PATHCONTAINS); unary operators and custom rollups are not applied. The MDX expression returns a text label ("Not Budgeted") for some cells and numbers for others. The DAX measure returns BLANK() for those cells and stays numeric (no variant): the cells show empty instead of the label, the measure keeps its number format. If the label must be visible, show it in the report (e.g. a card or a tooltip), not in the measure. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Return on Assets Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R218 | mdx | `[Gross Profit Margin] KPI Product Gross Profit Margin` | KPI | B | KPI attached to the value measure. Notes: CurrentMember IS <member> becomes SELECTEDVALUE(column) == value: true also when a slicer leaves exactly that one member, false at levels above the member's attribute. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Product Gross Profit Margin Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Cylinder', trend 'Status Arrow - Ascending'): check that the Tabular client knows the name. |
| R219 | mdx | `[Financial Variance] KPI Financial Variance` | KPI | B | KPI attached to the value measure. Notes: Value is an expression: new measure 'Financial Variance' carries it and the KPI is attached to it. trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Financial Variance Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Variance Arrow', trend 'Status Arrow - Descending'): check that the Tabular client knows the name. Reads [Amount], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |
| R220 | mdx | `[Expense to Revenue Ratio] KPI Expense to Revenue Ratio` | KPI | B | KPI attached to the value measure. Notes: trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Expense to Revenue Ratio Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Gauge - Descending', trend 'Status Arrow - Descending'): check that the Tabular client knows the name. |
| R221 | mdx | `[Reseller Sales Amount] KPI Channel Revenue` | KPI | B | KPI attached to the value measure. Notes: trend: not translated (member or tuple without a measure: the value depends on the current measure of the cell, which a DAX measure / KPI expression does not have (only calculation items do)). KPIGoal() inside status/trend references the hidden helper measure 'Channel Revenue Goal' that carries the goal expression; the KPI targetExpression references it too. Graphics carried by name (status 'Cylinder', trend 'Standard Arrow'): check that the Tabular client knows the name. Reads [Sales Amount Quota], whose MDX script assignments are not (fully) converted: the numbers differ wherever those assignments apply. |

## dropped (5)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R053 | measure group | `Reseller Sales` | aggregation designs | C | MD aggregation designs have no Tabular equivalent (VertiPaq scans). |
| R055 | measure group | `Internet Sales` | aggregation designs | C | MD aggregation designs have no Tabular equivalent (VertiPaq scans). |
| R057 | measure group | `Sales Summary` | aggregation designs | C | MD aggregation designs have no Tabular equivalent (VertiPaq scans). |
| R059 | measure group | `Exchange Rates` | aggregation designs | C | MD aggregation designs have no Tabular equivalent (VertiPaq scans). |
| R067 | measure group | `Sales Targets` | aggregation designs | C | MD aggregation designs have no Tabular equivalent (VertiPaq scans). |

## converted (66)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R033 | dimension | `Employee.Employees` | parent-child | B | Naturalized with PATH + 6 level columns (default depth 6; verify max depth with data: EVALUATE ROW("max", MAX('Employee'[Employees Depth]))). Leaf levels repeat the parent name. |
| R048 | dimension | `Organization.Organizations` | parent-child | B | Naturalized with PATH + 6 level columns (default depth 6; verify max depth with data: EVALUATE ROW("max", MAX('Organization'[Organizations Depth]))). Leaf levels repeat the parent name. |
| R049 | dimension | `Department.Departments` | parent-child | B | Naturalized with PATH + 6 level columns (default depth 6; verify max depth with data: EVALUATE ROW("max", MAX('Department'[Departments Depth]))). Leaf levels repeat the parent name. |
| R050 | dimension | `Account.Accounts` | parent-child | B | Naturalized with PATH + 6 level columns (default depth 6; verify max depth with data: EVALUATE ROW("max", MAX('Account'[Accounts Depth]))). Leaf levels repeat the parent name. |
| R052 | measure group | `Reseller Sales` | partitions | A | 4 MD partitions (Molap) -> 4 Tabular partitions with the same source queries. |
| R054 | measure group | `Internet Sales` | partitions | A | 4 MD partitions (Molap) -> 4 Tabular partitions with the same source queries. |
| R056 | measure group | `Sales Summary` | partitions | A | 4 MD partitions (Molap) -> 4 Tabular partitions with the same source queries. |
| R058 | measure group | `Exchange Rates` | partitions | A | 1 MD partitions (Molap) -> 1 Tabular partitions with the same source queries. |
| R060 | measure group | `Internet Orders` | merged | A | Shares fact table and partitions with 'Internet Sales'; measures merged into it. |
| R061 | measure group | `Internet Customers` | merged | A | Shares fact table and partitions with 'Internet Sales'; measures merged into it. |
| R062 | measure group | `Sales Reasons` | partitions | A | 1 MD partitions (Molap) -> 1 Tabular partitions with the same source queries. |
| R063 | measure group | `Reseller Orders` | merged | A | Shares fact table and partitions with 'Reseller Sales'; measures merged into it. |
| R065 | measure group | `Sales Orders` | partitions | A | 4 MD partitions (Molap) -> 4 Tabular partitions with the same source queries. |
| R066 | measure group | `Sales Targets` | partitions | A | 1 MD partitions (Molap) -> 1 Tabular partitions with the same source queries. |
| R068 | measure group | `Financial Reporting` | partitions | A | 1 MD partitions (Molap) -> 1 Tabular partitions with the same source queries. |
| R069 | dimension usage | `Internet Sales x Internet Sales Order Details` | fact (degenerate) dimension | A | Attributes of 'Internet Sales Order Details' became columns of 'Internet Sales' (display folder 'Internet Sales Order Details'). |
| R071 | relationship | `Internet Sales x Sales Reason via Sales Reasons` | many-to-many | B | Bridge 'Sales Reasons' related to fact 'Internet Sales' on the degenerate key 'Internet Sales Order Details' with bidirectional filtering. |
| R072 | relationship | `Internet Orders x Sales Reason via Sales Reasons` | many-to-many | B | Bridge 'Sales Reasons' related to fact 'Internet Sales' on the degenerate key 'Internet Sales Order Details' with bidirectional filtering. |
| R073 | relationship | `Internet Customers x Sales Reason via Sales Reasons` | many-to-many | B | Bridge 'Sales Reasons' related to fact 'Internet Sales' on the degenerate key 'Internet Sales Order Details' with bidirectional filtering. |
| R074 | dimension usage | `Reseller Sales x Reseller Sales Order Details` | fact (degenerate) dimension | A | Attributes of 'Reseller Sales Order Details' became columns of 'Reseller Sales' (display folder 'Reseller Sales Order Details'). |
| R075 | relationship | `Reseller -> Geography` | reference dimension | A | Reference dimension 'Geography' via 'Reseller' became a snowflake relationship. |
| R077 | dimension usage | `Sales Summary x Sales Summary Order Details` | fact (degenerate) dimension | A | Attributes of 'Sales Summary Order Details' became columns of 'Sales Summary' (display folder 'Sales Summary Order Details'). |
| R079 | dimension usage | `Sales Orders x Sales Summary Order Details` | fact (degenerate) dimension | A | Attributes of 'Sales Summary Order Details' became columns of 'Sales Orders' (display folder 'Sales Summary Order Details'). |
| R080 | relationship | `Employee -> Sales Territory` | reference dimension | A | Reference dimension 'Sales Territory' via 'Employee' became a snowflake relationship. |
| R081 | relationship | `Sales Targets -> Date` | non-key granularity | B | Measure group 'Sales Targets' joins 'Date' at attribute 'Calendar Quarter' (not the key). Generated a many-to-many relationship on the (concatenated) attribute key. |
| R082 | relationship | `Organization -> Destination Currency` | reference dimension | A | Reference dimension 'Destination Currency' via 'Organization' became a snowflake relationship. |
| R083 | relationship | `Internet Sales -> Date` | role-playing dimension | A | Cube dimensions [Date, Ship Date, Delivery Date] share one table; active: Date; others inactive. |
| R084 | relationship | `Reseller Sales -> Date` | role-playing dimension | A | Cube dimensions [Date, Ship Date, Delivery Date] share one table; active: Date; others inactive. |
| R085 | relationship | `Sales Summary -> Date` | role-playing dimension | A | Cube dimensions [Date, Ship Date, Delivery Date] share one table; active: Date; others inactive. |
| R086 | relationship | `Sales Orders -> Date` | role-playing dimension | A | Cube dimensions [Date, Ship Date, Delivery Date] share one table; active: Date; others inactive. |
| R088 | dimension | `Account[Accounts]` | DefaultMember | B | MD default member reproduced in related measures: IF(ISFILTERED('Account'), <expr>, CALCULATE(<expr>, PATHCONTAINS('Account'[Accounts Path], 47))). |
| R089 | dimension | `Department[Departments]` | DefaultMember | B | MD default member reproduced in related measures: IF(ISFILTERED('Department'), <expr>, CALCULATE(<expr>, PATHCONTAINS('Department'[Departments Path], 1))). |
| R090 | dimension | `Organization[Organizations]` | DefaultMember | B | MD default member reproduced in related measures: IF(ISFILTERED('Organization'), <expr>, CALCULATE(<expr>, PATHCONTAINS('Organization'[Organizations Path], 1))). |
| R091 | dimension | `Scenario[Scenario]` | DefaultMember | B | MD default member reproduced in related measures: IF(ISFILTERED('Scenario'), <expr>, CALCULATE(<expr>, 'Scenario'[ScenarioKey] = 1)). |
| R092 | dimension | `Destination Currency[Destination Currency]` | DefaultMember | B | MD default member reproduced in related measures: IF(ISFILTERED('Destination Currency'), <expr>, CALCULATE(<expr>, 'Destination Currency'[Destination Currency] = "US Dollar")). |
| R100 | measure | `[Internet Order Count]` | aggregate DistinctCount | A | MD distinct count: verify NullProcessing (blank handling) matches. |
| R101 | measure | `[Customer Count]` | aggregate DistinctCount | A | MD distinct count: verify NullProcessing (blank handling) matches. |
| R108 | measure | `[Unit Price Discount Percent]` | aggregate None | B | AggregateFunction=None: value only when every related dimension is at its granularity (7 HASONEVALUE checks). Role-playing roles share one table. |
| R111 | measure | `[Reseller Order Count]` | aggregate DistinctCount | A | MD distinct count: verify NullProcessing (blank handling) matches. |
| R119 | measure | `[Order Count]` | aggregate DistinctCount | A | MD distinct count: verify NullProcessing (blank handling) matches. |
| R120 | measure group | `Sales Targets` | granularity / unrelated dimensions | A | IgnoreUnrelatedDimensions=False: measures return BLANK() when filtered below grain or by unrelated tables (32 columns/tables). |
| R121 | measure group | `Sales Targets` | inactive relationship activated in measures | A | Relationships inactive because of ambiguous paths are activated inside this measure group's measures: USERELATIONSHIP('Employee'[Sales Territory Key], 'Sales Territory'[SalesTerritoryKey]) |
| R122 | measure group | `Financial Reporting` | granularity / unrelated dimensions | A | IgnoreUnrelatedDimensions=False: measures return BLANK() when filtered below grain or by unrelated tables (10 columns/tables). |
| R124 | measure | `[Average Rate]` | aggregate AverageOfChildren | B | Semi-additive AverageOfChildren over Date[Date ValueColumn] (active date relationship). MD evaluates semi-additivity on the time dimension granularity; verify with data. |
| R125 | measure | `[End of Day Rate]` | aggregate LastNonEmpty | B | Semi-additive LastNonEmpty over Date[Date ValueColumn] (active date relationship). MD evaluates semi-additivity on the time dimension granularity; verify with data. |
| R131 | mdx | `[Internet Gross Profit]` | calculated measure | A | Translated deterministically. |
| R132 | mdx | `[Internet Gross Profit Margin]` | calculated measure | A | Translated deterministically. |
| R133 | mdx | `[Internet Average Unit Price]` | calculated measure | A | Translated deterministically. |
| R134 | mdx | `[Internet Average Sales Amount]` | calculated measure | A | Translated deterministically. |
| R135 | mdx | `[Internet Ratio to All Products]` | calculated measure | A | Translated deterministically. |
| R138 | mdx | `[Reseller Gross Profit]` | calculated measure | A | Translated deterministically. |
| R139 | mdx | `[Reseller Gross Profit Margin]` | calculated measure | A | Translated deterministically. |
| R140 | mdx | `[Reseller Average Unit Price]` | calculated measure | A | Translated deterministically. |
| R141 | mdx | `[Reseller Average Sales Amount]` | calculated measure | A | Translated deterministically. |
| R142 | mdx | `[Reseller Ratio to All Products]` | calculated measure | A | Translated deterministically. |
| R144 | mdx | `[Discount Percentage]` | calculated measure | A | Translated deterministically. |
| R145 | mdx | `[Average Unit Price]` | calculated measure | A | Translated deterministically. |
| R146 | mdx | `[Average Sales Amount]` | calculated measure | A | Translated deterministically. |
| R157 | mdx | `[Gross Profit]` | calculated measure | A | Translated deterministically. |
| R158 | mdx | `[Gross Profit Margin]` | calculated measure | A | Translated deterministically. |
| R160 | mdx | `[Ratio to All Products]` | calculated measure | A | Translated deterministically. |
| R235 | perspective | `Direct Sales` | perspective | A | 11 tables; KPIs (2) and actions (2) not carried. |
| R236 | perspective | `Channel Sales` | perspective | A | 12 tables; KPIs (1) and actions (3) not carried. |
| R237 | perspective | `Sales Summary` | perspective | A | 10 tables; KPIs (3) and actions (2) not carried. |
| R238 | perspective | `Finance` | perspective | A | 6 tables; KPIs (6) and actions (1) not carried. |
| R239 | perspective | `Sales Targets` | perspective | A | 6 tables; KPIs (0) and actions (2) not carried. |

## info (21)

| id | area | object | feature | lvl | detail |
|---|---|---|---|---|---|
| R001 | dimension | `Date[Fiscal Year]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R002 | dimension | `Date[Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R007 | dimension | `Date[Day Name]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R010 | dimension | `Date[Month Name]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R011 | dimension | `Date[Calendar Year]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R012 | dimension | `Date[Month of Year]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R019 | dimension | `Reseller[First Order Year]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R021 | dimension | `Reseller[Min Payment Amount]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R022 | dimension | `Reseller[Order Month]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R027 | dimension | `Employee[Hire Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R031 | dimension | `Employee[Start Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R032 | dimension | `Employee[End Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R034 | dimension | `Promotion[Discount Percent]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R035 | dimension | `Promotion[Max Quantity]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R036 | dimension | `Promotion[End Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R037 | dimension | `Promotion[Start Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R040 | dimension | `Product[Weight]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R041 | dimension | `Product[Start Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R042 | dimension | `Product[End Date]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R043 | dimension | `Product[Large Photo]` | ValueColumn | B | ValueColumn carried as hidden column; MD rollup/value semantics not reproduced. |
| R044 | dimension | `Product` | UnknownMember | A | UnknownMember=Hidden: Tabular shows unmatched fact rows under the blank member. |

## Work items (detail)

### R003 Date[Calendar Quarter] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R004 Date[Fiscal Quarter] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R005 Date[Calendar Semester] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R006 Date[Fiscal Semester] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R008 Date[Calendar Week] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R009 Date[Month Name] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R013 Date[Fiscal Week] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R014 Customer[Postal Code] – composite key (B, review)

MD key has 3 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R015 Customer[State-Province] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R016 Customer[City] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R017 Customer[Yearly Income] – Discretization (B, manual)

DiscretizationMethod=Automatic buckets=5.

Suggestion: Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.

### R020 Reseller[Number of Employees] – Discretization (B, manual)

DiscretizationMethod=Automatic buckets=4.

Suggestion: Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.

### R023 Geography[City] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R024 Geography[State-Province] – composite key (B, review)

MD key has 2 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R025 Geography[Postal Code] – composite key (B, review)

MD key has 3 columns; the visible column groups by name only. Members with the same name under different parents are merged when the column is used outside its hierarchy.

Suggestion: Keep hierarchy navigation; if uniqueness matters, make the name unique (e.g. append parent) or expose the key column.

### R026 Geography.Geography.State-Province – HideMemberIf (B, manual)

HideMemberIf=NoName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass.

Suggestion: Blank the level where MD hides it (NULL, not an empty string) in a level column and set hideMembers: hideBlankMembers on the hierarchy.

### R028 Employee[Sick Leave Hours] – Discretization (B, manual)

DiscretizationMethod=Automatic buckets=4.

Suggestion: Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.

### R029 Employee[Vacation Hours] – Discretization (B, manual)

DiscretizationMethod=Automatic buckets=4.

Suggestion: Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.

### R030 Employee[Base Rate] – Discretization (B, manual)

DiscretizationMethod=Automatic buckets=None.

Suggestion: Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.

### R038 Promotion.Promotions.Type – HideMemberIf (B, manual)

HideMemberIf=OnlyChildWithParentName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass.

Suggestion: Blank the level where MD hides it (NULL, not an empty string) in a level column and set hideMembers: hideBlankMembers on the hierarchy.

### R039 Promotion.Promotions.Promotion – HideMemberIf (B, manual)

HideMemberIf=OnlyChildWithParentName (ragged hierarchy) not converted: the MDX script or a KPI names this hierarchy or one of its level attributes; translated navigation (CurrentMember, Parent) reads the attribute columns, which a separate level column would bypass.

Suggestion: Blank the level where MD hides it (NULL, not an empty string) in a level column and set hideMembers: hideBlankMembers on the hierarchy.

### R047 Destination Currency[Destination Currency] – IsAggregatable=false (C, manual)

MD has no All member here (typical Scenario/Currency). Tabular will sum across members.

Suggestion: Guard measures: IF(HASONEVALUE(col), ..., ) or force a default in CALCULATE.

### R051 Scenario[Scenario] – IsAggregatable=false (C, manual)

MD has no All member here (typical Scenario/Currency). Tabular will sum across members.

Suggestion: Guard measures: IF(HASONEVALUE(col), ..., ) or force a default in CALCULATE.

### R064 Sales Orders – partition scope differs (B, review)

Same fact table as 'Sales Summary' but different partition queries, so the MD measure group sees different rows. Kept as a separate table to preserve numbers.

Original:
```mdx
Total_Orders_2011: NVERT(CHAR(4), SalesOrderLineNumber) AS SalesOrderDesc FROM FactInternetSales WHERE OrderDateKey <= '20111231'
Total_Orders_2012: mber) AS SalesOrderDesc FROM FactInternetSales WHERE OrderDateKey >= '20120101' AND OrderDateKey <= '20121231'
Total_Orders_2013: mber) AS SalesOrderDesc FROM FactInternetSales WHERE OrderDateKey >= '20130101' AND OrderDateKey <= '20131231'
Total_Orders_2008: mber) AS SalesOrderDesc FROM FactInternetSales WHERE OrderDateKey >= '20080101' AND OrderDateKey <= '20081231'
```

Suggestion: Confirm whether the difference is intentional; if not, fix the MD partitions (or merge the tables) and re-validate.

### R070 Internet Sales x Destination Currency via Exchange Rates – currency conversion (M2M + MeasureExpression) (C, manual)

MD currency conversion via many-to-many + MeasureExpression.

Original:
```mdx
(
   [Destination Currency].[Destination Currency].&[US Dollar],
   [Destination Currency].[Destination Currency Code].[All Destination Currencies]
)
```

Suggestion: Implement the SQLBI currency conversion pattern (https://www.daxpatterns.com/currency-conversion/): rate lookup by date and currency with SUMX over dates/currencies; keep Destination Currency as a disconnected slicer table.

### R076 Reseller Sales x Destination Currency via Exchange Rates – currency conversion (M2M + MeasureExpression) (C, manual)

MD currency conversion via many-to-many + MeasureExpression.

Original:
```mdx
(
   [Destination Currency].[Destination Currency].&[US Dollar],
   [Destination Currency].[Destination Currency Code].[All Destination Currencies]
)
```

Suggestion: Implement the SQLBI currency conversion pattern (https://www.daxpatterns.com/currency-conversion/): rate lookup by date and currency with SUMX over dates/currencies; keep Destination Currency as a disconnected slicer table.

### R078 Sales Summary x Destination Currency via Exchange Rates – currency conversion (M2M + MeasureExpression) (C, manual)

MD currency conversion via many-to-many + MeasureExpression.

Original:
```mdx
(
   [Destination Currency].[Destination Currency].&[US Dollar],
   [Destination Currency].[Destination Currency Code].[All Destination Currencies]
)
```

Suggestion: Implement the SQLBI currency conversion pattern (https://www.daxpatterns.com/currency-conversion/): rate lookup by date and currency with SUMX over dates/currencies; keep Destination Currency as a disconnected slicer table.

### R087 Employee[Sales Territory Key] -> Sales Territory[SalesTerritoryKey] – ambiguous path (B, review)

Relationship would create an ambiguous filter path; generated as inactive.

Suggestion: Activate in measures via USERELATIONSHIP or redesign (e.g. duplicate dimension).

### R093 [Internet Sales Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Sales Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R094 [Internet Extended Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Extended Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R095 [Internet Tax Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Tax Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R096 [Internet Freight Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Freight Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R097 [Internet Unit Price] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Unit Price] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R098 [Internet Total Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Total Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R099 [Internet Standard Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Internet Standard Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R102 [Reseller Sales Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Sales Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R103 [Reseller Extended Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Extended Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R104 [Reseller Tax Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Tax Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R105 [Reseller Freight Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Freight Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R106 [Discount Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Discount Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R107 [Reseller Unit Price] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Unit Price] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R109 [Reseller Total Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Total Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R110 [Reseller Standard Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Reseller Standard Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R112 [Unit Price] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Unit Price] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R113 [Extended Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Extended Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R114 [Standard Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Standard Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R115 [Total Product Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Total Product Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R116 [Sales Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Sales Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R117 [Tax Amount] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Tax Amount] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R118 [Freight Cost] – MeasureExpression (B, manual)

MeasureExpression is evaluated at fact-row x related-measure grain in MD; generated plain aggregation.

Original:
```mdx
[Freight Cost] / [Average Rate]
```

Suggestion: Rewrite as SUMX over the fact rows with the related value (e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate]))). For currency, use the currency conversion pattern.

### R128 statement #1 (Alter Cube CurrentCube Update Dimension [Destination Currenc...) – ALTER CUBE (C, manual)

ALTER CUBE (default member / current cube changes).

Original:
```mdx
Alter Cube 
  CurrentCube 
    Update Dimension [Destination Currency].[Destination Currency], 
      Default_Member = [Destination Currency].[Destination Currency].[US Dollar]
```

### R129 statement #2 (Scope ( [Destination Currency].[Destination Currency Code].M...) – SCOPE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Scope
(
   
   [Destination Currency].[Destination Currency Code].Members,
   [Destination Currency].[Destination Currency].[Destination Currency].Members

)
```

### R130 statement #3 (Language( This ) = [Destination Currency].[Destination Curre...) – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Language( This ) = 
   [Destination Currency].[Destination Currency].Properties( "Locale" )
```

### R154 Core Product Group – named set (B, manual)

Named sets have no model-level equivalent.

Original:
```mdx
Create Set CurrentCube.[Core Product Group]

As  DrillDownMember
    (
      [Product].[Product Categories].[Category].Members, 
      [Product].[Product Categories].[Category].[Bikes]
    ) 
,
Display_Folder = 'Sets'
```

Suggestion: Static list -> boolean flag column or a group column; dynamic Top-N -> TOPN-based measure / visual filter; or a field parameter.

### R155 Large Resellers – named set (B, manual)

Named sets have no model-level equivalent.

Original:
```mdx
Create Set CurrentCube.[Large Resellers]

 As Exists
    (
       [Reseller].[Reseller].[Reseller].Members,
       [Reseller].[Number of Employees].[Number of Employees].[81 - 100]
    ) 
,
Display_Folder = 'Sets'
```

Suggestion: Static list -> boolean flag column or a group column; dynamic Top-N -> TOPN-based measure / visual filter; or a field parameter.

### R162 statement #36 (Scope ( [Date].[Fiscal Year].&[2013], [Date].[Fiscal].[Fisca...) – SCOPE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Scope 
 ( 
    [Date].[Fiscal Year].&[2013],
    [Date].[Fiscal].[Fiscal Quarter].Members,
    [Measures].[Sales Amount Quota]
 )
```

### R163 statement #37 (This = ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1, [D...) – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
This = ParallelPeriod                             
          ( 
             [Date].[Fiscal].[Fiscal Year], 1,
             [Date].[Fiscal].CurrentMember 
          ) * 1.35
```

### R164 statement #38 (Scope ( [Date].[Fiscal Year].&[2011], [Date].[Fiscal].[Month...) – SCOPE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Scope 
  ( 
     [Date].[Fiscal Year].&[2011],
     [Date].[Fiscal].[Month].Members 
  )
```

### R165 statement #39 (This = [Date].[Fiscal].CurrentMember.Parent / 3) – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
This = [Date].[Fiscal].CurrentMember.Parent / 3
```

### R166 statement #41 (Freeze ( [Date].[Fiscal].[Fiscal Quarter].Members, [Measures...) – FREEZE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Freeze 
  ( 
     [Date].[Fiscal].[Fiscal Quarter].Members, 
     [Measures].[Sales Amount Quota] 
  )
```

### R167 statement #42 (Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal]...) – SCOPE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Scope 
  ( 
     [Date].[Fiscal Year].&[2012] : Null,
     [Date].[Fiscal].[Month].Members
  )
```

### R168 statement #43 (This = ( ParallelPeriod ( [Date].[Fiscal].[Fiscal Year], 1,...) – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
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
   )
```

### R169 statement #44 (This = [Measures].CurrentMember * [Date].[Fiscal].Parent) – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
This = [Measures].CurrentMember * [Date].[Fiscal].Parent
```

### R170 statement #47 (Scope ( [Measures].[Amount], { [Account].[Accounts].[Account...) – SCOPE (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Scope 
(
   [Measures].[Amount],
   { 
     [Account].[Accounts].[Account Level 02].&[96],   
     [Account].[Accounts].[Account Level 02].&[97],   
     [Account].[Accounts].[Account Level 02].&[99]    
   } 
)
```

### R171 statement #48 (Format_String ( This ) = "#,#") – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
Format_String ( This ) = "#,#"
```

### R174 statement #52 (If IsEmpty ( ( [Measures].[Amount], [Scenario].[Scenario].[B...) – other (C, manual)

Unclassified MDX statement.

Original:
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

### R176 statement #54 (If IsEmpty ( ( [Measures].[Amount], [Scenario].[Scenario].[B...) – other (C, manual)

Unclassified MDX statement.

Original:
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

### R177 statement #55 (( [Account].[Accounts].&[95], [Measures].[Amount] ) = "NA") – ASSIGNMENT (C, manual)

SCOPE/assignment changes cube values; must be re-implemented in measure logic (calculation group, SWITCH on ISINSCOPE, or ETL).

Original:
```mdx
( [Account].[Accounts].&[95], [Measures].[Amount] ) = "NA"
```

### R187 Revenue – KPI (B, manual)

KPI expressions are MDX; convert value/goal/status/trend to DAX and attach a KPI to the value measure.

Original:
```mdx
{"value": "[Measures].[Sales Amount]", "goal": "Case\n    When IsEmpty\n         (\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\n    Then [Measures].[Sales Amount]              \n    Else 1.15 *\n         ( \n           [Measures].[Sales Amount],\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\nEnd", "status": "Case\n    When KpiValue( \"Revenue\" ) / KpiGoal( \"Revenue\" ) >  1\n    Then 1\n    When KpiValue( \"Revenue\" ) / KpiGoal( \"Revenue\" ) <= 1\n         And \n         KpiValue( \"Revenue\" ) / KpiGoal( \"Revenue\" ) >= .85\n    Then 0\n    Else -1\nEnd", "trend": "Case\n    When IsEmpty\n         (\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\n    Then 0  \n    When VBA!Abs\n         (\n          ( \n            KpiValue( \"Revenue\" ) \n            - \n            (\n              KpiValue( \"Revenue\" ),\n              ParallelPeriod\n              ( \n                [Date].[Fiscal].[Fiscal Year],\n                1,\n                [Date].[Fiscal].CurrentMember\n              )\n            )\n          ) \n          /\n          (\n            KpiValue( \"Revenue\" ),\n            ParallelPeriod\n            ( \n              [Date].[Fiscal].[Fiscal Year],\n              1,\n              [Date].[Fiscal].CurrentMember\n            )\n          )  \n         ) <=.02\n    Then 0\n    When ( \n           KpiValue( \"Revenue\" ) \n           - \n           (\n             KpiValue( \"Revenue\" ),\n             ParallelPeriod\n             ( \n               [Date].[Fiscal].[Fiscal Year],\n               1,\n               [Date].[Fiscal].CurrentMember\n             )\n           ) \n         )\n         /\n         (\n           KpiValue( \"Revenue\" ),\n           ParallelPeriod\n           ( \n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         ) >.02\n    Then 1\n    Else -1\nEnd"}
```

Suggestion: TMDL: measure <value> ... kpi (targetExpression, statusExpression, statusGraphic).

### R189 Internet Revenue – KPI (B, manual)

KPI expressions are MDX; convert value/goal/status/trend to DAX and attach a KPI to the value measure.

Original:
```mdx
{"value": "[Measures].[Internet Sales Amount]", "goal": "Case\n    When IsEmpty\n         (\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\n    Then [Measures].[Internet Sales Amount]              \n    Else 1.10 *\n         ( \n           [Measures].[Internet Sales Amount],\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\nEnd", "status": "Case\n    When KpiValue( \"Internet Revenue\" ) / KpiGoal( \"Internet Revenue\" ) >  1\n    Then 1\n    When KpiValue( \"Internet Revenue\" ) / KpiGoal( \"Internet Revenue\" ) <= 1\n         And \n         KpiValue( \"Internet Revenue\" ) / KpiGoal( \"Internet Revenue\" ) >= .85\n    Then 0\n    Else -1\nEnd", "trend": "Case\n    When IsEmpty\n         (\n           ParallelPeriod\n           (\n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         )\n    Then 0  \n    When VBA!Abs\n         (\n          ( \n            KpiValue( \"Internet Revenue\" ) \n            - \n            (\n              KpiValue( \"Internet Revenue\" ),\n              ParallelPeriod\n              ( \n                [Date].[Fiscal].[Fiscal Year],\n                1,\n                [Date].[Fiscal].CurrentMember\n              )\n            )\n          ) \n          /\n          (\n            KpiValue( \"Internet Revenue\" ),\n            ParallelPeriod\n            ( \n              [Date].[Fiscal].[Fiscal Year],\n              1,\n              [Date].[Fiscal].CurrentMember\n            )\n          )  \n         ) <=.02\n    Then 0\n    When ( \n           KpiValue( \"Internet Revenue\" ) \n           - \n           (\n             KpiValue( \"Internet Revenue\" ),\n             ParallelPeriod\n             ( \n               [Date].[Fiscal].[Fiscal Year],\n               1,\n               [Date].[Fiscal].CurrentMember\n             )\n           ) \n         )\n         /\n         (\n           KpiValue( \"Internet Revenue\" ),\n           ParallelPeriod\n           ( \n             [Date].[Fiscal].[Fiscal Year],\n             1,\n             [Date].[Fiscal].CurrentMember\n           )\n         ) >.02\n    Then 1\n    Else -1\nEnd"}
```

Suggestion: TMDL: measure <value> ... kpi (targetExpression, statusExpression, statusGraphic).

### R192 Organization.Organizations – unary operators / custom rollup (C, manual)

Parent-child rollup with unary operators, weights or custom rollup formulas on a non-account dimension is not reproduced: measures sum the subtree. Operators are kept in hidden column 'Organizations Unary Operator' (check_sql.py lists the values).

Suggestion: Signed/weighted rollup like the account pattern (product of operators along the path) - weights need multiplication, not just signs.

### R240 City Map – StandardAction (C, manual)

Actions are not part of the Tabular model (except drillthrough).

Original:
```mdx
// URL for linking to MSN Maps
"http://maps.msn.com/home.aspx?plce1=" +

// Retreive the name of the current city
[Geography].[City].CurrentMember.Name + "," + 

// Append state-province name
[Geography].[State-Province].CurrentMember.Name + "," +

// Append country name
[Geography].[Country].CurrentMember.Name +

// Append region paramter 
"&regn1=" +

// Determine correct region paramter value
Case
    When [Geography].[Country].CurrentMember Is
         [Geography].[Country].&[Australia]
    Then "3"
    When [Geography].[Country].CurrentMember Is
         [Geography].[Country].&[Canada] 
         Or
         [Geography].[Country].CurrentMember Is
         [Geography].[Country].&[United States]
    Then "0"
    Else "1"
End 

// The "plce1" parameter represents a named location.
// The "regn1" parameter indicates the region in which 
// the named location is located.

// 0 = North America
// 1 = Europe
// 2 = World Atlas
// 3 = Australia
// 4 = Brazil
```

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R241 Sales Reason Comparisons – ReportAction (C, manual)

Actions are not part of the Tabular model (except drillthrough).

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R242 Reseller Details – Drillthrough (B, manual)

Actions are not part of the Tabular model (except drillthrough).

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R243 Internet Details – Drillthrough (B, manual)

Actions are not part of the Tabular model (except drillthrough).

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R244 Finance Details – Drillthrough (B, manual)

Actions are not part of the Tabular model (except drillthrough).

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R245 Sales Summary Details – Drillthrough (B, manual)

Actions are not part of the Tabular model (except drillthrough).

Suggestion: Drillthrough -> detailRowsDefinition on measures; URL/report actions -> report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).

### R246 - – translations (B, manual)

74 caption translations found; not generated in v1.

Suggestion: Generate cultures/*.tmdl (linguisticMetadata + translations) from IR.

## Data checks to run (sortByColumn uniqueness)

- `Date[Fiscal Year]` sorted by `Date[Fiscal Year Sort]`: each value must map to one sort value.
- `Date[Date]` sorted by `Date[Date Sort]`: each value must map to one sort value.
- `Date[Calendar Quarter]` sorted by `Date[Calendar Quarter Sort]`: each value must map to one sort value.
- `Date[Fiscal Quarter]` sorted by `Date[Fiscal Quarter Sort]`: each value must map to one sort value.
- `Date[Calendar Semester]` sorted by `Date[Calendar Semester Sort]`: each value must map to one sort value.
- `Date[Fiscal Semester]` sorted by `Date[Fiscal Semester Sort]`: each value must map to one sort value.
- `Date[Day Name]` sorted by `Date[Day Name Sort]`: each value must map to one sort value.
- `Date[Calendar Week]` sorted by `Date[Calendar Week Sort]`: each value must map to one sort value.
- `Date[Month Name]` sorted by `Date[Month Name Sort]`: each value must map to one sort value.
- `Date[Calendar Year]` sorted by `Date[Calendar Year Sort]`: each value must map to one sort value.
- `Date[Month of Year]` sorted by `Date[Month of Year Sort]`: each value must map to one sort value.
- `Date[Fiscal Week]` sorted by `Date[Fiscal Week Sort]`: each value must map to one sort value.
- `Date[Calendar Week of Year]` sorted by `Date[Calendar Week of Year Sort]`: each value must map to one sort value.
- `Date[Fiscal Week of Year]` sorted by `Date[Fiscal Week of Year Sort]`: each value must map to one sort value.
- `Customer[Customer]` sorted by `Customer[Customer Sort]`: each value must map to one sort value.
- `Customer[Postal Code]` sorted by `Customer[Postal Code Sort]`: each value must map to one sort value.
- `Customer[State-Province]` sorted by `Customer[State-Province Sort]`: each value must map to one sort value.
- `Customer[City]` sorted by `Customer[City Sort]`: each value must map to one sort value.
- `Customer[Date of First Purchase]` sorted by `Customer[Date of First Purchase Sort]`: each value must map to one sort value.
- `Customer[Marital Status]` sorted by `Customer[Marital Status Sort]`: each value must map to one sort value.
- `Customer[Gender]` sorted by `Customer[Gender Sort]`: each value must map to one sort value.
- `Customer[Home Owner]` sorted by `Customer[Home Owner Sort]`: each value must map to one sort value.
- `Reseller[Reseller]` sorted by `Reseller[Reseller Sort]`: each value must map to one sort value.
- `Reseller[Last Order Year]` sorted by `Reseller[Last Order Year Sort]`: each value must map to one sort value.
- `Reseller[First Order Year]` sorted by `Reseller[First Order Year Sort]`: each value must map to one sort value.
- `Reseller[Min Payment Amount]` sorted by `Reseller[Min Payment Amount Sort]`: each value must map to one sort value.
- `Reseller[Min Payment Type]` sorted by `Reseller[Min Payment Type Sort]`: each value must map to one sort value.
- `Reseller[Order Frequency]` sorted by `Reseller[Order Frequency Sort]`: each value must map to one sort value.
- `Reseller[Order Month]` sorted by `Reseller[Order Month Sort]`: each value must map to one sort value.
- `Geography[City]` sorted by `Geography[City Sort]`: each value must map to one sort value.
- `Geography[State-Province]` sorted by `Geography[State-Province Sort]`: each value must map to one sort value.
- `Geography[Postal Code]` sorted by `Geography[Postal Code Sort]`: each value must map to one sort value.
- `Employee[Employee]` sorted by `Employee[Employee Sort]`: each value must map to one sort value.
- `Employee[Sales Person Flag]` sorted by `Employee[Sales Person Flag Sort]`: each value must map to one sort value.
- `Employee[Hire Date]` sorted by `Employee[Hire Date Sort]`: each value must map to one sort value.
- `Employee[Pay Frequency]` sorted by `Employee[Pay Frequency Sort]`: each value must map to one sort value.
- `Employee[Salaried Flag]` sorted by `Employee[Salaried Flag Sort]`: each value must map to one sort value.
- `Employee[Gender]` sorted by `Employee[Gender Sort]`: each value must map to one sort value.
- `Employee[Start Date]` sorted by `Employee[Start Date Sort]`: each value must map to one sort value.
- `Employee[End Date]` sorted by `Employee[End Date Sort]`: each value must map to one sort value.
- `Promotion[Discount Percent]` sorted by `Promotion[Discount Percent Sort]`: each value must map to one sort value.
- `Promotion[Max Quantity]` sorted by `Promotion[Max Quantity Sort]`: each value must map to one sort value.
- `Promotion[End Date]` sorted by `Promotion[End Date Sort]`: each value must map to one sort value.
- `Promotion[Start Date]` sorted by `Promotion[Start Date Sort]`: each value must map to one sort value.
- `Product[Product]` sorted by `Product[Product Sort]`: each value must map to one sort value.
- `Product[Category]` sorted by `Product[Category Sort]`: each value must map to one sort value.
- `Product[Weight]` sorted by `Product[Weight Sort]`: each value must map to one sort value.
- `Product[Class]` sorted by `Product[Class Sort]`: each value must map to one sort value.
- `Product[Style]` sorted by `Product[Style Sort]`: each value must map to one sort value.
- `Product[Product Line]` sorted by `Product[Product Line Sort]`: each value must map to one sort value.
- `Product[Subcategory]` sorted by `Product[Subcategory Sort]`: each value must map to one sort value.
- `Product[Status]` sorted by `Product[Status Sort]`: each value must map to one sort value.
- `Product[Start Date]` sorted by `Product[Start Date Sort]`: each value must map to one sort value.
- `Product[End Date]` sorted by `Product[End Date Sort]`: each value must map to one sort value.
- `Sales Territory[Sales Territory Region]` sorted by `Sales Territory[Sales Territory Region Sort]`: each value must map to one sort value.
- `Sales Reason[Sales Reason]` sorted by `Sales Reason[Sales Reason Sort]`: each value must map to one sort value.
- `Source Currency[Source Currency Code]` sorted by `Source Currency[Source Currency Code Sort]`: each value must map to one sort value.
- `Destination Currency[Destination Currency Code]` sorted by `Destination Currency[Destination Currency Code Sort]`: each value must map to one sort value.
- `Organization[Organization]` sorted by `Organization[Organization Sort]`: each value must map to one sort value.
- `Organization[Currency Code]` sorted by `Organization[Currency Code Sort]`: each value must map to one sort value.
- `Department[Department]` sorted by `Department[Department Sort]`: each value must map to one sort value.
- `Scenario[Scenario]` sorted by `Scenario[Scenario Sort]`: each value must map to one sort value.
- `Customer[Commute Distance]` sorted by `Customer[Commute Distance Sort (2)]`: each value must map to one sort value.
- `Promotion[Promotion]` sorted by `Promotion[Promotion Sort]`: each value must map to one sort value.
- `Account[Account]` sorted by `Account[Account Sort]`: each value must map to one sort value.
- `Customer[Customer Geography - State-Province Level]` sorted by `Customer[Customer Geography - State-Province Level Sort]`: each value must map to one sort value.
- `Sales Territory[Sales Territory - Region Level]` sorted by `Sales Territory[Sales Territory - Region Level Sort]`: each value must map to one sort value.
