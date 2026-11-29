import { request } from './client'
import type {
  CandidateChecklist,
  DispatchTakeover,
  RefereeAuthorization,
  TakeoverResult,
  VacancyItem,
} from '@/data/types'

async function read<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok && response.status >= 500) throw new Error(fallback)
  return (await response.json()) as T
}

export async function listVacancies(includeFilled = false): Promise<VacancyItem[]> {
  const response = await request(`/api/referee-dispatch/vacancies?include_filled=${includeFilled}`)
  const payload = await read<{ items: VacancyItem[] }>(response, '值裁空岗读取失败')
  return payload.items || []
}

export async function getVacancy(scheduleId: number): Promise<VacancyItem> {
  const response = await request(`/api/referee-dispatch/vacancies/${scheduleId}`)
  const payload = await read<{ entry: VacancyItem }>(response, '值裁空岗读取失败')
  return payload.entry
}

export async function fetchCandidateChecklist(
  scheduleId: number,
  options: { includeBlocked?: boolean; project?: string; date?: string; region?: string; keyword?: string } = {},
): Promise<CandidateChecklist> {
  const query = new URLSearchParams()
  if (options.includeBlocked) query.set('include_blocked', 'true')
  if (options.project) query.set('project', options.project)
  if (options.date) query.set('date', options.date)
  if (options.region) query.set('region', options.region)
  if (options.keyword) query.set('keyword', options.keyword)
  const response = await request(
    `/api/referee-dispatch/vacancies/${scheduleId}/candidates?${query.toString()}`,
  )
  const payload = await read<{ entry: CandidateChecklist }>(response, '候补核对单读取失败')
  return payload.entry
}

export async function createTakeover(
  scheduleId: number,
  refereeId: number,
  remark?: string,
): Promise<TakeoverResult> {
  const response = await request('/api/referee-dispatch/takeovers', {
    method: 'POST',
    body: JSON.stringify({ schedule_id: scheduleId, referee_id: refereeId, remark }),
  })
  return await read<TakeoverResult>(response, '发起接管失败')
}

export async function listTakeovers(
  filters: { scheduleId?: number; referee?: string; status?: string } = {},
): Promise<DispatchTakeover[]> {
  const query = new URLSearchParams()
  if (filters.scheduleId) query.set('schedule_id', String(filters.scheduleId))
  if (filters.referee) query.set('referee', filters.referee)
  if (filters.status) query.set('status', filters.status)
  const response = await request(`/api/referee-dispatch/takeovers?${query.toString()}`)
  const payload = await read<{ items: DispatchTakeover[] }>(response, '接管单读取失败')
  return payload.items || []
}

export async function getTakeover(takeoverId: number): Promise<DispatchTakeover> {
  const response = await request(`/api/referee-dispatch/takeovers/${takeoverId}`)
  const payload = await read<{ entry: DispatchTakeover }>(response, '接管单读取失败')
  return payload.entry
}

export async function signTakeover(takeoverId: number, signer?: string): Promise<TakeoverResult> {
  const response = await request(`/api/referee-dispatch/takeovers/${takeoverId}/sign`, {
    method: 'POST',
    body: JSON.stringify({ signer }),
  })
  return await read<TakeoverResult>(response, '签认接管失败')
}

export async function cancelTakeover(takeoverId: number, reason?: string): Promise<TakeoverResult> {
  const response = await request(`/api/referee-dispatch/takeovers/${takeoverId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  })
  return await read<TakeoverResult>(response, '撤回接管失败')
}

export async function listAuthorizations(
  filters: { referee?: string; event?: string; status?: string } = {},
): Promise<RefereeAuthorization[]> {
  const query = new URLSearchParams()
  if (filters.referee) query.set('referee', filters.referee)
  if (filters.event) query.set('event', filters.event)
  if (filters.status) query.set('status', filters.status)
  const response = await request(`/api/referee-dispatch/authorizations?${query.toString()}`)
  const payload = await read<{ items: RefereeAuthorization[] }>(response, '值裁授权读取失败')
  return payload.items || []
}

export async function revokeAuthorization(
  authorizationId: number,
  reason?: string,
): Promise<TakeoverResult & { conflicts?: DispatchTakeover[] }> {
  const response = await request(
    `/api/referee-dispatch/authorizations/${authorizationId}/revoke`,
    { method: 'POST', body: JSON.stringify({ reason }) },
  )
  return await read<TakeoverResult & { conflicts?: DispatchTakeover[] }>(response, '撤销授权失败')
}
