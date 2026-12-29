import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'

function FallbackCarSvg() {
  return (
    <svg
      viewBox="0 0 640 280"
      className="hero-car-svg"
      role="img"
      aria-label="Generic open-wheel racing car illustration"
    >
      <ellipse cx="320" cy="232" rx="230" ry="18" fill="rgba(0,0,0,0.45)" />
      {/* Rear wing */}
      <rect x="86" y="88" width="24" height="90" rx="4" fill="#1b1e27" stroke="#f5f7fa" strokeWidth="2" />
      <rect x="78" y="80" width="44" height="14" rx="2" fill="#e10600" />
      {/* Body & engine cover */}
      <path d="M112 162 L185 112 L295 110 L355 132 L505 162 L525 182 L112 182 Z" fill="#e10600" />
      <path d="M170 144 L290 130 L395 152 L485 170 L170 172 Z" fill="#f5f7fa" />
      {/* Halo */}
      <path d="M275 128 Q305 94 345 112" fill="none" stroke="#1b1e27" strokeWidth="9" strokeLinecap="round" />
      <path d="M275 128 Q305 94 345 112" fill="none" stroke="#f5f7fa" strokeWidth="2" strokeLinecap="round" />
      {/* Front wing */}
      <rect x="500" y="168" width="66" height="16" rx="3" fill="#f5f7fa" />
      <rect x="520" y="156" width="38" height="10" rx="2" fill="#e10600" />
      {/* Wheels */}
      <circle cx="176" cy="184" r="44" fill="#111318" stroke="#2f3542" strokeWidth="6" />
      <circle cx="176" cy="184" r="18" fill="#1f2430" stroke="#e10600" strokeWidth="3" />
      <circle cx="468" cy="188" r="40" fill="#111318" stroke="#2f3542" strokeWidth="6" />
      <circle cx="468" cy="188" r="16" fill="#1f2430" stroke="#e10600" strokeWidth="3" />
    </svg>
  )
}

