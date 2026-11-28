"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。

所有 Store 实例共享同一份底层表（模块级 ``_SHARED``）。这样即使测试里
``importlib.reload(app.store)`` 重建了单例，其他模块已经导入的 ``store``
仍然读写同一份库存，不会出现两套库存各扣各的。
"""
from __future__ import annotations

from typing import Any

from app.seed import SEED_ROWS

# 进程内共享的底层表；reload 时重新赋值即为整库重置。
_SHARED: dict[str, list[dict[str, Any]]] | None = None


def _fresh_tables() -> dict[str, list[dict[str, Any]]]:
    return {name: [dict(row) for row in rows] for name, rows in SEED_ROWS.items()}


class Store:
    def __init__(self) -> None:
        global _SHARED
        if _SHARED is None:
            _SHARED = _fresh_tables()

    @property
    def _tables(self) -> dict[str, list[dict[str, Any]]]:
        global _SHARED
        if _SHARED is None:
            _SHARED = _fresh_tables()
        return _SHARED

    @_tables.setter
    def _tables(self, value: dict[str, list[dict[str, Any]]]) -> None:
        global _SHARED
        _SHARED = value

    def reset(self) -> None:
        """按 SEED_ROWS 重置全部示例数据。"""
        self._tables = _fresh_tables()

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def overview(self) -> dict[str, object]:
        modules: list[dict[str, object]] = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append({
                "name": name,
                "created": len(rows),
                "pending": sum(1 for row in rows if row.get("pending")),
                "abnormal": sum(1 for row in rows if row.get("abnormal")),
            })
        cards = [
            {"label": "业务模块", "value": len(modules)},
            {"label": "今日新增", "value": sum(int(item["created"]) for item in modules)},
            {"label": "待处理", "value": sum(int(item["pending"]) for item in modules)},
            {"label": "异常量", "value": sum(int(item["abnormal"]) for item in modules)},
        ]
        return {"cards": cards, "modules": modules}


store = Store()
