import type { ClassificationRow, RaceMeta, ReplayBundle, SimulateResult } from './types'

export interface PodiumEntry {
  position: number
  driver_number: number
  name_acronym: string
  full_name: string
  team_name: string
  team_colour: string
  finish_ms: number
  gap_text: string
  is_my_driver: boolean
}

export interface WinnerInfo {
  winnerFinishMs: number
  winnerDriverNumber: number
  winnerName: string
  winnerAcronym: string
  winnerTeam: string
  winnerColour: string
  winnerGapToP2: string
  isProjected: boolean
  isMyDriver: boolean
  podium: PodiumEntry[]
}

function formatRaceTime(ms: number): string {
  const totalS = Math.max(0, ms / 1000)
  const hrs = Math.floor(totalS / 3600)
  const mins = Math.floor((totalS % 3600) / 60)
  const secs = totalS % 60
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${secs.toFixed(1).padStart(4, '0')}`
  }
  return `${mins}:${secs.toFixed(1).padStart(4, '0')}`
}

export function sortClassification(rows: ClassificationRow[]): ClassificationRow[] {
  return [...rows].sort((a, b) => {
    if (a.laps_completed !== b.laps_completed) return b.laps_completed - a.laps_completed
    if (a.finish_ms !== b.finish_ms) return a.finish_ms - b.finish_ms
    return a.driver_number - b.driver_number
  })
}

export function getWinnerInfo(
  replay: ReplayBundle,
  meta: RaceMeta,
  myDriverNumber: number,
  activeSim: SimulateResult | null
): WinnerInfo | null {
  const isProjected = Boolean(activeSim && activeSim.projected_classification.length > 0)
  const rawRows: ClassificationRow[] = isProjected
    ? activeSim!.projected_classification
    : replay.result
  if (!rawRows || rawRows.length === 0) return null

  const sorted = sortClassification(rawRows)
  const winner = sorted[0]
  const winnerLaps = winner.laps_completed
  const driverMetaByNum = new Map(meta.drivers.map((d) => [d.driver_number, d]))

  const podium: PodiumEntry[] = sorted.slice(0, 3).map((row, idx) => {
    const dm = driverMetaByNum.get(row.driver_number)
    let gapText = formatRaceTime(row.finish_ms)
    if (idx > 0) {
      if (row.laps_completed === winnerLaps) {
        const gapS = Math.max(0, (row.finish_ms - winner.finish_ms) / 1000)
        gapText = `+${gapS.toFixed(3)}s`
      } else {
        gapText = `+${winnerLaps - row.laps_completed}L`
      }
    }
    return {
      position: idx + 1,
      driver_number: row.driver_number,
      name_acronym: row.name_acronym,
      full_name: dm?.full_name ?? row.name_acronym,
      team_name: dm?.team_name ?? '',
      team_colour: dm?.team_colour ?? '#E10600',
      finish_ms: row.finish_ms,
      gap_text: gapText,
      is_my_driver: row.driver_number === myDriverNumber,
    }
  })

  const p2 = podium[1]
  const gapToP2 = p2 ? `${p2.gap_text} to P2` : formatRaceTime(winner.finish_ms)

  return {
    winnerFinishMs: winner.finish_ms,
    winnerDriverNumber: winner.driver_number,
    winnerName: podium[0].full_name,
    winnerAcronym: podium[0].name_acronym,
    winnerTeam: podium[0].team_name,
    winnerColour: podium[0].team_colour,
    winnerGapToP2: gapToP2,
    isProjected,
    isMyDriver: winner.driver_number === myDriverNumber,
    podium,
  }
}

export interface TriggerInput {
  prevTimeMs: number
  nextTimeMs: number
  winnerFinishMs: number
  playing: boolean
  alreadyTriggered: boolean
}

export function shouldTriggerWinnerCelebration(input: TriggerInput): boolean {
  if (!input.playing || input.alreadyTriggered) return false
  if (input.nextTimeMs <= input.prevTimeMs) return false
  return input.prevTimeMs < input.winnerFinishMs && input.nextTimeMs >= input.winnerFinishMs
}

export function shouldResetCelebrationTrigger(
  nextTimeMs: number,
  winnerFinishMs: number
): boolean {
  return nextTimeMs < winnerFinishMs
}
