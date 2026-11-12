# Windows PowerShell: run migrations of bank and identity as the owner role.
# Run inside the activated .venv, from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts/migrate.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:DB_MIGRATE_AS_OWNER = "1"
foreach ($svc in @("bank", "identity")) {
  Write-Host "== migrate $svc =="
  Push-Location "services/$svc"
  python manage.py migrate
  $code = $LASTEXITCODE
  Pop-Location
  if ($code -ne 0) { throw "migrate failed for $svc" }
}