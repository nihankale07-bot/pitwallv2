import type {
  DriverLap,
  DriverMeta,
  DriverOverrideFn,
  LeaderboardEntry,
  RaceMeta,
  ReplayBundle,
  ReplayDriver,
  TrackEvent,
  TrackStatus,
} from './types'

export interface CarFrame {
  driver_number: number
  name_acronym: string
  team_colour: string
  x: number
  y: number
  retired: boolean
  is_my_driver: boolean
  is_pit?: boolean
}

export function getTrackStatusAtTime(events: TrackEvent[], timeMs: number): TrackStatus {
  for (const ev of events) {
    if (timeMs >= ev.start_ms && timeMs <= ev.end_ms) {
      return ev.type
    }
  }
  return 'GREEN'
}

export function interpolateDriverPos(
  driver: ReplayDriver,
  timeMs: number,
  sampleHz: number
): { x: number; y: number } {
  const samples = driver.samples
  if (samples.length === 0) return { x: 0, y: 0 }
  if (timeMs <= samples[0][0]) return { x: samples[0][1], y: samples[0][2] }
  const last = samples[samples.length - 1]
  if (timeMs >= last[0]) return { x: last[1], y: last[2] }

  const stepMs = 1000 / sampleHz
  const idx = Math.min(
    samples.length - 2,
    Math.max(0, Math.floor((timeMs - samples[0][0]) / stepMs))
  )
  const a = samples[idx]
  const b = samples[idx + 1]
  const span = b[0] - a[0]
  if (span <= 0) return { x: a[1], y: a[2] }
  const u = Math.max(0, Math.min(1, (timeMs - a[0]) / span))
  return {
    x: a[1] + (b[1] - a[1]) * u,
    y: a[2] + (b[2] - a[2]) * u,
  }
}

export function getDriverLapAtTime(
  laps: DriverLap[],
  timeMs: number
): { currentLap: number; lastCompleted: DriverLap | null; activeLap: DriverLap | null } {
  let lastCompleted: DriverLap | null = null
  let activeLap: DriverLap | null = null

  for (const l of laps) {
    if (l.end_ms !== null && l.end_ms <= timeMs) {
      lastCompleted = l
    }
    if (l.start_ms !== null && l.start_ms <= timeMs && (l.end_ms === null || timeMs < l.end_ms)) {
      activeLap = l
    }
  }

  const currentLap = activeLap ? activeLap.lap : lastCompleted ? lastCompleted.lap : 1
  return { currentLap, lastCompleted, activeLap }
}

export function getPauseDecisionLap(
  replay: ReplayBundle,
  myDriverNumber: number,
  timeMs: number
): number {
  const laps = replay.laps[String(myDriverNumber)] ?? []
  const { lastCompleted } = getDriverLapAtTime(laps, timeMs)
  return lastCompleted ? lastCompleted.lap : 0
}

export function getLeaderLap(replay: ReplayBundle, timeMs: number): number {
  let maxLap = 1
  for (const d of replay.drivers) {
    const laps = replay.laps[String(d.driver_number)] ?? []
    const { currentLap } = getDriverLapAtTime(laps, timeMs)
    if (currentLap > maxLap) maxLap = currentLap
  }
  return Math.min(maxLap, replay.total_laps)
}

export function getLapStartTimes(replay: ReplayBundle, driverNumber: number): Map<number, number> {
  const map = new Map<number, number>()
  const laps = replay.laps[String(driverNumber)] ?? []
  for (const l of laps) {
    if (l.start_ms !== null) map.set(l.lap, l.start_ms)
  }
  return map
}

export function computeCarFrames(
  replay: ReplayBundle,
  meta: RaceMeta,
  myDriverNumber: number,
  timeMs: number,
  driverOverride?: DriverOverrideFn
): CarFrame[] {
  const metaByDrv = new Map<number, DriverMeta>()
  for (const m of meta.drivers) metaByDrv.set(m.driver_number, m)

  const frames: CarFrame[] = []
  for (const d of replay.drivers) {
    const isMy = d.driver_number === myDriverNumber
    if (isMy && driverOverride) {
      const ov = driverOverride(timeMs)
      if (ov) {
        frames.push({
          driver_number: d.driver_number,
          name_acronym: d.name_acronym,
          team_colour: d.team_colour,
          x: ov.x,
          y: ov.y,
          retired: false,
          is_my_driver: true,
          is_pit: ov.isPit,
        })
        continue
      }
    }

    const dm = metaByDrv.get(d.driver_number)
    if (d.samples.length === 0) continue
    const retired = Boolean(dm && !dm.finished && timeMs >= d.last_valid_sample_ms)
    const pos = interpolateDriverPos(d, timeMs, replay.sample_hz)
    frames.push({
      driver_number: d.driver_number,
      name_acronym: d.name_acronym,
      team_colour: d.team_colour,
      x: pos.x,
      y: pos.y,
      retired,
      is_my_driver: isMy,
    })
  }
  return frames
}

