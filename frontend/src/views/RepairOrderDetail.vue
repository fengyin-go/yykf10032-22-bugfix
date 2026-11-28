<template>
  <section class="page repair-detail" data-testid="repair-order-detail" :data-repair-id="repairId">
    <header class="page-head">
      <div>
        <h2>维修单 #{{ repairId }} · 用料过账</h2>
        <p class="page-desc">
          完工按班组实际确认的领料明细扣减库存，库存流水是配件可用余量的唯一凭证。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/repair_order">返回维修派单</RouterLink>
        <button class="btn" type="button" data-testid="accept-order" @click="runOrderAction('接单维修')">
          接单维修
        </button>
        <button class="btn primary" type="button" data-testid="complete-repair" :disabled="busy" @click="runOrderAction('完工汇报')">
          完工汇报
        </button>
      </div>
    </header>

    <p v-if="message" class="notice" data-testid="action-message">{{ message }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="action-error">{{ errorMessage }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">工单状态</span>
        <strong class="stat-value" data-testid="repair-status">{{ detail?.repair?.status ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">结单状态</span>
        <strong class="stat-value" :data-testid="'closure-status'" :data-closed="detail?.closed ? 'true' : 'false'">
          {{ detail?.结单状态 ?? '未结单' }}
        </strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已扣减数量</span>
        <strong class="stat-value" data-testid="posted-quantity">{{ detail?.扣减数量 ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">库存流水笔数</span>
        <strong class="stat-value" data-testid="ledger-count">{{ detail?.库存流水?.length ?? 0 }}</strong>
      </article>
    </div>

    <p v-if="detail && detail.结单状态 === '已结单' && detail.repair?.status !== '已完工'" class="notice" data-testid="inflight-notice">
      本次用料已扣减库存并结单，首份完工回执可能仍在途中；再次汇报只会查回原流水，不会重复扣减。
    </p>

    <section class="panel" data-testid="requisition-panel">
      <h3>领料登记</h3>
      <p class="panel-hint">先登记实际用到的配件批次与领用数量，班组确认后，完工才会整笔扣减库存。</p>
      <form class="filter-bar" @submit.prevent="submitRequisition">
        <label class="filter-item">
          <span>配件</span>
          <select v-model="form.配件编号" data-testid="requisition-part" required @change="onPartChange">
            <option value="">请选择配件</option>
            <option v-for="part in parts" :key="String(part.id)" :value="String(part.配件编号)">
              {{ part.配件编号 }} · {{ part.配件名称 }}（现有 {{ part.现有数量 }}）
            </option>
          </select>
        </label>
        <label class="filter-item">
          <span>配件批次</span>
          <select v-model="form.配件批次" data-testid="requisition-batch" required>
            <option value="">请选择批次</option>
            <option v-for="batch in batches" :key="batch.配件批次" :value="batch.配件批次">
              {{ batch.配件批次 }}（可用 {{ batch.可用数量 }}）
            </option>
          </select>
        </label>
        <label class="filter-item">
          <span>领用数量</span>
          <input v-model="form.领用数量" data-testid="requisition-quantity" type="number" min="1" required />
        </label>
        <label class="filter-item">
          <span>备注说明</span>
          <input v-model="form.备注说明" data-testid="requisition-remark" placeholder="可不填" />
        </label>
        <button class="btn primary" type="submit" data-testid="submit-requisition" :disabled="busy">
          登记领料
        </button>
      </form>

      <table class="data-table">
        <thead>
          <tr>
            <th>领料单号</th><th>配件编号</th><th>配件名称</th><th>配件批次</th>
            <th>领用数量</th><th>已发数量</th><th>状态</th><th>可领数量</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="line in detail?.领料明细 ?? []"
            :key="line.id"
            :data-testid="`requisition-row-${line.id}`"
            :data-status="line.status"
          >
            <td>{{ line.领料单号 }}</td>
            <td>{{ line.配件编号 }}</td>
            <td>{{ line.配件名称 }}</td>
            <td>{{ line.配件批次 }}</td>
            <td>{{ line.领用数量 }}</td>
            <td>{{ line.已发数量 }}</td>
            <td>{{ line.status }}</td>
            <td>{{ line.可领数量 ?? '—' }}</td>
            <td class="row-actions">
              <button
                v-if="line.status === '待确认'"
                class="link"
                type="button"
                :data-testid="`confirm-requisition-${line.id}`"
                @click="confirmLine(line.id)"
              >确认领料</button>
              <button
                v-if="line.status === '待确认'"
                class="link"
                type="button"
                :data-testid="`reject-requisition-${line.id}`"
                @click="rejectLine(line.id)"
              >驳回</button>
              <span v-if="line.status !== '待确认'">—</span>
            </td>
          </tr>
          <tr v-if="!(detail?.领料明细 ?? []).length">
            <td colspan="9" class="empty-state">本维修单还没有领料明细</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="panel" data-testid="stock-ledger-panel">
      <h3>库存流水</h3>
      <p class="panel-hint">本次完工确认的用料只生成一笔流水；重复汇报会查回原流水，不会重复扣减。</p>
      <table class="data-table">
        <thead>
          <tr>
            <th>流水号</th><th>配件编号</th><th>配件名称</th><th>配件批次</th>
            <th>业务类型</th><th>变动数量</th><th>结存数量</th><th>领料单</th><th>经办时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in detail?.库存流水 ?? []"
            :key="row.id"
            :data-testid="`ledger-row-${row.id}`"
            :data-ledger-no="row.流水号"
          >
            <td>{{ row.流水号 }}</td>
            <td>{{ row.配件编号 }}</td>
            <td>{{ row.配件名称 }}</td>
            <td>{{ row.配件批次 }}</td>
            <td>{{ row.业务类型 }}</td>
            <td>{{ row.变动数量 }}</td>
            <td>{{ row.结存数量 }}</td>
            <td>{{ row.领料单 }}</td>
            <td>{{ row.经办时间 }}</td>
          </tr>
          <tr v-if="!(detail?.库存流水 ?? []).length">
            <td colspan="9" class="empty-state">本次完工尚未生成库存流水</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  confirmRequisition,
  listEntries,
  loadPartBatches,
  loadRepairDetail,
  registerRequisition,
  rejectRequisition,
  runAction,
} from '@/api/backend-service'
import type { BatchAvailability, EntryRow, RepairDetail } from '@/data/types'

const props = defineProps<{ repairId: string }>()
const repairId = Number(props.repairId)
const detail = ref<RepairDetail | null>(null)
const parts = ref<EntryRow[]>([])
const batches = ref<BatchAvailability[]>([])
const busy = ref(false)
const message = ref('')
const errorMessage = ref('')
const form = reactive({ 配件编号: '', 配件批次: '', 领用数量: '1', 备注说明: '' })

async function reload() {
  try {
    detail.value = await loadRepairDetail(repairId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '维修单详情读取失败'
  }
}

async function reloadParts() {
  try {
    const payload = await listEntries('spare_part')
    parts.value = payload.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '配件列表读取失败'
  }
}

async function onPartChange() {
  form.配件批次 = ''
  batches.value = []
  const part = parts.value.find((row) => String(row.配件编号) === form.配件编号)
  if (!part) return
  try {
    batches.value = await loadPartBatches(Number(part.id))
    if (batches.value.length === 1) form.配件批次 = batches.value[0].配件批次
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批次读取失败'
  }
}

async function submitRequisition() {
  busy.value = true
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await registerRequisition(repairId, { ...form })
    if (!result.ok) throw new Error(result.message)
    message.value = result.message
    form.领用数量 = '1'
    form.备注说明 = ''
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领料登记失败'
  } finally {
    busy.value = false
  }
}

async function confirmLine(lineId: number) {
  await act(() => confirmRequisition(repairId, lineId))
}

async function rejectLine(lineId: number) {
  await act(() => rejectRequisition(repairId, lineId))
}

async function runOrderAction(action: string) {
  busy.value = true
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await runAction('repair_order', repairId, action)
    if (!result.ok) throw new Error(result.message)
    message.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    busy.value = false
  }
}

async function act(runner: () => Promise<{ ok: boolean, message: string }>) {
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await runner()
    if (!result.ok) throw new Error(result.message)
    message.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

onMounted(async () => {
  await Promise.all([reload(), reloadParts()])
})
</script>
