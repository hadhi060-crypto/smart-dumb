# Starts the portable PostgreSQL 18 + PostGIS 3.7 used on this laptop (no admin, no Docker).
# Binaries live in $env:USERPROFILE\smartdump-tools (see documentation/deployment/local-database.md).
$t = Join-Path $env:USERPROFILE "smartdump-tools"; $pg = Join-Path $t "pgsql\bin"
$env:PATH = "$pg;$env:PATH"   # PostGIS DLLs are loaded from bin; PATH is required
& "$pg\pg_isready.exe" -h localhost -p 5433 | Out-Null
if ($LASTEXITCODE -eq 0) { "already running on 5433"; exit 0 }
Start-Process "$pg\pg_ctl.exe" -ArgumentList "-D `"$t\pgdata`" -o `"-p 5433`" -l `"$t\pg.log`" start" -WindowStyle Hidden
Start-Sleep 6; & "$pg\pg_isready.exe" -h localhost -p 5433
