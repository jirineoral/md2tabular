# MD2Tabular

Migrate an SSAS **Multidimensional** project to a **Tabular / Power BI** semantic model (TMDL or PBIP), and prove
with numbers that the result returns what the cube returns.

- **Converter** (`md2tab/`): reads the project source files (`.dwproj`, `.ds`, `.dsv`, `.dim`, `.cube`, `.role`),
  writes TMDL (or a Power BI project) and a work-item report that says what converted, what needs review and what
  needs a human.
- **MDX → DAX mapping**: calculated members, time navigation (PrevMember, Lag, YTD, ParallelPeriod), calculated
  members on dimensions → calculation groups, named sets → flag columns / flag measures, KPIs, unary operators and
  ByAccount, SCOPE assignments where the result can be shown to be equal. Everything else is refused with a reason.
- **Number-level validation** (optional, Windows): the same question as MDX on the original cube and DAX on the
  converted model, over the same data.
- **Agent skill** (`skills/md-to-tabular/SKILL.md`): lets an AI coding agent run the pipeline, resolve the
  review items and document the rest.

Tested on: the public Adventure Works Multidimensional samples (Enterprise, Standard, the tutorial lessons),
WideWorldImporters, a third-party cube (Packt Sales, not included here) and a synthetic SCOPE-heavy cube.

Result (comparison against both engines, last on 2026-12-31: Adventure Works Enterprise and
Standard, tutorial Lesson 10, Packt Sales and WideWorldImporters completely, the synthetic SCOPE cube in 14 of 20
combinations of script version and view): no `fail` on any of these cubes. Known gaps, unverified, grain
and skipped comparisons, and 8 differences on WideWorldImporters found by an extra check, are listed in
[docs/validation-summary.md](docs/validation-summary.md). It is a migration accelerator, not a one-click migration.
What changed since the first release: [CHANGELOG.md](CHANGELOG.md).

## Install

There is no package to install: clone or copy this repository and run the scripts from its root.

| You want to | You need |
|---|---|
| convert and analyze a project | Python 3.11+ (tested with 3.13), standard library only |
| run the tests | `pip install pytest` |
| validate the TMDL (TOM) | Windows, .NET runtime, `pip install -r requirements.txt`, the client libraries below |
| compare numbers with the original cube | the above, SQL Server 2025 Analysis Services (the free Developer edition is enough), SQL Server or LocalDB with the source data, ODBC Driver 18 for SQL Server |

## Quickstart (no Analysis Services needed)

Run from the repository root, with the Adventure Works Multidimensional sample that is in `samples/`:

```bash
python md2tab/cli.py convert samples/adventure-works-multidimensional-model-project/Enterprise --out out/aw-ee --target pbi --no-validate
python md2tab/cli.py analyze samples/adventure-works-multidimensional-model-project/Enterprise --out out/aw-ee-analysis
```

The `NOTE: no project files in ...` line is expected: the sample folder holds one project folder and the tool
descends into it.

1. `out/aw-ee/conversion-report.md` is the work list: what converted, what needs review, what needs a human.
   Read it first.
2. `out/aw-ee-analysis/mdx-mapping.md` shows every statement of the MDX script with its class and the DAX.
3. `out/aw-ee/AWDW2014Multidimensional-EE.pbip` opens in Power BI Desktop. To load data, set the `Server` and
   `Database` parameters to a restored
   [AdventureWorksDW](https://learn.microsoft.com/sql/samples/adventureworks-install-configure) (the default is
   `localhost` / `AdventureWorksDW2019`, taken from the data source of the cube; change them to your database) and
   refresh. The project is named after the cube file (`AWDW2014...`), not after the `AWDW2019...` folder.
   Desktop asks once for the credentials of the database and, because the partitions are native SQL queries, to
   approve each query. Tried on Power BI Desktop 2.160 against AdventureWorksDW2022 in LocalDB: all 26 tables load,
   and Internet and Reseller Sales Amount equal the SQL totals. Auto date/time is off in the generated model, so
   Desktop adds no hidden date tables.

`--target ssas` (default) writes TMDL with a SQL Server data source for Analysis Services / Tabular Editor
deployment. The project path may be the project folder, the `.dwproj` file, or a solution folder with one project.
The input is the project (source files), not a deployed database.

