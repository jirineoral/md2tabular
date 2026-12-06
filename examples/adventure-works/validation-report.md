# Validation report – MDX (original MD) vs DAX (converted Tabular)

- Run of 2026-11-12: original cube on a local SSAS Multidimensional engine, converted model on a local Tabular engine, same SQL source (AdventureWorksDW2022 in LocalDB).
- Comparisons (measure × attribute): grain=12, known-gap=241, pass=3463, skipped=11, unverified=35
- Attributes tested: 115; measures tested: 59; elapsed 41s
- `grain`: unexplained differences only on member captions that are duplicated in MD (composite key, Tabular merges by name); other differing members are counted in `excused` with their reason.

- `unverified`: difference on a measure changed by an unconverted SCOPE; neither explained nor passed (see the section below).
- `known-gap`: difference explained by a reported conversion gap (ByAccount, discretization, an unconverted SCOPE whose assigned value MD shows on every differing member, default member, currency conversion).

## Per measure

| measure | aggregate | pass | fail | unverified | known-gap | grain | errors |
|---|---|---|---|---|---|---|---|
| Amount | ByAccount | 22 | 0 | 4 | 0 | 1 | 0 |
| Average Rate | AverageOfChildren | 20 | 0 | 0 | 0 | 0 | 0 |
| Average Sales Amount | calc | 51 | 0 | 0 | 2 | 0 | 0 |
| Average Unit Price | calc | 51 | 0 | 0 | 2 | 0 | 0 |
| Customer Count | DistinctCount | 67 | 0 | 0 | 1 | 0 | 0 |
| Discount Amount | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Discount Percentage | calc | 74 | 0 | 0 | 6 | 0 | 0 |
| End of Day Rate | LastNonEmpty | 20 | 0 | 0 | 0 | 0 | 0 |
| Expense to Revenue Ratio | calc | 51 | 0 | 0 | 2 | 0 | 0 |
| Extended Amount | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Freight Cost | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Gross Profit | calc | 51 | 0 | 0 | 2 | 0 | 0 |
| Gross Profit Margin | calc | 51 | 0 | 0 | 2 | 0 | 0 |
| Growth in Customer Base | calc | 1 | 0 | 0 | 67 | 0 | 0 |
| Internet Average Sales Amount | calc | 63 | 0 | 0 | 3 | 2 | 0 |
| Internet Average Unit Price | calc | 63 | 0 | 0 | 3 | 2 | 0 |
| Internet Extended Amount | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Freight Cost | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Gross Profit | calc | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Gross Profit Margin | calc | 63 | 0 | 0 | 3 | 2 | 0 |
| Internet Order Count | DistinctCount | 67 | 0 | 0 | 1 | 0 | 0 |
| Internet Order Quantity | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Ratio to All Products | calc | 65 | 0 | 0 | 1 | 2 | 0 |
| Internet Ratio to Parent Product | calc | 64 | 0 | 0 | 2 | 2 | 0 |
| Internet Sales Amount | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Standard Product Cost | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Tax Amount | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Total Product Cost | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Transaction Count | Count | 65 | 0 | 0 | 3 | 0 | 0 |
| Internet Unit Price | Sum | 65 | 0 | 0 | 3 | 0 | 0 |
| Order Count | DistinctCount | 51 | 0 | 0 | 0 | 0 | 0 |
| Order Quantity | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Ratio to All Products | calc | 53 | 0 | 0 | 0 | 0 | 0 |
| Ratio to Parent Product | calc | 53 | 0 | 0 | 0 | 0 | 0 |
| Reseller Average Sales Amount | calc | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Average Unit Price | calc | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Extended Amount | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Freight Cost | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Gross Profit | calc | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Gross Profit Margin | calc | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Order Count | DistinctCount | 76 | 0 | 0 | 4 | 0 | 0 |
| Reseller Order Quantity | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Ratio to All Products | calc | 76 | 0 | 0 | 4 | 0 | 0 |
| Reseller Ratio to Parent Product | calc | 75 | 0 | 0 | 4 | 1 | 0 |
| Reseller Sales Amount | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Standard Product Cost | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Tax Amount | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Total Product Cost | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Transaction Count | Count | 74 | 0 | 0 | 6 | 0 | 0 |
| Reseller Unit Price | Sum | 74 | 0 | 0 | 6 | 0 | 0 |
| Sales Amount | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Sales Amount Quota | Sum | 8 | 0 | 31 | 0 | 0 | 0 |
| Sales Reason Count | Count | 2 | 0 | 0 | 0 | 0 | 0 |
| Standard Product Cost | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Tax Amount | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Total Product Cost | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Transaction Count | Count | 51 | 0 | 0 | 2 | 0 | 0 |
| Unit Price | Sum | 51 | 0 | 0 | 2 | 0 | 0 |
| Unit Price Discount Percent | None | 80 | 0 | 0 | 0 | 0 | 0 |

## Unverified: 35 comparisons of 2 measures

These differ between MD and Tabular and the measure is changed by a SCOPE/assignment that the conversion did not reproduce. The difference is probably that SCOPE, but this is **not proven** for the members it covers. They are not counted as known gaps and not as passed.

| measure | comparisons | reason |
|---|---|---|
| Amount | 4 | targeted by SCOPE/assignment (not converted) |
| Sales Amount Quota | 31 | targeted by SCOPE/assignment (not converted) |

## Errors / skipped

- skipped Date.Date : 3652 members > 400
- skipped Date.Calendar Week : 530 members > 400
- skipped Date.Fiscal Week : 478 members > 400
- skipped Customer.Customer : 18470 members > 400
- skipped Reseller.Reseller : 699 members > 400
- skipped Reseller.Geography Key : 510 members > 400
- skipped Geography.City : 562 members > 400
- skipped Geography.Postal Code : 635 members > 400
- skipped Geography.Geography Key : 655 members > 400
- skipped Product.Product : 504 members > 400
- skipped Product.Large Photo : 606 members > 400
