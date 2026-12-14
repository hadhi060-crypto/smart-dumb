from sqlalchemy import select

from support import PASSWORD
from database.session import new_session
from models import AuditLog, User


def test_create_admin_cli_seeds_rbac_and_audits(app):
    runner = app.test_cli_runner()
    r = runner.invoke(args=["create-admin", "--email", "root@x.org", "--password", PASSWORD])
    assert r.exit_code == 0, r.output
    with app.app_context(), new_session() as s:
        assert s.scalar(select(User).where(User.email == "root@x.org")) is not None
        assert s.scalar(select(AuditLog).where(AuditLog.action == "admin.user_created")) is not None
    # duplicate -> clean failure, not a stack trace
    r2 = runner.invoke(args=["create-admin", "--email", "root@x.org", "--password", PASSWORD])
    assert r2.exit_code != 0 and "already exists" in r2.output
