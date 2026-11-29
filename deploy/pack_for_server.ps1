# Pregateste mutarea botului pe server. Ruleaza din folderul botului:
#   powershell -ExecutionPolicy Bypass -File deploy\pack_for_server.ps1            (prima mutare)
#   powershell -ExecutionPolicy Bypass -File deploy\pack_for_server.ps1 -CodeOnly  (doar cod nou, la actualizari)
#
# Pe Desktop apar:
#   musicbot.bundle       - codul botului (tot istoricul git), fara secrete
#   musicbot-secrets.zip  - .env, songs.db, spotify_token.json, cookies.txt (NU cu -CodeOnly)
# ATENTIE: musicbot-secrets.zip contine BOT_TOKEN etc. Nu-l trimite nimanui, sterge-l dupa mutare.
param([switch]$CodeOnly)
$ErrorActionPreference = "Stop"
$botDir = Split-Path -Parent $PSScriptRoot
Set-Location $botDir
$desktop = [Environment]::GetFolderPath("Desktop")

$bundle = Join-Path $desktop "musicbot.bundle"
git bundle create $bundle HEAD main
if ($LASTEXITCODE -ne 0) { throw "git bundle a esuat" }
Write-Host "Cod:      $bundle"
if ($CodeOnly) { return }

$out = Join-Path $desktop "musicbot-secrets.zip"
$tmp = Join-Path $env:TEMP ("musicbot-transfer-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    # Copie consistenta a bazei chiar daca botul ruleaza (API-ul de backup SQLite).
    if (Test-Path "songs.db") {
        & ".venv\Scripts\python.exe" -c "import sqlite3,sys; s=sqlite3.connect('songs.db'); d=sqlite3.connect(sys.argv[1]); s.backup(d); d.close(); s.close()" (Join-Path $tmp "songs.db")
        if ($LASTEXITCODE -ne 0) { throw "backup-ul songs.db a esuat" }
        Write-Host "songs.db            copiat"
    }
    foreach ($f in @(".env", "spotify_token.json", "cookies.txt")) {
        if (Test-Path $f) { Copy-Item $f $tmp; Write-Host ("{0,-19} copiat" -f $f) }
        else { Write-Host ("{0,-19} lipseste (sarit)" -f $f) }
    }
    if (Test-Path $out) { Remove-Item $out -Force }
    Compress-Archive -Path (Join-Path $tmp "*") -DestinationPath $out
    Write-Host "Secrete:  $out"
}
finally {
    Remove-Item $tmp -Recurse -Force
}
