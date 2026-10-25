export interface Dataset {
  id: number
  name: string
  path: string
  target: string
  n_rows: number
  start_ts: string
  end_ts: string
  default_origin_ts: string | null
  created_at: string
}

export interface Point {
  horizon_h: number
  target_ts: string
  y_pred: number
  q05: number
  q50: number
  q95: number
  actual_value: number | null
  status: string
}

export interface ContextPoint {
  timestamp: string
  y: number
}

export interface Metrics {
  mae: number
  rmse: number
  coverage?: number
  width_mean?: number
  pinball_mean?: number
  elapsed_s?: number
  n_points: number
}

export interface ForecastPayload {
  id: number
  dataset_id: number
  dataset_name: string
  model: string
  horizon: number
  origin_ts: string
  status: string
  created_at: string
  finished_at: string | null
  metrics: Metrics | null
  error: string | null
  context: ContextPoint[]
  points: Point[]
}

export interface ForecastListItem {
  id: number
  dataset_id: number
  dataset_name: string
  model: string
  horizon: number
  origin_ts: string
  status: string
  created_at: string
  metrics: Metrics | null
}

export type StageStatus = 'ok' | 'warn' | 'error' | 'idle'

export interface Stage {
  key: string
  label: string
  status: StageStatus
  detail: string
}

export interface Summary {
  datasets: number
  forecasts: number
  completed: number
  failed: number
  monitoring_events: number
  last_forecast: { id: number; model: string; status: string; created_at: string } | null
  daily: { date: string; completed: number; failed: number }[]
  avg_mae: number | null
  avg_pinball: number | null
  avg_coverage: number | null
  model: { id: string; context_length: number; device: string }
  stages: Stage[]
}

export interface PreviewPoint {
  timestamp: string
  y: number | null
  is_imputed: boolean
}

export interface DatasetQuality {
  rows: number
  span_hours: number
  frequency_hours: number
  continuity: number
  duplicates: number
  missing_ratio: number
  imputed_ratio: number
  series: number
}

export interface DatasetPreview {
  available: boolean
  id: number
  name: string
  target: string
  points: PreviewPoint[]
  quality: DatasetQuality
}

export interface SettingsResponse {
  version: string
  model: {
    model_id: string
    context_length: number
    batch_size: number
    quantile_levels: number[]
    device: string
  }
  paths: { database: string; results: string; configs: string }
  splits: {
    target: string
    frequency: string
    ratios: Record<string, number>
    n_rows: number
    segments: Record<string, { n_rows: number; start_ts: string; end_ts: string; n_imputed: number }>
  }
  policy: Record<string, string>
}

export interface CalibrationRow {
  stage: string
  coverage: number
  coverage_lo: number
  coverage_hi: number
  width: number
  width_lo: number
  width_hi: number
  coverage_gap: number
  gap_reduction: number
  width_increase: number
  pinball?: number
  n_points: number
}

export interface HorizonCalibration {
  horizon: number
  n_cal: number
  k: number
  q: number
  sufficient: boolean
  enough_for_stable: boolean
}

export interface HypothesisVerdict {
  hypothesis: string
  status: string
  reason?: string
  rule?: string
  observed?: { coverage_raw: number }
  ci?: [number, number]
  combos?: {
    name: string
    assessable: boolean
    gap_reduction?: number
    width_increase?: number
    success?: boolean
  }[]
}

export interface CalibrationResponse {
  available: boolean
  reason?: string
  evidence_scope?: string
  combo?: string
  available_combos?: string[]
  dataset?: string
  horizon?: number
  n_origins?: number
  n_points?: number
  unlocked_at?: string
  summary?: CalibrationRow[]
  per_horizon?: HorizonCalibration[]
  insufficient_horizons?: number
  n_cal_median?: number
  hypotheses?: { H1?: HypothesisVerdict; H2?: HypothesisVerdict; H3?: HypothesisVerdict } | null
}

