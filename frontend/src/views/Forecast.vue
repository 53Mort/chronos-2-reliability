<template>
  <h1>预测分析</h1>
  <div class="sub">选择数据集与预测起点，运行 Chronos-2 推理并查看预测区间与实测指标</div>

  <div class="panel">
    <div class="row" style="align-items: flex-end">
      <div>
        <label>数据集</label>
        <select v-model.number="datasetId" style="min-width: 240px" @change="syncOrigin">
          <option v-for="d in datasets" :key="d.id" :value="d.id">{{ d.name }}</option>
        </select>
      </div>
      <div>
        <label>预测步长 H</label>
        <input v-model.number="horizon" type="number" min="1" max="168" style="width: 96px" />
      </div>
      <div>
        <label>预测起点（留空用默认）</label>
        <input v-model="originInput" placeholder="YYYY-MM-DD HH:mm:ss" style="width: 220px" />
      </div>
      <button :disabled="loading || !datasetId" @click="run">
        {{ loading ? '推理中…' : '运行预测' }}
      </button>
      <a v-if="payload" :href="api.exportUrl(payload.id)" class="export">导出 CSV</a>
    </div>
    <div v-if="error" class="error">{{ error }}</div>
    <div v-if="!datasets.length" class="muted" style="margin-top: 12px">
      还没有数据集，请先到「数据集管理」注册内置样例。
    </div>
  </div>

  <template v-if="payload">
    <div class="grid cards" style="margin-top: 16px">
      <div class="card">
        <div class="card-label">MAE</div>
        <div class="card-value">{{ fmt(payload.metrics?.mae) }}</div>
      </div>
      <div class="card">
        <div class="card-label">RMSE</div>
        <div class="card-value">{{ fmt(payload.metrics?.rmse) }}</div>
      </div>
      <div class="card">
        <div class="card-label">90% 区间覆盖率</div>
        <div class="card-value">{{ pct(payload.metrics?.coverage) }}</div>
      </div>
      <div class="card">
        <div class="card-label">平均区间宽度</div>
        <div class="card-value">{{ fmt(payload.metrics?.width_mean) }}</div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">
        <span>预测曲线与 90% 区间</span>
        <span class="muted">
          任务 #{{ payload.id }} · {{ payload.model }} · 起点 {{ payload.origin_ts }} · H={{ payload.horizon }}
        </span>
      </div>
      <TimeSeriesChart :context="payload.context" :points="payload.points" />
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">逐点结果</div>
      <table>
        <thead>
          <tr>
            <th>步</th>
            <th>目标时间</th>
            <th>预测中位数</th>
            <th>5%</th>
            <th>95%</th>
            <th>真实值</th>
            <th>是否落入区间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in payload.points" :key="p.horizon_h">
            <td>{{ p.horizon_h }}</td>
            <td class="muted">{{ p.target_ts }}</td>
            <td>{{ p.q50.toFixed(3) }}</td>
            <td class="muted">{{ p.q05.toFixed(3) }}</td>
            <td class="muted">{{ p.q95.toFixed(3) }}</td>
            <td>{{ p.actual_value == null ? '—' : p.actual_value.toFixed(3) }}</td>
            <td>
              <span v-if="p.actual_value == null" class="tag">待回填</span>
              <span v-else-if="p.actual_value >= p.q05 && p.actual_value <= p.q95" class="tag ok">落入</span>
              <span v-else class="tag bad">未落入</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, type Dataset, type ForecastPayload } from '../api'
import TimeSeriesChart from '../components/TimeSeriesChart.vue'

const route = useRoute()
const datasets = ref<Dataset[]>([])
const datasetId = ref<number | null>(null)
const horizon = ref(24)
const originInput = ref('')
const payload = ref<ForecastPayload | null>(null)
const loading = ref(false)
const error = ref('')

const fmt = (v?: number | null) => (v == null ? '—' : v.toFixed(4))
const pct = (v?: number | null) => (v == null ? '—' : `${(v * 100).toFixed(2)}%`)

function syncOrigin() {
  const ds = datasets.value.find((d) => d.id === datasetId.value)
  originInput.value = ds?.default_origin_ts ?? ''
}

async function run() {
  if (!datasetId.value) return
  loading.value = true
  error.value = ''
  try {
    payload.value = await api.createForecast(datasetId.value, horizon.value, originInput.value)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  datasets.value = (await api.datasets()).items
  const qid = route.query.id
  if (qid) {
    try {
      payload.value = await api.forecast(Number(qid))
      datasetId.value = payload.value.dataset_id
      horizon.value = payload.value.horizon
      originInput.value = payload.value.origin_ts
      return
    } catch (e) {
      error.value = (e as Error).message
    }
  }
  if (datasets.value.length) {
    datasetId.value = datasets.value[0].id
    syncOrigin()
  }
})
</script>

<style scoped>
.export {
  margin-left: auto;
  color: #7fb3f3;
  font-size: 13px;
  border-bottom: 1px dashed #35578a;
  padding-bottom: 2px;
}
</style>
