<template>
  <h1>漂移监测</h1>
  <div class="sub">L1 输入风险提示（看输入）与 L2 性能退化确认（看已回填的真实误差）</div>

  <div v-if="!drift?.available" class="panel">
    <div class="muted">{{ drift?.reason ?? '加载中…' }}</div>
  </div>

  <template v-else>
    <div class="banner">
      <b>证据范围：validation_dry_run</b>
      <span>
        阈值只在无漂移参考段（验证段前 40%）确定，目标误报 ≤5% 监测窗口；漂移注入点与幅度预先固定。
        H1–H3 的正式判定在 W6 使用冻结测试段给出。
      </span>
    </div>

    <div class="grid cards" style="margin-top: 16px">
      <div class="card" v-for="k in ['H1', 'H2', 'H3']" :key="k">
        <div class="card-label">{{ k }} · {{ hypothesisLabel(k) }}</div>
        <div class="card-value small">
          <span class="tag" :class="statusClass(hypo(k)?.status)">{{ statusText(hypo(k)?.status) }}</span>
        </div>
        <div class="muted" style="margin-top: 8px">{{ hypo(k)?.reason ?? '—' }}</div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">
        <span>合成漂移场景</span>
        <span class="muted">每种场景在 3 个不同注入起点重复</span>
      </div>
      <table>
        <thead>
          <tr>
            <th>场景</th>
            <th>重复</th>
            <th>L1 检测</th>
            <th>L2 检测</th>
            <th>L1 中位延迟（步）</th>
            <th>L2 中位延迟（步）</th>
            <th>L1 误报率</th>
            <th>L2 误报率</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in drift.summary" :key="r.scenario">
            <td>{{ r.scenario }}</td>
            <td>{{ r.repeats }}</td>
            <td>{{ r.l1_detected }}/{{ r.repeats }}</td>
            <td>{{ r.l2_detected }}/{{ r.repeats }}</td>
            <td>{{ r.l1_median_steps ?? '未检测' }}</td>
            <td>{{ r.l2_median_steps ?? '未检测' }}</td>
            <td>{{ pct(r.l1_false_alarm_mean) }}</td>
            <td>{{ pct(r.l2_false_alarm_mean) }}</td>
          </tr>
        </tbody>
      </table>
      <div class="muted" style="margin-top: 10px">
        L2 的延迟已包含真实值必须等满一个预测步长（+H 步）才可用的时间成本。
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">
        <span>事件记录</span>
        <span class="muted">共 {{ events.length }} 条（来自 SQLite monitoring_events）</span>
      </div>
      <table v-if="events.length">
        <thead>
          <tr>
            <th>层</th>
            <th>场景</th>
            <th>事件时间</th>
            <th>统计量</th>
            <th>阈值</th>
            <th>延迟（步）</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in events" :key="e.id">
            <td><span class="tag" :class="e.layer === 'L1' ? 'info' : 'warn'">{{ e.layer }}</span></td>
            <td>{{ e.scenario }}</td>
            <td class="muted">{{ e.event_ts }}</td>
            <td>{{ e.statistic?.toFixed(3) ?? '—' }}</td>
            <td class="muted">{{ e.threshold?.toFixed(3) ?? '—' }}</td>
            <td>{{ e.latency_steps ?? '未检测' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="muted">还没有事件，先运行 scripts/run_w5.py。</div>
    </div>
  </template>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type DriftResponse, type MonitoringEvent } from '../api'

const drift = ref<DriftResponse | null>(null)
const events = ref<MonitoringEvent[]>([])

const hypo = (key: string) => (drift.value?.hypotheses as Record<string, any>)?.[key]
const hypothesisLabel = (k: string) =>
  ({ H1: '原始区间覆盖不足', H2: '校准改善且代价受控', H3: 'L1 早于 L2' })[k] ?? ''
const statusText = (s?: string) =>
  s === 'supported' ? '支持' : s === 'not_supported' ? '未获支持' : '不可判定'
const statusClass = (s?: string) =>
  s === 'supported' ? 'ok' : s === 'not_supported' ? 'bad' : ''
const pct = (v?: number | null) => (v == null ? '—' : `${(v * 100).toFixed(2)}%`)

onMounted(async () => {
  drift.value = await api.drift()
  events.value = (await api.events()).items
})
</script>

<style scoped>
.banner {
  display: flex;
  gap: 12px;
  align-items: baseline;
  background: #1a2438;
  border: 1px solid #2c4266;
  border-radius: 10px;
  padding: 12px 16px;
  font-size: 13px;
  color: #b9cbe4;
}

.banner b {
  color: #ffd479;
  white-space: nowrap;
}

.tag.info {
  color: #7fb3f3;
  border-color: #2c4266;
  background: #142033;
}

.tag.warn {
  color: #ffb84d;
  border-color: #5f4a2b;
  background: #261f12;
}
</style>
