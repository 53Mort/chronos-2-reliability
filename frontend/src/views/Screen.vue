<template>
  <div class="stage">
    <div class="screen" :style="{ transform: `translate(-50%, -50%) scale(${scale})` }">
      <!-- 顶部标题 -->
      <header class="sc-head">
        <div class="head-left">
          <span class="live-dot"></span>
          <span>本地推理 · {{ deviceLabel }}</span>
          <span class="sep">|</span>
          <span>上下文 2048h</span>
        </div>
        <div class="head-center">
          <div class="head-title">Chronos-2 时序预测与可靠性监测</div>
          <div class="head-sub">ZERO-SHOT FORECASTING · RELIABILITY MONITORING</div>
        </div>
        <div class="head-right">
          <div class="clock">{{ clock }}</div>
          <div class="head-meta">
            <span>{{ dateLabel }}</span>
            <RouterLink to="/" class="exit">返回控制台</RouterLink>
          </div>
        </div>
      </header>

      <!-- KPI -->
      <section class="kpi-row">
        <div v-for="k in kpis" :key="k.label" class="kpi">
          <div class="kpi-label">{{ k.label }}</div>
          <div class="kpi-value">
            {{ k.value }}<small>{{ k.unit }}</small>
          </div>
          <div class="kpi-note">{{ k.note }}</div>
        </div>
      </section>

      <!-- 主体 -->
      <section class="sc-main">
        <!-- 左列 -->
        <div class="sc-col col-left">
          <div class="sc-panel" style="height: 336px">
            <div class="p-head">
              <span class="p-title">预测结果 · 真实值与 90% 区间</span>
              <span class="p-tag">{{ latest ? `任务 #${latest.id}` : '暂无任务' }}</span>
            </div>
            <TimeSeriesChart
              v-if="latest"
              :context="latest.context"
              :points="latest.points"
              :height="266"
              dark
            />
            <div v-else class="p-empty">暂无已完成的预测任务</div>
          </div>

          <div class="sc-panel" style="height: 148px">
            <div class="p-head">
              <span class="p-title">任务指标</span>
              <span class="p-tag">{{ latest ? `起点 ${(latest.origin_ts || '').slice(5, 16)}` : '—' }}</span>
            </div>
            <div class="mini-grid">
              <div v-for="m in miniMetrics" :key="m.label" class="mini">
                <div class="mini-label">{{ m.label }}</div>
                <div class="mini-value">{{ m.value }}</div>
              </div>
            </div>
          </div>

          <div class="sc-panel" style="flex: 1">
            <div class="p-head">
              <span class="p-title">模型对比 · 冻结测试段</span>
              <div class="combo-strip">
                <button
                  v-for="(c, i) in COMBOS"
                  :key="c.value"
                  class="combo-chip"
                  :class="{ on: i === comboIndex }"
                  :title="c.label"
                  @click="pickCombo(i)"
                >
                  {{ c.short }}
                </button>
                <button class="auto-btn" :class="{ off: !autoOn }" @click="toggleAuto">
                  {{ autoOn ? '自动' : '暂停' }}
                </button>
              </div>
            </div>
            <table class="sc-table">
              <thead>
                <tr>
                  <th style="width: 46px">排名</th>
                  <th>模型</th>
                  <th style="width: 76px">MAE</th>
                  <th style="width: 76px">RMSE</th>
                  <th style="width: 66px">Pinball</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(m, i) in modelRows" :key="m.model">
                  <td>
                    <span class="rank" :class="{ top: i === 0 }">{{ i + 1 }}</span>
                  </td>
                  <td :class="i === 0 ? 'best' : ''">{{ modelLabel(m.model) }}</td>
                  <td class="num">{{ metric(m.mae) }}</td>
                  <td class="num">{{ metric(m.rmse) }}</td>
                  <td class="num">{{ metric(m.pinball_mean) }}</td>
                </tr>
              </tbody>
            </table>
            <div class="p-foot">
              {{ comboLabel }} · 配对 bootstrap {{ pairedTotal }} 项，<b>{{ pairedHit }}</b> 项 95% CI 不含 0
              <span class="ok">（差异显著）</span>
            </div>
            <div v-if="autoOn" :key="rotateKey" class="rotate-bar">
              <i :style="{ animationDuration: `${AUTO_MS}ms` }"></i>
            </div>
          </div>
        </div>

        <!-- 中列：两个 3D 模块 -->
        <div class="sc-col col-center">
          <div class="sc-panel" style="height: 448px">
            <div class="p-head">
              <span class="p-title">数据流拓扑 · 预测流水线</span>
              <span class="p-tag">5 阶段 · 可拖拽旋转</span>
            </div>
            <div class="scene-box">
              <DataFlowScene
                v-if="summary?.stages?.length"
                :key="stageSig"
                :stages="summary.stages"
              />
              <div v-else class="p-empty">等待流水线状态…</div>
            </div>
          </div>

          <div class="sc-panel" style="flex: 1">
            <div class="p-head">
              <span class="p-title">逐 horizon 误差与覆盖 · Chronos-2</span>
              <span class="p-tag">H = 1 … {{ horizonMax }}</span>
            </div>
            <Horizon3DBars :rows="horizonBars" :height="252" />
            <div class="bars-legend">
              <span><i style="background: #45d6a3"></i>覆盖 ≥ 88%</span>
              <span><i style="background: #ffb84d"></i>80%–88%</span>
              <span><i style="background: #ff6b6b"></i>&lt; 75%</span>
              <span class="legend-note">柱高 = 该步 MAE</span>
            </div>
          </div>
        </div>

        <!-- 右列 -->
        <div class="sc-col col-right">
          <div class="sc-panel" style="height: 200px">
            <div class="p-head">
              <span class="p-title">预注册假设判定</span>
              <span class="p-tag">{{ evidenceScope }}</span>
            </div>
            <div class="verdicts">
              <div v-for="v in verdicts" :key="v.hypothesis" class="verdict">
                <span class="v-key">{{ v.hypothesis }}</span>
                <span class="v-desc">{{ v.desc }}</span>
                <span class="v-tag" :class="v.tone">{{ v.text }}</span>
              </div>
            </div>
          </div>

          <div class="sc-panel" style="height: 240px">
            <div class="p-head">
              <span class="p-title">90% 区间覆盖 · 校准前后</span>
              <span class="p-tag">α = 0.10</span>
            </div>
            <div class="cover-row">
              <div ref="gaugeEl" class="gauge"></div>
              <div class="cover-stats">
                <div class="cs-item">
                  <span>原始</span>
                  <b>{{ pct(rawCoverage) }}</b>
                </div>
                <div class="cs-arrow">→</div>
                <div class="cs-item">
                  <span>校准</span>
                  <b class="hl">{{ pct(calCoverage) }}</b>
                </div>
                <div class="cs-item">
                  <span>覆盖差距缩减</span>
                  <b>{{ pct(gapReduction) }}</b>
                </div>
                <div class="cs-item">
                  <span>区间宽度增幅</span>
                  <b>{{ pct(widthIncrease) }}</b>
                </div>
              </div>
            </div>
          </div>

          <div class="sc-panel" style="flex: 1">
            <div class="p-head">
              <span class="p-title">漂移监测 · L1 输入 vs L2 性能</span>
              <span class="p-tag" :class="h3Tone">{{ h3Text }}</span>
            </div>
            <div ref="driftEl" class="drift-chart"></div>
            <div class="drift-foot">
              <span>12h 内检出 <b>{{ pct(withinRate) }}</b></span>
              <span>参考期误报 <b>{{ pct(fpr) }}</b></span>
              <span>12 个场景-变体组合</span>
            </div>
          </div>
        </div>
      </section>

      <!-- 底部滚动 -->
      <footer class="sc-ticker">
        <span class="tick-label">实时</span>
        <div class="tick-mask">
          <div class="tick-track">
            <span v-for="(t, i) in tickerItems" :key="`a-${i}`" class="tick-item">{{ t }}</span>
            <span v-for="(t, i) in tickerItems" :key="`b-${i}`" class="tick-item">{{ t }}</span>
          </div>
        </div>
        <span class="tick-count">{{ tasks.length }} 条任务 · {{ events.length }} 条告警</span>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import DataFlowScene from '../components/DataFlowScene.vue'
