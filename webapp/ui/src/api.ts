import type { RaceMeta, RaceSummary, ReplayBundle } from './types'

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) {
    const body = await res.text()
    throw new Error(body || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export async function listRaces(): Promise<RaceSummary[]> {
  const data = await fetchJson<{ races: RaceSummary[] }>('/api/races')
  return data.races
}

export function getRaceMeta(raceId: string): Promise<RaceMeta> {
  return fetchJson<RaceMeta>(`/api/races/${encodeURIComponent(raceId)}/meta`)
}

export function getRaceReplay(raceId: string): Promise<ReplayBundle> {
  return fetchJson<ReplayBundle>(`/api/races/${encodeURIComponent(raceId)}/replay`)
}
