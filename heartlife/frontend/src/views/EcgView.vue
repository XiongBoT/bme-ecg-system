<script setup lang="ts">
import { dayFromLink, demoTarget, localRoot } from '../utils/ecgEntry'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ExternalLink, HeartPulse } from 'lucide-vue-next'
import { apiRequest, ApiClientError } from '../api/client'
import { sanitizeExternalHttpsUrl, useAuthStore } from '../stores/auth'
import { formatLocalDateToday } from '../utils/format'
import type { EcgLink, EcgPeriod, EcgSummary } from '../types/ecg'
import DayJournal from '../components/common/DayJournal.vue'
import PageHeader from '../components/common/PageHeader.vue'
import HealthMetricCard from '../components/common/HealthMetricCard.vue'
import EcgTrend from '../components/common/EcgTrend.vue'
import WorkbenchAccess from '../components/common/WorkbenchAccess.vue'
import EcgMeasurementPanel from '../components/common/EcgMeasurementPanel.vue'
import { clearPendingMeasurement } from '../utils/ecgPending'
import ConfirmDialog from '../components/common/ConfirmDialog.vue'
import ErrorState from '../components/common/ErrorState.vue'
import LoadingState from '../components/common/LoadingState.vue'
import HlAlert from '../components/ui/HlAlert.vue'

const auth = useAuthStore()
const link = ref<EcgLink | null>(null)
const summary = ref<EcgSummary | null>(null)
const loading = ref(false)
const summaryLoading = ref(false)
const actionBusy = ref(false)
const error = ref('')
const summaryError = ref('')
const notice = ref('')
const windowEmbedded = !!window.healthShell
async function loginConsent(allowed:boolean) {
  if(allowed&&!window.confirm('允许使用已关联的工作台账号登录本人的心伴个人空间，含私人日记和周报？解除关联后权限自动失效。'))return
  try{
    await apiRequest('/me/ecg/login-consent',{method:'POST',body:{allowed}})
    notice.value=allowed?'已开启工作台快捷登录。':'已关闭快捷登录，下次请用原账号登录。'
  }catch(e){error.value=(e as Error).message}
}
const code = ref('')
const consent = ref(false)
const revokeDialog = ref(false)
const period = ref<EcgPeriod>('day')
const demo = ref(false)
let firstVisit = true
let returnRecord = ''
const highlighted = ref('')
const anchor = ref(formatLocalDateToday(auth.user?.timezone))
const periods: Array<{ value: EcgPeriod; label: string }> = [{ value: 'day', label: '日' }, { value: 'month', label: '月' }, { value: 'year', label: '年' }]
let generation = 0
let summarySequence = 0
let requestController: AbortController | null = null
let summaryController: AbortController | null = null

const ecgUrl = computed(() => sanitizeExternalHttpsUrl(link.value?.ecg_url) || auth.safeEcgExternalUrl)
const connectUrl = computed(() => ecgUrl.value ? new URL('/heartlife-connect', ecgUrl.value).toString() : null)
const linked = computed(() => Boolean(link.value?.linked && !link.value.revocation_pending))
const dateLabel = computed(() => period.value === 'day' ? '选择日期' : period.value === 'month' ? '选择月份' : '选择年份')
const dateInputType = computed(() => period.value === 'month' ? 'month' : period.value === 'year' ? 'number' : 'date')
const dateInputValue = computed(() => period.value === 'month' ? anchor.value.slice(0, 7) : period.value === 'year' ? anchor.value.slice(0, 4) : anchor.value)
const periodLabel = computed(() => period.value === 'day' ? anchor.value : period.value === 'month' ? anchor.value.slice(0, 7) : anchor.value.slice(0, 4))

function stopRequests() {
  generation += 1
  summarySequence += 1
  requestController?.abort()
  summaryController?.abort()
  summary.value = null
  summaryLoading.value = false
}

function context() { return { generation, userId: auth.user?.id } }
function isCurrent(ctx: ReturnType<typeof context>) { return ctx.generation === generation && Boolean(ctx.userId) && ctx.userId === auth.user?.id }
function errorText(err: unknown) { return err instanceof ApiClientError ? err.message : '暂时无法连接，请稍后重试。' }
function aborted(err: unknown) { return err instanceof Error && err.name === 'AbortError' }

