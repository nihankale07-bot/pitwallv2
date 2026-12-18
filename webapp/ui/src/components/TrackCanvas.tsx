import { useEffect, useRef } from 'react'
import type { CarFrame } from '../replayClock'
import type { TrackData, TrackStatus } from '../types'

interface Props {
  track: TrackData
  frames: CarFrame[]
  status: TrackStatus
  myDriverNumber: number
  realGhostPos?: { x: number; y: number } | null
}

interface Transform {
  scale: number
  offsetX: number
  offsetY: number
  minX: number
  maxY: number
}

function computeTransform(bounds: TrackData['bounds'], w: number, h: number): Transform {
  const pad = 36
  const dx = Math.max(1, bounds.max_x - bounds.min_x)
  const dy = Math.max(1, bounds.max_y - bounds.min_y)
  const scale = Math.min((w - pad * 2) / dx, (h - pad * 2) / dy)
  const drawnW = dx * scale
  const drawnH = dy * scale
  const offsetX = (w - drawnW) / 2
  const offsetY = (h - drawnH) / 2
  return { scale, offsetX, offsetY, minX: bounds.min_x, maxY: bounds.max_y }
}

function toCanvas(x: number, y: number, tf: Transform): [number, number] {
  return [tf.offsetX + (x - tf.minX) * tf.scale, tf.offsetY + (tf.maxY - y) * tf.scale]
}

