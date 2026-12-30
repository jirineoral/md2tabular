# End-to-end: convert MD project -> TMDL, SQL checks, deploy+process Tabular, deploy+process MD, compare MDX vs DAX.
param(
    [Parameter(Mandatory)][string]$Project,
    [Parameter(Mandatory)][string]$Name,
    [string]$SqlServer = '(localdb)\MSSQLLocalDB',
    [string]$SqlDb = 'AdventureWorksDW2022',
    [string]$Cube,   # cube name when the project has more than one (passed to convert and compare as --cube)
    [ValidateSet('merge', 'copy')][string]$RolePlaying = 'merge',   # copy: one table per cube dimension of a shared database dimension (convert and compare)
    [string]$MdDb,   # name of an already deployed MD database to compare with (default: <Name>-md; combine with -SkipMdDeploy)
    [switch]$SkipConvert,
    [switch]$SkipSqlChecks,
    [switch]$SkipMdDeploy,
    [switch]$SkipCompare
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$out = Join-Path $root "out\$Name"
$dataRoot = if ($env:MD2TAB_DATA_ROOT) { $env:MD2TAB_DATA_ROOT } else { Join-Path $root 'data' }   # as in start_as.ps1
$tabPort = Get-Content (Join-Path $dataRoot 'as\port.txt')
$mdPort = Get-Content (Join-Path $dataRoot 'as-md\port.txt')
$cubeArgs = if ($Cube) { @('--cube', $Cube) } else { @() }
$roleArgs = if ($RolePlaying -ne 'merge') { @('--role-playing', $RolePlaying) } else { @() }
$tabDb = "$Name-tabular"
$mdDb = if ($MdDb) { $MdDb } else { "$Name-md" }

function Step($label, [scriptblock]$block) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Write-Output "== $label"
    & $block
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { Write-Output "!! $label failed ($LASTEXITCODE)"; exit $LASTEXITCODE }
    Write-Output "   ($([int]$sw.Elapsed.TotalSeconds)s)"
}

if (-not $SkipConvert) { Step 'convert' { python "$root\md2tab\cli.py" convert $Project --out $out --database $SqlDb --name $tabDb @cubeArgs @roleArgs } }
if (-not $SkipSqlChecks) { Step 'sql checks' { python "$root\md2tab\check_sql.py" $out --server $SqlServer --database $SqlDb } }
# convert applies the custom rollup formulas and utility-dimension members that check_sql.py reads from the data;
# in a fresh output folder the first convert ran without them, so convert again when the checks found any
$checks = Join-Path $out 'sql-checks.json'
if (-not $SkipConvert -and -not $SkipSqlChecks -and (Test-Path $checks)) {
    $c = Get-Content $checks -Raw -Encoding utf8 | ConvertFrom-Json
    $rollups = ($c.custom_rollups | Measure-Object).Count   # Measure-Object counts $null as 0, @($null) as 1
    $utility = if ($c.utility_members) { ($c.utility_members.PSObject.Properties | Measure-Object).Count } else { 0 }
    if ($rollups -gt 0 -or $utility -gt 0) {
        Step 'convert (with sql-checks.json)' { python "$root\md2tab\cli.py" convert $Project --out $out --database $SqlDb --name $tabDb @cubeArgs @roleArgs }
    }
}
Step 'deploy tabular' { python "$root\tools\deploy.py" "$out\tmdl" --as "localhost:$tabPort" --db-name $tabDb --sql-server $SqlServer --sql-db $SqlDb }
if (-not $SkipMdDeploy) { Step 'deploy md' { python "$root\tools\deploy_md.py" $Project --as "localhost:$mdPort" --db-name $mdDb --sql-server $SqlServer --sql-db $SqlDb } }
if (-not $SkipCompare) { Step 'compare' { python "$root\md2tab\compare.py" $Project $out --md "localhost:$mdPort" --md-db $mdDb --tab "localhost:$tabPort" --tab-db $tabDb @cubeArgs @roleArgs } }