async function loadLink() {
  if (!auth.user || actionBusy.value) return
  stopRequests()
  const ctx = context()
  requestController = new AbortController()
  link.value = null
  loading.value = true
  error.value = ''
  summaryError.value = ''
  try {
    const data = await apiRequest<EcgLink>('/me/ecg/link', { signal: requestController.signal })
    if (!isCurrent(ctx)) return
    link.value = data
    if (!data.linked || data.revocation_pending || !data.measurement_allowed) clearPendingMeasurement(auth.user?.id)
    if (data.enabled && data.linked && !data.revocation_pending) void loadSummary()
  } catch (err) {
    if (isCurrent(ctx) && !aborted(err)) error.value = errorText(err)
  } finally {
    if (isCurrent(ctx)) loading.value = false
  }
}

async function loadSummary() {
  if (!linked.value || !link.value?.enabled || actionBusy.value || !auth.user) return
  const ctx = context()
  const seq = ++summarySequence
  summaryController?.abort()
  summaryController = new AbortController()
  summary.value = null
  summaryError.value = ''
  summaryLoading.value = true
  try {
    const data = await apiRequest<EcgSummary>('/me/ecg/summary', {
      signal: summaryController.signal, params: { period: period.value, anchor: anchor.value, ...(demo.value ? { include_demo: true } : {}) },
    })
    if (isCurrent(ctx) && seq === summarySequence && linked.value) {
      summary.value = data
      if (returnRecord && demo.value && data.demo_records?.some(r => r.session_id === returnRecord)) {
        highlighted.value = returnRecord
        const id = 'summary-' + returnRecord
        returnRecord = ''
        void nextTick(() => {
          if (isCurrent(ctx) && seq === summarySequence) {
            document.getElementById(id)?.scrollIntoView({ block: 'center' })
          }
        })
      }
      if (link.value && data.measurement_allowed !== undefined) link.value.measurement_allowed = data.measurement_allowed
    }
  } catch (err) {
    if (isCurrent(ctx) && seq === summarySequence && !aborted(err)) summaryError.value = errorText(err)
  } finally {
    if (isCurrent(ctx) && seq === summarySequence) summaryLoading.value = false
  }
}

const canUnify = computed(() => {
  if (!auth.publicConfig.workbench_login_enabled || windowEmbedded || auth.isOps ||
      auth.user?.account?.startsWith('@workbench-') || !link.value?.ecg_url) return false
  try { return new URL(link.value.ecg_url).origin === location.origin } catch { return false }
})
async function unify() {
  if (!canUnify.value || !auth.user || actionBusy.value || linked.value || link.value?.revocation_pending) return
  const ctx = context()
  actionBusy.value = true
  error.value = notice.value = ''
  try {
    const options = { cache:'no-store', credentials:'same-origin', redirect:'error' } as const
    const response = await fetch('/api/auth/me', options)
    if (!response.ok) throw Error('请先在同一浏览器登录心电工作台，再回来关联。')
    const {user,csrf_token} = await response.json()
    if (!isCurrent(ctx) || !user?.id || !user.username || !csrf_token) return
    if (!window.confirm('将心伴「'+auth.user.account+'」与心电「'+user.username+'」关联？允许读取本人心电摘要及周报，并允许从该心电账号进入此心伴的私人日记和计划。原工作台生活资料保留，解除后可切回。不会开启测量权限。')) return
    const codeResponse = await fetch('/api/heartlife/link-code', {
      ...options, method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf_token},
      body:JSON.stringify({measurement_allowed:false})
    })
    if (!codeResponse.ok || codeResponse.headers.get('X-ECG-User') !== user.id) throw Error('账号或授权已变化，请刷新后重新核对。')
    const oneTime = await codeResponse.json()
    if (!isCurrent(ctx) || !oneTime.code) return
    const result = await apiRequest<EcgLink>('/me/ecg/link',{method:'POST', body:{code:oneTime.code}})
    if (!isCurrent(ctx)) return
    link.value = result
    if (!result.linked || result.ecg_username !== user.username) throw Error('请先核对关联账号，尚未开启统一登录。')
    await apiRequest('/me/ecg/login-consent',{method:'POST',body:{allowed:true}})
    if (isCurrent(ctx)) notice.value='已开启统一登录。请重新进入心电工作台查看这份生活档案。'
  } catch (e) {
    if (isCurrent(ctx)) error.value=linked.value?'已关联，请核对账号后在「账号与授权」中开启快捷登录。':errorText(e)
  } finally {
    if (isCurrent(ctx)) actionBusy.value=false
  }
}

