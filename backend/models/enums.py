"""Enum value lists shared by models, services and schemas. [PROPOSED] - see ADR-192."""

SOURCE_TYPES = ("live_camera", "recorded_video", "simulation")  # INV-12
EVENT_TYPES = ("suspected_dumping", "unattended_waste", "accumulation", "removal_observed")
AI_EVENT_STATUS = ("pending_review", "accepted", "rejected", "needs_more_evidence")
REVIEW_DECISIONS = ("accepted", "rejected", "needs_more_evidence")
INCIDENT_STATUS = ("open", "in_progress", "cleanup_submitted", "resolved", "reopened", "closed_invalid")
CASE_STATUS = ("created", "assigned", "cleanup_submitted", "verified", "rejected_cleanup", "reassigned")
ASSIGNMENT_STATUS = ("active", "completed", "cancelled")
VERIFICATION_OUTCOMES = ("verified", "rejected")
REPORT_STATUS = ("received", "merged", "linked", "rejected")
RUN_STATUS = ("running", "completed", "failed", "interrupted")
EVIDENCE_KINDS = ("snapshot", "clip", "report_photo", "cleanup_photo")
ZONE_TYPES = ("monitoring", "exclusion", "dumping_hotspot")
HEALTH_STATUS = ("ok", "degraded", "down", "gap")
AUDIT_CLASSES = ("auth", "review", "incident", "operations", "evidence", "admin", "security", "system")
ROLE_NAMES = ("administrator", "ai_reviewer", "municipal_officer", "citizen", "ai_system_client")
