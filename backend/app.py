"""Flask app factory. Run: flask --app app run --debug  (from backend/)."""
from flask import Flask
from flask_smorest import Api

import config as config_module
from api import register_blueprints
from database.session import init_db
from extensions import limiter
from middleware.errors import register_error_handlers
from middleware.request_id import init_request_id


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)      # nothing is ever served statically; evidence only via /api/v1/evidence
    app.config.update(config_module.default_config())
    if overrides:
        app.config.update(overrides)
    if not app.config["DATABASE_URL"]:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY is not set (see .env.example)")

    init_request_id(app)
    init_db(app)
    limiter.init_app(app)
    api = Api(app)
    register_blueprints(api)
    register_error_handlers(app)  # after Api(): ours must override smorest's handler

    import cli
    cli.register(app)
    return app
