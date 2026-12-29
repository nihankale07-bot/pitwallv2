import { useEffect, useMemo, useRef, useState } from 'react'
import { getJob, simulateStrategy, startRecommend } from '../api'
import {
  computeCarFrames,
  computeLeaderboard,
  getLapStartTimes,
  getLeaderLap,
  getPauseDecisionLap,
  getTrackStatusAtTime,
  interpolateDriverPos,
} from '../replayClock'
import { buildStrategyOverride } from '../strategyAnim'
import type { RaceMeta, RecommendResult, ReplayBundle, SimulateResult } from '../types'
import {
  getWinnerInfo,
  shouldResetCelebrationTrigger,
  shouldTriggerWinnerCelebration,
} from '../winnerTrigger'
import { RaceResultOverlay } from './RaceResultOverlay'
import { ResultOverlay } from './ResultOverlay'
import { SiteFooter } from './SiteFooter'
import { StrategyPanel } from './StrategyPanel'
import { TrackCanvas } from './TrackCanvas'
import { WinnerCelebration } from './WinnerCelebration'

interface Props {
  replay: ReplayBundle
  meta: RaceMeta
  myDriverNumber: number
  onBack: () => void
  onNewRace: () => void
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

export function ReplayView({ replay, meta, myDriverNumber, onBack, onNewRace }: Props) {
  const [timeMs, setTimeMs] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(1)
  const [perfAvgMs, setPerfAvgMs] = useState<number | null>(null)

  // Strategy state
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [recLoading, setRecLoading] = useState(false)
  const [recProgress, setRecProgress] = useState(0)
  const [recError, setRecError] = useState<string | null>(null)
  const [recommend, setRecommend] = useState<RecommendResult | null>(null)
  const [selectedOptionId, setSelectedOptionId] = useState<string | null>(null)
  const [simLoading, setSimLoading] = useState(false)
  const [activeSim, setActiveSim] = useState<SimulateResult | null>(null)
  const [showRealGhost, setShowRealGhost] = useState(true)
  const [showResultOverlay, setShowResultOverlay] = useState(false)
  const [celebrating, setCelebrating] = useState(false)

  const winnerInfo = useMemo(
    () => getWinnerInfo(replay, meta, myDriverNumber, activeSim),
    [replay, meta, myDriverNumber, activeSim]
  )

  const playingRef = useRef(playing)
  const speedRef = useRef(speed)
  const timeRef = useRef(timeMs)
  const activeSimRef = useRef(activeSim)
  const winnerInfoRef = useRef(winnerInfo)
  const celebrationFiredRef = useRef(false)
  playingRef.current = playing
  speedRef.current = speed
  timeRef.current = timeMs
  activeSimRef.current = activeSim
  winnerInfoRef.current = winnerInfo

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
        const prev = timeRef.current
        const next = Math.min(
          replay.duration_ms,
          prev + Math.min(dt, 100) * speedRef.current
        )
        timeRef.current = next
        setTimeMs(next)

        const wi = winnerInfoRef.current
        if (wi) {
          if (
            shouldTriggerWinnerCelebration({
              prevTimeMs: prev,
              nextTimeMs: next,
              winnerFinishMs: wi.winnerFinishMs,
              playing: true,
              alreadyTriggered: celebrationFiredRef.current,
            })
          ) {
            celebrationFiredRef.current = true
            setCelebrating(true)
          }
        }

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
      if (celebrating) return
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

  const myDriverMeta = useMemo(
    () => meta.drivers.find((d) => d.driver_number === myDriverNumber),
    [meta.drivers, myDriverNumber]
  )
  const myDriverReplay = useMemo(
    () => replay.drivers.find((d) => d.driver_number === myDriverNumber),
    [replay.drivers, myDriverNumber]
  )

  const strategyAnim = useMemo(
    () => (activeSim ? buildStrategyOverride(replay, activeSim) : null),
    [replay, activeSim]
  )

  const status = getTrackStatusAtTime(replay.events, timeMs)
  const leaderLap = getLeaderLap(replay, timeMs)
  const pauseLap = getPauseDecisionLap(replay, myDriverNumber, timeMs)
  const minDecisionLap = 15
  const maxDecisionLap = Math.max(15, (myDriverMeta?.laps_completed ?? replay.total_laps) - 5)
  const lapInWindow = pauseLap >= minDecisionLap && pauseLap <= maxDecisionLap

  const frames = useMemo(
    () => computeCarFrames(replay, meta, myDriverNumber, timeMs, strategyAnim?.override),
    [replay, meta, myDriverNumber, timeMs, strategyAnim]
  )
  const leaderboard = useMemo(
    () => computeLeaderboard(replay, meta, myDriverNumber, timeMs, strategyAnim?.override),
    [replay, meta, myDriverNumber, timeMs, strategyAnim]
  )
  const myRow = leaderboard.find((r) => r.is_my_driver)

  const realGhostPos = useMemo(() => {
    if (!activeSim || !strategyAnim || !showRealGhost || !myDriverReplay) return null
    if (timeMs < strategyAnim.decisionEndMs) return null
    return interpolateDriverPos(myDriverReplay, timeMs, replay.sample_hz)
  }, [activeSim, strategyAnim, showRealGhost, myDriverReplay, timeMs, replay.sample_hz])

  const handleAskPitwall = async () => {
    setPlaying(false)
    setDrawerOpen(true)
    setRecError(null)
    setRecLoading(true)
    setRecProgress(0.05)
    setRecommend(null)
    setSelectedOptionId(null)

    try {
      const { job_id } = await startRecommend(replay.race, myDriverNumber, pauseLap)
      for (let i = 0; i < 240; i++) {
        const job = await getJob(job_id)
        setRecProgress(job.progress)
        if (job.status === 'done' && job.result) {
          setRecommend(job.result)
          setSelectedOptionId(job.result.options[0]?.id ?? null)
          setRecLoading(false)
          return
        }
        if (job.status === 'error') {
          setRecError(job.error || 'Strategy not available for this driver at this lap.')
          setRecLoading(false)
          return
        }
        await new Promise((r) => setTimeout(r, 300))
      }
      setRecError('Strategy ranking timed out.')
    } catch (e) {
      setRecError(e instanceof Error ? e.message : 'Strategy not available for this driver at this lap.')
    } finally {
      setRecLoading(false)
    }
  }

  const handleRunStrategy = async (optionOverride?: string) => {
    const opt = optionOverride ?? selectedOptionId
    if (!opt) return
    setSimLoading(true)
    setRecError(null)
    try {
      const sim = await simulateStrategy(replay.race, myDriverNumber, pauseLap, opt)
      const built = buildStrategyOverride(replay, sim)
      setActiveSim(sim)
      setDrawerOpen(false)
      setShowResultOverlay(false)
      setCelebrating(false)
      celebrationFiredRef.current = false
      setTimeMs(built.decisionEndMs)
      setPlaying(true)
    } catch (e) {
      setRecError(e instanceof Error ? e.message : 'Strategy not available for this driver at this lap.')
    } finally {
      setSimLoading(false)
    }
  }

  const handleTryAnother = () => {
    if (!activeSim || !strategyAnim) return
    setShowResultOverlay(false)
    setCelebrating(false)
    celebrationFiredRef.current = false
    setPlaying(false)
    setTimeMs(strategyAnim.decisionEndMs)
    setDrawerOpen(true)
  }

  const handleCelebrationDone = () => {
    setCelebrating(false)
    setPlaying(false)
    setShowResultOverlay(true)
  }

  const handleReplayFinish = () => {
    setShowResultOverlay(false)
    setCelebrating(false)
    celebrationFiredRef.current = false
    const wi = winnerInfoRef.current
    const startMs = wi ? Math.max(0, wi.winnerFinishMs - 10000) : Math.max(0, replay.duration_ms - 10000)
    setTimeMs(startMs)
    setPlaying(true)
  }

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
      <div className="f1-top-stripe" />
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

          {!playing && myDriverMeta?.strategy_available && (
            <>
              <span className="pause-note mono" title="Decision lap on pause">
                DECISION LAP {pauseLap}
              </span>
              <button
                type="button"
                className="btn-ask"
                disabled={!lapInWindow}
                onClick={handleAskPitwall}
                title={
                  lapInWindow
                    ? `Ask PITWALL from end of lap ${pauseLap}`
                    : `Decision lap must be between ${minDecisionLap} and ${maxDecisionLap}`
                }
              >
                Ask PITWALL
              </button>
            </>
          )}
          {!playing && myDriverMeta && !myDriverMeta.strategy_available && (
            <span className="pause-note muted-note">
              Strategy unavailable (not enough clean laps for {myDriverMeta.name_acronym})
            </span>
          )}

          {activeSim && (
            <>
              <label className="ghost-toggle mono">
                <input
                  type="checkbox"
                  checked={showRealGhost}
                  onChange={(e) => setShowRealGhost(e.target.checked)}
                />
                Real ghost
              </label>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => setShowResultOverlay(true)}
              >
                Result
              </button>
            </>
          )}

