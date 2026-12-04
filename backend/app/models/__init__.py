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
from app.models.enums import SchoolLevel
from app.models.role import Role
from app.models.school_year import SchoolYear
from app.models.timetable import BaseTimetable, BaseTimetableEntry, ImportBatch
from app.models.user import User, UserRole, UserSession

__all__ = [
    "AuditLog",
    "BaseTimetable",
    "BaseTimetableEntry",
    "ClassPublicLink",
    "CurriculumPlan",
    "Department",
    "ImportBatch",
    "Period",
    "Role",
    "Room",
    "SchoolClass",
    "SchoolLevel",
    "SchoolYear",
    "Subject",
    "Teacher",
    "TeachingAssignment",
    "User",
    "UserRole",
    "UserSession",
]