export default function HeroCar3D() {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const [fallback, setFallback] = useState(false)

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (prefersReduced) {
      setFallback(true)
      return
    }

    const host = hostRef.current
    if (!host) return

    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' })
    } catch {
      setFallback(true)
      return
    }

    const width = Math.max(260, host.clientWidth)
    const height = Math.max(220, host.clientHeight)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(width, height)
    renderer.shadowMap.enabled = true
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    host.appendChild(renderer.domElement)

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100)
    camera.position.set(5.4, 2.25, 5.4)
    camera.lookAt(0, 0.45, 0)

    // Lighting
    scene.add(new THREE.AmbientLight(0xffffff, 0.55))
    const key = new THREE.DirectionalLight(0xffffff, 1.55)
    key.position.set(6, 9, 5)
    key.castShadow = true
    key.shadow.mapSize.set(512, 512)
    scene.add(key)

    const rim = new THREE.DirectionalLight(0xe10600, 0.85)
    rim.position.set(-6, 3, -4)
    scene.add(rim)

    // Soft ground shadow plane
    const shadowPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(14, 14),
      new THREE.ShadowMaterial({ opacity: 0.42 })
    )
    shadowPlane.rotation.x = -Math.PI / 2
    shadowPlane.position.y = 0
    shadowPlane.receiveShadow = true
    scene.add(shadowPlane)

    // Generic open-wheel car group (no livery, logos, sponsors, or numbers)
    const car = new THREE.Group()
    const redMat = new THREE.MeshStandardMaterial({ color: 0xe10600, roughness: 0.28, metalness: 0.35 })
    const whiteMat = new THREE.MeshStandardMaterial({ color: 0xf5f7fa, roughness: 0.32, metalness: 0.18 })
    const carbonMat = new THREE.MeshStandardMaterial({ color: 0x161920, roughness: 0.55, metalness: 0.25 })
    const tyreMat = new THREE.MeshStandardMaterial({ color: 0x111216, roughness: 0.88, metalness: 0.05 })
    const rimMat = new THREE.MeshStandardMaterial({ color: 0xd1d5db, roughness: 0.3, metalness: 0.7 })

    const addBox = (
      w: number,
      h: number,
      d: number,
      mat: THREE.Material,
      x: number,
      y: number,
      z: number,
      rx = 0,
      rz = 0
    ) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat)
      m.position.set(x, y, z)
      m.rotation.set(rx, 0, rz)
      m.castShadow = true
      car.add(m)
      return m
    }

    // Floor / underbody
    addBox(4.3, 0.08, 1.55, carbonMat, 0, 0.22, 0)
    // Monocoque / nose cone
    addBox(2.3, 0.36, 0.62, redMat, 0.6, 0.45, 0)
    addBox(1.55, 0.22, 0.46, whiteMat, 1.9, 0.36, 0, 0, -0.1)
    // Sidepods
    addBox(1.85, 0.34, 0.52, redMat, -0.15, 0.42, 0.56)
    addBox(1.85, 0.34, 0.52, redMat, -0.15, 0.42, -0.56)
    addBox(1.2, 0.1, 0.54, whiteMat, -0.2, 0.58, 0.56)
    addBox(1.2, 0.1, 0.54, whiteMat, -0.2, 0.58, -0.56)
    // Engine cover / shark fin
    addBox(1.6, 0.42, 0.5, redMat, -0.9, 0.62, 0)
    addBox(1.4, 0.36, 0.06, whiteMat, -1.0, 0.92, 0)
    // Cockpit / airbox
    addBox(0.55, 0.26, 0.36, carbonMat, 0.15, 0.66, 0)
    // Halo
    const haloArc = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.04, 10, 24, Math.PI), carbonMat)
    haloArc.position.set(0.22, 0.72, 0)
    haloArc.rotation.y = Math.PI / 2
    haloArc.rotation.x = Math.PI * 0.12
    haloArc.castShadow = true
    car.add(haloArc)
    addBox(0.32, 0.05, 0.05, carbonMat, 0.52, 0.68, 0, 0, -0.35)

    // Front wing
    addBox(0.52, 0.05, 1.95, whiteMat, 2.55, 0.19, 0)
    addBox(0.28, 0.04, 1.85, redMat, 2.42, 0.27, 0, 0, -0.18)
    addBox(0.52, 0.24, 0.05, redMat, 2.55, 0.29, 0.98)
    addBox(0.52, 0.24, 0.05, redMat, 2.55, 0.29, -0.98)

    // Rear wing
    addBox(0.14, 0.65, 0.14, carbonMat, -1.95, 0.62, 0)
    addBox(0.52, 0.07, 1.15, redMat, -2.02, 0.96, 0)
    addBox(0.28, 0.06, 1.12, whiteMat, -2.14, 1.1, 0, 0, 0.22)
    addBox(0.62, 0.58, 0.05, whiteMat, -2.02, 0.92, 0.58)
    addBox(0.62, 0.58, 0.05, whiteMat, -2.02, 0.92, -0.58)

    // Four wheels with dark tyres
    const wheelPositions: [number, number, number, number, number][] = [
      [1.7, 0.34, 0.92, 0.34, 0.32],
      [1.7, 0.34, -0.92, 0.34, 0.32],
      [-1.42, 0.37, 0.96, 0.37, 0.42],
      [-1.42, 0.37, -0.96, 0.37, 0.42],
    ]
    for (const [x, y, z, radius, w] of wheelPositions) {
      const wheel = new THREE.Group()
      const tyre = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, w, 28), tyreMat)
      tyre.rotation.x = Math.PI / 2
      tyre.castShadow = true
      wheel.add(tyre)

      const hub = new THREE.Mesh(
        new THREE.CylinderGeometry(radius * 0.52, radius * 0.52, w + 0.02, 16),
        rimMat
      )
      hub.rotation.x = Math.PI / 2
      wheel.add(hub)

      wheel.position.set(x, y, z)
      car.add(wheel)
    }

    scene.add(car)

    let targetTiltX = 0
    let targetTiltZ = 0
    const onMove = (e: MouseEvent) => {
      const nx = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1
      const ny = (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1
      targetTiltX = ny * 0.1
      targetTiltZ = -nx * 0.08
    }
    window.addEventListener('mousemove', onMove)

    const onResize = () => {
      const w = Math.max(260, host.clientWidth)
      const h = Math.max(220, host.clientHeight)
      camera.aspect = w / h
      camera.updateProjectionMatrix()
      renderer.setSize(w, h)
    }
    window.addEventListener('resize', onResize)

    let rafId = 0
    let hidden = document.hidden
    const onVis = () => {
      hidden = document.hidden
    }
    document.addEventListener('visibilitychange', onVis)

    const animate = () => {
      rafId = requestAnimationFrame(animate)
      if (hidden) return
      car.rotation.y += 0.0055
      car.rotation.x += (targetTiltX - car.rotation.x) * 0.06
      car.rotation.z += (targetTiltZ - car.rotation.z) * 0.06
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      cancelAnimationFrame(rafId)
      document.removeEventListener('visibilitychange', onVis)
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('resize', onResize)

      scene.traverse((obj) => {
        if (obj instanceof THREE.Mesh) {
          obj.geometry.dispose()
          if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose())
          else obj.material.dispose()
        }
      })
      renderer.dispose()
      try {
        renderer.forceContextLoss()
      } catch {
        // Ignore if context already lost
      }
      if (renderer.domElement.parentNode === host) {
        host.removeChild(renderer.domElement)
      }
    }
  }, [])

  if (fallback) {
    return (
      <div className="hero-car-stage">
        <FallbackCarSvg />
      </div>
    )
  }

  return <div ref={hostRef} className="hero-car-stage" data-hero-car="3d" />
}
