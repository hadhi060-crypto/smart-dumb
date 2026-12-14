"""Import every model so Base.metadata is complete (needed by Alembic and tests)."""
from .base import Base  # noqa: F401
from .governance import AuditLog, Notification, SystemHealth  # noqa: F401
from .identity import Permission, Role, RolePermission, User, UserRole, UserSession  # noqa: F401
from .incidents import (CitizenReport, Incident, IncidentEvent, IncidentHistory,  # noqa: F401
                        IncidentReport, ReportEvidence)
from .intelligence import (AiEvent, AiModel, AiObservation, EventEvidence, EventReview,  # noqa: F401
                           EvidenceAsset, ObjectTrack, ProcessingRun)
from .monitoring import Camera, Location, MonitoringZone, VideoSource  # noqa: F401
from .operations import (Assignment, CleanupEvidence, CleanupSubmission,  # noqa: F401
                         MunicipalCase, VerificationRecord)

SCHEMAS = ("identity", "monitoring", "intelligence", "incidents", "operations", "governance")
