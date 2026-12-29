export interface AudioLike {
  src: string
  loop: boolean
  volume: number
  paused: boolean
  play: () => Promise<void> | void
  pause: () => void
  currentTime: number
}

export interface AudioControllerOptions {
  src?: string
  targetVolume?: number
  fadeMs?: number
  createAudio?: (src: string) => AudioLike
  checkExists?: (src: string) => Promise<boolean>
}

export class ThemeAudioController {
  private src: string
  private targetVolume: number
  private fadeMs: number
  private createAudio: (src: string) => AudioLike
  private checkExists: (src: string) => Promise<boolean>

  private audio: AudioLike | null = null
  private fadeTimer: ReturnType<typeof setInterval> | null = null
  private available = false
  private checked = false
  private enabled = true
  private hasGesture = false
  private onPickerScreen = true

  constructor(opts: AudioControllerOptions = {}) {
    this.src = opts.src ?? '/audio/theme.mp3'
    this.targetVolume = opts.targetVolume ?? 0.35
    this.fadeMs = opts.fadeMs ?? 1000
    this.createAudio =
      opts.createAudio ??
      ((s) => {
        const a = new Audio(s)
        a.loop = true
        a.volume = 0
        return a
      })
    this.checkExists =
      opts.checkExists ??
      (async (s) => {
        try {
          const res = await fetch(s, { method: 'HEAD' })
          if (!res.ok) return false
          const ct = res.headers.get('content-type') ?? ''
          return ct.includes('audio') || ct.includes('octet-stream') || ct === ''
        } catch {
          return false
        }
      })
  }

  async probe(): Promise<boolean> {
    if (this.checked) return this.available
    this.checked = true
    this.available = await this.checkExists(this.src)
    if (this.available && !this.audio) {
      this.audio = this.createAudio(this.src)
      this.audio.loop = true
      this.audio.volume = 0
    }
    return this.available
  }

  isAvailable(): boolean {
    return this.available
  }

  isEnabled(): boolean {
    return this.enabled
  }

  isPlaying(): boolean {
    return Boolean(this.audio && !this.audio.paused && this.audio.volume > 0)
  }

  registerGesture(): void {
    this.hasGesture = true
    if (this.onPickerScreen && this.enabled && this.available) {
      this.fadeIn()
    }
  }

  toggle(): boolean {
    this.hasGesture = true
    this.enabled = !this.enabled
    if (this.enabled && this.onPickerScreen && this.available) {
      this.fadeIn()
    } else {
      this.fadeOutAndStop()
    }
    return this.enabled
  }

  setScreen(screen: 'home' | 'races' | 'drivers' | 'replay'): void {
    this.onPickerScreen = screen !== 'replay'
    if (!this.onPickerScreen) {
      this.fadeOutAndStop()
    } else if (this.hasGesture && this.enabled && this.available) {
      this.fadeIn()
    }
  }

  private clearFade(): void {
    if (this.fadeTimer !== null) {
      clearInterval(this.fadeTimer)
      this.fadeTimer = null
    }
  }

  private fadeIn(): void {
    if (!this.audio) return
    this.clearFade()
    const steps = 20
    const stepMs = Math.max(10, this.fadeMs / steps)
    const startVol = this.audio.volume
    const delta = (this.targetVolume - startVol) / steps

    try {
      const p = this.audio.play()
      if (p && typeof (p as Promise<void>).catch === 'function') {
        ;(p as Promise<void>).catch(() => {
          // Ignore autoplay rejection quietly
        })
      }
    } catch {
      return
    }

    let count = 0
    this.fadeTimer = setInterval(() => {
      if (!this.audio) {
        this.clearFade()
        return
      }
      count += 1
      this.audio.volume = Math.min(this.targetVolume, startVol + delta * count)
      if (count >= steps) {
        this.audio.volume = this.targetVolume
        this.clearFade()
      }
    }, stepMs)
  }

  private fadeOutAndStop(): void {
    if (!this.audio) return
    this.clearFade()
    if (this.audio.paused && this.audio.volume === 0) return

    const steps = 20
    const stepMs = Math.max(10, this.fadeMs / steps)
    const startVol = this.audio.volume
    const delta = startVol / steps

    let count = 0
    this.fadeTimer = setInterval(() => {
      if (!this.audio) {
        this.clearFade()
        return
      }
      count += 1
      this.audio.volume = Math.max(0, startVol - delta * count)
      if (count >= steps || this.audio.volume <= 0) {
        this.audio.volume = 0
        this.audio.pause()
        this.clearFade()
      }
    }, stepMs)
  }

  dispose(): void {
    this.clearFade()
    if (this.audio) {
      this.audio.pause()
      this.audio.volume = 0
    }
  }
}
