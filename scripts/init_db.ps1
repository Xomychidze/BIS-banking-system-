# Windows PowerShell: create databases and roles for bank and identity. Safe to re-run.
# Uses local psql (PATH or C:\Program Files\PostgreSQL\*\bin); falls back to psql inside the docker container "db".
# Run from the project folder (where .env is):
#   powershell -ExecutionPolicy Bypass -File scripts/init_db.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$cfg = @{}
if (Test-Path .env) {
  Get-Content .env | ForEach-Object {
    if ($_ -match '^\s*([^#=\s]+)\s*=\s*(.*)$') { $cfg[$matches[1]] = $matches[2].Trim("'`"") }
  }
}
function Cfg($k, $d = $null) {
  if ($cfg.ContainsKey($k) -and $cfg[$k] -ne "") { return $cfg[$k] }
  if ($d) { return $d }
  throw "Set $k in .env"
}

$su     = Cfg "PG_SUPERUSER" "postgres"
$suPw   = Cfg "PG_SUPERPASSWORD"
$dbHost = Cfg "DB_HOST" "localhost"
$dbPort = Cfg "DB_PORT" "5432"

$psql = (Get-Command psql -ErrorAction SilentlyContinue).Source
if (-not $psql) {
  $psql = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue |
          Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
}
$useDocker = -not $psql
if ($useDocker) { Write-Host "Local psql not found, using docker container db (Docker Desktop must be running)" }
else { Write-Host "psql: $psql" }

$sqlFile = (Resolve-Path scripts/init_db.sql).Path

foreach ($s in @(@("BANK", "bank"), @("IDENTITY", "identity"))) {
  $p = $s[0]; $n = $s[1]
  $db = Cfg "${p}_DB_NAME" $n
  $owner = Cfg "${p}_DB_OWNER_USER" "${n}_owner"
  $ownerPw = Cfg "${p}_DB_OWNER_PASSWORD"
  $app = Cfg "${p}_DB_USER" "${n}_app"
  $appPw = Cfg "${p}_DB_PASSWORD"
  $vars = @("-v", "db=$db", "-v", "owner=$owner", "-v", "owner_pw=$ownerPw", "-v", "app=$app", "-v", "app_pw=$appPw")

  if ($useDocker) {
    Get-Content $sqlFile -Raw | docker compose exec -T db psql -U $su -d postgres @vars
  } else {
    $env:PGPASSWORD = $suPw
    & $psql -U $su -h $dbHost -p $dbPort -d postgres -f $sqlFile @vars
  }
  if ($LASTEXITCODE -ne 0) { throw "init_db.sql failed for $db" }
  Write-Host "OK: $db (owner=$owner, app=$app)"
}