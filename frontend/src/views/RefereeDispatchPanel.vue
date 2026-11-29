<template>
  <section class="dispatch-panel" data-testid="referee-dispatch-panel">
    <header class="dispatch-head">
      <div>
        <h3>值裁空岗候补核对</h3>
        <p class="page-desc">
          从比赛反向检索值裁空岗，按项目资格和可值裁日期筛选候补，由赛程经理发起接管。
          裁判签认接班前，赛程一直保留空岗。
        </p>
      </div>
      <button class="btn" type="button" data-testid="dispatch-refresh" @click="refreshAll">
        刷新空岗
      </button>
    </header>

    <p v-if="panelMessage" class="dispatch-message" data-testid="dispatch-message">
      {{ panelMessage }}
    </p>

    <details class="dispatch-section" open>
      <summary>值裁空岗（{{ vacancies.length }}）</summary>
      <table class="data-table">
        <thead>
          <tr>
            <th>比赛</th>
            <th>日期 / 项目</th>
            <th>空岗</th>
            <th>当前裁判</th>
            <th>接管情况</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="vacancy in vacancies"
            :key="vacancy.赛程id"
            :data-testid="`vacancy-${vacancy.赛程id}`"
          >
            <td>{{ vacancy.关联赛事 }} {{ vacancy.轮次 }}</td>
            <td>{{ vacancy.比赛日期 }} / {{ vacancy.比赛项目 }}</td>
            <td>{{ vacancy.空岗岗位 }}（{{ vacancy.所属区域 }}）</td>
            <td>{{ vacancy.裁判人员 || '—' }}</td>
            <td>
              <span v-if="vacancy.是否已补齐" class="tag ok">已由{{ vacancy.接班裁判 }}补齐</span>
              <span v-else class="tag warn">空岗未补齐</span>
              <div v-for="item in (vacancy.接管单 || [])" :key="item.id" class="takeover-line">
                #{{ item.id }} {{ item.候选裁判 }} · {{ item.status }}
                <span v-if="item.未办结原因" class="unsettled">（{{ item.未办结原因 }}）</span>
              </div>
            </td>
            <td>
              <button
                class="link"
                type="button"
                :data-testid="`open-checklist-${vacancy.赛程id}`"
                @click="openChecklist(vacancy.赛程id)"
              >
                候补核对
              </button>
            </td>
          </tr>
          <tr v-if="!vacancies.length">
            <td colspan="6" class="empty-state">当前没有未补齐的值裁空岗</td>
          </tr>
        </tbody>
      </table>
    </details>

    <details v-if="checklist" class="dispatch-section" open data-testid="candidate-checklist">
      <summary>{{ checklist.核对单 }}（可接管 {{ checklist.可接管人数 }} 人）</summary>
      <form class="filter-bar" @submit.prevent="loadChecklist(checklist.赛程id)">
        <label class="filter-item">
          <span>项目资格</span>
          <input v-model="filters.project" data-testid="checklist-project" />
        </label>
        <label class="filter-item">
          <span>可值裁日期</span>
          <input v-model="filters.date" data-testid="checklist-date" />
        </label>
        <label class="filter-item">
          <span>区域</span>
          <input v-model="filters.region" data-testid="checklist-region" />
        </label>
        <label class="filter-item checkbox-item">
          <span>含落选原因</span>
          <input v-model="filters.includeBlocked" type="checkbox" data-testid="checklist-include-blocked" />
        </label>
        <button class="btn" type="submit" data-testid="checklist-query">按条件筛选</button>
      </form>
      <p class="page-desc">
        核对单：{{ checklist.关联赛事 }} {{ checklist.轮次 }} · {{ checklist.比赛日期 }}
        · 空岗{{ checklist.空岗岗位 }} · {{ checklist.所属区域 }}
      </p>
      <table class="data-table">
        <thead>
          <tr>
            <th>裁判</th>
            <th>级别</th>
            <th>项目</th>
            <th>可值裁日期</th>
            <th>区域</th>
            <th>有效范围</th>
            <th>核对结论</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="candidate in checklist.items"
            :key="candidate.裁判id"
            :data-testid="`candidate-${candidate.裁判id}`"
          >
            <td>{{ candidate.裁判姓名 }}</td>
            <td>{{ candidate.裁判级别 }}</td>
            <td>{{ candidate.擅长项目 }}</td>
            <td>{{ candidate.可值裁日期 }}</td>
            <td>{{ candidate.所属区域 || '—' }}</td>
            <td>{{ candidate.有效范围 || '—' }}</td>
            <td>
              <span v-if="candidate.是否可接管" class="tag ok">可接管</span>
              <ul v-else class="reason-list">
                <li v-for="reason in candidate.拦截原因" :key="reason">{{ reason }}</li>
              </ul>
            </td>
            <td>
              <button
                v-if="candidate.是否可接管"
                class="link"
                type="button"
                :data-testid="`create-takeover-${candidate.裁判id}`"
                @click="createTakeover(checklist.赛程id, candidate.裁判id)"
              >
                发起接管
              </button>
              <span v-else class="muted">不可选</span>
            </td>
          </tr>
          <tr v-if="!checklist.items.length">
            <td colspan="8" class="empty-state">按当前条件没有候补，可放宽日期或勾选落选原因排查</td>
          </tr>
        </tbody>
      </table>
    </details>

    <details class="dispatch-section" open>
      <summary>值裁接管单（{{ takeovers.length }}）</summary>
      <table class="data-table">
        <thead>
          <tr>
            <th>接管单</th>
            <th>比赛 / 空岗</th>
            <th>候选裁判</th>
            <th>选用级别</th>
            <th>有效范围</th>
            <th>状态</th>
            <th>未办结原因</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="takeover in takeovers"
            :key="takeover.id"
            :data-testid="`takeover-${takeover.id}`"
          >
            <td>#{{ takeover.id }} {{ takeover.接管单号 }}</td>
            <td>{{ takeover.轮次 }} / {{ takeover.空岗岗位 }}</td>
            <td>{{ takeover.候选裁判 }}</td>
            <td>{{ takeover.选用级别 }}</td>
            <td>{{ takeover.有效范围 }}</td>
            <td>{{ takeover.status }}</td>
            <td>{{ takeover.未办结原因 || '—' }}</td>
            <td class="row-actions">
              <button
                v-if="takeover.status === '待签认'"
                class="link"
                type="button"
                :data-testid="`sign-takeover-${takeover.id}`"
                @click="sign(takeover.id)"
              >
                签认接班
              </button>
              <button
                v-if="takeover.status === '待签认'"
                class="link"
                type="button"
                :data-testid="`cancel-takeover-${takeover.id}`"
                @click="cancel(takeover.id)"
              >
                撤回
              </button>
              <button
                class="link"
                type="button"
                :data-testid="`inspect-takeover-${takeover.id}`"
                @click="inspect(takeover.id)"
              >
                复查
              </button>
            </td>
          </tr>
          <tr v-if="!takeovers.length">
            <td colspan="8" class="empty-state">还没有值裁接管单</td>
          </tr>
        </tbody>
      </table>
      <div v-if="inspected" class="snapshot-card" data-testid="takeover-snapshot">
        <h4>接管单 #{{ inspected.id }} 复查</h4>
        <dl>
          <dt>选用时级别</dt>
          <dd>{{ inspected.选用时快照?.选用级别 }}</dd>
          <dt>选用时有效范围</dt>
          <dd>{{ inspected.选用时快照?.有效范围 }}</dd>
          <dt>选用时赛事 / 项目 / 区域</dt>
          <dd>
            {{ inspected.选用时快照?.选用时赛事 }} /
            {{ inspected.选用时快照?.选用时项目 }} /
            {{ inspected.选用时快照?.选用时区域 }}
          </dd>
          <dt>办理结果</dt>
          <dd>{{ inspected.办理结果 }}</dd>
          <dt>是否还可完成</dt>
          <dd>{{ inspected.可完成 ? '可以完成' : '不可完成' }}</dd>
          <dt>失效通知</dt>
          <dd>{{ inspected.失效通知 || '—' }}</dd>
        </dl>
      </div>
    </details>

    <details class="dispatch-section">
      <summary>值裁授权（{{ authorizations.length }}）</summary>
      <table class="data-table">
        <thead>
          <tr>
            <th>裁判</th>
            <th>赛事 / 项目</th>
            <th>授权级别</th>
            <th>有效范围</th>
            <th>状态</th>
            <th>撤销时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="auth in authorizations"
            :key="auth.id"
            :data-testid="`authorization-${auth.id}`"
          >
            <td>{{ auth.裁判姓名 }}</td>
            <td>{{ auth.赛事 }} / {{ auth.比赛项目 }}</td>
            <td>{{ auth.授权级别 }}</td>
            <td>{{ auth.有效范围 }}</td>
            <td>{{ auth.授权状态 }}</td>
            <td>{{ auth.撤销时间 || '—' }}</td>
            <td>
              <button
                v-if="auth.授权状态 === '有效'"
                class="link"
                type="button"
                :data-testid="`revoke-authorization-${auth.id}`"
                @click="revoke(auth.id)"
              >
                撤销授权
              </button>
            </td>
          </tr>
          <tr v-if="!authorizations.length">
            <td colspan="7" class="empty-state">暂无值裁授权记录</td>
          </tr>
        </tbody>
      </table>
    </details>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  cancelTakeover,
  createTakeover as createTakeoverApi,
  fetchCandidateChecklist,
  getTakeover,
  listAuthorizations,
  listVacancies,
  listTakeovers,
  revokeAuthorization,
  signTakeover,
} from '@/api/referee-dispatch'
import type {
  CandidateChecklist,
  DispatchTakeover,
  RefereeAuthorization,
  VacancyItem,
} from '@/data/types'

