"""Secure image uploads (cleanup photos and citizen report photos).

- type decided by MAGIC BYTES, never by file name or client Content-Type (JPEG/PNG only);
- size capped (10 MB per image, [PROPOSED] ADR-192);
- the image is decoded and RE-ENCODED, which drops EXIF/GPS and any trailing payload;
- stored under the restricted evidence dir with a RANDOM name; the original name is discarded;
- metadata (SHA-256, size) is computed from the stored bytes (INV-13).
"""
import datetime
import io
import uuid

from PIL import Image, UnidentifiedImageError

from middleware.errors import ApiError
from models import EvidenceAsset
from services.evidence_service import evidence_root, sha256_file

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
SIGNATURES = (("jpeg", b"\xff\xd8\xff", "image/jpeg", ".jpg"), ("png", b"\x89PNG\r\n\x1a\n", "image/png", ".png"))

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def store_image(s, data: bytes, *, kind: str, subdir: str) -> EvidenceAsset:
    if not data:
        raise ApiError(400, "upload_empty", "Empty file")
    if len(data) > MAX_IMAGE_BYTES:
        raise ApiError(413, "upload_too_large", f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    match = next((sig for sig in SIGNATURES if data.startswith(sig[1])), None)
    if match is None:
        raise ApiError(415, "upload_type_not_allowed", "Only JPEG or PNG images are accepted")
    fmt, _, mime, ext = match
    try:
        img = Image.open(io.BytesIO(data))
        if (img.format or "").lower() != fmt:
            raise ApiError(415, "upload_type_mismatch", "File content does not match its type")
        img.load()
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError, ValueError):
        raise ApiError(415, "upload_invalid_image", "File is not a valid image")
    out = io.BytesIO()
    if fmt == "jpeg" and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.save(out, format=fmt.upper(), **({"quality": 90} if fmt == "jpeg" else {}))   # no exif= -> metadata dropped
    name = f"{uuid.uuid4().hex}{ext}"
    rel = f"{subdir}/{name}"
    path = evidence_root() / subdir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out.getvalue())
    digest, size = sha256_file(path)
    asset = EvidenceAsset(kind=kind, relative_path=rel, sha256=digest, size_bytes=size, mime_type=mime,
                          captured_at=datetime.datetime.now(datetime.timezone.utc))
    s.add(asset)
    s.flush()
    return asset


def discard_files(assets) -> None:
    """Remove files written during a transaction that then failed (our own just-created files only)."""
    for a in assets:
        try:
            (evidence_root() / a.relative_path).unlink(missing_ok=True)
        except OSError:
            pass
