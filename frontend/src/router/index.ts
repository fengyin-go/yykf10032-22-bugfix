import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import RepairOrderDetail from '@/views/RepairOrderDetail.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 维修单详情：领料登记、确认、完工过账与库存流水核对
    { path: '/repair_order/:repairId', name: 'repair-order-detail', component: RepairOrderDetail, props: true },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
