"""M5 Evidence extraction: for every event, a snapshot + a short H.264 clip (pre-roll + post-roll), each with SHA-256.

Honesty rule: `evidence_complete` is True ONLY if both files were written, re-read and hashed. Any failure leaves
evidence_complete=False and lists only the files that really exist. We never claim a package we do not have.
"""
from __future__ import annotations

import datetime
import hashlib
import logging
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.evidence.ring_buffer import FrameRing

log = logging.getLogger("smartdump.evidence")


def iso(ts: datetime.datetime) -> str:
    return ts.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes_of_file(path: Path) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def encode_h264(jpegs: list[bytes], fps: float, out: Path) -> None:
    """Pipe decoded frames into ffmpeg (libx264, yuv420p, faststart) so any browser can play the clip."""
    frames = [cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR) for b in jpegs]
    if not frames or frames[0] is None:
        raise ValueError("no frames to encode")
    h, w = frames[0].shape[:2]
    tmp = out.with_suffix(".tmp.mp4")
    cmd = [_ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps:.3f}",
           "-i", "-", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(tmp)]
    p = subprocess.run(cmd, input=b"".join(f.tobytes() for f in frames), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {p.stderr.decode(errors='replace')[:300]}")
    os.replace(tmp, out)


@dataclass
class Finalized:
    candidate: EventCandidate
    evidence: list[dict]
    complete: bool
    errors: list[str] = field(default_factory=list)


@dataclass
class _Pending:
    cand: EventCandidate
    snapshot_ts: datetime.datetime
    snapshot_jpeg: bytes
    frames: list[tuple[datetime.datetime, bytes]]
    deadline: datetime.datetime


class EvidenceCollector:
    def __init__(self, root: Path | None, fps: float, *, pre_s: float = 5.0, post_s: float = 5.0, jpeg_quality: int = 85):
        self.root, self.fps, self.pre_s, self.post_s = (Path(root) if root else None), fps, pre_s, post_s
        self.ring = FrameRing(pre_s, fps, jpeg_quality)
        self.pending: list[_Pending] = []

    def on_frame(self, ts: datetime.datetime, image: np.ndarray) -> list[Finalized]:
        jpeg = self.ring.push(ts, image)
        done: list[Finalized] = []
        still = []
        for p in self.pending:
            p.frames.append((ts, jpeg))
            (done if ts >= p.deadline else still).append(self._finalize(p) if ts >= p.deadline else p)
        self.pending = still
        return done

    def request(self, cand: EventCandidate, ts: datetime.datetime) -> None:
        """Call AFTER on_frame() for the same frame: the ring then already contains the event frame."""
        buf = self.ring.snapshot()
        self.pending.append(_Pending(cand, ts, buf[-1][1] if buf else b"", buf, ts + datetime.timedelta(seconds=self.post_s)))

    def flush(self) -> list[Finalized]:
        """End of stream: finalise what we have (a truncated post-roll is fine, a missing file is not)."""
        out = [self._finalize(p) for p in self.pending]
        self.pending = []
        return out

    # ------------------------------------------------------------------
    def _finalize(self, p: _Pending) -> Finalized:
        errors: list[str] = []
        evidence: list[dict] = []
        if self.root is None:
            return Finalized(p.cand, [], False, ["evidence directory not configured"])
        rel_dir = Path(p.cand.started_at.astimezone(datetime.timezone.utc).strftime("%Y/%m/%d")) / p.cand.idempotency_key
        out_dir = self.root / rel_dir
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return Finalized(p.cand, [], False, [f"cannot create evidence directory: {e}"])
        # snapshot
        try:
            snap = out_dir / "snapshot.jpg"
            snap.write_bytes(p.snapshot_jpeg)
            evidence.append(self._meta("snapshot", rel_dir / "snapshot.jpg", snap, p.snapshot_ts))
        except Exception as e:                                         # noqa: BLE001 - any failure must degrade, not crash
            errors.append(f"snapshot: {e}")
        # clip
        try:
            clip = out_dir / "clip.mp4"
            encode_h264([j for _, j in p.frames], self.fps, clip)
            evidence.append(self._meta("clip", rel_dir / "clip.mp4", clip, p.frames[0][0]))
        except Exception as e:                                         # noqa: BLE001
            errors.append(f"clip: {e}")
        complete = not errors and len(evidence) == 2
        if errors:
            log.error("evidence incomplete for %s: %s", p.cand.idempotency_key, errors)
        return Finalized(p.cand, evidence, complete, errors)

    @staticmethod
    def _meta(kind: str, rel: Path, path: Path, captured_at: datetime.datetime) -> dict:
        sha, size = sha256_bytes_of_file(path)                         # hash what is actually on disk
        if size == 0:
            raise OSError("written file is empty")
        return {"kind": kind, "path": rel.as_posix(), "sha256": sha, "bytes": size, "captured_at": iso(captured_at)}
