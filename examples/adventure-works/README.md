# Example: Adventure Works Enterprise, Multidimensional to Tabular

The committed output of one conversion of the public Microsoft sample in
[samples/adventure-works-multidimensional-model-project](../../samples/adventure-works-multidimensional-model-project)
(`Enterprise`). Nothing here was edited by hand except this page and one header line of the validation report.

| File | What it is |
|---|---|
| [tmdl/](tmdl) | the converted model: 26 tables, 80 measures, 47 relationships, 21 hierarchies, 5 perspectives |
| [conversion-report.md](conversion-report.md) | the work list: converted, pattern, review, manual, with reasons |
| [mdx-mapping.md](mdx-mapping.md) | every statement of the MDX script and every KPI: class, DAX or the reason for refusing |
| [validation-report.md](validation-report.md) | MDX on the original cube vs DAX on the converted model |

## How far the numbers were checked

Run of 2026-11-12 on both engines over the same data; the TMDL here is identical to the TMDL of that run except for the
database name. The files are the output of the converter published on 2026-12-06. The current version writes some of them
differently (KPI trends and goals, time shifts, detail rows of a drillthrough action, account members, see
[CHANGELOG.md](../../CHANGELOG.md)); the comparison of 2026-12-30 gave the same counts per status
(one cell differs, see [validation-summary.md](../../docs/validation-summary.md)).

| Comparisons (measure x attribute) | |
|---|---|
| pass | 3463 |
| fail | 0 |
| known-gap (explained by an item in the report) | 241 |
| unverified (measure touched by a SCOPE that was not converted) | 35 |
| grain (duplicate captions, merged by name in Tabular) | 12 |
| skipped (attribute with more than 400 members) | 11 |

MDX patterns (time navigation, calculation groups, named sets, KPIs): 80 checks, 60 exact, 20 with differences, all
explained in [validation-mdx-patterns.md](../../docs/validation-mdx-patterns.md). So: not every number matches, and
every difference has a stated reason or is marked unverified.

## Four MDX statements and what came out


### Plain ratio: class A

Arithmetic converts one to one.

MDX:

```mdx
(
      [Measures].[Internet Sales Amount]
      -
      [Measures].[Internet Total Product Cost]
    )
    /
    [Measures].[Internet Sales Amount]
```

Generated:

````
measure 'Internet Gross Profit Margin' = CONVERT(([Internet Sales Amount] - [Internet Total Product Cost]), DOUBLE) / [Internet Sales Amount]
````

### Ratio to parent: class B

`CurrentMember.Level.Ordinal` and `.Parent` have no DAX equivalent, so each level gets a flag. Faithful, and long.

MDX:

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

Generated:

````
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
````

### Dynamic named set: class B

Becomes a flag measure used as a visual filter. Its limits are listed in the mapping report.

MDX:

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

Generated:

````
measure 'Top 50 Customers Flag' = IF(ISINSCOPE('Customer'[Customer]) && NOT ISEMPTY(FILTER(TOPN(50, ALLSELECTED('Customer'[CustomerKey], 'Customer'[Customer], 'Customer'[Customer Sort]), [Internet Sales Amount], DESC), 'Customer'[Customer] = SELECTEDVALUE('Customer'[Customer]))), 1)
````

### Quota allocation with SCOPE and FREEZE: class C, refused

The converter does not guess: a wrong number is worse than a refusal.

MDX:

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

Not converted: member range (A : B) in a SCOPE (in Scope ( [Date].[Fiscal Year].&[2012] : Null, [Date].[Fiscal].[Month].Members )); [Sales Amount Quota]: reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): MD evaluates those cells in the same pass, recursively

## Reproduce

Without any server (the conversion; the custom rollup formula of the Account dimension is read from the data, so
this output lacks the `Amount Rollup` measure, has a different `Amount` measure, 79 measures instead of 80 and
one report item less). From the repository root:

```bash
python md2tab/cli.py convert samples/adventure-works-multidimensional-model-project/Enterprise --out out/aw-ee --database AdventureWorksDW2022 --name AdventureWorks --no-validate
python md2tab/cli.py analyze samples/adventure-works-multidimensional-model-project/Enterprise --out out/aw-ee
```

With the data and both engines, `tools/run_pipeline.ps1` produces the 80 measures and the validation report (see
[Validation setup](../../README.md#validation-setup)).
