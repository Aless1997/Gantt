# Avvio dell'applicazione (uso quotidiano): un solo processo locale su http://127.0.0.1:8765
# Il frontend compilato (frontend\dist) è servito dal backend. Funziona senza Internet.
# - Se l'applicazione è già avviata apre solo il browser.
# - Il browser si apre quando il server è pronto (non prima).
param(
  [string]$DataDir = "",
  [int]$Port = 8765,
  [switch]$NoBrowser,
  [switch]$Rebuild
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$url = "http://127.0.0.1:$Port"

function Test-PlannerRunning {
  try {
    $r = Invoke-RestMethod -Uri "$url/api/health" -TimeoutSec 2
    return $r.status -eq "ok"
  } catch {
    return $false
  }
}

if (Test-PlannerRunning) {
  Write-Host "Planner è già in esecuzione su $url"
  if (-not $NoBrowser) { Start-Process $url }
  exit 0
}

if (-not (Test-Path "$root\backend\.venv\Scripts\python.exe")) {
  Write-Host "Installazione non trovata: eseguire prima .\scripts\setup.ps1" -ForegroundColor Red
  exit 1
}

if ($DataDir) {
  if (-not [System.IO.Path]::IsPathRooted($DataDir)) { $DataDir = Join-Path $root $DataDir }
  $env:PLANNER_DATA_DIR = $DataDir
}
$env:PLANNER_PORT = "$Port"
if ($Rebuild -or -not (Test-Path "$root\frontend\dist\index.html")) {
  Push-Location "$root\frontend"; npm run build; Pop-Location
}

if (-not $NoBrowser) {
  # Apre il browser appena il server risponde (al massimo 60 secondi di attesa)
  Start-Job -ArgumentList $url -ScriptBlock {
    param($u)
    for ($i = 0; $i -lt 120; $i++) {
      try {
        Invoke-RestMethod -Uri "$u/api/health" -TimeoutSec 2 | Out-Null
        Start-Process $u
        return
      } catch {
        Start-Sleep -Milliseconds 500
      }
    }
  } | Out-Null
}

Write-Host "Avvio di Planner su $url - per chiudere l'applicazione premere Ctrl+C o chiudere questa finestra."
Push-Location "$root\backend"
try {
  .\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
  Pop-Location
  Get-Job | Remove-Job -Force -ErrorAction SilentlyContinue
}
