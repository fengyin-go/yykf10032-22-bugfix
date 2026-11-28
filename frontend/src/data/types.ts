/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
  /** 登记表单展示的字段，缺省用 fields；用于隐藏流水号/时间等派生字段。 */
  createFields?: string[]
  /** 登记表单必填字段，缺省全部必填。 */
  requiredFields?: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: Record<string, unknown> | null
}

export type RequisitionLine = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  领料单号: string
  维修单: string
  配件编号: string
  配件名称: string
  配件批次: string
  领用数量: number
  已发数量: number
  登记时间: string
  登记人: string
  确认人: string
  过账时间: string
  备注说明: string
  可领数量?: number
}

export type StockLedgerRow = {
  id: number
  status: string
  流水号: string
  配件编号: string
  配件名称: string
  配件批次: string
  业务类型: string
  变动数量: number
  结存数量: number
  维修单: string
  领料单: string
  经办时间: string
  经办人: string
  备注说明: string
}

export type RepairDetail = {
  repair: EntryRow
  领料明细: RequisitionLine[]
  库存流水: StockLedgerRow[]
  结单状态: string
  closed: boolean
  扣减数量: number
  结单时间: string
}

export type BatchAvailability = {
  配件编号?: string
  配件名称?: string
  配件批次: string
  可用数量: number
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
