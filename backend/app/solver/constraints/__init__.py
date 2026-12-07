"""Các loại điều kiện xếp TKB. Mỗi file trong gói là một plugin, tự đăng ký khi được nạp."""

import importlib
import pkgutil

from app.solver.constraints.base import REGISTRY, ConstraintPlugin, ConstraintSpec, TimeMode

__all__ = ["REGISTRY", "ConstraintPlugin", "ConstraintSpec", "TimeMode", "get_plugin", "plugins"]


def _load_all() -> None:
    for module in pkgutil.iter_modules(__path__):
        if module.name != "base" and not module.name.startswith("_"):
            importlib.import_module(f"{__name__}.{module.name}")


_load_all()


def get_plugin(code: str) -> ConstraintPlugin | None:
    return REGISTRY.get(code)


def plugins() -> list[ConstraintPlugin]:
    """Các plugin theo thứ tự hiển thị."""
    return sorted(REGISTRY.values(), key=lambda p: (p.sort_order, p.code))
