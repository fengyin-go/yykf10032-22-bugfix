"""配件管理领域服务：列表按库存流水核定可用余量，领用与补充都落到库存流水。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.inventory import (
    available_qty,
    ensure_opening_balance,
    part_batches,
    restock_part,
    stock_snapshot,
)
from app.store import store


class SparePartService(BaseModuleService):
    MODULE = "spare_part"
    ENTITY = "配件"
    OPERATION_TERM = "领用配件"
    LIST_FIELDS = ["配件编号", "配件名称", "配件批次", "适用设备", "现有数量", "可用数量", "安全余量", "存放位置", "最近盘点", "备注说明"]
    REQUIRED_FIELDS = ["配件编号", "配件名称", "适用设备"]
    STATUS_ORDER = ["草稿", "正常", "待补充", "已停用"]
    ACTION_RULES = {"领用配件": "正常", "申请补充": "待补充", "停用配件": "已停用"}
    NEGATIVE_ACTIONS = ["停用配件"]

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(**kwargs)
        enriched = []
        for row in rows:
            item = dict(row)
            code = str(item.get("配件编号", ""))
            item.setdefault("配件批次", str(item.get("配件批次", "")))
            item["可用数量"] = available_qty(code)
            item["批次明细"] = [
                {"配件批次": batch, "可用数量": available_qty(code, batch)}
                for batch in part_batches(code)
            ]
            enriched.append(item)
        return enriched, total

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        snapshot["stock"] = stock_snapshot()
        return snapshot

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """登记配件时忽略派生字段，并补记期初库存流水。"""
        cleaned = {
            key: value for key, value in values.items()
            if key in self.LIST_FIELDS and key not in ("可用数量", "批次明细")
        }
        code = str(cleaned.get("配件编号", "") or "").strip()
        if code and not str(cleaned.get("配件批次", "") or "").strip():
            cleaned["配件批次"] = f"BATCH-{code}"
        entry, missing = super().create_entry(cleaned)
        if entry is not None:
            entry.pop("可用数量", None)
            ensure_opening_balance(entry)
        return entry, missing

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 补充库存按流水入库，不再直接改现有数量。
        if action == "申请补充":
            return super().run_action(entry_id, action)
        return super().run_action(entry_id, action)

    def restock(self, entry_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        part = store.find(self.MODULE, entry_id)
        if part is not None:
            ensure_opening_balance(part)
        return restock_part(entry_id, values)
