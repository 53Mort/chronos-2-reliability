<template>
  <div class="page-head">
    <div>
      <h1>数据集管理</h1>
      <div class="sub">注册、上传与校验时间序列；所有预测任务都基于这里的数据集</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="busy" @click="refresh">
        <Icon name="refresh" :size="15" />
        刷新
      </button>
      <button class="ghost" :disabled="busy" @click="fileInput?.click()">
        <Icon name="upload" :size="15" />
        上传 CSV
      </button>
      <button :disabled="busy" @click="registerSample">
        <Icon name="zap" :size="15" />
        注册内置样例
      </button>
      <input ref="fileInput" type="file" accept=".csv" style="display: none" @change="onFile" />
    </div>
  </div>

  <div v-if="message" class="hint ok" style="margin-bottom: 14px">{{ message }}</div>
  <div v-if="error" class="hint bad" style="margin-bottom: 14px">{{ error }}</div>

  <div class="stat-grid">
    <div class="stat-card">
      <div>
        <div class="stat-label">数据集总数</div>
        <div class="stat-value">{{ datasets.length }}<small>个</small></div>
        <div class="stat-delta">含内置样例与本地上传</div>
      </div>
      <div class="stat-icon"><Icon name="layers" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">可用数据集</div>
        <div class="stat-value">{{ available }}<small>个</small></div>
        <div class="stat-delta">行数 ≥ 300 且时间轴可解析</div>
      </div>
      <div class="stat-icon teal"><Icon name="check" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">待校验</div>
        <div class="stat-value">{{ pending }}<small>个</small></div>
        <div class="stat-delta">有效行数不足或尚未解析</div>
      </div>
      <div class="stat-icon amber"><Icon name="alert" :size="19" /></div>
    </div>
  </div>

  <div class="panel">
    <div class="filters">
      <div class="field" style="flex: 1; min-width: 220px">
        <label>搜索数据集</label>
        <input v-model.trim="q" placeholder="按名称或目标列搜索" />
      </div>
      <div class="field">
        <label>数据来源</label>
        <select v-model="sourceFilter">
          <option value="all">全部来源</option>
          <option value="sample">内置样例</option>
          <option value="upload">本地上传</option>
        </select>
      </div>
      <div class="field">
        <label>时间频率</label>
        <select v-model="freqFilter">
          <option value="all">全部频率</option>
          <option value="1">小时级</option>
          <option value="24">日级</option>
        </select>
      </div>
      <button class="ghost" @click="resetFilters">
        <Icon name="filter" :size="15" />
        重置
      </button>
    </div>

    <div class="table-wrap">
      <table v-if="filtered.length">
        <thead>
          <tr>
            <th>数据集名称</th>
            <th>来源</th>
            <th>时间范围</th>
            <th>频率</th>
            <th>序列数</th>
            <th>行数</th>
            <th>缺失率</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in filtered" :key="d.id" :style="d.id === selectedId ? 'background:#f7faff' : ''">
            <td class="strong">{{ d.name }}</td>
            <td>
              <span class="tag" :class="sourceOf(d) === '内置样例' ? 'info' : 'violet'">{{ sourceOf(d) }}</span>
            </td>
            <td class="num muted">{{ shortTs(d.start_ts) }} → {{ shortTs(d.end_ts) }}</td>
            <td class="num">{{ freqLabel(d.id) }}</td>
            <td class="num">{{ qualityOf(d.id)?.series ?? '—' }}</td>
            <td class="num">{{ d.n_rows.toLocaleString() }}</td>
            <td class="num">{{ missLabel(d.id) }}</td>
            <td>
              <span class="tag" :class="isUsable(d.id) ? 'ok' : 'warn'">
                {{ isUsable(d.id) ? '可用' : '待校验' }}
              </span>
            </td>
            <td>
              <button class="link-btn" @click="select(d.id)">预览</button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-else-if="datasets.length" class="table-empty">没有符合筛选条件的数据集</div>
      <div v-else class="table-empty">还没有数据集，先注册内置样例或上传 CSV。</div>
    </div>
  </div>

  <div class="split" style="margin-top: 16px">
    <div class="panel">
      <div class="panel-head">
        <div>
          <div class="panel-title">数据预览</div>
          <div class="panel-desc">
            {{ current ? `${current.name} · 最近 ${current.points.length} 个时间点` : '选择一条数据集查看预览' }}
          </div>
        </div>
        <div class="legend">
          <span><i style="background: #2563eb"></i>目标值 y</span>
          <span><i style="background: #d97706"></i>插值点</span>
        </div>
      </div>
      <div ref="chartEl" class="chart" style="height: 268px"></div>
      <div v-if="current" class="row" style="margin-top: 12px; gap: 8px">
        <span class="tag">时间戳 timestamp</span>
        <span class="tag">目标列 {{ current.target }}</span>
        <span class="tag">行数 {{ current.quality.rows.toLocaleString() }}</span>
        <span class="tag">跨度 {{ Math.round(current.quality.span_hours) }} h</span>
        <span class="tag">频率 {{ current.quality.frequency_hours }} h</span>
      </div>
    </div>

    <div class="panel">
      <div class="panel-head">
        <div>
          <div class="panel-title">数据质量检查</div>
          <div class="panel-desc">直接读取 parquet 校验，不触发任何模型推理</div>
        </div>
      </div>
      <div v-if="current" class="kv">
        <div v-for="row in qualityRows" :key="row.label" class="kv-item">
          <span class="kv-key">
            <Icon :name="row.icon" :size="15" />
            {{ row.label }}
          </span>
          <span class="kv-val">
            <span class="tag" :class="row.tone">{{ row.text }}</span>
          </span>
        </div>
      </div>
      <div v-else class="empty">暂无数据</div>

      <div class="divider"></div>
      <div class="hint">
        <Icon name="alert" :size="16" />
        <div>
          缺失率只统计原始空值；<b>插值点</b>由预处理按时间线性插值补齐，仅用于保证输入时间轴连续，不参与任何指标计算。
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { Dataset, DatasetPreview } from '../api'

