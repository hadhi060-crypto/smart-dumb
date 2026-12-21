import marshmallow as ma
from marshmallow import fields as f, validate


class AssignInSchema(ma.Schema):
    assignee_id = f.UUID(required=True)
    due_at = f.DateTime(load_default=None, allow_none=True)


class VerifyInSchema(ma.Schema):
    outcome = f.String(required=True, validate=validate.OneOf(("verified", "rejected")))
    notes = f.String(load_default=None, allow_none=True, validate=validate.Length(max=2000))


class CaseQuerySchema(ma.Schema):
    status = f.String(load_default=None)
    mine = f.Boolean(load_default=False)
    limit = f.Integer(load_default=50, validate=validate.Range(1, 200))
    offset = f.Integer(load_default=0, validate=validate.Range(min=0))


class CaseSchema(ma.Schema):
    id = f.UUID()
    incident_id = f.UUID()
    status = f.String()
    assigned_to = f.UUID(allow_none=True)
    assigned_to_name = f.String(allow_none=True)
    due_at = f.DateTime(allow_none=True)
    created_at = f.DateTime()


class CaseDetailSchema(CaseSchema):
    submissions = f.List(f.Dict())
    verifications = f.List(f.Dict())


class CaseListSchema(ma.Schema):
    items = f.List(f.Nested(CaseSchema))
    total = f.Integer()


class AssigneeSchema(ma.Schema):
    id = f.UUID()
    display_name = f.String()