async function bind() {
  if (!auth.user || !consent.value || !code.value.trim() || actionBusy.value || !link.value?.enabled || linked.value || link.value.revocation_pending) return
  stopRequests()
  const ctx = context()
  requestController = new AbortController()
  actionBusy.value = true
  error.value = ''
  notice.value = ''
  try {
    const data = await apiRequest<EcgLink>('/me/ecg/link', { method: 'POST', body: { code: code.value.trim() }, signal: requestController.signal })
    if (!isCurrent(ctx)) return
    link.value = data
    code.value = ''
    consent.value = false
    notice.value = '已关联。请核对下方心电账号。'
  } catch (err) {
    if (isCurrent(ctx) && !aborted(err)) {
      error.value = errorText(err)
      // An exchange timeout may have created a pending authorization remotely.
      // Re-read the local status before offering another binding attempt.
      if (link.value && (!(err instanceof ApiClientError) || err.status >= 500)) {
        link.value = { ...link.value, linked: false, revocation_pending: true }
      }
      try {
        const status = await apiRequest<EcgLink>('/me/ecg/link', { signal: requestController?.signal })
        if (isCurrent(ctx)) {
          link.value = status
          if (status.linked || status.revocation_pending) { code.value = ''; consent.value = false }
        }
      } catch { /* Keep the pending state when the status cannot be confirmed. */ }
    }
  } finally {
    if (isCurrent(ctx)) {
      actionBusy.value = false
      if (linked.value) void loadSummary()
    }
  }
}

async function revoke() {
  if (!auth.user || actionBusy.value || !link.value) return
  clearPendingMeasurement(auth.user.id)
  stopRequests()
  const ctx = context()
  requestController = new AbortController()
  actionBusy.value = true
  error.value = ''
  summaryError.value = ''
  notice.value = ''
  // Never display a delayed summary after the user has requested disconnection.
  code.value = ''
  consent.value = false
  link.value = { ...link.value, linked: false, revocation_pending: true }
  try {
    const data = await apiRequest<{ linked: false; revocation_pending: boolean }>('/me/ecg/link', { method: 'DELETE', signal: requestController.signal })
    if (!isCurrent(ctx)) return
    link.value = { ...link.value, ...data, ecg_username: data.revocation_pending ? link.value.ecg_username : null, expires_at: null }
    if (!data.revocation_pending) notice.value = '已解除关联，心电平台的原始记录仍保留。'
  } catch (err) {
    if (isCurrent(ctx) && !aborted(err)) error.value = errorText(err)
  } finally {
    if (isCurrent(ctx)) { actionBusy.value = false; revokeDialog.value = false }
  }
}

