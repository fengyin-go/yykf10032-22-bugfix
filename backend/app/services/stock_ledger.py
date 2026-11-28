"""库存流水服务：只读明细，所有配件增减的唯一凭证。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class StockLedgerService(BaseModuleService):
    MODULE = "stock_ledger"
    ENTITY = "库存流水"
    OPERATION_TERM = "过账"
    LIST_FIELDS = ["流水号", "配件编号", "配件名称", "配件批次", "业务类型", "变动数量", "结存数量", "维修单", "领料单", "经办时间", "经办人", "备注说明"]
    REQUIRED_FIELDS = ["配件编号", "配件批次", "变动数量"]
    STATUS_ORDER = ["已过账", "待过账"]
    ACTION_RULES = {}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, object]) -> tuple[dict[str, object] | None, list[str]]:
        # 库存流水只能由领料过账或采购入库产生，不开放直接登记。
        return None, ["库存流水由完工过账/采购入库自动生成，不支持直接登记"]
