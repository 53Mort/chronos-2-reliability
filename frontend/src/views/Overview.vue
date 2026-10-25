<template>
  <div class="page-head">
    <div>
      <h1>系统总览</h1>
      <div class="sub">Chronos-2 零样本多步预测 · 冻结测试段结果 · 全部推理在本机完成</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="loading" @click="load">
        <Icon name="refresh" :size="15" />
        刷新
      </button>
    </div>
  </div>

  <div v-if="error" class="hint bad">{{ error }}</div>

  <div class="stat-grid">
    <div v-for="c in cards" :key="c.label" class="stat-card">
      <div>
        <div class="stat-label">{{ c.label }}</div>
        <div class="stat-value">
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
          <div class="panel-title">预测任务运行概览</div>
          <div class="panel-desc">
            <template v-if="latest">
              任务 #{{ latest.id }} · {{ latest.dataset_name }} · 起点 {{ latest.origin_ts }} · H={{ latest.horizon }}
            </template>
            <template v-else>暂无已完成的预测任务</template>
          </div>
        </div>
        <div class="panel-tools">
          <span v-if="latest" class="tag info">真实值 vs 预测区间</span>
        </div>
      </div>

      <TimeSeriesChart v-if="latest" :context="latest.context" :points="latest.points" :height="500" />
      <div v-else class="placeholder">运行一次预测后，这里会显示真实值与预测区间</div>
    </div>

    <div class="stack">
      <div class="panel">
        <div class="panel-head">
          <div class="panel-title">系统状态</div>
        </div>
        <div class="kv">
          <div v-for="row in status" :key="row.label" class="kv-item">
            <span class="kv-key">
              <Icon :name="row.icon" :size="15" />
              {{ row.label }}
            </span>
            <span class="kv-val">
              <span v-if="row.tag" class="tag" :class="row.tag.tone">{{ row.tag.text }}</span>
              <template v-else>{{ row.value }}</template>
            </span>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">任务调用统计</div>
            <div class="panel-desc">最近 7 天的成功 / 失败次数</div>
          </div>
        </div>
        <div ref="barEl" class="chart sm"></div>
      </div>
    </div>
  </div>

  <div class="panel" style="margin-top: 16px">
    <div class="panel-head">
      <div>
        <div class="panel-title">最近任务</div>
        <div class="panel-desc">最新 8 条预测任务，完整记录见「实验记录」</div>
      </div>
      <RouterLink to="/history" class="link-btn">查看全部</RouterLink>
    </div>
    <div class="table-wrap">
      <table v-if="tasks.length">
        <thead>
          <tr>
            <th>任务名称</th>
            <th>数据集</th>
            <th>模型</th>
            <th>H</th>
            <th>起点</th>
            <th>状态</th>
            <th>MAE</th>
            <th>创建时间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in tasks" :key="t.id">
            <td class="strong">预测任务 #{{ t.id }}</td>
            <td>{{ t.dataset_name }}</td>
            <td class="muted mono">Chronos-2</td>
            <td class="num">{{ t.horizon }}</td>
            <td class="num muted">{{ (t.origin_ts || '').slice(0, 16) }}</td>
            <td>
              <span class="tag" :class="t.status === 'completed' ? 'ok' : t.status === 'failed' ? 'bad' : 'warn'">
                {{ statusText(t.status) }}
              </span>
            </td>
            <td class="num">{{ t.metrics?.mae != null ? t.metrics.mae.toFixed(4) : '—' }}</td>
            <td class="num muted">{{ (t.created_at || '').slice(0, 16).replace('T', ' ') }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="table-empty">暂无任务记录</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import TimeSeriesChart from '../components/TimeSeriesChart.vue'
import { api } from '../api'
import type { ForecastListItem, ForecastPayload, Summary } from '../api'

interface StatusRow {
  label: string
  icon: string
  value?: string
  tag?: { text: string; tone: string }
}

const summary = ref<Summary | null>(null)
const latest = ref<ForecastPayload | null>(null)
const tasks = ref<ForecastListItem[]>([])
const error = ref('')
const loading = ref(false)

const barEl = ref<HTMLDivElement>()
let bar: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

const cards = computed(() => {
  const s = summary.value
  return [
    {
      label: '数据集数量',
      value: s?.datasets ?? '—',
      unit: '个',
      note: s ? `已完成预处理 ${s.datasets} / ${s.datasets}` : '等待加载',
      icon: 'layers',
      tone: '',
    },
    {
      label: '预测任务',
      value: s?.forecasts ?? '—',
      unit: '次',
      note: s ? `完成 ${s.completed} · 失败 ${s.failed}` : '等待加载',
      icon: 'forecast',
      tone: 'teal',
    },
    {
      label: '平均 Pinball 损失',
      value: s?.avg_pinball != null ? s.avg_pinball.toFixed(4) : '—',
      unit: '',
      note: s?.avg_coverage != null ? `平均 90% 区间覆盖 ${(s.avg_coverage * 100).toFixed(1)}%` : '等待加载',
      icon: 'target',
      tone: 'violet',
    },
    {
      label: '监测事件',
      value: s?.monitoring_events ?? '—',
      unit: '条',
      note: 'L1 输入层 / L2 回填误差',
      icon: 'alert',
      tone: 'amber',
    },
  ]
})

const status = computed<StatusRow[]>(() => {
  const s = summary.value
  return [
    {
      label: 'Chronos-2 模型',
      icon: 'cpu',
      tag: { text: '已就绪', tone: 'ok' },
    },
    {
      label: '推理设备',
      icon: 'server',
      value: (s?.model?.device ?? '—').toUpperCase(),
    },
    {
      label: '上下文长度',
      icon: 'box',
      value: `${s?.model?.context_length ?? '—'} 小时`,
    },
    {
      label: '数据存储',
      icon: 'dataset',
      value: s ? `正常 · ${s.datasets} 个数据集` : '—',
    },
    {
      label: '最近运行',
      icon: 'clock',
      value: s?.last_forecast ? s.last_forecast.created_at.slice(0, 16).replace('T', ' ') : '—',
    },
  ]
})

function statusText(status: string) {
  if (status === 'completed') return '已完成'
  if (status === 'failed') return '失败'
  if (status === 'running') return '运行中'
  return status
}

function renderBar() {
  if (!bar) return
  const daily = [...(summary.value?.daily ?? [])].reverse()
  bar.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 34, right: 8, top: 28, bottom: 24 },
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
        data: ['成功', '失败'],
      },
      xAxis: {
        type: 'category',
        data: daily.map((d) => d.date.slice(5)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#e2e8f2' } },
        axisLabel: { color: '#8494ad', fontSize: 10 },
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: '#8494ad', fontSize: 10 },
        splitLine: { lineStyle: { color: '#f0f4fa' } },
      },
      series: [
        {
          name: '成功',
          type: 'bar',
          data: daily.map((d) => d.completed),
          barMaxWidth: 22,
          itemStyle: { color: '#2563eb', borderRadius: [4, 4, 0, 0] },
        },
        {
          name: '失败',
          type: 'bar',
          data: daily.map((d) => d.failed),
          barMaxWidth: 22,
          itemStyle: { color: '#e5484d', borderRadius: [4, 4, 0, 0] },
        },
      ],
    },
    true,
  )
}

async function load() {
  loading.value = true
  error.value = ''
  const [s, f] = await Promise.allSettled([api.summary(), api.forecasts(8)])
  if (s.status === 'fulfilled') summary.value = s.value
  else error.value = `总览数据加载失败：${(s.reason as Error).message}`
  if (f.status === 'fulfilled') tasks.value = f.value.items

  const last = summary.value?.last_forecast
  if (last) {
    const d = await Promise.allSettled([api.forecast(last.id)])
    if (d[0].status === 'fulfilled') latest.value = d[0].value
  }
  await nextTick()
  renderBar()
  loading.value = false
}

onMounted(async () => {
  await nextTick()
  if (barEl.value) {
    bar = echarts.init(barEl.value)
    observer = new ResizeObserver(() => bar?.resize())
    observer.observe(barEl.value)
  }
  await load()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  bar?.dispose()
  bar = null
})
</script>
