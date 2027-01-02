export interface Account {
  id: number
  username: string
  display_name: string
  org: string
  role: 'admin' | 'expert' | 'field_officer'
  is_active: boolean
  version: number
}
export interface Point {
  lon: number
  lat: number
}
export interface Disaster {
  id: string
  name: string
  region: string
  disaster_type: string
  chain_stages: string[]
  event_time: string
  location: Point
  gully_location: Point | null
  status: 'active' | 'archived' | 'draft'
  description: string
  version: number
}
export interface Version {
  id: string
  version: number
  is_active: boolean
}
export interface Snapshot extends Version {
  summary: { is_scenario: boolean; params: Record<string, number> }
  status: string
  evaluation_time: string
  data_until: string
  algorithm_version: string
}
export interface Artifact {
  kind: string
  name: string
  storage_uri: string
  bounds: [number, number, number, number]
  metadata: { layer?: string; time_s?: number }
}
export type State = 'normal' | 'watch' | 'alert' | 'critical'
export interface Band {
  state: State
  label: string
  value: number | null
}
export interface Threshold {
  key: string
  label: string
  value: number
  meaning: string
}
export interface Scale {
  metric_key: string
  plain_name: string
  display_name: string
  direction: 'higher_worse' | 'lower_worse'
  unit: string
  bands: Band[]
  thresholds: Threshold[]
}
export interface Rule extends Scale, Version {
  event_type: string
  plain_meaning_template: string
}
export interface Signal extends Scale {
  current_value: number
  state: State
  state_label: string
  plain_meaning: string
  window: string
  trend: { direction: 'up' | 'down' | 'static' | 'stable'; change_rate: number | null; period: string }
  distance: { next_threshold_label: string | null; to_next_threshold_ratio: number | null }
}
export interface Ruler extends Signal {
  history: { time: string; value: number }[]
  evidence: {
    snapshot_path: string
    technical: {
      rule_version: number
      rule_id: string
      calibration?: number
      background?: number
      windows?: { k_days: number; event: number; bg_median: number }[]
    }
  }
}
export interface Action {
  text: string
  priority: number
  owner_hint: string
}
export interface ActionWindow {
  code: string
  label: string
  active: boolean
  start: string | null
  end: string | null
  actions: Action[]
  notice: string
  basis: string
}
export interface Condition {
  op?: 'any_of' | 'all_of' | 'not'
  conditions?: Condition[]
  condition?: Condition
  type?: string
  metric_key?: string
  branch_key?: string
  state?: State
  threshold?: number
  horizon_h?: number
  target?: string
}
export interface Policy extends Version {
  event_type: string
  name: string
  levels: {
    code: string
    label: string
    review_status: 'draft' | 'reviewed'
    rule_id: string
    condition: Condition
    actions: Action[]
  }[]
  window_rules: { validity_h: number; preparation_h: number; margin_min: number }
}
export interface Warning {
  level: string
  max_level: number
  label: string
  plain_summary: string
  windows: ActionWindow[]
  strength: string
}
export interface Forecast {
  series: { time: string; probability: number; cdf: number }[]
  pi24: number
  threshold: number
  conditional_interval: string[]
  width_h: number
  effective_members: number
  coverage: number
  earliest_crossing: string | null
  envelope_km: number[]
}
export interface Track {
  key: string
  phase: string
  final_cv: number
  runout_km: number
  reached: boolean
  arrival_s: number | null
}
export type Param = 'mu' | 'xi' | 'E_s' | 'E_w'
export type Params = Record<Param, number>
export type Ranges = Record<Param, [number, number]>
export type Sample = Params & Pick<Track, 'final_cv' | 'arrival_s' | 'runout_km'> & { sample: number }
export interface Meta {
  snapshot_id: string
  snapshot_version: number
  policy_version: number
  threshold_digest: string
  evaluation_time: string
  data_until: string
  limitations: string[]
  notice: string
  historical: boolean
  is_scenario: boolean
}
export interface Reading<P, T> extends Meta {
  plain: P
  technical: T & { policy_id: string }
}
export interface Facts {
  reach_confirmed: boolean
  rules: {
    code: string
    rule_ids: string[]
    inputs: { condition: Condition; value: number | string | boolean; matched: boolean }[]
  }[]
}
export type Assessment = Reading<
  Warning,
  Facts & {
    forecast: Forecast
    rulers: Record<string, Ruler>
    trigger: { branches: Record<string, boolean> }
  }
> & { assessment_id: string }
export type Overview = Reading<
  Warning & {
    event: { chain_stages: string[] }
    signals: Signal[]
    artifacts: Artifact[]
    phases: string[]
    envelope_km: number[]
  },
  Facts
>
export type Signals = Reading<
  { items: Signal[] },
  {
    rulers: Record<string, Ruler>
    signals: { items: { key: string; rank: number; consensus: number }[] }
  }
>
export type Simulation = Reading<
  {
    tracks: Track[]
    target_km: number
    scenario_params: Ranges
    heavy_params: Ranges
    artifacts: Artifact[]
  },
  { simulation: { scope: string; sensitivity: Sample[] } }
>
export type Scenario = Reading<
  Warning & { previous_level: string; estimate: Track & Sample & { method: string } },
  Facts
>
export type Readings = {
  overview: Overview
  signals: Signals
  warning: Assessment
  simulation: Simulation
}
export interface Knowledge extends Version {
  title: string
  code: string
  category: string
  metric_keys: string[]
  tags: string[]
  content: string
  review_status: 'draft' | 'reviewed'
  notice: string
}
export interface Job {
  id: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
  job_type: string
  progress: number
  created_at: string
  started_at: string | null
  finished_at: string | null
  error_message: string
  result: { download_url?: string; report_id?: string; snapshot_id?: string; version?: number }
}
export interface Report {
  id: string
  title: string
  status: string
  created_at: string
  snapshot: string
  warning_assessment: string
  model_name: string
  prompt_template_version: string
  generated_by: string
  sections: {
    notice: string
    summary: string
    warning: string
    actions: string[]
    signals: Record<string, string>
    limitations: string[]
    references: string[]
    evaluation_time: string
    data_until: string
  }
}
export interface Dataset {
  id: string
  name: string
  category: string
  status: string
  source: string
  temporal_start: string | null
  temporal_end: string | null
  crs: string
  spatial_extent: unknown
  quality_summary: unknown
  ingested_at: string
  size_bytes: number
  checksum: string
}
