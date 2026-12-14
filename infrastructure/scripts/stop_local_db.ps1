$t = Join-Path $env:USERPROFILE "smartdump-tools"
& (Join-Path $t "pgsql\bin\pg_ctl.exe") -D (Join-Path $t "pgdata") stop -m fast