Useful switches of `convert` (all of them: `--help`):

| Switch | Effect |
|---|---|
| `--cube NAME` | which cube of the project (default: the first) |
| `--server`, `--database`, `--name` | SQL source and model name written into the output |
| `--time-shift positional` | navigate time by hierarchy order, as MD does, instead of `DATEADD`/`DATESYTD` |
| `--current-member grouping` | shorter DAX for `CurrentMember` that ignores slicers (an assignment in the script still follows a filter on one member) |
| `--role-playing copy` | one table per role of a dimension (Order Date, Ship Date) instead of one table with inactive relationships |
| `--no-mdx-patterns` | deterministic subset only, everything else stays a placeholder (a measure that reads one is `blocked`) |

## Examples

[examples/adventure-works](examples/adventure-works/README.md) holds the committed output of the Adventure Works
Enterprise conversion (TMDL, report, validation against the original cube) with a few MDX → DAX pairs side by side,
so you can judge the result without running anything.

## Reading the report

| Class | Meaning |
|---|---|
| **A** | deterministic, equal to MD by construction |
| **B** | pattern plus judgment: generated, verify with numbers |
| **C** | no Tabular equivalent: manual redesign, the reason is in the report |

| Status | Meaning |
|---|---|
| `converted`, `pattern` | generated |
| `review` | generated, but semantics may differ; the note says where |
| `placeholder` | the object exists with a `BLANK()` body, the original MDX is in the report |
| `manual` | not generated, needs a human |
| `blocked` | depends on something that was refused |
| `info`, `superseded`, `dropped`, `skipped` | FYI / replaced / not carried over |

## What it does not do (yet)

- **Security roles are not equivalent.** Allowed/denied sets on one attribute are translated; VisualTotals, cell
  security, sets over several attributes and most dynamic security are not (one lookup of the user in a bridge is). **Review every role by hand before you
  deploy.** The report lists each role it could not reproduce.
- Currency conversion (many-to-many + MeasureExpression), discretization buckets, SCOPE allocations over member
  ranges, translations, writeback, actions. A drillthrough action becomes detail rows only for the shapes that were compared
  with the cube, otherwise the report holds a proposal.
- KPI trends convert when they follow the usual template (empty previous period, then growth) and are a number in every
  branch. A trend that is lost has its own item in the report. A goal that asks for itself a year back converts only in the
  shape of the usual template, over a plain sum that the script does not assign.
- **Values the script assigns outside SCOPE** (`[Measures].[X] = 5`, `Descendants(...) = 5`) or to a range of measures
  (`SCOPE([Measures].[A]:[Measures].[C])`), and a `SCOPE` that names no measure and does not convert. A calculated measure such a statement may write becomes a `BLANK()`
  placeholder with the statement in its reason, and so does a KPI goal that depends on it. A target that names no
  measure counts as every measure; `[Measures].Members` as the stored ones, so a formula that reads them stays, marked
  `review`. Stored measures keep their aggregation, marked `review` with the statement in the report. When the statement stays on
  a member nothing rolls up from (a version, a scenario), the calculated measures keep their formula too, marked `review`.
- Generated DAX favours MDX fidelity over readability: a translated `CurrentMember` becomes a ladder of level
  conditions. `--current-member grouping` gives shorter DAX that ignores slicers; an assignment in the script still follows a filter on one member.
