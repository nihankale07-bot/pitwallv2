import type { JobStatus, RaceMeta, RaceSummary, ReplayBundle, SimulateResult } from './types'

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) {
    const body = await res.text()
    try {
      const parsed = JSON.parse(body) as { detail?: string }
      throw new Error(parsed.detail || body || `HTTP ${res.status}`)
    } catch {
      throw new Error(body || `HTTP ${res.status}`)
    }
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

export function startRecommend(
  race: string,
  driver: number,
  lap: number
): Promise<{ job_id: string }> {
  return fetchJson<{ job_id: string }>('/api/strategy/recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ race, driver, lap }),
  })
}

export function getJob(jobId: string): Promise<JobStatus> {
  return fetchJson<JobStatus>(`/api/jobs/${encodeURIComponent(jobId)}`)
}

export function simulateStrategy(
  race: string,
  driver: number,
  lap: number,
  option: string
): Promise<SimulateResult> {
  return fetchJson<SimulateResult>('/api/strategy/simulate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ race, driver, lap, option }),
  })
}
