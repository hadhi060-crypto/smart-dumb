import marshmallow as ma


class ErrorBodySchema(ma.Schema):
    code = ma.fields.String()
    message = ma.fields.String()
    details = ma.fields.Raw(allow_none=True)


class ErrorEnvelopeSchema(ma.Schema):
    error = ma.fields.Nested(ErrorBodySchema)


class HealthSchema(ma.Schema):
    status = ma.fields.String()
    database = ma.fields.String()
    version = ma.fields.String()
