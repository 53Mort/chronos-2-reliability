<template>
  <h1>实验记录</h1>
  <div class="sub">每次预测的配置、状态与指标都保存在本地数据库，可随时回溯并导出</div>

  <div class="panel">
    <div class="panel-title">
      <span>历史任务</span>
      <button class="ghost" @click="refresh">刷新</button>
    </div>

    <table v-if="items.length">
      <thead>
        <tr>
          <th>ID</th>
          <th>数据集</th>
          <th>模型</th>
          <th>H</th>
          <th>起点</th>
          <th>状态</th>
          <th>MAE</th>
          <th>覆盖率</th>
          <th>创建时间</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="f in items" :key="f.id">
          <td>{{ f.id }}</td>
          <td>{{ f.dataset_name }}</td>
          <td class="muted">{{ f.model }}</td>
          <td>{{ f.horizon }}</td>
          <td class="muted">{{ f.origin_ts }}</td>
          <td>
            <span class="tag" :class="f.status === 'completed' ? 'ok' : f.status === 'failed' ? 'bad' : ''">
              {{ f.status }}
            </span>
          </td>
          <td>{{ f.metrics?.mae?.toFixed(4) ?? '—' }}</td>
          <td>{{ f.metrics?.coverage ? `${(f.metrics.coverage * 100).toFixed(2)}%` : '—' }}</td>
          <td class="muted">{{ f.created_at }}</td>
          <td><RouterLink :to="`/forecast?id=${f.id}`" class="link">查看</RouterLink></td>
        </tr>
      </tbody>
    </table>
    <div v-else class="muted">还没有任务记录，先去「预测分析」跑一次。</div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type ForecastListItem } from '../api'

const items = ref<ForecastListItem[]>([])

async function refresh() {
  items.value = (await api.forecasts()).items
}

onMounted(refresh)
</script>

<style scoped>
.link {
  color: #7fb3f3;
}
</style>
