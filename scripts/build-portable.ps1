# Crea la versione portabile: dist\Planner\Planner.exe + dist\Planner-portabile.zip
# Da eseguire sul PC di sviluppo (richiede l'installazione di sviluppo: scripts\setup.ps1).
# Il PC di destinazione non richiede Python, Node.js o altre installazioni (Windows 10/11 a 64 bit).
# I programmi esterni (npm, PyInstaller) scrivono messaggi informativi su stderr: in PowerShell 5.1
# con "Stop" diventerebbero errori. Si controlla invece il codice di uscita ($LASTEXITCODE).
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "1/4 Compilazione interfaccia..."
Push-Location "$root\frontend"
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Build del frontend non riuscita" }
Pop-Location

Write-Host "2/4 Creazione eseguibile (alcuni minuti)..."
New-Item -ItemType Directory -Force "$rootuild" | Out-Null
Push-Location "$root\backend"
.\.venv\Scripts\python -m pip install -q -r requirements-build.txt 2>&1 | Out-Null
.\.venv\Scripts\python -m PyInstaller planner.spec --noconfirm --clean --distpath "$root\dist" --workpath "$root\build\pyinstaller"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "PyInstaller non riuscito: vedere build\pyinstaller.log" }
Pop-Location

Write-Host "3/4 Verifica dell'eseguibile..."
$exe = "$root\dist\Planner\Planner.exe"
$check = Join-Path $env:TEMP ("planner-check-" + [guid]::NewGuid())
$p = Start-Process -FilePath $exe -ArgumentList "--no-browser", "--port", "8791", "--data-dir", $check -PassThru -WindowStyle Hidden
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  try { $h = Invoke-RestMethod "http://127.0.0.1:8791/api/health" -TimeoutSec 2; $ok = $true; break } catch { Start-Sleep -Milliseconds 500 }
}
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1
Remove-Item -Recurse -Force $check -ErrorAction SilentlyContinue
if (-not $ok) { throw "L'eseguibile non risponde: build non valida" }
Write-Host "   OK - schema $($h.db_revision)"

Write-Host "4/4 Archivio zip..."
Copy-Item "$root\scripts\LEGGIMI-portabile.txt" "$root\dist\Planner\LEGGIMI.txt" -Force
$zip = "$root\dist\Planner-portabile.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path "$root\dist\Planner" -DestinationPath $zip
Write-Host "Fatto: $zip"