function selectPeriod(value: EcgPeriod) { if (period.value !== value) { period.value = value; void loadSummary() } }
function changeDate(event: Event) {
  const value = (event.target as HTMLInputElement).value
  const next = period.value === 'year' ? `${value}-01-01` : period.value === 'month' ? `${value}-01` : value
  if (!/^\d{4}-\d{2}-\d{2}$/.test(next) || next.slice(0, 4) < '1900' || next.slice(0, 4) > '2100') return
  anchor.value = next
  void loadSummary()
}
function timestamp(value: string | number) {
  const date = new Date(typeof value === 'number' ? value * 1000 : value)
  if (Number.isNaN(date.getTime())) return '时间未知'
  return new Intl.DateTimeFormat('zh-CN', { timeZone: auth.user?.timezone || 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short' }).format(date)
}
function reportUrl(raw: string | null | undefined) {
  if (!raw || !ecgUrl.value) return null
  try {
    const url = new URL(raw)
    const base = new URL(ecgUrl.value)
    if ((url.protocol !== 'https:' && !localRoot(ecgUrl.value)) || url.origin !== base.origin || url.username || url.password) return null
    return url.toString()
  } catch { return null }
}

watch(() => auth.user?.id, () => {
  stopRequests()
  link.value = null
  code.value = ''
  consent.value = false
  revokeDialog.value = false
  error.value = ''
  summaryError.value = ''
  notice.value = ''
  actionBusy.value = false
  loading.value = false
  period.value = 'day'
  const today = formatLocalDateToday(auth.user?.timezone)
  anchor.value = firstVisit ? dayFromLink(today) : today
  demo.value = firstVisit && new URLSearchParams(location.search).get('demo') === '1'
  highlighted.value = ''
  returnRecord = demo.value ? /^#summary-(play_[0-9a-f]{32})$/.exec(location.hash)?.[1] || '' : ''
  if (auth.user) { firstVisit = false; void loadLink() }
}, { immediate: true, flush: 'sync' })
function showMeasurement() {
  demo.value = true
  period.value = 'day'
  anchor.value = formatLocalDateToday(auth.user?.timezone)
  void loadSummary()
}
function resumeSummary() {
  if (!document.hidden && linked.value && !actionBusy.value) void loadSummary()
}
onMounted(() => document.addEventListener('visibilitychange', resumeSummary))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', resumeSummary)
  stopRequests()
})
</script>

