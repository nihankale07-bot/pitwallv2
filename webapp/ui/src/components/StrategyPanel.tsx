import type { RecommendResult, StrategyOption } from '../types'

interface Props {
  driverAcronym: string
  decisionLap: number
  loading: boolean
  progress: number
  error: string | null
  recommend: RecommendResult | null
  selectedOptionId: string | null
  simLoading: boolean
  onSelectOption: (id: string) => void
  onRunStrategy: () => void
  onRunRealStrategy: () => void
  onClose: () => void
}

export function StrategyPanel({
  driverAcronym,
  decisionLap,
  loading,
  progress,
  error,
  recommend,
  selectedOptionId,
  simLoading,
  onSelectOption,
  onRunStrategy,
  onRunRealStrategy,
  onClose,
}: Props) {
  const allOptions: StrategyOption[] = recommend
    ? [
        ...recommend.options,
        ...(recommend.stay_out && !recommend.options.some((o) => o.id === 'stay out')
          ? [recommend.stay_out]
          : []),
      ]
    : []

  return (
    <div className="modal-backdrop">
      <div className="modal-card strategy-modal">
        <div className="modal-header">
          <div>
            <div className="brand-sub">ASK PITWALL · {driverAcronym}</div>
            <h2>Strategy from End of Lap {decisionLap}</h2>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>
            ✕ Close
          </button>
        </div>

        <p className="quiet-note">
          Model validated on unseen races at decision laps 25 and 35. Ranks 1-stop plans across 2,000 simulated futures.
        </p>

        {loading && (
          <div className="job-progress-box">
            <div className="mono">Ranking strategies… {Math.round(progress * 100)}%</div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${Math.round(progress * 100)}%` }} />
            </div>
          </div>
        )}

        {error && <div className="status-banner error">{error}</div>}

        {recommend && !loading && (
          <>
            <div className="real-call-box">
              <span className="mono muted">REAL TEAM CALL AFTER LAP {decisionLap}:</span>
              <strong>{recommend.real_team_call.label}</strong>
              <span className="mono muted">
                ({Math.round(recommend.share_with_sc * 100)}% simulated futures had SC/VSC)
              </span>
            </div>

            <div className="option-list">
              {allOptions.map((opt, idx) => {
                const selected = opt.id === selectedOptionId
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onSelectOption(opt.id)}
                    className={`option-row ${selected ? 'selected' : ''}`}
                  >
                    <div className="option-title">
                      <span className="mono opt-rank">#{idx + 1}</span>
                      <span>{opt.label}</span>
                    </div>
                    <div className="option-metrics mono">
                      <span>AVG +{opt.average.toFixed(1)}s</span>
                      <span>NO SC +{opt.no_sc.toFixed(1)}s</span>
                      <span>WITH SC +{opt.with_sc.toFixed(1)}s</span>
                      <span>BAD CASE +{opt.bad_case.toFixed(1)}s</span>
                    </div>
                  </button>
                )
              })}
            </div>

            <div className="modal-footer">
              <button type="button" className="btn-ghost" onClick={onClose}>
                Cancel
              </button>
              <button
                type="button"
                className="btn-ghost"
                disabled={simLoading}
                onClick={onRunRealStrategy}
                title="Replays the driver's actual stops after the decision lap (expected 0.0s delta)"
              >
                Run the real strategy
              </button>
              <button
                type="button"
                className="btn-primary"
                disabled={!selectedOptionId || simLoading}
                onClick={onRunStrategy}
              >
                {simLoading ? 'Simulating…' : 'Run this strategy →'}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
