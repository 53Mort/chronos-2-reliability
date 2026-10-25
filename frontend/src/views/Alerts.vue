<template>
  <div class="page-head">
    <div>
      <h1>告警事件</h1>
      <div class="sub">L1 输入风险与 L2 性能退化的全部命中记录，来自本地 SQLite monitoring_events</div>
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
        <div class="stat-label">告警总数</div>
        <div class="stat-value">{{ events.length }}<small>条</small></div>
        <div class="stat-delta">全部层次合并统计</div>
      </div>
      <div class="stat-icon"><Icon name="bell" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">L1 输入层</div>
        <div class="stat-value">{{ l1Count }}<small>条</small></div>
        <div class="stat-delta">只看输入，无需等待真实值</div>
      </div>
      <div class="stat-icon teal"><Icon name="pulse" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">L2 性能层</div>
        <div class="stat-value">{{ l2Count }}<small>条</small></div>
        <div class="stat-delta">需真实值回填后确认</div>
      </div>
      <div class="stat-icon violet"><Icon name="alert" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">最近告警</div>
        <div class="stat-value" style="font-size: 19px">{{ latest ?? '—' }}</div>
        <div class="stat-delta">按事件时间排序</div>
      </div>
      <div class="stat-icon amber"><Icon name="clock" :size="19" /></div>
    </div>
  </div>

  <div class="panel">
    <div class="filters">
      <div class="field" style="min-width: 200px; flex: 1">
        <label>搜索场景或说明</label>
        <input v-model.trim="q" placeholder="例如：均值上移 / window6" />
      </div>
      <div class="field">
        <label>层次</label>
        <select v-model="layer">
          <option value="all">全部层次</option>
          <option value="L1">L1 输入层</option>
          <option value="L2">L2 性能层</option>
        </select>
      </div>
      <div class="field">
        <label>场景</label>
        <select v-model="scenario">
          <option value="all">全部场景</option>
          <option v-for="s in scenarios" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
      <button class="ghost" @click="reset">
        <Icon name="filter" :size="15" />
        重置
      </button>
    </div>

    <div class="table-wrap">
      <table v-if="filtered.length">
        <thead>
          <tr>
            <th>编号</th>
            <th>层次</th>
            <th>场景</th>
            <th>事件时间</th>
            <th>统计量</th>
            <th>阈值</th>
            <th>延迟（步）</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in filtered" :key="e.id">
            <td class="num muted">#{{ e.id }}</td>
            <td><span class="tag" :class="e.layer === 'L1' ? 'info' : 'warn'">{{ e.layer }}</span></td>
            <td class="strong">{{ e.scenario }}</td>
            <td class="num muted">{{ (e.event_ts || e.created_at || '').slice(0, 16) }}</td>
            <td class="num">{{ e.statistic == null ? '—' : e.statistic.toFixed(3) }}</td>
            <td class="num muted">{{ e.threshold == null ? '—' : e.threshold.toFixed(3) }}</td>
            <td class="num">{{ e.latency_steps ?? '未检测' }}</td>
            <td class="muted">{{ e.detail ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else-if="events.length" class="table-empty">没有符合筛选条件的告警</div>
      <div v-else class="table-empty">还没有告警记录，先运行 scripts/run_w5.py 或 scripts/run_monitoring_v2.py</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { MonitoringEvent } from '../api'

const events = ref<MonitoringEvent[]>([])
const loading = ref(false)
const error = ref('')
const q = ref('')
const layer = ref('all')
const scenario = ref('all')

const l1Count = computed(() => events.value.filter((e) => e.layer === 'L1').length)
const l2Count = computed(() => events.value.filter((e) => e.layer === 'L2').length)
const latest = computed(() => {
  const first = events.value[0]
  if (!first) return null
  return (first.event_ts || first.created_at || '').slice(0, 16).replace('T', ' ')
})
const scenarios = computed(() => [...new Set(events.value.map((e) => e.scenario))])

const filtered = computed(() =>
  events.value.filter((e) => {
    if (layer.value !== 'all' && e.layer !== layer.value) return false
    if (scenario.value !== 'all' && e.scenario !== scenario.value) return false
    if (q.value) {
      const text = `${e.scenario} ${e.detail ?? ''}`.toLowerCase()
      if (!text.includes(q.value.toLowerCase())) return false
    }
    return true
  }),
)

function reset() {
  q.value = ''
  layer.value = 'all'
  scenario.value = 'all'
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    events.value = (await api.events(200)).items
  } catch (e) {
    error.value = `告警加载失败：${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>
