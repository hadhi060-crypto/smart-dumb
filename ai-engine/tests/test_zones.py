import json

from smartdump_ai.perception.detection import Detection
from smartdump_ai.scene_understanding.zones import Zone, ZoneMonitor, load_zones
from smartdump_ai.tracking.tracker import Track
from ai_test_support import ROOT, T0

SQUARE = Zone("z1", "square", ((100, 100), (200, 100), (200, 200), (100, 200)))


def track_at(x_center, y_bottom, tid=1, group="person"):
    t = Track(tid, group)
    t.update(Detection((x_center - 10, y_bottom - 40, x_center + 10, y_bottom), 0.9, "person", group), T0)
    return t


def test_point_in_polygon():
    assert SQUARE.contains((150, 150))
    assert SQUARE.contains((100, 150))        # boundary counts as inside
    assert not SQUARE.contains((50, 150))


def test_membership_uses_ground_contact_point_not_box_center():
    # box centre (150,150) is inside, but feet (bottom) at y=210 are outside
    t = track_at(150, 210)
    assert not SQUARE.contains(t.center_bottom)


def test_enter_and_exit_fire_once_on_transition():
    mon, t = ZoneMonitor([SQUARE]), track_at(50, 150)
    assert mon.update([t], T0) == []                       # outside: nothing
    t.update(Detection((140, 110, 160, 150), 0.9, "person", "person"), T0)
    ev = mon.update([t], T0)
    assert [(e.kind, e.zone_name) for e in ev] == [("enter", "square")]
    assert mon.update([t], T0) == []                       # still inside: no repeat
    t.update(Detection((40, 110, 60, 150), 0.9, "person", "person"), T0)
    assert [e.kind for e in mon.update([t], T0)] == ["exit"]


def test_sample_zone_file_loads():
    zones = load_zones(ROOT / "ai-engine/configuration/zones/sample_clip_zone.json")
    assert len(zones) == 2 and zones[0].polygon[0] == (0, 216)
