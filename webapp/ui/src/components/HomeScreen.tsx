import { Suspense, lazy } from 'react'

const HeroCar3D = lazy(() => import('./HeroCar3D'))

interface Props {
  onEnter: () => void
}

export function HomeScreen({ onEnter }: Props) {
  return (
    <div className="home-screen">
      <div className="home-left">
        <div className="home-stripe" aria-hidden="true" />
        <div className="brand-sub">REPLAY-FIRST RACE STRATEGY SIMULATOR</div>
        <h1 className="home-title">
          PIT<span className="home-title-white">WALL</span>
        </h1>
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
        <Suspense fallback={<div className="hero-car-loading mono">Loading 3D car…</div>}>
          <HeroCar3D />
        </Suspense>
      </div>
    </div>
  )
}
