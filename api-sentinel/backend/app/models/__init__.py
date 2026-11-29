"""Import all models so they register on ``Base.metadata`` (needed by Alembic)."""

from app.models.base import Base
from app.models.check_result import CheckResult
from app.models.endpoint import EndpointTag, MonitoredEndpoint
from app.models.incident import Incident
from app.models.notification_log import NotificationLog
from app.models.user import User

__all__ = [
    "Base",
    "CheckResult",
    "EndpointTag",
    "Incident",
    "MonitoredEndpoint",
    "NotificationLog",
    "User",
]
