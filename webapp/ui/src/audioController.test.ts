import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeAudioController, type AudioLike } from './audioController'

function makeMockAudio(): AudioLike {
  return {
    src: '/audio/theme.mp3',
    loop: false,
    volume: 0,
    paused: true,
    currentTime: 0,
    play() {
      this.paused = false
    },
    pause() {
      this.paused = true
    },
  }
}

describe('ThemeAudioController', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('does not start before user gesture, then fades in on gesture', async () => {
    const mock = makeMockAudio()
    const ctrl = new ThemeAudioController({
      fadeMs: 1000,
      targetVolume: 0.35,
      createAudio: () => mock,
      checkExists: async () => true,
    })

    await ctrl.probe()
    expect(ctrl.isAvailable()).toBe(true)
    expect(mock.paused).toBe(true)

    ctrl.registerGesture()
    expect(mock.paused).toBe(false)
    vi.advanceTimersByTime(1050)
    expect(mock.volume).toBeCloseTo(0.35, 3)
  })

  it('fades out and stops on replay start, and resumes on pickers when enabled', async () => {
    const mock = makeMockAudio()
    const ctrl = new ThemeAudioController({
      fadeMs: 1000,
      targetVolume: 0.35,
      createAudio: () => mock,
      checkExists: async () => true,
    })

    await ctrl.probe()
    ctrl.registerGesture()
    vi.advanceTimersByTime(1050)
    expect(mock.volume).toBeCloseTo(0.35, 3)

    ctrl.setScreen('replay')
    vi.advanceTimersByTime(1050)
    expect(mock.paused).toBe(true)
    expect(mock.volume).toBe(0)

    ctrl.setScreen('races')
    vi.advanceTimersByTime(1050)
    expect(mock.paused).toBe(false)
    expect(mock.volume).toBeCloseTo(0.35, 3)
  })

  it('respects muted choice across screens', async () => {
    const mock = makeMockAudio()
    const ctrl = new ThemeAudioController({
      fadeMs: 1000,
      createAudio: () => mock,
      checkExists: async () => true,
    })

    await ctrl.probe()
    ctrl.registerGesture()
    vi.advanceTimersByTime(1050)
    expect(ctrl.toggle()).toBe(false)
    vi.advanceTimersByTime(1050)
    expect(mock.paused).toBe(true)

    ctrl.setScreen('drivers')
    vi.advanceTimersByTime(1050)
    expect(mock.paused).toBe(true)
  })

  it('handles missing audio file quietly', async () => {
    const ctrl = new ThemeAudioController({
      checkExists: async () => false,
    })
    const ok = await ctrl.probe()
    expect(ok).toBe(false)
    expect(ctrl.isAvailable()).toBe(false)
    ctrl.registerGesture()
    expect(ctrl.isPlaying()).toBe(false)
  })
})