          {perfAvgMs !== null && (
            <span className="perf-chip mono" title="Measured frame interval">
              {perfAvgMs.toFixed(1)}ms ({Math.round(1000 / Math.max(1, perfAvgMs))}fps)
            </span>
          )}
        </div>
      </header>

      {/* Strategy Active Banner */}
      {activeSim && (
        <div
          className="strategy-banner"
          title="Projection = real_finish + (sim_chosen - sim_real); lap durations are scaled so total matches projected finish"
        >
          <span>
            Strategy starts from the end of lap {activeSim.decision_lap} ·{' '}
            <strong>{activeSim.option}</strong>
            {activeSim.used_early_sc ? ' (pitted earlier under real SC/VSC)' : ''} ·{' '}
            Projection (model estimate): {activeSim.time_delta_s >= 0 ? `+${activeSim.time_delta_s.toFixed(1)}s` : `${activeSim.time_delta_s.toFixed(1)}s`}
          </span>
          <button
            type="button"
            className="btn-link mono"
            onClick={() => setActiveSim(null)}
          >
            Exit strategy
          </button>
        </div>
      )}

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
            realGhostPos={realGhostPos}
            celebratingWinnerDriverNumber={celebrating && winnerInfo ? winnerInfo.winnerDriverNumber : null}
          />
          <div className="canvas-legend mono">
            <span>Space: Play/Pause</span>
            <span>← / →: ±1 Lap</span>
            <span>● Halo: {myRow?.name_acronym ?? 'MY DRIVER'}</span>
            {!playing && !lapInWindow && myDriverMeta?.strategy_available && (
              <span>Strategy window: laps {minDecisionLap}–{maxDecisionLap}</span>
            )}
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
            onChange={(e) => {
              const nextMs = Number(e.target.value)
              setTimeMs(nextMs)
              if (winnerInfo && shouldResetCelebrationTrigger(nextMs, winnerInfo.winnerFinishMs)) {
                celebrationFiredRef.current = false
                setCelebrating(false)
              }
            }}
            className="scrubber-input"
            aria-label="Race timeline"
          />
        </div>
      </footer>

