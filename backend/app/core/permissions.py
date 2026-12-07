"""Phân quyền theo vai trò. Mọi API kiểm tra quyền ở đây, không dựa vào việc ẩn nút ở giao diện.

Vai trò gán tay (bảng user_roles): admin, principal, vice_principal (gắn cấp TH/THCS).
Vai trò suy ra từ danh mục năm học hiện hành:
  - teacher: tài khoản gắn với một GV
  - dept_head: GV đó là tổ trưởng (teachers.is_department_head)
  - homeroom_teacher: GV đó là GVCN của ít nhất một lớp
"""

from dataclasses import dataclass, field
from enum import StrEnum

from app.models.catalog import Teacher
from app.models.enums import SchoolLevel
from app.models.school_year import SchoolYear
from app.models.user import User


class Role(StrEnum):
    ADMIN = "admin"
    PRINCIPAL = "principal"
    VICE_PRINCIPAL = "vice_principal"
    DEPT_HEAD = "dept_head"
    TEACHER = "teacher"
    HOMEROOM_TEACHER = "homeroom_teacher"


ROLE_LABELS = {
    Role.ADMIN: "Quản trị",
    Role.PRINCIPAL: "Hiệu trưởng",
    Role.VICE_PRINCIPAL: "Phó Hiệu trưởng",
    Role.DEPT_HEAD: "Tổ trưởng",
    Role.TEACHER: "Giáo viên",
    Role.HOMEROOM_TEACHER: "GV chủ nhiệm",
}

# Vai trò quản trị gán tay; các vai trò còn lại suy ra từ danh mục
ASSIGNABLE_ROLES = {Role.ADMIN, Role.PRINCIPAL, Role.VICE_PRINCIPAL}


class Perm(StrEnum):
    TIMETABLE_VIEW = "timetable.view"  # tra cứu TKB đã ban hành
    CATALOG_VIEW = "catalog.view"  # xem danh mục (không gồm số điện thoại)
    CONTACT_VIEW = "contact.view"  # xem số điện thoại GV
    CATALOG_WRITE = "catalog.write"  # sửa danh mục (kèm giới hạn theo cấp)
    IMPORT_RUN = "import.run"  # nhập Excel danh mục (kèm giới hạn theo cấp)
    TIMETABLE_IMPORT = "timetable.import"  # nhập TKB đang dùng (kèm giới hạn theo cấp)
    USERS_MANAGE = "users.manage"
    SCHOOL_YEARS_MANAGE = "school_years.manage"
    CLASS_LINKS_VIEW = "class_links.view"
    CLASS_LINKS_MANAGE = "class_links.manage"
    AUDIT_VIEW = "audit.view"
    # Duyệt lịch bận GV và xem lý do bận (lý do cá nhân chỉ PHT, HT xem)
    AVAILABILITY_REVIEW = "availability.review"
    EVENTS_MANAGE = "events.manage"  # sự kiện của trường
    CONSTRAINTS_VIEW = "constraints.view"  # xem bộ điều kiện xếp TKB
    CONSTRAINTS_WRITE = "constraints.write"  # tạo/sửa bộ điều kiện (PHT theo cấp)
    CONSTRAINTS_LOCKED = "constraints.locked"  # sửa điều kiện theo quy định Bộ (HT, Quản trị)
    CONSTRAINTS_PROPOSE = "constraints.propose"  # Tổ trưởng đề xuất điều kiện cho tổ
    TIMETABLE_SOLVE = "timetable.solve"  # chạy bộ xếp, xem phương án, sửa bản nháp (PHT theo cấp)
    TIMETABLE_REVIEW = "timetable.review"  # xem bản nháp được mời góp ý / chờ duyệt, góp ý
    TIMETABLE_APPROVE = "timetable.approve"  # duyệt và ban hành TKB gốc, trả lại (HT)
    WEEKLY_VIEW = "weekly.view"  # xem TKB tuần (cả bản nháp), in TKB toàn trường, xuất vnEdu
    WEEKLY_MANAGE = "weekly.manage"  # tạo, sửa, chốt TKB tuần; duyệt đề nghị đổi giờ (PHT theo cấp)
    SWAP_REQUEST = "swap.request"  # GV đề nghị đổi giờ cho một tuần
    EXPORT_MANAGE = "export.manage"  # sửa cấu hình xuất Excel cho vnEdu


# Quyền mọi tài khoản đăng nhập đều có
BASE_PERMS = {Perm.TIMETABLE_VIEW, Perm.CATALOG_VIEW}