import Horizon3DBars from '../components/Horizon3DBars.vue'
import TimeSeriesChart from '../components/TimeSeriesChart.vue'
import { api } from '../api'
import type {
  CalibrationResponse,
  ForecastListItem,
  ForecastPayload,
  ModelComparisonResponse,
  MonitoringEvent,
  Summary,
} from '../api'

interface BarRow {
  horizon: number
  mae: number
  coverage: number | null
}

interface StatItem {
  label: string
  value: string
  unit: string
  note: string
}

interface VerdictItem {
  hypothesis: string
  desc: string
  text: string
  tone: string
}

const scale = ref(1)
const now = ref(new Date())

const summary = ref<Summary | null>(null)
const latest = ref<ForecastPayload | null>(null)
const tasks = ref<ForecastListItem[]>([])
const events = ref<MonitoringEvent[]>([])
const calibration = ref<CalibrationResponse | null>(null)
const comparison = ref<ModelComparisonResponse | null>(null)
const drift = ref<DriftLike | null>(null)

const gaugeEl = ref<HTMLDivElement>()
const driftEl = ref<HTMLDivElement>()
let gauge: echarts.ECharts | null = null
let driftChart: echarts.ECharts | null = null
let clockTimer = 0
let refreshTimer = 0
let rotateTimer = 0

