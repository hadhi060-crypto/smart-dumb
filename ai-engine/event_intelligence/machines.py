"""M4 Event Intelligence: four explicit, testable state machines (one per event type).

Rules of the road (CLAUDE.md section 9):
  * A person near waste is NOT dumping. Dumping needs: waste APPEARS in the zone while an actor is there, the waste SETTLES
    (stationary), and the actor LEAVES it behind.
  * Image-space area is NOT physical volume: accumulation counts items, never claims a quantity.
  * Scores are heuristic rule scores in [0,1] (named `score`, never `probability`). Every event carries its reasoning steps.
  * Each machine emits at most once per object/episode (no event spam on every frame).
"""
from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass, field

from smartdump_ai.event_intelligence.thresholds import Thresholds
from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.event_intelligence.zone_state import (ACTORS, Presence, ZoneState, actor_distance, iou, secs)
from smartdump_ai.tracking.tracker import Track


def _ref(run_id: str, tid: int) -> str:
    return str(uuid.uuid5(uuid.UUID(run_id), f"track:{tid}"))


def _clip(x: float) -> float:
    return round(max(0.0, min(1.0, x)), 3)


@dataclass
class Ctx:
    ts: datetime.datetime
    tracks: dict[int, Track]
    state: ZoneState
    th: Thresholds
    run_id: str

    def key(self, *parts) -> str:
        return str(uuid.uuid5(uuid.UUID(self.run_id), ":".join(str(p) for p in ("evt", self.state.zone.zone_id, *parts))))

    def visible_actors(self) -> list[Track]:
        return [t for t in self.tracks.values() if t.group in ACTORS and t.last_seen_at == self.ts]


class DumpingMachine:
    """suspected_dumping: waste appears in the zone near an actor, settles, and the actor leaves it behind."""
    event_type = "suspected_dumping"

    def __init__(self):
        self.done: set[int] = set()          # emitted or dismissed waste track ids

    def update(self, c: Ctx) -> list[EventCandidate]:
        out = []
        th, st = c.th, c.state
        for w in st.waste():
            if w.track_id in self.done or not w.inside_now:
                continue
            if not (w.appeared and w.born_inside):
                continue                                   # pre-existing or carried in from outside: cannot have been dumped here
            dwell = secs(c.ts, w.first_in)
            if dwell < th.persist_s or not w.stationary:
                continue                                   # not settled yet (or still being carried/moved)
            actor = self._find_actor(c, w)
            if actor is None:
                self.done.add(w.track_id)                  # waste appeared with nobody near: not attributable (see unattended_waste)
                continue
            gone = actor.last_seen_at < c.ts - datetime.timedelta(seconds=1.0)
            a_dist_now = float("inf") if gone else actor_distance(actor, c.ts, w.bbox)
            left = gone or a_dist_now > th.proximity_px * 1.5
            if not left:
                if secs(c.ts, w.first_in) > th.persist_s + th.actor_leave_within_s:
                    self.done.add(w.track_id)              # actor stayed with the waste: a person near waste is not dumping
                continue
            self.done.add(w.track_id)
            d0 = actor_distance(actor, w.first_in, w.bbox)
            score = _clip(0.4 + 0.2 * (dwell >= 2 * th.persist_s) + 0.2 * (gone or a_dist_now > th.proximity_px * 2)
                          + 0.2 * (d0 <= th.proximity_px / 2))
            out.append(EventCandidate(
                event_type=self.event_type, started_at=w.first_in, ended_at=c.ts, score=score,
                zone_id=st.zone.zone_id, idempotency_key=c.key("dump", w.track_id),
                track_refs=[_ref(c.run_id, w.track_id), _ref(c.run_id, actor.track_id)],
                reasoning=[
                    {"rule": "waste_appeared_in_zone", "detail": f"{w.class_name} track #{w.track_id} first detected inside zone '{st.zone.name}' "
                                                               f"{secs(w.first_in, st.run_start):.1f}s into the run (not present at start, not carried in)"},
                    {"rule": "actor_present_at_appearance", "detail": f"{actor.group} track #{actor.track_id} was in the zone within "
                                                                      f"{th.link_tolerance_s}s of the appearance, {d0:.0f}px from the waste"},
                    {"rule": "waste_settled", "detail": f"waste stayed within {th.stationary_px:.0f}px for {dwell:.1f}s (>= {th.persist_s}s)"},
                    {"rule": "actor_left_waste_behind", "detail": f"{actor.group} track #{actor.track_id} left the zone or moved > {th.proximity_px * 1.5:.0f}px away"},
                    {"rule": "score_is_a_rule_score", "detail": f"score {score} is a heuristic rule score, not a probability"}]))
        return out

    @staticmethod
    def _find_actor(c: Ctx, w: Presence) -> Track | None:
        """The closest person/vehicle that was visible when the waste first appeared and within `proximity_px` of it."""
        tol = datetime.timedelta(seconds=c.th.link_tolerance_s)
        best, best_d = None, float("inf")
        for a in c.tracks.values():
            if a.group not in ACTORS or not a.ts_history:
                continue
            if a.first_seen_at > w.first_in + tol or a.last_seen_at < w.first_in - tol:
                continue                                   # actor was not around at the moment the waste appeared
            d = actor_distance(a, w.first_in, w.bbox)
            if d <= c.th.proximity_px and d < best_d:
                best, best_d = a, d
        return best


