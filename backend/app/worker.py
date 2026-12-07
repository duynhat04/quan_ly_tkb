"""Worker chạy bộ xếp TKB, tách khỏi tiến trình API (khởi động lại API không mất lượt đang xếp).

    uv run python -m app.worker

Vòng lặp: nhận lượt xếp đang chờ (khóa dòng bằng SKIP LOCKED nên chạy nhiều worker vẫn an toàn),
chạy, ghi kết quả. Lượt "đang xếp" mà lâu không có tín hiệu (worker cũ bị tắt ngang) được đánh
dấu lỗi khi worker khởi động.

Mỗi phút worker cũng xem đã tới giờ tự tạo TKB tuần sau chưa (mặc định 8h sáng thứ Sáu, cấu hình
WEEKLY_AUTO_* trong .env); cấp nào chưa có thì tạo và báo PHT cấp đó.
"""

import logging
import signal
import time
import traceback
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.models.enums import SolverRunStatus
from app.models.solver import SolverRun
from app.services import weekly as wk
from app.services.solver_runs import LiveChannel, execute_run, fail_run

log = logging.getLogger("tkb.worker")
STALE_AFTER = timedelta(minutes=2)
WEEKLY_CHECK_SECONDS = 60


def recover_stale(db: Session) -> int:
    """Lượt "đang xếp" không còn tín hiệu -> Lỗi (để người dùng chạy lại)."""
    limit = datetime.now(UTC) - STALE_AFTER
    result = db.execute(
        update(SolverRun)
        .where(
            SolverRun.status == SolverRunStatus.RUNNING,
            (SolverRun.heartbeat_at.is_(None)) | (SolverRun.heartbeat_at < limit),
        )
        .values(
            status=SolverRunStatus.FAILED,
            error="Bộ xếp bị dừng giữa chừng (máy chủ khởi động lại). Hãy chạy lại.",
            finished_at=datetime.now(UTC),
        )
    )
    db.commit()
    return result.rowcount or 0


def claim_next(db: Session) -> int | None:
    """Nhận lượt chờ lâu nhất và chuyển sang "đang xếp"."""
    run = db.scalar(
        select(SolverRun)
        .where(SolverRun.status == SolverRunStatus.QUEUED)
        .order_by(SolverRun.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if run is None:
        return None
    run.status = SolverRunStatus.RUNNING
    run.started_at = datetime.now(UTC)
    run.heartbeat_at = run.started_at
    run.progress = {"fraction": 0, "message": "Đang dựng mô hình"}
    db.commit()
    return run.id


def work_once(engine: Engine) -> int | None:
    """Chạy một lượt nếu có; trả về mã lượt đã chạy."""
    with Session(engine) as db:
        run_id = claim_next(db)
    if run_id is None:
        return None
    log.info("Bắt đầu lượt xếp #%s", run_id)
    with Session(engine) as db:
        try:
            run = execute_run(db, run_id, LiveChannel(engine))
            log.info("Xong lượt xếp #%s: %s", run_id, run.status)
        except Exception as exc:  # noqa: BLE001 - mọi lỗi đều phải ghi vào lượt xếp
            log.error("Lỗi lượt xếp #%s\n%s", run_id, traceback.format_exc())
            fail_run(db, run_id, f"{type(exc).__name__}: {exc}")
    return run_id


def weekly_tick(engine: Engine) -> int:
    """Tự tạo TKB tuần sau nếu đã tới giờ; trả về số TKB tuần vừa tạo."""
    with Session(engine) as db:
        created = wk.auto_generate_due(db)
        for weekly in created:
            log.info(
                "Đã tự tạo TKB tuần %s cấp %s (#%s)",
                weekly.week_start,
                weekly.school_level,
                weekly.id,
            )
        db.commit()
        return len(created)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    engine = get_engine()
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True
        log.info("Nhận lệnh dừng, sẽ thoát sau lượt đang chạy")

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    with Session(engine) as db:
        stale = recover_stale(db)
    if stale:
        log.warning("Đánh dấu lỗi %s lượt xếp bị dừng giữa chừng", stale)
    log.info("Worker bộ xếp TKB đã chạy, chờ lượt xếp mới…")
    next_weekly = 0.0
    while not stopping:
        try:
            if time.monotonic() >= next_weekly:
                next_weekly = time.monotonic() + WEEKLY_CHECK_SECONDS
                weekly_tick(engine)
            if work_once(engine) is None:
                time.sleep(settings.solver_poll_seconds)
        except Exception:  # noqa: BLE001 - mất kết nối CSDL tạm thời: thử lại
            log.error("Lỗi worker\n%s", traceback.format_exc())
            time.sleep(5)


if __name__ == "__main__":
    main()
