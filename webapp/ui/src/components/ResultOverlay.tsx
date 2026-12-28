import type { SimulateResult } from '../types'

interface Props {
  sim: SimulateResult
  onTryAnother: () => void
  onNewRace: () => void
  onClose: () => void
}

function formatFinishGap(gapS: number | null, laps: number, winnerLaps: number): string {
  if (gapS === 0) return 'WINNER'
  if (gapS !== null) return `+${gapS.toFixed(1)}s`
  const diff = winnerLaps - laps
  return diff > 0 ? `+${diff}L` : 'OUT'
}

export function ResultOverlay({ sim, onTryAnother, onNewRace, onClose }: Props) {
  const projWinLaps = sim.projected_classification[0]?.laps_completed ?? sim.last_lap
  const realWinLaps = sim.real_classification[0]?.laps_completed ?? sim.last_lap
  const placeSign = sim.place_delta > 0 ? `+${sim.place_delta}` : `${sim.place_delta}`

  return (
    <div className="modal-backdrop">
      <div className="modal-card result-modal">
        <div className="modal-header">
          <div>
            <div
              className="brand-sub"
              title="Projection = real_finish + (sim_chosen - sim_real); lap durations are scaled to match"
            >
              PROJECTION (MODEL ESTIMATE) · {sim.race.toUpperCase()}
            </div>
            <h2>
              {sim.driver}: Projected P{sim.projected_position} vs Real P{sim.real_position}
            </h2>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>
            ✕ Close
          </button>
        </div>

        <div className="delta-strip">
          <div className="delta-box">
            <span className="mono muted">PROJECTED FINISH</span>
            <strong>P{sim.projected_position}</strong>
          </div>
          <div className="delta-box">
            <span className="mono muted">PLACE DELTA</span>
            <strong>{placeSign}</strong>
          </div>
          <div
            className="delta-box"
            title="Projection = real_finish + (sim_chosen - sim_real); lap durations are scaled to match"
          >
            <span className="mono muted">TIME DELTA VS REAL</span>
            <strong>{sim.time_delta_s >= 0 ? `+${sim.time_delta_s.toFixed(1)}s` : `${sim.time_delta_s.toFixed(1)}s`}</strong>
            <span className="muted" style={{ fontSize: '0.68rem' }}>
              estimated by the model relative to what the team actually did
            </span>
          </div>
          <div className="delta-box">
            <span className="mono muted">PROJECTED WINNER</span>
            <strong>{sim.winner ?? '—'}</strong>
          </div>
        </div>

        <div className="class-grid">
          <div className="class-col">
            <h3>Projected Classification</h3>
            <table className="lb-table">
              <thead>
                <tr>
                  <th>P</th>
                  <th>DRV</th>
                  <th>GAP</th>
                </tr>
              </thead>
              <tbody>
                {sim.projected_classification.slice(0, 12).map((row) => (
                  <tr
                    key={row.driver_number}
                    className={`${row.is_my_driver ? 'my-row' : ''} ${row.position === 1 ? 'winner-row' : ''}`}
                  >
                    <td className="mono">{row.position}</td>
                    <td className="drv-code">{row.name_acronym}</td>
                    <td className="mono">{formatFinishGap(row.gap_s, row.laps_completed, projWinLaps)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="class-col">
            <h3>Real Classification</h3>
            <table className="lb-table">
              <thead>
                <tr>
                  <th>P</th>
                  <th>DRV</th>
                  <th>GAP</th>
                </tr>
              </thead>
              <tbody>
                {sim.real_classification.slice(0, 12).map((row) => (
                  <tr
                    key={row.driver_number}
                    className={`${row.driver_number === sim.driver_number ? 'my-row' : ''} ${row.position === 1 ? 'winner-row' : ''}`}
                  >
                    <td className="mono">{row.position}</td>
                    <td className="drv-code">{row.name_acronym}</td>
                    <td className="mono">{formatFinishGap(row.gap_s, row.laps_completed, realWinLaps)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <p className="honesty-disclaimer">
          Rivals replay as in reality and don&apos;t react; traffic and overtaking are not modelled (my driver may appear to pass through slower cars); the replay uses the real safety car and VSC timings; validated on unseen races at decision laps 25 and 35. This is a model projection, not a prediction.
        </p>

        <div className="modal-footer">
          <button type="button" className="btn-ghost" onClick={onNewRace}>
            New race
          </button>
          <button type="button" className="btn-primary" onClick={onTryAnother}>
            Try another strategy (rewind to lap {sim.decision_lap})
          </button>
        </div>
      </div>
    </div>
  )
}
