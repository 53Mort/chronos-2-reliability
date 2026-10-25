<template>
  <h1>系统总览</h1>
  <div class="sub">数据集 → 预处理 → Chronos-2 推理 → 校准/评估 → 可靠性监测 的真实任务状态</div>

  <div class="grid cards" v-if="summary">
    <div class="card">
      <div class="card-label">数据集</div>
      <div class="card-value">{{ summary.datasets }}</div>
    </div>
    <div class="card">
      <div class="card-label">预测任务</div>
      <div class="card-value">{{ summary.forecasts }}</div>
    </div>
    <div class="card">
      <div class="card-label">已完成</div>
      <div class="card-value">{{ summary.completed }}</div>
    </div>
    <div class="card">
      <div class="card-label">失败</div>
      <div class="card-value" :style="{ color: summary.failed ? '#ff6b6b' : undefined }">
        {{ summary.failed }}
      </div>
    </div>
  </div>

  <div class="grid" style="grid-template-columns: 2fr 1fr; margin-top: 16px">
    <div class="panel">
      <div class="panel-title">
        <span>数据流拓扑</span>
        <span class="muted">节点颜色来自后端阶段状态</span>
      </div>
      <DataFlowScene v-if="summary?.stages?.length" :stages="summary.stages" />
      <div v-else class="muted">加载中…</div>
    </div>

    <div class="panel">
      <div class="panel-title">当前模型</div>
      <div v-if="summary">
        <div class="kv"><span>模型</span><b>{{ summary.model.id }}</b></div>
        <div class="kv"><span>上下文长度</span><b>{{ summary.model.context_length }}</b></div>
        <div class="kv"><span>设备</span><b>{{ summary.model.device }}</b></div>
        <div class="kv">
          <span>最近任务</span>
          <b v-if="summary.last_forecast">#{{ summary.last_forecast.id }} · {{ summary.last_forecast.status }}</b>
          <b v-else>暂无</b>
        </div>
      </div>
      <div v-else class="muted">加载中…</div>
    </div>
  </div>

  <div class="panel" v-if="comparison?.available" style="margin-top: 16px">
    <div class="panel-title">
      <span>模型对比（冻结测试段）</span>
      <span class="muted">{{ comparison.combo }} · H={{ comparison.horizon }}</span>
    </div>
    <table>
      <thead>
        <tr>
          <th>模型</th>
          <th>MAE</th>
          <th>RMSE</th>
          <th>90% 覆盖率</th>
          <th>平均宽度</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in comparison.models" :key="m.model">
          <td>{{ m.model }}</td>
          <td>{{ fmt(m.mae) }}</td>
          <td>{{ fmt(m.rmse) }}</td>
          <td>{{ pct(m.coverage) }}</td>
          <td>{{ fmt(m.width) }}</td>
        </tr>
      </tbody>
    </table>
    <div class="diff" v-if="comparison.paired_diff?.length">
      <span v-for="d in comparison.paired_diff" :key="d.contrast">
        {{ d.contrast }}：{{ fmt(d.point) }} [{{ fmt(d.lo) }}, {{ fmt(d.hi) }}]
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type ModelComparisonResponse, type Summary } from '../api'
import DataFlowScene from '../components/DataFlowScene.vue'

const summary = ref<Summary | null>(null)
const comparison = ref<ModelComparisonResponse | null>(null)

const fmt = (v?: number | null) => (v == null ? '—' : v.toFixed(4))
const pct = (v?: number | null) => (v == null ? '—' : `${(v * 100).toFixed(2)}%`)

onMounted(async () => {
  const [s, c] = await Promise.allSettled([api.summary(), api.modelComparison()])
  summary.value = s.status === 'fulfilled' ? s.value : null
  comparison.value = c.status === 'fulfilled' ? c.value : null
})
</script>

<style scoped>
.kv {
  display: flex;
  justify-content: space-between;
  padding: 9px 0;
  border-bottom: 1px solid #1b2637;
  font-size: 13px;
}

.kv span {
  color: var(--muted);
}

.diff {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--muted);
}
</style>
