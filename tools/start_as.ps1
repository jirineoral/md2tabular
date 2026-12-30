# Start a private, user-mode Analysis Services (Tabular) engine for testing - no admin rights, no service.
# Uses the msmdsrv.exe binary of the local SQL Server 2025 AS install
# with its own config/data folders under data\as (tabular) or data\as-md. Connect with: Data Source=localhost:<Port>
# -DataRoot (or the environment variable MD2TAB_DATA_ROOT, which the other tools read too) puts both folders
# elsewhere: an empty one gives an engine without old databases, which make every AMO connection slow.
param(
    [int]$Port = 0,
    [ValidateSet('tabular', 'multidimensional')][string]$Mode = 'tabular',
    [string]$DataRoot = $env:MD2TAB_DATA_ROOT
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if (-not $DataRoot) { $DataRoot = Join-Path $root 'data' }
$DataRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DataRoot)   # absolute, may not exist yet
$asDir = Join-Path $DataRoot ($(if ($Mode -eq 'tabular') { 'as' } else { 'as-md' }))
$cfgDir = Join-Path $asDir 'config'
$dataDir = Join-Path $asDir 'data'
New-Item -ItemType Directory -Force $cfgDir, $dataDir | Out-Null

$exe = 'C:\Program Files\Microsoft SQL Server\MSAS17.MSSQLSERVER\OLAP\bin\msmdsrv.exe'

$ini = @"
<ConfigurationSettings>
  <DataDir>$dataDir</DataDir>
  <TempDir>$dataDir</TempDir>
  <LogDir>$dataDir</LogDir>
  <BackupDir>$dataDir</BackupDir>
  <AllowedBrowsingFolders>$dataDir</AllowedBrowsingFolders>
  <DeploymentMode>$(if ($Mode -eq 'tabular') { 2 } else { 0 })</DeploymentMode>
  <ServerMode>0</ServerMode>
  <Port>$Port</Port>
  <DisklessModeRequested>0</DisklessModeRequested>
  <RecoveryModelDefault>1</RecoveryModelDefault>
  <Language>1033</Language>
  <CollationName>Latin1_General_CI_AS</CollationName>
</ConfigurationSettings>
"@
Set-Content -Path (Join-Path $cfgDir 'msmdsrv.ini') -Value $ini -Encoding Unicode

# Port of the engine process. Get-NetTCPConnection sometimes returns nothing although the engine listens
# (false FAILED seen 2026-11-03), so fall back to netstat and finally to the engine's own log line
# "Started listening on TCPIP: Status = ListenToPortSuccess ... Port = N".
$logFile = Join-Path $dataDir 'msmdsrv.log'
function Get-EnginePort($procId, $logSkip) {
    $l = Get-NetTCPConnection -OwningProcess $procId -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($l) { return [int]$l.LocalPort }
    $row = netstat -ano -p tcp 2>$null | Where-Object { $_ -match "LISTENING\s+$procId\s*$" } | Select-Object -First 1
    if ($row -and $row -match ':(\d+)\s+\S+\s+LISTENING') { return [int]$Matches[1] }
    if (Test-Path $logFile) {
        $hit = Get-Content $logFile -ErrorAction SilentlyContinue | Select-Object -Skip $logSkip |
            Where-Object { $_ -match 'Status = ListenToPortSuccess.*Port = (\d+)' } | Select-Object -Last 1
        if ($hit -and $hit -match 'Port = (\d+)') { return [int]$Matches[1] }
    }
    return $null
}
$logSkip = if (Test-Path $logFile) { @(Get-Content $logFile -ErrorAction SilentlyContinue).Count } else { 0 }

$running = Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains("`"$cfgDir`"") }
if ($running) {
    $port = Get-EnginePort $running[0].ProcessId 0
    if (-not $port -and (Test-Path (Join-Path $asDir 'port.txt'))) { $port = Get-Content (Join-Path $asDir 'port.txt') }
    Write-Output "Already running pid $($running[0].ProcessId) on localhost:$port"; return
}

$p = Start-Process -FilePath $exe -ArgumentList @('-c', '-n', $(if ($Mode -eq 'tabular') { 'MD2TAB' } else { 'MD2TABMD' }), '-s', "`"$cfgDir`"") `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $asDir 'stdout.log') `
    -RedirectStandardError (Join-Path $asDir 'stderr.log')
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    $port = Get-EnginePort $p.Id $logSkip
    if ($port) {
        Set-Content -Path (Join-Path $asDir 'port.txt') -Value $port
        Write-Output "AS engine ($Mode) pid $($p.Id) listening on localhost:$port"
        return
    }
    if ($p.HasExited) { break }
}
Write-Output "FAILED to start (exited=$($p.HasExited) code=$($p.ExitCode))"
Get-Content (Join-Path $asDir 'stdout.log'), (Join-Path $asDir 'stderr.log') -ErrorAction SilentlyContinue | Select-Object -Last 20
