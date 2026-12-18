import { useEffect, useMemo, useRef, useState } from 'react'
import {
  computeCarFrames,
  computeLeaderboard,
  getLapStartTimes,
  getLeaderLap,
  getPauseDecisionLap,
  getTrackStatusAtTime,
} from '../replayClock'
import type { RaceMeta, ReplayBundle } from '../types'
import { TrackCanvas } from './TrackCanvas'

interface Props {
  replay: ReplayBundle
  meta: RaceMeta
  myDriverNumber: number
  onBack: () => void
}

const SPEEDS = [1, 2, 4, 8] as const

function formatClock(ms: number): string {
  const totalSec = Math.max(0, ms / 1000)
  const mins = Math.floor(totalSec / 60)
  const secs = totalSec % 60
  return `${String(mins).padStart(2, '0')}:${secs.toFixed(1).padStart(4, '0')}`
}

function compoundShort(c: string | null): string {
  if (!c) return '—'
  return c[0].toUpperCase()
}

export function ReplayView({ replay, meta, myDriverNumber, onBack }: Props) {
  const [timeMs, setTimeMs] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(1)
  const [perfAvgMs, setPerfAvgMs] = useState<number | null>(null)

  const playingRef = useRef(playing)
  const speedRef = useRef(speed)
  const timeRef = useRef(timeMs)
  playingRef.current = playing
  speedRef.current = speed
  timeRef.current = timeMs

  // 60fps animation loop + frame time sampler
  useEffect(() => {
    let rafId = 0
    let lastTs = performance.now()
    const frameDeltas: number[] = []
    let lastSampleReport = lastTs

    const tick = (now: number) => {
      const dt = now - lastTs
      lastTs = now
      frameDeltas.push(dt)
      if (frameDeltas.length > 60) frameDeltas.shift()
      if (now - lastSampleReport > 500 && frameDeltas.length >= 10) {
        const avg = frameDeltas.reduce((a, b) => a + b, 0) / frameDeltas.length
        setPerfAvgMs(avg)
        lastSampleReport = now
      }

      if (playingRef.current) {
        const next = Math.min(
          replay.duration_ms,
          timeRef.current + Math.min(dt, 100) * speedRef.current
        )
        timeRef.current = next
        setTimeMs(next)
        if (next >= replay.duration_ms) {
          setPlaying(false)
        }
      }
      rafId = requestAnimationFrame(tick)
    }

    rafId = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafId)
  }, [replay.duration_ms])

  const myLapStarts = useMemo(
    () => getLapStartTimes(replay, myDriverNumber),
    [replay, myDriverNumber]
  )

  const stepLap = (delta: number) => {
    const curLap = getLeaderLap(replay, timeRef.current)
    const targetLap = Math.max(1, Math.min(replay.total_laps, curLap + delta))
    const t = myLapStarts.get(targetLap)
    if (t !== undefined) {
      setTimeMs(t)
    } else {
      const approx = ((targetLap - 1) / Math.max(1, replay.total_laps)) * replay.duration_ms
      setTimeMs(approx)
    }
  }

  // Keyboard shortcuts: Space (play/pause), ArrowLeft/ArrowRight (-/+ 1 lap)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return
      if (e.code === 'Space') {
        e.preventDefault()
        setPlaying((p) => !p)
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault()
        stepLap(-1)
      } else if (e.code === 'ArrowRight') {
        e.preventDefault()
        stepLap(1)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const status = getTrackStatusAtTime(replay.events, timeMs)
  const leaderLap = getLeaderLap(replay, timeMs)
  const pauseLap = getPauseDecisionLap(replay, myDriverNumber, timeMs)
  const frames = useMemo(
    () => computeCarFrames(replay, meta, myDriverNumber, timeMs),
    [replay, meta, myDriverNumber, timeMs]
  )
  const leaderboard = useMemo(
    () => computeLeaderboard(replay, meta, myDriverNumber, timeMs),
    [replay, meta, myDriverNumber, timeMs]
  )
  const myRow = leaderboard.find((r) => r.is_my_driver)

  // Scrubber lap ticks (every 5 laps)
  const lapTicks = useMemo(() => {
    const ticks: { lap: number; pct: number }[] = []
    const drv1 = replay.drivers[0]
    const laps = drv1 ? replay.laps[String(drv1.driver_number)] ?? [] : []
    for (const l of laps) {
      if (l.lap === 1 || l.lap % 5 === 0) {
        if (l.start_ms !== null) {
          ticks.push({ lap: l.lap, pct: (l.start_ms / replay.duration_ms) * 100 })
        }
      }
    }
    return ticks
  }, [replay])

  return (
    <div className="replay-layout">
      {/* Top Bar */}
      <header className="replay-topbar">
        <div className="topbar-left">
          <button type="button" className="btn-ghost" onClick={onBack}>
            ← Drivers
          </button>
          <span className="race-title">{replay.race.toUpperCase()}</span>
          <span className="lap-counter mono">
            LAP {leaderLap} / {replay.total_laps}
          </span>
          <span className="clock-readout mono">{formatClock(timeMs)}</span>
          <span className={`status-pill status-${status.toLowerCase()}`}>{status}</span>
        </div>

        <div className="topbar-controls">
          <button
            type="button"
            className="btn-play"
            onClick={() => setPlaying((p) => !p)}
            title="Play / Pause (Space)"
          >
            {playing ? '❚❚ PAUSE' : '▶ PLAY'}
          </button>
          <div className="speed-group">
            {SPEEDS.map((s) => (
              <button
                key={s}
                type="button"
                className={`btn-speed ${speed === s ? 'active' : ''}`}
                onClick={() => setSpeed(s)}
              >
                {s}x
              </button>
            ))}
          </div>
          {!playing && (
            <span className="pause-note mono" title="Decision lap on pause">
              PAUSED · LAST COMPLETED LAP {pauseLap}
            </span>
          )}
          {perfAvgMs !== null && (
            <span className="perf-chip mono" title="Measured frame interval">
              {perfAvgMs.toFixed(1)}ms ({Math.round(1000 / Math.max(1, perfAvgMs))}fps)
            </span>
          )}
        </div>
      </header>

      {/* VSC / SC Banner */}
      {(status === 'VSC' || status === 'SC') && (
        <div className={`neutral-banner status-${status.toLowerCase()}`}>
          {status === 'SC'
            ? 'SAFETY CAR DEPLOYED — PIT LOSS REDUCED'
            : 'VIRTUAL SAFETY CAR ACTIVE — PIT LOSS REDUCED'}
        </div>
      )}

      {/* Main Content: Canvas + Leaderboard */}
      <div className="replay-main">
        <div className="canvas-pane">
          <TrackCanvas
            track={replay.track}
            frames={frames}
            status={status}
            myDriverNumber={myDriverNumber}
          />
          <div className="canvas-legend mono">
            <span>Space: Play/Pause</span>
            <span>← / →: ±1 Lap</span>
            <span>● Halo: {myRow?.name_acronym ?? 'MY DRIVER'}</span>
          </div>
        </div>

        <aside className="leaderboard-pane">
          <div className="leaderboard-header">
            <span>TIMING TOWER</span>
            <span className="mono">CROSSING ORDER</span>
          </div>

          {myRow && (
            <div className="pinned-driver-card">
              <div className="pinned-row">
                <span className="mono pos">P{myRow.position}</span>
                <span
                  className="team-dot"
                  style={{ backgroundColor: myRow.team_colour }}
                />
                <strong>{myRow.name_acronym}</strong>
                <span className="mono gap">{myRow.gap_text}</span>
                <span className={`tyre-badge tyre-${compoundShort(myRow.compound)}`}>
                  {compoundShort(myRow.compound)} {myRow.tyre_age ?? 0}
                </span>
              </div>
              <div className="pinned-sub mono">
                LAP {myRow.current_lap} · STOPS {myRow.stops} · LAST{' '}
                {myRow.last_lap_s ? `${myRow.last_lap_s.toFixed(2)}s` : '—'}
              </div>
            </div>
          )}

          <div className="leaderboard-scroll">
            <table className="lb-table">
              <thead>
                <tr>
                  <th>P</th>
                  <th>DRV</th>
                  <th>GAP</th>
                  <th>TYRE</th>
                  <th>LAST</th>
                  <th>ST</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.map((row) => (
                  <tr
                    key={row.driver_number}
                    className={`${row.is_my_driver ? 'my-row' : ''} ${
                      row.retired ? 'out-row' : ''
                    }`}
                  >
                    <td className="mono">{row.retired ? '—' : row.position}</td>
                    <td>
                      <span
                        className="team-bar"
                        style={{ backgroundColor: row.team_colour }}
                      />
                      <span className="drv-code">{row.name_acronym}</span>
                    </td>
                    <td className="mono">{row.gap_text}</td>
                    <td>
                      {row.retired ? (
                        <span className="mono">—</span>
                      ) : (
                        <span className={`tyre-badge tyre-${compoundShort(row.compound)}`}>
                          {compoundShort(row.compound)} {row.tyre_age ?? 0}
                        </span>
                      )}
                    </td>
                    <td className="mono">
                      {row.last_lap_s ? row.last_lap_s.toFixed(1) : '—'}
                    </td>
                    <td className="mono">{row.stops}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </aside>
      </div>

      {/* Scrubber with lap ticks and SC/VSC markers */}
      <footer className="scrubber-bar">
        <div className="scrubber-track-wrap">
          {replay.events.map((ev, i) => {
            const left = (ev.start_ms / replay.duration_ms) * 100
            const width = Math.max(0.6, ((ev.end_ms - ev.start_ms) / replay.duration_ms) * 100)
            return (
              <div
                key={i}
                className={`scrubber-event ev-${ev.type.toLowerCase()}`}
                style={{ left: `${left}%`, width: `${width}%` }}
                title={`${ev.type}: ${Math.round(ev.start_ms / 1000)}s – ${Math.round(
                  ev.end_ms / 1000
                )}s`}
              />
            )
          })}
          {lapTicks.map((t) => (
            <div
              key={t.lap}
              className="scrubber-tick"
              style={{ left: `${t.pct}%` }}
              title={`Lap ${t.lap}`}
            >
              <span>{t.lap}</span>
            </div>
          ))}
          <input
            type="range"
            min={0}
            max={replay.duration_ms}
            step={500}
            value={timeMs}
            onChange={(e) => setTimeMs(Number(e.target.value))}
            className="scrubber-input"
            aria-label="Race timeline"
          />
        </div>
      </footer>
    </div>
  )
}
