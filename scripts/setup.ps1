# Installazione iniziale (una tantum, richiede Internet solo per scaricare le dipendenze).
# Requisiti: Python 3.11+ e Node.js 20+.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root\backend"
if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements-dev.txt
Pop-Location
Push-Location "$root\frontend"
npm install
npm run build
Pop-Location
Push-Location "$root\backend"
.\.venv\Scripts\python -m app.cli migrate
Pop-Location
Write-Host "Installazione completata. Avviare con scripts\start.ps1"
