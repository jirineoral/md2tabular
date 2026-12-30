# Synthetic SCOPE demo end to end: SQL data + MD project, deploy MD, convert (twice: check_sql reads data-driven
# inputs in between), deploy Tabular, compare MD vs DAX cell by cell -> docs/validation-scope-demo.md.
# Needs: LocalDB, both private AS engines (tools/start_as.ps1, tools/start_as.ps1 -Mode multidimensional).
param([string]$SqlServer = '(localdb)\MSSQLLocalDB', [string]$SqlDb = 'MD2TabScopeDemo', [switch]$SkipSql)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$dataRoot = if ($env:MD2TAB_DATA_ROOT) { $env:MD2TAB_DATA_ROOT } else { Join-Path $root 'data' }   # as in start_as.ps1
$tabPort = Get-Content (Join-Path $dataRoot 'as\port.txt')
$mdPort = Get-Content (Join-Path $dataRoot 'as-md\port.txt')
$proj = Join-Path $root 'samples\scope-demo\RetailPlanning'
$out = Join-Path $root 'out\scope-demo'
function Run($label, [scriptblock]$block) {
    Write-Output "== $label"; & $block
    if ($LASTEXITCODE) { throw "$label failed ($LASTEXITCODE)" }
}
if (-not $SkipSql) { Run 'sql + project' { python "$root\tools\synthetic\build_scope_demo.py" --sql --force --project --server $SqlServer --database $SqlDb } }
else { Run 'project' { python "$root\tools\synthetic\build_scope_demo.py" --project --server $SqlServer --database $SqlDb } }
Run 'deploy md' { python "$root\tools\deploy_md.py" $proj --as "localhost:$mdPort" --db-name scope-demo-md --sql-server $SqlServer --sql-db $SqlDb }
Run 'convert' { python "$root\md2tab\cli.py" convert $proj --out $out --database $SqlDb --name scope-demo-tabular }
Run 'sql checks' { python "$root\md2tab\check_sql.py" $out --server $SqlServer --database $SqlDb }
Run 'convert again' { python "$root\md2tab\cli.py" convert $proj --out $out --database $SqlDb --name scope-demo-tabular }
Run 'analyze' { python "$root\md2tab\cli.py" analyze $proj --out $out }
Copy-Item (Join-Path $out 'mdx-mapping.md') (Join-Path $root 'docs\analysis\scope-demo-mdx-mapping.md') -Force
Run 'deploy tabular' { python "$root\tools\deploy.py" "$out\tmdl" --as "localhost:$tabPort" --db-name scope-demo-tabular --sql-server $SqlServer --sql-db $SqlDb }
Run 'validate' { python "$root\tools\validate_scope.py" --md "localhost:$mdPort" --tab "localhost:$tabPort" }