export function TrackCanvas({ track, frames, status, realGhostPos }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const offscreenRef = useRef<HTMLCanvasElement | null>(null)
  const transformRef = useRef<Transform | null>(null)
  const trailRef = useRef<[number, number][]>([])
  const sizeRef = useRef<{ w: number; h: number }>({ w: 0, h: 0 })

  // Rebuild static track layer on resize or track change
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const rebuildStatic = () => {
      const rect = canvas.getBoundingClientRect()
      const w = Math.max(300, Math.floor(rect.width))
      const h = Math.max(240, Math.floor(rect.height))
      const dpr = window.devicePixelRatio || 1

      canvas.width = Math.floor(w * dpr)
      canvas.height = Math.floor(h * dpr)
      sizeRef.current = { w, h }

      const off = document.createElement('canvas')
      off.width = canvas.width
      off.height = canvas.height
      const ctx = off.getContext('2d')!
      ctx.scale(dpr, dpr)

      const tf = computeTransform(track.bounds, w, h)
      transformRef.current = tf

      // Track casing
      if (track.polyline.length > 1) {
        ctx.beginPath()
        track.polyline.forEach(([x, y], i) => {
          const [cx, cy] = toCanvas(x, y, tf)
          if (i === 0) ctx.moveTo(cx, cy)
          else ctx.lineTo(cx, cy)
        })
        ctx.closePath()
        ctx.strokeStyle = '#242c3a'
        ctx.lineWidth = 14
        ctx.lineJoin = 'round'
        ctx.lineCap = 'round'
        ctx.stroke()

        // Track surface
        ctx.strokeStyle = '#3a4659'
        ctx.lineWidth = 6
        ctx.stroke()
      }

      // Pit lane
      if (track.pit_lane.length > 1) {
        ctx.beginPath()
        track.pit_lane.forEach(([x, y], i) => {
          const [cx, cy] = toCanvas(x, y, tf)
          if (i === 0) ctx.moveTo(cx, cy)
          else ctx.lineTo(cx, cy)
        })
        ctx.strokeStyle = '#64748b'
        ctx.lineWidth = 2.5
        ctx.setLineDash([5, 4])
        ctx.stroke()
        ctx.setLineDash([])
      }

      // Start / Finish line
      const [sfx, sfy] = toCanvas(track.start_finish[0], track.start_finish[1], tf)
      ctx.fillStyle = '#ffffff'
      ctx.beginPath()
      ctx.arc(sfx, sfy, 5, 0, Math.PI * 2)
      ctx.fill()
      ctx.strokeStyle = '#0a0d12'
      ctx.lineWidth = 2
      ctx.stroke()

      offscreenRef.current = off
    }

    rebuildStatic()
    const obs = new ResizeObserver(rebuildStatic)
    obs.observe(canvas)
    return () => obs.disconnect()
  }, [track])

  // Draw dynamic frame
  useEffect(() => {
    const canvas = canvasRef.current
    const off = offscreenRef.current
    const tf = transformRef.current
    if (!canvas || !off || !tf) return

    const ctx = canvas.getContext('2d')!
    const dpr = window.devicePixelRatio || 1
    const { w, h } = sizeRef.current

    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(off, 0, 0)

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

    // VSC / SC track tint
    if (status === 'VSC' || status === 'SC') {
      ctx.fillStyle = status === 'SC' ? 'rgba(245, 158, 11, 0.12)' : 'rgba(234, 179, 8, 0.09)'
      ctx.fillRect(0, 0, w, h)
      ctx.strokeStyle = status === 'SC' ? '#f59e0b' : '#eab308'
      ctx.lineWidth = 3
      ctx.strokeRect(1.5, 1.5, w - 3, h - 3)
    }

    // Draw rivals first, then my driver on top
    const rivals = frames.filter((f) => !f.is_my_driver && !f.retired)
    for (const car of rivals) {
      const [cx, cy] = toCanvas(car.x, car.y, tf)
      ctx.beginPath()
      ctx.arc(cx, cy, 4.5, 0, Math.PI * 2)
      ctx.fillStyle = car.team_colour
      ctx.fill()
      ctx.lineWidth = 1.2
      ctx.strokeStyle = '#0a0d12'
      ctx.stroke()

      ctx.font = '600 9px "JetBrains Mono", monospace'
      ctx.fillStyle = 'rgba(226, 232, 240, 0.78)'
      ctx.fillText(car.name_acronym, cx + 6, cy + 3)
    }

    if (realGhostPos) {
      const [gx, gy] = toCanvas(realGhostPos.x, realGhostPos.y, tf)
      ctx.beginPath()
      ctx.arc(gx, gy, 5.5, 0, Math.PI * 2)
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.9)'
      ctx.lineWidth = 2
      ctx.setLineDash([3, 2])
      ctx.stroke()
      ctx.setLineDash([])
      ctx.font = '600 9px "JetBrains Mono", monospace'
      ctx.fillStyle = 'rgba(148, 163, 184, 0.9)'
      ctx.fillText('REAL', gx + 8, gy + 3)
    }

    const myCar = frames.find((f) => f.is_my_driver)
    if (myCar) {
      const [mx, my] = toCanvas(myCar.x, myCar.y, tf)
      if (!myCar.retired) {
        const trail = trailRef.current
        const last = trail[trail.length - 1]
        if (!last || Math.hypot(mx - last[0], my - last[1]) > 1.5) {
          if (last && Math.hypot(mx - last[0], my - last[1]) > 80) {
            trail.length = 0
          }
          trail.push([mx, my])
          if (trail.length > 18) trail.shift()
        }

        if (trail.length > 1) {
          ctx.beginPath()
          trail.forEach(([tx, ty], i) => {
            if (i === 0) ctx.moveTo(tx, ty)
            else ctx.lineTo(tx, ty)
          })
          ctx.strokeStyle = 'rgba(255, 255, 255, 0.45)'
          ctx.lineWidth = 2.5
          ctx.stroke()
        }
      }

      // Halo + larger dot for my driver (accessible even without colour)
      ctx.beginPath()
      ctx.arc(mx, my, 12, 0, Math.PI * 2)
      ctx.fillStyle = 'rgba(251, 191, 36, 0.22)'
      ctx.fill()
      ctx.strokeStyle = '#fbbf24'
      ctx.lineWidth = 2
      ctx.stroke()

      ctx.beginPath()
      ctx.arc(mx, my, 6.5, 0, Math.PI * 2)
      ctx.fillStyle = myCar.team_colour
      ctx.fill()
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = 2
      ctx.stroke()

      ctx.font = '700 11px "JetBrains Mono", monospace'
      ctx.fillStyle = '#fbbf24'
      ctx.fillText(myCar.is_pit ? `${myCar.name_acronym} PIT` : myCar.name_acronym, mx + 12, my + 4)
    }
  }, [frames, status, realGhostPos])

  return <canvas ref={canvasRef} className="track-canvas" />
}