const datasets = ref<Dataset[]>([])
const previews = ref<Record<number, DatasetPreview>>({})
const selectedId = ref<number | null>(null)
const q = ref('')
const sourceFilter = ref('all')
const freqFilter = ref('all')
const busy = ref(false)
const message = ref('')
const error = ref('')

const fileInput = ref<HTMLInputElement>()
const chartEl = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

const current = computed(() => (selectedId.value ? previews.value[selectedId.value] ?? null : null))

function sourceOf(d: Dataset) {
  return /upload/i.test(d.path) ? '本地上传' : '内置样例'
}

function qualityOf(id: number) {
  return previews.value[id]?.quality
}

function isUsable(id: number) {
  const quality = qualityOf(id)
  return quality ? quality.rows >= 300 : false
}

function freqLabel(id: number) {
  const quality = qualityOf(id)
  return quality ? `${quality.frequency_hours} h` : '—'
}

function missLabel(id: number) {
  const quality = qualityOf(id)
  if (!quality) return '—'
  return `${(quality.missing_ratio * 100).toFixed(2)}%`
}

function shortTs(ts: string) {
  return (ts || '').slice(0, 10)
}

const filtered = computed(() => {
  return datasets.value.filter((d) => {
    const text = `${d.name} ${d.target}`.toLowerCase()
    if (q.value && !text.includes(q.value.toLowerCase())) return false
    if (sourceFilter.value === 'sample' && sourceOf(d) !== '内置样例') return false
    if (sourceFilter.value === 'upload' && sourceOf(d) !== '本地上传') return false
    if (freqFilter.value !== 'all') {
      const quality = qualityOf(d.id)
      if (Math.round(quality?.frequency_hours ?? -1) !== Number(freqFilter.value)) return false
    }
    return true
  })
})

const available = computed(() => datasets.value.filter((d) => isUsable(d.id)).length)
const pending = computed(() => datasets.value.length - available.value)

