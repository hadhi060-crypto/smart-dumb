# Evidence handling (Phase 5)

1. **Creation (AI):** per event, `snapshot.jpg` + `clip.mp4` (H.264, pre-roll 5 s + post-roll 5 s) under `EVIDENCE_DIR/YYYY/MM/DD/<event idempotency key>/`.
   SHA-256 and size are computed from the file *as written*. Any failure sets `evidence_complete=false` and lists only files that exist.
2. **Metadata (backend):** stored in `intelligence.evidence_assets` (path, sha256, bytes) when the event is ingested. A path reused with a different hash is rejected (409).
3. **Retrieval:** only `GET /api/v1/evidence/<id>` with `evidence.view` (ai_reviewer, municipal_officer). It resolves the path under the evidence root
   (rejects `..`, absolute paths, drive letters), re-hashes the file, compares with the stored hash, writes an `evidence.accessed` audit row, then streams
   (HTTP Range supported, one audit row per viewing). `Cache-Control: no-store`, `nosniff`.
4. **Integrity failure:** hash/size mismatch -> HTTP 409, bytes NOT served, `evidence.hash_mismatch` audit row (classification `security`).
5. **No static access:** the Flask app has no static folder; the evidence directory is outside the web root and is never mounted.
6. **Reconciliation:** `flask --app app reconcile-evidence [--json]` reports orphan files, orphan metadata, hash mismatches and invalid paths; exit code 1 on any problem.
