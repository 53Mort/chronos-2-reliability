<template>
  <div class="page-head">
    <div>
      <h1>区间可靠性</h1>
      <div class="sub">冻结测试段上原始 90% 区间 vs 静态 conformal 校准：覆盖率、区间宽度与 bootstrap 置信区间</div>
    </div>
    <div class="row" style="align-items: flex-end">
      <div class="field" style="min-width: 180px">
        <label>组合</label>
        <select v-model="combo" @change="load">
          <option v-for="c in combos" :key="c" :value="c">{{ comboLabel(c) }}</option>
        </select>
      </div>
      <button :disabled="fitting || !data?.available" @click="fit">
        <Icon name="bolt" :size="15" />
        {{ fitting ? '拟合中…' : '在线拟合（校准段）' }}
      </button>
    </div>
  </div>

  <div v-if="fitNote" class="hint ok" style="margin-bottom: 14px">{{ fitNote }}</div>
  <div v-if="fitError" class="hint bad" style="margin-bottom: 14px">{{ fitError }}</div>

  <div v-if="!data?.available" class="panel">
    <div class="empty">{{ data?.reason ?? '加载中…' }}</div>
  </div>

  <template v-else>
    <div class="hint" style="margin-bottom: 16px">
      <Icon name="shield" :size="16" />
      <div>
        <b>证据范围：冻结测试段（W6）</b> · {{ data.combo }}（{{ data.dataset }}，H={{ data.horizon }}）·
        {{ data.n_origins }} 个测试起点 / {{ data.n_points }} 个评分点 · 测试段于 {{ data.unlocked_at }} 一次性解锁；
        阈值只来自校准段，判定规则在结果产出前已冻结。
      </div>
    </div>

    <div class="stat-grid">
      <div v-for="c in statCards" :key="c.label" class="stat-card">
        <div>
          <div class="stat-label">{{ c.label }}</div>
          <div class="stat-value">{{ c.value }}<small v-if="c.unit">{{ c.unit }}</small></div>
          <div class="stat-delta">{{ c.note }}</div>
        </div>
        <div class="stat-icon" :class="c.tone">
          <Icon :name="c.icon" :size="19" />
        </div>
      </div>
    </div>

    <div class="stat-grid" style="grid-template-columns: repeat(auto-fit, minmax(260px, 1fr))">
      <div v-for="h in verdicts" :key="h.hypothesis" class="card">
        <div class="row" style="justify-content: space-between; margin-bottom: 8px">
          <b>{{ h.hypothesis }}</b>
          <span class="tag" :class="statusClass(h.status)">{{ statusLabel(h.status) }}</span>
        </div>
        <div class="muted" style="line-height: 1.7">{{ verdictDetail(h) }}</div>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-head">
        <div>
          <div class="panel-title">原始 vs 校准（冻结测试段）</div>
          <div class="panel-desc">覆盖率目标 0.90；区间为 95% moving-block bootstrap</div>
        </div>
        <span class="tag info">α = 0.10</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>阶段</th>
              <th>覆盖率</th>
              <th>95% CI</th>
              <th>覆盖差距 |cov − 0.9|</th>
              <th>平均宽度</th>
              <th>宽度 95% CI</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in data.summary" :key="r.stage">
              <td class="strong">{{ r.stage === 'raw' ? '原始区间' : '校准区间' }}</td>
              <td class="num">{{ pct(r.coverage) }}</td>
              <td class="num muted">{{ pct(r.coverage_lo) }} – {{ pct(r.coverage_hi) }}</td>
              <td class="num">{{ r.coverage_gap.toFixed(4) }}</td>
              <td class="num">{{ r.width.toFixed(4) }}</td>
              <td class="num muted">{{ r.width_lo.toFixed(4) }} – {{ r.width_hi.toFixed(4) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="panel-head">
        <div>
          <div class="panel-title">逐 horizon 校准参数</div>
          <div class="panel-desc">k = ceil((n_cal + 1)(1 − α))，α = 0.10；阈值只在校准段拟合，逐 horizon 独立</div>
        </div>
        <span class="tag" :class="(data.insufficient_horizons ?? 0) > 0 ? 'warn' : 'ok'">
          样本不足 {{ data.insufficient_horizons ?? 0 }} 个 horizon
        </span>
      </div>
      <div class="table-wrap" style="max-height: 420px; overflow-y: auto">
        <table>
          <thead>
            <tr>
              <th>h</th>
              <th>n_cal</th>
              <th>k</th>
              <th>q</th>
              <th>样本量判定</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in data.per_horizon" :key="h.horizon">
              <td class="num strong">{{ h.horizon }}</td>
              <td class="num">{{ h.n_cal }}</td>
              <td class="num">{{ h.k }}</td>
              <td class="num">{{ h.q.toFixed(4) }}</td>
              <td>
                <span class="tag" :class="h.enough_for_stable ? 'ok' : 'bad'">
                  {{ h.enough_for_stable ? '充足' : '偏少（< 100）' }}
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
import Icon from '../components/Icon.vue'
import { api } from '../api'
import type { CalibrationResponse, HypothesisVerdict } from '../api'

interface StatCard {
  label: string
  value: string
  unit: string
  note: string
  icon: string
  tone: string
}

const data = ref<CalibrationResponse | null>(null)
const combo = ref('household_h24')
const combos = ref<string[]>(['household_h24', 'household_h48', 'metro_h24'])
const fitting = ref(false)
const fitNote = ref('')
const fitError = ref('')

function comboLabel(value: string) {
  const [name, h] = value.split('_h')
  return `${name === 'household' ? 'Household' : 'Metro'} · H=${h}`
}

async function load() {
  fitNote.value = ''
  fitError.value = ''
  try {
    data.value = await api.calibration(combo.value)
    if (data.value?.available_combos?.length) combos.value = data.value.available_combos
  } catch (e) {
    fitError.value = (e as Error).message
  }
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

const statCards = computed<StatCard[]>(() => [
  {
    label: '校准后覆盖率',
    value: pct(row('calibrated')?.coverage),
    unit: '',
    note: `95% CI ${pct(row('calibrated')?.coverage_lo)} – ${pct(row('calibrated')?.coverage_hi)}`,
    icon: 'target',
    tone: '',
  },
  {
    label: '覆盖差距缩减',
    value: pct(row('calibrated')?.gap_reduction, true),
    unit: '',
    note: 'H2 要求 ≥ 50%',
    icon: 'trend',
    tone: 'teal',
  },
  {
    label: '区间宽度增幅',
    value: pct(row('calibrated')?.width_increase, true),
    unit: '',
    note: 'H2 要求 ≤ 25%',
    icon: 'compare',
    tone: 'violet',
  },
  {
    label: '每 horizon 校准样本',
    value: `${data.value?.n_cal_median ?? '—'}`,
    unit: '个',
    note: `低于 100 的 horizon：${data.value?.insufficient_horizons ?? 0} 个`,
    icon: 'layers',
    tone: 'amber',
  },
])

const verdicts = computed(() =>
  (['H1', 'H2', 'H3'] as const)
    .map((key) => data.value?.hypotheses?.[key])
    .filter((h): h is HypothesisVerdict => Boolean(h)),
)

const statusLabel = (status: string) =>
  ({ supported: '支持', not_supported: '未支持', undetermined: '不可判定' })[status] ?? status

const statusClass = (status: string) =>
  status === 'supported' ? 'ok' : status === 'not_supported' ? 'bad' : 'warn'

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
