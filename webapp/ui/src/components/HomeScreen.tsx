import { HomeHeroCar } from './HomeHeroCar'

interface Props {
  onEnter: () => void
}

export function HomeScreen({ onEnter }: Props) {
  return (
    <div className="home-screen">
      {/* Subtle architectural background layers */}
      <div className="home-bg-spotlight" aria-hidden="true" />
      <div className="home-bg-diagonal" aria-hidden="true" />
      <div className="home-bg-speedlines" aria-hidden="true" />
      <div className="home-ghost-word" aria-hidden="true">PITWALL</div>

      <div className="home-left">
        <div className="home-stripe" aria-hidden="true" />
        <div className="brand-sub home-subtitle">REPLAY-FIRST RACE STRATEGY SIMULATOR</div>
        <h1 className="home-title">
          <span className="home-title-text">PITWALL</span>
        </h1>
        <div className="home-title-bar" aria-hidden="true" />
        <p className="home-tagline">
          Replay a real race. Pause. Ask PITWALL what to do.
        </p>
        <div className="home-actions">
          <button type="button" className="btn-primary btn-hero" onClick={onEnter}>
            Select a Grand Prix →
          </button>
        </div>
      </div>

      <div className="home-right">
        <HomeHeroCar />
      </div>
    </div>
  )
}
