"""Chạy bộ xếp: dựng mô hình từ bộ điều kiện, tìm 2–3 phương án, chấm điểm từng phương án và
chẩn đoán khi không xếp được.

- Mỗi phương án phải đạt mọi điều kiện bắt buộc; điểm = % đạt có trọng số của điều kiện ưu tiên.
- Phương án sau buộc khác phương án trước ít nhất `min_diff` số tiết (không tính ô đã khóa).
- Không xếp được: chạy lại với điều kiện bắt buộc thành điểm phạt, điều kiện nào vẫn bị vi phạm
  là nhóm điều kiện xung đột cần nới.
- Có thể dừng giữa chừng (nút Dừng): giữ phương án tốt nhất đã tìm được.
"""

import math
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ortools.sat.python import cp_model

from app.solver.constraints.base import REGISTRY, ConstraintSpec
from app.solver.evaluate import Evaluation, evaluate, score
from app.solver.model import SolverModel
from app.solver.precheck import compute_domains
from app.solver.problem import Placed, Problem

Status = Literal["ok", "infeasible", "no_solution", "stopped"]
VARIANT_SHARES = {1: [1.0], 2: [0.6, 0.4], 3: [0.5, 0.25, 0.25]}
LOCKED_RELAX_WEIGHT = 5  # chẩn đoán: ưu tiên chỉ ra điều kiện thường trước điều kiện của Bộ


class Progress(Protocol):
    def report(self, fraction: float, message: str, data: dict[str, Any]) -> None: ...

    def should_stop(self) -> bool: ...


class _NoProgress:
    def report(self, fraction: float, message: str, data: dict[str, Any]) -> None:
        pass

    def should_stop(self) -> bool:
        return False


@dataclass
class SolveOptions:
    time_limit: float = 180.0
    variants: int = 3
    workers: int = 8
    min_diff: float = 0.1
    seed: int = 0
    diagnosis_limit: float = 60.0


@dataclass
class Variant:
    number: int
    placements: list[Placed]
    evaluations: list[Evaluation]
    score: float
    objective: float
    optimal: bool


@dataclass
class Diagnosis:
    """Điều kiện bắt buộc vẫn bị vi phạm khi bộ xếp được phép vi phạm (ít nhất có thể)."""

    items: list[tuple[int, Evaluation]] = field(default_factory=list)  # (vị trí điều kiện, chấm)
    found: bool = False  # tìm được lời giải nới lỏng


@dataclass
class SolveResult:
    status: Status
    variants: list[Variant]
    message: str
    diagnosis: Diagnosis | None = None
    stopped: bool = False
    stats: dict[str, Any] = field(default_factory=dict)


class _Callback(cp_model.CpSolverSolutionCallback):
    def __init__(self) -> None:
        super().__init__()
        self.solutions = 0
        self.best: float | None = None

    def on_solution_callback(self) -> None:
        self.solutions += 1
        self.best = self.ObjectiveValue()


def build_model(
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    domains: dict[int, set[int]],
    *,
    relax_required: bool = False,
) -> SolverModel:
    """Mô hình CP-SAT gồm đúng các điều kiện trong bộ (và chỉ chúng)."""
    model = SolverModel(problem, domains, relax_required=relax_required)
    for index, spec in enumerate(specs):
        model.spec_index[id(spec)] = index
    for spec in specs:
        if relax_required and not spec.is_required:
            continue
        plugin = REGISTRY.get(spec.type_code)
        if plugin is not None:
            plugin.apply(spec, model)
    terms = []
    for penalty in model.penalties:
        spec = specs[penalty.spec_index]
        if relax_required:
            weight = LOCKED_RELAX_WEIGHT if spec.locked else 1
        else:
            weight = max(spec.weight, 1)
        terms.append(weight * penalty.expr)
    if terms:
        model.cp.Minimize(sum(terms))
    return model


def extract(model: SolverModel, solver: cp_model.CpSolver) -> list[Placed]:
    """Các tiết đã xếp (kể cả TKB cấp khác giữ nguyên)."""
    problem = model.p
    result = list(problem.background)
    for (lesson_id, slot_id), var in model.x.items():
        if not solver.BooleanValue(var):
            continue
        lesson = problem.lesson[lesson_id]
        room: int | None = None
        if len(lesson.rooms) == 1:
            room = lesson.rooms[0]
        elif lesson.rooms:
            room = next(
                r
                for r in lesson.rooms
                if solver.BooleanValue(model.room_x[(lesson_id, slot_id, r)])
            )
        result.append(Placed(lesson.class_id, lesson.subject_id, lesson.teacher_id, room, slot_id))
    return result


class _Run:
    """Một lần chạy: chia thời gian, báo tiến độ, nhận lệnh dừng."""

    def __init__(self, options: SolveOptions, progress: Progress) -> None:
        self.options = options
        self.progress = progress
        self.started = time.monotonic()
        self.stopped = False
        self.phase = ""
        self.extra: dict[str, Any] = {}

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def remaining(self) -> float:
        return max(self.options.time_limit - self.elapsed(), 0.0)

    def report(self, callback: _Callback | None = None) -> None:
        total = max(self.options.time_limit, 1.0)
        data = {
            "elapsed": round(self.elapsed(), 1),
            "time_limit": self.options.time_limit,
            **self.extra,
        }
        if callback is not None:
            data["solutions"] = callback.solutions
            data["best_objective"] = callback.best
        self.progress.report(min(self.elapsed() / total, 0.99), self.phase, data)

    def solve(self, model: SolverModel, budget: float) -> tuple[int, cp_model.CpSolver]:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(budget, 1.0)
        solver.parameters.num_workers = self.options.workers
        solver.parameters.random_seed = self.options.seed
        callback = _Callback()
        done = threading.Event()

        def watch() -> None:
            while not done.wait(0.5):
                if not self.stopped and self.progress.should_stop():
                    self.stopped = True
                    solver.stop_search()
                self.report(callback)

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            status = solver.Solve(model.cp, callback)
        finally:
            done.set()
            watcher.join()
        self.report(callback)
        return status, solver