- Ragged hierarchies (`HideMemberIf`) become hidden level columns with `hideMembers: hideBlankMembers`, unless the
  MDX script or a KPI navigates that hierarchy. The property hides blank members on every level of the hierarchy,
  and the hierarchy slicer ignores it over a live connection to Analysis Services
  ([docs](https://learn.microsoft.com/power-bi/create-reports/power-bi-slicer-hierarchy-multiple-fields)), which
  matters most for `--target ssas`.

## Validation setup

Number-level validation runs both engines locally on Windows, without admin rights, from the binaries of an
installed SQL Server 2025 Analysis Services (`tools/start_as.ps1`; it expects the default instance folder
`MSAS17.MSSQLSERVER`, edit the path otherwise). The engine that ships with Power BI Desktop could not be started standalone
in testing (Windows, 2026-11), so the pipeline does not use it. Data comes from SQL Server or LocalDB; the pipeline defaults to a database
named `AdventureWorksDW2022` (`-SqlDb`, `-SqlServer`).

0. Restore the source data of the cube, for the samples
   [AdventureWorksDW2022](https://learn.microsoft.com/sql/samples/adventureworks-install-configure), into LocalDB or
   SQL Server. If PowerShell refuses to run the scripts of a downloaded copy, run
   `Set-ExecutionPolicy -Scope Process Bypass` in that window.
1. `pip install -r requirements.txt`
2. Download the TOM and ADOMD.NET client libraries (not redistributed here), from the repository root, in
   PowerShell:

```powershell
New-Item -ItemType Directory -Force tools/lib | Out-Null; foreach ($id in 'microsoft.analysisservices.netcore.retail.amd64','microsoft.analysisservices.adomdclient.netcore.retail.amd64') { Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/$id/19.84.1/$id.19.84.1.nupkg" -OutFile "tools/lib/$id.zip"; Expand-Archive "tools/lib/$id.zip" "tools/lib/$id" -Force }
```

3. Run the whole pipeline (convert, data checks, deploy and process both models, compare):

```powershell
sqllocaldb start MSSQLLocalDB
New-Item -ItemType Directory -Force out | Out-Null
.\tools\start_as.ps1 > out\tab.txt                         # Tabular engine; redirect, do not pipe
.\tools\start_as.ps1 -Mode multidimensional > out\md.txt   # Multidimensional engine
.\tools\run_pipeline.ps1 -Project samples\adventure-works-multidimensional-model-project\Enterprise -Name aw-ee
```

The engines keep their databases in `data\`, and many old ones make every connection slow. To work on an empty folder, set
`$env:MD2TAB_DATA_ROOT = '<folder>'` before step 3: `start_as.ps1` and all the tools use it. (`start_as.ps1 -DataRoot` alone
moves only the engine; the other tools still need the variable.)

The engines keep running after the pipeline: stop the two `msmdsrv.exe` processes you started (by their process ID, not every instance) and run
`sqllocaldb stop MSSQLLocalDB` when you are done. The pipeline ends with an error when the comparison has a `fail`,
a query error, or no passing comparison; `validation-report.md` is written in `out\<name>` either way.

`md2tab/check_sql.py` runs data checks (partition queries, sort columns, attribute relationships, hierarchy order)
and reads custom rollup formulas from the data. `md2tab/compare.py` writes `validation-report.md`: every converted
measure × every related attribute, MDX vs. DAX. `fail` = a conversion bug, `known-gap` = explained by a report item,
`unverified` = not checked, `grain` = MD members with composite keys merged by name in Tabular.

## Repository layout

| Path | Content |
|---|---|
| `md2tab/` | parser, TMDL and PBIP writers, MDX → DAX mapping (`mdx_map.py`, `mdx_scope.py`), data checks, comparison |
| `tools/` | local engines, deployment, validation scripts, synthetic SCOPE cube generator |
| `tests/` | `python -m pytest tests -q` (no server needed) |
| `docs/` | documentation, index in [docs/README.md](docs/README.md) |
| `examples/` | committed conversion output of the public Adventure Works cube |
| `skills/md-to-tabular/` | agent skill |
| `samples/` | Microsoft sample projects (MIT) and the synthetic `scope-demo` cube |

## Feedback

Issues are welcome: a conversion bug, an MDX pattern that is not supported, a question (there is a template for
each). Please send a **small, anonymised MDX excerpt**, never a client cube or client data. Issues are read about
once a week (best effort). Most useful right now: Multidimensional patterns from your own cubes that the converter
refuses or gets wrong. Security issues: see [SECURITY.md](SECURITY.md).

## Authorship and AI

MD2Tabular is designed and maintained by Jiří Neoral. The code was written with
[Claude Code](https://www.anthropic.com/claude-code) (Anthropic) under his direction: he chose the approach,
reviewed the changes and decided what the converter must refuse instead of guessing. The results are backed by the
tests in `tests/` and by number-level comparisons against both Analysis Services engines
([docs/validation-summary.md](docs/validation-summary.md)), not by trust in generated code.

## License

MIT, see [LICENSE](LICENSE). Sample projects keep their own licenses and attributions, see [NOTICE](NOTICE).