class UnattendedMachine:
    """unattended_waste: settled waste stays in the zone with no actor nearby for a long time."""
    event_type = "unattended_waste"

    def __init__(self):
        self.done: set[int] = set()
        self.last_actor_near: dict[int, datetime.datetime] = {}

    def update(self, c: Ctx) -> list[EventCandidate]:
        th, st, out = c.th, c.state, []
        actors = c.visible_actors()
        for w in st.waste():
            if w.track_id in self.done or not w.inside_now or not w.stationary:
                continue
            if any(actor_distance(a, c.ts, w.bbox) <= th.proximity_px for a in actors):
                self.last_actor_near[w.track_id] = c.ts
            dwell = secs(c.ts, w.first_in)
            since_actor = secs(c.ts, self.last_actor_near.get(w.track_id, w.first_in))
            if dwell >= th.unattended_after_s and since_actor >= th.no_actor_within_s:
                self.done.add(w.track_id)
                never = w.track_id not in self.last_actor_near
                score = _clip(0.5 + 0.3 * min(1.0, dwell / (3 * th.unattended_after_s)) + 0.2 * never)
                out.append(EventCandidate(
                    event_type=self.event_type, started_at=w.first_in, ended_at=c.ts, score=score,
                    zone_id=st.zone.zone_id, idempotency_key=c.key("unattended", w.track_id), track_refs=[_ref(c.run_id, w.track_id)],
                    reasoning=[
                        {"rule": "waste_in_zone_and_settled", "detail": f"{w.class_name} track #{w.track_id} stationary in zone '{st.zone.name}' for {dwell:.0f}s"},
                        {"rule": "no_actor_nearby", "detail": f"no person/vehicle within {th.proximity_px:.0f}px for {since_actor:.0f}s (needs {th.no_actor_within_s}s)"},
                        {"rule": "score_is_a_rule_score", "detail": f"score {score} is a heuristic rule score, not a probability"}]))
        return out


