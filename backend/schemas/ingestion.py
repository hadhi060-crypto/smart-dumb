import marshmallow as ma
from marshmallow import fields as f, validate

from models.enums import HEALTH_STATUS, RUN_STATUS, SOURCE_TYPES, ZONE_TYPES


class ModelRegisterSchema(ma.Schema):
    id = f.UUID(load_default=None)
    name = f.String(required=True)
    version = f.String(required=True)
    weights_sha256 = f.String(required=True, validate=validate.Regexp(r"^[0-9a-f]{64}$"))
    task = f.String(load_default="detection")


class ModelAckSchema(ma.Schema):
    id = f.UUID()
    created = f.Boolean()


class RunRegisterSchema(ma.Schema):
    id = f.UUID(required=True)
    source_id = f.UUID(required=True)
    model_id = f.UUID(required=True)
    source_type = f.String(required=True, validate=validate.OneOf(SOURCE_TYPES))
    started_at = f.AwareDateTime(required=True)
    config = f.Dict(load_default=None)


class RunFinishSchema(ma.Schema):
    status = f.String(required=True, validate=validate.OneOf([s for s in RUN_STATUS if s != "running"]))
    ended_at = f.AwareDateTime(required=True)
    avg_fps = f.Float(load_default=None)


class AckSchema(ma.Schema):
    id = f.UUID()
    created = f.Boolean()
    status = f.String()


class HealthPostSchema(ma.Schema):
    component = f.String(required=True)
    status = f.String(required=True, validate=validate.OneOf(HEALTH_STATUS))
    source_id = f.UUID(load_default=None)
    detail = f.String(load_default=None)
    period_start = f.AwareDateTime(load_default=None)
    period_end = f.AwareDateTime(load_default=None)


class EventQuerySchema(ma.Schema):
    status = f.String(load_default=None)
    source_type = f.String(load_default=None, validate=validate.OneOf(SOURCE_TYPES))
    limit = f.Integer(load_default=50, validate=validate.Range(1, 200))
    offset = f.Integer(load_default=0, validate=validate.Range(min=0))


class EvidenceMetaOutSchema(ma.Schema):
    id = f.UUID()
    kind = f.String()
    sha256 = f.String()
    size_bytes = f.Integer()
    captured_at = f.DateTime(allow_none=True)
    # NOTE: no file path / URL is exposed. Files are served only by the audited evidence endpoint (Phase 5).


class EventSummarySchema(ma.Schema):
    id = f.UUID()
    event_type = f.String()
    status = f.String()
    source_type = f.String()
    source_name = f.String()
    score = f.Float(metadata={"description": "Model score. NOT a calibrated probability."})
    started_at = f.DateTime()
    evidence_complete = f.Boolean()
    is_manual = f.Boolean()


class EventListSchema(ma.Schema):
    items = f.List(f.Nested(EventSummarySchema))
    total = f.Integer()
    limit = f.Integer()
    offset = f.Integer()


class EventDetailSchema(EventSummarySchema):
    ended_at = f.DateTime(allow_none=True)
    zone_id = f.UUID(allow_none=True)
    reasoning = f.List(f.Dict())
    track_refs = f.List(f.String(), allow_none=True)
    received_at = f.DateTime()
    schema_version = f.String()
    run = f.Dict()
    model = f.Dict()
    source = f.Dict()
    evidence = f.List(f.Nested(EvidenceMetaOutSchema))


class LocationCreateSchema(ma.Schema):
    name = f.String(required=True)
    description = f.String(load_default=None)
    latitude = f.Float(required=True, validate=validate.Range(-90, 90))
    longitude = f.Float(required=True, validate=validate.Range(-180, 180))


class LocationSchema(ma.Schema):
    id = f.UUID()
    name = f.String()
    description = f.String(allow_none=True)
    latitude = f.Float()
    longitude = f.Float()


class SourceCreateSchema(ma.Schema):
    id = f.UUID(load_default=None)
    name = f.String(required=True)
    source_type = f.String(required=True, validate=validate.OneOf(SOURCE_TYPES))
    uri_ref = f.String(load_default=None, metadata={"description": "File path or env-var NAME. Never a URL containing credentials."})


class SourceSchema(ma.Schema):
    id = f.UUID()
    name = f.String()
    source_type = f.String()
    uri_ref = f.String(allow_none=True)
    is_active = f.Boolean()


class ZoneCreateSchema(ma.Schema):
    id = f.UUID(load_default=None)
    location_id = f.UUID(required=True)
    source_id = f.UUID(load_default=None)
    name = f.String(required=True)
    zone_type = f.String(load_default="monitoring", validate=validate.OneOf(ZONE_TYPES))
    image_polygon = f.List(f.List(f.Float(), validate=validate.Length(equal=2)), required=True,
                           validate=validate.Length(min=3), metadata={"description": "Pixel-space polygon [[x,y],...] for the AI engine"})


class ZoneSchema(ma.Schema):
    id = f.UUID()
    location_id = f.UUID()
    source_id = f.UUID(allow_none=True)
    name = f.String()
    zone_type = f.String()
    image_polygon = f.List(f.List(f.Float()), allow_none=True)