def solve(
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    options: SolveOptions | None = None,
    progress: Progress | None = None,
) -> SolveResult:
    options = options or SolveOptions()
    run = _Run(options, progress or _NoProgress())
    domains = compute_domains(problem, specs)
    model = build_model(problem, specs, domains)
    stats = {
        "lessons": sum(x.count for x in problem.lessons),
        "variables": len(model.x) + len(model.room_x),
        "constraints": len(model.cp.Proto().constraints),
    }
    count = max(1, min(options.variants, 3))
    shares = VARIANT_SHARES[count]
    variants: list[Variant] = []
    locked = {(x.lesson_id, x.slot_id) for x in problem.locked}
    message = ""

    for k in range(count):
        # Lệnh dừng có thể đến giữa hai phương án (bài nhỏ giải xong trước khi kịp kiểm tra)
        if run.stopped or run.progress.should_stop():
            run.stopped = True
            break
        run.phase = f"Đang tìm phương án {k + 1}/{count}"
        run.extra = {"variants_done": len(variants), "variants": count}
        budget = run.remaining() * shares[k] / sum(shares[k:])
        if k > 0 and budget < 1.0:
            break
        status, solver = run.solve(model, budget if k > 0 else max(budget, 1.0))
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            placements = extract(model, solver)
            evaluations = evaluate(problem, specs, placements, domains)
            variants.append(
                Variant(
                    number=len(variants) + 1,
                    placements=placements,
                    evaluations=evaluations,
                    score=score(specs, evaluations),
                    objective=solver.ObjectiveValue() if model.penalties else 0.0,
                    optimal=status == cp_model.OPTIMAL,
                )
            )
            # Phương án sau phải khác phương án này ít nhất min_diff số tiết (trừ ô đã khóa)
            chosen = [
                var
                for key, var in model.x.items()
                if key not in locked and solver.BooleanValue(var)
            ]
            if chosen and k + 1 < count:
                change = max(1, math.ceil(options.min_diff * len(chosen)))
                model.cp.Add(sum(chosen) <= len(chosen) - change)
                model.cp.ClearHints()
                for var in model.x.values():
                    model.cp.AddHint(var, 1 if solver.BooleanValue(var) else 0)
            continue
        if status == cp_model.MODEL_INVALID:  # pragma: no cover - lỗi lập trình plugin
            raise RuntimeError(f"Mô hình CP-SAT không hợp lệ: {model.cp.Validate()}")
        if variants:
            if status == cp_model.INFEASIBLE:
                message = f"Chỉ có {len(variants)} phương án đủ khác nhau."
            break
        # Phương án đầu tiên không tìm được
        if run.stopped:
            return SolveResult(
                "stopped", [], "Đã dừng trước khi tìm được phương án.", None, True, stats
            )
        run.phase = "Không xếp được – đang tìm điều kiện gây xung đột"
        diagnosis = diagnose(problem, specs, domains, options, run)
        if status == cp_model.INFEASIBLE:
            return SolveResult(
                "infeasible",
                [],
                "Không thể xếp: các điều kiện bắt buộc mâu thuẫn với nhau hoặc với dữ liệu.",
                diagnosis,
                run.stopped,
                stats,
            )
        text = "Chưa tìm được phương án trong thời gian cho phép."
        if diagnosis.found and not diagnosis.items:
            text += " Bài toán có thể xếp được: hãy tăng giới hạn thời gian rồi chạy lại."
        return SolveResult("no_solution", [], text, diagnosis, run.stopped, stats)

    run.phase = "Đã xong"
    run.report()
    if not variants:
        return SolveResult(
            "stopped", [], "Đã dừng trước khi tìm được phương án.", None, True, stats
        )
    if run.stopped:
        message = (message + " Đã dừng theo yêu cầu, giữ các phương án đã tìm được.").strip()
    return SolveResult("ok", variants, message, None, run.stopped, stats)


def diagnose(
    problem: Problem,
    specs: Sequence[ConstraintSpec],
    domains: dict[int, set[int]],
    options: SolveOptions,
    run: _Run | None = None,
) -> Diagnosis:
    """Nới mọi điều kiện bắt buộc thành điểm phạt rồi tìm cách vi phạm ít nhất: điều kiện nào
    vẫn bị vi phạm là nguyên nhân không xếp được."""
    run = run or _Run(options, _NoProgress())
    # Ô bị cấm bởi điều kiện bắt buộc cũng được mở lại để tìm ra điều kiện gây xung đột
    open_domains = {x.id: {s.id for s in problem.slots_of(x.class_id)} for x in problem.lessons}
    model = build_model(problem, specs, open_domains, relax_required=True)
    budget = min(options.diagnosis_limit, max(15.0, options.time_limit * 0.3))
    status, solver = run.solve(model, budget)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return Diagnosis()
    placements = extract(model, solver)
    evaluations = evaluate(problem, specs, placements, domains)
    items = [
        (i, ev)
        for i, (spec, ev) in enumerate(zip(specs, evaluations, strict=True))
        if spec.is_required and ev.violated > 0
    ]
    return Diagnosis(items=items, found=True)
