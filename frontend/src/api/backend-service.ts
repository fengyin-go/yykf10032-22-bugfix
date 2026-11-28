import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  BatchAvailability,
  EntryRow,
  OverviewResult,
  PageResult,
  RepairDetail,
  RequisitionLine,
  StockLedgerRow,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ===== 维修用料过账 =====

export async function loadRepairDetail(repairId: number): Promise<RepairDetail> {
  const response = await request(`/api/repair_order/${repairId}/detail`)
  if (!response.ok) throw new Error('维修单详情读取失败')
  return await response.json()
}

export async function loadRepairClosure(repairId: number): Promise<RepairDetail> {
  const response = await request(`/api/repair_order/${repairId}/closure`)
  if (!response.ok) throw new Error('结单状态读取失败')
  return await response.json()
}

export async function registerRequisition(
  repairId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/repair_order/${repairId}/requisitions`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function confirmRequisition(
  repairId: number,
  requisitionId: number,
): Promise<ActionResult> {
  const response = await request(
    `/api/repair_order/${repairId}/requisitions/${requisitionId}/confirm`,
    { method: 'POST', body: JSON.stringify({ operator: '维修班组' }) },
  )
  return await response.json()
}

export async function rejectRequisition(
  repairId: number,
  requisitionId: number,
): Promise<ActionResult> {
  const response = await request(
    `/api/repair_order/${repairId}/requisitions/${requisitionId}/reject`,
    { method: 'POST', body: JSON.stringify({ operator: '维修班组' }) },
  )
  return await response.json()
}

export async function loadPartBatches(partId: number): Promise<BatchAvailability[]> {
  const response = await request(`/api/spare_part/${partId}/batches`)
  if (!response.ok) throw new Error('配件批次读取失败')
  return await response.json()
}

export async function restockPart(
  partId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/spare_part/${partId}/restock`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}

export type { RepairDetail, RequisitionLine, StockLedgerRow }
