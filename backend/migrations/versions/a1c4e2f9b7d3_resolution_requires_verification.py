"""INV-05 at the database level: an incident may be `resolved` and a case `verified` only when a verification record
with outcome='verified' exists for it. A cleanup submission alone can never resolve anything.

Revision ID: a1c4e2f9b7d3
Revises: 637f09aff53e
"""
from alembic import op

revision = "a1c4e2f9b7d3"
down_revision = "637f09aff53e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION operations.has_verified_cleanup_for_case(p_case uuid) RETURNS boolean
    LANGUAGE sql STABLE AS $$
      SELECT EXISTS (
        SELECT 1 FROM operations.verification_records v
        JOIN operations.cleanup_submissions cs ON cs.id = v.submission_id
        WHERE cs.case_id = p_case AND v.outcome = 'verified')
    $$;
    """)
    op.execute("""
    CREATE FUNCTION incidents.enforce_resolved_needs_verification() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.status = 'resolved' AND NOT EXISTS (
          SELECT 1 FROM operations.municipal_cases mc
          WHERE mc.incident_id = NEW.id AND operations.has_verified_cleanup_for_case(mc.id)) THEN
        RAISE EXCEPTION 'INV-05: incident % cannot be resolved without a verified cleanup (verification record)', NEW.id
          USING ERRCODE = 'check_violation';
      END IF;
      RETURN NEW;
    END $$;
    """)
    op.execute("""
    CREATE TRIGGER trg_incident_resolved_needs_verification
      BEFORE INSERT OR UPDATE OF status ON incidents.incidents
      FOR EACH ROW EXECUTE FUNCTION incidents.enforce_resolved_needs_verification();
    """)
    op.execute("""
    CREATE FUNCTION operations.enforce_case_verified_needs_verification() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.status = 'verified' AND NOT operations.has_verified_cleanup_for_case(NEW.id) THEN
        RAISE EXCEPTION 'INV-05: case % cannot be verified without a verification record', NEW.id
          USING ERRCODE = 'check_violation';
      END IF;
      RETURN NEW;
    END $$;
    """)
    op.execute("""
    CREATE TRIGGER trg_case_verified_needs_verification
      BEFORE INSERT OR UPDATE OF status ON operations.municipal_cases
      FOR EACH ROW EXECUTE FUNCTION operations.enforce_case_verified_needs_verification();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_case_verified_needs_verification ON operations.municipal_cases")
    op.execute("DROP FUNCTION IF EXISTS operations.enforce_case_verified_needs_verification()")
    op.execute("DROP TRIGGER IF EXISTS trg_incident_resolved_needs_verification ON incidents.incidents")
    op.execute("DROP FUNCTION IF EXISTS incidents.enforce_resolved_needs_verification()")
    op.execute("DROP FUNCTION IF EXISTS operations.has_verified_cleanup_for_case(uuid)")
