"""Nạp mọi model để Base.metadata đầy đủ (Alembic và test dùng)."""

from app.models.audit_log import AuditLog
from app.models.catalog import (
    ClassPublicLink,
    CurriculumPlan,
    Department,
    Period,
    Room,
    SchoolClass,
    Subject,
    Teacher,
    TeachingAssignment,
)
from app.models.constraints import (
    Constraint,
    ConstraintSet,
    ConstraintType,
    SchoolEvent,
    TeacherAvailability,
)
from app.models.enums import SchoolLevel
from app.models.role import Role
from app.models.school_year import SchoolYear
from app.models.solver import SolverRun, SolverRunVariant
from app.models.timetable import BaseTimetable, BaseTimetableEntry, ImportBatch
from app.models.user import User, UserRole, UserSession
from app.models.weekly import (
    ExportProfile,
    SwapRequest,
    WeeklyTimetable,
    WeeklyTimetableEntry,
)
from app.models.workflow import Notification, TimetableComment, TimetableStatusHistory

__all__ = [
    "AuditLog",
    "BaseTimetable",
    "BaseTimetableEntry",
    "ClassPublicLink",
    "Constraint",
    "ConstraintSet",
    "ConstraintType",
    "CurriculumPlan",
    "Department",
    "ExportProfile",
    "ImportBatch",
    "Notification",
    "Period",
    "Role",
    "Room",
    "SchoolClass",
    "SchoolEvent",
    "SchoolLevel",
    "SchoolYear",
    "SolverRun",
    "SolverRunVariant",
    "Subject",
    "SwapRequest",
    "Teacher",
    "TeacherAvailability",
    "TeachingAssignment",
    "TimetableComment",
    "TimetableStatusHistory",
    "User",
    "UserRole",
    "UserSession",
    "WeeklyTimetable",
    "WeeklyTimetableEntry",
]
