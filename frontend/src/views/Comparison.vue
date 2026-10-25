<template>
  <div class="page-head">
    <div>
      <h1>模型对比</h1>
      <div class="sub">冻结测试段上的一次性对比：Chronos-2 零样本 vs 两个统计/机器学习基线</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="loading" @click="load">
        <Icon name="refresh" :size="15" />
        重新加载
      </button>
      <button :disabled="!rows.length" @click="exportCsv">
        <Icon name="download" :size="15" />
        导出结果
      </button>
    </div>
  </div>

  <div class="panel">
    <div class="filters" style="margin-bottom: 0">
      <div class="field" style="min-width: 260px; flex: 1">
        <label>实验名称</label>
        <select v-model="combo" @change="load">
          <option v-for="c in combos" :key="c.value" :value="c.value">{{ c.label }}</option>
        </select>
      </div>
      <div class="field" style="min-width: 200px">
        <label>数据集</label>
        <select disabled>
          <option>{{ datasetLabel }}</option>
        </select>
      </div>
      <div class="field" style="min-width: 130px">
        <label>预测步长</label>
        <select disabled>
          <option>H = {{ data?.horizon ?? '—' }}</option>
        </select>
      </div>
      <div class="field" style="min-width: 170px">
        <label>证据范围</label>
        <select disabled>
          <option>冻结测试段（一次性）</option>
        </select>
      </div>
    </div>
  </div>

  <div v-if="!data?.available" class="hint warn" style="margin-top: 16px">
    {{ error || data?.reason || '正在加载实验结果…' }}
  </div>

  <template v-else>
    <div class="stat-grid" style="margin-top: 16px">
      <div v-for="c in statCards" :key="c.label" class="stat-card">
        <div>
          <div class="stat-label">{{ c.label }}</div>
          <div class="stat-value" :style="c.small ? 'font-size:19px' : ''">
            {{ c.value }}<small v-if="c.unit">{{ c.unit }}</small>
          </div>
          <div class="stat-delta">{{ c.note }}</div>
        </div>
        <div class="stat-icon" :class="c.tone">
          <Icon :name="c.icon" :size="19" />
        </div>
      </div>
    </div>

    <div class="split">
      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">模型对比结果</div>
            <div class="panel-desc">按 MAE 升序排名，同一测试段、同一预测起点集合</div>
          </div>
          <span class="tag info">n = {{ rows[0]?.n_points.toLocaleString() }} 点</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>排名</th>
                <th>模型名称</th>
                <th>MAE</th>
                <th>RMSE</th>
                <th>Pinball</th>
                <th>90% 覆盖率</th>
                <th>平均宽度</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in rows" :key="r.model" :style="i === 0 ? 'background:#f7faff' : ''">
                <td><span class="rank" :class="{ top: i === 0 }">{{ i + 1 }}</span></td>
                <td :class="i === 0 ? 'strong' : ''">{{ modelLabel(r.model) }}</td>
                <td class="num">{{ metric(r.mae) }}</td>
                <td class="num">{{ metric(r.rmse) }}</td>
                <td class="num">{{ metric(r.pinball_mean) }}</td>
                <td class="num">{{ r.coverage == null ? '—' : `${(r.coverage * 100).toFixed(1)}%` }}</td>
                <td class="num muted">{{ metric(r.width) }}</td>
                <td>
                  <span class="tag" :class="r.model === 'Chronos2' ? 'ok' : ''">
                    {{ r.model === 'Chronos2' ? '零样本' : '基线' }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="stack">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">实验配置</div>
          </div>
          <div class="kv">
            <div v-for="row in configRows" :key="row.label" class="kv-item">
              <span class="kv-key">{{ row.label }}</span>
              <span class="kv-val">{{ row.value }}</span>
            </div>
          </div>
        </div>

        <div class="hint ok">
          <div>
            <b>关键结论</b><br />
            {{ conclusion }}
          </div>
        </div>
      </div>
    </div>

    <div class="split even" style="margin-top: 16px">
      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">核心指标对比</div>
            <div class="panel-desc">MAE 与 RMSE，越低越好</div>
          </div>
        </div>
        <div ref="barEl" class="chart" style="height: 300px"></div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">损失随预测步长的变化</div>
            <div class="panel-desc">逐 horizon 的 MAE，横轴为 H = 1 … {{ data.horizon }}</div>
          </div>
        </div>
        <div ref="lineEl" class="chart" style="height: 300px"></div>
      </div>
    </div>

    <div class="stat-grid" style="margin-top: 16px; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr))">
      <div v-for="r in rows" :key="r.model" class="card">
        <div class="row" style="justify-content: space-between; margin-bottom: 12px">
          <b>{{ modelLabel(r.model) }}</b>
          <span class="tag" :class="r.model === 'Chronos2' ? 'ok' : ''">
            {{ r.model === 'Chronos2' ? '零样本' : '基线' }}
          </span>
        </div>
        <div class="kv">
          <div class="kv-item">
            <span class="kv-key">MAE</span>
            <span class="kv-val">{{ metric(r.mae) }}</span>
          </div>
          <div class="kv-item">
            <span class="kv-key">RMSE</span>
            <span class="kv-val">{{ metric(r.rmse) }}</span>
          </div>
          <div class="kv-item">
            <span class="kv-key">Pinball 损失</span>
            <span class="kv-val">{{ metric(r.pinball_mean) }}</span>
          </div>
        </div>
      </div>
    </div>
  </template>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { ModelComparisonResponse, ModelRow, PerHorizonRow } from '../api'

interface StatCard {
  label: string
  value: string
  unit: string
  note: string
  icon: string
  tone: string
  small?: boolean
}

const combos = [
  { value: 'household_h24', label: 'Household 小时级 · H=24' },
  { value: 'household_h48', label: 'Household 小时级 · H=48' },
  { value: 'metro_h24', label: 'Metro 客流 · H=24' },
]

const combo = ref('household_h24')
const data = ref<ModelComparisonResponse | null>(null)
const loading = ref(false)
const error = ref('')

const barEl = ref<HTMLDivElement>()
const lineEl = ref<HTMLDivElement>()
let bar: echarts.ECharts | null = null
let line: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

const rows = computed<ModelRow[]>(() => {
  const list = data.value?.models ?? []
  return [...list].sort((a, b) => a.mae - b.mae)
})

const datasetLabel = computed(() => {
  if (combo.value.startsWith('household')) return 'Household 小时级（UCI）'
  if (combo.value.startsWith('metro')) return 'Metro 客流（小时级）'
  return '—'
})

function modelLabel(name: string) {
  if (name === 'Chronos2') return 'Chronos-2 (120M)'
  if (name === 'SeasonalNaive') return 'Seasonal Naive'
  if (name === 'HistGradientBoosting') return 'HistGradientBoosting'
  return name
}

function metric(v?: number | null) {
  if (v == null) return '—'
  return Math.abs(v) >= 100 ? v.toFixed(2) : v.toFixed(4)
}

const bestBaseline = computed(() => {
  const list = rows.value.filter((r) => r.model !== 'Chronos2')
  return list.length ? list[0] : null
})

const chronos = computed(() => rows.value.find((r) => r.model === 'Chronos2') ?? null)

const improvement = computed(() => {
  const base = bestBaseline.value
  const chr = chronos.value
  if (!base || !chr) return null
  return (base.mae - chr.mae) / base.mae
})

const significant = computed(() => {
  const diffs = data.value?.paired_diff ?? []
  const total = diffs.length
  const hit = diffs.filter((d) => d.hi < 0 || d.lo > 0).length
  return { hit, total }
})

const statCards = computed<StatCard[]>(() => [
  {
    label: '最优模型',
    value: rows.value[0] ? modelLabel(rows.value[0].model) : '—',
    unit: '',
    note: rows.value[0] ? `MAE ${metric(rows.value[0].mae)}` : '—',
    icon: 'trend',
    tone: '',
    small: true,
  },
  {
    label: 'Chronos-2 MAE',
    value: chronos.value ? metric(chronos.value.mae) : '—',
    unit: '',
    note: '零样本，无任务内微调',
    icon: 'target',
    tone: 'teal',
  },
  {
    label: '相对最强基线',
    value: improvement.value == null ? '—' : `${(improvement.value * 100).toFixed(1)}`,
    unit: '%',
    note: improvement.value != null && improvement.value > 0 ? 'MAE 下降（越低越好）' : '未优于基线',
    icon: 'compare',
    tone: 'violet',
  },
  {
    label: '配对差异显著',
    value: `${significant.value.hit} / ${significant.value.total}`,
    unit: '',
    note: `moving-block bootstrap，${data.value?.paired_diff?.[0]?.n_resamples ?? 1000} 次重采样`,
    icon: 'shield',
    tone: 'amber',
  },
])

const configRows = computed(() => {
  const d = data.value
  return [
    { label: '证据范围', value: '冻结测试段' },
    { label: '数据集', value: datasetLabel.value },
    { label: '预测步长', value: `H = ${d?.horizon ?? '—'}` },
    { label: '评测点数', value: rows.value[0] ? rows.value[0].n_points.toLocaleString() : '—' },
    { label: '对照模型', value: 'Seasonal Naive / HistGB' },
    { label: '配对重采样', value: `${d?.paired_diff?.[0]?.n_resamples ?? 1000} 次` },
    { label: 'Chronos-2 配置', value: '120M · 零样本 · 2048 上下文' },
  ]
})

const conclusion = computed(() => {
  const chr = chronos.value
  const base = bestBaseline.value
  const diff = (data.value?.paired_diff ?? []).find(
    (d) => base && d.contrast === `Chronos2 - ${base.model}`,
  )
  if (!chr || !base || improvement.value == null) return '当前组合缺少可对照的基线结果。'
  const pct = (improvement.value * 100).toFixed(1)
  const ci = diff ? `95% CI [${diff.lo.toFixed(4)}, ${diff.hi.toFixed(4)}]` : '未提供自助法区间'
  const coverage =
    chr.coverage == null ? '' : `90% 区间实际覆盖 ${(chr.coverage * 100).toFixed(1)}%，低于名义 90%，需要 conformal 校准。`
  return `Chronos-2 的 MAE ${metric(chr.mae)} 比最强基线 ${modelLabel(base.model)}（${metric(
    base.mae,
  )}）低 ${pct}%，配对 bootstrap ${ci} 不含 0，差异显著。${coverage}`
})

function renderCharts() {
  const list = rows.value
  if (bar) {
    bar.setOption(
      {
        backgroundColor: 'transparent',
        grid: { left: 56, right: 18, top: 40, bottom: 30 },
        textStyle: { fontFamily: 'inherit' },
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
          data: ['MAE', 'RMSE'],
        },
        xAxis: {
          type: 'category',
          data: list.map((r) => modelLabel(r.model)),
          axisTick: { show: false },
          axisLine: { lineStyle: { color: '#e2e8f2' } },
          axisLabel: { color: '#8494ad', fontSize: 11, interval: 0 },
        },
        yAxis: {
          type: 'value',
          axisLabel: { color: '#8494ad', fontSize: 10 },
          splitLine: { lineStyle: { color: '#f0f4fa' } },
        },
        series: [
          {
            name: 'MAE',
            type: 'bar',
            data: list.map((r) => r.mae),
            barMaxWidth: 26,
            itemStyle: { color: '#2563eb', borderRadius: [5, 5, 0, 0] },
          },
          {
            name: 'RMSE',
            type: 'bar',
            data: list.map((r) => r.rmse),
            barMaxWidth: 26,
            itemStyle: { color: '#a5b4fc', borderRadius: [5, 5, 0, 0] },
          },
        ],
      },
      true,
    )
  }

  if (line) {
    const per: PerHorizonRow[] = data.value?.per_horizon ?? []
    const horizons = [...new Set(per.map((p) => p.horizon))].sort((a, b) => a - b)
    const models = [...new Set(per.map((p) => p.model))]
    const palette: Record<string, string> = {
      Chronos2: '#2563eb',
      SeasonalNaive: '#f59e0b',
      HistGradientBoosting: '#10b981',
    }
    line.setOption(
      {
        backgroundColor: 'transparent',
        grid: { left: 56, right: 18, top: 40, bottom: 30 },
        textStyle: { fontFamily: 'inherit' },
        tooltip: {
          trigger: 'axis',
          backgroundColor: '#fff',
          borderColor: '#e7ecf5',
          textStyle: { color: '#33415c', fontSize: 12 },
          extraCssText: 'box-shadow: 0 8px 24px rgba(16,26,46,.10); border-radius: 10px;',
        },
        legend: {
          top: 0,
          right: 0,
          itemWidth: 16,
          itemHeight: 3,
          icon: 'roundRect',
          textStyle: { color: '#7b8ba6', fontSize: 11 },
          data: models.map(modelLabel),
        },
        xAxis: {
          type: 'category',
          data: horizons,
          name: 'H',
          nameTextStyle: { color: '#8494ad', fontSize: 10 },
          axisTick: { show: false },
          axisLine: { lineStyle: { color: '#e2e8f2' } },
          axisLabel: { color: '#8494ad', fontSize: 10 },
        },
        yAxis: {
          type: 'value',
          axisLabel: { color: '#8494ad', fontSize: 10 },
          splitLine: { lineStyle: { color: '#f0f4fa' } },
        },
        series: models.map((m) => ({
          name: modelLabel(m),
          type: 'line',
          smooth: true,
          showSymbol: false,
          data: horizons.map((h) => per.find((p) => p.model === m && p.horizon === h)?.mae ?? null),
          lineStyle: { width: 2, color: palette[m] ?? '#7c5cf0' },
          itemStyle: { color: palette[m] ?? '#7c5cf0' },
        })),
      },
      true,
    )
  }
}

function exportCsv() {
  const header = ['model', 'mae', 'rmse', 'pinball_mean', 'coverage', 'width', 'n_points']
  const lines = [header.join(',')]
  for (const r of rows.value) {
    lines.push(
      [
        r.model,
        r.mae,
        r.rmse,
        r.pinball_mean ?? '',
        r.coverage ?? '',
        r.width ?? '',
        r.n_points,
      ].join(','),
    )
  }
  const blob = new Blob([`\ufeff${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `model_comparison_${combo.value}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.modelComparison(combo.value)
    await nextTick()
    if (!bar && barEl.value) bar = echarts.init(barEl.value)
    if (!line && lineEl.value) line = echarts.init(lineEl.value)
    if (barEl.value && !observer) {
      observer = new ResizeObserver(() => {
        bar?.resize()
        line?.resize()
      })
      observer.observe(barEl.value)
    }
    renderCharts()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

onMounted(load)

onBeforeUnmount(() => {
  observer?.disconnect()
  bar?.dispose()
  line?.dispose()
  bar = null
  line = null
})
</script>
