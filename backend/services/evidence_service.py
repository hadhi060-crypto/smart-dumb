"""Evidence access and reconciliation (INV-13, INV-14).

Files live in a restricted directory (EVIDENCE_DIR) that is NEVER served statically. The only way to read one is
GET /api/v1/evidence/<id>, which: checks RBAC, resolves the path safely under the evidence root, verifies SHA-256 + size
against the stored metadata, writes an audit row, and only then streams the bytes.
"""
import hashlib
import mimetypes
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from flask import current_app
from sqlalchemy import select
from sqlalchemy.orm import Session

from middleware.errors import ApiError
from models import EvidenceAsset
from services import audit

KIND_MIME = {"snapshot": "image/jpeg", "clip": "video/mp4"}


def evidence_root() -> Path:
    return Path(current_app.config["EVIDENCE_DIR"]).resolve()


def safe_path(root: Path, relative: str) -> Path:
    """Resolve `relative` under `root`; refuse anything that could escape it."""
    p = PurePosixPath(relative.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts or ":" in relative or relative.startswith(("/", "\\")):
        raise ApiError(409, "evidence_path_invalid", "Stored evidence path is not allowed")
    full = (root / Path(*p.parts)).resolve()
    if root != full and root not in full.parents:
        raise ApiError(409, "evidence_path_invalid", "Stored evidence path escapes the evidence directory")
    return full


def sha256_file(path: Path) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def mime_for(asset: EvidenceAsset) -> str:
    return KIND_MIME.get(asset.kind) or mimetypes.guess_type(asset.relative_path)[0] or "application/octet-stream"


def open_verified(s: Session, asset_id: uuid.UUID, actor_id: uuid.UUID, *, audit_access: bool = True) -> tuple[Path, str]:
    """Return (path, mime) only if the file exists and matches its stored hash. Every outcome is audited."""
    asset = s.get(EvidenceAsset, asset_id)
    if asset is None:
        raise ApiError(404, "not_found", "Evidence not found")
    root = evidence_root()
    try:
        path = safe_path(root, asset.relative_path)
    except ApiError:
        audit.record(s, action="evidence.path_rejected", classification="security", actor_id=actor_id,
                     entity_type="evidence_asset", entity_id=asset.id)
        s.commit()
        raise
    if not path.is_file():
        audit.record(s, action="evidence.file_missing", classification="evidence", actor_id=actor_id,
                     entity_type="evidence_asset", entity_id=asset.id)
        s.commit()
        raise ApiError(404, "evidence_file_missing", "The evidence file is missing from storage")
    sha, size = sha256_file(path)
    if sha != asset.sha256 or size != asset.size_bytes:
        audit.record(s, action="evidence.hash_mismatch", classification="security", actor_id=actor_id,
                     entity_type="evidence_asset", entity_id=asset.id,
                     details={"expected_sha256": asset.sha256, "actual_sha256": sha,
                              "expected_bytes": asset.size_bytes, "actual_bytes": size})
        s.commit()
        raise ApiError(409, "evidence_integrity_failure", "Evidence file does not match its recorded hash; it was NOT served")
    if audit_access:
        audit.record(s, action="evidence.accessed", classification="evidence", actor_id=actor_id,
                     entity_type="evidence_asset", entity_id=asset.id, details={"kind": asset.kind})
        s.commit()
    return path, mime_for(asset)


@dataclass
class Reconciliation:
    checked_metadata: int = 0
    checked_files: int = 0
    orphan_files: list[str] = field(default_factory=list)          # on disk, no metadata
    orphan_metadata: list[str] = field(default_factory=list)       # metadata, file missing
    mismatches: list[str] = field(default_factory=list)            # file present but hash/size differ
    invalid_paths: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.orphan_files or self.orphan_metadata or self.mismatches or self.invalid_paths)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "checked_metadata": self.checked_metadata, "checked_files": self.checked_files,
                "orphan_files": self.orphan_files, "orphan_metadata": self.orphan_metadata,
                "mismatches": self.mismatches, "invalid_paths": self.invalid_paths}


def reconcile(s: Session, root: Path, *, actor_label: str = "cli") -> Reconciliation:
    """Compare evidence files on disk with evidence metadata in the DB (INV-13)."""
    root = root.resolve()
    rep = Reconciliation()
    on_disk = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not p.name.endswith(".tmp.mp4")} \
        if root.exists() else set()
    rep.checked_files = len(on_disk)
    known: set[str] = set()
    for a in s.scalars(select(EvidenceAsset)):
        rep.checked_metadata += 1
        known.add(a.relative_path)
        try:
            path = safe_path(root, a.relative_path)
        except ApiError:
            rep.invalid_paths.append(a.relative_path)
            continue
        if not path.is_file():
            rep.orphan_metadata.append(a.relative_path)
            continue
        sha, size = sha256_file(path)
        if sha != a.sha256 or size != a.size_bytes:
            rep.mismatches.append(a.relative_path)
    rep.orphan_files = sorted(on_disk - known)
    audit.record(s, action="evidence.reconciled", classification="evidence", actor_label=actor_label,
                 details={k: (len(v) if isinstance(v, list) else v) for k, v in rep.as_dict().items()})
    s.commit()
    return rep
