"""业务路由汇总：通用资源路由 + 维修用料专用路由。"""
from __future__ import annotations

from app.routers import repair_materials, resource

ROUTERS = [repair_materials, resource]
