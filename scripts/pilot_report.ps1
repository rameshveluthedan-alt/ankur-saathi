<#
.SYNOPSIS
  One command for the pilot day report on the LIVE database (scripts\pilot_daily.py), from your own machine.

.DESCRIPTION
  It does by itself what docs/PILOT_DAILY.md used to ask for in three steps: finds the database's connection name, reads the database password from
  Secret Manager (it is never shown and never written to a file), starts the Cloud SQL Auth Proxy, runs the report, then stops the proxy and forgets the
  password. READ-ONLY: pilot_daily.py only selects; no AI is called.

  Needs once: the gcloud CLI signed in (gcloud auth login) to the project, and cloud-sql-proxy.exe (version 2): on the PATH, or C:\tools\cloud-sql-proxy.exe,
  or -ProxyPath. The proxy uses your gcloud sign-in (--gcloud-auth), so no separate "application-default" login is needed.

.EXAMPLE
  .\scripts\pilot_report.ps1                          # today, every real school
  .\scripts\pilot_report.ps1 -Date 2026-11-26         # another day
  .\scripts\pilot_report.ps1 -School PILOT-01         # one school
  .\scripts\pilot_report.ps1 -IncludeDemo             # also the demo and test accounts
  .\scripts\pilot_report.ps1 -OutFile C:\dev\report.txt   # also keep a copy (it holds employee codes: keep it private)
  .\scripts\pilot_report.ps1 -DryRun                  # show what it would do, contact nothing
#>
param(
  [string]$Date = "",
  [string]$School = "",
  [switch]$IncludeDemo,
  [string]$OutFile = "",
  [string]$Instance = "ankur-saathi-db",
  [string]$SecretName = "ankur-db-password",
  [string]$DbUser = "ankur",
  [string]$DbName = "ankur_saathi",
  [int]$Port = 5433,                 # not 5432, so it never clashes with a Postgres on this machine
  [string]$ProxyPath = "",
  [string]$Script = "pilot_daily.py",   # another READ-ONLY script from scripts\ to run through the same proxy (e.g. export_plans.py)
  [string[]]$ScriptArgs = @(),
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$proxy = $null
$password = $null

function Find-Proxy {
  if ($ProxyPath) { return $ProxyPath }
  $c = Get-Command cloud-sql-proxy -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  if (Test-Path "C:\tools\cloud-sql-proxy.exe") { return "C:\tools\cloud-sql-proxy.exe" }
  return $null
}

function Wait-ForPort([int]$p, [int]$seconds) {
  for ($i = 0; $i -lt ($seconds * 2); $i++) {
    try {
      $t = New-Object System.Net.Sockets.TcpClient
      $t.Connect("127.0.0.1", $p); $t.Close(); return $true
    } catch { Start-Sleep -Milliseconds 500 }
  }
  return $false
}

# the arguments for the report
$reportArgs = @()
if ($Date)        { $reportArgs += @("--date", $Date) }
if ($School)      { $reportArgs += @("--school", $School) }
if ($IncludeDemo) { $reportArgs += "--include-demo" }
if ($Script -ne "pilot_daily.py") { $reportArgs = @($ScriptArgs) + $(if ($IncludeDemo) { @("--include-demo") } else { @() }) }

if ($DryRun) {
  Write-Host "DRY RUN: nothing is contacted."
  Write-Host ("  proxy:   " + $(if (Find-Proxy) { Find-Proxy } else { "NOT FOUND (put cloud-sql-proxy.exe on the PATH, in C:\tools, or use -ProxyPath)" }))
  Write-Host "  would:   look up instance '$Instance', read secret '$SecretName', start the proxy on 127.0.0.1:$Port, run:"
  Write-Host ("           python scripts\$Script " + ($reportArgs -join " "))
  Write-Host "           then stop the proxy and forget the password."
  return
}

$proxyExe = Find-Proxy
if (-not $proxyExe -or -not (Test-Path $proxyExe)) {
  throw "cloud-sql-proxy.exe was not found. Put it on the PATH, in C:\tools, or pass -ProxyPath (the version 2 download from Google's Cloud SQL Auth Proxy page)."
}

$project = (gcloud config get-value project 2>$null)
if (-not $project) { throw "No gcloud project is set. Run: gcloud auth login ; gcloud config set project <your project id>" }

$conn = (gcloud sql instances describe $Instance --format="value(connectionName)")
if (-not $conn) { throw "Could not find the database instance '$Instance' in project '$project'. Check gcloud auth list and the project." }
$password = (gcloud secrets versions access latest --secret=$SecretName)
if (-not $password) { throw "Could not read the secret '$SecretName'." }

Write-Host "Reading the LIVE database '$DbName' (project $project) through the Cloud SQL Auth Proxy on port $Port ..."
$proxyLog = Join-Path $env:TEMP ("proxy_" + [guid]::NewGuid().ToString("N") + ".log")
try {
  $proxy = Start-Process -FilePath $proxyExe -ArgumentList @($conn, "--port", "$Port", "--gcloud-auth") -PassThru -WindowStyle Hidden -RedirectStandardError $proxyLog
  if (-not (Wait-ForPort $Port 30)) {
    $why = if (Test-Path $proxyLog) { (Get-Content $proxyLog -Tail 5) -join "`n" } else { "" }
    throw "The proxy did not become ready within 30 seconds.`n$why"
  }

  # the live settings go in this process only (never to a file); DATABASE_URL too, so nothing falls back to a local backend\.env database
  $env:DB_HOST = "127.0.0.1"; $env:DB_PORT = "$Port"; $env:DB_USER = $DbUser; $env:DB_NAME = $DbName; $env:DB_PASSWORD = $password
  $env:DATABASE_URL = "postgresql://" + [uri]::EscapeDataString($DbUser) + ":" + [uri]::EscapeDataString($password) + "@127.0.0.1:$Port/$DbName"
  $env:ANTHROPIC_API_KEY = "dummy-never-used"      # nothing here can call the AI
  $env:PYTHONUTF8 = "1"
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8

  Push-Location $root
  try {
    if ($OutFile) { python "scripts\$Script" @reportArgs | Tee-Object -FilePath $OutFile }
    else          { python "scripts\$Script" @reportArgs }
    if ($LASTEXITCODE -ne 0) { throw "The report stopped with an error (exit code $LASTEXITCODE)." }
  } finally { Pop-Location }
}
finally {
  if ($proxy -and -not $proxy.HasExited) { Stop-Process -Id $proxy.Id -Force -ErrorAction SilentlyContinue }
  foreach ($v in "DB_HOST", "DB_PORT", "DB_USER", "DB_NAME", "DB_PASSWORD", "DATABASE_URL", "ANTHROPIC_API_KEY") { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
  $password = $null
  if (Test-Path $proxyLog) { Remove-Item $proxyLog -Force -ErrorAction SilentlyContinue }
}
