<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">设备运维协作台</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">巡检员、设备主管和维修班组协同制定巡检计划、记录巡检结果、上报设备故障并跟踪维修进度。</span>
        <span class="head-user">当前值班：应用开发组</span>
      </header>
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts">
const navItems = [{ label: "运营概览", path: "/" }, { label: "设备台账", path: "/equipment" }, { label: "巡检计划", path: "/patrol_plan" }, { label: "巡检任务", path: "/patrol_task" }, { label: "巡检记录", path: "/check_result" }, { label: "故障上报", path: "/fault_report" }, { label: "维修派单", path: "/repair_order" }, { label: "配件管理", path: "/spare_part" }, { label: "领料登记", path: "/spare_requisition" }, { label: "库存流水", path: "/stock_ledger" }, { label: "巡检路线", path: "/patrol_route" }, { label: "仪表抄录", path: "/meter_reading" }, { label: "设备校准", path: "/calibration" }, { label: "安全检查", path: "/safety_check" }, { label: "能耗分析", path: "/energy_usage" }, { label: "加班管理", path: "/overtime_work" }, { label: "工具借用", path: "/tools_borrow" }, { label: "外委修理", path: "/external_repair" }, { label: "巡检标准", path: "/check_standard" }, { label: "值班日志", path: "/patrol_log" }, { label: "人员培训", path: "/training" }, { label: "设备调拨", path: "/equip_transfer" }, { label: "保养记录", path: "/maintain_record" }]
</script>
