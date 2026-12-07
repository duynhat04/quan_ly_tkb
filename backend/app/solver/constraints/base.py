"""Khung plugin cho các loại điều kiện xếp TKB.

Mỗi loại điều kiện là một lớp con của ConstraintPlugin, đặt trong một file của gói này và
đăng ký bằng @register. Bộ xếp chỉ gọi các phương thức của plugin, nên thêm loại điều kiện mới
chỉ cần thêm một file, không phải sửa bộ xếp.

Một plugin khai báo:
  - code, name, description, example: mã và mô tả hiển thị cho người dùng
  - Params: model Pydantic của tham số (sinh JSON Schema lưu vào bảng constraint_types)
  - scope_kinds: các kiểu phạm vi được chọn; time_mode: có cần chọn thời gian không
  - strengths: các mức được phép (bắt buộc / ưu tiên)
  - validate(): kiểm tra thêm ngoài schema; describe(): viết thành câu tiếng Việt
  - restrict(): các ô một tiết được phép theo điều kiện (dùng cho kiểm tra trước, thu hẹp biến)
  - apply(): dịch sang ràng buộc CP-SAT qua các hàm của SolverModel (bắt buộc -> ràng buộc cứng,
    ưu tiên -> điểm phạt × trọng số)
  - evaluate(): tự chấm lại trên một TKB bất kỳ: % đạt và vi phạm ở đâu
  - precheck(): kiểm tra riêng trước khi xếp (đủ ô rảnh, khung tiết…)
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict

from app.models.enums import Strength
from app.solver.spec import Scope, TimeSpec
from app.solver.text import Names, strength_text

if TYPE_CHECKING:  # tránh vòng import: các module này dùng ConstraintSpec
    from app.solver.evaluate import EvalContext, Evaluation
    from app.solver.model import SolverModel
    from app.solver.precheck import PrecheckContext
    from app.solver.problem import Lesson, Problem

ALL_STRENGTHS = frozenset(Strength)
SOFT_ONLY = frozenset({Strength.HIGH, Strength.MEDIUM, Strength.LOW})
REQUIRED_ONLY = frozenset({Strength.REQUIRED})


class TimeMode(StrEnum):
    REQUIRED = "required"  # phải chọn thời gian
    OPTIONAL = "optional"  # chọn thì chỉ xét trong thời gian đó
    NONE = "none"  # không dùng thời gian


class NoParams(BaseModel):
    model_config = ConfigDict(extra="forbid")


def labels(**mapping: str) -> dict[str, Any]:
    """Nhãn tiếng Việt cho các giá trị của một tham số kiểu lựa chọn (dùng trong giao diện)."""
    return {"x-labels": mapping}


@dataclass
class ConstraintSpec:
    """Một điều kiện đã kiểm tra hợp lệ, dạng thuần Python (không phụ thuộc CSDL)."""

    type_code: str
    scope: Scope
    time: TimeSpec
    params: BaseModel
    strength: str
    weight: int
    id: int | None = None
    locked: bool = False  # theo quy định Bộ

    @property
    def is_required(self) -> bool:
        return self.strength == Strength.REQUIRED


class ConstraintPlugin:
    code: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str] = ""
    example: ClassVar[str] = ""
    Params: ClassVar[type[BaseModel]] = NoParams
    scope_kinds: ClassVar[frozenset[str]] = frozenset()
    time_mode: ClassVar[TimeMode] = TimeMode.OPTIONAL
    strengths: ClassVar[frozenset[str]] = ALL_STRENGTHS
    sort_order: ClassVar[int] = 1000
    # Có chấm điều kiện này trên TKB tuần không. Loại tính theo cả tuần (vd đủ số tiết/tuần) thì
    # không: tuần có thể thiếu tiết vì nghỉ sự kiện, phần thiếu là tiết nợ, dạy bù sau.
    applies_to_week: ClassVar[bool] = True

    def params_schema(self) -> dict[str, Any]:
        return self.Params.model_json_schema()

    def parse_params(self, raw: dict[str, Any] | None) -> BaseModel:
        return self.Params.model_validate(raw or {})

    def validate(self, spec: ConstraintSpec) -> list[str]:
        """Lỗi nghiệp vụ riêng của loại điều kiện (câu tiếng Việt). Mặc định không có."""
        return []

    def describe_body(self, spec: ConstraintSpec, names: Names) -> str:
        raise NotImplementedError

    def describe(self, spec: ConstraintSpec, names: Names) -> str:
        body = self.describe_body(spec, names)
        return f"{body} – {strength_text(spec.strength, spec.weight)}"

    # ---------- Bộ xếp ----------

    def restrict(
        self, spec: ConstraintSpec, problem: "Problem", lesson: "Lesson"
    ) -> set[int] | None:
        """Các ô tiết này được phép theo điều kiện; None nếu điều kiện không giới hạn ô của tiết."""
        return None

    def requires_placement(
        self, spec: ConstraintSpec, problem: "Problem", lesson: "Lesson"
    ) -> bool:
        """Điều kiện (bắt buộc) có yêu cầu tiết này phải được xếp không."""
        return False

    def apply(self, spec: ConstraintSpec, model: "SolverModel") -> None:
        """Thêm ràng buộc / điểm phạt vào mô hình CP-SAT."""

    def evaluate(self, spec: ConstraintSpec, ctx: "EvalContext") -> "Evaluation":
        from app.solver.evaluate import Evaluation

        return Evaluation()

    def precheck(self, spec: ConstraintSpec, ctx: "PrecheckContext") -> None:
        """Kiểm tra riêng trước khi xếp; ghi lỗi/cảnh báo qua ctx.error / ctx.warning."""


REGISTRY: dict[str, ConstraintPlugin] = {}


def register(cls: type[ConstraintPlugin]) -> type[ConstraintPlugin]:
    if cls.code in REGISTRY:  # pragma: no cover - lỗi lập trình
        raise RuntimeError(f"Trùng mã loại điều kiện: {cls.code}")
    REGISTRY[cls.code] = cls()
    return cls
