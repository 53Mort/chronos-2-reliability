<template>
  <RouterView v-if="bare" />
  <div v-else class="layout">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">C</div>
        <div>
          <div class="brand-title">Chronos</div>
          <div class="brand-sub">时序预测与可靠性监测</div>
        </div>
      </div>

      <nav class="nav">
        <template v-for="group in groups" :key="group.name">
          <div class="nav-group">{{ group.name }}</div>
          <RouterLink
            v-for="item in group.items"
            :key="item.to"
            :to="item.to"
            class="nav-item"
          >
            <Icon :name="item.icon" />
            <span>{{ item.label }}</span>
            <span v-if="item.to === '/alerts' && alerts" class="nav-badge">{{ alerts }}</span>
          </RouterLink>
        </template>
      </nav>

      <div class="sidebar-foot">
        <div><b>v1.0</b> · 冻结基线</div>
        <div>Chronos-2 120M · {{ deviceLabel }}</div>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="crumb">
          <span>Chronos</span>
          <span class="sep">/</span>
          <b>{{ current.label }}</b>
        </div>
        <div class="topbar-right">
          <RouterLink to="/screen" class="chip">
            <Icon name="grid" :size="15" />
            可视化大屏
          </RouterLink>
          <span class="chip">
            <Icon name="clock" :size="15" />
            {{ updatedLabel }}
          </span>
          <span class="chip">
            <i class="dot" :class="statusTone"></i>
            本地推理 · {{ deviceLabel }}
          </span>
          <div class="avatar">CH</div>
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './components/Icon.vue'
import { api } from './api'

const route = useRoute()
const bare = computed(() => route.meta.bare === true)
const alerts = ref(0)
const device = ref('')
const lastRun = ref('')

const groups = [
  {
    name: '工作台',
    items: [
      { to: '/', label: '系统总览', icon: 'overview' },
      { to: '/datasets', label: '数据集管理', icon: 'dataset' },
      { to: '/forecast', label: '预测分析', icon: 'forecast' },
      { to: '/comparison', label: '模型对比', icon: 'compare' },
    ],
  },
  {
    name: '可靠性',
    items: [
      { to: '/reliability', label: '区间可靠性', icon: 'shield' },
      { to: '/monitoring', label: '漂移监测', icon: 'pulse' },
      { to: '/alerts', label: '告警事件', icon: 'bell' },
    ],
  },
  {
    name: '记录',
    items: [
      { to: '/history', label: '实验记录', icon: 'clock' },
      { to: '/settings', label: '系统设置', icon: 'settings' },
    ],
  },
]

const flat = groups.flatMap((g) => g.items)

function isActive(to: string) {
  return to === '/' ? route.path === '/' : route.path.startsWith(to)
}

const current = computed(() => flat.find((i) => isActive(i.to)) ?? flat[0])
const deviceLabel = computed(() => (device.value ? device.value.toUpperCase() : '—'))
const statusTone = computed(() => (alerts.value > 0 ? 'warn' : ''))
const updatedLabel = computed(() => (lastRun.value ? `最近运行 ${lastRun.value.slice(11, 16)}` : '最近运行 —'))

onMounted(async () => {
  const [s, e] = await Promise.allSettled([api.summary(), api.events(200)])
  if (s.status === 'fulfilled') {
    device.value = s.value.model?.device ?? ''
    lastRun.value = s.value.last_forecast?.created_at ?? ''
  }
  if (e.status === 'fulfilled') alerts.value = e.value.items.length
})
</script>
