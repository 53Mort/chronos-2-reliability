<template>
  <div class="page-head">
    <div>
      <h1>实验记录</h1>
      <div class="sub">每次预测的配置、状态与指标都保存在本地数据库，可随时回溯并导出</div>
    </div>
    <div class="row">
      <button class="ghost" :disabled="loading" @click="refresh">
        <Icon name="refresh" :size="15" />
        刷新
      </button>
    </div>
  </div>

  <div v-if="error" class="hint bad" style="margin-bottom: 14px">{{ error }}</div>

  <div class="stat-grid">
    <div class="stat-card">
      <div>
        <div class="stat-label">任务总数</div>
        <div class="stat-value">{{ items.length }}<small>次</small></div>
        <div class="stat-delta">全部保存在本地 SQLite</div>
      </div>
      <div class="stat-icon"><Icon name="clock" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">已完成</div>
        <div class="stat-value">{{ completed }}<small>次</small></div>
        <div class="stat-delta">含真实值回填与指标计算</div>
      </div>
      <div class="stat-icon teal"><Icon name="check" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">失败</div>
        <div class="stat-value">{{ failed }}<small>次</small></div>
        <div class="stat-delta">失败原因记录在任务详情中</div>
      </div>
      <div class="stat-icon amber"><Icon name="alert" :size="19" /></div>
    </div>
    <div class="stat-card">
      <div>
        <div class="stat-label">最近运行</div>
        <div class="stat-value" style="font-size: 19px">{{ latest ?? '—' }}</div>
        <div class="stat-delta">按创建时间排序</div>
      </div>
      <div class="stat-icon violet"><Icon name="bolt" :size="19" /></div>
    </div>
  </div>

  <div class="panel">
    <div class="filters">
      <div class="field" style="min-width: 220px; flex: 1">
        <label>搜索数据集</label>
        <input v-model.trim="q" placeholder="按数据集名称过滤" />
      </div>
      <div class="field">
        <label>状态</label>
        <select v-model="status">
          <option value="all">全部状态</option>
          <option value="completed">已完成</option>
          <option value="failed">失败</option>
          <option value="running">运行中</option>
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
            <th>任务</th>
            <th>数据集</th>
            <th>模型</th>
            <th>H</th>
            <th>起点</th>
            <th>状态</th>
            <th>MAE</th>
            <th>Pinball</th>
            <th>覆盖率</th>
            <th>耗时</th>
            <th>创建时间</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="f in filtered" :key="f.id">
            <td class="strong">#{{ f.id }}</td>
            <td>{{ f.dataset_name }}</td>
            <td class="muted mono">Chronos-2</td>
            <td class="num">{{ f.horizon }}</td>
            <td class="num muted">{{ (f.origin_ts || '').slice(0, 16) }}</td>
            <td>
              <span class="tag" :class="statusClass(f.status)">{{ statusText(f.status) }}</span>
            </td>
            <td class="num">{{ f.metrics?.mae?.toFixed(4) ?? '—' }}</td>
            <td class="num">{{ f.metrics?.pinball_mean?.toFixed(4) ?? '—' }}</td>
            <td class="num">
              {{ f.metrics?.coverage == null ? '—' : `${(f.metrics.coverage * 100).toFixed(2)}%` }}
            </td>
            <td class="num muted">{{ f.metrics?.elapsed_s != null ? `${f.metrics.elapsed_s}s` : '—' }}</td>
            <td class="num muted">{{ (f.created_at || '').slice(0, 16).replace('T', ' ') }}</td>
            <td><RouterLink :to="`/forecast?id=${f.id}`" class="link-btn">查看</RouterLink></td>
          </tr>
        </tbody>
      </table>
      <div v-else-if="items.length" class="table-empty">没有符合筛选条件的任务</div>
      <div v-else class="table-empty">还没有任务记录，先去「预测分析」跑一次</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { ForecastListItem } from '../api'

const items = ref<ForecastListItem[]>([])
const loading = ref(false)
const error = ref('')
const q = ref('')
const status = ref('all')

const completed = computed(() => items.value.filter((f) => f.status === 'completed').length)
const failed = computed(() => items.value.filter((f) => f.status === 'failed').length)
const latest = computed(() => {
  const first = items.value[0]
  return first ? (first.created_at || '').slice(0, 16).replace('T', ' ') : null
})

const filtered = computed(() =>
  items.value.filter((f) => {
    if (status.value !== 'all' && f.status !== status.value) return false
    if (q.value && !f.dataset_name.toLowerCase().includes(q.value.toLowerCase())) return false
    return true
  }),
)

function statusText(s: string) {
  return ({ completed: '已完成', failed: '失败', running: '运行中' } as Record<string, string>)[s] ?? s
}

function statusClass(s: string) {
  return s === 'completed' ? 'ok' : s === 'failed' ? 'bad' : 'warn'
}

function reset() {
  q.value = ''
  status.value = 'all'
}

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    items.value = (await api.forecasts()).items
  } catch (e) {
    error.value = `任务记录加载失败：${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

onMounted(refresh)
</script>
