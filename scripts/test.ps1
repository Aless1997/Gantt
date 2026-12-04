# Esegue tutti i test automatici: backend (pytest), frontend (typecheck + vitest).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root\backend"
.\.venv\Scripts\python -m pytest -q
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Test backend falliti" }
Pop-Location
Push-Location "$root\frontend"
npx tsc -b
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Errori di tipo nel frontend" }
npm test
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Test frontend falliti" }
Pop-Location
Write-Host "Tutti i test superati."
