import marshmallow as ma
from marshmallow import fields as f


class LoginSchema(ma.Schema):
    email = f.Email(required=True)
    password = f.String(required=True, load_only=True)


class UserSchema(ma.Schema):
    id = f.UUID(dump_only=True)
    email = f.String()
    display_name = f.String()
    is_active = f.Boolean()
    roles = f.List(f.String(), dump_only=True)
    created_at = f.DateTime(dump_only=True)
    last_login_at = f.DateTime(dump_only=True, allow_none=True)


class MeSchema(ma.Schema):
    user = f.Nested(UserSchema)
    permissions = f.List(f.String())
    csrf_token = f.String()


class UserCreateSchema(ma.Schema):
    email = f.Email(required=True)
    password = f.String(required=True, load_only=True)
    display_name = f.String(required=True)
    roles = f.List(f.String(), required=True)


class RolesUpdateSchema(ma.Schema):
    roles = f.List(f.String(), required=True)


class ActiveUpdateSchema(ma.Schema):
    is_active = f.Boolean(required=True)


class RoleSchema(ma.Schema):
    name = f.String()
    description = f.String(allow_none=True)
