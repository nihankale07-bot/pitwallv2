import type { RaceSummary } from '../types'

interface Props {
  races: RaceSummary[]
  loading: boolean
  error: string | null
  onSelect: (raceId: string) => void
}

export function RacePicker({ races, loading, error, onSelect }: Props) {
  return (
    <div className="screen-container">
      <header className="hero-header">
        <div className="brand-row">
          <span className="brand-tag">PITWALL</span>
          <span className="brand-sub">REPLAY-FIRST STRATEGY SIMULATOR</span>
        </div>
        <h1>Select Grand Prix</h1>
        <p className="subtitle">
          12 dry-race sessions validated for replay &amp; ghost-field strategy. Wet and red-flag races are excluded.
        </p>
      </header>

      {loading && <div className="status-banner">Loading race catalog…</div>}
      {error && <div className="status-banner error">Failed to load races: {error}</div>}

      <div className="race-grid">
        {races.map((r) => {
          const ready = r.replay_ready
          return (
            <button
              key={r.id}
              type="button"
              disabled={!ready}
              onClick={() => ready && onSelect(r.id)}
              className={`race-card ${ready ? 'ready' : 'disabled'}`}
            >
              <div className="race-card-top">
                <span className="race-year">{r.year ?? '—'}</span>
                <div className="badge-row">
                  {r.sc_count > 0 && <span className="badge badge-sc">{r.sc_count} SC</span>}
                  {r.vsc_count > 0 && <span className="badge badge-vsc">{r.vsc_count} VSC</span>}
                  {r.sc_count === 0 && r.vsc_count === 0 && (
                    <span className="badge badge-green">CLEAN</span>
                  )}
                </div>
              </div>
              <div className="race-country">{r.country || r.id}</div>
              <div className="race-circuit">{r.circuit}</div>
              <div className="race-card-footer">
                <span className="mono">{r.total_laps} LAPS</span>
                {ready ? (
                  <span className="ready-pill">REPLAY READY →</span>
                ) : (
                  <span className="not-ready-pill">Replay data not built yet</span>
                )}
              </div>
            </button>
          )
        })}
      </div>
    </div>
  )
}