class AccumulationMachine:
    """accumulation: several settled waste items present in the zone together for a sustained period.
    Counts ITEMS only. Image-space size is not a physical volume, so no quantity is claimed."""
    event_type = "accumulation"

    def __init__(self):
        self.armed = True
        self.since: datetime.datetime | None = None
        self.below_since: datetime.datetime | None = None

    def update(self, c: Ctx) -> list[EventCandidate]:
        th, st = c.th, c.state
        stable = [w for w in st.waste() if w.inside_now and w.stationary and secs(c.ts, w.first_in) >= th.persist_s]
        n = len(stable)
        if n >= th.accumulation_min_items:
            self.below_since = None
            self.since = self.since or c.ts
            if self.armed and secs(c.ts, self.since) >= th.accumulation_hold_s:
                self.armed = False
                score = _clip(0.4 + min(0.4, 0.1 * (n - th.accumulation_min_items + 1)) + 0.2 * (secs(c.ts, self.since) >= 2 * th.accumulation_hold_s))
                return [EventCandidate(
                    event_type=self.event_type, started_at=self.since, ended_at=c.ts, score=score, zone_id=st.zone.zone_id,
                    idempotency_key=c.key("accum", self.since.isoformat()), track_refs=[_ref(c.run_id, w.track_id) for w in stable],
                    reasoning=[
                        {"rule": "multiple_settled_items", "detail": f"{n} separate settled waste items in zone '{st.zone.name}' (needs {th.accumulation_min_items})"},
                        {"rule": "sustained", "detail": f"condition held for {secs(c.ts, self.since):.0f}s (needs {th.accumulation_hold_s}s)"},
                        {"rule": "items_not_volume", "detail": "counts items only; image-space area is not physical volume"},
                        {"rule": "score_is_a_rule_score", "detail": f"score {score} is a heuristic rule score, not a probability"}])]
        else:
            self.since = None
            self.below_since = self.below_since or c.ts
            if not self.armed and secs(c.ts, self.below_since) >= th.accumulation_hold_s:
                self.armed = True                          # episode over; a new accumulation may fire later
        return []


class RemovalMachine:
    """removal_observed: a long-settled waste item disappears right after an actor was next to it, and does not reappear."""
    event_type = "removal_observed"

    def __init__(self):
        self.done: set[int] = set()

    def update(self, c: Ctx) -> list[EventCandidate]:
        th, st, out = c.th, c.state, []
        for w in st.waste():
            if w.track_id in self.done or w.visible_now or not w.was_stationary_last:
                continue
            if secs(w.last_in, w.first_in) < th.removal_min_persist_s:
                continue                                   # never settled long enough to be "an object that was there"
            gone_for = secs(c.ts, w.last_in)
            if gone_for < th.removal_lost_after_s:
                continue
            actor = self._actor_at_loss(c, w)
            if actor is None:
                self.done.add(w.track_id)                  # vanished with nobody near: detector loss/occlusion, not removal
                continue
            if gone_for < th.removal_confirm_s:
                continue                                   # wait: it may re-appear under a new track id
            self.done.add(w.track_id)
            if any(o.visible_now and o.track_id != w.track_id and iou(o.bbox, w.bbox) > 0.3 for o in st.waste()):
                continue                                   # same object re-detected in the same place
            score = _clip(0.5 + 0.2 * (secs(w.last_in, w.first_in) >= 3 * th.removal_min_persist_s) + 0.3 * (actor_distance(actor, w.last_in, w.bbox) <= th.proximity_px / 2))
            out.append(EventCandidate(
                event_type=self.event_type, started_at=w.last_in, ended_at=c.ts, score=score, zone_id=st.zone.zone_id,
                idempotency_key=c.key("removal", w.track_id), track_refs=[_ref(c.run_id, w.track_id), _ref(c.run_id, actor.track_id)],
                reasoning=[
                    {"rule": "waste_was_settled", "detail": f"{w.class_name} track #{w.track_id} stationary in zone '{st.zone.name}' for {secs(w.last_in, w.first_in):.0f}s"},
                    {"rule": "actor_adjacent_at_loss", "detail": f"{actor.group} track #{actor.track_id} within {th.proximity_px:.0f}px when it disappeared"},
                    {"rule": "not_redetected", "detail": f"not seen again for {gone_for:.0f}s (needs {th.removal_confirm_s}s) and no overlapping waste track"},
                    {"rule": "score_is_a_rule_score", "detail": f"score {score} is a heuristic rule score, not a probability"}]))
        return out

    @staticmethod
    def _actor_at_loss(c: Ctx, w: Presence) -> Track | None:
        """A person/vehicle that was within `proximity_px` of the waste around the moment it was last seen."""
        win = datetime.timedelta(seconds=c.th.removal_actor_within_s)
        for a in c.tracks.values():
            if a.group not in ACTORS or not a.ts_history:
                continue
            if a.first_seen_at > w.last_in + win or a.last_seen_at < w.last_in - win:
                continue
            if actor_distance(a, w.last_in, w.bbox) <= c.th.proximity_px:
                return a
        return None


MACHINES = (DumpingMachine, UnattendedMachine, AccumulationMachine, RemovalMachine)
