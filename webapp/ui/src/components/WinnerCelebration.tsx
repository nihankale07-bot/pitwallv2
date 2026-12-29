import { useEffect } from 'react'
import type { WinnerInfo } from '../winnerTrigger'

interface Props {
  winner: WinnerInfo
  onDone: () => void
}

const CELEBRATION_MS = 6500

const CONFETTI = Array.from({ length: 24 }, (_, i) => ({
  id: i,
  left: `${(i * 4.3) % 100}%`,
  delay: `${(i % 8) * 0.14}s`,
  duration: `${2.2 + (i % 5) * 0.35}s`,
  isRed: i % 2 === 0,
}))

export function WinnerCelebration({ winner, onDone }: Props) {
  useEffect(() => {
    const timer = window.setTimeout(onDone, CELEBRATION_MS)
    const onKey = (e: KeyboardEvent) => {
      if (e.code === 'Escape' || e.code === 'Space') {
        e.preventDefault()
        onDone()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('keydown', onKey)
    }
  }, [onDone])

  return (
    <div className="celebration-overlay" role="dialog" aria-label="Race finish celebration">
      <div className="chequered-wipe" aria-hidden="true" />

      <div className="confetti-layer" aria-hidden="true">
        {CONFETTI.map((c) => (
          <span
            key={c.id}
            className={`confetti-streak ${c.isRed ? 'red' : 'white'}`}
            style={{
              left: c.left,
              animationDelay: c.delay,
              animationDuration: c.duration,
            }}
          />
        ))}
      </div>

      <div className="celebration-content">
        <div className="celebration-badges">
          {winner.isProjected ? (
            <span className="cel-badge cel-projected">
              PROJECTED WINNER · PROJECTION (MODEL ESTIMATE)
            </span>
          ) : (
            <span className="cel-badge cel-flag">CHEQUERED FLAG</span>
          )}
          {winner.isMyDriver && <span className="cel-badge cel-yours">YOUR DRIVER</span>}
        </div>

        <div
          className="winner-banner"
          style={{ '--winner-color': winner.winnerColour } as React.CSSProperties}
        >
          <div className="winner-p1">P1</div>
          <div className="winner-info">
            <div className="winner-name">
              {winner.winnerName}{' '}
              <span className="mono winner-num">#{winner.winnerDriverNumber}</span>
            </div>
            <div className="winner-meta mono">
              <span>{winner.winnerTeam}</span>
              <span>·</span>
              <span>{winner.winnerGapToP2}</span>
            </div>
          </div>
        </div>

        <div className="podium-row">
          {winner.podium.map((p, idx) => (
            <div
              key={p.driver_number}
              className={`podium-card podium-p${p.position} ${p.is_my_driver ? 'is-mine' : ''}`}
              style={{
                '--team-color': p.team_colour,
                animationDelay: `${0.9 + idx * 0.25}s`,
              } as React.CSSProperties}
            >
              <div className="podium-stripe" />
              <div className="podium-pos mono">P{p.position}</div>
              <div className="podium-acr">{p.name_acronym}</div>
              <div className="podium-team">{p.team_name}</div>
              <div className="podium-gap mono">{p.gap_text}</div>
            </div>
          ))}
        </div>

        <button type="button" className="btn-skip" onClick={onDone}>
          Skip (Esc / Space)
        </button>
      </div>
    </div>
  )
}
