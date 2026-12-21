# Local database (verified setup on this laptop)

No admin rights and no Docker, so PostgreSQL 18.1 (EDB binaries zip) + PostGIS 3.7.0 bundle run from
`%USERPROFILE%\smartdump-tools`, port **5433**, superuser `postgres` (dev password only, in the git-ignored `.env`).
Databases: `smartdump` (dev) and `smartdump_test` (pytest).

Gotchas found while setting it up:
- Server must start with `pgsql\bin` on PATH, or PostGIS cannot load its dependent DLLs.
- The PostGIS bundle omits `libbrotlidec`, `libnghttp2`. They were copied from the bundle's `postgisgui` folder and Git for Windows.
- The bundle overwrites PostgreSQL's `libcrypto/libssl`; the originals must be restored or `pgcrypto` fails.

Start/stop: `infrastructure/scripts/start_local_db.ps1`, `stop_local_db.ps1`.
The Docker Compose file (`infrastructure/compose/db.yml`) is provided for other machines but was NOT run here.
