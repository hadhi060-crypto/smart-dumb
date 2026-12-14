"""State-machine tests on SYNTHETIC tracks (no GPU, no model): deterministic positive and negative cases."""
import datetime
import json
import uuid

import pytest

from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.event_intelligence.engine import EventEngine
from smartdump_ai.event_intelligence.thresholds import ThresholdConfig, Thresholds
from smartdump_ai.perception.detection import Detection
from smartdump_ai.scene_understanding.zones import Zone, ZoneMonitor
from smartdump_ai.tracking.tracker import Track
from ai_test_support import T0

ZONE = Zone("00000000-0000-4000-8000-0000000000a1", "yard", ((100, 100), (700, 100), (700, 500), (100, 500)))
RUN = str(uuid.UUID(int=7))
FPS = 10


def person(x, y=330):  return ("person", "person", (x, y - 130, x + 40, y))
def vehicle(x, y=400): return ("vehicle", "car", (x, y - 80, x + 160, y))
def waste(x=300, y=340, cls="bottle"): return ("waste", cls, (x, y - 40, x + 40, y))


class Sim:
    """Feeds scripted objects frame by frame through the real ZoneMonitor + EventEngine."""
    def __init__(self, thresholds: Thresholds | None = None):
        self.tracks: dict[int, Track] = {}
        self.monitor = ZoneMonitor([ZONE])
        cfg = ThresholdConfig(thresholds or Thresholds())
        self.engine = EventEngine([ZONE], RUN, "src", cfg)
        self.frame, self.events = 0, []

    @property
    def now(self):
        return T0 + datetime.timedelta(seconds=self.frame / FPS)

    def step(self, objs: dict[int, tuple]):
        ts, seen = self.now, []
        for tid, (group, cls, bbox) in objs.items():
            tr = self.tracks.setdefault(tid, Track(tid, group))
            tr.update(Detection(bbox, 0.9, cls, group), ts)
            seen.append(tr)
        for tid, tr in self.tracks.items():
            tr.active = tr in seen
        self.monitor.update(seen, ts)
        self.events += self.engine.update(ts, self.tracks)
        self.frame += 1

    def run(self, seconds, script):
        """script(t_seconds) -> dict of objects visible at that time."""
        for _ in range(int(seconds * FPS)):
            self.step(script(self.frame / FPS))
        return self

    def of(self, event_type):
        return [e for e in self.events if e.event_type == event_type]


def lerp(a, b, t0, t1, t):
    return a + (b - a) * max(0.0, min(1.0, (t - t0) / (t1 - t0)))


# ------------------------------------------------------------------ negatives the spec requires
def test_person_walks_past_waste_produces_no_event():
    sim = Sim()
    sim.run(40, lambda t: {1: person(lerp(50, 650, 0, 40, t)), 2: waste()} if t > 0 else {1: person(50), 2: waste()})
    assert sim.events == []                         # waste present from the start + person passing = nothing to report (<60s)


def test_person_walking_alone_through_empty_zone_produces_no_event():
    sim = Sim().run(30, lambda t: {1: person(lerp(50, 650, 0, 30, t))})
    assert sim.events == []


def test_person_standing_next_to_waste_that_appeared_is_not_dumping():
    def script(t):
        objs = {1: person(280)}
        if t >= 5: objs[2] = waste()
        return objs
    sim = Sim().run(60, script)                     # the person never leaves
    assert sim.of("suspected_dumping") == []


def test_waste_that_appears_with_nobody_around_is_not_attributed_to_anyone():
    sim = Sim().run(30, lambda t: {2: waste()} if t >= 5 else {})
    assert sim.of("suspected_dumping") == []


def test_waste_carried_along_with_a_person_is_not_dumped():
    def script(t):
        x = lerp(120, 600, 0, 20, t)
        return {1: person(x), 2: waste(x + 30)}     # the "waste" moves with the person the whole time
    sim = Sim().run(20, script)
    assert sim.events == []


def test_waste_present_from_the_start_is_pre_existing_not_dumped():
    def script(t):
        objs = {2: waste()}
        if 3 <= t < 12: objs[1] = person(280)       # person comes and goes near pre-existing waste
        return objs
    sim = Sim().run(30, script)
    assert sim.of("suspected_dumping") == []


# ------------------------------------------------------------------ suspected_dumping (positive)
def dumping_script(t):
    objs = {}
    if t < 14: objs[1] = person(250 if t < 8 else lerp(250, 760, 8, 14, t))  # arrives, waits, walks off the right edge of the zone
    if t >= 5: objs[2] = waste()
    return objs


def test_dumping_is_detected_when_waste_appears_settles_and_actor_leaves():
    sim = Sim().run(25, dumping_script)
    ev = sim.of("suspected_dumping")
    assert len(ev) == 1
    e = ev[0]
    assert isinstance(e, EventCandidate) and 0 <= e.score <= 1
    assert e.started_at == T0 + datetime.timedelta(seconds=5) and e.zone_id == ZONE.zone_id
    rules = [r["rule"] for r in e.reasoning]
    assert rules[:4] == ["waste_appeared_in_zone", "actor_present_at_appearance", "waste_settled", "actor_left_waste_behind"]
    assert len(e.track_refs) == 2


