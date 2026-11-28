"""领料登记服务：按维修单登记明细，分清配件批次与领用数量，支持班组确认。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.inventory import (
    available_qty,
    confirm_requisition,
    register_requisition,
    reject_requisition,
)


class SpareRequisitionService(BaseModuleService):
    MODULE = "spare_requisition"
    ENTITY = "领料明细"
    OPERATION_TERM = "登记领料"
    LIST_FIELDS = ["领料单号", "维修单", "配件编号", "配件名称", "配件批次", "领用数量", "已发数量", "登记时间", "登记人", "确认人", "过账时间", "备注说明"]
    REQUIRED_FIELDS = ["维修单", "配件编号", "配件批次", "领用数量"]
    STATUS_ORDER = ["待确认", "已确认", "已过账", "已驳回"]
    ACTION_RULES = {"确认领料": "已确认", "驳回领料": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回领料"]

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(**kwargs)
        enriched = []
        for row in rows:
            item = dict(row)
            item["可领数量"] = available_qty(
                str(item.get("配件编号", "")), str(item.get("配件批次", "")))
            enriched.append(item)
        return enriched, total

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """通用登记入口也走领料登记校验，避免出现没有单号/名称的残缺明细。"""
        repair_id = str(values.get("维修单", "") or "").strip()
        if not repair_id.isdigit():
            return None, ["维修单"]
        entry, message = register_requisition(int(repair_id), values)
        if entry is None:
            # 以「!」开头表示这是业务校验错误，路由层会原样展示。
            return None, [f"!{message}"]
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        repair_id = str(entry.get("维修单", ""))

        if action == "确认领料":
            return confirm_requisition(repair_id, entry_id)
        if action == "驳回领料":
            return reject_requisition(repair_id, entry_id)
        return super().run_action(entry_id, action)

    def register(self, repair_id: int, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        return register_requisition(repair_id, values)
