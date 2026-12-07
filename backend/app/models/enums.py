"""Các giá trị cố định dùng chung. Lưu trong CSDL dạng chuỗi tiếng Anh, hiển thị tiếng Việt."""

from enum import StrEnum


class SchoolLevel(StrEnum):
    PRIMARY = "primary"  # Tiểu học
    SECONDARY = "secondary"  # THCS


SCHOOL_LEVEL_LABELS = {SchoolLevel.PRIMARY: "Tiểu học", SchoolLevel.SECONDARY: "THCS"}


def level_of_grade(grade: int) -> SchoolLevel:
    """Khối 1–5 là Tiểu học, 6–9 là THCS."""
    return SchoolLevel.PRIMARY if grade <= 5 else SchoolLevel.SECONDARY


class DaySession(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"


DAY_SESSION_LABELS = {DaySession.MORNING: "Sáng", DaySession.AFTERNOON: "Chiều"}


class RoomType(StrEnum):
    STANDARD = "standard"
    COMPUTER = "computer"
    SCIENCE_LAB = "science_lab"
    LANGUAGE = "language"
    MUSIC = "music"
    ART = "art"
    SPORT = "sport"


ROOM_TYPE_LABELS = {
    RoomType.STANDARD: "Phòng học thường",
    RoomType.COMPUTER: "Tin học",
    RoomType.SCIENCE_LAB: "Thí nghiệm",
    RoomType.LANGUAGE: "Ngoại ngữ",
    RoomType.MUSIC: "Âm nhạc",
    RoomType.ART: "Mĩ thuật",
    RoomType.SPORT: "Thể chất",
}


class TimetableStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    PUBLISHED = "published"
    EXPIRED = "expired"


TIMETABLE_STATUS_LABELS = {
    TimetableStatus.DRAFT: "Nháp",
    TimetableStatus.PENDING: "Chờ duyệt",
    TimetableStatus.PUBLISHED: "Đã ban hành",
    TimetableStatus.EXPIRED: "Hết hiệu lực",
}

# Thứ trong tuần: 1 = Thứ Hai ... 6 = Thứ Bảy (tuần bắt đầu thứ Hai)
DAY_LABELS = {1: "Thứ 2", 2: "Thứ 3", 3: "Thứ 4", 4: "Thứ 5", 5: "Thứ 6", 6: "Thứ 7"}


class Strength(StrEnum):
    """Mức của một điều kiện / mục lịch bận: bắt buộc hoặc ưu tiên (cao, trung bình, thấp)."""

    REQUIRED = "required"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


STRENGTH_LABELS = {
    Strength.REQUIRED: "Bắt buộc",
    Strength.HIGH: "Ưu tiên cao",
    Strength.MEDIUM: "Ưu tiên trung bình",
    Strength.LOW: "Ưu tiên thấp",
}
# Trọng số mặc định của mức ưu tiên (người dùng sửa được); bắt buộc không có trọng số
DEFAULT_WEIGHTS = {Strength.HIGH: 100, Strength.MEDIUM: 30, Strength.LOW: 10}
SOFT_STRENGTHS = frozenset({Strength.HIGH, Strength.MEDIUM, Strength.LOW})


class AvailabilitySource(StrEnum):
    """Nguồn của một mục lịch bận GV (mục 5.1)."""

    FIXED_DUTY = "fixed_duty"  # việc cố định: dạy hai cấp, kiêm nhiệm TPT Đội, thư viện…
    OFFICIAL_TRIP = "official_trip"  # công tác, họp, tập huấn
    SCHOOL_EVENT = "school_event"  # sự kiện của trường (sinh tự động từ sự kiện)
    PREFERENCE = "preference"  # nguyện vọng cá nhân
    PRIORITY_REGIME = "priority_regime"  # chế độ ưu tiên: mang thai, nuôi con nhỏ, nhà xa…


AVAILABILITY_SOURCE_LABELS = {
    AvailabilitySource.FIXED_DUTY: "Việc cố định",
    AvailabilitySource.OFFICIAL_TRIP: "Công tác, họp, tập huấn",
    AvailabilitySource.SCHOOL_EVENT: "Sự kiện của trường",
    AvailabilitySource.PREFERENCE: "Nguyện vọng cá nhân",
    AvailabilitySource.PRIORITY_REGIME: "Chế độ ưu tiên",
}


class Recurrence(StrEnum):
    WEEKLY = "weekly"  # lặp lại hằng tuần (vd chiều thứ Năm)
    DATED = "dated"  # ngày cụ thể (vd công tác ngày 10/12)


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


APPROVAL_STATUS_LABELS = {
    ApprovalStatus.PENDING: "Chờ duyệt",
    ApprovalStatus.APPROVED: "Đã duyệt",
    ApprovalStatus.REJECTED: "Từ chối",
}


class ValidityKind(StrEnum):
    """Hiệu lực của điều kiện."""

    YEAR = "year"
    SEMESTER1 = "semester1"
    SEMESTER2 = "semester2"
    RANGE = "range"


VALIDITY_LABELS = {
    ValidityKind.YEAR: "Cả năm học",
    ValidityKind.SEMESTER1: "Học kỳ I",
    ValidityKind.SEMESTER2: "Học kỳ II",
    ValidityKind.RANGE: "Khoảng ngày",
}


class ReasonVisibility(StrEnum):
    ALL = "all"  # mọi người xem được điều kiện đều thấy lý do
    MANAGERS = "managers"  # chỉ PHT, HT thấy lý do; người khác thấy "bận"


class ConstraintSource(StrEnum):
    MANUAL = "manual"
    TEMPLATE = "template"
    AVAILABILITY = "availability"
    IMPORT = "import"
    PROPOSAL = "proposal"


def sql_in(values: type[StrEnum]) -> str:
    """Chuỗi "('a', 'b')" để dùng trong CHECK constraint."""
    return "(" + ", ".join(f"'{v.value}'" for v in values) + ")"


class SolverRunStatus(StrEnum):
    """Trạng thái một lượt xếp TKB."""

    QUEUED = "queued"  # chờ worker nhận
    RUNNING = "running"
    SUCCEEDED = "succeeded"  # có ít nhất một phương án
    INFEASIBLE = "infeasible"  # điều kiện bắt buộc mâu thuẫn, không xếp được
    NO_SOLUTION = "no_solution"  # hết thời gian mà chưa có phương án
    STOPPED = "stopped"  # người dùng bấm Dừng trước khi có phương án
    FAILED = "failed"  # lỗi hệ thống


SOLVER_RUN_STATUS_LABELS = {
    SolverRunStatus.QUEUED: "Đang chờ",
    SolverRunStatus.RUNNING: "Đang xếp",
    SolverRunStatus.SUCCEEDED: "Đã xong",
    SolverRunStatus.INFEASIBLE: "Không xếp được",
    SolverRunStatus.NO_SOLUTION: "Chưa tìm được phương án",
    SolverRunStatus.STOPPED: "Đã dừng",
    SolverRunStatus.FAILED: "Lỗi",
}
FINISHED_RUN_STATUSES = frozenset(SolverRunStatus) - {
    SolverRunStatus.QUEUED,
    SolverRunStatus.RUNNING,
}


class WeeklyStatus(StrEnum):
    """TKB tuần: PHT xem, sửa rồi bấm "Chốt" để công bố."""

    DRAFT = "draft"
    PUBLISHED = "published"


WEEKLY_STATUS_LABELS = {
    WeeklyStatus.DRAFT: "Nháp",
    WeeklyStatus.PUBLISHED: "Đã chốt",
}


class WeeklySource(StrEnum):
    """Ô TKB tuần thay đổi vì đâu."""

    BASE = "base"  # chép từ TKB gốc
    AUTO = "auto"  # tự đổi tiết khi tạo TKB tuần (GV bận)
    EVENT = "event"  # nghỉ do sự kiện của trường
    MANUAL = "manual"  # PHT sửa tay
    SWAP_REQUEST = "swap_request"  # GV đề nghị đổi giờ, PHT đã duyệt


class SwapRequestStatus(StrEnum):
    """Đề nghị đổi giờ của GV cho một tuần."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    RETURNED = "returned"


SWAP_REQUEST_STATUS_LABELS = {
    SwapRequestStatus.DRAFT: "Nháp",
    SwapRequestStatus.SUBMITTED: "Chờ PHT duyệt",
    SwapRequestStatus.APPROVED: "Đã duyệt",
    SwapRequestStatus.RETURNED: "Bị trả lại",
}