def test_dumping_event_is_emitted_exactly_once_and_key_is_deterministic():
    a = Sim().run(40, dumping_script).of("suspected_dumping")
    b = Sim().run(40, dumping_script).of("suspected_dumping")
    assert len(a) == len(b) == 1 and a[0].idempotency_key == b[0].idempotency_key


def test_vehicle_can_be_the_actor():
    def script(t):
        objs = {}
        if t < 14: objs[1] = vehicle(220 if t < 8 else lerp(220, 900, 8, 14, t))
        if t >= 5: objs[2] = waste(300, 380)
        return objs
    assert len(Sim().run(25, script).of("suspected_dumping")) == 1


def test_id_switch_of_preexisting_waste_does_not_look_like_new_dumping():
    def script(t):
        objs = {1: person(150) if t < 4 else person(lerp(150, 700, 4, 14, t))}
        objs[2 if t < 8 else 3] = waste()           # same object, tracker changes its id at t=8 after a 1s gap
        if 7 <= t < 8: objs.pop(2, None); objs.pop(3, None)
        return objs
    assert Sim().run(25, script).of("suspected_dumping") == []


# ------------------------------------------------------------------ unattended_waste
def test_unattended_waste_after_threshold_emits_once():
    sim = Sim().run(130, lambda t: {2: waste()})
    ev = sim.of("unattended_waste")
    assert len(ev) == 1 and ev[0].started_at == T0
    assert [r["rule"] for r in ev[0].reasoning][:2] == ["waste_in_zone_and_settled", "no_actor_nearby"]


def test_no_unattended_event_before_the_threshold():
    assert Sim().run(50, lambda t: {2: waste()}).of("unattended_waste") == []


def test_waste_with_an_actor_nearby_is_not_unattended():
    sim = Sim().run(130, lambda t: {2: waste(), 1: person(280)})
    assert sim.of("unattended_waste") == []


def test_threshold_override_changes_behaviour():
    sim = Sim(Thresholds(unattended_after_s=10, no_actor_within_s=5)).run(30, lambda t: {2: waste()})
    assert len(sim.of("unattended_waste")) == 1


# ------------------------------------------------------------------ accumulation
def three(t):  return {i: waste(150 + 120 * i) for i in (1, 2, 3)}


def test_accumulation_when_enough_settled_items_persist():
    sim = Sim().run(30, three)
    ev = sim.of("accumulation")
    assert len(ev) == 1 and len(ev[0].track_refs) == 3
    assert "items_not_volume" in [r["rule"] for r in ev[0].reasoning]     # never claims a physical volume


def test_two_items_are_not_accumulation():
    assert Sim().run(40, lambda t: {i: waste(150 + 120 * i) for i in (1, 2)}).of("accumulation") == []


def test_accumulation_rearms_after_the_zone_clears():
    def script(t):
        return three(t) if (t < 25 or 50 <= t < 80) else {}
    assert len(Sim().run(90, script).of("accumulation")) == 2


# ------------------------------------------------------------------ removal_observed
def removal_script(t):
    objs = {}
    if t < 20: objs[2] = waste()
    if t < 12: objs[1] = person(150)
    if 12 <= t < 30: objs[1] = person(lerp(150, 290, 12, 18, t) if t < 20 else lerp(290, 700, 20, 30, t))   # walks up, takes it, leaves
    return objs


def test_removal_observed_when_actor_adjacent_and_object_does_not_return():
    sim = Sim().run(45, removal_script)
    ev = sim.of("removal_observed")
    assert len(ev) == 1 and "actor_adjacent_at_loss" in [r["rule"] for r in ev[0].reasoning]


def test_object_vanishing_with_nobody_near_is_not_a_removal():
    assert Sim().run(45, lambda t: {2: waste()} if t < 20 else {}).of("removal_observed") == []


def test_object_that_reappears_under_a_new_id_is_not_a_removal():
    def script(t):
        objs = {1: person(290)} if t < 25 else {}
        if t < 20: objs[2] = waste()
        elif 21 <= t: objs[3] = waste()              # redetected at the same place
        return objs
    assert Sim().run(40, script).of("removal_observed") == []


# ------------------------------------------------------------------ configuration + invariants
def test_thresholds_load_rejects_unknown_keys(tmp_path):
    p = tmp_path / "t.json"; p.write_text(json.dumps({"default": {"persist_seconds": 3}}))
    with pytest.raises(ValueError):
        ThresholdConfig.load(p)


def test_thresholds_per_zone_and_source_override(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"default": {"persist_s": 3}, "overrides": [{"source_id": "s1", "zone_id": "z1", "persist_s": 9}]}))
    cfg = ThresholdConfig.load(p)
    assert cfg.for_zone("s1", "z1").persist_s == 9 and cfg.for_zone("s1", "z2").persist_s == 3 and cfg.for_zone("s2", "z1").persist_s == 3


def test_default_threshold_file_loads():
    ThresholdConfig.load()


def test_candidates_use_score_never_probability():
    assert "probability" not in EventCandidate.__dataclass_fields__ and "score" in EventCandidate.__dataclass_fields__
