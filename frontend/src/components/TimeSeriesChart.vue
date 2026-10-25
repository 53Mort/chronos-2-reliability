<template>
  <div ref="el" class="chart"></div>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ContextPoint, Point } from '../api'

const props = defineProps<{ context: ContextPoint[]; points: Point[] }>()
const el = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

function shortLabel(v: string) {
  return v.slice(5, 16).replace('T', ' ')
}

function render() {
  if (!chart) return
  const ctx = props.context ?? []
  const pts = props.points ?? []
  const x = [...ctx.map((d) => d.timestamp), ...pts.map((p) => p.target_ts)]
  const n = ctx.length
  const pad = new Array(n).fill(null)

  const hist = [...ctx.map((d) => d.y), ...new Array(pts.length).fill(null)]
  const lower = [...pad, ...pts.map((p) => p.q05)]
  const band = [...pad, ...pts.map((p) => Number((p.q95 - p.q05).toFixed(4)))]
  const median = [...pad, ...pts.map((p) => p.q50)]
  const actual = [...pad, ...pts.map((p) => p.actual_value)]

  chart.setOption(
    {
      backgroundColor: 'transparent',
      animationDuration: 300,
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f1520',
        borderColor: '#223047',
        textStyle: { color: '#e6edf7', fontSize: 12 },
        valueFormatter: (v: number | null) => (v == null ? '—' : v.toFixed(3)),
      },
      legend: {
        top: 0,
        right: 0,
        textStyle: { color: '#8fa3bf', fontSize: 12 },
        data: ['历史值', '预测中位数', '真实值', '90% 区间'],
      },
      grid: { left: 52, right: 18, top: 38, bottom: 64 },
      xAxis: {
        type: 'category',
        data: x,
        axisLine: { lineStyle: { color: '#223047' } },
        axisLabel: { color: '#8fa3bf', fontSize: 10, formatter: shortLabel, hideOverlap: true },
      },
      yAxis: {
        type: 'value',
        name: 'kW',
        nameTextStyle: { color: '#8fa3bf', fontSize: 11 },
        axisLabel: { color: '#8fa3bf', fontSize: 11 },
        splitLine: { lineStyle: { color: '#1b2637' } },
      },
      dataZoom: [
        { type: 'inside', start: Math.max(0, 100 - (6000 / Math.max(x.length, 1)) * 100), end: 100 },
        { type: 'slider', height: 16, bottom: 12, borderColor: '#223047', textStyle: { color: '#8fa3bf' } },
      ],
      series: [
        {
          name: '90% 区间',
          type: 'line',
          stack: 'band',
          data: lower,
          symbol: 'none',
          lineStyle: { opacity: 0 },
          areaStyle: { opacity: 0 },
          silent: true,
          z: 1,
        },
        {
          name: '90% 区间',
          type: 'line',
          stack: 'band',
          data: band,
          symbol: 'none',
          lineStyle: { opacity: 0 },
          areaStyle: { color: 'rgba(79,156,255,0.18)' },
          silent: true,
          z: 1,
        },
        {
          name: '历史值',
          type: 'line',
          data: hist,
          symbol: 'none',
          lineStyle: { color: '#5f7ea6', width: 1.4 },
          z: 3,
        },
        {
          name: '预测中位数',
          type: 'line',
          data: median,
          symbol: 'none',
          lineStyle: { color: '#4f9cff', width: 2, type: 'dashed' },
          z: 4,
        },
        {
          name: '真实值',
          type: 'line',
          data: actual,
          symbol: 'circle',
          symbolSize: 3,
          lineStyle: { color: '#45d6a3', width: 2 },
          itemStyle: { color: '#45d6a3' },
          z: 5,
        },
      ],
    },
    true,
  )
}

onMounted(async () => {
  await nextTick()
  if (!el.value) return
  chart = echarts.init(el.value)
  render()
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(el.value)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})

watch(() => [props.context, props.points], render, { deep: false })
</script>
