def register_blueprints(api) -> None:
    from . import ai_ingest, auth, cases, events, evidence, health, incidents, monitoring, public, reports, users
    for module in (health, auth, users, monitoring, ai_ingest, events, evidence, incidents, cases, public, reports):
        api.register_blueprint(module.bp)
