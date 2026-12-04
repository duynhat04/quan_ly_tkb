"""Link công khai xem TKB lớp (cho HS/PH): danh sách, đổi link (vô hiệu link cũ)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db, require
from app.core import audit
from app.core.errors import bad_request, not_found
from app.core.permissions import Perm, Principal
from app.models.catalog import ClassPublicLink, SchoolClass
from app.services.auth import utcnow
from app.services.catalog import active_link, ensure_public_link, public_slug

router = APIRouter(tags=["Link lớp"])


class ClassLinkOut(BaseModel):
    class_id: int
    class_code: str
    class_name: str
    grade: int
    school_level: str
    homeroom_name: str | None
    path: str | None
    created_at: datetime | None


def _out(school_class: SchoolClass, link: ClassPublicLink | None) -> ClassLinkOut:
    return ClassLinkOut(
        class_id=school_class.id,
        class_code=school_class.code,
        class_name=school_class.name,
        grade=school_class.grade,
        school_level=school_class.school_level,
        homeroom_name=school_class.homeroom_teacher.full_name
        if school_class.homeroom_teacher
        else None,
        path=f"/lop/{public_slug(school_class, link.token)}" if link else None,
        created_at=link.created_at if link else None,
    )


@router.get("/class-links", response_model=list[ClassLinkOut])
def list_class_links(
    school_year_id: int | None = None,
    principal: Principal = Depends(require(Perm.CLASS_LINKS_VIEW)),
    db: Session = Depends(get_db),
) -> list[ClassLinkOut]:
    year_id = school_year_id or (principal.school_year.id if principal.school_year else None)
    if year_id is None:
        raise bad_request("Chưa có năm học hiện hành.")
    classes = db.scalars(
        select(SchoolClass)
        .options(selectinload(SchoolClass.homeroom_teacher))
        .where(SchoolClass.school_year_id == year_id)
        .order_by(SchoolClass.grade, SchoolClass.code)
    ).all()
    links = {
        link.class_id: link
        for link in db.scalars(
            select(ClassPublicLink).where(
                ClassPublicLink.class_id.in_([c.id for c in classes]),
                ClassPublicLink.revoked_at.is_(None),
            )
        )
    }
    return [_out(c, links.get(c.id)) for c in classes]


@router.post("/classes/{class_id}/public-link/rotate", response_model=ClassLinkOut)
def rotate_class_link(
    class_id: int,
    request: Request,
    principal: Principal = Depends(require(Perm.CLASS_LINKS_MANAGE)),
    db: Session = Depends(get_db),
) -> ClassLinkOut:
    """Đổi link: link cũ báo "không còn hiệu lực", tạo link mới cho lớp."""
    school_class = db.scalar(
        select(SchoolClass)
        .options(selectinload(SchoolClass.homeroom_teacher))
        .where(SchoolClass.id == class_id)
    )
    if school_class is None:
        raise not_found("Không tìm thấy lớp.")
    old = active_link(db, class_id)
    if old is not None:
        old.revoked_at = utcnow()
        old.revoked_by = principal.user.id
        db.flush()
    new = ensure_public_link(db, school_class, principal.user.id)
    audit.record(
        db,
        actor_id=principal.user.id,
        action="rotate_link",
        entity_type="class_public_link",
        entity_id=school_class.id,
        before={"link_id": old.id} if old else None,
        after={"link_id": new.id},
        request=request,
        note=f"Đổi link công khai lớp {school_class.code}",
    )
    db.commit()
    return _out(school_class, new)
