import { useEffect, useState } from 'react'
import { getRaceMeta, getRaceReplay, listRaces } from './api'
import { DriverPicker } from './components/DriverPicker'
import { RacePicker } from './components/RacePicker'
import { ReplayView } from './components/ReplayView'
import { SiteFooter } from './components/SiteFooter'
import type { RaceMeta, RaceSummary, ReplayBundle } from './types'

type Screen = 'races' | 'drivers' | 'replay'

export function App() {
  const [screen, setScreen] = useState<Screen>('races')
  const [races, setRaces] = useState<RaceSummary[]>([])
  const [racesLoading, setRacesLoading] = useState(true)
  const [racesError, setRacesError] = useState<string | null>(null)

  const [selectedRace, setSelectedRace] = useState<string | null>(null)
  const [meta, setMeta] = useState<RaceMeta | null>(null)
  const [metaLoading, setMetaLoading] = useState(false)
  const [metaError, setMetaError] = useState<string | null>(null)

  const [selectedDriver, setSelectedDriver] = useState<number | null>(null)
  const [replay, setReplay] = useState<ReplayBundle | null>(null)
  const [replayLoading, setReplayLoading] = useState(false)
  const [replayError, setReplayError] = useState<string | null>(null)

  useEffect(() => {
    listRaces()
      .then(setRaces)
      .catch((e: Error) => setRacesError(e.message))
      .finally(() => setRacesLoading(false))
  }, [])

  const handleSelectRace = (raceId: string) => {
    setSelectedRace(raceId)
    setSelectedDriver(null)
    setMeta(null)
    setReplay(null)
    setMetaError(null)
    setMetaLoading(true)
    setScreen('drivers')
    getRaceMeta(raceId)
      .then((m) => {
        setMeta(m)
        const ver = m.drivers.find((d) => d.name_acronym === 'VER')
        setSelectedDriver(ver ? ver.driver_number : m.drivers[0]?.driver_number ?? null)
      })
      .catch((e: Error) => setMetaError(e.message))
      .finally(() => setMetaLoading(false))
  }

  const handleStartReplay = () => {
    if (!selectedRace || selectedDriver === null) return
    if (replay && replay.race === selectedRace) {
      setScreen('replay')
      return
    }
    setReplayError(null)
    setReplayLoading(true)
    getRaceReplay(selectedRace)
      .then((bundle) => {
        setReplay(bundle)
        setScreen('replay')
      })
      .catch((e: Error) => setReplayError(e.message))
      .finally(() => setReplayLoading(false))
  }

  if (screen === 'races') {
    return (
      <div className="app-shell">
        <div className="f1-top-stripe" />
        <main className="app-main">
          <RacePicker
            races={races}
            loading={racesLoading}
            error={racesError}
            onSelect={handleSelectRace}
          />
        </main>
        <SiteFooter />
      </div>
    )
  }

  if (screen === 'drivers') {
    return (
      <div className="app-shell">
        <div className="f1-top-stripe" />
        <main className="app-main">
          {replayLoading && (
            <div className="loading-overlay">Loading race telemetry (~1.5 MB)…</div>
          )}
          {replayError && (
            <div className="status-banner error">Failed to load replay: {replayError}</div>
          )}
          <DriverPicker
            meta={meta}
            loading={metaLoading}
            error={metaError}
            selectedDriver={selectedDriver}
            onSelectDriver={setSelectedDriver}
            onStartReplay={handleStartReplay}
            onBack={() => setScreen('races')}
          />
        </main>
        <SiteFooter />
      </div>
    )
  }

  if (screen === 'replay' && replay && meta && selectedDriver !== null) {
    return (
      <ReplayView
        replay={replay}
        meta={meta}
        myDriverNumber={selectedDriver}
        onBack={() => setScreen('drivers')}
        onNewRace={() => setScreen('races')}
      />
    )
  }

  return null
}

export default App