const vacancies = ref<VacancyItem[]>([])
const takeovers = ref<DispatchTakeover[]>([])
const authorizations = ref<RefereeAuthorization[]>([])
const checklist = ref<CandidateChecklist | null>(null)
const inspected = ref<DispatchTakeover | null>(null)
const panelMessage = ref('')
const filters = reactive({
  project: '',
  date: '',
  region: '',
  includeBlocked: true,
})

async function refreshAll() {
  panelMessage.value = ''
  try {
    vacancies.value = await listVacancies()
    takeovers.value = await listTakeovers()
    authorizations.value = await listAuthorizations()
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '值裁空岗读取失败'
  }
}

async function openChecklist(scheduleId: number) {
  filters.project = ''
  filters.date = ''
  filters.region = ''
  await loadChecklist(scheduleId)
}

async function loadChecklist(scheduleId: number) {
  panelMessage.value = ''
  try {
    checklist.value = await fetchCandidateChecklist(scheduleId, {
      project: filters.project || undefined,
      date: filters.date || undefined,
      region: filters.region || undefined,
      includeBlocked: filters.includeBlocked,
    })
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '候补核对单读取失败'
  }
}

async function createTakeover(scheduleId: number, refereeId: number) {
  panelMessage.value = ''
  try {
    const result = await createTakeoverApi(scheduleId, refereeId)
    panelMessage.value = result.message
    if (result.ok) {
      await refreshAll()
      await loadChecklist(scheduleId)
    }
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '发起接管失败'
  }
}

