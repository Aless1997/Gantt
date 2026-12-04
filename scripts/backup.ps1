# Backup verificato del database (anche con l'app in esecuzione). Default: data\backups
param([string]$Dest = "")
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root\backend"
if ($Dest) { .\.venv\Scripts\python -m app.cli backup --dest $Dest } else { .\.venv\Scripts\python -m app.cli backup }
Pop-Location