const COMBOS = [
  { value: 'household_h24', short: 'H24', label: 'Household · H=24' },
  { value: 'household_h48', short: 'H48', label: 'Household · H=48' },
  { value: 'metro_h24', short: 'METRO', label: 'Metro · H=24' },
]
const AUTO_MS = 22000
const comboIndex = ref(0)
const autoOn = ref(true)
const rotateKey = ref(0)

interface DriftRowLike {
  scenario: string
  variant?: string
  l1_median_latency_h?: number | null
  l2_median_latency_h?: number | null
  l1_within_12h_rate?: number
  l1_median_fpr?: number
}

interface H3Like {
  hypothesis?: string
  status?: string
  scenarios?: { scenario: string; success: boolean }[]
}

interface DriftLike {
  available: boolean
  method?: string
  primary_variant?: string
  summary?: DriftRowLike[]
  hypotheses?: H3Like | null
}

const deviceLabel = computed(() => (summary.value?.model?.device ?? 'cuda').toUpperCase())

const stageSig = computed(() =>
  (summary.value?.stages ?? []).map((s) => `${s.key}:${s.status}:${s.detail}`).join('|'),
)

const clock = computed(() => now.value.toTimeString().slice(0, 8))
const dateLabel = computed(() => {
  const d = now.value
  const week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${week}`
})

function fit() {
  scale.value = Math.min(window.innerWidth / 1920, window.innerHeight / 1080)
}

const pct = (v?: number | null, digits = 2) => (v == null ? '—' : `${(v * 100).toFixed(digits)}%`)
const metric = (v?: number | null) => (v == null ? '—' : Math.abs(v) >= 100 ? v.toFixed(2) : v.toFixed(4))

function modelLabel(name?: string) {
  if (!name) return '—'
  if (name === 'Chronos2') return 'Chronos-2'
  if (name === 'SeasonalNaive') return 'Seasonal Naive'
  if (name === 'HistGradientBoosting') return 'HistGB'
  return name
}

const kpis = computed<StatItem[]>(() => {
  const s = summary.value
  return [
    { label: '数据集', value: `${s?.datasets ?? '—'}`, unit: '个', note: '已完成预处理' },
    {
      label: '预测任务',
      value: `${s?.forecasts ?? '—'}`,
      unit: '次',
      note: s ? `完成 ${s.completed} · 失败 ${s.failed}` : '—',
    },
    { label: '平均 MAE', value: metric(s?.avg_mae), unit: '', note: '全部完成任务' },
    { label: '平均 Pinball', value: metric(s?.avg_pinball), unit: '', note: '加权分位数损失' },
    { label: '原始区间覆盖', value: pct(rawCoverage.value < 0 ? null : rawCoverage.value, 1), unit: '', note: '名义水平 90%' },
    { label: '监测告警', value: `${s?.monitoring_events ?? '—'}`, unit: '条', note: 'L1 / L2 合并' },
  ]
})

const miniMetrics = computed(() => {
  const m = latest.value?.metrics
  return [
    { label: 'MAE', value: metric(m?.mae) },
    { label: 'RMSE', value: metric(m?.rmse) },
    { label: 'Pinball', value: metric(m?.pinball_mean) },
    { label: '覆盖率', value: pct(m?.coverage, 1) },
  ]
})

const modelRows = computed(() => [...(comparison.value?.models ?? [])].sort((a, b) => a.mae - b.mae))

const pairedTotal = computed(() => comparison.value?.paired_diff?.length ?? 0)
const pairedHit = computed(
  () => (comparison.value?.paired_diff ?? []).filter((d) => d.hi < 0 || d.lo > 0).length,
)

const comboLabel = computed(() => COMBOS[comboIndex.value].label)

const horizonBars = computed<BarRow[]>(() =>
  (comparison.value?.per_horizon ?? [])
    .filter((r) => r.model === 'Chronos2')
    .map((r) => ({ horizon: r.horizon, mae: r.mae, coverage: r.coverage })),
)

const horizonMax = computed(() => {
  const list = horizonBars.value
  return list.length ? list[list.length - 1].horizon : '—'
})

const rawCoverage = computed(
  () => calibration.value?.summary?.find((r) => r.stage === 'raw')?.coverage ?? -1,
)
const calCoverage = computed(
  () => calibration.value?.summary?.find((r) => r.stage === 'calibrated')?.coverage ?? -1,
)
const gapReduction = computed(
  () => calibration.value?.summary?.find((r) => r.stage === 'calibrated')?.gap_reduction ?? null,
)
const widthIncrease = computed(
  () => calibration.value?.summary?.find((r) => r.stage === 'calibrated')?.width_increase ?? null,
)

const evidenceScope = computed(() =>
  calibration.value?.evidence_scope === 'frozen_test_segment' ? '冻结测试段' : '—',
)

const verdicts = computed<VerdictItem[]>(() => {
  const h = calibration.value?.hypotheses
  const map: { key: 'H1' | 'H2' | 'H3'; desc: string }[] = [
    { key: 'H1', desc: '原始区间覆盖不足' },
    { key: 'H2', desc: '校准改善且代价受控' },
    { key: 'H3', desc: 'L1 早于 L2 报警' },
  ]
  return map.map((item) => {
    const status = h?.[item.key]?.status ?? 'undetermined'
    return {
      hypothesis: item.key,
      desc: item.desc,
      text: status === 'supported' ? '支持' : status === 'not_supported' ? '未支持' : '不可判定',
      tone: status === 'supported' ? 'ok' : status === 'not_supported' ? 'bad' : 'warn',
    }
  })
})

const driftRows = computed<DriftRowLike[]>(() => {
  const list = drift.value?.summary ?? []
  const primary = drift.value?.primary_variant ?? 'window6'
  return list.filter((r) => (r.variant ?? '') === primary)
})

const withinRate = computed(() => {
  const vals = driftRows.value.map((r) => r.l1_within_12h_rate).filter((v): v is number => v != null)
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null
})

const fpr = computed(() => {
  const vals = driftRows.value.map((r) => r.l1_median_fpr).filter((v): v is number => v != null)
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null
})

const h3Supported = computed(() => drift.value?.hypotheses?.status === 'supported')
const h3Text = computed(() => (h3Supported.value ? "H3' 支持" : "H3' 未支持"))
const h3Tone = computed(() => (h3Supported.value ? 'ok' : 'warn'))

const tickerItems = computed(() => {
  const items = tasks.value
    .slice(0, 6)
    .map(
      (t) =>
        `任务 #${t.id} · ${t.dataset_name} · H=${t.horizon} · ${t.status === 'completed' ? '已完成' : t.status} · MAE ${
          t.metrics?.mae != null ? t.metrics.mae.toFixed(4) : '—'
        }`,
    )
  const alerts = events.value
    .slice(0, 4)
    .map((e) => `${e.layer} 告警 · ${e.scenario} · 延迟 ${e.latency_steps ?? '—'} 步`)
  return [...items, ...alerts]
})

function renderGauge() {
  if (!gauge) return
  const value = calCoverage.value > 0 ? calCoverage.value : 0
  gauge.setOption(
    {
      backgroundColor: 'transparent',
      series: [
        {
          type: 'gauge',
          startAngle: 215,
          endAngle: -35,
          min: 0,
          max: 1,
          radius: '96%',
          center: ['50%', '62%'],
          progress: {
            show: true,
            width: 9,
            itemStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
                { offset: 0, color: '#1f6feb' },
                { offset: 1, color: '#45d6ff' },
              ]),
              shadowColor: 'rgba(69,214,255,.55)',
              shadowBlur: 12,
            },
          },
          axisLine: { lineStyle: { width: 9, color: [[1, 'rgba(45,90,150,.28)']] } },
          pointer: { show: false },
          axisTick: { show: false },
          splitLine: { show: false },
          axisLabel: { show: false },
          anchor: { show: false },
          title: { offsetCenter: [0, '46%'], color: '#7d93b5', fontSize: 12 },
          detail: {
            offsetCenter: [0, '2%'],
            color: '#eaf6ff',
            fontSize: 26,
            fontWeight: 700,
            formatter: (v: number) => `${(v * 100).toFixed(2)}%`,
          },
          data: [{ value, name: '校准后覆盖率 · 目标 90%' }],
        },
      ],
    },
    true,
  )
}

function renderDrift() {
  if (!driftChart) return
  const rows = driftRows.value
  driftChart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 36, right: 12, top: 30, bottom: 26 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(9,20,37,.94)',
        borderColor: '#1d3554',
        textStyle: { color: '#dbe9ff', fontSize: 12 },
        valueFormatter: (v: number | null) => (v == null ? '—' : `${v} h`),
      },
      legend: {
        top: 0,
        right: 0,
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: '#8fa8c9', fontSize: 11 },
        data: ['L1 输入层', 'L2 性能层'],
      },
      xAxis: {
        type: 'category',
        data: rows.map((r) => r.scenario),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#1d3554' } },
        axisLabel: { color: '#7d93b5', fontSize: 10, interval: 0 },
      },
      yAxis: {
        type: 'value',
        name: 'h',
        nameTextStyle: { color: '#55708f', fontSize: 10 },
        axisLabel: { color: '#55708f', fontSize: 10 },
        splitLine: { lineStyle: { color: '#122138' } },
      },
      series: [
        {
          name: 'L1 输入层',
          type: 'bar',
          barMaxWidth: 20,
          data: rows.map((r) => r.l1_median_latency_h),
          itemStyle: { color: '#45d6ff', borderRadius: [3, 3, 0, 0] },
        },
        {
          name: 'L2 性能层',
          type: 'bar',
          barMaxWidth: 20,
          data: rows.map((r) => r.l2_median_latency_h),
          itemStyle: { color: '#ffb84d', borderRadius: [3, 3, 0, 0] },
        },
      ],
    },
    true,
  )
}

async function loadExperiment() {
  const combo = COMBOS[comboIndex.value].value
  const [c, m] = await Promise.allSettled([api.calibration(combo), api.modelComparison(combo)])
  if (c.status === 'fulfilled') calibration.value = c.value
  if (m.status === 'fulfilled') comparison.value = m.value
  await nextTick()
  renderGauge()
  renderDrift()
}

function startRotation() {
  window.clearInterval(rotateTimer)
  if (!autoOn.value) return
  rotateTimer = window.setInterval(() => {
    comboIndex.value = (comboIndex.value + 1) % COMBOS.length
    rotateKey.value += 1
    loadExperiment()
  }, AUTO_MS)
}

function pickCombo(index: number) {
  comboIndex.value = index
  rotateKey.value += 1
  loadExperiment()
  startRotation()
}

function toggleAuto() {
  autoOn.value = !autoOn.value
  rotateKey.value += 1
  if (autoOn.value) startRotation()
  else window.clearInterval(rotateTimer)
}

async function load() {
  const [s, f, d, e] = await Promise.allSettled([
    api.summary(),
    api.forecasts(10),
    api.drift(),
    api.events(50),
  ])
  if (s.status === 'fulfilled') summary.value = s.value
  if (f.status === 'fulfilled') tasks.value = f.value.items
  if (d.status === 'fulfilled') drift.value = d.value as unknown as DriftLike
  if (e.status === 'fulfilled') events.value = e.value.items

  const lastId = summary.value?.last_forecast?.id
  if (lastId) {
    const detail = await Promise.allSettled([api.forecast(lastId)])
    if (detail[0].status === 'fulfilled') latest.value = detail[0].value
  }

  await loadExperiment()
}

onMounted(async () => {
  fit()
  window.addEventListener('resize', fit)
  clockTimer = window.setInterval(() => {
    now.value = new Date()
  }, 1000)
  await nextTick()
  if (gaugeEl.value) gauge = echarts.init(gaugeEl.value)
  if (driftEl.value) driftChart = echarts.init(driftEl.value)
  await load()
  startRotation()
  refreshTimer = window.setInterval(load, 60000)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', fit)
  window.clearInterval(clockTimer)
  window.clearInterval(refreshTimer)
  window.clearInterval(rotateTimer)
  gauge?.dispose()
  driftChart?.dispose()
  gauge = null
  driftChart = null
})
</script>

<style scoped>
.stage {
  position: fixed;
  inset: 0;
  background: #03060d;
  overflow: hidden;
}

.screen {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 1920px;
  height: 1080px;
  transform-origin: center center;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  color: #cfe2f8;
  font-family: 'Microsoft YaHei', -apple-system, 'Segoe UI', sans-serif;
  background:
    radial-gradient(ellipse 1200px 520px at 50% -8%, rgba(27, 92, 175, 0.5) 0%, transparent 62%),
    radial-gradient(ellipse 900px 600px at 8% 108%, rgba(16, 74, 140, 0.32) 0%, transparent 60%),
    radial-gradient(ellipse 900px 600px at 92% 108%, rgba(16, 74, 140, 0.32) 0%, transparent 60%),
    #050b18;
  position: relative;
}

.screen::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: repeating-linear-gradient(
    180deg,
    rgba(120, 190, 255, 0.032) 0px,
    rgba(120, 190, 255, 0.032) 1px,
    transparent 1px,
    transparent 4px
  );
}

/* ---------- 头部 ---------- */
.sc-head {
  height: 76px;
  flex: 0 0 76px;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  position: relative;
  border-bottom: 1px solid rgba(56, 120, 200, 0.28);
}

.sc-head::before,
.sc-head::after {
  content: '';
  position: absolute;
  bottom: -1px;
  width: 34%;
  height: 2px;
  background: linear-gradient(90deg, transparent, #45d6ff, transparent);
  opacity: 0.75;
}

.sc-head::before {
  left: 0;
}

.sc-head::after {
  right: 0;
}

.head-left {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: #7d93b5;
  letter-spacing: 0.5px;
}

.head-left .sep {
  color: #22395c;
}

.live-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #45d6a3;
  box-shadow: 0 0 10px #45d6a3;
  animation: pulse 2s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.45;
    transform: scale(0.8);
  }
}

.head-center {
  text-align: center;
}

.head-title {
  font-size: 30px;
  font-weight: 700;
  letter-spacing: 6px;
  background: linear-gradient(180deg, #ffffff 10%, #7fd0ff 60%, #2f8fe0 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  text-shadow: 0 0 26px rgba(69, 214, 255, 0.35);
}

.head-sub {
  margin-top: 4px;
  font-size: 10px;
  letter-spacing: 3px;
  color: #4d6f96;
}

.head-right {
  text-align: right;
}

.clock {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 2px;
  color: #dff1ff;
  font-variant-numeric: tabular-nums;
  text-shadow: 0 0 16px rgba(69, 214, 255, 0.4);
}

.head-meta {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: #7d93b5;
  margin-top: 2px;
}

.exit {
  color: #45d6ff;
  border: 1px solid rgba(69, 214, 255, 0.35);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 11px;
}

.exit:hover {
  background: rgba(69, 214, 255, 0.12);
}

/* ---------- KPI ---------- */
.kpi-row {
  height: 100px;
  flex: 0 0 100px;
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 12px;
}

.kpi {
  position: relative;
  padding: 12px 16px;
  border: 1px solid rgba(50, 110, 190, 0.32);
  border-radius: 6px;
  background: linear-gradient(180deg, rgba(13, 33, 61, 0.9), rgba(6, 15, 29, 0.8));
  box-shadow: inset 0 0 24px rgba(31, 88, 160, 0.16);
  overflow: hidden;
}

.kpi::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  width: 2px;
  height: 100%;
  background: linear-gradient(180deg, #45d6ff, transparent);
}

.kpi-label {
  font-size: 12px;
  color: #7d93b5;
  letter-spacing: 0.5px;
}

.kpi-value {
  margin-top: 6px;
  font-size: 26px;
  font-weight: 700;
  color: #eaf6ff;
  font-variant-numeric: tabular-nums;
  text-shadow: 0 0 18px rgba(69, 214, 255, 0.35);
}

.kpi-value small {
  font-size: 12px;
  font-weight: 500;
  color: #7d93b5;
  margin-left: 4px;
}

.kpi-note {
  margin-top: 4px;
  font-size: 11px;
  color: #55708f;
}

/* ---------- 面板 ---------- */
.sc-main {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 440px minmax(0, 1fr) 440px;
  gap: 14px;
}

.sc-col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.sc-panel {
  position: relative;
  border: 1px solid rgba(50, 110, 190, 0.34);
  border-radius: 6px;
  background: linear-gradient(180deg, rgba(11, 28, 52, 0.92), rgba(5, 12, 24, 0.86));
  box-shadow: inset 0 0 34px rgba(31, 88, 160, 0.14), 0 10px 30px rgba(0, 6, 16, 0.55);
  padding: 10px 14px 12px;
  min-height: 0;
  overflow: hidden;
}

.sc-panel::before {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    linear-gradient(#45d6ff, #45d6ff) left top / 14px 2px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) left top / 2px 14px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) right top / 14px 2px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) right top / 2px 14px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) left bottom / 14px 2px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) left bottom / 2px 14px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) right bottom / 14px 2px no-repeat,
    linear-gradient(#45d6ff, #45d6ff) right bottom / 2px 14px no-repeat;
  opacity: 0.6;
}

.p-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 26px;
  margin-bottom: 4px;
}

.p-title {
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 1px;
  color: #d5e9ff;
  padding-left: 10px;
  position: relative;
}

.p-title::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 12px;
  border-radius: 2px;
  background: linear-gradient(180deg, #45d6ff, #1f6feb);
  box-shadow: 0 0 8px rgba(69, 214, 255, 0.7);
}

.p-tag {
  font-size: 11px;
  color: #6f9bcc;
  border: 1px solid rgba(56, 120, 200, 0.4);
  border-radius: 3px;
  padding: 1px 7px;
  background: rgba(20, 55, 100, 0.35);
}

.p-tag.ok {
  color: #45d6a3;
  border-color: rgba(69, 214, 163, 0.45);
  background: rgba(20, 80, 60, 0.3);
}

.p-tag.warn {
  color: #ffb84d;
  border-color: rgba(255, 184, 77, 0.45);
  background: rgba(90, 60, 15, 0.32);
}

/* ---------- 组合轮播 ---------- */
.combo-strip {
  display: flex;
  align-items: center;
  gap: 4px;
}

.combo-chip,
.auto-btn {
  background: rgba(20, 55, 100, 0.35);
  border: 1px solid rgba(56, 120, 200, 0.4);
  color: #6f9bcc;
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.5px;
  padding: 2px 7px;
  border-radius: 3px;
  cursor: pointer;
  transition: background 0.2s, color 0.2s, border-color 0.2s;
}

.combo-chip:hover,
.auto-btn:hover {
  background: rgba(30, 80, 140, 0.5);
  border-color: #45d6ff;
  color: #bfe4ff;
}

.combo-chip.on {
  background: linear-gradient(135deg, #45d6ff, #1f8feb);
  border-color: transparent;
  color: #04121f;
  font-weight: 700;
  box-shadow: 0 0 12px rgba(69, 214, 255, 0.45);
}

.auto-btn {
  color: #45d6a3;
  border-color: rgba(69, 214, 163, 0.4);
}

.auto-btn.off {
  color: #7d93b5;
  border-color: rgba(56, 120, 200, 0.35);
}

.rotate-bar {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 2px;
  background: rgba(50, 110, 190, 0.18);
}

.rotate-bar i {
  display: block;
  height: 100%;
  width: 100%;
  transform-origin: left center;
  background: linear-gradient(90deg, #1f6feb, #45d6ff);
  animation: rotbar linear forwards;
}

@keyframes rotbar {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}

.p-empty {
  height: 100%;
  display: grid;
  place-items: center;
  color: #4d6f96;
  font-size: 13px;
}

/* ---------- 指标小卡 ---------- */
.mini-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
  height: calc(100% - 30px);
}

.mini {
  border: 1px solid rgba(50, 110, 190, 0.26);
  border-radius: 4px;
  background: rgba(13, 33, 61, 0.55);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.mini-label {
  font-size: 11px;
  color: #6f8cae;
}

.mini-value {
  margin-top: 4px;
  font-size: 19px;
  font-weight: 700;
  color: #dff1ff;
  font-variant-numeric: tabular-nums;
}

/* ---------- 表格 ---------- */
.sc-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

.sc-table th {
  text-align: left;
  font-weight: 500;
  color: #6f8cae;
  font-size: 11.5px;
  padding: 6px 6px;
  border-bottom: 1px solid rgba(50, 110, 190, 0.28);
  background: transparent;
}

.sc-table td {
  padding: 9px 6px;
  border-bottom: 1px dashed rgba(50, 110, 190, 0.18);
  color: #b9d3ee;
}

.sc-table td.num {
  font-variant-numeric: tabular-nums;
}

.sc-table td.best {
  color: #eaf6ff;
  font-weight: 600;
}

.sc-table tbody tr:last-child td {
  border-bottom: none;
}

.rank {
  display: inline-grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 700;
  background: rgba(45, 90, 150, 0.35);
  color: #8fb6e0;
}

.rank.top {
  background: linear-gradient(135deg, #ffd479, #f0a02a);
  color: #4a2b00;
  box-shadow: 0 0 12px rgba(255, 190, 80, 0.45);
}

.p-foot {
  margin-top: 6px;
  font-size: 11px;
  color: #6f8cae;
}

.p-foot b {
  color: #eaf6ff;
}

.p-foot .ok {
  color: #45d6a3;
}

/* ---------- 3D ---------- */
.scene-box {
  height: calc(100% - 30px);
  position: relative;
}

.scene-box :deep(.scene-wrap) {
  height: 100%;
}

.scene-box :deep(.scene-hint) {
  color: #55708f;
}

.scene-box :deep(.legend-item) {
  color: #6f8cae;
}

.scene-box :deep(.detail) {
  background: rgba(9, 20, 37, 0.9);
  border-color: rgba(56, 120, 200, 0.4);
}

.bars-legend {
  position: absolute;
  right: 16px;
  bottom: 8px;
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 11px;
  color: #6f8cae;
}

.bars-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.bars-legend i {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  display: inline-block;
}

.legend-note {
  color: #4d6f96;
}

/* ---------- 判定 ---------- */
.verdicts {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 2px;
}

.verdict {
  display: grid;
  grid-template-columns: 34px 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  border-radius: 4px;
  background: rgba(13, 33, 61, 0.55);
  border: 1px solid rgba(50, 110, 190, 0.22);
}

.v-key {
  font-weight: 700;
  color: #45d6ff;
  font-size: 12.5px;
}

.v-desc {
  font-size: 12px;
  color: #9db8d4;
}

.v-tag {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid;
}

.v-tag.ok {
  color: #45d6a3;
  border-color: rgba(69, 214, 163, 0.45);
  background: rgba(20, 80, 60, 0.28);
}

.v-tag.bad {
  color: #ff7b7b;
  border-color: rgba(255, 107, 107, 0.45);
  background: rgba(90, 25, 30, 0.3);
}

.v-tag.warn {
  color: #ffb84d;
  border-color: rgba(255, 184, 77, 0.45);
  background: rgba(90, 60, 15, 0.3);
}

/* ---------- 覆盖率 ---------- */
.cover-row {
  display: grid;
  grid-template-columns: 168px 1fr;
  gap: 6px;
  height: calc(100% - 30px);
}

.gauge {
  height: 100%;
  width: 100%;
}

.cover-stats {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 7px;
}

.cs-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: #7d93b5;
  border-bottom: 1px dashed rgba(50, 110, 190, 0.2);
  padding-bottom: 5px;
}

.cs-item b {
  color: #dff1ff;
  font-variant-numeric: tabular-nums;
}

.cs-item b.hl {
  color: #45d6ff;
  text-shadow: 0 0 12px rgba(69, 214, 255, 0.5);
}

.cs-arrow {
  color: #45d6ff;
  font-size: 12px;
  text-align: center;
  line-height: 1;
}

/* ---------- 漂移 ---------- */
.drift-chart {
  height: calc(100% - 62px);
  width: 100%;
}

.drift-foot {
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 11px;
  color: #6f8cae;
  margin-top: 4px;
}

.drift-foot b {
  color: #dff1ff;
  margin-left: 3px;
}

/* ---------- 底部滚动 ---------- */
.sc-ticker {
  height: 48px;
  flex: 0 0 48px;
  display: flex;
  align-items: center;
  gap: 14px;
  border-top: 1px solid rgba(56, 120, 200, 0.26);
  border-bottom: 1px solid rgba(56, 120, 200, 0.14);
  background: linear-gradient(90deg, rgba(13, 33, 61, 0.55), rgba(5, 12, 24, 0.2));
  padding: 0 12px;
  overflow: hidden;
}

.tick-label {
  flex: 0 0 auto;
  font-size: 11px;
  letter-spacing: 2px;
  color: #45d6ff;
  border: 1px solid rgba(69, 214, 255, 0.4);
  border-radius: 3px;
  padding: 3px 9px;
  background: rgba(13, 60, 100, 0.4);
}

.tick-mask {
  flex: 1;
  overflow: hidden;
  min-width: 0;
}

.tick-track {
  display: flex;
  gap: 34px;
  width: max-content;
  animation: tick 46s linear infinite;
}

.tick-item {
  font-size: 12px;
  color: #8fb6e0;
  white-space: nowrap;
}

.tick-item::before {
  content: '◆';
  color: #2f8fe0;
  font-size: 8px;
  margin-right: 8px;
  vertical-align: middle;
}

@keyframes tick {
  from {
    transform: translateX(0);
  }
  to {
    transform: translateX(-50%);
  }
}

.tick-count {
  flex: 0 0 auto;
  font-size: 11px;
  color: #55708f;
}
</style>