<template>
  <div class="stack ecg-page">
    <PageHeader title="我的心电记录" subtitle="查看本人测量摘要与趋势，授权后可发起测量。" back-to="/" back-label="返回首页">
      <template #actions>
        <a v-if="ecgUrl" :href="ecgUrl" target="_blank" rel="noopener noreferrer" class="btn btn-secondary">
          <ExternalLink :size="18" aria-hidden="true" />打开心电工作台
        </a>
      </template>
    </PageHeader>
    <LoadingState v-if="loading" :count="2" />
    <ErrorState v-else-if="!link && error" title="暂时无法读取关联状态" :message="error" show-home-link @retry="loadLink" />
    <template v-else-if="link">
      <HlAlert v-if="notice" variant="success">{{ notice }}</HlAlert>
      <HlAlert v-if="error" variant="error">{{ error }}</HlAlert>

      <section v-if="link.revocation_pending" class="hl-card stack-sm" aria-label="撤销待完成">
        <h2 class="section-title">授权状态待确认</h2>
        <p>当前不展示心电摘要。请稍后重试解除关联，或前往心电平台撤销授权。</p>
        <button class="btn btn-secondary" type="button" :disabled="actionBusy" @click="revoke">{{ actionBusy ? '正在撤销…' : '重试撤销' }}</button>
      </section>
      <section v-else-if="!link.enabled" class="hl-card stack-sm">
        <h2 class="section-title">心电摘要尚未开放</h2>
        <p>目前可在独立心电工作台登录并查看记录。</p>
      </section>
      <WorkbenchAccess v-else-if="!linked && auth.localWorkbench && auth.user?.account?.startsWith('@workbench-')" :independent="link.independent" />
      <section v-else-if="!linked" class="hl-card stack" aria-label="关联本人心电账号">
        <div class="row-wrap"><HeartPulse :size="24" aria-hidden="true" /><h2 class="section-title">关联本人心电账号</h2></div>
        <button v-if="canUnify" class="btn btn-primary" :disabled="actionBusy" @click="unify">使用已登录的心电账号统一登录</button>
        <p>也可在心电平台生成关联码，再回到这里完成关联。关联码 5 分钟内有效。</p>
        <a v-if="connectUrl" :href="connectUrl" target="_blank" rel="noopener noreferrer" class="btn btn-secondary">前往获取关联码</a>
        <form class="stack" @submit.prevent="bind">
          <div class="field">
            <label class="field-label" for="ecg-link-code">一次性关联码</label>
            <input id="ecg-link-code" v-model="code" class="input tabular" type="text" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="256" :disabled="actionBusy" required />
          </div>
          <label class="checkbox-label">
            <input v-model="consent" type="checkbox" :disabled="actionBusy" required />
            <span>这是我本人的心电账号，同意心伴展示摘要和趋势。测量权限以心电平台的单独授权为准，可随时解除关联。</span>
          </label>
          <button type="submit" class="btn btn-primary" :disabled="actionBusy || !consent || !code.trim()">{{ actionBusy ? '正在关联…' : '确认关联' }}</button>
        </form>
      </section>
      <template v-else>
        <details class="hl-card" aria-label="已关联的心电账号"><summary>账号与授权 · {{ link.ecg_username }}</summary><div class="row-between">
          <div class="stack-sm"><h2 class="section-title">心电账号：{{ link.ecg_username }}</h2>
            <p class="text-sm hl-muted">仅本人查看 · {{ link.measurement_allowed ? '已授权固定时长测量' : '只读摘要' }}<span v-if="link.expires_at"> · 授权至 {{ timestamp(link.expires_at) }}</span></p>
          </div>
          <button type="button" class="btn btn-secondary" :disabled="actionBusy" @click="revokeDialog = true">解除关联</button>
        </div>
          <div v-if="(auth.localWorkbench || auth.publicConfig.workbench_login_enabled) && !windowEmbedded && !auth.user?.account?.startsWith('@workbench-') && !auth.isOps" class="row-wrap">
            <button class="btn btn-soft" @click="loginConsent(true)">允许工作台快捷登录</button>
            <button class="btn btn-ghost" @click="loginConsent(false)">关闭快捷登录</button>
          </div>
        </details>
        <EcgMeasurementPanel :measurement-allowed="link.measurement_allowed === true" :ecg-url="ecgUrl" :connect-url="connectUrl" :authorization-expires-at="link.expires_at" @demo="showMeasurement" @completed="loadSummary" />
        <section class="hl-card stack-sm" aria-label="心电趋势筛选">
          <div class="row-between">
            <h2 class="section-title">我的记录与生活日记</h2>
            <div class="row-wrap">
              <RouterLink v-if="period === 'day' && anchor <= formatLocalDateToday(auth.user?.timezone)" :to="{ path: '/journal', query: { date: anchor } }" class="btn btn-soft">写当天日记</RouterLink>
              <RouterLink to="/weekly-report" class="btn btn-soft">我的周报</RouterLink>
              <RouterLink to="/knowledge?q=心率" class="btn btn-ghost">了解心率</RouterLink>
            </div>
          </div>
          <div class="row-between">
            <div class="row-wrap" role="group" aria-label="统计周期">
              <button v-for="item in periods" :key="item.value" type="button" class="pill" :class="{ 'pill-active': period === item.value }" :aria-pressed="period === item.value" @click="selectPeriod(item.value)">{{ item.label }}</button>
            </div>
            <button type="button" class="btn btn-soft" :disabled="summaryLoading" @click="loadSummary">刷新摘要</button>
          </div>
          <div class="field ecg-date"><label for="ecg-date" class="field-label">{{ dateLabel }}</label>
            <input id="ecg-date" class="input" :type="dateInputType" :value="dateInputValue" :min="period === 'year' ? 1900 : undefined" :max="period === 'year' ? 2100 : undefined" @change="changeDate" />
          </div>
          <DayJournal v-if="period === 'day' && summary?.demo_available && anchor <= formatLocalDateToday(auth.user?.timezone)" :day="anchor" />
        </section>
        <LoadingState v-if="summaryLoading" :count="2" />
        <ErrorState v-else-if="summaryError" title="心电摘要暂不可用" :message="summaryError" @retry="loadSummary" />
        <template v-else-if="summary">
          <section v-if="summary.demo_available" class="hl-card stack-sm demo-records" aria-label="模拟测量摘要">
            <div class="row-between">
              <h2 class="section-title">模拟测量</h2>
              <button type="button" class="btn btn-secondary btn-sm" :aria-pressed="demo" @click="demo = !demo; loadSummary()">{{ demo ? '收起模拟记录' : '查看模拟记录' }}</button>
            </div>
            <template v-if="demo">
              <p class="text-sm hl-muted">{{ periodLabel }} · 最近 10 条模拟记录，不计入个人实采统计或周报。</p>
              <p v-if="!summary.demo_records?.length" class="hl-muted">所选时段没有已保存的模拟测量。</p>
              <ul class="ecg-records">
                <li v-for="r in summary.demo_records" :id="'summary-' + r.session_id" :key="r.session_id" class="ecg-record stack-sm" :class="{ 'ecg-returned': highlighted === r.session_id }">
                  <div class="row-between"><strong>{{ r.simulation === 'flat' ? '平直干扰' : '合成心电' }} · {{ timestamp(r.started_utc) }}</strong>
                    <a v-if="demoTarget(ecgUrl, 'record', r.session_id, anchor)" :href="demoTarget(ecgUrl, 'record', r.session_id, anchor)!" referrerpolicy="no-referrer" class="btn btn-primary btn-sm">查看模拟报告</a>
                  </div>
                  <p>{{ r.interrupted ? '中断恢复 · ' : '' }}记录 {{ r.duration_s }} 秒，质量通过 {{ (r.quality * r.duration_s).toFixed(1) }} 秒（{{ (r.quality * 100).toFixed(1) }}%）</p>
                  <progress :value="r.quality" max="1" aria-label="模拟信号质量通过率" />
                  <p class="text-sm">{{ r.hr_mean == null ? '有效心搏不足，暂不显示心率。' : '模拟平均心率 ' + r.hr_mean.toFixed(1) + ' 次/分' }} · 尾号 {{ r.session_id.slice(-8) }}</p>
                </li>
              </ul>
            </template>
          </section>
          <h2 v-if="summary.demo_available" class="section-title">个人实采统计</h2>
          <section class="grid-2" aria-label="本期心电统计">
            <HealthMetricCard label="测量记录" :value="summary.trends.total_records" unit="条" :subtext="periodLabel" />
            <HealthMetricCard label="累计采样时长" :value="summary.trends.total_duration_s" unit="秒" :subtext="periodLabel" />
          </section>
          <p v-if="summary.trends.total_records === 0" class="hl-muted" role="status">该时段暂无已上传完成的心电记录。</p>
          <EcgTrend :buckets="summary.trends.buckets" :period="period" />
          <p class="text-sm hl-muted">{{ summary.trends.note }}</p>
          <section class="hl-card stack" aria-label="最近心电记录">
            <h2 class="section-title">最近记录</h2>
            <p class="text-sm hl-muted">最近 5 条已上传完成的记录。详细波形、分析进度和报告在心电工作台查看，需独立登录。</p>
            <p v-if="!summary.recent_records.length" class="hl-muted">暂无记录</p>
            <ul v-else class="ecg-records">
              <li v-for="record in summary.recent_records" :key="record.session_id" class="ecg-record stack-sm">
                <div class="row-between"><strong>{{ timestamp(record.started_utc) }}</strong>
                  <a v-if="reportUrl(record.report_url)" :href="reportUrl(record.report_url)!" target="_blank" rel="noopener noreferrer" class="btn btn-soft">查看记录与报告</a>
                </div>
                <div class="row-wrap text-sm"><span>采样 {{ record.duration_s }} 秒</span><span>{{ record.hr_mean == null ? '暂无心率数据' : `平均心率 ${record.hr_mean} 次/分` }}</span></div>
                <span class="text-sm hl-muted ecg-record-id">记录编号：{{ record.session_id }}</span>
              </li>
            </ul>
          </section>
        </template>
      </template>
    </template>
    <ConfirmDialog v-model:open="revokeDialog" title="解除心电账号关联" description="心伴将停止读取摘要和发起测量。已经下发的测量仍可能继续，原始记录不会删除。" confirm-label="确认解除" danger :loading="actionBusy" @confirm="revoke" />
  </div>
</template>

<style scoped>
.demo-records { background: #f4faf7; border-color: #b7ddd1; }
.demo-records progress { accent-color: #0f766e; width: 100%; height: 10px; }
.ecg-page { min-width: 0; }
p { margin: 0; }
.ecg-date { max-width: 20rem; }
.ecg-date input { width: 100%; min-width: 0; }
.ecg-records { padding: 0; margin: 0; list-style: none; }
.ecg-record { padding: 16px 0; border-top: 1px solid var(--hl-border); }
.ecg-returned { background: var(--hl-surface); outline: 2px solid var(--hl-brand); border-radius: 12px; padding: 12px; }
.ecg-record-id { overflow-wrap: anywhere; }
</style>
