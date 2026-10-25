<template>
  <div class="page-head">
    <div>
      <h1>系统设置</h1>
      <div class="sub">只读配置：模型冻结参数、数据切分与评测口径。修改需改代码并重新产出结果</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="loading" @click="load">
        <Icon name="refresh" :size="15" />
        刷新
      </button>
    </div>
  </div>

  <div v-if="error" class="hint bad" style="margin-bottom: 14px">{{ error }}</div>

  <div class="stat-grid">
    <div class="stat-card">
      <div>
        <div class="stat-label">系统版本</div>
        <div class="stat-value" style="font-size: 22px">v{{ data?.version ?? '—' }}</div>
        <div class="stat-delta">冻结基线，不再按测试段调参</div>
      </div>
      <div class="stat-icon"><Icon name="box" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">推理模型</div>
        <div class="stat-value" style="font-size: 18px">{{ data?.model.model_id ?? '—' }}</div>
        <div class="stat-delta">零样本多步预测</div>
      </div>
      <div class="stat-icon teal"><Icon name="cpu" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">上下文长度</div>
        <div class="stat-value">{{ data?.model.context_length ?? '—' }}<small>小时</small></div>
        <div class="stat-delta">batch size {{ data?.model.batch_size ?? '—' }}</div>
      </div>
      <div class="stat-icon violet"><Icon name="layers" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">推理设备</div>
        <div class="stat-value" style="font-size: 22px">{{ (data?.model.device ?? '—').toUpperCase() }}</div>
        <div class="stat-delta">分位数 {{ (data?.model.quantile_levels ?? []).join(' / ') }}</div>
      </div>
      <div class="stat-icon amber"><Icon name="server" :size="19" /></div>
    </div>
  </div>

  <div class="split even">
    <div class="panel">
      <div class="panel-head">
        <div class="panel-title">模型配置</div>
      </div>
      <div class="kv">
        <div v-for="row in modelRows" :key="row.label" class="kv-item">
          <span class="kv-key">{{ row.label }}</span>
          <span class="kv-val mono">{{ row.value }}</span>
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-head">
        <div class="panel-title">数据路径</div>
      </div>
      <div class="kv">
        <div v-for="row in pathRows" :key="row.label" class="kv-item">
          <span class="kv-key">{{ row.label }}</span>
          <span class="kv-val mono" style="max-width: 62%; word-break: break-all">{{ row.value }}</span>
        </div>
      </div>
    </div>
  </div>

  <div class="panel" style="margin-top: 16px">
    <div class="panel-head">
      <div>
        <div class="panel-title">数据切分</div>
        <div class="panel-desc">按时间顺序切分，测试段只解锁一次；校准段阈值不得跨越测试段</div>
      </div>
      <div class="row" style="gap: 8px">
        <span v-for="(v, k) in data?.splits.ratios ?? {}" :key="k" class="tag">
          {{ segmentLabel(String(k)) }} {{ (v * 100).toFixed(0) }}%
        </span>
      </div>
    </div>
    <div class="table-wrap">
      <table v-if="segments.length">
        <thead>
          <tr>
            <th>分段</th>
            <th>行数</th>
            <th>起始时间</th>
            <th>结束时间</th>
            <th>插值点数</th>
            <th>占比</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in segments" :key="s.key">
            <td class="strong">{{ segmentLabel(s.key) }}</td>
            <td class="num">{{ s.n_rows.toLocaleString() }}</td>
            <td class="num muted">{{ s.start_ts }}</td>
            <td class="num muted">{{ s.end_ts }}</td>
            <td class="num">{{ s.n_imputed }}</td>
            <td class="num muted">{{ share(s.n_rows) }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="table-empty">暂无切分信息</div>
    </div>
  </div>

  <div class="panel" style="margin-top: 16px">
    <div class="panel-head">
      <div>
        <div class="panel-title">评测口径与策略</div>
        <div class="panel-desc">与 experiments/configs/splits.json 和冻结配置保持一致</div>
      </div>
    </div>
    <div class="kv">
      <div v-for="row in policyRows" :key="row.label" class="kv-item">
        <span class="kv-key">{{ row.label }}</span>
        <span class="kv-val" style="max-width: 66%; white-space: normal; text-align: right">
          {{ row.value }}
        </span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { SettingsResponse } from '../api'

const data = ref<SettingsResponse | null>(null)
const loading = ref(false)
const error = ref('')

const LABELS: Record<string, string> = {
  train: '训练段',
  val: '验证段',
  cal: '校准段',
  test: '测试段',
  test_segment: '测试段使用',
  calibration: '校准规则',
}

function segmentLabel(key: string) {
  return LABELS[key] ?? key
}

const segments = computed(() => {
  const segs = data.value?.splits.segments ?? {}
  return ['train', 'val', 'cal', 'test']
    .filter((k) => segs[k])
    .map((k) => ({ key: k, ...segs[k] }))
})

function share(n: number) {
  const total = data.value?.splits.n_rows ?? 0
  return total ? `${((n / total) * 100).toFixed(1)}%` : '—'
}

const modelRows = computed(() => {
  const m = data.value?.model
  return [
    { label: '模型 ID', value: m?.model_id ?? '—' },
    { label: '上下文长度', value: `${m?.context_length ?? '—'} 小时` },
    { label: 'batch size', value: `${m?.batch_size ?? '—'}` },
    { label: '分位数', value: (m?.quantile_levels ?? []).join(' / ') || '—' },
    { label: '推理设备', value: (m?.device ?? '—').toUpperCase() },
    { label: '目标列', value: data.value?.splits.target ?? '—' },
    { label: '时间频率', value: data.value?.splits.frequency ?? '—' },
  ]
})

const pathRows = computed(() => {
  const p = data.value?.paths
  return [
    { label: 'SQLite 数据库', value: p?.database ?? '—' },
    { label: '实验结果目录', value: p?.results ?? '—' },
    { label: '配置文件目录', value: p?.configs ?? '—' },
  ]
})

const policyRows = computed(() =>
  Object.entries(data.value?.policy ?? {}).map(([k, v]) => ({ label: segmentLabel(k), value: v })),
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.settings()
  } catch (e) {
    error.value = `系统设置加载失败：${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
