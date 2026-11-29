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
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 值裁空岗候补核对与接管办理相关类型。 */
export type CandidateRow = {
  裁判id: number
  裁判姓名: string
  裁判级别: string
  擅长项目: string
  可值裁日期: string
  所属区域: string
  授权记录: number | null
  授权级别: string
  有效范围: string
  是否可接管: boolean
  拦截原因: string[]
}

export type DispatchTakeover = {
  id: number
  接管单号: string
  status: string
  关联赛程: number
  关联赛事: string
  轮次: string
  比赛日期: string
  比赛项目: string
  所属区域: string
  空岗岗位: string
  候选裁判: string
  选用级别: string
  有效范围: string
  授权级别: string
  发起时间: string
  签认时间: string
  失效时间: string
  失效通知: string
  未办结原因: string
  可完成?: boolean
  办理结果?: string
  选用时快照?: {
    选用级别: string
    有效范围: string
    授权级别: string
    选用时赛事: string
    选用时项目: string
    选用时区域: string
  }
}

export type VacancyItem = {
  赛程id: number
  关联赛事: string
  轮次: string
  比赛日期: string
  比赛项目: string
  所属区域: string
  空岗岗位: string
  对阵双方: string
  比赛场地: string
  裁判人员: string
  值裁空岗: boolean
  是否已补齐: boolean
  接班裁判: string
  接管单?: DispatchTakeover[]
  未办结接管?: DispatchTakeover[]
}

export type CandidateChecklist = {
  核对单: string
  赛程id: number
  关联赛事: string
  轮次: string
  比赛日期: string
  比赛项目: string
  所属区域: string
  空岗岗位: string
  筛选条件: { 项目资格: string; 可值裁日期: string; 区域: string }
  items: CandidateRow[]
  total: number
  可接管人数: number
  拦截人数: number
  接管单: DispatchTakeover[]
}

export type RefereeAuthorization = {
  id: number
  裁判姓名: string
  赛事: string
  比赛项目: string
  授权级别: string
  有效范围: string
  所属区域: string
  授权状态: string
  status: string
  撤销时间: string
}

export type TakeoverResult = {
  ok: boolean
  message: string
  entry: DispatchTakeover | RefereeAuthorization | null
}

