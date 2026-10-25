<template>
  <h1>数据集管理</h1>
  <div class="sub">导入时间序列、查看时间范围与行数；所有预测任务都基于这里注册的数据集</div>

  <div class="panel">
    <div class="panel-title">
      <span>数据集列表</span>
      <button class="ghost" @click="refresh">刷新</button>
    </div>

    <table v-if="datasets.length">
      <thead>
        <tr>
          <th>ID</th>
          <th>名称</th>
          <th>行数</th>
          <th>起始</th>
          <th>结束</th>
          <th>默认预测起点</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="d in datasets" :key="d.id">
          <td>{{ d.id }}</td>
          <td>{{ d.name }}</td>
          <td>{{ d.n_rows.toLocaleString() }}</td>
          <td class="muted">{{ d.start_ts }}</td>
          <td class="muted">{{ d.end_ts }}</td>
          <td class="muted">{{ d.default_origin_ts ?? '—' }}</td>
        </tr>
      </tbody>
    </table>
    <div v-else class="muted">还没有数据集，先注册内置样例或上传 CSV。</div>
  </div>

  <div class="grid" style="grid-template-columns: 1fr 1fr; margin-top: 16px">
    <div class="panel">
      <div class="panel-title">内置样例</div>
      <p class="muted" style="margin-top: 0">
        UCI Household 小时级，34,589 行，2006-12 至 2010-11。注册后即可直接跑预测。
      </p>
      <button :disabled="busy" @click="registerSample">注册样例数据集</button>
      <div v-if="message" class="muted" style="margin-top: 12px">{{ message }}</div>
    </div>

    <div class="panel">
      <div class="panel-title">上传 CSV</div>
      <p class="muted" style="margin-top: 0">
        需要两列：<code>timestamp</code> 与 <code>y</code>（或 target / Global_active_power），至少 300 行。
      </p>
      <input type="file" accept=".csv" @change="onFile" />
      <div v-if="message" class="muted" style="margin-top: 12px">{{ message }}</div>
      <div v-if="error" class="error">{{ error }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Dataset } from '../api'

const datasets = ref<Dataset[]>([])
const busy = ref(false)
const message = ref('')
const error = ref('')

async function refresh() {
  const res = await api.datasets()
  datasets.value = res.items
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
  const file = (ev.target as HTMLInputElement).files?.[0]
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
  }
}

onMounted(refresh)
</script>

<style scoped>
code {
  background: #0d131d;
  padding: 1px 5px;
  border-radius: 4px;
  color: #9dc0ee;
}
</style>
