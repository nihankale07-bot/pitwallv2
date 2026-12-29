import { describe, expect, it } from 'vitest'
import {
  getWinnerInfo,
  shouldResetCelebrationTrigger,
  shouldTriggerWinnerCelebration,
} from './winnerTrigger'
import type { RaceMeta, ReplayBundle, SimulateResult } from './types'

const mockMeta: RaceMeta = {
  race: 'test_race',
  session_key: 1,
  t0_iso: '2025-01-01T00:00:00Z',
  duration_ms: 100000,
  sample_hz: 2,
  total_laps: 10,
  events: [],
  result: [],
  drivers: [
    {
      driver_number: 1,
      name_acronym: 'VER',
      full_name: 'Max VERSTAPPEN',
      team_name: 'Red Bull Racing',
      team_colour: '#4781D7',
      start_position: 1,
      finish_position: 1,
      laps_completed: 10,
      finished: true,
      retired_lap: null,
      last_valid_sample_ms: 90000,
      clean_laps: 10,
      strategy_available: true,
    },
    {
      driver_number: 4,
      name_acronym: 'NOR',
      full_name: 'Lando NORRIS',
      team_name: 'McLaren',
      team_colour: '#F47600',
      start_position: 2,
      finish_position: 2,
      laps_completed: 10,
      finished: true,
      retired_lap: null,
      last_valid_sample_ms: 92000,
      clean_laps: 10,
      strategy_available: true,
    },
    {
      driver_number: 16,
      name_acronym: 'LEC',
      full_name: 'Charles LECLERC',
      team_name: 'Ferrari',
      team_colour: '#E8002D',
      start_position: 3,
      finish_position: 3,
      laps_completed: 9,
      finished: true,
      retired_lap: null,
      last_valid_sample_ms: 88000,
      clean_laps: 9,
      strategy_available: true,
    },
  ],
}

const mockReplay: ReplayBundle = {
  race: 'test_race',
  session_key: 1,
  t0_iso: '2025-01-01T00:00:00Z',
  duration_ms: 100000,
  sample_hz: 2,
  total_laps: 10,
  track: {
    polyline: [[0, 0], [100, 0]],
    pit_lane: [],
    start_finish: [0, 0],
    bounds: { min_x: 0, max_x: 100, min_y: 0, max_y: 10 },
  },
  events: [],
  result: [
    { position: 3, driver_number: 16, name_acronym: 'LEC', laps_completed: 9, finish_ms: 88000, gap_s: null },
    { position: 1, driver_number: 1, name_acronym: 'VER', laps_completed: 10, finish_ms: 90000, gap_s: 0 },
    { position: 2, driver_number: 4, name_acronym: 'NOR', laps_completed: 10, finish_ms: 92000, gap_s: 2 },
  ],
  drivers: [],
  laps: {},
}

describe('winnerTrigger', () => {
  it('fires once when crossing winner finish time forward while playing', () => {
    expect(
      shouldTriggerWinnerCelebration({
        prevTimeMs: 89000,
        nextTimeMs: 89999,
        winnerFinishMs: 90000,
        playing: true,
        alreadyTriggered: false,
      })
    ).toBe(false)

    expect(
      shouldTriggerWinnerCelebration({
        prevTimeMs: 89900,
        nextTimeMs: 90050,
        winnerFinishMs: 90000,
        playing: true,
        alreadyTriggered: false,
      })
    ).toBe(true)

    expect(
      shouldTriggerWinnerCelebration({
        prevTimeMs: 89900,
        nextTimeMs: 90050,
        winnerFinishMs: 90000,
        playing: true,
        alreadyTriggered: true,
      })
    ).toBe(false)
  })

  it('does not trigger when paused or scrubbing backwards, and resets when rewinding', () => {
    expect(
      shouldTriggerWinnerCelebration({
        prevTimeMs: 89500,
        nextTimeMs: 90500,
        winnerFinishMs: 90000,
        playing: false,
        alreadyTriggered: false,
      })
    ).toBe(false)

    expect(
      shouldTriggerWinnerCelebration({
        prevTimeMs: 91000,
        nextTimeMs: 89500,
        winnerFinishMs: 90000,
        playing: true,
        alreadyTriggered: false,
      })
    ).toBe(false)

    expect(shouldResetCelebrationTrigger(89000, 90000)).toBe(true)
    expect(shouldResetCelebrationTrigger(90000, 90000)).toBe(false)
  })

  it('orders lapped finishers properly and switches to projected winner in strategy mode', () => {
    const realWinner = getWinnerInfo(mockReplay, mockMeta, 1, null)!
    expect(realWinner.winnerAcronym).toBe('VER')
    expect(realWinner.winnerFinishMs).toBe(90000)
    expect(realWinner.isProjected).toBe(false)
    expect(realWinner.isMyDriver).toBe(true)
    expect(realWinner.podium[2].name_acronym).toBe('LEC')
    expect(realWinner.podium[2].gap_text).toBe('+1L')

    const mockSim: SimulateResult = {
      race: 'test_race',
      driver: 'NOR',
      driver_number: 4,
      decision_lap: 5,
      decision_end_ms: 45000,
      option: 'lap 6 SOFT',
      used_early_sc: false,
      last_lap: 10,
      pit_laps: [6],
      laps: [],
      sim_real_finish_ms: 92000,
      sim_chosen_finish_ms: 88500,
      projected_finish_ms: 88500,
      real_finish_ms: 92000,
      time_delta_s: -3.5,
      projected_position: 1,
      real_position: 2,
      place_delta: 1,
      winner: 'NOR',
      projected_classification: [
        { position: 1, driver_number: 4, name_acronym: 'NOR', laps_completed: 10, finish_ms: 88500, gap_s: 0 },
        { position: 2, driver_number: 1, name_acronym: 'VER', laps_completed: 10, finish_ms: 90000, gap_s: 1.5 },
        { position: 3, driver_number: 16, name_acronym: 'LEC', laps_completed: 9, finish_ms: 88000, gap_s: null },
      ],
      real_classification: mockReplay.result,
    }
    const projWinner = getWinnerInfo(mockReplay, mockMeta, 4, mockSim)!
    expect(projWinner.winnerAcronym).toBe('NOR')
    expect(projWinner.winnerFinishMs).toBe(88500)
    expect(projWinner.isProjected).toBe(true)
    expect(projWinner.isMyDriver).toBe(true)
  })
})
