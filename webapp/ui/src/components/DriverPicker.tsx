import type { DriverMeta, RaceMeta } from '../types'

interface Props {
  meta: RaceMeta | null
  loading: boolean
  error: string | null
  selectedDriver: number | null
  onSelectDriver: (drv: number) => void
  onStartReplay: () => void
  onBack: () => void
}

export function DriverPicker({
  meta,
  loading,
  error,
  selectedDriver,
  onSelectDriver,
  onStartReplay,
  onBack,
}: Props) {
  const chosen: DriverMeta | undefined = meta?.drivers.find(
    (d) => d.driver_number === selectedDriver
  )

  return (
    <div className="screen-container">
      <div className="top-nav">
        <button type="button" className="btn-ghost" onClick={onBack}>
          ← Races
        </button>
        {meta && (
          <div className="nav-meta mono">
            {meta.race.toUpperCase()} · {meta.total_laps} LAPS
          </div>
        )}
      </div>

      <header className="hero-header compact">
        <h1>Choose Your Driver</h1>
        <p className="subtitle">
          Every rival replays real telemetry. Your driver is highlighted with a halo and trail.
        </p>
      </header>

      {loading && <div className="status-banner">Loading race metadata…</div>}
      {error && <div className="status-banner error">Failed to load metadata: {error}</div>}

      {meta && (
        <>
          <div className="driver-grid">
            {meta.drivers.map((d) => {
              const isSelected = d.driver_number === selectedDriver
              return (
                <button
                  key={d.driver_number}
                  type="button"
                  onClick={() => onSelectDriver(d.driver_number)}
                  className={`driver-card ${isSelected ? 'selected' : ''}`}
                  style={{ '--team-color': d.team_colour } as React.CSSProperties}
                >
                  <div className="driver-card-stripe" />
                  <div className="driver-card-head">
                    <span className="driver-acr">{d.name_acronym}</span>
                    <span className="driver-num mono">#{d.driver_number}</span>
                  </div>
                  <div className="driver-name">{d.full_name}</div>
                  <div className="driver-team">{d.team_name}</div>
                  <div className="driver-pos-row mono">
                    <span>START P{d.start_position ?? '—'}</span>
                    <span>
                      {d.finished
                        ? `FINISH P${d.finish_position ?? '—'}`
                        : `DNF L${d.retired_lap ?? '?'}`}
                    </span>
                  </div>
                  {!d.strategy_available && (
                    <div className="driver-note">Replay only (insufficient clean laps)</div>
                  )}
                </button>
              )
            })}
          </div>

          <div className="action-bar">
            <div className="action-summary">
              {chosen ? (
                <>
                  Selected: <strong>{chosen.name_acronym}</strong> ({chosen.team_name})
                </>
              ) : (
                'Select a driver to continue'
              )}
            </div>
            <button
              type="button"
              className="btn-primary"
              disabled={!chosen}
              onClick={onStartReplay}
            >
              Start Replay →
            </button>
          </div>
        </>
      )}
    </div>
  )
}
