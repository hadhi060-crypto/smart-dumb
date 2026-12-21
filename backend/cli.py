"""Flask CLI: seed roles/permissions and create the first administrator."""
import click
from flask import Flask

from database.session import new_session
from middleware.errors import ApiError
from services import evidence_service, rbac_service, user_service


def register(app: Flask) -> None:
    @app.cli.command("seed-rbac")
    def seed_rbac():
        """Create roles and permissions (idempotent)."""
        with new_session() as s:
            rbac_service.seed_rbac(s)
        click.echo("RBAC seeded")

    @app.cli.command("reconcile-evidence")
    @click.option("--json", "as_json", is_flag=True, help="print the report as JSON")
    def reconcile_evidence(as_json):
        """List orphaned evidence files, orphaned metadata and hash mismatches. Exit code 1 if anything is wrong."""
        import json
        from pathlib import Path
        from flask import current_app
        with new_session() as s:
            rep = evidence_service.reconcile(s, Path(current_app.config["EVIDENCE_DIR"]))
        if as_json:
            click.echo(json.dumps(rep.as_dict(), indent=2))
        else:
            click.echo(f"metadata rows: {rep.checked_metadata}, files on disk: {rep.checked_files}")
            for label, items in (("ORPHAN FILE (no metadata)", rep.orphan_files), ("ORPHAN METADATA (file missing)", rep.orphan_metadata),
                                 ("HASH/SIZE MISMATCH (tampered?)", rep.mismatches), ("INVALID PATH", rep.invalid_paths)):
                for i in items:
                    click.echo(f"{label}: {i}")
            click.echo("OK: evidence and metadata reconcile" if rep.ok else "PROBLEMS FOUND")
        raise SystemExit(0 if rep.ok else 1)

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", "display_name", default="Administrator")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin(email, display_name, password):
        """Create the first administrator (also seeds RBAC)."""
        with new_session() as s:
            rbac_service.seed_rbac(s)
            try:
                u = user_service.create_user(s, None, email, password, display_name, ["administrator"])
            except ApiError as e:
                raise click.ClickException(e.message)
        click.echo(f"Administrator created: {u.email}")
