# Modalità sviluppo: backend con ricaricamento automatico (porta 8765) + Vite (porta 5173).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
# Percorso completo: funziona anche se «powershell» non è nel PATH
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
Start-Process $ps -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload"
Push-Location "$root\frontend"
npm run dev
Pop-Location
