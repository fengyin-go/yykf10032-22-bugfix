"""配件领料与库存过账领域逻辑。

库存只认「库存流水」：每一笔入库/出库都写成一条 stock_ledger，
配件可用余量由流水的变动数量累计得出，不再直接改一个孤立的数量字段。

关键约束：
- 领料明细必须分清「配件编号 + 配件批次 + 领用数量」；
- 未经班组确认的领料明细，完工时不得提前扣减库存；
- 一次完工涉及多条明细时整笔原子过账，任一项不足则一条都不扣；
- 完工重试/并发汇报按领料单号幂等，同一明细只生成一条领用流水。
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from app.store import store

# 内存仓库的并发保护：两次完工汇报可能同时到达，必须串行完成「校验 + 写流水」。
_LEDGER_LOCK = threading.RLock()

LEDGER_MODULE = "stock_ledger"
REQUISITION_MODULE = "spare_requisition"

# 会占用库存的业务类型（变动数量为负）
OUTBOUND_TYPES = ("维修领用",)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def find_part(part_code: str) -> dict[str, Any] | None:
    """按配件编号查找配件主数据。"""
    code = str(part_code or "").strip()
    if not code:
        return None
    for row in store.rows("spare_part"):
        if str(row.get("配件编号", "")).strip() == code:
            return row
    return None


def part_batches(part_code: str) -> list[str]:
    """返回某配件在流水里出现过的批次，供领料登记选择。"""
    batches: list[str] = []
    for row in store.rows(LEDGER_MODULE):
        if str(row.get("配件编号", "")) == str(part_code) and \
                str(row.get("配件批次", "")) not in batches:
            batches.append(str(row.get("配件批次", "")))
    part = find_part(part_code)
    if part is not None:
        batch = str(part.get("配件批次", ""))
        if batch and batch not in batches:
            batches.insert(0, batch)
    return batches


def _ledger_for_part(part_code: str) -> list[dict[str, Any]]:
    return [
        row for row in store.rows(LEDGER_MODULE)
        if str(row.get("配件编号", "")) == str(part_code)
    ]


def ensure_opening_balance(part: dict[str, Any]) -> None:
    """历史/新建配件没有流水时，用当前现有数量补一条期初结存。

    这样之后所有可用量都能统一从流水累计，不会出现「有库存但没有流水」的口径。
    """
    code = str(part.get("配件编号", ""))
    if not code or _ledger_for_part(code):
        return
    ledger_rows = store.rows(LEDGER_MODULE)
    qty = int(part.get("现有数量", 0) or 0)
    batch = str(part.get("配件批次", ""))
    ledger_rows.append({
        "id": _next_id(ledger_rows),
        "status": "已过账",
        "pending": False,
        "abnormal": False,
        "流水号": f"STK-OPEN-{code}",
        "配件编号": code,
        "配件名称": str(part.get("配件名称", "")),
        "配件批次": batch,
        "业务类型": "期初结存",
        "变动数量": qty,
        "结存数量": qty,
        "维修单": "",
        "领料单": "",
        "经办时间": _today(),
        "经办人": "系统",
        "备注说明": "补记期初库存",
    })


def available_qty(part_code: str, batch: str | None = None) -> int:
    """按库存流水核定可用余量；不传批次时汇总该配件所有批次。"""
    rows = _ledger_for_part(part_code)
    if batch:
        rows = [row for row in rows if str(row.get("配件批次", "")) == str(batch)]
    if not rows:
        part = find_part(part_code)
        if part is None:
            return 0
        # 没有流水的历史数据退回主数据数量，首次变更时 ensure_opening_balance 会补齐。
        if batch and str(part.get("配件批次", "")) != str(batch):
            return 0
        return max(int(part.get("现有数量", 0) or 0), 0)
    return sum(int(row.get("变动数量", 0) or 0) for row in rows)


def stock_snapshot() -> list[dict[str, Any]]:
    """返回各配件按批次汇总的可用量，供配件管理/详情页核对。"""
    snapshot: list[dict[str, Any]] = []
    for part in store.rows("spare_part"):
        code = str(part.get("配件编号", ""))
        batches = part_batches(code) or [str(part.get("配件批次", ""))]
        for batch in batches:
            snapshot.append({
                "配件编号": code,
                "配件名称": str(part.get("配件名称", "")),
                "配件批次": batch,
                "可用数量": available_qty(code, batch),
                "安全余量": part.get("安全余量", 0),
                "存放位置": part.get("存放位置", ""),
            })
    return snapshot


def _sync_part(part: dict[str, Any]) -> None:
    """把配件主数据的现有数量与库存流水对齐。"""
    code = str(part.get("配件编号", ""))
    qty = max(available_qty(code), 0)
    part["现有数量"] = qty
    try:
        safety = int(part.get("安全余量", 0) or 0)
    except (TypeError, ValueError):
        safety = 0
    part["pending"] = qty <= safety
    if str(part.get("status", "")) != "已停用":
        part["status"] = "待补充" if qty <= safety else "正常"


def _requisition_number(repair_id: int, rows: list[dict[str, Any]]) -> str:
    seq = sum(1 for row in rows if str(row.get("维修单")) == str(repair_id)) + 1
    return f"LY-{int(repair_id):04d}-{seq:02d}"


def _repair_lines(repair_id: int) -> list[dict[str, Any]]:
    return [
        row for row in store.rows(REQUISITION_MODULE)
        if str(row.get("维修单", "")) == str(repair_id)
        and str(row.get("status", "")) != "已驳回"
    ]


def _pick(values: dict[str, Any], *keys: str) -> str:
    for key in keys:
        if key in values and str(values.get(key, "") or "").strip():
            return str(values.get(key)).strip()
    return ""


def register_requisition(
    repair_id: int,
    values: dict[str, Any],
    *,
    operator: str = "维修班组",
) -> tuple[dict[str, Any] | None, str]:
    """登记一条领料明细（待班组确认，不立即扣库存）。

    同一维修单重复提交完全相同的「配件 + 批次 + 数量」时，返回原明细，
    保证后续只产生一笔库存流水。
    """
    if store.find("repair_order", int(repair_id)) is None:
        return None, f"维修单 {repair_id} 不存在或已归档"

    part_code = _pick(values, "配件编号", "配件", "part_code")
    part = find_part(part_code)
    if part is None:
        return None, f"配件编号 {part_code or '（空）'} 不存在，请先在配件管理登记"

    batch = _pick(values, "配件批次", "批次", "batch") or str(part.get("配件批次", ""))
    if not batch:
        return None, "领料明细缺少配件批次"
    known_batches = part_batches(part_code)
    if known_batches and batch not in known_batches:
        return None, (
            f"配件 {part_code} 没有批次 {batch}，可选批次：{'、'.join(known_batches)}"
        )

    raw_qty = _pick(values, "领用数量", "用量", "数量", "quantity")
    try:
        qty = int(raw_qty)
    except (TypeError, ValueError):
        return None, "领用数量必须是正整数"
    if qty <= 0:
        return None, "领用数量必须大于 0"

    remark = _pick(values, "备注说明", "备注")

    with _LEDGER_LOCK:
        rows = store.rows(REQUISITION_MODULE)
        # 重复提交本次用料：同配件、同批次、同数量，沿用原明细（含已过账的）。
        for row in rows:
            if str(row.get("维修单")) == str(repair_id) and \
                    str(row.get("配件编号")) == part_code and \
                    str(row.get("配件批次")) == batch and \
                    int(row.get("领用数量", 0) or 0) == qty and \
                    str(row.get("status")) in ("待确认", "已确认", "已过账"):
                return row, f"已存在相同领料明细 {row.get('领料单号')}，未重复登记"

        # 已结单的维修单不再接受新的用料，避免出现「已结单但又有未过账明细」。
        order = store.find("repair_order", int(repair_id))
        if order is not None:
            already_posted = any(
                str(row.get("维修单")) == str(repair_id)
                and str(row.get("status")) == "已过账"
                for row in rows
            )
            if already_posted and (
                str(order.get("结单状态")) == "已结单"
                or str(order.get("status")) == "已完工"
            ):
                return None, (
                    f"维修单 {repair_id} 已完工结单，不能追加新的领料明细；"
                    "重复提交本次用料会沿用原领料单，不会重复扣减"
                )

        entry = {
            "id": _next_id(rows),
            "status": "待确认",
            "pending": True,
            "abnormal": False,
            "领料单号": _requisition_number(int(repair_id), rows),
            "维修单": str(repair_id),
            "配件编号": part_code,
            "配件名称": str(part.get("配件名称", "")),
            "配件批次": batch,
            "领用数量": qty,
            "已发数量": 0,
            "登记时间": _now(),
            "登记人": operator,
            "确认时间": "",
            "确认人": "",
            "过账时间": "",
            "备注说明": remark,
        }
        rows.append(entry)
        return entry, f"领料明细 {entry['领料单号']} 已登记，待班组确认"


def confirm_requisition(
    repair_id: int,
    requisition_id: int,
    *,
    operator: str = "维修班组",
) -> tuple[dict[str, Any] | None, str]:
    """班组确认领料明细；只校验可用量，不在此处扣减库存。"""
    line = store.find(REQUISITION_MODULE, int(requisition_id))
    if line is None or str(line.get("维修单")) != str(repair_id):
        return None, f"领料明细 {requisition_id} 不属于维修单 {repair_id}"
    if str(line.get("status")) == "已过账":
        return line, f"领料明细 {line.get('领料单号')} 已过账，无需重复确认"
    if str(line.get("status")) != "待确认":
        return None, f"领料明细当前状态为「{line.get('status')}」，不能确认"

    part_code = str(line.get("配件编号", ""))
    batch = str(line.get("配件批次", ""))
    qty = int(line.get("领用数量", 0) or 0)
    with _LEDGER_LOCK:
        part = find_part(part_code)
        if part is not None:
            ensure_opening_balance(part)
        # 确认只代表班组认可「实际用了什么」，库存是否够在整笔过账时统一校验，
        # 这样两条明细一条够、一条不够时不会提前扣掉够的那条。
        available = available_qty(part_code, batch)
        line["status"] = "已确认"
        line["pending"] = True
        line["确认时间"] = _now()
        line["确认人"] = operator
        if available < qty:
            return line, (
                f"领料明细 {line.get('领料单号')} 已确认，但配件 {part_code}"
                f"（批次 {batch}）可用 {available} 不足 {qty}，完工前需补足库存"
            )
        return line, f"领料明细 {line.get('领料单号')} 已确认"


def reject_requisition(
    repair_id: int,
    requisition_id: int,
    *,
    operator: str = "维修班组",
    remark: str = "",
) -> tuple[dict[str, Any] | None, str]:
    line = store.find(REQUISITION_MODULE, int(requisition_id))
    if line is None or str(line.get("维修单")) != str(repair_id):
        return None, f"领料明细 {requisition_id} 不属于维修单 {repair_id}"
    if str(line.get("status")) == "已过账":
        return None, "已过账的领料明细不能驳回"
    line["status"] = "已驳回"
    line["pending"] = False
    line["确认时间"] = _now()
    line["确认人"] = operator
    if remark:
        line["备注说明"] = remark
    return line, f"领料明细 {line.get('领料单号')} 已驳回"


def post_materials(
    repair_id: int,
    *,
    operator: str = "维修班组",
) -> dict[str, Any]:
    """按已确认的领料明细整笔过账，生成库存流水。

    返回结构：
        ok: 是否成功
        message: 可直接展示的说明
        posted: 本次新生成的流水
        existing: 此前已生成（重试/并发时查回）的流水
        shortages: 库存不足的明细
    """
    repair_id = int(repair_id)
    with _LEDGER_LOCK:
        lines = _repair_lines(repair_id)
        unconfirmed = [line for line in lines if str(line.get("status")) == "待确认"]
        if unconfirmed:
            numbers = "、".join(str(line.get("领料单号")) for line in unconfirmed)
            return {
                "ok": False,
                "message": f"领料明细 {numbers} 尚未确认，完工不能提前扣减库存",
                "posted": [],
                "existing": [],
                "shortages": [],
            }

        pending = [line for line in lines if str(line.get("status")) == "已确认"]
        posted_lines = [line for line in lines if str(line.get("status")) == "已过账"]
        if not lines:
            return {
                "ok": True,
                "message": "本维修单没有领料明细，无需扣减库存",
                "posted": [],
                "existing": [],
                "shortages": [],
                "lines": [],
            }

        # 历史数据可能有库存主数据但没有流水，先补期初结存再算可用量。
        for line in pending + posted_lines:
            part = find_part(str(line.get("配件编号", "")))
            if part is not None:
                ensure_opening_balance(part)

        # 先按「配件 + 批次」汇总校验，任一项不足则整笔不过账。
        required: dict[tuple[str, str], int] = {}
        for line in pending:
            key = (str(line.get("配件编号", "")), str(line.get("配件批次", "")))
            required[key] = required.get(key, 0) + int(line.get("领用数量", 0) or 0)

        shortages: list[dict[str, Any]] = []
        for (part_code, batch), qty in required.items():
            available = available_qty(part_code, batch)
            if available < qty:
                part = find_part(part_code)
                shortages.append({
                    "配件编号": part_code,
                    "配件名称": str(part.get("配件名称", "")) if part else "",
                    "配件批次": batch,
                    "需求数量": qty,
                    "可用数量": available,
                    "缺口": qty - available,
                })
        if shortages:
            detail = "；".join(
                f"{item['配件名称'] or item['配件编号']}（批次 {item['配件批次']}）"
                f"需 {item['需求数量']}、余 {item['可用数量']}，缺 {item['缺口']}"
                for item in shortages
            )
            return {
                "ok": False,
                "message": f"整笔完工未过账：{detail}。请补足库存后重新完工汇报",
                "posted": [],
                "existing": [],
                "shortages": shortages,
            }

        ledger_rows = store.rows(LEDGER_MODULE)
        posted: list[dict[str, Any]] = []
        existing: list[dict[str, Any]] = []
        touched_codes: set[str] = set()
        now = _now()

        # 本次明细此前已过账（如首份完工回执在途）：直接查回原流水，不重复扣减。
        for line in posted_lines:
            req_no = str(line.get("领料单号", ""))
            existing.extend(
                row for row in ledger_rows
                if str(row.get("领料单")) == req_no
                and str(row.get("业务类型")) in OUTBOUND_TYPES
            )

        for line in sorted(pending, key=lambda row: int(row.get("id", 0))):
            part_code = str(line.get("配件编号", ""))
            batch = str(line.get("配件批次", ""))
            qty = int(line.get("领用数量", 0) or 0)
            req_no = str(line.get("领料单号", ""))

            # 幂等保护：同一领料单已经生成过领用流水时直接复用。
            duplicate = [
                row for row in ledger_rows
                if str(row.get("领料单")) == req_no
                and str(row.get("业务类型")) in OUTBOUND_TYPES
            ]
            if duplicate:
                line["status"] = "已过账"
                line["已发数量"] = qty
                line["pending"] = False
                existing.extend(duplicate)
                continue

            before = available_qty(part_code, batch)
            after = before - qty
            part = find_part(part_code)
            entry = {
                "id": _next_id(ledger_rows),
                "status": "已过账",
                "pending": False,
                "abnormal": False,
                "流水号": f"STK-OUT-{_next_id(ledger_rows):06d}",
                "配件编号": part_code,
                "配件名称": str(part.get("配件名称", "")) if part else str(line.get("配件名称", "")),
                "配件批次": batch,
                "业务类型": "维修领用",
                "变动数量": -qty,
                "结存数量": after,
                "维修单": str(repair_id),
                "领料单": req_no,
                "经办时间": now,
                "经办人": operator,
                "备注说明": f"维修单 {repair_id} 完工按确认领料明细过账",
            }
            ledger_rows.append(entry)
            posted.append(entry)

            line["status"] = "已过账"
            line["已发数量"] = qty
            line["pending"] = False
            line["过账时间"] = now
            touched_codes.add(part_code)

        # 已过账的明细也纳入同步，保证配件主数据与流水口径一致。
        for line in posted_lines:
            touched_codes.add(str(line.get("配件编号", "")))
        for code in touched_codes:
            part = find_part(code)
            if part is not None:
                _sync_part(part)

        return {
            "ok": True,
            "message": (
                f"已按 {len(posted)} 条确认领料明细过账"
                if posted else "本次用料此前已过账，沿用原库存流水"
            ),
            "posted": posted,
            "existing": existing,
            "shortages": [],
            "lines": lines,
        }


def restock_part(
    part_id: int,
    values: dict[str, Any] | None = None,
    *,
    operator: str = "维修班组",
) -> tuple[dict[str, Any] | None, str]:
    """配件采购/补充入库：写一条正数库存流水并同步可用余量。"""
    values = values or {}
    part = store.find("spare_part", int(part_id))
    if part is None:
        return None, f"配件 {part_id} 不存在或已归档"

    raw_qty = values.get("数量", values.get("补充数量", values.get("领用数量", "")))
    try:
        qty = int(str(raw_qty).strip())
    except (TypeError, ValueError):
        return None, "补充数量必须是正整数"
    if qty <= 0:
        return None, "补充数量必须大于 0"

    batch = str(values.get("配件批次", "") or "").strip() or str(part.get("配件批次", ""))
    if not batch:
        return None, "补充入库缺少配件批次"

    with _LEDGER_LOCK:
        ensure_opening_balance(part)
        before = available_qty(str(part.get("配件编号", "")), batch)
        after = before + qty
        ledger_rows = store.rows(LEDGER_MODULE)
        entry = {
            "id": _next_id(ledger_rows),
            "status": "已过账",
            "pending": False,
            "abnormal": False,
            "流水号": f"STK-IN-{_next_id(ledger_rows):06d}",
            "配件编号": str(part.get("配件编号", "")),
            "配件名称": str(part.get("配件名称", "")),
            "配件批次": batch,
            "业务类型": "采购入库",
            "变动数量": qty,
            "结存数量": after,
            "维修单": "",
            "领料单": "",
            "经办时间": _now(),
            "经办人": operator,
            "备注说明": str(values.get("备注说明", "") or "采购补充库存"),
        }
        ledger_rows.append(entry)
        _sync_part(part)
        return part, (
            f"配件 {part.get('配件名称')}（批次 {batch}）已补充 {qty}，"
            f"当前可用 {available_qty(str(part.get('配件编号', '')), batch)}"
        )


def repair_closure(repair_id: int) -> dict[str, Any]:
    """查询维修单是否已经结单，并查回本次用料对应的库存流水。"""
    repair_id = int(repair_id)
    order = store.find("repair_order", repair_id)
    lines = [
        row for row in store.rows(REQUISITION_MODULE)
        if str(row.get("维修单")) == str(repair_id)
        and str(row.get("status")) != "已驳回"
    ]
    ledger = [
        row for row in store.rows(LEDGER_MODULE)
        if str(row.get("维修单")) == str(repair_id)
        and str(row.get("业务类型")) in OUTBOUND_TYPES
    ]

    all_posted = bool(lines) and all(
        str(line.get("status")) == "已过账" for line in lines
    )
    # 只要货已经扣减且明细全部过账，即使完工回执在途也视为已结单。
    closed = bool(
        order is not None
        and (
            str(order.get("status")) == "已完工"
            or str(order.get("结单状态")) == "已结单"
            or (all_posted and len(ledger) > 0)
        )
    )
    closed_at = str(order.get("结单时间", "")) if order else ""
    if not closed_at and closed:
        closed_at = (
            str(ledger[0].get("经办时间", "")) if ledger
            else str(order.get("实际完成", "") if order else "")
        )

    return {
        "维修单": repair_id,
        "结单状态": "已结单" if closed else "未结单",
        "closed": closed,
        "status": str(order.get("status", "")) if order else "",
        "结单时间": closed_at,
        "领料明细": lines,
        "库存流水": ledger,
        "扣减数量": sum(-int(row.get("变动数量", 0) or 0) for row in ledger),
    }


def requisition_lines(repair_id: int) -> list[dict[str, Any]]:
    return _repair_lines(int(repair_id))


def ledger_for_repair(repair_id: int) -> list[dict[str, Any]]:
    return [
        row for row in store.rows(LEDGER_MODULE)
        if str(row.get("维修单")) == str(repair_id)
    ]
