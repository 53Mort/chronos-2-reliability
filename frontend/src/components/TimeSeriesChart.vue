<template>
  <div ref="el" class="chart" :style="height ? { height: `${height}px` } : undefined"></div>
</template>

<script setup lang="ts">
import * as echarts from 'echarts'
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ContextPoint, Point } from '../api'

const props = withDefaults(
  defineProps<{ context: ContextPoint[]; points: Point[]; height?: number; dark?: boolean }>(),
  { dark: false },
)
const el = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
let observer: ResizeObserver | null = null

function shortLabel(v: string) {
  return v.slice(5, 16).replace('T', ' ')
}

function render() {
  if (!chart) return
  const dark = props.dark
  const c = dark
    ? {
        axis: '#1d3554',
        label: '#7d93b5',
        split: '#122138',
        legend: '#8fa8c9',
        hist: '#5f7ea6',
        median: '#45d6ff',
        actual: '#4f9cff',
        band: 'rgba(69,214,255,0.22)',
        splitLine: '#3d5c86',
        tooltipBg: 'rgba(9,20,37,0.94)',
        tooltipBorder: '#1d3554',
        tooltipText: '#dbe9ff',
        shadow: '0 8px 24px rgba(0,0,0,.45)',
        zoomBg: '#0b1526',
        zoomFill: 'rgba(69,214,255,0.12)',
        zoomLine: '#2a4a70',
        zoomArea: '#122138',
      }
    : {
        axis: '#e2e8f2',
        label: '#8494ad',
        split: '#f0f4fa',
        legend: '#7b8ba6',
        hist: '#94a3b8',
        median: '#06b6d4',
        actual: '#2563eb',
        band: 'rgba(37,99,235,0.12)',
        splitLine: '#c7d2e2',
        tooltipBg: '#ffffff',
        tooltipBorder: '#e7ecf5',
        tooltipText: '#33415c',
        shadow: '0 8px 24px rgba(16,26,46,.10)',
        zoomBg: '#f4f7fc',
        zoomFill: 'rgba(37,99,235,0.10)',
        zoomLine: '#cbd7e8',
        zoomArea: '#eaf1ff',
      }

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
      animationDuration: 320,
      textStyle: { fontFamily: 'inherit' },
      tooltip: {
        trigger: 'axis',
        backgroundColor: c.tooltipBg,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        padding: [9, 12],
        textStyle: { color: c.tooltipText, fontSize: 12 },
        extraCssText: `box-shadow: ${c.shadow}; border-radius: 10px;`,
        valueFormatter: (v: number | null) => (v == null ? '—' : v.toFixed(3)),
      },
      legend: {
        top: 0,
        right: 0,
        itemWidth: 16,
        itemHeight: 3,
        itemGap: 16,
        icon: 'roundRect',
        textStyle: { color: c.legend, fontSize: 12 },
        data: ['历史值', '预测中位数', '真实值', '90% 区间'],
      },
      grid: { left: 50, right: 18, top: 40, bottom: 32 },
      xAxis: {
        type: 'category',
        data: x,
        boundaryGap: false,
        axisLine: { lineStyle: { color: c.axis } },
        axisTick: { show: false },
        axisLabel: { color: c.label, fontSize: 10, formatter: shortLabel, hideOverlap: true },
      },
      yAxis: {
        type: 'value',
        name: 'kW',
        nameTextStyle: { color: c.label, fontSize: 11, padding: [0, 0, 4, -34] },
        axisLabel: { color: c.label, fontSize: 11 },
        splitLine: { lineStyle: { color: c.split } },
      },
      dataZoom: dark
        ? []
        : [
            { type: 'inside', start: Math.max(0, 100 - (6000 / Math.max(x.length, 1)) * 100), end: 100 },
            {
              type: 'slider',
              height: 16,
              bottom: 10,
              borderColor: 'transparent',
              backgroundColor: c.zoomBg,
              fillerColor: c.zoomFill,
              handleStyle: { color: '#ffffff', borderColor: c.zoomLine },
              textStyle: { color: c.label, fontSize: 10 },
              dataBackground: {
                lineStyle: { color: c.zoomLine },
                areaStyle: { color: c.zoomArea },
              },
            },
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
          areaStyle: { color: c.band },
          silent: true,
          z: 1,
        },
        {
          name: '历史值',
          type: 'line',
          data: hist,
          symbol: 'none',
          lineStyle: { color: c.hist, width: 1.4 },
          z: 3,
        },
        {
          name: '预测中位数',
          type: 'line',
          data: median,
          symbol: 'none',
          lineStyle: { color: c.median, width: 2, type: 'dashed' },
          z: 4,
          markLine:
            n > 0 && pts.length
              ? {
                  silent: true,
                  symbol: 'none',
                  label: { show: false },
                  lineStyle: { color: c.splitLine, type: 'dashed', width: 1 },
                  data: [{ xAxis: n }],
                }
              : undefined,
        },
        {
          name: '真实值',
          type: 'line',
          data: actual,
          symbol: 'circle',
          symbolSize: 3,
          lineStyle: { color: c.actual, width: 2 },
          itemStyle: { color: c.actual },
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

watch(() => [props.context, props.points, props.dark], render, { deep: false })
</script>