      <SiteFooter />

      {celebrating && winnerInfo && (
        <WinnerCelebration winner={winnerInfo} onDone={handleCelebrationDone} />
      )}

      {drawerOpen && (
        <StrategyPanel
          driverAcronym={myDriverMeta?.name_acronym ?? 'DRV'}
          decisionLap={pauseLap}
          loading={recLoading}
          progress={recProgress}
          error={recError}
          recommend={recommend}
          selectedOptionId={selectedOptionId}
          simLoading={simLoading}
          onSelectOption={setSelectedOptionId}
          onRunStrategy={() => handleRunStrategy()}
          onRunRealStrategy={() => handleRunStrategy('__REAL__')}
          onClose={() => setDrawerOpen(false)}
        />
      )}

      {showResultOverlay && activeSim && (
        <ResultOverlay
          sim={activeSim}
          onTryAnother={handleTryAnother}
          onNewRace={onNewRace}
          onClose={() => setShowResultOverlay(false)}
        />
      )}

      {showResultOverlay && !activeSim && (
        <RaceResultOverlay
          replay={replay}
          meta={meta}
          myDriverNumber={myDriverNumber}
          onReplayFinish={handleReplayFinish}
          onNewRace={onNewRace}
          onClose={() => setShowResultOverlay(false)}
        />
      )}
    </div>
  )
}
