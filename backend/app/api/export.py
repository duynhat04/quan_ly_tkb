"""In TKB và xuất Excel cho vnEdu.

Quyền (kiểm tra ở đây, không dựa vào ẩn nút):
- Cấu hình xuất (export.manage: HT, PHT, Quản trị): xem, thêm, sửa, xóa cấu hình; tải mẫu cấu
  hình, tải cấu hình lên; thử xuất; tải file Excel.
- Dữ liệu in (weekly.view / weekly.manage / export.manage): TKB cả trường, từng lớp, từng GV.
  Bản nháp TKB tuần chỉ người sửa được TKB tuần (weekly.manage) in thử.
GV xem/in TKB của mình ở trang "TKB của tôi"; phụ huynh in từ link lớp.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_school_year, require, require_any
from app.api.imports import _read_upload
from app.api.solver import Lookup, _lookup
from app.core import audit
from app.core.errors import conflict, forbidden, not_found
from app.core.permissions import Perm, Principal
from app.models.catalog import SchoolClass
from app.models.school_year import SchoolYear
from app.models.weekly import ExportProfile
from app.services import vnedu_export as vx
from app.services import weekly as wk
from app.services.excel import workbook_response
from app.services.timetable_view import WeekView, _week_view, resolve_week
from app.services.year_index import YearIndex

router = APIRouter(tags=["In và xuất TKB"])

CanExport = Depends(require(Perm.EXPORT_MANAGE))
CanPrint = Depends(require_any(Perm.WEEKLY_VIEW, Perm.WEEKLY_MANAGE, Perm.EXPORT_MANAGE))
LEVELS = ("primary", "secondary")
LevelQuery = Query(None, pattern="^(primary|secondary|all)$", description="Bỏ trống = cả trường")


def _levels(level: str | None) -> list[str]:
    return list(LEVELS) if level in (None, "", "all") else [level]


# ---------- Cấu hình xuất ----------


class OptionOut(BaseModel):
    value: str
    label: str
    hint: str | None = None


class ExportMetaOut(BaseModel):
    fields: list[OptionOut]
    day_formats: list[OptionOut]
    period_formats: list[OptionOut]
    date_formats: list[OptionOut]
    default_columns: list[vx.Column]


class ProfileOut(vx.ProfileData):
    id: int
    is_default: bool
    updated_at: str | None = None


def _profile_out(p: ExportProfile) -> ProfileOut:
    return ProfileOut(
        id=p.id,
        is_default=p.is_default,
        updated_at=p.updated_at.isoformat() if p.updated_at else None,
        **vx.profile_data(p).model_dump(),
    )


def _audit_data(p: ExportProfile) -> dict[str, Any]:
    data = vx.profile_data(p).model_dump()
    data["is_default"] = p.is_default
    return data


def _get_profile(db: Session, profile_id: int) -> ExportProfile:
    p = db.get(ExportProfile, profile_id)
    if p is None:
        raise not_found("Không tìm thấy cấu hình xuất.")
    return p


def _check_name(db: Session, name: str, exclude: int | None = None) -> None:
    stmt = select(ExportProfile.id).where(func.lower(ExportProfile.name) == name.strip().lower())
    if exclude is not None:
        stmt = stmt.where(ExportProfile.id != exclude)
    if db.scalar(stmt) is not None:
        raise conflict(f"Đã có cấu hình tên «{name.strip()}». Hãy đặt tên khác.", "name_taken")


@router.get("/export-profiles/meta", response_model=ExportMetaOut)
def export_meta(_: Principal = CanExport) -> ExportMetaOut:
    return ExportMetaOut(
        fields=[OptionOut(value=k, label=v[0], hint=v[1]) for k, v in vx.FIELDS.items()],
        day_formats=[OptionOut(value=k, label=v) for k, v in vx.DAY_FORMATS.items()],
        period_formats=[OptionOut(value=k, label=v) for k, v in vx.PERIOD_FORMATS.items()],
        date_formats=[OptionOut(value=k, label=v) for k, v in vx.DATE_FORMATS.items()],
        default_columns=[vx.Column(**c) for c in vx.DEFAULT_COLUMNS],
    )


@router.get("/export-profiles", response_model=list[ProfileOut])
def list_profiles(_: Principal = CanExport, db: Session = Depends(get_db)) -> list[ProfileOut]:
    vx.ensure_default(db)
    db.commit()
    rows = db.scalars(
        select(ExportProfile).order_by(ExportProfile.is_default.desc(), ExportProfile.name)
    ).all()
    return [_profile_out(p) for p in rows]


@router.post("/export-profiles", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(
    body: vx.ProfileData,
    request: Request,
    principal: Principal = CanExport,
    db: Session = Depends(get_db),
) -> ProfileOut:
    _check_name(db, body.name)
    first = db.scalar(select(ExportProfile.id).limit(1)) is None
    p = ExportProfile(is_default=first, created_by=principal.user.id)
    vx.apply_data(p, body)
    db.add(p)
    db.flush()
    audit.record(
        db,
        actor_id=principal.user.id,
        action="create",
        entity_type="export_profile",
        entity_id=p.id,
        after=_audit_data(p),
        request=request,
    )
    db.commit()
    return _profile_out(p)


@router.put("/export-profiles/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: int,
    body: vx.ProfileData,
    request: Request,
    principal: Principal = CanExport,
    db: Session = Depends(get_db),
) -> ProfileOut:
    p = _get_profile(db, profile_id)
    _check_name(db, body.name, exclude=p.id)
    before = _audit_data(p)
    vx.apply_data(p, body)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="update",
        entity_type="export_profile",
        entity_id=p.id,
        before=before,
        after=_audit_data(p),
        request=request,
    )
    db.commit()
    return _profile_out(p)


@router.post("/export-profiles/{profile_id}/default", response_model=ProfileOut)
def set_default(
    profile_id: int,
    request: Request,
    principal: Principal = CanExport,
    db: Session = Depends(get_db),
) -> ProfileOut:
    p = _get_profile(db, profile_id)
    if not p.is_default:
        for other in db.scalars(select(ExportProfile).where(ExportProfile.is_default)).all():
            other.is_default = False
        db.flush()
        p.is_default = True
        audit.record(
            db,
            actor_id=principal.user.id,
            action="update",
            entity_type="export_profile",
            entity_id=p.id,
            before={"is_default": False},
            after={"is_default": True},
            request=request,
            note="Đặt làm cấu hình mặc định",
        )
        db.commit()
    return _profile_out(p)


@router.delete("/export-profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(
    profile_id: int,
    request: Request,
    principal: Principal = CanExport,
    db: Session = Depends(get_db),
) -> Response:
    p = _get_profile(db, profile_id)
    count = db.scalar(select(func.count()).select_from(ExportProfile)) or 0
    if count <= 1:
        raise conflict("Phải giữ lại ít nhất một cấu hình xuất.", "last_profile")
    before = _audit_data(p)
    was_default = p.is_default
    db.delete(p)
    db.flush()
    if was_default:
        other = db.scalar(select(ExportProfile).order_by(ExportProfile.id).limit(1))
        if other is not None:
            other.is_default = True
    audit.record(
        db,
        actor_id=principal.user.id,
        action="delete",
        entity_type="export_profile",
        entity_id=profile_id,
        before=before,
        request=request,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/school-years/{school_year_id}/export-profiles/{profile_id}/config.xlsx")
def download_config(
    profile_id: int,
    _: Principal = CanExport,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> Response:
    """Tải mẫu cấu hình: file Excel đã điền cấu hình hiện tại và danh sách lớp/GV/môn để ghi mã
    vnEdu."""
    p = _get_profile(db, profile_id)
    wb = vx.config_workbook(db, year, vx.profile_data(p))
    return workbook_response(wb, f"cau-hinh-xuat-vnedu-{p.id}.xlsx")


@router.post("/export-profiles/{profile_id}/config", response_model=ProfileOut)
def upload_config(
    profile_id: int,
    request: Request,
    file: UploadFile = File(...),
    principal: Principal = CanExport,
    db: Session = Depends(get_db),
) -> ProfileOut:
    """Tải cấu hình đã sửa lên: thay toàn bộ cấu hình này (cột, định dạng, bảng mã)."""
    p = _get_profile(db, profile_id)
    data = vx.parse_config(_read_upload(file))
    _check_name(db, data.name, exclude=p.id)
    before = _audit_data(p)
    vx.apply_data(p, data)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="update",
        entity_type="export_profile",
        entity_id=p.id,
        before=before,
        after=_audit_data(p),
        request=request,
        note=f"Tải cấu hình từ file {file.filename}",
    )
    db.commit()
    return _profile_out(p)


# ---------- Thử xuất, tải file ----------


class PreviewIn(BaseModel):
    profile_id: int | None = None
    # Cấu hình đang sửa (chưa lưu) để thử trước; bỏ trống = dùng cấu hình đã lưu
    profile: vx.ProfileData | None = None
    level: str | None = Field(None, pattern="^(primary|secondary|all)$")
    week_start: date | None = None


class PreviewOut(BaseModel):
    week_start: str
    week_label: str
    headers: list[str]
    rows: list[list[Any]]
    total_rows: int
    warnings: list[str]
    file_name: str


def _resolve_profile(db: Session, profile_id: int | None) -> ExportProfile:
    if profile_id is not None:
        return _get_profile(db, profile_id)
    vx.ensure_default(db)
    p = db.scalar(
        select(ExportProfile).order_by(ExportProfile.is_default.desc(), ExportProfile.id).limit(1)
    )
    assert p is not None
    return p


def _file_name(levels: list[str], week: date) -> str:
    level = "ca-truong" if len(levels) > 1 else ("th" if levels[0] == "primary" else "thcs")
    return f"tkb-tuan-{week.isoformat()}-{level}-vnedu.xlsx"


def _json_cell(value: Any) -> Any:
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return value


@router.post("/school-years/{school_year_id}/export/preview", response_model=PreviewOut)
def preview_export(
    body: PreviewIn,
    _: Principal = CanExport,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> PreviewOut:
    """Thử xuất: 20 dòng đầu và các cảnh báo (chưa chốt, mã chưa đổi…), không tải file."""
    data = body.profile or vx.profile_data(_resolve_profile(db, body.profile_id))
    week = resolve_week(year, body.week_start)
    levels = _levels(body.level)
    headers, rows, warnings = vx.build_rows(db, year, levels, week, data)
    db.commit()  # có thể vừa tạo cấu hình mặc định
    return PreviewOut(
        week_start=week.isoformat(),
        week_label=wk.week_text(week),
        headers=headers if data.include_header else [f"Cột {i + 1}" for i in range(len(headers))],
        rows=[[_json_cell(v) for v in r] for r in rows[: vx.PREVIEW_ROWS]],
        total_rows=len(rows),
        warnings=warnings,
        file_name=_file_name(levels, week),
    )


@router.get("/school-years/{school_year_id}/export/vnedu.xlsx")
def download_export(
    profile_id: int | None = None,
    level: str | None = LevelQuery,
    week: date | None = None,
    _: Principal = CanExport,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> Response:
    p = _resolve_profile(db, profile_id)
    data = vx.profile_data(p)
    week_start = resolve_week(year, week)
    levels = _levels(level)
    headers, rows, _warnings = vx.build_rows(db, year, levels, week_start, data)
    db.commit()
    return workbook_response(vx.workbook(headers, rows, data), _file_name(levels, week_start))


# ---------- Dữ liệu in ----------


class PrintClassOut(BaseModel):
    id: int
    code: str
    name: str
    school_level: str
    homeroom_name: str | None


class PrintEntryOut(BaseModel):
    school_level: str
    class_id: int
    day: int
    period_id: int
    subject_id: int
    teacher_id: int | None
    room_id: int | None
    change: str | None
    change_label: str | None
    change_note: str | None
    # GV vắng ở tiết này (có người dạy thay / chờ phân công): tờ TKB của GV đó ghi "Vắng"
    original_teacher_id: int | None


class PrintDataOut(BaseModel):
    school_year_name: str
    levels: list[str]
    draft: bool
    week: WeekView
    week_dates: dict[int, str]
    lookup: Lookup
    classes: list[PrintClassOut]
    entries: list[PrintEntryOut]


@router.get("/school-years/{school_year_id}/print-data", response_model=PrintDataOut)
def print_data(
    level: str | None = LevelQuery,
    week: date | None = None,
    draft: bool = Query(False, description="In thử bản nháp TKB tuần (người sửa TKB tuần)"),
    principal: Principal = CanPrint,
    year: SchoolYear = Depends(get_school_year),
    db: Session = Depends(get_db),
) -> PrintDataOut:
    if draft and not principal.has(Perm.WEEKLY_MANAGE):
        raise forbidden("Chỉ người sửa TKB tuần mới in thử bản nháp.")
    levels = _levels(level)
    if draft and not set(levels) <= set(principal.managed_levels):
        raise forbidden("Bạn chỉ in thử bản nháp TKB tuần của cấp mình phụ trách.")
    week_start = resolve_week(year, week)
    index = YearIndex.load(db, year)
    entries: list[PrintEntryOut] = []
    sources = []
    for lv in levels:
        cells, source = wk.effective_cells(db, year, lv, week_start, include_drafts=draft)
        sources.append(source)
        for c in cells:
            change = c.change if c.change != "none" else None
            entries.append(
                PrintEntryOut(
                    school_level=lv,
                    class_id=c.class_id,
                    day=c.day,
                    period_id=c.period_id,
                    subject_id=c.subject_id,
                    teacher_id=c.teacher_id,
                    room_id=c.room_id,
                    change=change,
                    change_label=wk.CHANGE_LABELS.get(change) if change else None,
                    change_note=wk.public_note(c, index),
                    original_teacher_id=c.original_teacher_id,
                )
            )
    classes = db.scalars(
        select(SchoolClass)
        .where(SchoolClass.school_year_id == year.id, SchoolClass.school_level.in_(levels))
        .order_by(SchoolClass.grade, SchoolClass.code)
    ).all()
    return PrintDataOut(
        school_year_name=year.name,
        levels=levels,
        draft=draft,
        week=_week_view(year, week_start, sources),
        week_dates={d: wk.day_date(week_start, d).isoformat() for d in range(1, 7)},
        lookup=_lookup(db, year.id, levels),
        classes=[
            PrintClassOut(
                id=c.id,
                code=c.code,
                name=c.name,
                school_level=c.school_level,
                homeroom_name=c.homeroom_teacher.full_name if c.homeroom_teacher else None,
            )
            for c in classes
        ],
        entries=entries,
    )
