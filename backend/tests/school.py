"""Dựng nhanh "trường mẫu" trong CSDL test: nhập danh mục mẫu và TKB mẫu qua API thật."""

from dataclasses import dataclass
from functools import cache
from io import BytesIO

from fastapi.testclient import TestClient

from app.devtools.generate_samples import SampleData, build_sample_data
from app.models.school_year import SchoolYear
from app.services.catalog_import import CATALOG_SHEETS
from app.services.import_templates import build_template
from app.services.timetable_import import TIMETABLE_SHEET


@cache
def sample() -> SampleData:
    return build_sample_data()


def xlsx(specs, sheets: dict[str, list[list[object]]]) -> bytes:
    buffer = BytesIO()
    build_template(specs, "test", [], sheets).save(buffer)
    return buffer.getvalue()


def timetable_xlsx(rows: list[list[object]]) -> bytes:
    return xlsx([TIMETABLE_SHEET], {TIMETABLE_SHEET.name: rows})


def preview_timetable(
    client: TestClient,
    year: SchoolYear,
    content: bytes,
    level: str,
    code: str,
    effective_from: str = "2026-09-07",
):
    return client.post(
        f"/api/school-years/{year.id}/imports/timetable/preview",
        files={"file": ("tkb.xlsx", content, "application/octet-stream")},
        data={"school_level": level, "code": code, "effective_from": effective_from},
    )


def commit(client: TestClient, batch_id: int):
    return client.post(f"/api/imports/{batch_id}/commit")


@dataclass
class School:
    data: SampleData


def load_school(admin: TestClient, year: SchoolYear, with_timetable: bool = True) -> School:
    data = sample()
    response = admin.post(
        f"/api/school-years/{year.id}/imports/catalog/preview",
        files={"file": ("dm.xlsx", xlsx(CATALOG_SHEETS, data.sheets), "application/octet-stream")},
    )
    assert response.json()["can_commit"], response.json()["errors"][:3]
    assert commit(admin, response.json()["batch_id"]).status_code == 200
    if with_timetable:
        for level, key, code in (
            ("primary", "TH", "01/TKB-TH"),
            ("secondary", "THCS", "01/TKB-THCS"),
        ):
            preview = preview_timetable(
                admin, year, timetable_xlsx(data.timetable[key]), level, code
            )
            body = preview.json()
            assert body["can_commit"], body["errors"][:3]
            assert commit(admin, body["batch_id"]).status_code == 200
    return School(data)
