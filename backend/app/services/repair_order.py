"""维修派单领域服务：完工按确认的领料明细过账配件，并联动故障状态。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.data_flow import run_all_flows_for_module
from app.services.inventory import post_materials, repair_closure


class RepairOrderService(BaseModuleService):
    MODULE = "repair_order"
    ENTITY = "维修单"
    OPERATION_TERM = "接单维修"
    LIST_FIELDS = ["关联故障", "维修班组", "维修人员", "派单时间", "预计完成", "实际完成", "维修费用", "备注说明", "结单状态"]
    REQUIRED_FIELDS = ["关联故障", "维修班组", "维修人员"]
    STATUS_ORDER = ["草稿", "待接单", "维修中", "已完工"]
    ACTION_RULES = {"接单维修": "维修中", "申请配件": "待接单", "完工汇报": "已完工"}
    NEGATIVE_ACTIONS = ["申请配件"]

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        """列表里的结单状态统一由库存流水与工单状态核定，避免回执在途时显示不一致。"""
        rows, total = super().list_entries(**kwargs)
        enriched = []
        for row in rows:
            item = dict(row)
            closure = repair_closure(int(item.get("id", 0)))
            item["结单状态"] = closure["结单状态"]
            if not item.get("结单时间"):
                item["结单时间"] = closure.get("结单时间", "")
            enriched.append(item)
        return enriched, total

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action != "完工汇报":
            return super().run_action(entry_id, action)

        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        # 已结单的维修单再次汇报：查回原流水，只确认结单、不再扣减。
        if str(entry.get("status")) == "已完工" or str(entry.get("结单状态")) == "已结单":
            closure = repair_closure(entry_id)
            existing = closure.get("库存流水", [])
            message = f"{self.ENTITY}已完工并结单，本次用料沿用原库存流水"
            if existing:
                message += f"（{len(existing)} 笔，扣减 {closure.get('扣减数量', 0)}）"
            return entry, message

        # 先按已确认领料明细整笔过账；未确认或库存不足时不允许结单。
        result = post_materials(entry_id)
        if not result.get("ok"):
            return None, str(result.get("message", "完工用料过账失败"))

        from datetime import datetime
        now = datetime.now()
        posted = result.get("posted") or []
        entry["status"] = "已完工"
        entry["pending"] = False
        entry["实际完成"] = entry.get("实际完成") or (
            str(posted[0].get("经办时间", ""))[:10] if posted else now.strftime("%Y-%m-%d")
        )
        entry["结单状态"] = "已结单"
        entry["结单时间"] = entry.get("结单时间") or (
            str(posted[0].get("经办时间", ""))[:19] if posted else now.strftime("%Y-%m-%d %H:%M:%S")
        )

        downstream = run_all_flows_for_module(self.MODULE, entry)
        message = "维修单已完工汇报"
        if result.get("posted"):
            message += f"，已按{len(result['posted'])}条确认领料明细扣减库存"
        elif result.get("existing"):
            message += f"，本次用料此前已过账，沿用{len(result['existing'])}笔原流水"
        elif not result.get("lines"):
            message += "，本单无领料明细"
        if downstream:
            message += f"，已联动触发{len(downstream)}条跨模块数据流"
        return entry, message
