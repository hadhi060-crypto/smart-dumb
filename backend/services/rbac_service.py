"""Roles and permissions. The seed is idempotent. [PROPOSED] matrix, see ADR-192 / documentation/security."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Permission, Role, RolePermission

PERMISSIONS = {
    "users.manage": "Create users, change roles, activate/deactivate accounts",
    "audit.view": "Read the audit log",
    "monitoring.manage": "Manage locations, cameras, sources and zones",
    "health.view": "View system health and coverage gaps",
    "events.view": "View AI event candidates",
    "events.review": "Accept / reject / request more evidence for AI events",
    "evidence.view": "Retrieve evidence files (audited)",
    "incidents.view": "View incidents",
    "incidents.manage": "Create and update incidents",
    "cases.manage": "Create municipal cases",
    "cases.assign": "Assign cases",
    "cases.submit_cleanup": "Submit cleanup evidence",
    "cases.verify": "Independently verify cleanup",
    "reports.manage": "Handle citizen reports",
    "reports.submit": "Submit citizen reports while logged in",
    "ai.ingest": "AI client: ingest events, runs, evidence metadata",
    "ai.health": "AI client: post health heartbeats",
}

ROLES = {
    "administrator": ("Full account administration", ["users.manage", "audit.view", "monitoring.manage", "health.view"]),
    "ai_reviewer": ("Reviews AI event candidates", ["events.view", "events.review", "evidence.view", "incidents.view", "health.view"]),
    "municipal_officer": ("Runs incidents, cases and cleanup verification", [
        "incidents.view", "incidents.manage", "cases.manage", "cases.assign", "cases.submit_cleanup",
        "cases.verify", "evidence.view", "reports.manage", "health.view"]),
    "citizen": ("Registered citizen (anonymous reporting is the default)", ["reports.submit"]),
    "ai_system_client": ("Machine identity for the AI engine (INV-07: ingestion + health only)", ["ai.ingest", "ai.health"]),
}


def seed_rbac(session: Session) -> None:
    perms = {p.code: p for p in session.scalars(select(Permission))}
    for code, desc in PERMISSIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=desc)
            session.add(perms[code])
    roles = {r.name: r for r in session.scalars(select(Role))}
    for name, (desc, _) in ROLES.items():
        if name not in roles:
            roles[name] = Role(name=name, description=desc)
            session.add(roles[name])
    session.flush()
    existing = {(rp.role_id, rp.permission_id) for rp in session.scalars(select(RolePermission))}
    for name, (_, codes) in ROLES.items():
        for code in codes:
            key = (roles[name].id, perms[code].id)
            if key not in existing:
                session.add(RolePermission(role_id=key[0], permission_id=key[1]))
    session.commit()