const qualityRows = computed(() => {
  const quality = current.value?.quality
  if (!quality) return []
  return [
    {
      label: '时间连续性',
      icon: 'clock',
      text: quality.continuity >= 0.999 ? '连续' : `${(quality.continuity * 100).toFixed(1)}%`,
      tone: quality.continuity >= 0.999 ? 'ok' : 'warn',
    },
    {
      label: '重复时间戳',
      icon: 'box',
      text: quality.duplicates === 0 ? '无重复' : `${quality.duplicates} 条`,
      tone: quality.duplicates === 0 ? 'ok' : 'bad',
    },
    {
      label: '缺失值统计',
      icon: 'alert',
      text: quality.missing_ratio === 0 ? '无缺失' : `${(quality.missing_ratio * 100).toFixed(2)}%`,
      tone: quality.missing_ratio === 0 ? 'ok' : 'warn',
    },
    {
      label: '插值点占比',
      icon: 'target',
      text: `${(quality.imputed_ratio * 100).toFixed(2)}%`,
      tone: 'info',
    },
    {
      label: '时间频率',
      icon: 'pulse',
      text: `${quality.frequency_hours} h`,
      tone: 'info',
    },
  ]
})

function resetFilters() {
  q.value = ''
  sourceFilter.value = 'all'
  freqFilter.value = 'all'
}

function select(id: number) {
  selectedId.value = id
}

function renderChart() {
  if (!chart) return
  const points = current.value?.points ?? []
  const values = points.map((p) => p.y)
  const imputed = points.map((p) => (p.is_imputed ? p.y : null))

  chart.setOption(
    {
      backgroundColor: 'transparent',
      animationDuration: 300,
      grid: { left: 46, right: 16, top: 18, bottom: 42 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#fff',
        borderColor: '#e7ecf5',
        textStyle: { color: '#33415c', fontSize: 12 },
        extraCssText: 'box-shadow: 0 8px 24px rgba(16,26,46,.10); border-radius: 10px;',
        valueFormatter: (v: number | null) => (v == null ? '—' : v.toFixed(3)),
      },
      xAxis: {
        type: 'category',
        data: points.map((p) => p.timestamp),
        boundaryGap: false,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#e2e8f2' } },
        axisLabel: {
          color: '#8494ad',
          fontSize: 10,
          hideOverlap: true,
          formatter: (v: string) => v.slice(5, 13),
        },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: '#8494ad', fontSize: 10 },
        splitLine: { lineStyle: { color: '#f0f4fa' } },
      },
      series: [
        {
          name: '目标值',
          type: 'line',
          data: values,
          symbol: 'none',
          lineStyle: { color: '#2563eb', width: 1.6 },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(37,99,235,0.18)' },
                { offset: 1, color: 'rgba(37,99,235,0.01)' },
              ],
            },
          },
        },
        {
          name: '插值点',
          type: 'scatter',
          data: imputed,
          symbolSize: 4,
          itemStyle: { color: '#d97706' },
        },
      ],
    },
    true,
  )
}

async function refresh() {
  busy.value = true
  error.value = ''
  try {
    const res = await api.datasets()
    datasets.value = res.items
    const loaded = await Promise.allSettled(res.items.map((d) => api.preview(d.id, 200)))
    const map: Record<number, DatasetPreview> = {}
    loaded.forEach((r, i) => {
      if (r.status === 'fulfilled') map[res.items[i].id] = r.value
    })
    previews.value = map
    if (!selectedId.value || !map[selectedId.value]) {
      selectedId.value = res.items[0]?.id ?? null
    }
    await nextTick()
    renderChart()
  } catch (e) {
    error.value = `数据集加载失败：${(e as Error).message}`
  } finally {
    busy.value = false
  }
}

async function registerSample() {
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const res = await api.registerSample()
    message.value = res.message
    await refresh()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}

async function onFile(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  busy.value = true
  message.value = ''
  error.value = ''
  try {
    const res = await api.upload(file)
    message.value = `${res.message}，共 ${res.rows} 行`
    await refresh()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
    input.value = ''
  }
}

watch(selectedId, async () => {
  await nextTick()
  renderChart()
})

onMounted(async () => {
  await nextTick()
  if (chartEl.value) {
    chart = echarts.init(chartEl.value)
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(chartEl.value)
  }
  await refresh()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>
