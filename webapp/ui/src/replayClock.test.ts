import { describe, expect, it } from 'vitest'
import {
  computeCarFrames,
  computeLeaderboard,
  getPauseDecisionLap,
  getTrackStatusAtTime,
  interpolateDriverPos,
} from './replayClock'
import type { RaceMeta, ReplayBundle } from './types'

const mockReplay: ReplayBundle = {
  race: 'test_race',
  session_key: 1,
  t0_iso: '2025-01-01T00:00:00Z',
  duration_ms: 900000,
  sample_hz: 2,
  total_laps: 10,
  track: {
    polyline: [[0, 0], [100, 0]],
    pit_lane: [[0, 10], [50, 10]],
    start_finish: [0, 0],
    bounds: { min_x: 0, max_x: 100, min_y: 0, max_y: 10 },
  },
  events: [{ type: 'VSC', start_ms: 655000, end_ms: 855000 }],
  result: [],
  drivers: [
    {
      driver_number: 1,
      name_acronym: 'VER',
      full_name: 'Max Verstappen',
      team_name: 'Red Bull',
      team_colour: '#4781D7',
      zero_zero_rows: 0,
      last_valid_sample_ms: 900000,
      interpolated_gaps_ms: [],
      samples: [
        [0, 0, 0],
        [500, 10, 20],
        [1000, 20, 40],
      ],
    },
    {
      driver_number: 55,
      name_acronym: 'SAI',
      full_name: 'Carlos Sainz',
      team_name: 'Williams',
      team_colour: '#1868DB',
      zero_zero_rows: 0,
      last_valid_sample_ms: 150000,
      interpolated_gaps_ms: [],
      samples: [
        [0, 5, 5],
        [500, 15, 15],
      ],
    },
  ],
  laps: {
    '1': [
      { lap: 1, start_ms: 0, end_ms: 90000, duration_s: 90, compound: 'MEDIUM', tyre_age: 0, stint: 1, is_pit_out: false },
      { lap: 2, start_ms: 90000, end_ms: 180000, duration_s: 90, compound: 'MEDIUM', tyre_age: 1, stint: 1, is_pit_out: false },
    ],
    '55': [
      { lap: 1, start_ms: 0, end_ms: 92000, duration_s: 92, compound: 'SOFT', tyre_age: 0, stint: 1, is_pit_out: false },
    ],
  },
}

const mockMeta: RaceMeta = {
  race: 'test_race',
  session_key: 1,
  t0_iso: '2025-01-01T00:00:00Z',
  duration_ms: 900000,
  sample_hz: 2,
  total_laps: 10,
  events: mockReplay.events,
  result: [],
  drivers: [
    {
      driver_number: 1,
      name_acronym: 'VER',
      full_name: 'Max Verstappen',
      team_name: 'Red Bull',
      team_colour: '#4781D7',
      start_position: 1,
      finish_position: 1,
      laps_completed: 10,
      finished: true,
      retired_lap: null,
      last_valid_sample_ms: 900000,
      clean_laps: 10,
      strategy_available: true,
    },
    {
      driver_number: 55,
      name_acronym: 'SAI',
      full_name: 'Carlos Sainz',
      team_name: 'Williams',
      team_colour: '#1868DB',
      start_position: 2,
      finish_position: 2,
      laps_completed: 1,
      finished: false,
      retired_lap: 2,
      last_valid_sample_ms: 150000,
      clean_laps: 1,
      strategy_available: false,
    },
  ],
}

describe('replayClock', () => {
  it('interpolates driver positions smoothly between 500ms samples', () => {
    const p = interpolateDriverPos(mockReplay.drivers[0], 250, 2)
    expect(p.x).toBeCloseTo(5)
    expect(p.y).toBeCloseTo(10)
  })

  it('detects VSC active window', () => {
    expect(getTrackStatusAtTime(mockReplay.events, 650000)).toBe('GREEN')
    expect(getTrackStatusAtTime(mockReplay.events, 700000)).toBe('VSC')
    expect(getTrackStatusAtTime(mockReplay.events, 860000)).toBe('GREEN')
  })

  it('computes leaderboard from lap crossings and marks retired drivers OUT', () => {
    const lbAt100s = computeLeaderboard(mockReplay, mockMeta, 1, 100000)
    expect(lbAt100s[0].name_acronym).toBe('VER')
    expect(lbAt100s[0].gap_text).toBe('LEADER')
    expect(lbAt100s[1].name_acronym).toBe('SAI')
    expect(lbAt100s[1].gap_text).toBe('+2.0s')

    const lbAt200s = computeLeaderboard(mockReplay, mockMeta, 1, 200000)
    expect(lbAt200s[1].retired).toBe(true)
    expect(lbAt200s[1].gap_text).toBe('OUT')
  })

  it('returns my driver last completed lap on pause', () => {
    expect(getPauseDecisionLap(mockReplay, 1, 95000)).toBe(1)
    expect(getPauseDecisionLap(mockReplay, 1, 180000)).toBe(2)
  })

  it('supports my-driver position override for Phase 4 strategy replay', () => {
    const frames = computeCarFrames(mockReplay, mockMeta, 1, 250, () => ({
      x: 777,
      y: 888,
      lap: 3,
      compound: 'HARD',
      tyreAge: 1,
      stint: 2,
    }))
    const ver = frames.find((f) => f.driver_number === 1)!
    expect(ver.x).toBe(777)
    expect(ver.y).toBe(888)
  })

  it('draws no car frame for drivers with no position samples', () => {
    const emptySampleReplay: ReplayBundle = {
      ...mockReplay,
      drivers: [
        ...mockReplay.drivers,
        {
          driver_number: 22,
          name_acronym: 'TSU',
          full_name: 'Yuki Tsunoda',
          team_name: 'AlphaTauri',
          team_colour: '#6692FF',
          zero_zero_rows: 17540,
          last_valid_sample_ms: 0,
          interpolated_gaps_ms: [[0, 900000]],
          samples: [],
        },
      ],
    }
    const frames = computeCarFrames(emptySampleReplay, mockMeta, 22, 1000)
    expect(frames.find((f) => f.driver_number === 22)).toBeUndefined()
  })
})
