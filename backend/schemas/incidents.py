import marshmallow as ma
from marshmallow import fields as f, validate

from models.enums import INCIDENT_STATUS, REVIEW_DECISIONS


class ReviewInSchema(ma.Schema):
    decision = f.String(required=True, validate=validate.OneOf(REVIEW_DECISIONS))
    reason = f.String(required=True, validate=validate.Length(min=3, max=2000))


class ReviewOutSchema(ma.Schema):
    event_id = f.UUID()
    status = f.String()
    review_id = f.UUID()
    incident_id = f.UUID(allow_none=True)
    incident_created = f.Boolean(allow_none=True)


class IncidentQuerySchema(ma.Schema):
    status = f.String(load_default=None, validate=validate.OneOf(INCIDENT_STATUS))
    limit = f.Integer(load_default=50, validate=validate.Range(1, 200))
    offset = f.Integer(load_default=0, validate=validate.Range(min=0))


class IncidentStatusInSchema(ma.Schema):
    status = f.String(required=True, validate=validate.OneOf(INCIDENT_STATUS))
    reason = f.String(required=True, validate=validate.Length(min=3, max=2000))


class IncidentSchema(ma.Schema):
    """Internal (staff) view. Public views use schemas/public.py only (INV-10)."""
    id = f.UUID()
    title = f.String()
    status = f.String()
    priority = f.Integer()
    zone_id = f.UUID(allow_none=True)
    location_id = f.UUID(allow_none=True)
    lat = f.Float(allow_none=True)
    lon = f.Float(allow_none=True)
    first_event_at = f.DateTime(allow_none=True)
    last_event_at = f.DateTime(allow_none=True)
    source_types = f.List(f.String())
    has_test_data = f.Boolean()
    event_count = f.Integer()
    created_at = f.DateTime()


class IncidentDetailSchema(IncidentSchema):
    events = f.List(f.Dict())
    history = f.List(f.Dict())
    cases = f.List(f.Dict())
    reports = f.List(f.Dict())


class IncidentListSchema(ma.Schema):
    items = f.List(f.Nested(IncidentSchema))
    total = f.Integer()
    limit = f.Integer()
    offset = f.Integer()
