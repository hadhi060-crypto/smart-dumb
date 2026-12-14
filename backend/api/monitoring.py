from flask import g
from flask_smorest import Blueprint
from sqlalchemy import func, select

from database.session import get_session
from middleware.errors import ApiError
from models import Location, MonitoringZone, VideoSource
from schemas.ingestion import (LocationCreateSchema, LocationSchema, SourceCreateSchema, SourceSchema, ZoneCreateSchema, ZoneSchema)
from security.rbac import require_permission
from services import audit

bp = Blueprint("monitoring", __name__, url_prefix="/api/v1/monitoring", description="Locations and video sources")


def _loc_rows(s, where=None):
    """Read lat/lon with PostGIS (ST_Y/ST_X) so no Shapely dependency is needed."""
    q = select(Location.id, Location.name, Location.description, func.ST_Y(Location.geom), func.ST_X(Location.geom)).order_by(Location.name)
    if where is not None:
        q = q.where(where)
    return [{"id": i, "name": n, "description": d, "latitude": la, "longitude": lo} for i, n, d, la, lo in s.execute(q)]


@bp.route("/locations")
@require_permission("monitoring.manage")
@bp.response(200, LocationSchema(many=True))
def list_locations():
    return _loc_rows(get_session())


@bp.route("/locations", methods=["POST"])
@require_permission("monitoring.manage")
@bp.arguments(LocationCreateSchema)
@bp.response(201, LocationSchema)
def create_location(d):
    s = get_session()
    row = Location(name=d["name"], description=d["description"],
                   geom=func.ST_SetSRID(func.ST_MakePoint(d["longitude"], d["latitude"]), 4326))
    s.add(row)
    s.flush()
    audit.record(s, action="monitoring.location_created", classification="admin", actor_id=g.user.id,
                 entity_type="location", entity_id=row.id)
    s.commit()
    return _loc_rows(s, Location.id == row.id)[0]


@bp.route("/sources")
@require_permission("monitoring.manage")
@bp.response(200, SourceSchema(many=True))
def list_sources():
    return list(get_session().scalars(select(VideoSource).order_by(VideoSource.name)))


@bp.route("/sources", methods=["POST"])
@require_permission("monitoring.manage")
@bp.arguments(SourceCreateSchema)
@bp.response(201, SourceSchema)
def create_source(d):
    """Register a video source. A client-supplied id lets the AI engine use a deterministic source id."""
    s = get_session()
    if d["uri_ref"] and "://" in d["uri_ref"] and "@" in d["uri_ref"]:
        raise ApiError(422, "credentials_in_uri", "uri_ref must not embed credentials; use an env-var name")
    if d["id"] and s.get(VideoSource, d["id"]):
        raise ApiError(409, "source_exists", "A source with this id already exists")
    row = VideoSource(name=d["name"], source_type=d["source_type"], uri_ref=d["uri_ref"],
                      **({"id": d["id"]} if d["id"] else {}))
    s.add(row)
    s.flush()
    audit.record(s, action="monitoring.source_created", classification="admin", actor_id=g.user.id,
                 entity_type="video_source", entity_id=row.id, details={"source_type": row.source_type})
    s.commit()
    return row


@bp.route("/zones")
@require_permission("monitoring.manage")
@bp.response(200, ZoneSchema(many=True))
def list_zones():
    return list(get_session().scalars(select(MonitoringZone).order_by(MonitoringZone.name)))


@bp.route("/zones", methods=["POST"])
@require_permission("monitoring.manage")
@bp.arguments(ZoneCreateSchema)
@bp.response(201, ZoneSchema)
def create_zone(d):
    """Register a monitoring zone. A client-supplied id lets the AI engine's zone config and the database agree."""
    s = get_session()
    if s.get(Location, d["location_id"]) is None:
        raise ApiError(422, "unknown_location", "location_id does not exist")
    if d["source_id"] and s.get(VideoSource, d["source_id"]) is None:
        raise ApiError(422, "unknown_source", "source_id does not exist")
    if d["id"] and s.get(MonitoringZone, d["id"]):
        raise ApiError(409, "zone_exists", "A zone with this id already exists")
    row = MonitoringZone(name=d["name"], location_id=d["location_id"], source_id=d["source_id"], zone_type=d["zone_type"],
                         image_polygon=d["image_polygon"], **({"id": d["id"]} if d["id"] else {}))
    s.add(row)
    s.flush()
    audit.record(s, action="monitoring.zone_created", classification="admin", actor_id=g.user.id,
                 entity_type="monitoring_zone", entity_id=row.id, details={"name": row.name})
    s.commit()
    return row
