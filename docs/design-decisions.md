# Design decisions

Defaults of the converter and why they were chosen. The last column is an idea, not a feature, unless it names a switch listed by `python md2tab/cli.py convert --help`.

| # | Topic | Default | Why | Alternative (switch later) |
|---|---|---|---|---|
| D1 | Table grain | One table per **database** dimension; degenerate (fact) dimensions become columns on the fact table | Mirrors MD reuse, keeps the model small | One table per cube dimension role |
| D2 | Role-playing dimensions | One table, relationship of the role named like the table is active, other roles inactive | Standard Tabular practice, no data duplication | `--role-playing copy`: duplicate tables per role (needed when users slice by two roles at once) |
| D3 | Snowflake dimensions | Flattened with `LEFT JOIN`s following DSV relationships (child → parent) | Star schema is the Tabular sweet spot; MD attributes already define the flattened shape | Keep snowflake tables (closer to DSV, more relationships) |
| D4 | Reference dimensions | Separate table, relationship intermediate dim → referenced dim | Keeps Geography shared by Customer and Reseller | Flatten into each intermediate dimension |
| D5 | Measure groups on the same fact table | Merged into one Tabular table (e.g. Internet Sales + Internet Orders + Internet Customers) | MD needs separate MGs for distinct count; Tabular does not | Keep one table per MG |
| D6 | Partitions | MD partitions → Tabular partitions with the same source queries | MD partitions define which rows exist (numbers must match) | Single partition + incremental refresh policy |
| D7 | Dimension reads | `SELECT DISTINCT` over the attribute columns | MD tolerates duplicate keys (ErrorConfiguration); Tabular one-side columns must be unique | Fail fast on duplicates |
| D8 | Attribute columns | Visible column = NameColumn; hidden key column when key ≠ name; composite keys → concatenated key column | Tabular groups by column value, MD by key | Expose keys, make names unique |
| D9 | Sorting | `sortByColumn` = `MIN(key or key-rank) OVER (PARTITION BY name)` | Always a valid 1:1 sort even when names repeat under different keys | Sort by key only when names are unique (data check) |
| D10 | Non-key granularity | Many-to-many relationship on the concatenated attribute key + measure guard (BLANK below grain when `IgnoreUnrelatedDimensions=false`, otherwise `REMOVEFILTERS` below grain) | Reproduces MD behavior of budget/quota measure groups | Separate grain table (SQLBI budget pattern) |
| D11 | Unrelated dimensions | `IgnoreUnrelatedDimensions=false` → measure returns BLANK when an unrelated table is filtered; `true` → Tabular default (total repeats) | Same numbers as MD | Drop the guard for simplicity |
| D12 | Parent-child | `PATH` + N level columns (default N=6, data check), leaf repeats parent name | Standard naturalization | Exact depth from data at generation time |
| D13 | Semi-additive | `LASTDATE` / `LASTNONBLANK` / `AVERAGEX(VALUES(date))` over the time dimension date column | DAX patterns | Custom fiscal calendars |
| D14 | Calculated measures | A deterministic MDX subset (arithmetic, IIF zero-guards → `DIVIDE`, `IsEmpty`, tuples with key slicers, `Root()`), then the mapping layer (`md2tab/mdx_map.py`) for known patterns; everything else is a `BLANK()` placeholder with the `MD_MDX` annotation and a work item | Never emit DAX that cannot be justified; an agent or a human resolves the rest | `--no-mdx-patterns` (deterministic subset only) |
| D15 | Division | MDX `/` kept as DAX `/` (both give ∞ on zero); `DIVIDE` only when MDX guarded the denominator | Numbers must match MD | `--safe-divide` |
| D16 | Security | Member-list `AllowedSet`/`DeniedSet` → row filter; anything else → `FALSE()` deny-all + work item | Secure default | – |
| D17 | Data source | `--target ssas`: legacy provider data source + SQL query partitions; `--target pbi`: Power Query partitions with `Server`/`Database` parameters | SSAS deploy works without credentials plumbing; Power BI needs M | Structured (M) data source for SSAS |
| D18 | Time navigation | `PrevMember`, `Lag`, `PeriodsToDate`, `ParallelPeriod` → DAX time intelligence (`DATEADD`, `DATESYTD`) | Readable DAX; differs from MD where the calendar attributes disagree with the dates | `--time-shift positional` (hierarchy order, matches MD) |
| D19 | `CurrentMember` | A level is current when it is grouped or filtered to one value | Behaves like an MDX WHERE member with slicers | `--current-member grouping` (shorter DAX, ignores slicers) |
| D20 | Calculated members on dimensions, named sets, KPIs | Calculation groups; flag columns or flag measures; KPI on the value measure with a hidden goal measure | Closest native Tabular objects | `--no-mdx-patterns` |
| D21 | Not generated | Translations/cultures, actions, discretization buckets, currency conversion | Listed in the report as B/C items | – |

## Validation principle
A conversion is only as good as its numbers: the original MD project is deployed next to the converted
model on the **same relational data** and compared cell by cell (MDX vs DAX) for every converted measure
and every related attribute (`md2tab/compare.py`). Differences are either fixed or explained by a report item.
