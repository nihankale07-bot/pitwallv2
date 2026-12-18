import { interpolateDriverPos } from './replayClock'
import type { DriverOverrideFn, ReplayBundle, SimulateResult } from './types'

/**
 * Build a DriverOverrideFn for strategy replay from the end of decision_lap.
 * Re-times my driver's simulated lap durations along a clean real racing line,
 * and uses the pit_lane polyline on simulated pit laps.
 */
export function buildStrategyOverride(
  replay: ReplayBundle,
  sim: SimulateResult
): { decisionEndMs: number; override: DriverOverrideFn } {
  const drv = replay.drivers.find((d) => d.driver_number === sim.driver_number)
  const realLaps = replay.laps[String(sim.driver_number)] ?? []
  const decLapObj = realLaps.find((l) => l.lap === sim.decision_lap)
  const decisionEndMs = decLapObj?.end_ms ?? sim.laps[0]?.start_ms ?? 0

  // Pick a clean normal lap from my driver as the reference racing line
  const cleanCandidates = realLaps.filter(
    (l) => !l.is_pit_out && l.start_ms !== null && l.end_ms !== null && l.duration_s !== null
  )
  cleanCandidates.sort((a, b) => (a.duration_s ?? 999) - (b.duration_s ?? 999))
  const refLap = cleanCandidates[Math.floor(cleanCandidates.length / 2)] ?? cleanCandidates[0]

  const samplePolyline = (pts: [number, number][], u: number): [number, number] => {
    if (pts.length === 0) return [0, 0]
    if (pts.length === 1) return pts[0]
    const clamped = Math.max(0, Math.min(1, u))
    const fIdx = clamped * (pts.length - 1)
    const i0 = Math.floor(fIdx)
    const i1 = Math.min(pts.length - 1, i0 + 1)
    const frac = fIdx - i0
    return [
      pts[i0][0] + (pts[i1][0] - pts[i0][0]) * frac,
      pts[i0][1] + (pts[i1][1] - pts[i0][1]) * frac,
    ]
  }

  const override: DriverOverrideFn = (timeMs: number) => {
    if (timeMs < decisionEndMs || !drv || sim.laps.length === 0) return null

    // Find active simulated lap
    const lastSim = sim.laps[sim.laps.length - 1]
    if (timeMs >= lastSim.end_ms) {
      const [fx, fy] = replay.track.start_finish
      return {
        x: fx,
        y: fy,
        lap: lastSim.lap,
        compound: lastSim.compound,
        tyreAge: lastSim.tyre_age,
        stint: 1 + sim.pit_laps.length,
        isPit: false,
      }
    }

    const simLap =
      sim.laps.find((l) => timeMs >= l.start_ms && timeMs < l.end_ms) ?? lastSim
    const span = Math.max(1, simLap.end_ms - simLap.start_ms)
    const u = Math.max(0, Math.min(1, (timeMs - simLap.start_ms) / span))
    const pitsDone = sim.pit_laps.filter((p) => p < simLap.lap).length

    // On a pit lap, route final 25% of the lap through pit_lane with PIT flag
    if (simLap.is_pit && replay.track.pit_lane.length > 2 && u >= 0.75) {
      const pitU = (u - 0.75) / 0.25
      const [px, py] = samplePolyline(replay.track.pit_lane, pitU)
      return {
        x: px,
        y: py,
        lap: simLap.lap,
        compound: simLap.compound,
        tyreAge: simLap.tyre_age,
        stint: 1 + pitsDone,
        isPit: true,
      }
    }

    if (refLap && refLap.start_ms !== null && refLap.end_ms !== null) {
      const refT = refLap.start_ms + u * (refLap.end_ms - refLap.start_ms)
      const pos = interpolateDriverPos(drv, refT, replay.sample_hz)
      return {
        x: pos.x,
        y: pos.y,
        lap: simLap.lap,
        compound: simLap.compound,
        tyreAge: simLap.tyre_age,
        stint: 1 + pitsDone,
        isPit: simLap.is_pit && u >= 0.75,
      }
    }

    const [tx, ty] = samplePolyline(replay.track.polyline, u)
    return {
      x: tx,
      y: ty,
      lap: simLap.lap,
      compound: simLap.compound,
      tyreAge: simLap.tyre_age,
      stint: 1 + pitsDone,
      isPit: simLap.is_pit && u >= 0.75,
    }
  }

  return { decisionEndMs, override }
}
