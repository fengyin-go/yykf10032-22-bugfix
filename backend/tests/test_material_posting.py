"""维修完工用料过账回归测试：覆盖领料明细、批次、原子扣减、幂等与结单核对。"""
from __future__ import annotations

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.seed import SEED_ROWS as _ORIGINAL_SEED
from app.store import store


def _reset_store():
    store._tables = {
        name: [dict(row) for row in rows] for name, rows in _ORIGINAL_SEED.items()
    }


BEARING = "SPAR-0003"
BEARING_BATCH = "BATCH-BRG-2026A"
SEAL = "SPAR-0009"
SEAL_BATCH = "BATCH-OIL-2026A"


def _part(code: str) -> dict:
    return next(row for row in store.rows("spare_part") if row["配件编号"] == code)


def _qty(code: str) -> int:
    return int(_part(code)["现有数量"])


def _ledger(repair_id: int) -> list[dict]:
    return [row for row in store.rows("stock_ledger") if str(row.get("维修单")) == str(repair_id)]


def _register(repair_id: int, code: str, batch: str, qty: int) -> dict:
    from app.services import service_for
    entry, message = service_for("spare_requisition").register(
        repair_id, {"配件编号": code, "配件批次": batch, "领用数量": qty})
    assert entry is not None, message
    return entry


def _confirm(repair_id: int, line: dict) -> None:
    from app.services import service_for
    entry, message = service_for("spare_requisition").run_action(line["id"], "确认领料")
    assert entry is not None, message


class TestSeedStock:
    def test_inventory_is_7_bearings_and_1_seal(self):
        _reset_store()
        assert _qty(BEARING) == 7
        assert _qty(SEAL) == 1

    def test_available_quantity_comes_from_ledger(self):
        _reset_store()
        from app.services.inventory import available_qty
        assert available_qty(BEARING, BEARING_BATCH) == 7
        assert available_qty(SEAL, SEAL_BATCH) == 1


class TestRequisitionRegistration:
    def test_registration_records_batch_and_quantity(self):
        _reset_store()
        line = _register(3, BEARING, BEARING_BATCH, 2)
        assert line["配件批次"] == BEARING_BATCH
        assert int(line["领用数量"]) == 2
        assert line["status"] == "待确认"

    def test_unknown_batch_rejected(self):
        _reset_store()
        from app.services import service_for
        entry, message = service_for("spare_requisition").register(
            3, {"配件编号": BEARING, "配件批次": "BATCH-X", "领用数量": 1})
        assert entry is None
        assert BEARING_BATCH in message

    def test_duplicate_use_is_single_line(self):
        _reset_store()
        first = _register(3, BEARING, BEARING_BATCH, 2)
        second = _register(3, BEARING, BEARING_BATCH, 2)
        assert first["id"] == second["id"]
        assert len(store.rows("spare_requisition")) == 1


class TestNoEarlyDeduction:
    def test_unconfirmed_requisition_blocks_completion(self):
        _reset_store()
        _register(3, BEARING, BEARING_BATCH, 2)
        from app.services import service_for
        entry, message = service_for("repair_order").run_action(3, "完工汇报")
        assert entry is None
        assert "尚未确认" in message
        assert _qty(BEARING) == 7
        assert _ledger(3) == []


class TestAtomicPosting:
    def _prepare_two_line_order(self):
        bearing_line = _register(3, BEARING, BEARING_BATCH, 2)
        seal_line = _register(3, SEAL, SEAL_BATCH, 2)
        _confirm(3, bearing_line)
        _confirm(3, seal_line)
        return bearing_line, seal_line

    def test_shortage_blocks_entire_posting(self):
        _reset_store()
        self._prepare_two_line_order()
        from app.services import service_for
        entry, message = service_for("repair_order").run_action(3, "完工汇报")
        assert entry is None
        assert "油封" in message
        # 轴承够也不能只扣轴承
        assert _qty(BEARING) == 7
        assert _qty(SEAL) == 1
        assert _ledger(3) == []

    def test_restock_then_complete_deducts_both(self):
        _reset_store()
        self._prepare_two_line_order()
        from app.services import service_for
        part_service = service_for("spare_part")
        entry, message = part_service.restock(_part(SEAL)["id"], {"数量": 1})
        assert entry is not None, message

        repair, message = service_for("repair_order").run_action(3, "完工汇报")
        assert repair is not None, message
        assert repair["status"] == "已完工"
        assert _qty(BEARING) == 5
        assert _qty(SEAL) == 0
        ledger = _ledger(3)
        assert len(ledger) == 2
        assert {row["配件编号"] for row in ledger} == {BEARING, SEAL}
        assert sum(row["变动数量"] for row in ledger) == -4


