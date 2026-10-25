<template>
  <div class="page-head">
    <div>
      <h1>预测分析</h1>
      <div class="sub">选择数据集与预测起点，运行 Chronos-2 零样本推理并查看原始分位区间与实测指标</div>
    </div>
    <div class="row">
      <a v-if="payload" :href="api.exportUrl(payload.id)">
        <button class="ghost">
          <Icon name="download" :size="15" />
          导出数据
        </button>
      </a>
    </div>
  </div>

  <div class="panel">
    <div class="filters" style="margin-bottom: 0">
      <div class="field" style="min-width: 230px; flex: 1">
        <label>数据集</label>
        <select v-model.number="datasetId" @change="syncOrigin">
          <option v-for="d in datasets" :key="d.id" :value="d.id">{{ d.name }}</option>
        </select>
      </div>
      <div class="field" style="min-width: 160px">
        <label>目标变量</label>
        <select :value="currentDataset?.target ?? ''" disabled>
          <option v-if="currentDataset" :value="currentDataset.target">{{ currentDataset.target }}</option>
        </select>
      </div>
      <div class="field" style="min-width: 150px">
        <label>历史窗口</label>
        <select disabled>
          <option value="2048">2048 小时（冻结）</option>
        </select>
      </div>
      <div class="field" style="min-width: 120px">
        <label>预测步长 H</label>
        <input v-model.number="horizon" type="number" min="1" max="168" />
      </div>
      <div class="field" style="min-width: 160px">
        <label>模型</label>
        <select disabled>
          <option value="chronos2">Chronos-2 (120M)</option>
        </select>
      </div>
      <button :disabled="loading || !datasetId" @click="run">
        <Icon name="play" :size="15" />
        {{ loading ? '推理中…' : '运行预测' }}
      </button>
    </div>

    <div class="filters" style="margin-bottom: 0; margin-top: 12px">
      <div class="field" style="min-width: 260px; flex: 1">
        <label>预测起点（留空使用数据集默认起点）</label>
        <input v-model="originInput" placeholder="YYYY-MM-DD HH:mm:ss" />
      </div>
    </div>

    <div v-if="error" class="hint bad" style="margin-top: 12px">{{ error }}</div>
    <div v-if="!datasets.length" class="hint warn" style="margin-top: 12px">
      还没有数据集，请先到「数据集管理」注册内置样例。
    </div>
  </div>

  <template v-if="payload">
    <div class="stat-grid" style="margin-top: 16px">
      <div v-for="m in metricCards" :key="m.label" class="stat-card">
        <div>
          <div class="stat-label">{{ m.label }}</div>
          <div class="stat-value">
            {{ m.value }}<small v-if="m.unit">{{ m.unit }}</small>
          </div>
          <div class="stat-delta">{{ m.note }}</div>
        </div>
        <div class="stat-icon" :class="m.tone">
          <Icon :name="m.icon" :size="19" />
        </div>
      </div>
    </div>

    <div class="split" style="margin-top: 16px">
      <div class="panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">预测结果</div>
            <div class="panel-desc">
              任务 #{{ payload.id }} · {{ payload.dataset_name }} · 起点 {{ payload.origin_ts }} · H={{ payload.horizon }}
            </div>
          </div>
        </div>
        <TimeSeriesChart :context="payload.context" :points="payload.points" :height="368" />
      </div>

      <div class="stack">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-title">预测任务配置</div>
          </div>
          <div class="kv">
            <div v-for="row in configRows" :key="row.label" class="kv-item">
              <span class="kv-key">{{ row.label }}</span>
              <span class="kv-val">{{ row.value }}</span>
            </div>
          </div>
        </div>

        <div class="hint">
          <Icon name="shield" :size="16" />
          <div>
            区间为 Chronos-2 原始 q05–q95，<b>未叠加 conformal 校准</b>。校准后的覆盖率与相位一致性结论见「区间可靠性」。
          </div>
        </div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-head">
        <div>
          <div class="panel-title">预测结果表</div>
          <div class="panel-desc">共 {{ payload.points.length }} 个预测点，真实值来自数据集回填</div>
        </div>
        <a :href="api.exportUrl(payload.id)">
          <button class="ghost sm">
            <Icon name="download" :size="14" />
            导出 CSV
          </button>
        </a>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>步</th>
              <th>目标时间</th>
              <th>P5</th>
              <th>P50</th>
              <th>P95</th>
              <th>真实值</th>
              <th>区间宽度</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in payload.points" :key="p.horizon_h">
              <td class="num">{{ p.horizon_h }}</td>
              <td class="num muted">{{ p.target_ts.slice(0, 16) }}</td>
              <td class="num muted">{{ p.q05.toFixed(3) }}</td>
              <td class="num strong">{{ p.q50.toFixed(3) }}</td>
              <td class="num muted">{{ p.q95.toFixed(3) }}</td>
              <td class="num">{{ p.actual_value == null ? '—' : p.actual_value.toFixed(3) }}</td>
              <td class="num muted">{{ (p.q95 - p.q05).toFixed(3) }}</td>
              <td>
                <span v-if="p.actual_value == null" class="tag">待回填</span>
                <span v-else-if="p.actual_value >= p.q05 && p.actual_value <= p.q95" class="tag ok">落入</span>
                <span v-else class="tag bad">未落入</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </template>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Icon from '../components/Icon.vue'
import TimeSeriesChart from '../components/TimeSeriesChart.vue'
import { api } from '../api'
import type { Dataset, ForecastPayload } from '../api'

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

const currentDataset = computed(() => datasets.value.find((d) => d.id === datasetId.value) ?? null)

const metricCards = computed(() => {
  const m = payload.value?.metrics
  return [
    {
      label: 'MAE',
      value: fmt(m?.mae),
      unit: '',
      note: '逐点绝对误差均值',
      icon: 'target',
      tone: '',
    },
    {
      label: 'RMSE',
      value: fmt(m?.rmse),
      unit: '',
      note: '对大误差更敏感',
      icon: 'trend',
      tone: 'teal',
    },
    {
      label: 'Pinball 损失',
      value: fmt(m?.pinball_mean),
      unit: '',
      note: `90% 区间覆盖率 ${pct(m?.coverage)}`,
      icon: 'shield',
      tone: 'violet',
    },
    {
      label: '推理耗时',
      value: m?.elapsed_s != null ? m.elapsed_s.toFixed(2) : '—',
      unit: 's',
      note: '单次预测，本机推理',
      icon: 'bolt',
      tone: 'amber',
    },
  ]
})

const configRows = computed(() => {
  const p = payload.value
  if (!p) return []
  const scored = p.points.filter((x) => x.actual_value != null).length
  return [
    { label: '数据集', value: p.dataset_name },
    { label: '目标列', value: currentDataset.value?.target ?? '—' },
    { label: '模型', value: 'Chronos-2 (120M)' },
    { label: '历史上下文', value: '2048 小时' },
    { label: '预测步长', value: `H = ${p.horizon}` },
    { label: '预测起点', value: p.origin_ts.slice(0, 16) },
    { label: '真实值回填', value: `${scored} / ${p.points.length}` },
    { label: '区间来源', value: '原始分位数' },
  ]
})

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