export function computeLeaderboard(
  replay: ReplayBundle,
  meta: RaceMeta,
  myDriverNumber: number,
  timeMs: number,
  driverOverride?: DriverOverrideFn
): LeaderboardEntry[] {
  const metaByDrv = new Map<number, DriverMeta>()
  for (const m of meta.drivers) metaByDrv.set(m.driver_number, m)

  interface Row {
    driver_number: number
    name_acronym: string
    team_colour: string
    laps_completed: number
    last_crossing_ms: number
    start_pos: number
    current_lap: number
    compound: string | null
    tyre_age: number | null
    last_lap_s: number | null
    stops: number
    retired: boolean
  }

  const rows: Row[] = []
  const ov = driverOverride ? driverOverride(timeMs) : null
  for (const d of replay.drivers) {
    const dm = metaByDrv.get(d.driver_number)
    const laps = replay.laps[String(d.driver_number)] ?? []
    const { currentLap, lastCompleted, activeLap } = getDriverLapAtTime(laps, timeMs)
    const isMy = d.driver_number === myDriverNumber
    const retired = isMy && ov ? false : Boolean(dm && !dm.finished && timeMs >= d.last_valid_sample_ms)
    const refLap = activeLap ?? lastCompleted ?? laps[0] ?? null
    const stint = isMy && ov && ov.stint !== null ? ov.stint : (refLap?.stint ?? 1)

    rows.push({
      driver_number: d.driver_number,
      name_acronym: d.name_acronym,
      team_colour: d.team_colour,
      laps_completed: lastCompleted ? lastCompleted.lap : 0,
      last_crossing_ms: lastCompleted?.end_ms ?? 0,
      start_pos: dm?.start_position ?? 99,
      current_lap: isMy && ov ? ov.lap : currentLap,
      compound: isMy && ov ? ov.compound : (refLap?.compound ?? null),
      tyre_age: isMy && ov ? ov.tyreAge : (refLap?.tyre_age ?? null),
      last_lap_s: lastCompleted?.duration_s ?? null,
      stops: Math.max(0, stint - 1),
      retired,
    })
  }

  // Active cars ordered by laps_completed desc, then last_crossing_ms asc (like lap_chart)
  // Retired cars placed at bottom ordered by laps_completed desc
  rows.sort((a, b) => {
    if (a.retired !== b.retired) return a.retired ? 1 : -1
    if (a.laps_completed !== b.laps_completed) return b.laps_completed - a.laps_completed
    if (a.laps_completed === 0) return a.start_pos - b.start_pos
    if (a.last_crossing_ms !== b.last_crossing_ms) return a.last_crossing_ms - b.last_crossing_ms
    return a.driver_number - b.driver_number
  })

  const leader = rows.find((r) => !r.retired) ?? rows[0]
  return rows.map((r, idx) => {
    let gapText = '—'
    if (r.retired) {
      gapText = 'OUT'
    } else if (idx === 0) {
      gapText = 'LEADER'
    } else if (leader && r.laps_completed === leader.laps_completed && r.laps_completed > 0) {
      const gapS = (r.last_crossing_ms - leader.last_crossing_ms) / 1000
      gapText = `+${gapS.toFixed(1)}s`
    } else if (leader && leader.laps_completed > r.laps_completed) {
      gapText = `+${leader.laps_completed - r.laps_completed}L`
    }

    return {
      position: idx + 1,
      driver_number: r.driver_number,
      name_acronym: r.name_acronym,
      team_colour: r.team_colour,
      laps_completed: r.laps_completed,
      current_lap: r.current_lap,
      gap_text: gapText,
      compound: r.compound,
      tyre_age: r.tyre_age,
      last_lap_s: r.last_lap_s,
      stops: r.stops,
      retired: r.retired,
      is_my_driver: r.driver_number === myDriverNumber,
    }
  })
}
