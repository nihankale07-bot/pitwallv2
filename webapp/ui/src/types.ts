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