class TestRepeatedCompletion:
    def test_repeat_completion_posts_single_ledger(self):
        _reset_store()
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        from app.services import service_for
        service = service_for("repair_order")
        assert service.run_action(3, "完工汇报")[0] is not None
        assert service.run_action(3, "完工汇报")[0] is not None
        assert len(_ledger(3)) == 1
        assert _qty(BEARING) == 5

    def test_concurrent_completion_posts_once(self):
        _reset_store()
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        from app.services import service_for
        service = service_for("repair_order")
        results = []

        def work():
            results.append(service.run_action(3, "完工汇报"))

        threads = [threading.Thread(target=work) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(_ledger(3)) == 1
        assert _qty(BEARING) == 5

    def test_inflight_receipt_retry_finds_original_ledger(self):
        _reset_store()
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        from app.services import service_for
        service = service_for("repair_order")
        service.run_action(3, "完工汇报")
        original = _ledger(3)[0]

        # 模拟首份完工回执未到：库存已扣，工单状态还是维修中。
        order = store.find("repair_order", 3)
        order["status"] = "维修中"
        order["结单状态"] = ""

        entry, message = service.run_action(3, "完工汇报")
        assert entry is not None, message
        assert entry["status"] == "已完工"
        assert len(_ledger(3)) == 1
        assert _ledger(3)[0]["流水号"] == original["流水号"]
        assert _qty(BEARING) == 5

    def test_closure_reports_closed_and_single_ledger(self):
        _reset_store()
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        from app.services import service_for
        from app.services.inventory import repair_closure
        service_for("repair_order").run_action(3, "完工汇报")
        closure = repair_closure(3)
        assert closure["结单状态"] == "已结单"
        assert closure["closed"] is True
        assert len(closure["库存流水"]) == 1
        assert closure["扣减数量"] == 2


class TestAvailabilityAfterPosting:
    def test_other_order_can_only_take_remaining(self):
        _reset_store()
        from app.services import service_for
        rq = service_for("spare_requisition")
        ro = service_for("repair_order")

        first = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, first)
        assert ro.run_action(3, "完工汇报")[0] is not None

        second = _register(6, BEARING, BEARING_BATCH, 6)
        _confirm(6, second)
        entry, message = ro.run_action(6, "完工汇报")
        assert entry is None
        assert "缺 1" in message
        assert _qty(BEARING) == 5
        assert _ledger(6) == []

    def test_spare_list_reports_available_from_ledger(self):
        _reset_store()
        from app.services import service_for
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        service_for("repair_order").run_action(3, "完工汇报")

        items, _ = service_for("spare_part").list_entries(page=1, size=100)
        bearing = next(row for row in items if row["配件编号"] == BEARING)
        assert bearing["可用数量"] == 5
        assert bearing["现有数量"] == 5
        batch = next(item for item in bearing["批次明细"] if item["配件批次"] == BEARING_BATCH)
        assert batch["可用数量"] == 5


class TestFaultsNotRegressed:
    def test_first_normal_spare_is_untouched(self):
        """旧缺陷：完工不应再扣「第一条正常配件」。"""
        _reset_store()
        first_normal = next(row for row in store.rows("spare_part") if row["status"] == "正常")
        code = first_normal["配件编号"]
        before = int(first_normal["现有数量"])
        line = _register(3, BEARING, BEARING_BATCH, 2)
        _confirm(3, line)
        from app.services import service_for
        service_for("repair_order").run_action(3, "完工汇报")
        assert _qty(code) == before
