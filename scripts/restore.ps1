# Ripristino da backup. CHIUDERE PRIMA L'APPLICAZIONE. Il database corrente viene salvato prima della sostituzione.
param([Parameter(Mandatory = $true)][string]$File)
$root = Split-Path -Parent $PSScriptRoot
Push-Location "$root\backend"
.\.venv\Scripts\python -m app.cli restore $File
Pop-Location