export interface CalibrationFitResponse {
  available: boolean
  dataset: string
  horizon: number
  n_origins: number
  n_cal_median: number
  insufficient_horizons: number
  alpha: number
  elapsed_s: number
  cached: boolean
  per_horizon: HorizonCalibration[]
  note: string
}

export interface ModelRow {
  model: string
  mae: number
  rmse: number
  n_points: number
  coverage: number | null
  width: number | null
  pinball_mean: number | null
}

export interface PairedDiff {
  contrast: string
  metric: string
  point: number
  lo: number
  hi: number
  n_resamples: number
  combo: string
}

export interface ModelComparisonResponse {
  available: boolean
  reason?: string
  evidence_scope?: string
  combo?: string
  available_combos?: string[]
  dataset?: string
  horizon?: number
  models?: ModelRow[]
  paired_diff?: PairedDiff[]
  per_horizon?: PerHorizonRow[]
}

export interface PerHorizonRow {
  model: string
  horizon: number
  mae: number
  rmse: number
  coverage: number | null
  width_mean: number | null
  pinball_mean: number | null
}

export interface MonitoringEvent {
  id: number
  layer: string
  scenario: string
  event_ts: string | null
  statistic: number | null
  threshold: number | null
  latency_steps: number | null
  detail: string | null
  created_at: string
}

export interface DriftRow {
  scenario: string
  variant?: string
  n_injections?: number
  l1_detect_rate?: number
  l1_median_latency_h?: number | null
  l1_p90_latency_h?: number | null
  l1_within_12h_rate?: number
  l1_median_fpr?: number
  l2_detect_rate?: number
  l2_median_latency_h?: number | null
  median_lead_h_both_detected?: number | null
  repeats?: number
  l1_detected?: number
  l2_detected?: number
  l1_median_steps?: number | null
  l2_median_steps?: number | null
  l1_false_alarm_mean?: number
  l2_false_alarm_mean?: number
}

export interface HypothesisStatus {
  hypothesis: string
  status: string
  reason?: string
  evidence?: string
}

export interface DriftResponse {
  available: boolean
  reason?: string
  evidence_scope?: string
  method?: string
  primary_variant?: string
  variants?: string[]
  summary?: DriftRow[]
  runs?: Record<string, unknown>[]
  hypotheses?: Record<string, unknown> | null
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      detail = body.detail ?? detail
    } catch {
      /* 保留默认错误信息 */
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

export const api = {
  summary: () => request<Summary>('/api/summary'),
  datasets: () => request<{ items: Dataset[] }>('/api/datasets'),
  preview: (id: number, limit = 200) =>
    request<DatasetPreview>(`/api/datasets/${id}/preview?limit=${limit}`),
  settings: () => request<SettingsResponse>('/api/settings'),
  registerSample: () =>
    request<{ id: number; message: string }>('/api/datasets/register-sample', { method: 'POST' }),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<{ id: number; rows: number; message: string }>('/api/datasets/upload', {
      method: 'POST',
      body: form,
    })
  },
  createForecast: (dataset_id: number, horizon: number, origin_ts?: string) =>
    request<ForecastPayload>('/api/forecasts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_id, horizon, origin_ts: origin_ts || null }),
    }),
  forecast: (id: number) => request<ForecastPayload>(`/api/forecasts/${id}`),
  forecasts: (limit = 50) => request<{ items: ForecastListItem[] }>(`/api/forecasts?limit=${limit}`),
  exportUrl: (id: number) => `/api/exports/${id}`,
  calibration: (combo?: string) =>
    request<CalibrationResponse>(`/api/calibration${combo ? `?combo=${combo}` : ''}`),
  calibrationFit: (dataset: string, horizon: number) =>
    request<CalibrationFitResponse>(`/api/calibration/fit?dataset=${dataset}&horizon=${horizon}`),
  modelComparison: (combo?: string) =>
    request<ModelComparisonResponse>(`/api/model-comparison${combo ? `?combo=${combo}` : ''}`),
  drift: () => request<DriftResponse>('/api/monitoring/drift'),
  events: (limit = 200) =>
    request<{ items: MonitoringEvent[] }>(`/api/monitoring/events?limit=${limit}`),
}