async function sign(takeoverId: number) {
  panelMessage.value = ''
  try {
    const result = await signTakeover(takeoverId)
    panelMessage.value = result.message
    await refreshAll()
    if (checklist.value) await loadChecklist(checklist.value.赛程id)
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '签认接管失败'
  }
}

async function cancel(takeoverId: number) {
  panelMessage.value = ''
  try {
    const result = await cancelTakeover(takeoverId)
    panelMessage.value = result.message
    await refreshAll()
    if (checklist.value) await loadChecklist(checklist.value.赛程id)
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '撤回接管失败'
  }
}

async function inspect(takeoverId: number) {
  inspected.value = null
  try {
    inspected.value = await getTakeover(takeoverId)
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '接管单复查失败'
  }
}

async function revoke(authorizationId: number) {
  panelMessage.value = ''
  try {
    const result = await revokeAuthorization(authorizationId, '临时值裁资格撤销')
    const conflictCount = result.conflicts?.length || 0
    panelMessage.value = conflictCount
      ? `${result.message}；失效通知已同步到 ${conflictCount} 张在办接管单`
      : result.message
    await refreshAll()
    if (checklist.value) await loadChecklist(checklist.value.赛程id)
  } catch (error) {
    panelMessage.value = error instanceof Error ? error.message : '撤销授权失败'
  }
}

onMounted(refreshAll)
</script>

<style scoped>
.dispatch-panel {
  margin-top: 18px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
}
.dispatch-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.dispatch-head h3 { margin: 0; font-size: 15px; }
.dispatch-message {
  margin: 10px 0;
  padding: 8px 12px;
  background: #f0f7ff;
  border: 1px solid #bfd8ff;
  border-radius: 6px;
  font-size: 13px;
  color: #1e3a8a;
}
.dispatch-section { margin-top: 14px; border-top: 1px dashed var(--border); padding-top: 10px; }
.dispatch-section summary { cursor: pointer; font-size: 14px; font-weight: 600; margin-bottom: 8px; }
.checkbox-item { flex-direction: row; align-items: center; gap: 6px; }
.checkbox-item span { display: inline; }
.tag { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 12px; }
.tag.ok { background: #ecfdf3; color: #067647; border: 1px solid #abefc6; }
.tag.warn { background: #fffaeb; color: #b54708; border: 1px solid #fedf89; }
.takeover-line { font-size: 12px; color: var(--muted); }
.unsettled { color: #b42318; }
.reason-list { margin: 0; padding-left: 16px; font-size: 12px; color: #b42318; }
.muted { color: var(--muted); font-size: 12px; }
.snapshot-card { margin-top: 10px; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: #f8fafc; }
.snapshot-card h4 { margin: 0 0 8px; font-size: 13px; }
.snapshot-card dl { display: grid; grid-template-columns: 150px 1fr; gap: 4px 10px; margin: 0; }
.snapshot-card dt { font-size: 12px; color: var(--muted); }
.snapshot-card dd { margin: 0; font-size: 13px; }
</style>
