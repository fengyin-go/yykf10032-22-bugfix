"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.equipment import EquipmentService
from app.services.patrol_plan import PatrolPlanService
from app.services.patrol_task import PatrolTaskService
from app.services.check_result import CheckResultService
from app.services.fault_report import FaultReportService
from app.services.repair_order import RepairOrderService
from app.services.spare_part import SparePartService
from app.services.spare_requisition import SpareRequisitionService
from app.services.stock_ledger import StockLedgerService
from app.services.patrol_route import PatrolRouteService
from app.services.meter_reading import MeterReadingService
from app.services.calibration import CalibrationService
from app.services.safety_check import SafetyCheckService
from app.services.energy_usage import EnergyUsageService
from app.services.overtime_work import OvertimeWorkService
from app.services.tools_borrow import ToolsBorrowService
from app.services.external_repair import ExternalRepairService
from app.services.check_standard import CheckStandardService
from app.services.patrol_log import PatrolLogService
from app.services.training import TrainingService
from app.services.equip_transfer import EquipTransferService
from app.services.maintain_record import MaintainRecordService

SERVICES: dict[str, BaseModuleService] = {
    "equipment": EquipmentService(),
    "patrol_plan": PatrolPlanService(),
    "patrol_task": PatrolTaskService(),
    "check_result": CheckResultService(),
    "fault_report": FaultReportService(),
    "repair_order": RepairOrderService(),
    "spare_part": SparePartService(),
    "spare_requisition": SpareRequisitionService(),
    "stock_ledger": StockLedgerService(),
    "patrol_route": PatrolRouteService(),
    "meter_reading": MeterReadingService(),
    "calibration": CalibrationService(),
    "safety_check": SafetyCheckService(),
    "energy_usage": EnergyUsageService(),
    "overtime_work": OvertimeWorkService(),
    "tools_borrow": ToolsBorrowService(),
    "external_repair": ExternalRepairService(),
    "check_standard": CheckStandardService(),
    "patrol_log": PatrolLogService(),
    "training": TrainingService(),
    "equip_transfer": EquipTransferService(),
    "maintain_record": MaintainRecordService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
