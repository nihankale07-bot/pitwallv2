export type TrackStatus = 'GREEN' | 'SC' | 'VSC' | 'RED'

export interface RaceSummary {
  id: string
  session_key: number | null
  year: number | null
  circuit: string
  country: string
  total_laps: number
  sc_count: number
  vsc_count: number
  has_replay: boolean
  replay_ready: boolean
}

export interface TrackEvent {
  type: 'SC' | 'VSC' | 'RED'
  start_ms: number
  end_ms: number
}

export interface ResultRow {
  position: number
  driver_number: number
  name_acronym: string
  laps_completed: number
  finish_ms: number
  gap_s: number | null
}

export interface DriverMeta {
  driver_number: number
  name_acronym: string
  full_name: string
  team_name: string
  team_colour: string
  start_position: number | null
  finish_position: number | null
  laps_completed: number
  finished: boolean
  retired_lap: number | null
  last_valid_sample_ms: number
  clean_laps: number
  strategy_available: boolean
}

export interface RaceMeta {
  race: string
  session_key: number
  t0_iso: string
  duration_ms: number
  sample_hz: number
  total_laps: number
  events: TrackEvent[]
  result: ResultRow[]
  drivers: DriverMeta[]
}

export interface TrackData {
  polyline: [number, number][]
  pit_lane: [number, number][]
  start_finish: [number, number]
  bounds: {
    min_x: number
    max_x: number
    min_y: number
    max_y: number
  }
}

export interface DriverLap {
  lap: number
  start_ms: number | null
  end_ms: number | null
  duration_s: number | null
  compound: string | null
  tyre_age: number | null
  stint: number | null
  is_pit_out: boolean
}

export interface ReplayDriver {
  driver_number: number
  name_acronym: string
  full_name: string
  team_name: string
  team_colour: string
  zero_zero_rows: number
  last_valid_sample_ms: number
  interpolated_gaps_ms: [number, number][]
  samples: [number, number, number][] // [t_ms, x, y]
}

export interface ReplayBundle {
  race: string
  session_key: number
  t0_iso: string
  duration_ms: number
  sample_hz: number
  total_laps: number
  track: TrackData
  events: TrackEvent[]
  result: ResultRow[]
  drivers: ReplayDriver[]
  laps: Record<string, DriverLap[]>
}

export interface DriverOverrideSample {
  x: number
  y: number
  lap: number
  compound: string | null
  tyreAge: number | null
  stint: number | null
  isPit?: boolean
}

export type DriverOverrideFn = (timeMs: number) => DriverOverrideSample | null

export interface LeaderboardEntry {
  position: number
  driver_number: number
  name_acronym: string
  team_colour: string
  laps_completed: number
  current_lap: number
  gap_text: string
  compound: string | null
  tyre_age: number | null
  last_lap_s: number | null
  stops: number
  retired: boolean
  is_my_driver: boolean
}

export interface StrategyOption {
  id: string
  label: string
  flexible: boolean
  pit_lap: number | null
  compound: string | null
  average: number
  no_sc: number
  with_sc: number
  bad_case: number
}

export interface RecommendResult {
  race: string
  driver: string
  driver_number: number
  decision_lap: number
  share_with_sc: number
  elapsed_s: number
  cached: boolean
  options: StrategyOption[]
  stay_out: StrategyOption | null
  real_team_call: {
    stops: { lap: number; compound: string }[]
    label: string
  }
}

export interface JobStatus {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: number
  error: string | null
  result: RecommendResult | null
}

export interface SimLapRow {
  lap: number
  duration_s: number
  compound: string
  tyre_age: number
  is_pit: boolean
  status: TrackStatus
  start_ms: number
  end_ms: number
}

export interface ClassificationRow {
  position: number
  driver_number: number
  name_acronym: string
  laps_completed: number
  finish_ms: number
  gap_s: number | null
  is_my_driver?: boolean
}

export interface SimulateResult {
  race: string
  driver: string
  driver_number: number
  decision_lap: number
  decision_end_ms: number
  option: string | null
  used_early_sc: boolean
  last_lap: number
  pit_laps: number[]
  laps: SimLapRow[]
  sim_real_finish_ms: number
  sim_chosen_finish_ms: number
  projected_finish_ms: number
  real_finish_ms: number
  time_delta_s: number
  projected_position: number
  real_position: number
  place_delta: number
  winner: string | null
  projected_classification: ClassificationRow[]
  real_classification: ClassificationRow[]
}
