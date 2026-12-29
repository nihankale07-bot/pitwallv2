import type { RaceSummary } from '../types'

interface Props {
  races: RaceSummary[]
  loading: boolean
  error: string | null
  onSelect: (raceId: string) => void
  onBackHome: () => void
}

export function RacePicker({ races, loading, error, onSelect, onBackHome }: Props) {
  const readyRaces = races.filter((r) => r.replay_ready)

  return (
    <div className="screen-container">
      <div className="top-nav">
        <button type="button" className="btn-ghost" onClick={onBackHome}>
          ← Home
        </button>
      </div>
      <header className="hero-header">
        <div className="brand-row">
          <span className="brand-tag">PITWALL</span>
          <span className="brand-sub">REPLAY-FIRST STRATEGY SIMULATOR</span>
        </div>
        <h1>Select Grand Prix</h1>
        <p className="subtitle">
          {readyRaces.length} dry-race sessions ready for replay &amp; ghost-field strategy. Wet, red-flag, and unaligned races are excluded.
        </p>
      </header>

      {loading && <div className="status-banner">Loading race catalog…</div>}
      {error && <div className="status-banner error">Failed to load races: {error}</div>}

      <div className="race-grid">
        {readyRaces.map((r) => (
          <button
            key={r.id}
            type="button"
            onClick={() => onSelect(r.id)}
            className="race-card ready"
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
              <span className="ready-pill">REPLAY READY →</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}
