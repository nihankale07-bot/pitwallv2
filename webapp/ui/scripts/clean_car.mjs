import sharp from 'sharp'
import path from 'path'
import fs from 'fs'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(__dirname, '..')
const SRC = path.join(ROOT, 'originals', 'car.original.png')
const OUT_DIR = path.join(ROOT, 'public', 'images')
const SCRATCH = 'C:/Users/Nihan/.gemini/antigravity/brain/7e58dc8b-9bf2-4147-81ff-1b6bf0b2006d/scratch'

// Tight polygon masks strictly around each tyre sidewall lettering arc (1740x979 coords).
// No automatic "remove anything light" rule: ONLY pixels inside these 4 polygons are edited,
// filled by sampling the nearest dark unmasked surrounding tyre sidewall pixels.
const POLYGONS = [
  {
    name: 'FL_PIRELLI',
    pts: [[822, 517], [832, 514], [855, 549], [842, 555]],
  },
  {
    name: 'FL_PZERO',
    pts: [[673, 661], [689, 655], [726, 709], [707, 716]],
  },
  {
    name: 'RL_PZERO',
    pts: [[1517, 353], [1557, 319], [1567, 333], [1527, 366]],
  },
  {
    name: 'RL_PIRELLI',
    pts: [[1537, 492], [1561, 469], [1567, 476], [1545, 497]],
  },
]

function pointInPoly(px, py, pts) {
  let inside = false
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i]
    const [xj, yj] = pts[j]
    const intersect = (yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi
    if (intersect) inside = !inside
  }
  return inside
}

function hashNoise(x, y) {
  const n = Math.sin(x * 12.9898 + y * 78.233) * 43758.5453
  return n - Math.floor(n) - 0.5
}

const { data: origBuf, info } = await sharp(SRC).ensureAlpha().raw().toBuffer({ resolveWithObject: true })
const { width, height, channels } = info
const editedBuf = Buffer.from(origBuf)

const mask = new Uint8Array(width * height)
const stats = {}

for (const poly of POLYGONS) {
  const xs = poly.pts.map((p) => p[0])
  const ys = poly.pts.map((p) => p[1])
  const minX = Math.max(0, Math.floor(Math.min(...xs)) - 1)
  const maxX = Math.min(width - 1, Math.ceil(Math.max(...xs)) + 1)
  const minY = Math.max(0, Math.floor(Math.min(...ys)) - 1)
  const maxY = Math.min(height - 1, Math.ceil(Math.max(...ys)) + 1)

  const rs = [], gs = [], bs = []
  const pad = 8
  for (let y = Math.max(0, minY - pad); y <= Math.min(height - 1, maxY + pad); y++) {
    for (let x = Math.max(0, minX - pad); x <= Math.min(width - 1, maxX + pad); x++) {
      if (pointInPoly(x, y, poly.pts)) continue
      const idx = (y * width + x) * channels
      const r = origBuf[idx], g = origBuf[idx + 1], b = origBuf[idx + 2]
      const lum = 0.299 * r + 0.587 * g + 0.114 * b
      if (lum < 25) {
        rs.push(r); gs.push(g); bs.push(b)
      }
    }
  }
  rs.sort((a, b) => a - b)
  gs.sort((a, b) => a - b)
  bs.sort((a, b) => a - b)
  const medR = rs[Math.floor(rs.length * 0.5)] ?? 6
  const medG = gs[Math.floor(gs.length * 0.5)] ?? 7
  const medB = bs[Math.floor(bs.length * 0.5)] ?? 10

  let edited = 0
  for (let y = minY; y <= maxY; y++) {
    for (let x = minX; x <= maxX; x++) {
      if (!pointInPoly(x, y, poly.pts)) continue
      mask[y * width + x] = 1
      const idx = (y * width + x) * channels
      const noise = hashNoise(x, y) * 2.5
      editedBuf[idx] = Math.max(0, Math.min(255, Math.round(medR + noise)))
      editedBuf[idx + 1] = Math.max(0, Math.min(255, Math.round(medG + noise)))
      editedBuf[idx + 2] = Math.max(0, Math.min(255, Math.round(medB + noise)))
      edited++
    }
  }
  stats[poly.name] = { editedPixels: edited, fillRgb: [medR, medG, medB] }
}

let changedInside = 0
let changedOutside = 0
for (let i = 0; i < width * height; i++) {
  const idx = i * channels
  const diff =
    editedBuf[idx] !== origBuf[idx] ||
    editedBuf[idx + 1] !== origBuf[idx + 1] ||
    editedBuf[idx + 2] !== origBuf[idx + 2] ||
    editedBuf[idx + 3] !== origBuf[idx + 3]
  if (diff) {
    if (mask[i]) changedInside++
    else changedOutside++
  }
}

console.log('Edit stats:', JSON.stringify({ stats, changedInside, changedOutside }, null, 2))
if (changedOutside !== 0) {
  throw new Error(`Expected 0 changed pixels outside mask, got ${changedOutside}`)
}

const fullEdited = sharp(editedBuf, { raw: { width, height, channels } }).removeAlpha()

const webpPath = path.join(OUT_DIR, 'car.webp')
const avifPath = path.join(OUT_DIR, 'car.avif')
const pngPath = path.join(OUT_DIR, 'car.png')

await fullEdited.clone().webp({ quality: 82 }).toFile(webpPath)
await fullEdited.clone().avif({ quality: 58 }).toFile(avifPath)
await fullEdited.clone().png({ compressionLevel: 9, palette: true, quality: 85 }).toFile(pngPath)

for (const p of [webpPath, avifPath, pngPath]) {
  const sz = fs.statSync(p).size
  console.log(path.basename(p), `${sz} bytes (${(sz / 1024).toFixed(1)} KB)`)
}

const crops = [
  { name: 'fl', left: 660, top: 480, w: 220, h: 250 },
  { name: 'rl', left: 1470, top: 310, w: 140, h: 215 },
]
for (const c of crops) {
  await sharp(SRC)
    .extract({ left: c.left, top: c.top, width: c.w, height: c.h })
    .resize(c.w * 3, c.h * 3, { kernel: 'nearest' })
    .toFile(`${SCRATCH}/zoom300_${c.name}_before.png`)
  await fullEdited
    .clone()
    .extract({ left: c.left, top: c.top, width: c.w, height: c.h })
    .resize(c.w * 3, c.h * 3, { kernel: 'nearest' })
    .toFile(`${SCRATCH}/zoom300_${c.name}_after.png`)
}
console.log('Saved 300% zoom before/after crops to scratch.')