# Lý do bận là thông tin cá nhân: Quản trị (nhân viên IT) không xem, không duyệt
PRIVATE_PERMS = {Perm.AVAILABILITY_REVIEW}
# Thẩm quyền của HT: Quản trị (nhân viên IT) không duyệt, không ban hành TKB
PRINCIPAL_ONLY_PERMS = {Perm.TIMETABLE_APPROVE}

ROLE_PERMS: dict[Role, set[Perm]] = {
    Role.ADMIN: set(Perm) - PRIVATE_PERMS - PRINCIPAL_ONLY_PERMS,
    Role.PRINCIPAL: {
        Perm.CONTACT_VIEW,
        Perm.AUDIT_VIEW,
        Perm.CLASS_LINKS_VIEW,
        Perm.AVAILABILITY_REVIEW,
        Perm.EVENTS_MANAGE,
        Perm.CONSTRAINTS_VIEW,
        Perm.CONSTRAINTS_WRITE,
        Perm.CONSTRAINTS_LOCKED,
        Perm.TIMETABLE_REVIEW,
        Perm.TIMETABLE_APPROVE,
        Perm.WEEKLY_VIEW,
        Perm.EXPORT_MANAGE,
    },
    Role.VICE_PRINCIPAL: {
        Perm.CONTACT_VIEW,
        Perm.CATALOG_WRITE,
        Perm.IMPORT_RUN,
        Perm.TIMETABLE_IMPORT,
        Perm.CLASS_LINKS_VIEW,
        Perm.AVAILABILITY_REVIEW,
        Perm.EVENTS_MANAGE,
        Perm.CONSTRAINTS_VIEW,
        Perm.CONSTRAINTS_WRITE,
        Perm.TIMETABLE_SOLVE,
        Perm.TIMETABLE_REVIEW,
        Perm.WEEKLY_VIEW,
        Perm.WEEKLY_MANAGE,
        Perm.EXPORT_MANAGE,
    },
    Role.DEPT_HEAD: {Perm.CONSTRAINTS_VIEW, Perm.CONSTRAINTS_PROPOSE, Perm.TIMETABLE_REVIEW},
    Role.TEACHER: {Perm.SWAP_REQUEST},
    Role.HOMEROOM_TEACHER: set(),
}

ALL_LEVELS = frozenset({SchoolLevel.PRIMARY.value, SchoolLevel.SECONDARY.value})


@dataclass
class Principal:
    """Người đang đăng nhập cùng vai trò, quyền đã tính sẵn."""

    user: User
    roles: set[Role]
    # Cấp PHT phụ trách; PHT không gắn cấp thì phụ trách cả hai
    vice_principal_levels: set[str] = field(default_factory=set)
    school_year: SchoolYear | None = None
    teacher: Teacher | None = None
    homeroom_class_ids: set[int] = field(default_factory=set)

    @property
    def permissions(self) -> set[Perm]:
        perms = set(BASE_PERMS)
        for role in self.roles:
            perms |= ROLE_PERMS[role]
        return perms

    def has(self, perm: Perm) -> bool:
        return perm in self.permissions

    @property
    def writable_levels(self) -> frozenset[str]:
        """Các cấp được sửa danh mục / nhập TKB."""
        if Role.ADMIN in self.roles:
            return ALL_LEVELS
        if Role.VICE_PRINCIPAL in self.roles:
            return frozenset(self.vice_principal_levels or ALL_LEVELS)
        return frozenset()

    def can_write_level(self, level: str | None) -> bool:
        """level=None: danh mục dùng chung hai cấp (GV, tổ, môn, phòng)."""
        if not self.has(Perm.CATALOG_WRITE):
            return False
        if level is None:
            return True
        return level in self.writable_levels

    @property
    def managed_levels(self) -> frozenset[str]:
        """Các cấp được quản lý lịch bận, bộ điều kiện: HT, Quản trị cả hai cấp; PHT cấp mình."""
        if self.roles & {Role.ADMIN, Role.PRINCIPAL}:
            return ALL_LEVELS
        if Role.VICE_PRINCIPAL in self.roles:
            return frozenset(self.vice_principal_levels or ALL_LEVELS)
        return frozenset()

    @property
    def sees_private_reasons(self) -> bool:
        """Lý do bận cá nhân chỉ PHT, HT xem được (CLAUDE.md); người khác thấy "bận"."""
        return bool(self.roles & {Role.PRINCIPAL, Role.VICE_PRINCIPAL})
