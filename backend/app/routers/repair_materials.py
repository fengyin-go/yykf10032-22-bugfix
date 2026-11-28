"""维修派单用料接口：详情、领料登记/确认、完工过账与结单查询、库存流水、补货。

这些是维修派单与配件管理之间做「用料过账」的专用入口，
通用资源路由仍然负责列表和标准动作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult
from app.services.inventory import (
    available_qty,
    confirm_requisition,
    ledger_for_repair,
    part_batches,
    post_materials,
    register_requisition,
    reject_requisition,
    repair_closure,
    requisition_lines,
    restock_part,
    stock_snapshot,
)
from app.store import store

router = APIRouter(prefix="/api", tags=["维修用料"])


def _require_entry(module: str, entry_id: int) -> dict[str, Any]:
    entry = store.find(module, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{module} {entry_id} 不存在或已归档")
    return entry


def _repair_detail(repair_id: int) -> dict[str, Any]:
    order = _require_entry("repair_order", repair_id)
    closure = repair_closure(repair_id)
    return {
        "repair": order,
        "领料明细": requisition_lines(repair_id),
        "库存流水": ledger_for_repair(repair_id),
        **closure,
        "结单状态": closure["结单状态"],
    }


@router.get("/repair_order/{repair_id}/detail", response_model=dict)
def get_repair_detail(repair_id: int) -> dict[str, Any]:
    """维修派单详情：领料明细、库存流水、结单状态一屏核对。"""
    return _repair_detail(repair_id)


@router.get("/repair_order/{repair_id}/closure", response_model=dict)
def get_repair_closure(repair_id: int) -> dict[str, Any]:
    """班组核对维修单是否真的结单，并查回本次用料生成的流水。"""
    _require_entry("repair_order", repair_id)
    return repair_closure(repair_id)


@router.get("/repair_order/{repair_id}/requisitions", response_model=list[dict])
def list_repair_requisitions(repair_id: int) -> list[dict[str, Any]]:
    _require_entry("repair_order", repair_id)
    return requisition_lines(repair_id)


@router.post("/repair_order/{repair_id}/requisitions", response_model=ActionResult)
def create_repair_requisition(repair_id: int, payload: dict[str, Any]) -> ActionResult:
    """登记本次领料明细：配件编号、配件批次、领用数量逐项分清。"""
    values = payload.get("values", payload) if isinstance(payload, dict) else {}
    entry, message = register_requisition(repair_id, values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/repair_order/{repair_id}/requisitions/{requisition_id}/confirm", response_model=ActionResult)
def confirm_repair_requisition(
    repair_id: int, requisition_id: int, payload: dict[str, Any] | None = None,
) -> ActionResult:
    operator = str((payload or {}).get("operator", "维修班组"))
    entry, message = confirm_requisition(repair_id, requisition_id, operator=operator)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/repair_order/{repair_id}/requisitions/{requisition_id}/reject", response_model=ActionResult)
def reject_repair_requisition(
    repair_id: int, requisition_id: int, payload: dict[str, Any] | None = None,
) -> ActionResult:
    payload = payload or {}
    entry, message = reject_requisition(
        repair_id, requisition_id,
        operator=str(payload.get("operator", "维修班组")),
        remark=str(payload.get("remark", "")),
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/repair_order/{repair_id}/post-materials", response_model=ActionResult)
def post_repair_materials(repair_id: int, payload: dict[str, Any] | None = None) -> ActionResult:
    """仅过账不结单（供核对/重试）；正式完工仍走完工汇报动作。"""
    _require_entry("repair_order", repair_id)
    result = post_materials(repair_id)
    return ActionResult(
        ok=bool(result.get("ok")),
        message=str(result.get("message", "")),
        entry={"posted": result.get("posted", []), "existing": result.get("existing", []),
               "shortages": result.get("shortages", [])},
    )


@router.get("/repair_order/{repair_id}/ledger", response_model=list[dict])
def list_repair_ledger(repair_id: int) -> list[dict[str, Any]]:
    _require_entry("repair_order", repair_id)
    return ledger_for_repair(repair_id)


@router.get("/spare_part/{part_id}/batches", response_model=list[dict])
def list_part_batches(part_id: int) -> list[dict[str, Any]]:
    part = _require_entry("spare_part", part_id)
    code = str(part.get("配件编号", ""))
    return [
        {"配件批次": batch, "可用数量": available_qty(code, batch)}
        for batch in part_batches(code)
    ]


@router.post("/spare_part/{part_id}/restock", response_model=ActionResult)
def restock(part_id: int, payload: dict[str, Any] | None = None) -> ActionResult:
    """采购/补充入库：写正数库存流水，补足后才能继续完工。"""
    _require_entry("spare_part", part_id)
    values = payload or {}
    entry, message = restock_part(part_id, values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/stock/availability", response_model=list[dict])
def get_availability(part_code: str | None = Query(default=None)) -> list[dict[str, Any]]:
    snapshot = stock_snapshot()
    if part_code:
        snapshot = [item for item in snapshot if item["配件编号"] == part_code]
    return snapshot
