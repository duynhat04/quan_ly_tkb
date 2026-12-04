"""Nhập Excel: tải file mẫu, xem trước (báo lỗi từng dòng), ghi vào CSDL khi không còn lỗi."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_school_year, require
from app.core import audit
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm, Principal, Role
from app.models.enums import SchoolLevel
from app.models.school_year import SchoolYear
from app.models.timetable import ImportBatch
from app.services.auth import utcnow
from app.services.catalog_import import (
    CATALOG_SHEETS,
    CatalogValidator,
    CatalogWriter,
    ValidationResult,
    read_catalog_file,
)
from app.services.excel import workbook_response
from app.services.import_templates import build_template
from app.services.timetable_import import (
    TIMETABLE_INTRO,
    TIMETABLE_SHEET,
    TimetableOptions,
    TimetableValidator,
    commit_timetable_batch,
    read_timetable_file,
)

router = APIRouter(tags=["Nhập Excel"])

MAX_FILE_BYTES = 5 * 1024 * 1024
CanImport = Depends(require(Perm.IMPORT_RUN))

CATALOG_INTRO = [
    "Điền dữ liệu vào các sheet bên cạnh. Cột có dấu * là bắt buộc.",
    "Không cần điền đủ mọi sheet: sheet nào có thì hệ thống nhập sheet đó.",
    "Mã đã có trong năm học thì được cập nhật, mã mới thì được thêm. Không xóa dữ liệu nào.",
    "Hệ thống kiểm tra từng dòng và chỉ ghi khi mọi dòng đều hợp lệ.",
    "Dòng tiêu đề giữ nguyên; có thể xóa các dòng trống.",
]


# ---------- Schema ----------


class PreviewRow(BaseModel):
    row: int
    values: list[str | None]
    action: str | None  # create | update | None (dòng lỗi trùng)
    errors: list[str]
    warnings: list[str]


class PreviewSheet(BaseModel):
    name: str
    headers: list[str]
    rows: list[PreviewRow]
    total_rows: int
    create_count: int
    update_count: int
    error_rows: int
    sheet_errors: list[str]


class IssueOut(BaseModel):
    sheet: str
    row: int
    column: str | None
    message: str
    severity: str


class PreviewResponse(BaseModel):
    batch_id: int
    kind: str
    file_name: str | None
    sheets: list[PreviewSheet]
    general: list[IssueOut]
    errors: list[IssueOut]
    warnings: list[IssueOut]
    error_row_count: int
    can_commit: bool
    summary: dict[str, Any] = {}


class CommitResponse(BaseModel):
    batch_id: int
    counts: dict[str, dict[str, int]]
    message: str


# ---------- Hàm phụ ----------


def _read_upload(file: UploadFile) -> bytes:
    name = (file.filename or "").lower()
    if not name.endswith(".xlsx"):
        raise bad_request("Chỉ nhận file Excel .xlsx. Hãy tải file mẫu và điền theo.")
    content = file.file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise bad_request("File quá lớn (tối đa 5 MB).")
    return content


def build_preview(batch: ImportBatch, result: ValidationResult, specs: list) -> PreviewResponse:
    sheets: list[PreviewSheet] = []
    for spec in specs:
        sheet = result.sheets.get(spec.name)
        if sheet is None:
            continue
        rows = []
        for row in sheet.rows:
            rows.append(
                PreviewRow(
                    row=row.row,
                    values=[row.raw.get(c.key) for c in spec.columns],
                    action=sheet.actions.get(row.row),
                    errors=[i.message for i in row.issues if i.severity == "error"],
                    warnings=[i.message for i in row.issues if i.severity == "warning"],
                )
            )
        sheets.append(
            PreviewSheet(
                name=spec.name,
                headers=[c.header for c in spec.columns],
                rows=rows,
                total_rows=len(rows),
                create_count=sum(1 for r in rows if r.action == "create" and not r.errors),
                update_count=sum(1 for r in rows if r.action == "update" and not r.errors),
                error_rows=sum(1 for r in rows if r.errors),
                sheet_errors=[i.message for i in sheet.sheet_issues if i.severity == "error"],
            )
        )
    issues = result.issues
    errors = [IssueOut(**i.as_dict()) for i in issues if i.severity == "error"]
    warnings = [IssueOut(**i.as_dict()) for i in issues if i.severity == "warning"]
    error_rows = {(i.sheet, i.row) for i in errors}
    return PreviewResponse(
        batch_id=batch.id,
        kind=batch.kind,
        file_name=batch.file_name,
        sheets=sheets,
        general=[IssueOut(**i.as_dict()) for i in result.general],
        errors=errors,
        warnings=warnings,
        error_row_count=len(error_rows),
        can_commit=not errors,
    )


def _new_batch(
    db: Session, kind: str, year: SchoolYear, principal: Principal, file_name: str | None
) -> ImportBatch:
    batch = ImportBatch(
        kind=kind,
        school_year_id=year.id,
        file_name=file_name,
        created_by=principal.user.id,
        expires_at=utcnow() + timedelta(minutes=get_settings().import_batch_minutes),
        options={},
        payload={},
    )
    return batch


def _load_batch(db: Session, batch_id: int, principal: Principal) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise not_found("Không tìm thấy bản xem trước.")
    if batch.created_by != principal.user.id and Role.ADMIN not in principal.roles:
        raise forbidden("Bản xem trước này do người khác tạo.")
    if batch.status == "committed":
        raise conflict("Dữ liệu này đã được ghi vào CSDL rồi.", "already_committed")
    if batch.expires_at <= utcnow():
        raise AppError(
            status.HTTP_410_GONE,
            "Bản xem trước đã hết hạn. Hãy tải file lên lại.",
            "batch_expired",
        )
    return batch


# ---------- Danh mục ----------


@router.get("/imports/catalog-template.xlsx")
def catalog_template(_: Principal = CanImport) -> Response:
    wb = build_template(CATALOG_SHEETS, "FILE MẪU NHẬP DANH MỤC", CATALOG_INTRO)
    return workbook_response(wb, "mau-nhap-danh-muc.xlsx")


@router.post(
    "/school-years/{school_year_id}/imports/catalog/preview", response_model=PreviewResponse
)
def preview_catalog(
    principal: Principal = CanImport,
    year: SchoolYear = Depends(get_school_year),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PreviewResponse:
    content = _read_upload(file)
    try:
        payload = read_catalog_file(content)
    except ValueError as exc:
        raise bad_request(str(exc)) from exc
    batch = _new_batch(db, "catalog", year, principal, file.filename)
    batch.payload = payload
    db.add(batch)
    db.flush()
    result = CatalogValidator(db, year, principal).validate(payload)
    db.commit()
    return build_preview(batch, result, CATALOG_SHEETS)


# ---------- TKB đang dùng ----------


@router.get("/imports/timetable-template.xlsx")
def timetable_template(_: Principal = Depends(require(Perm.TIMETABLE_IMPORT))) -> Response:
    wb = build_template([TIMETABLE_SHEET], "FILE MẪU NHẬP TKB ĐANG DÙNG", TIMETABLE_INTRO)
    return workbook_response(wb, "mau-nhap-tkb.xlsx")


@router.post(
    "/school-years/{school_year_id}/imports/timetable/preview", response_model=PreviewResponse
)
def preview_timetable(
    principal: Principal = Depends(require(Perm.TIMETABLE_IMPORT)),
    year: SchoolYear = Depends(get_school_year),
    file: UploadFile = File(...),
    school_level: SchoolLevel = Form(...),
    code: str = Form(min_length=1, max_length=50),
    effective_from: date = Form(...),
    note: str | None = Form(default=None, max_length=500),
    db: Session = Depends(get_db),
) -> PreviewResponse:
    content = _read_upload(file)
    try:
        payload = read_timetable_file(content)
    except ValueError as exc:
        raise bad_request(str(exc)) from exc
    options = TimetableOptions(
        school_level=school_level.value,
        code=code.strip(),
        effective_from=effective_from,
        note=(note or "").strip() or None,
    )
    batch = _new_batch(db, "timetable", year, principal, file.filename)
    batch.payload = payload
    batch.options = options.as_dict()
    db.add(batch)
    db.flush()
    result = TimetableValidator(db, year, principal, options).validate(payload)
    db.commit()
    preview = build_preview(batch, result, [TIMETABLE_SHEET])
    preview.summary = {**options.as_dict(), "entry_count": len(result.sheets["TKB"].actions)}
    return preview


@router.post("/imports/{batch_id}/commit", response_model=CommitResponse)
def commit_import(
    batch_id: int,
    request: Request,
    principal: Principal = CanImport,
    db: Session = Depends(get_db),
) -> CommitResponse:
    batch = _load_batch(db, batch_id, principal)
    year = db.get(SchoolYear, batch.school_year_id)
    assert year is not None

    if batch.kind == "catalog":
        validator = CatalogValidator(db, year, principal)
        result = validator.validate(batch.payload)
        if result.has_error:
            preview = build_preview(batch, result, CATALOG_SHEETS)
            raise AppError(
                status.HTTP_409_CONFLICT,
                f"Dữ liệu còn lỗi ở {preview.error_row_count} dòng, chưa ghi gì vào CSDL.",
                "import_has_errors",
                {"preview": preview.model_dump(mode="json")},
            )
        counts = CatalogWriter(db, year, principal, validator).write(result, request)
        message = "Đã nhập danh mục."
    elif batch.kind == "timetable":
        counts, message = commit_timetable_batch(db, batch, year, principal, request)
    else:  # pragma: no cover
        raise bad_request("Loại nhập không hợp lệ.")

    batch.status = "committed"
    batch.committed_at = utcnow()
    audit.record(
        db,
        actor_id=principal.user.id,
        action="import",
        entity_type="import_batch",
        entity_id=batch.id,
        after={"kind": batch.kind, "file_name": batch.file_name, "counts": counts},
        request=request,
    )
    db.commit()
    return CommitResponse(batch_id=batch.id, counts=counts, message=message)
