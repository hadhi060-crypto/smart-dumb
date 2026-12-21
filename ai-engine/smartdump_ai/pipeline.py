"""Wires M1 -> M2 -> M3 for one source. Every source type (recorded, simulation, later live) goes through this same code."""
from __future__ import annotations

import logging
import time
from collections import Counter
from pathlib import Path

import cv2

from smartdump_ai.acquisition.base import VideoSource
from smartdump_ai.event_intelligence.engine import EventEngine
from smartdump_ai.event_intelligence.thresholds import ThresholdConfig
from smartdump_ai.evidence.package import EvidenceCollector
from smartdump_ai.monitoring.run_record import ProcessingRunRecord
from smartdump_ai.perception.detector import YoloDetector
from smartdump_ai.scene_understanding.zones import Zone, ZoneMonitor
from smartdump_ai.tracking.tracker import ByteTrackTracker, Track

log = logging.getLogger("smartdump.pipeline")
COLORS = {"person": (0, 200, 255), "vehicle": (255, 160, 0), "waste": (0, 0, 255)}
BADGE = {"recorded_video": "RECORDED VIDEO", "simulation": "SIMULATION", "live_camera": "LIVE CAMERA"}


def annotate(image, tracks: list[Track], zones: list[Zone], meta, fps_text: str):
    out = image.copy()
    for z in zones:
        pts = [tuple(int(v) for v in p) for p in z.polygon]
        cv2.polylines(out, [__import__("numpy").array(pts, dtype="int32")], True, (0, 255, 0), 2)
        cv2.putText(out, z.name, (pts[0][0] + 4, pts[0][1] + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
    for t in tracks:
        x1, y1, x2, y2 = (int(v) for v in t.bbox)
        c = COLORS.get(t.group, (200, 200, 200))
        cv2.rectangle(out, (x1, y1), (x2, y2), c, 2)
        cv2.putText(out, f"#{t.track_id} {t.class_name} {t.last_score:.2f}", (x1, max(14, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1)
    cv2.rectangle(out, (0, 0), (out.shape[1], 24), (0, 0, 0), -1)
    cv2.putText(out, f"{BADGE[meta.source_type]} | {fps_text}", (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    return out


def _deliver(fin, sink, record, totals, on_event) -> None:
    cand = fin.candidate
    totals[f"events_{cand.event_type}"] += 1
    totals["events_evidence_incomplete"] += 0 if fin.complete else 1
    record.events.append({"event_type": cand.event_type, "started_at": cand.started_at.isoformat(), "score": cand.score,
                          "evidence_complete": fin.complete, "errors": fin.errors,
                          "reasoning": [r["rule"] for r in cand.reasoning]})
    if sink:
        sink.event(cand, fin.evidence, fin.complete)
    if on_event:
        on_event(fin)


def run_pipeline(source: VideoSource, detector: YoloDetector, zones: list[Zone], *, show: bool = False,
                 save_video: Path | None = None, max_frames: int | None = None, log_every: int = 30,
                 on_zone_event=None, sink=None, evidence_dir: Path | None = None, thresholds: ThresholdConfig | None = None,
                 pre_roll_s: float = 5.0, post_roll_s: float = 5.0, on_event=None) -> ProcessingRunRecord:
    meta = source.open()
    record = ProcessingRunRecord.new(meta, detector)
    if sink:
        sink.run_started(record, detector)
    effective_fps = meta.fps / max(getattr(source, "sample_every", 1), 1)
    tracker = ByteTrackTracker(frame_rate=effective_fps)
    zone_monitor = ZoneMonitor(zones)
    engine = EventEngine(zones, record.run_id, record.source_id, thresholds or ThresholdConfig.load())
    collector = EvidenceCollector(evidence_dir, effective_fps, pre_s=pre_roll_s, post_s=post_roll_s)
    writer = None
    totals: Counter = Counter()
    t_start = time.perf_counter()
    status = "completed"
    log.info("run %s source=%s (%s) device=%s weights_sha256=%s", record.run_id, meta.name, meta.source_type,
             detector.device, detector.weights_sha256[:12])
    try:
        for frame in source.frames():
            record.frames_read = frame.index + 1
            detections = detector.detect(frame.image)
            tracks = tracker.update(detections, frame.capture_ts, frame.image)
            for ev in zone_monitor.update(tracks, frame.capture_ts):
                totals[f"zone_{ev.kind}"] += 1
                log.info("zone %s: track #%d (%s) %s %s", ev.kind, ev.track_id, ev.group, ev.kind, ev.zone_name)
                if on_zone_event:
                    on_zone_event(ev)
            finished = collector.on_frame(frame.capture_ts, frame.image)
            for cand in engine.update(frame.capture_ts, tracker.tracks):
                collector.request(cand, frame.capture_ts)
                log.info("EVENT %s score=%.2f zone=%s (evidence pending)", cand.event_type, cand.score, cand.zone_id)
            for fin in finished:
                _deliver(fin, sink, record, totals, on_event)
            record.frames_processed += 1
            totals.update(f"detections_{d.group}" for d in detections)
            elapsed = time.perf_counter() - t_start
            pipe_fps = record.frames_processed / elapsed if elapsed > 0 else 0.0
            if record.frames_processed % log_every == 0:
                log.info("frame %d: pipeline %.1f FPS | inference %.1f FPS | %d detections, %d active tracks",
                         frame.index, pipe_fps, detector.inference_fps, len(detections), len(tracks))
            if show or save_video:
                img = annotate(frame.image, tracks, zones, meta, f"{pipe_fps:.1f} FPS on {detector.device}")
                if save_video:
                    if writer is None:
                        save_video.parent.mkdir(parents=True, exist_ok=True)
                        writer = cv2.VideoWriter(str(save_video), cv2.VideoWriter_fourcc(*"mp4v"),
                                                 effective_fps, (img.shape[1], img.shape[0]))
                    writer.write(img)
                if show:
                    cv2.imshow("SmartDump AI", img)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        status = "interrupted"
                        break
            if max_frames and record.frames_processed >= max_frames:
                break
    except KeyboardInterrupt:
        status = "interrupted"
    except Exception:
        status = "failed"
        raise
    finally:
        try:
            for fin in collector.flush():
                _deliver(fin, sink, record, totals, on_event)
        except Exception:                                             # never let evidence problems hide the real error
            log.exception("flushing pending evidence failed")
        source.close()
        if writer:
            writer.release()
        if show:
            cv2.destroyAllWindows()
        elapsed = time.perf_counter() - t_start
        record.pipeline_fps = round(record.frames_processed / elapsed, 2) if elapsed > 0 else None
        record.inference_fps = round(detector.inference_fps, 2)
        totals["unique_tracks"] = len(tracker.tracks)
        record.totals = dict(totals)
        record.finish(status)
        path = record.save()
        if sink:
            sink.run_finished(record)
        log.info("run %s %s: %d frames, pipeline %.1f FPS, inference %.1f FPS; metadata -> %s",
                 record.run_id, status, record.frames_processed, record.pipeline_fps or 0,
                 record.inference_fps or 0, path)
    return record
