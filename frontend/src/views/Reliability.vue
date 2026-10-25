<template>
  <h1>区间可靠性</h1>
  <div class="sub">
    冻结测试段上原始 90% 区间 vs 静态校准区间：覆盖率、区间宽度与 95% block bootstrap 置信区间
  </div>

  <div class="toolbar">
    <div>
      <label>组合</label>
      <select v-model="combo" @change="load">
        <option v-for="c in combos" :key="c" :value="c">{{ c }}</option>
      </select>
    </div>
    <button :disabled="fitting || !data?.available" @click="fit">
      {{ fitting ? '拟合中…' : '在线拟合（校准段）' }}
    </button>
    <span v-if="fitNote" class="muted">{{ fitNote }}</span>
    <span v-if="fitError" class="error">{{ fitError }}</span>
  </div>

  <div v-if="!data?.available" class="panel">
    <div class="muted">{{ data?.reason ?? '加载中…' }}</div>
  </div>

  <template v-else>
    <div class="banner">
      <b>证据范围：frozen_test_segment（W6）</b>
      <span>
        主配置 {{ data.combo }}（{{ data.dataset }}，H={{ data.horizon }}）·
        {{ data.n_origins }} 个测试起点 / {{ data.n_points }} 个评分点 ·
        测试段于 {{ data.unlocked_at }} 一次性解锁；校准阈值只来自校准段，判定规则在结果产出前已冻结。
        失败与异常分析见 experiments/results/failure_analysis.md。
      </span>
    </div>

    <div v-if="verdicts.length" class="verdicts">
      <div v-for="h in verdicts" :key="h.hypothesis" class="verdict">
        <div class="verdict-head">
          <b>{{ h.hypothesis }}</b>
          <span class="tag" :class="statusClass(h.status)">{{ statusLabel(h.status) }}</span>
        </div>
        <div class="muted">{{ verdictDetail(h) }}</div>
      </div>
    </div>

    <div class="grid cards" style="margin-top: 16px">
      <div class="card">
        <div class="card-label">校准后覆盖率</div>
        <div class="card-value">{{ pct(row('calibrated')?.coverage) }}</div>
        <div class="muted">95% CI {{ pct(row('calibrated')?.coverage_lo) }} – {{ pct(row('calibrated')?.coverage_hi) }}</div>
      </div>
      <div class="card">
        <div class="card-label">覆盖差距缩减</div>
        <div class="card-value">{{ pct(row('calibrated')?.gap_reduction, true) }}</div>
        <div class="muted">H2 要求 ≥ 50%</div>
      </div>
      <div class="card">
        <div class="card-label">区间宽度增幅</div>
        <div class="card-value">{{ pct(row('calibrated')?.width_increase, true) }}</div>
        <div class="muted">H2 要求 ≤ 25%</div>
      </div>
      <div class="card">
        <div class="card-label">每 horizon 校准样本</div>
        <div class="card-value">{{ data.n_cal_median ?? '—' }}</div>
        <div class="muted">低于 100 的 horizon：{{ data.insufficient_horizons ?? 0 }} 个</div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">
        <span>原始 vs 校准（测试段）</span>
        <span class="muted">覆盖率目标 0.90，区间为 95% block bootstrap</span>
      </div>
      <table>
        <thead>
          <tr>
            <th>阶段</th>
            <th>覆盖率</th>
            <th>95% CI</th>
            <th>覆盖差距 |cov-0.9|</th>
            <th>平均宽度</th>
            <th>95% CI</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in data.summary" :key="r.stage">
            <td>{{ r.stage === 'raw' ? '原始区间' : '校准区间' }}</td>
            <td>{{ pct(r.coverage) }}</td>
            <td class="muted">{{ pct(r.coverage_lo) }} – {{ pct(r.coverage_hi) }}</td>
            <td>{{ r.coverage_gap.toFixed(4) }}</td>
            <td>{{ r.width.toFixed(4) }}</td>
            <td class="muted">{{ r.width_lo.toFixed(4) }} – {{ r.width_hi.toFixed(4) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-title">
        <span>逐 horizon 校准参数</span>
        <span class="muted">k = ceil((n_cal+1)(1-α))，α=0.10；阈值只在校准段拟合</span>
      </div>
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th>h</th>
              <th>n_cal</th>
              <th>k</th>
              <th>q</th>
              <th>样本量</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in data.per_horizon" :key="h.horizon">
              <td>{{ h.horizon }}</td>
              <td>{{ h.n_cal }}</td>
              <td>{{ h.k }}</td>
              <td>{{ h.q.toFixed(4) }}</td>
              <td>
                <span class="tag" :class="h.enough_for_stable ? 'ok' : 'bad'">
                  {{ h.enough_for_stable ? '充足' : '偏少（<100）' }}
                </span>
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
import { api, type CalibrationResponse, type HypothesisVerdict } from '../api'

const data = ref<CalibrationResponse | null>(null)
const combo = ref('household_h24')
const combos = ref<string[]>(['household_h24', 'household_h48', 'metro_h24'])
const fitting = ref(false)
const fitNote = ref('')
const fitError = ref('')

async function load() {
  fitNote.value = ''
  fitError.value = ''
  data.value = await api.calibration(combo.value)
  if (data.value?.available_combos?.length) combos.value = data.value.available_combos
}

async function fit() {
  if (!data.value?.dataset || !data.value?.horizon) return
  fitting.value = true
  fitError.value = ''
  try {
    const r = await api.calibrationFit(data.value.dataset, data.value.horizon)
    fitNote.value =
      `${r.dataset} H=${r.horizon}：${r.n_origins} 个校准起点，中位 n_cal ${r.n_cal_median}，` +
      `样本不足的 horizon ${r.insufficient_horizons} 个，耗时 ${r.elapsed_s}s${r.cached ? '（进程内缓存）' : ''}`
  } catch (e) {
    fitError.value = (e as Error).message
  } finally {
    fitting.value = false
  }
}

const row = (stage: string) => data.value?.summary?.find((r) => r.stage === stage)
const pct = (v?: number | null, signed = false) =>
  v == null ? '—' : `${signed && v > 0 ? '+' : ''}${(v * 100).toFixed(2)}%`

const verdicts = computed(() =>
  (['H1', 'H2', 'H3'] as const)
    .map((key) => data.value?.hypotheses?.[key])
    .filter((h): h is HypothesisVerdict => Boolean(h)),
)

const statusLabel = (status: string) =>
  ({ supported: '支持', not_supported: '未支持', undetermined: '不可判定' })[status] ?? status

const statusClass = (status: string) =>
  status === 'supported' ? 'ok' : status === 'not_supported' ? 'bad' : ''

function verdictDetail(h: HypothesisVerdict) {
  if (h.hypothesis === 'H1' && h.observed) {
    const ci = h.ci ? `，95% CI ${pct(h.ci[0])} – ${pct(h.ci[1])}` : ''
    return `原始覆盖率 ${pct(h.observed.coverage_raw)}${ci}；规则：${h.rule}`
  }
  const failed = (h.combos ?? []).filter((c) => c.success === false).map((c) => c.name)
  const base = h.reason ?? h.rule ?? ''
  return failed.length ? `${base}；未通过：${failed.join('、')}` : base
}

onMounted(load)
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
  font-size: 13px;
}

.toolbar label {
  margin-right: 8px;
  color: var(--muted);
}

.toolbar select {
  min-width: 160px;
}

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

.verdicts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 12px;
  margin-top: 12px;
}

.verdict {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
  font-size: 13px;
}

.verdict-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.scroll {
  max-height: 420px;
  overflow: auto;
}
</style>
