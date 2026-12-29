import type { RaceMeta, ReplayBundle } from '../types'

interface Props {
  replay: ReplayBundle
  meta: RaceMeta
  myDriverNumber: number
  onReplayFinish: () => void
  onNewRace: () => void
  onClose: () => void
}

function formatGap(gapS: number | null, laps: number, winnerLaps: number): string {
  if (gapS === 0) return 'WINNER'
  if (gapS !== null) return `+${gapS.toFixed(1)}s`
  const diff = winnerLaps - laps
  return diff > 0 ? `+${diff}L` : 'OUT'
}

export function RaceResultOverlay({
  replay,
  meta,
  myDriverNumber,
  onReplayFinish,
  onNewRace,
  onClose,
}: Props) {
  const winnerLaps = replay.result[0]?.laps_completed ?? replay.total_laps
  const driverByNum = new Map(meta.drivers.map((d) => [d.driver_number, d]))

  return (
    <div className="modal-backdrop">
      <div className="modal-card result-modal">
        <div className="modal-header">
          <div>
            <div className="brand-sub">FINAL CLASSIFICATION · {replay.race.toUpperCase()}</div>
            <h2>Chequered Flag — {replay.result[0]?.name_acronym ?? '—'} Wins</h2>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>
            ✕ Close
          </button>
        </div>

        <table className="lb-table" style={{ marginTop: '0.85rem' }}>
          <thead>
            <tr>
              <th>P</th>
              <th>DRV</th>
              <th>TEAM</th>
              <th>LAPS</th>
              <th>GAP</th>
            </tr>
          </thead>
          <tbody>
            {replay.result.slice(0, 12).map((row) => {
              const dm = driverByNum.get(row.driver_number)
              return (
                <tr
                  key={row.driver_number}
                  className={`${row.driver_number === myDriverNumber ? 'my-row' : ''} ${
                    row.position === 1 ? 'winner-row' : ''
                  }`}
                >
                  <td className="mono">{row.position}</td>
                  <td>
                    <span
                      className="team-bar"
                      style={{ backgroundColor: dm?.team_colour ?? '#E10600' }}
                    />
                    <span className="drv-code">{row.name_acronym}</span>
                  </td>
                  <td className="muted">{dm?.team_name ?? '—'}</td>
                  <td className="mono">{row.laps_completed}</td>
                  <td className="mono">{formatGap(row.gap_s, row.laps_completed, winnerLaps)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>

        <div className="modal-footer">
          <button type="button" className="btn-ghost" onClick={onNewRace}>
            New race
          </button>
          <button type="button" className="btn-primary" onClick={onReplayFinish}>
            Replay finish
          </button>
        </div>
      </div>
    </div>
  )
}
