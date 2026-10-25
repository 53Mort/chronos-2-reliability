<template>
  <div class="page-head">
    <div>
      <h1>漂移监测</h1>
      <div class="sub">L1 输入风险提示（只看输入）与 L2 性能退化确认（等真实值回填后看误差）</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="loading" @click="load">
        <Icon name="refresh" :size="15" />
        刷新
      </button>
    </div>
  </div>

  <div v-if="!drift?.available" class="panel">
    <div class="empty">{{ drift?.reason ?? (loading ? '加载中…' : '暂无监测结果') }}</div>
  </div>

  <template v-else>
    <div class="hint" style="margin-bottom: 16px">
      <Icon name="pulse" :size="16" />
      <div>
        <b>证据范围：{{ drift.evidence_scope }}</b>
        <template v-if="drift.method === 'monitoring_v2'">
          · 小时级评估，每个场景 10 个注入点（50%–95% 位置），漂移幅度预先固定；
          阈值只在无漂移参考段（前 40%）确定，目标误报 ≤ 5%。
        </template>
        <template v-else>· 阈值只在无漂移参考段确定；漂移注入点与幅度预先固定。</template>
      </div>
    </div>

    <div class="stat-grid">
      <div v-for="c in statCards" :key="c.label" class="stat-card">
        <div>
          <div class="stat-label">{{ c.label }}</div>
          <div class="stat-value">{{ c.value }}<small v-if="c.unit">{{ c.unit }}</small></div>
          <div class="stat-delta">{{ c.note }}</div>
        </div>
        <div class="stat-icon" :class="c.tone">
          <Icon :name="c.icon" :size="19" />
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-head">
        <div>
          <div class="panel-title">合成漂移场景</div>
          <div class="panel-desc">L2 延迟已包含真实值必须等满一个预测步长（+H）才可用的时间成本</div>
        </div>
        <div class="panel-tools">
          <label style="margin: 0">L1 变体</label>
          <select v-model="variant" style="min-width: 120px">
            <option v-for="v in variants" :key="v" :value="v">{{ v }}</option>
          </select>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>场景</th>
              <th>注入次数</th>
              <th>L1 检出率</th>
              <th>12h 内检出</th>
              <th>L1 中位延迟 (h)</th>
              <th>L1 P90 延迟 (h)</th>
              <th>L1 误报率</th>
              <th>L2 检出率</th>
              <th>L2 中位延迟 (h)</th>
              <th>L1 提前量 (h)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="`${r.scenario}-${r.variant}`">
              <td class="strong">{{ r.scenario }}</td>
              <td class="num">{{ r.n_injections ?? r.repeats ?? '—' }}</td>
              <td class="num">{{ pct(r.l1_detect_rate) }}</td>
              <td class="num">
                <span class="tag" :class="fastEnough(r.l1_within_12h_rate) ? 'ok' : 'warn'">
                  {{ pct(r.l1_within_12h_rate) }}
                </span>
              </td>
              <td class="num">{{ num(r.l1_median_latency_h, 1) }}</td>
              <td class="num muted">{{ num(r.l1_p90_latency_h, 1) }}</td>
              <td class="num">{{ pct(r.l1_median_fpr) }}</td>
              <td class="num">{{ pct(r.l2_detect_rate) }}</td>
              <td class="num">{{ num(r.l2_median_latency_h, 1) }}</td>
              <td class="num muted">{{ num(r.median_lead_h_both_detected, 1) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="split even" style="margin-top: 16px">
      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">L1 中位检出延迟对比</div>
            <div class="panel-desc">四种输入统计量在不同漂移场景下的响应速度（小时）</div>
          </div>
        </div>
        <div ref="chartEl" class="chart" style="height: 286px"></div>
      </div>

      <div class="stack">
        <div class="panel" v-if="h3">
          <div class="panel-head">
            <div>
              <div class="panel-title">{{ h3.hypothesis ?? "H3'" }} · 事后新假设</div>
              <div class="panel-desc">{{ h3.rule }}</div>
            </div>
            <span class="tag" :class="statusClass(h3.status)">{{ statusText(h3.status) }}</span>
          </div>
          <div class="kv">
            <div v-for="s in h3.scenarios ?? []" :key="s.scenario" class="kv-item">
              <span class="kv-key">
                {{ s.scenario }}
                <span class="muted">
                  · L1 12h 内 {{ pct(s.l1_within_12h_rate) }} ·
                  L2 {{ num(s.l2_median_latency_h, 0) }} h
                </span>
              </span>
              <span class="kv-val">
                <span class="tag" :class="s.success ? 'ok' : 'warn'">{{ s.success ? '满足' : '不满足' }}</span>
              </span>
            </div>
          </div>
          <div class="divider"></div>
          <div class="muted" style="line-height: 1.7">
            冻结假设 H3 的判定不变（不可判定）：stride=24 使「提前 12 步」等价于「早一个起点」，
            该假设在原设计下无法被检验；H3' 是事后提出的新假设，不得替代 H3。
          </div>
        </div>

        <div class="hint warn" v-else>
          当前数据源为 W5 预演，尚未生成小时级 H3' 判定结果。
        </div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-head">
        <div>
          <div class="panel-title">事件记录</div>
          <div class="panel-desc">来自本地 SQLite monitoring_events，共 {{ events.length }} 条</div>
        </div>
        <RouterLink to="/alerts" class="link-btn">查看告警事件</RouterLink>
      </div>
      <div class="table-wrap" v-if="events.length" style="max-height: 420px; overflow-y: auto">
        <table>
          <thead>
            <tr>
              <th>层</th>
              <th>场景</th>
              <th>事件时间</th>
              <th>统计量</th>
              <th>阈值</th>
              <th>延迟（步）</th>
              <th>说明</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in events" :key="e.id">
              <td><span class="tag" :class="e.layer === 'L1' ? 'info' : 'warn'">{{ e.layer }}</span></td>
              <td>{{ e.scenario }}</td>
              <td class="num muted">{{ (e.event_ts || '').slice(0, 16) }}</td>
              <td class="num">{{ num(e.statistic, 3) }}</td>
              <td class="num muted">{{ num(e.threshold, 3) }}</td>
              <td class="num">{{ e.latency_steps ?? '未检测' }}</td>
              <td class="muted">{{ e.detail ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="table-empty">还没有事件记录</div>
    </div>
  </template>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { DriftResponse, DriftRow, MonitoringEvent } from '../api'

interface H3Scenario {
  scenario: string
  success: boolean
  l1_within_12h_rate: number
  l1_median_latency_h: number
  l2_median_latency_h: number
}

interface H3Prime {
  hypothesis?: string
  status?: string
  rule?: string
  scenarios?: H3Scenario[]
}

interface StatCard {
  label: string
  value: string
  unit: string
  note: string
  icon: string
  tone: string
}

const drift = ref<DriftResponse | null>(null)
const events = ref<MonitoringEvent[]>([])
const loading = ref(false)
const variant = ref('window6')
const chartEl = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

const variants = computed(() => drift.value?.variants ?? ['window24', 'window6', 'ewma6', 'cusum'])
const allRows = computed<DriftRow[]>(() => drift.value?.summary ?? [])
const rows = computed(() => allRows.value.filter((r) => (r.variant ?? '') === variant.value))
const primaryRows = computed(() => {
  const v = drift.value?.primary_variant ?? 'window6'
  return allRows.value.filter((r) => (r.variant ?? '') === v)
})

const h3 = computed<H3Prime | null>(() => {
  const h = drift.value?.hypotheses as Record<string, unknown> | null | undefined
  if (!h) return null
  if (h.hypothesis === "H3'") return h as unknown as H3Prime
  return null
})

const num = (v?: number | null, digits = 2) => (v == null ? '—' : v.toFixed(digits))
const pct = (v?: number | null) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`)
const fastEnough = (v?: number) => (v ?? 0) >= 0.8

function median(values: number[]) {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

const statusText = (s?: string) =>
  s === 'supported' ? '支持' : s === 'not_supported' ? '未支持' : '不可判定'
const statusClass = (s?: string) =>
  s === 'supported' ? 'ok' : s === 'not_supported' ? 'bad' : 'warn'

const statCards = computed<StatCard[]>(() => {
  const list = primaryRows.value
  const within = list.map((r) => r.l1_within_12h_rate).filter((v): v is number => v != null)
  const l1 = list.map((r) => r.l1_median_latency_h).filter((v): v is number => v != null)
  const l2 = list.map((r) => r.l2_median_latency_h).filter((v): v is number => v != null)
  const fpr = list.map((r) => r.l1_median_fpr).filter((v): v is number => v != null)
  return [
    {
      label: '12h 内检出率',
      value: within.length ? `${(within.reduce((a, b) => a + b, 0) / within.length * 100).toFixed(0)}` : '—',
      unit: '%',
      note: `主变体 ${drift.value?.primary_variant ?? 'window6'} · 三场景平均`,
      icon: 'zap',
      tone: '',
    },
    {
      label: 'L1 中位延迟',
      value: num(median(l1), 1),
      unit: 'h',
      note: '只看输入，无需等待真实值',
      icon: 'pulse',
      tone: 'teal',
    },
    {
      label: 'L2 中位延迟',
      value: num(median(l2), 1),
      unit: 'h',
      note: '需真实值回填，至少 +H',
      icon: 'clock',
      tone: 'violet',
    },
    {
      label: '参考期误报率',
      value: fpr.length ? (fpr.reduce((a, b) => a + b, 0) / fpr.length * 100).toFixed(1) : '—',
      unit: '%',
      note: '目标 ≤ 5%',
      icon: 'alert',
      tone: 'amber',
    },
  ]
})

function renderChart() {
  if (!chart) return
  const scenarios = [...new Set(allRows.value.map((r) => r.scenario))]
  const palette: Record<string, string> = {
    window24: '#94a3b8',
    window6: '#2563eb',
    ewma6: '#10b981',
    cusum: '#f59e0b',
  }
  chart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 44, right: 14, top: 40, bottom: 28 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#fff',
        borderColor: '#e7ecf5',
        textStyle: { color: '#33415c', fontSize: 12 },
        extraCssText: 'box-shadow: 0 8px 24px rgba(16,26,46,.10); border-radius: 10px;',
        axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(37,99,235,.05)' } },
      },
      legend: {
        top: 0,
        right: 0,
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: '#7b8ba6', fontSize: 11 },
        data: variants.value,
      },
      xAxis: {
        type: 'category',
        data: scenarios,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#e2e8f2' } },
        axisLabel: { color: '#8494ad', fontSize: 10, interval: 0 },
      },
      yAxis: {
        type: 'value',
        name: 'h',
        nameTextStyle: { color: '#8494ad', fontSize: 10 },
        axisLabel: { color: '#8494ad', fontSize: 10 },
        splitLine: { lineStyle: { color: '#f0f4fa' } },
      },
      series: variants.value.map((v) => ({
        name: v,
        type: 'bar',
        barMaxWidth: 18,
        data: scenarios.map(
          (s) => allRows.value.find((r) => r.scenario === s && r.variant === v)?.l1_median_latency_h ?? null,
        ),
        itemStyle: { color: palette[v] ?? '#7c5cf0', borderRadius: [4, 4, 0, 0] },
      })),
    },
    true,
  )
}

async function load() {
  loading.value = true
  const [d, e] = await Promise.allSettled([api.drift(), api.events(200)])
  if (d.status === 'fulfilled') {
    drift.value = d.value
    if (d.value.primary_variant) variant.value = d.value.primary_variant
    if (d.value.variants?.length && !d.value.variants.includes(variant.value)) {
      variant.value = d.value.variants[0]
    }
  }
  if (e.status === 'fulfilled') events.value = e.value.items
  await nextTick()
  if (!chart && chartEl.value) {
    chart = echarts.init(chartEl.value)
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(chartEl.value)
  }
  renderChart()
  loading.value = false
}

onMounted(load)

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>
